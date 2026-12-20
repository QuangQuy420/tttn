"""Pydantic request/response DTOs for `POST /chat` (AI eyewear consultant).

The chat is stateless: the web sends the recent history on every call and nothing is stored.
`ChatProductDto` has the card fields of `RecommendedProductDto` (same names and nesting),
without the ranking scores / reasons.
"""
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.recommend import BrandSummaryDto, FrameShape, ProductImageDto

CHAT_MAX_MESSAGES = 20
CHAT_MAX_MESSAGE_LENGTH = 1000


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=CHAT_MAX_MESSAGE_LENGTH)


class ChatRequest(BaseModel):
    """Body of `POST /chat` — 1..20 recent messages, oldest first; the last one is the
    customer's new message."""

    messages: list[ChatMessage] = Field(min_length=1, max_length=CHAT_MAX_MESSAGES)

    @model_validator(mode="after")
    def _last_message_from_user(self) -> "ChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("Tin nhắn cuối cùng phải là của người dùng.")
        return self


class ChatProductDto(BaseModel):
    id: str
    sku: str
    name: str
    slug: str
    frameShape: FrameShape
    basePrice: float
    brand: BrandSummaryDto
    images: list[ProductImageDto]


class ChatResponse(BaseModel):
    """`data` of `POST /chat`: the Vietnamese reply and at most `CHAT_MAX_PRODUCTS`
    catalog products it recommends (may be empty)."""

    reply: str
    products: list[ChatProductDto]
