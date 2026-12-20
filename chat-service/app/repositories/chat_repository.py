"""`chat_db` access. Each method opens its own short session, so no database connection is held
while waiting for Gemini. A conversation is always looked up together with its owner."""
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Protocol

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import ChatConversation, ChatMessage, ChatPreference, ChatRole, ChatStatus
from app.db.session import get_sessionmaker

TIME_ZONE = "Asia/Ho_Chi_Minh"


@dataclass(frozen=True)
class DayUsage:
    day: date
    questions: int
    blocked: int
    errors: int
    gemini_calls: int
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True)
class UserUsage:
    user_id: uuid.UUID
    questions: int
    blocked: int
    errors: int
    gemini_calls: int
    input_tokens: int
    output_tokens: int


class IChatRepository(Protocol):
    async def get_conversation(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID | None
    ) -> ChatConversation | None:
        """The user's own conversation (`None` id = the latest one), or None."""

    async def list_messages(
        self, conversation_id: uuid.UUID, limit: int, only_ok: bool = False
    ) -> list[ChatMessage]:
        """The last `limit` messages that still have their text, oldest first."""

    async def count_questions_since(self, user_id: uuid.UUID, since: datetime) -> int:
        """Questions of this user that used Gemini since `since`."""

    async def get_preferences(self, user_id: uuid.UUID, since: datetime) -> dict[str, Any]:
        """The user's glasses preferences if they were updated after `since`, else `{}`."""

    async def save_preferences(
        self, user_id: uuid.UUID, data: dict[str, Any], now: datetime
    ) -> None: ...

    async def erase_user(self, user_id: uuid.UUID) -> None:
        """Erases the text of all the user's chats and the preferences; the counts stay."""

    async def erase_old(self, before: datetime) -> int:
        """The same for old data of everybody. Returns how many questions were deleted."""

    async def save_turn(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, turn: list[ChatMessage]
    ) -> None:
        """Saves the messages, creating the conversation when it is new."""

    async def usage_by_day(self, start: datetime, end: datetime) -> list[DayUsage]:
        """Totals per Vietnam calendar day with at least one answer, `start <= t < end`."""

    async def usage_by_user(self, start: datetime, end: datetime, limit: int) -> list[UserUsage]:
        """Totals per customer, most questions first, `start <= t < end`."""


def _count_status(status: ChatStatus):
    return func.sum(case((ChatMessage.status == status, 1), else_=0))


async def _erase_text(session: AsyncSession, condition) -> int:
    """Questions are deleted; answers keep only their counts, which the statistics and the daily
    limit are made of."""
    result = await session.execute(
        delete(ChatMessage)
        .where(condition, ChatMessage.role == ChatRole.USER)
        .execution_options(synchronize_session=False)
    )
    await session.execute(
        update(ChatMessage)
        .where(condition, ChatMessage.content != "")
        .values(content="", product_ids=[])
        .execution_options(synchronize_session=False)
    )
    return result.rowcount


# One answer per question, so counting the answers counts the questions.
_USAGE_TOTALS = (
    func.count(),
    _count_status(ChatStatus.BLOCKED),
    _count_status(ChatStatus.ERROR),
    func.sum(ChatMessage.gemini_calls),
    func.sum(ChatMessage.prompt_tokens),
    func.sum(ChatMessage.output_tokens),
)


def _answers_between(start: datetime, end: datetime):
    return (
        ChatMessage.role == ChatRole.ASSISTANT,
        ChatMessage.created_at >= start,
        ChatMessage.created_at < end,
    )


