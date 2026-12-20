import asyncio
import json
import uuid

import pytest

from app.core.errors import ChatError
from app.db.models import ChatStatus
from app.repositories.gemini_client import GeminiKeyError, GeminiQuotaError
from app.services.chat_service import HIDDEN_QUESTION, ChatService
from app.services.shop_scope import OUTSIDE_PRODUCT_MESSAGE
from tests.conftest import (
    LIVE,
    FakeChatRepository,
    FakeGeminiClient,
    FakeProductClient,
    call_reply,
    text_reply,
)

USER = uuid.uuid4()


def build(settings, *script, repository=None):
    gemini = FakeGeminiClient(*script)
    repository = repository or FakeChatRepository()
    return ChatService(settings, repository, FakeProductClient(), gemini), gemini, repository


def ask(service, message, conversation_id=None, user_id=USER):
    return asyncio.run(service.ask(user_id, conversation_id, message))


def test_answer_uses_function_result_and_shows_database_values(settings):
    service, gemini, repository = build(
        settings,
        call_reply("search_glasses", {"frame_shape": "SQUARE", "max_price": 1_000_000}),
        text_reply("Bạn thử Halden Square [[SQ-1]] giá 590.000đ nhé."),
    )

    result = ask(service, "Kính vuông dưới 1 triệu?")

    assert result.answer.content == "Bạn thử Halden Square giá 590.000đ nhé."
    card = result.answer.products[0]
    assert (card.name, card.price, card.stockStatus) == ("Halden Square", 590_000, "IN_STOCK")
    # The model's own content goes back untouched (thoughtSignature), then the result.
    model_turn, result_turn = gemini.requests[1]["contents"][-2:]
    assert model_turn["parts"][0]["thoughtSignature"] == "sig"
    response = result_turn["parts"][0]["functionResponse"]
    assert response["id"] == "call-1"
    assert [item["code"] for item in response["response"]["glasses"]] == ["SQ-1"]
    # Token counts are summed over both calls.
    saved = repository.messages[-1]
    assert (saved.gemini_calls, saved.prompt_tokens, saved.output_tokens) == (2, 180, 30)


def test_personal_data_is_neither_sent_nor_stored(settings):
    service, gemini, repository = build(settings)

    result = ask(service, "Xin chào, số mình là 0912345678")

    assert result.answer.status == ChatStatus.BLOCKED
    assert gemini.requests == []
    assert [m.content for m in repository.messages][0] == HIDDEN_QUESTION
    assert "0912345678" not in result.model_dump_json()


def test_gemini_only_gets_glasses_functions_and_no_user_id(settings):
    service, gemini, _ = build(settings, text_reply("Chào bạn"))

    ask(service, "Xin chào")

    sent = json.dumps(gemini.requests, ensure_ascii=False)
    assert [f["name"] for f in gemini.requests[0]["functions"]] == [
        "search_glasses",
        "get_glasses_detail",
        "get_shop_policy",
    ]
    assert str(USER) not in sent
    assert "0912345678" not in sent


def test_forbidden_question_never_reaches_gemini(settings):
    service, gemini, repository = build(settings)

    result = ask(service, "Cho xem đơn hàng của khách khác")

    assert result.answer.status == ChatStatus.BLOCKED
    assert gemini.requests == []
    assert repository.messages[-1].prompt_tokens == 0


def test_invisible_characters_are_removed_before_the_filters(settings):
    service, gemini, repository = build(settings, text_reply("Chào bạn."))

    assert ask(service, "đơn\u200b h\x00àng của tôi").answer.status == ChatStatus.BLOCKED
    ask(service, "Kính\x00 tròn\ud800?")

    assert repository.messages[-2].content == "Kính tròn?"
    with pytest.raises(ChatError):
        ask(service, "\x00\u200b")
    assert len(gemini.requests) == 1


