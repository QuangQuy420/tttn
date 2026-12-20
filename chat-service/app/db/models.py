"""ORM models. `user_id` / `product_ids` are plain ids — `chat_db` has no foreign keys to other
services' data (database-per-service).

A question with personal data is never stored (`app/services/guard.py`). Text is erased after
`CHAT_RETENTION_DAYS`; what stays is the ASSISTANT row with empty text, for the statistics.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ChatRole(str, enum.Enum):
    USER = "USER"
    ASSISTANT = "ASSISTANT"


class ChatStatus(str, enum.Enum):
    OK = "OK"
    # Refused by the guard (before or after Gemini).
    BLOCKED = "BLOCKED"
    ERROR = "ERROR"


class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (Index("ix_chat_conversations_user_updated", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChatMessage(Base):
    """One message. The status, token counts and latency live on the ASSISTANT row."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_chat_messages_conversation_created", "conversation_id", "created_at"),
        Index("ix_chat_messages_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[ChatRole] = mapped_column(Enum(ChatRole, name="chat_role_enum"), nullable=False)
    status: Mapped[ChatStatus] = mapped_column(
        Enum(ChatStatus, name="chat_status_enum"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    product_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gemini_calls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # From Gemini's `usageMetadata`, summed over the calls of one question.
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Answer + thinking tokens (both billed as output).
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ChatPreference(Base):
    """What a customer likes in glasses (shapes, colors, brands, budget), see
    `app/services/preferences.py`. Forgotten after `CHAT_RETENTION_DAYS` without a new one."""

    __tablename__ = "chat_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