class SqlChatRepository:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_conversation(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID | None
    ) -> ChatConversation | None:
        query = select(ChatConversation).where(ChatConversation.user_id == user_id)
        if conversation_id is not None:
            query = query.where(ChatConversation.id == conversation_id)
        query = query.order_by(ChatConversation.updated_at.desc()).limit(1)
        async with self._session_factory() as session:
            return (await session.execute(query)).scalar_one_or_none()

    async def list_messages(
        self, conversation_id: uuid.UUID, limit: int, only_ok: bool = False
    ) -> list[ChatMessage]:
        query = select(ChatMessage).where(
            ChatMessage.conversation_id == conversation_id, ChatMessage.content != ""
        )
        if only_ok:
            query = query.where(ChatMessage.status == ChatStatus.OK)
        query = query.order_by(ChatMessage.created_at.desc()).limit(limit)
        async with self._session_factory() as session:
            return list(reversed((await session.execute(query)).scalars().all()))

    async def count_questions_since(self, user_id: uuid.UUID, since: datetime) -> int:
        query = (
            select(func.count())
            .select_from(ChatMessage)
            .join(ChatConversation, ChatConversation.id == ChatMessage.conversation_id)
            .where(
                ChatConversation.user_id == user_id,
                ChatMessage.role == ChatRole.ASSISTANT,
                ChatMessage.gemini_calls > 0,
                ChatMessage.created_at >= since,
            )
        )
        async with self._session_factory() as session:
            return (await session.execute(query)).scalar_one()

    async def save_turn(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, turn: list[ChatMessage]
    ) -> None:
        now = turn[-1].created_at
        async with self._session_factory.begin() as session:
            result = await session.execute(
                update(ChatConversation)
                .where(ChatConversation.id == conversation_id, ChatConversation.user_id == user_id)
                .values(updated_at=now)
            )
            if result.rowcount == 0:
                session.add(
                    ChatConversation(
                        id=conversation_id, user_id=user_id, created_at=now, updated_at=now
                    )
                )
                await session.flush()
            session.add_all(turn)

    async def get_preferences(self, user_id: uuid.UUID, since: datetime) -> dict[str, Any]:
        query = select(ChatPreference.data).where(
            ChatPreference.user_id == user_id, ChatPreference.updated_at >= since
        )
        async with self._session_factory() as session:
            return (await session.execute(query)).scalar_one_or_none() or {}

    async def save_preferences(
        self, user_id: uuid.UUID, data: dict[str, Any], now: datetime
    ) -> None:
        values = {"data": data, "updated_at": now}
        query = (
            insert(ChatPreference)
            .values(user_id=user_id, **values)
            .on_conflict_do_update(index_elements=[ChatPreference.user_id], set_=values)
        )
        async with self._session_factory.begin() as session:
            await session.execute(query)

    async def erase_user(self, user_id: uuid.UUID) -> None:
        own = ChatMessage.conversation_id.in_(
            select(ChatConversation.id).where(ChatConversation.user_id == user_id)
        )
        async with self._session_factory.begin() as session:
            await _erase_text(session, own)
            await session.execute(
                delete(ChatPreference).where(ChatPreference.user_id == user_id)
            )

    async def erase_old(self, before: datetime) -> int:
        async with self._session_factory.begin() as session:
            deleted = await _erase_text(session, ChatMessage.created_at < before)
            await session.execute(
                delete(ChatPreference).where(ChatPreference.updated_at < before)
            )
        return deleted

    async def usage_by_day(self, start: datetime, end: datetime) -> list[DayUsage]:
        day = func.date(func.timezone(TIME_ZONE, ChatMessage.created_at)).label("day")
        query = (
            select(day, *_USAGE_TOTALS)
            .where(*_answers_between(start, end))
            # By label: repeating the expression would bind the time zone as a second parameter,
            # which Postgres does not accept as the same GROUP BY expression.
            .group_by("day")
            .order_by("day")
        )
        async with self._session_factory() as session:
            return [DayUsage(*row) for row in (await session.execute(query)).all()]

    async def usage_by_user(self, start: datetime, end: datetime, limit: int) -> list[UserUsage]:
        query = (
            select(ChatConversation.user_id, *_USAGE_TOTALS)
            .join(ChatMessage, ChatMessage.conversation_id == ChatConversation.id)
            .where(*_answers_between(start, end))
            .group_by(ChatConversation.user_id)
            .order_by(func.count().desc(), ChatConversation.user_id)
            .limit(limit)
        )
        async with self._session_factory() as session:
            return [UserUsage(*row) for row in (await session.execute(query)).all()]


@lru_cache
def get_chat_repository() -> SqlChatRepository:
    return SqlChatRepository(get_sessionmaker())