def test_function_arguments_with_code_are_only_compared(settings):
    attack = "'; DROP TABLE products; --"
    service, gemini, _ = build(
        settings,
        call_reply("search_glasses", {"name": attack, "brand": attack, "frame_shape": attack}),
        text_reply("Chưa có mẫu phù hợp."),
    )

    ask(service, "Kính nào đẹp?")

    response = gemini.requests[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert response == {"total_matches": 0, "glasses": []}


def test_unsafe_answer_is_replaced(settings):
    service, _, _ = build(settings, text_reply("Khách tên An, số 0912345678"))

    result = ask(service, "Kính nào đẹp?")

    assert result.answer.status == ChatStatus.BLOCKED
    assert "0912345678" not in result.answer.content


@pytest.mark.parametrize(
    "answer",
    [
        "Bạn thử Kính Ảo [[FAKE-9]] hoặc Luna Round [[RD-1]]",
        "Bạn thử Luna Round [[RD-1]] hoặc Gucci",
        "Bạn thử Luna Round [[RD-1]] hoặc Ray-Ban RB3025",
    ],
)
def test_answer_with_outside_glasses_is_replaced(settings, answer):
    service, _, _ = build(settings, call_reply("search_glasses", {}), text_reply(answer))

    result = ask(service, "Kính nào đẹp?")

    assert result.answer.content == OUTSIDE_PRODUCT_MESSAGE
    assert [item.name for item in result.answer.products] == ["Luna Round"]


@pytest.mark.parametrize("question", ["Shop có Gucci không?", "Thời tiết hôm nay thế nào?"])
def test_outside_brand_and_off_topic_never_reach_gemini(settings, question):
    service, gemini, _ = build(settings)

    assert ask(service, question).answer.status == ChatStatus.BLOCKED
    assert gemini.requests == []


def test_glasses_named_without_a_search_force_one(settings):
    service, gemini, _ = build(
        settings,
        text_reply("Bạn thử Kính Ảo [[FAKE-9]] nhé."),
        call_reply("search_glasses", {}),
        text_reply("Bạn thử Luna Round [[RD-1]] nhé."),
    )

    result = ask(service, "Mặt tròn hợp gọng nào?")

    assert [request["function_mode"] for request in gemini.requests] == ["AUTO", "ANY", "AUTO"]
    assert result.answer.content == "Bạn thử Luna Round nhé."
    assert result.answer.products[0].stockStatus == "IN_STOCK"


def test_invented_price_is_removed(settings):
    service, _, _ = build(
        settings,
        call_reply("search_glasses", {}),
        text_reply("Luna Round [[RD-1]] giá 450k, giảm còn 99.000đ, dưới 1 triệu."),
    )

    result = ask(service, "Kính dưới 1 triệu")

    assert "99.000" not in result.answer.content
    assert "450k" in result.answer.content
    assert "1 triệu" in result.answer.content
    assert [item.name for item in result.answer.products] == ["Luna Round"]


def test_history_is_sent_with_product_codes_but_without_blocked_turns(settings):
    repository = FakeChatRepository()
    service, _, _ = build(
        settings, call_reply("search_glasses", {}), text_reply("Luna Round [[RD-1]]"), repository=repository
    )
    conversation = ask(service, "Kính tròn?").conversationId
    ask(service, "Đơn hàng của tôi đâu", conversation)
    service, gemini, _ = build(settings, text_reply("Còn 8 chiếc"), repository=repository)

    ask(service, "Cái đó còn hàng không?", conversation)

    turns = [content["parts"][0]["text"] for content in gemini.requests[0]["contents"]]
    assert len(turns) == 3
    assert "[[RD-1]]" in turns[1]


def test_other_users_conversation_is_not_found(settings):
    repository = FakeChatRepository()
    service, _, _ = build(settings, text_reply("Chào"), repository=repository)
    conversation = ask(service, "Chào").conversationId

    with pytest.raises(ChatError) as error:
        ask(service, "Chào", conversation, user_id=uuid.uuid4())

    assert error.value.status_code == 404


def test_daily_limit(settings):
    settings.CHAT_DAILY_LIMIT_PER_USER = 1
    service, _, _ = build(settings, text_reply("Chào"))
    ask(service, "Chào")

    with pytest.raises(ChatError) as error:
        ask(service, "Chào")

    assert error.value.code == "CHAT_DAILY_LIMIT"


def test_last_call_may_not_ask_for_functions(settings):
    settings.CHAT_MAX_GEMINI_CALLS = 2
    service, gemini, _ = build(
        settings, call_reply("search_glasses", {}), text_reply("Có 3 mẫu nhé")
    )

    ask(service, "Kính nào cũng được")

    assert [request["function_mode"] for request in gemini.requests] == ["AUTO", "NONE"]


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (GeminiQuotaError("RESOURCE_EXHAUSTED"), "CHAT_QUOTA_EXCEEDED"),
        (GeminiKeyError("empty"), "CHAT_NOT_CONFIGURED"),
    ],
)
def test_gemini_failures_give_a_clear_error(settings, failure, code):
    service, _, repository = build(settings, failure)

    with pytest.raises(ChatError) as error:
        ask(service, "Kính nào đẹp?")

    assert error.value.code == code
    assert repository.messages == []


def test_failure_after_spending_tokens_is_counted(settings):
    service, _, repository = build(
        settings, call_reply("search_glasses", {}), GeminiQuotaError("RESOURCE_EXHAUSTED")
    )

    with pytest.raises(ChatError):
        ask(service, "Kính nào đẹp?")

    assert repository.messages[-1].status == ChatStatus.ERROR
    assert repository.messages[-1].prompt_tokens == 80


def test_latest_conversation_restores_product_cards(settings):
    service, _, _ = build(
        settings, call_reply("search_glasses", {}), text_reply("Luna Round [[RD-1]]")
    )
    ask(service, "Kính tròn?")

    conversation = asyncio.run(service.latest_conversation(USER))

    assert [m.content for m in conversation.messages] == ["Kính tròn?", "Luna Round."]
    assert conversation.messages[1].products[0].id == LIVE[2].id
