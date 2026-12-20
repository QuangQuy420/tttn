"""`/chat/*` (customer) and `/admin/usage*` (admin) — thin routers.

Every route needs `X-Internal-Key`: only api-gateway may call them, after checking the JWT (and
the admin permission). The customer is always the gateway's `X-User-Id`, never a value from
the body.
"""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.core.internal_auth import require_internal_key
from app.schemas.chat import (
    ChatAnswerDto,
    ConversationDto,
    SendMessageRequest,
    UsageDto,
    UsageUsersDto,
)
from app.schemas.common import ApiResponse, ok
from app.services.chat_service import ChatService, get_chat_service
from app.services.usage_service import UsageService, get_usage_service

router = APIRouter(dependencies=[Depends(require_internal_key)])


def _require_user_id(x_user_id: str | None = Header(default=None)) -> uuid.UUID:
    try:
        return uuid.UUID(x_user_id or "")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Header 'X-User-Id' phải là UUID hợp lệ.",
        ) from exc


@router.post("/chat/messages", response_model=ApiResponse[ChatAnswerDto])
async def send_message(
    body: SendMessageRequest,
    user_id: uuid.UUID = Depends(_require_user_id),
    service: ChatService = Depends(get_chat_service),
) -> ApiResponse[ChatAnswerDto]:
    """`POST /chat/messages` — asks the bot; a missing `conversationId` starts a new
    conversation. 404 for another user's conversation, 429 over the daily limit, 503 / 504 when
    Gemini or product-service fails."""
    return ok(await service.ask(user_id, body.conversationId, body.message))


@router.get("/chat/conversations/latest", response_model=ApiResponse[ConversationDto])
async def latest_conversation(
    user_id: uuid.UUID = Depends(_require_user_id),
    service: ChatService = Depends(get_chat_service),
) -> ApiResponse[ConversationDto]:
    """`GET /chat/conversations/latest` — the caller's last conversation (last 50 messages)."""
    return ok(await service.latest_conversation(user_id))


@router.delete("/chat/conversations", response_model=ApiResponse[None])
async def erase_conversations(
    user_id: uuid.UUID = Depends(_require_user_id),
    service: ChatService = Depends(get_chat_service),
) -> ApiResponse[None]:
    """`DELETE /chat/conversations` — erases the caller's chat text and glasses preferences. The
    question and token counts stay."""
    await service.erase_conversations(user_id)
    return ok(None)


@router.get("/admin/usage", response_model=ApiResponse[UsageDto])
async def usage(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    service: UsageService = Depends(get_usage_service),
) -> ApiResponse[UsageDto]:
    """`GET /admin/usage` — questions and tokens per Vietnam day (default 30, max 90 days). No
    message text and no user id."""
    return ok(await service.usage(date_from, date_to))


@router.get("/admin/usage/users", response_model=ApiResponse[UsageUsersDto])
async def usage_by_user(
    day: date = Query(alias="date"),
    service: UsageService = Depends(get_usage_service),
) -> ApiResponse[UsageUsersDto]:
    """`GET /admin/usage/users` — who asked on one Vietnam day, most questions first (top 100).
    User ids and counts, no message text."""
    return ok(await service.usage_by_user(day))
