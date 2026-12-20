"""Env defaults set before any `app` module builds `Settings`, and in-memory stand-ins for the
database, product-service and Gemini — no test needs the network."""
import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://app:app@localhost:5432/chat_db")
os.environ["INTERNAL_API_KEY"] = "test-internal-key"
# Forced: a local `.env` may hold a real key, and no test may ever call Gemini.
os.environ["GEMINI_API_KEY"] = ""

import uuid  # noqa: E402
from dataclasses import replace  # noqa: E402

import pytest  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.db.models import ChatConversation, ChatRole, ChatStatus  # noqa: E402
from app.repositories.gemini_client import FunctionCall, GeminiReply  # noqa: E402
from app.repositories.product_client import Glasses, Variant  # noqa: E402


def make_glasses(sku: str, name: str, shape: str, price: float, color: str, brand: str, stock: int):
    return Glasses(
        id=f"id-{sku}",
        sku=sku,
        name=name,
        slug=name.lower().replace(" ", "-"),
        brand=brand,
        frame_shape=shape,
        price=price,
        variants=(
            Variant(color, "M", price, stock),
            Variant(color, "L", price + 100_000, 0),
        ),
    )


LIVE = [
    make_glasses("SQ-1", "Halden Square", "SQUARE", 590_000, "Đen", "EyeBuyDirect", 5),
    make_glasses("SQ-2", "Boston Square", "SQUARE", 1_290_000, "Xanh đen", "Ray-Ban", 0),
    make_glasses("RD-1", "Luna Round", "ROUND", 450_000, "Vàng", "Ray-Ban", 8),
]


class FakeProductClient:
    def __init__(self, live: list[Glasses] | None = None) -> None:
        self.live = LIVE if live is None else live

    async def list_catalog(self) -> list[Glasses]:
        return [
            replace(item, variants=tuple(replace(v, stock=None) for v in item.variants))
            for item in self.live
        ]

    async def with_stock(self, products: list[Glasses]) -> list[Glasses]:
        by_id = {item.id: item for item in self.live}
        return [by_id[item.id] for item in products if item.id in by_id]


class FakeGeminiClient:
    """Answers with the scripted replies in order (an exception is raised) and keeps what it was
    sent."""

    def __init__(self, *script) -> None:
        self._script = list(script)
        self.requests: list[dict] = []

    async def generate(
        self, system_instruction, contents, function_declarations, function_mode="AUTO"
    ):
        self.requests.append(
            {
                "system": system_instruction,
                "contents": contents,
                "functions": function_declarations,
                "function_mode": function_mode,
            }
        )
        reply = self._script.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class FakeChatRepository:
    def __init__(self) -> None:
        self.conversations: dict[uuid.UUID, ChatConversation] = {}
        self.messages = []
        self.preferences = {}

    async def get_conversation(self, user_id, conversation_id):
        own = [c for c in self.conversations.values() if c.user_id == user_id]
        if conversation_id is not None:
            own = [c for c in own if c.id == conversation_id]
        return max(own, key=lambda c: c.updated_at, default=None)

    async def list_messages(self, conversation_id, limit, only_ok=False):
        found = [
            m
            for m in self.messages
            if m.conversation_id == conversation_id and (not only_ok or m.status == ChatStatus.OK)
        ]
        return found[-limit:]

    async def get_preferences(self, user_id, since):
        data, updated_at = self.preferences.get(user_id, ({}, since))
        return data if updated_at >= since else {}

    async def save_preferences(self, user_id, data, now):
        self.preferences[user_id] = (data, now)

    async def erase_user(self, user_id):
        self.preferences.pop(user_id, None)
        self.messages = [
            m for m in self.messages if self.conversations[m.conversation_id].user_id != user_id
        ]

    async def count_questions_since(self, user_id, since):
        return sum(
            1
            for m in self.messages
            if m.role == ChatRole.ASSISTANT
            and m.gemini_calls > 0
            and self.conversations[m.conversation_id].user_id == user_id
        )

    async def save_turn(self, user_id, conversation_id, turn):
        now = turn[-1].created_at
        self.conversations[conversation_id] = ChatConversation(
            id=conversation_id, user_id=user_id, created_at=now, updated_at=now
        )
        self.messages.extend(turn)

    async def usage_by_day(self, start, end):
        return []


def text_reply(text: str, prompt_tokens: int = 100, output_tokens: int = 20) -> GeminiReply:
    return GeminiReply(
        content={"role": "model", "parts": [{"text": text}]},
        text=text,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
    )


def call_reply(name: str, args: dict, call_id: str | None = "call-1") -> GeminiReply:
    return GeminiReply(
        content={
            "role": "model",
            "parts": [{"functionCall": {"name": name, "args": args}, "thoughtSignature": "sig"}],
        },
        text="",
        function_calls=[FunctionCall(name, args, call_id)],
        prompt_tokens=80,
        output_tokens=10,
    )


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)
