"""One question, start to finish:

1. mask personal data, refuse forbidden, off-topic and outside-brand questions (no Gemini call)
2. RAG: Gemini asks for glasses data through function calls, this service runs them
3. check the answer: personal data, products, brands and prices that are not in the catalog
4. fix capital letters and punctuation
5. save both messages with the token counts
"""
import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.errors import ChatError
from app.core.text import clean_input
from app.db.models import ChatMessage, ChatRole, ChatStatus
from app.repositories.chat_repository import TIME_ZONE, IChatRepository, get_chat_repository
from app.repositories.gemini_client import (
    GeminiError,
    GeminiKeyError,
    FunctionMode,
    GeminiQuotaError,
    IGeminiClient,
    get_gemini_client,
)
from app.repositories.product_client import (
    Glasses,
    IProductClient,
    ProductServiceError,
    get_product_client,
    stock_status,
)
from app.schemas.chat import ChatAnswerDto, ChatMessageDto, ChatProductDto, ConversationDto
from app.services.answer_check import (
    extract_products,
    hide_stock_numbers,
    prices_of,
    replace_unknown_prices,
)
from app.services.budget import BUDGET_TOLERANCE, find_budget
from app.services.glasses_tools import FUNCTION_DECLARATIONS, GlassesTools
from app.services.guard import (
    REFUSAL_MESSAGES,
    Refusal,
    check_question,
    is_unsafe_answer,
)
from app.services.preferences import (
    describe_preferences,
    extract_preferences,
    merge_preferences,
)
from app.services.prompt import build_contents, build_system_prompt
from app.services.shop_policy import UNKNOWN_TERM_MESSAGE, durations_in, is_policy_question
from app.services.shop_scope import (
    OFF_TOPIC_MESSAGE,
    OUTSIDE_PRODUCT_MESSAGE,
    find_outside_brand,
    is_off_topic,
    mentions_outside_product,
    names_glasses,
    outside_brand_message,
)
from app.services.writing_style import polish

logger = logging.getLogger(__name__)

# Messages returned when the chat window is opened again.
CONVERSATION_PAGE = 50
_NO_ANSWER = "Mình chưa trả lời được câu này. Bạn thử hỏi lại theo giá, dáng, màu hoặc hãng kính nhé."


@dataclass
class _Usage:
    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0


@dataclass
class _Answer:
    content: str
    status: ChatStatus = ChatStatus.OK
    products: list[Glasses] = field(default_factory=list)


