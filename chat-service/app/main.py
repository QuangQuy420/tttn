"""FastAPI entrypoint — logging, routers and envelope exception handlers."""
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.errors import ChatError
from app.core.request_id import RequestIdMiddleware, configure_logging
from app.db.session import get_engine
from app.repositories.chat_repository import get_chat_repository
from app.routers.chat import router as chat_router
from app.schemas.common import error_body
from app.services.retention import run_forever

logger = logging.getLogger(__name__)

_ERROR_CODE_BY_STATUS: dict[int, str] = {
    400: "BAD_REQUEST",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if not get_settings().GEMINI_API_KEY.get_secret_value().strip():
        logger.warning("GEMINI_API_KEY is empty — the chat answers 503 until it is set")
    retention = asyncio.create_task(run_forever(get_settings(), get_chat_repository()))
    yield
    retention.cancel()
    if get_engine.cache_info().currsize:
        await get_engine().dispose()


configure_logging()

app = FastAPI(title="chat-service", lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)
app.include_router(chat_router)


@app.get("/health")
async def health() -> dict:
    """`GET /health` — liveness check."""
    return {"status": "ok"}


@app.exception_handler(ChatError)
async def chat_error_handler(request: Request, exc: ChatError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=error_body(exc.message, exc.code))


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _ERROR_CODE_BY_STATUS.get(exc.status_code, "INTERNAL_ERROR")
    return JSONResponse(status_code=exc.status_code, content=error_body(str(exc.detail), code))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"] if part != "body"),
            "message": error["msg"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=400,
        content=error_body("Dữ liệu không hợp lệ.", "VALIDATION_FAILED", details),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content=error_body("Lỗi hệ thống, vui lòng thử lại sau.", "INTERNAL_ERROR"),
    )
