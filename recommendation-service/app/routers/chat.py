"""`POST /chat` — AI eyewear consultant (Gemini). Thin router, no business logic.

Validates the body (Pydantic → 400 `VALIDATION_FAILED`), delegates to `ChatService` via
`Depends`, and maps Gemini / product-service errors to clear HTTP statuses instead of an
unhandled 500 — same mapping style as `app/routers/recommend.py`.
"""
from fastapi import APIRouter, Depends, HTTPException, status

from app.repositories.gemini_client import (
    LlmBadResponseError,
    LlmNotConfiguredError,
    LlmTimeoutError,
    LlmUnavailableError,
)
from app.repositories.product_client import (
    ProductServiceTimeoutError,
    ProductServiceUnavailableError,
)
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.common import ApiResponse
from app.services.chat_service import ChatService, get_chat_service

router = APIRouter()


@router.post("/chat", response_model=ApiResponse[ChatResponse])
async def chat(
    request: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ApiResponse[ChatResponse]:
    """`POST /chat` — one AI consultant reply + up to `CHAT_MAX_PRODUCTS` catalog products.
    Access: anonymous (gateway `OptionalJwtGuard`; no user data is used). Reads: catalog via
    Redis `rec:catalog:v1` (product-service on a miss). Calls: Gemini `generateContent`
    (no `X-Request-Id`). Stores nothing. 503 chat not configured / Gemini unreachable or 429,
    504 Gemini or product-service timeout, 502 other Gemini error or bad answer."""
    try:
        return await service.chat(request)
    except (LlmTimeoutError, ProductServiceTimeoutError) as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)
        ) from exc
    except (
        LlmNotConfiguredError,
        LlmUnavailableError,
        ProductServiceUnavailableError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except LlmBadResponseError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