class ChatService:
    def __init__(
        self,
        settings: Settings,
        repository: IChatRepository,
        product_client: IProductClient,
        gemini_client: IGeminiClient,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._product_client = product_client
        self._gemini_client = gemini_client

    async def ask(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID | None, message: str
    ) -> ChatAnswerDto:
        question = clean_input(message)
        if not question:
            raise ChatError(400, "VALIDATION_FAILED", "Bạn chưa nhập câu hỏi.")
        history: list[ChatMessage] = []
        if conversation_id is not None:
            # Someone else's conversation looks exactly like a missing one.
            if await self._repository.get_conversation(user_id, conversation_id) is None:
                raise ChatError(404, "NOT_FOUND", "Không tìm thấy cuộc trò chuyện.")
            history = await self._repository.list_messages(
                conversation_id, self._settings.CHAT_HISTORY_MESSAGES, only_ok=True
            )
        conversation_id = conversation_id or uuid.uuid4()
        asked_at = datetime.now(timezone.utc)
        usage = _Usage()

        refusal = _refuse_question(question)
        if refusal is not None:
            if refusal.content == REFUSAL_MESSAGES[Refusal.PERSONAL_DATA]:
                # Never stored either, so it cannot come back later as chat history.
                question = HIDDEN_QUESTION
            return await self._finish(
                user_id, conversation_id, question, asked_at, usage, refusal
            )

        await self._check_daily_limit(user_id, asked_at)
        try:
            async with asyncio.timeout(self._settings.CHAT_ANSWER_TIMEOUT_SECONDS):
                answer = await self._answer(user_id, history, question, usage)
        except (GeminiError, ProductServiceError, TimeoutError) as exc:
            logger.warning("Chat answer failed: %s: %s", type(exc).__name__, exc)
            error = _to_chat_error(exc)
            if usage.prompt_tokens:
                # Tokens were spent: keep them in the statistics.
                failed = _Answer(error.message, ChatStatus.ERROR)
                await self._finish(user_id, conversation_id, question, asked_at, usage, failed)
            raise error from exc
        return await self._finish(user_id, conversation_id, question, asked_at, usage, answer)

    async def latest_conversation(self, user_id: uuid.UUID) -> ConversationDto:
        conversation = await self._repository.get_conversation(user_id, None)
        if conversation is None:
            return ConversationDto(conversationId=None, messages=[])
        messages = await self._repository.list_messages(conversation.id, CONVERSATION_PAGE)
        if not messages:
            # Erased: by the customer or because it is too old.
            return ConversationDto(conversationId=None, messages=[])
        by_id: dict[str, Glasses] = {}
        if any(message.product_ids for message in messages):
            try:
                by_id = {item.id: item for item in await self._product_client.list_catalog()}
            except ProductServiceError as exc:
                logger.warning("Chat history shown without product cards: %s", exc)
        return ConversationDto(
            conversationId=conversation.id,
            messages=[
                _to_dto(message, [by_id[i] for i in message.product_ids if i in by_id])
                for message in messages
            ],
        )

    async def _answer(
        self, user_id: uuid.UUID, history: list[ChatMessage], question: str, usage: _Usage
    ) -> _Answer:
        catalog = await self._product_client.list_catalog()
        outside_brand = find_outside_brand(question, catalog)
        if outside_brand is not None:
            return _Answer(outside_brand_message(outside_brand, catalog), ChatStatus.BLOCKED)

        budget = find_budget(question)
        if budget is not None and all(budget + BUDGET_TOLERANCE < item.price for item in catalog):
            # Less than the cheapest glasses, e.g. "giảm còn 10.000đ": not a budget to search with.
            budget = None
        about_policy = is_policy_question(question)
        preferences = await self._update_preferences(
            # "Gucci bảo hành bao lâu?" does not say that the customer likes Gucci.
            user_id, {} if about_policy else extract_preferences(question, budget, catalog)
        )
        tools = GlassesTools(self._product_client, catalog, budget)
        text = await self._run_gemini(
            build_system_prompt(
                catalog,
                has_budget=budget is not None,
                policy=tools.read_policy() if about_policy else None,
                preferences=describe_preferences(preferences),
            ),
            build_contents(history, question, catalog),
            tools,
            usage,
            must_look_up=budget is not None,
        )
        if not text:
            return _Answer(_NO_ANSWER)
        if is_unsafe_answer(text):
            logger.warning("Chat answer refused by the output check")
            return _Answer(REFUSAL_MESSAGES[Refusal.CUSTOMER_DATA], ChatStatus.BLOCKED)

        text, products, codes_are_real = extract_products(text, tools.seen, catalog)
        if not codes_are_real or mentions_outside_product(text, catalog):
            logger.warning("Chat answer replaced: it named glasses the shop does not sell")
            return _Answer(OUTSIDE_PRODUCT_MESSAGE, ChatStatus.BLOCKED, products)
        if not durations_in(text) <= tools.policy_durations | durations_in(question):
            logger.warning("Chat answer replaced: it stated a term that is not in the shop policy")
            return _Answer(UNKNOWN_TERM_MESSAGE, ChatStatus.BLOCKED, products)
        allowed_prices = prices_of([*products, *tools.seen.values()])
        if catalog:
            # The price range is in the system prompt, so the model may quote it.
            base_prices = [round(item.price) for item in catalog]
            allowed_prices |= {min(base_prices), max(base_prices)}
        customer_text = "\n".join(
            [question, *(m.content for m in history if m.role == ChatRole.USER)]
        )
        if "budget" in preferences:
            allowed_prices.add(preferences["budget"])
        if budget is not None:
            allowed_prices |= {budget, budget + BUDGET_TOLERANCE, BUDGET_TOLERANCE}
        text = replace_unknown_prices(text, allowed_prices, customer_text, bool(products))
        return _Answer(polish(hide_stock_numbers(text)) or _NO_ANSWER, products=products)

    async def _run_gemini(
        self,
        system_prompt: str,
        contents: list[dict],
        tools: GlassesTools,
        usage: _Usage,
        must_look_up: bool,
    ) -> str:
        """Calls Gemini until it answers with text, running the functions it asks for."""
        max_calls = self._settings.CHAT_MAX_GEMINI_CALLS
        mode: FunctionMode = "ANY" if must_look_up else "AUTO"
        has_searched = False
        for call_number in range(1, max_calls + 1):
            usage.calls += 1
            reply = await self._gemini_client.generate(
                system_prompt,
                contents,
                FUNCTION_DECLARATIONS,
                # The last call must answer with what was found so far.
                function_mode=mode if call_number < max_calls else "NONE",
            )
            usage.prompt_tokens += reply.prompt_tokens
            usage.output_tokens += reply.output_tokens
            if not reply.function_calls:
                states_facts = names_glasses(reply.text, tools.catalog) or (
                    durations_in(reply.text) and not tools.policy_durations
                )
                if has_searched or call_number == max_calls or not states_facts:
                    return reply.text
                # It named glasses or terms without looking them up: make it call a function.
                logger.info("Gemini stated facts without a lookup, asking again")
                mode = "ANY"
                continue
            mode, has_searched = "AUTO", True
            results = []
            for call in reply.function_calls:
                response = {"name": call.name, "response": await tools.run(call)}
                if call.id:
                    response["id"] = call.id
                results.append({"functionResponse": response})
            contents = [*contents, reply.content, {"role": "user", "parts": results}]
        return ""

    async def _update_preferences(self, user_id: uuid.UUID, new: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        since = now - timedelta(days=self._settings.CHAT_RETENTION_DAYS)
        preferences = merge_preferences(await self._repository.get_preferences(user_id, since), new)
        if new:
            await self._repository.save_preferences(user_id, preferences, now)
        return preferences

    async def erase_conversations(self, user_id: uuid.UUID) -> None:
        await self._repository.erase_user(user_id)

    async def _check_daily_limit(self, user_id: uuid.UUID, now: datetime) -> None:
        zone = ZoneInfo(TIME_ZONE)
        midnight = datetime.combine(now.astimezone(zone).date(), time.min, zone)
        used = await self._repository.count_questions_since(user_id, midnight)
        if used >= self._settings.CHAT_DAILY_LIMIT_PER_USER:
            raise ChatError(
                429,
                "CHAT_DAILY_LIMIT",
                "Bạn đã dùng hết lượt hỏi trợ lý hôm nay, mai quay lại nhé.",
            )

    async def _finish(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        question: str,
        asked_at: datetime,
        usage: _Usage,
        answer: _Answer,
    ) -> ChatAnswerDto:
        # Strictly after the question, also on clocks with a coarse resolution.
        answered_at = max(datetime.now(timezone.utc), asked_at + timedelta(milliseconds=1))
        user_message = ChatMessage(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=ChatRole.USER,
            status=answer.status,
            content=question,
            product_ids=[],
            created_at=asked_at,
        )
        bot_message = ChatMessage(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=ChatRole.ASSISTANT,
            status=answer.status,
            content=answer.content,
            product_ids=[item.id for item in answer.products],
            model=self._settings.GEMINI_MODEL if usage.calls else None,
            gemini_calls=usage.calls,
            prompt_tokens=usage.prompt_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=round((answered_at - asked_at).total_seconds() * 1000),
            created_at=answered_at,
        )
        await self._repository.save_turn(user_id, conversation_id, [user_message, bot_message])
        return ChatAnswerDto(
            conversationId=conversation_id,
            userMessage=_to_dto(user_message, []),
            answer=_to_dto(bot_message, answer.products),
        )


HIDDEN_QUESTION = "[Đã ẩn vì có thông tin cá nhân]"


def _refuse_question(question: str) -> _Answer | None:
    """The fixed answer to a question that must not reach Gemini, or None."""
    refusal = check_question(question)
    if refusal is not None:
        return _Answer(REFUSAL_MESSAGES[refusal], ChatStatus.BLOCKED)
    if is_off_topic(question):
        return _Answer(OFF_TOPIC_MESSAGE, ChatStatus.BLOCKED)
    return None


def _to_chat_error(exc: Exception) -> ChatError:
    if isinstance(exc, GeminiQuotaError):
        return ChatError(
            503,
            "CHAT_QUOTA_EXCEEDED",
            "Trợ lý đang hết lượt miễn phí, bạn thử lại sau ít phút nhé.",
        )
    if isinstance(exc, GeminiKeyError):
        return ChatError(
            503, "CHAT_NOT_CONFIGURED", "Trợ lý chưa được cài đặt xong."
        )
    if isinstance(exc, TimeoutError):
        return ChatError(504, "GATEWAY_TIMEOUT", "Trợ lý trả lời quá lâu, bạn thử lại nhé.")
    return ChatError(503, "SERVICE_UNAVAILABLE", "Trợ lý đang bận, bạn thử lại sau nhé.")


def _to_dto(message: ChatMessage, products: list[Glasses]) -> ChatMessageDto:
    return ChatMessageDto(
        id=message.id,
        role=message.role,
        status=message.status,
        content=message.content,
        products=[
            ChatProductDto(
                id=item.id,
                name=item.name,
                slug=item.slug,
                brand=item.brand,
                frameShape=item.frame_shape,
                price=item.price,
                thumbnailUrl=item.thumbnail_url,
                stockStatus=stock_status(item.stock),
            )
            for item in products
        ],
        createdAt=message.created_at,
    )


def get_chat_service(
    settings: Settings = Depends(get_settings),
    repository: IChatRepository = Depends(get_chat_repository),
    product_client: IProductClient = Depends(get_product_client),
    gemini_client: IGeminiClient = Depends(get_gemini_client),
) -> ChatService:
    return ChatService(settings, repository, product_client, gemini_client)
