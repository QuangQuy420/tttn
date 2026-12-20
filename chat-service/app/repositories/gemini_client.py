"""REST client to the Gemini API (`models/{model}:generateContent`).

The key goes in the `x-goog-api-key` header, never in the URL (URLs end up in logs). Neither
the prompt nor the answer is logged.
"""
import asyncio
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal, Protocol

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

# AUTO = the model decides, ANY = it must call a function, NONE = it must answer with text.
FunctionMode = Literal["AUTO", "ANY", "NONE"]

_RETRY_STATUSES = {500, 503}
_RETRY_DELAY_SECONDS = 1.0
_SAFETY_SETTINGS = [
    {"category": f"HARM_CATEGORY_{category}", "threshold": "BLOCK_MEDIUM_AND_ABOVE"}
    for category in ("HARASSMENT", "HATE_SPEECH", "SEXUALLY_EXPLICIT", "DANGEROUS_CONTENT")
]


class GeminiError(Exception):
    """Gemini is unreachable, timed out or refused the request."""


class GeminiQuotaError(GeminiError):
    """429 — the (free) quota per minute or per day is used up."""


class GeminiKeyError(GeminiError):
    """No key, or a key Gemini rejects."""


@dataclass(frozen=True)
class FunctionCall:
    name: str
    args: dict[str, Any]
    id: str | None = None


@dataclass(frozen=True)
class GeminiReply:
    # The model's `content` exactly as received. It is sent back unchanged with the function
    # results, because Gemini 3 puts a `thoughtSignature` in it.
    content: dict[str, Any]
    text: str
    function_calls: list[FunctionCall] = field(default_factory=list)
    prompt_tokens: int = 0
    output_tokens: int = 0


class IGeminiClient(Protocol):
    async def generate(
        self,
        system_instruction: str,
        contents: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
        function_mode: FunctionMode = "AUTO",
    ) -> GeminiReply:
        """One `generateContent` call. Raises `GeminiError` (or a subclass)."""


class HttpxGeminiClient:
    def __init__(self, settings: Settings) -> None:
        self._key = settings.GEMINI_API_KEY.get_secret_value().strip()
        self._url = f"{settings.GEMINI_BASE_URL}/models/{settings.GEMINI_MODEL}:generateContent"
        self._timeout = settings.GEMINI_TIMEOUT_SECONDS
        self._max_output_tokens = settings.GEMINI_MAX_OUTPUT_TOKENS

    async def generate(
        self,
        system_instruction: str,
        contents: list[dict[str, Any]],
        function_declarations: list[dict[str, Any]],
        function_mode: FunctionMode = "AUTO",
    ) -> GeminiReply:
        if not self._key:
            raise GeminiKeyError("GEMINI_API_KEY is empty")
        body = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            # Only our own functions: no Google Search grounding, so no web content.
            "tools": [{"functionDeclarations": function_declarations}],
            "toolConfig": {"functionCallingConfig": {"mode": function_mode}},
            "safetySettings": _SAFETY_SETTINGS,
            "generationConfig": {"maxOutputTokens": self._max_output_tokens},
        }
        return _parse(await self._post(body))

    async def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        response = await self._post_once(body)
        if response.status_code in _RETRY_STATUSES:
            await asyncio.sleep(_RETRY_DELAY_SECONDS)
            response = await self._post_once(body)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise GeminiError("Gemini answered invalid JSON") from exc

        status, reason = _error_of(response)
        logger.warning("Gemini answered %d %s", response.status_code, status)
        if response.status_code == 429:
            raise GeminiQuotaError(status)
        # A bad key is 400 INVALID_ARGUMENT with reason API_KEY_INVALID, or 401 / 403.
        if response.status_code in (401, 403) or reason == "API_KEY_INVALID":
            raise GeminiKeyError(status)
        raise GeminiError(f"Gemini answered {response.status_code} {status}")

    async def _post_once(self, body: dict[str, Any]) -> httpx.Response:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                return await client.post(
                    self._url, json=body, headers={"x-goog-api-key": self._key}
                )
        except httpx.HTTPError as exc:
            raise GeminiError(f"Gemini unreachable: {type(exc).__name__}") from exc


def _error_of(response: httpx.Response) -> tuple[str, str | None]:
    """`(error.status, first details[].reason)` of a Google error body. The message is left
    out: it can quote the request."""
    try:
        error = response.json()["error"]
        reasons = [detail["reason"] for detail in error.get("details", []) if "reason" in detail]
        return str(error.get("status", "")), reasons[0] if reasons else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", None


def _parse(body: dict[str, Any]) -> GeminiReply:
    usage = body.get("usageMetadata") or {}
    # No candidate = the prompt itself was blocked (`promptFeedback.blockReason`): empty text.
    candidates = body.get("candidates") or [{}]
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return GeminiReply(
        content={"role": "model", "parts": parts},
        text="".join(
            part["text"] for part in parts if "text" in part and not part.get("thought")
        ).strip(),
        function_calls=[
            FunctionCall(
                name=part["functionCall"].get("name", ""),
                args=part["functionCall"].get("args") or {},
                id=part["functionCall"].get("id"),
            )
            for part in parts
            if "functionCall" in part
        ],
        prompt_tokens=usage.get("promptTokenCount", 0) + usage.get("toolUsePromptTokenCount", 0),
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )


@lru_cache
def get_gemini_client() -> HttpxGeminiClient:
    return HttpxGeminiClient(get_settings())
