"""REST client to the Gemini API (`models.generateContent`) — interface + `httpx`-backed
implementation, modelled on `product_client.py`.

One non-streaming call per chat message:
`POST {GEMINI_BASE_URL}/models/{GEMINI_MODEL}:generateContent` with the API key in the `x-goog-api-key` header (never in the URL, so it cannot end up in logs),
a system instruction, the conversation as `contents` (roles `user` / `model`) and JSON output
(`generationConfig.responseMimeType = application/json`). Returns the model's raw text; the
caller parses it.

External call: it does NOT carry `X-Request-Id` and sends no user id / profile data — only
the system instruction and the chat text. Every failure becomes a typed error so the router
can answer 503 / 504 / 502 instead of an unhandled 500.
"""
import logging
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

GEMINI_ROLE_USER = "user"
GEMINI_ROLE_MODEL = "model"


class LlmError(Exception):
    """Base class for errors raised when talking to the Gemini API."""


class LlmNotConfiguredError(LlmError):
    """`GEMINI_API_KEY` or `GEMINI_MODEL` is empty — chat is disabled."""


class LlmTimeoutError(LlmError):
    """Gemini did not answer within `GEMINI_TIMEOUT_SECONDS`."""


class LlmUnavailableError(LlmError):
    """Gemini is unreachable (network error) or rejected the call with 429 (quota)."""


class LlmBadResponseError(LlmError):
    """Gemini answered with another error status or a body without generated text."""


class IGeminiClient(Protocol):
    @property
    def is_configured(self) -> bool:
        """True when both the API key and the model name are set."""

    async def generate(self, system_instruction: str, contents: list[tuple[str, str]]) -> str:
        """The model's text for `contents` (`(role, text)` pairs, role `user` / `model`,
        oldest first). Raises `LlmNotConfiguredError`, `LlmTimeoutError`,
        `LlmUnavailableError` or `LlmBadResponseError`."""


class HttpxGeminiClient:
    """`httpx`-backed `IGeminiClient`."""

    def __init__(self, settings: Settings) -> None:
        # Stripped so whitespace-only values count as "not configured"; AI Studio lists models
        # as `models/<name>`, which would otherwise build `/models/models/...`.
        self._api_key = settings.GEMINI_API_KEY.strip()
        self._model = settings.GEMINI_MODEL.strip().removeprefix("models/")
        self._base_url = settings.GEMINI_BASE_URL
        self._timeout = settings.GEMINI_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._model)

    async def generate(self, system_instruction: str, contents: list[tuple[str, str]]) -> str:
        if not self.is_configured:
            raise LlmNotConfiguredError("Tính năng tư vấn AI chưa được cấu hình.")

        body = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": [{"role": role, "parts": [{"text": text}]} for role, text in contents],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                headers={"x-goog-api-key": self._api_key},
            ) as client:
                response = await client.post(f"/models/{self._model}:generateContent", json=body)
        except httpx.TimeoutException as exc:
            logger.warning("Gemini API timed out after %ss", self._timeout)
            raise LlmTimeoutError("Dịch vụ AI không phản hồi kịp thời.") from exc
        except httpx.HTTPError as exc:
            logger.warning("Gemini API unreachable: %s", type(exc).__name__)
            raise LlmUnavailableError("Không thể kết nối tới dịch vụ AI.") from exc

        if response.status_code == 429:
            logger.warning("Gemini API rate limit / quota reached (429)")
            raise LlmUnavailableError("Dịch vụ AI đang quá tải, vui lòng thử lại sau.")
        if response.status_code != 200:
            logger.warning(
                "Gemini API returned %d: %s", response.status_code, _error_message(response)
            )
            raise LlmBadResponseError(f"Dịch vụ AI trả về lỗi: {response.status_code}.")

        try:
            return _candidate_text(response.json())
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            logger.warning("Gemini API returned an unexpected body: %r", exc)
            raise LlmBadResponseError("Dịch vụ AI trả về dữ liệu không hợp lệ.") from exc


def _candidate_text(body: dict[str, Any]) -> str:
    """Joined text parts of the first candidate (thought parts skipped). Raises `ValueError`
    when there is no text (e.g. the prompt or the answer was blocked)."""
    parts = body["candidates"][0]["content"]["parts"]
    text = "".join(
        part["text"]
        for part in parts
        if isinstance(part.get("text"), str) and not part.get("thought")
    )
    if not text.strip():
        raise ValueError(
            f"no text in candidate (finishReason={body['candidates'][0].get('finishReason')})"
        )
    return text


def _error_message(response: httpx.Response) -> str:
    """Google's `error.message` for logs (short), or the status text."""
    try:
        return str(response.json()["error"]["message"])[:200]
    except (ValueError, KeyError, TypeError):
        return response.reason_phrase


@lru_cache
def get_gemini_client() -> HttpxGeminiClient:
    """FastAPI `Depends` provider — single shared client instance per process."""
    return HttpxGeminiClient(get_settings())
