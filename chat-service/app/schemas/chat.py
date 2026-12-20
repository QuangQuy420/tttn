"""DTOs of `/chat/*` and `/admin/usage` (camelCase JSON like the other services)."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.db.models import ChatRole, ChatStatus
from app.repositories.product_client import StockStatus

MAX_MESSAGE_LENGTH = 500


class SendMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    conversationId: uuid.UUID | None = None


class ChatProductDto(BaseModel):
    """Product card under an answer. Every value is read from product-service, never from the
    model's text."""

    id: str
    name: str
    slug: str
    brand: str
    frameShape: str
    price: float
    thumbnailUrl: str | None = None
    # Never the number. None when the stock was not read (messages loaded from history).
    stockStatus: StockStatus | None = None


class ChatMessageDto(BaseModel):
    id: uuid.UUID
    role: ChatRole
    status: ChatStatus
    content: str
    products: list[ChatProductDto] = Field(default_factory=list)
    createdAt: datetime


class ChatAnswerDto(BaseModel):
    conversationId: uuid.UUID
    userMessage: ChatMessageDto
    answer: ChatMessageDto


class ConversationDto(BaseModel):
    conversationId: uuid.UUID | None
    messages: list[ChatMessageDto]


class UsageTotalsDto(BaseModel):
    questions: int = 0
    blocked: int = 0
    errors: int = 0
    geminiCalls: int = 0
    inputTokens: int = 0
    outputTokens: int = 0


class UsageDayDto(UsageTotalsDto):
    date: date


class UsageDto(BaseModel):
    # `from` is a Python keyword, hence the alias.
    from_: date = Field(serialization_alias="from")
    to: date
    model: str
    configured: bool
    totals: UsageTotalsDto
    # What the same tokens would cost on the paid tier (the free tier costs nothing).
    estimatedCostUsd: float
    priceInputUsdPer1M: float
    priceOutputUsdPer1M: float
    days: list[UsageDayDto]


class UserUsageDto(UsageTotalsDto):
    userId: uuid.UUID


class UsageUsersDto(BaseModel):
    """One day. Only ids and counts: the admin page looks the names up in user-service."""

    date: date
    users: list[UserUsageDto]
