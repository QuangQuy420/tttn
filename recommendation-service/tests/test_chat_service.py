"""Unit tests for `ChatService.chat` (`POST /chat`, plan 2026-12-20 T1–T5).

Both boundaries are small fakes: the product client (`list_catalog`) and the Gemini client
(`is_configured` + `generate`). No network — the real Gemini API is never called.
"""
import asyncio
import json

from app.core.config import Settings
from app.schemas.chat import ChatMessage, ChatRequest
from app.schemas.recommend import (
    BrandSummaryDto,
    CatalogProductDto,
    CatalogVariantDto,
    ProductImageDto,
)
from app.services.chat_service import ChatService

_SETTINGS = Settings(CHAT_CATALOG_MAX_PRODUCTS=200, CHAT_MAX_PRODUCTS=4)


def _pid(n: int) -> str:
    return f"00000000-0000-0000-0000-00000000000{n}"


def _product(n: int) -> CatalogProductDto:
    return CatalogProductDto(
        id=_pid(n),
        sku=f"SKU-{n}",
        name=f"Gọng {n}",
        slug=f"gong-{n}",
        frameShape="SQUARE",
        genderTarget="UNISEX",
        materialType="ACETATE",
        basePrice=1_000_000.0 + n,
        brand=BrandSummaryDto(id=f"brand-{n}", name=f"Brand {n}", logoUrl=None),
        images=[
            ProductImageDto(
                id=f"img-{n}",
                variantId=None,
                imageUrl=f"http://img/{n}.jpg",
                isThumbnail=True,
                sortOrder=0,
            )
        ],
        faceShapes=[],
        variants=[CatalogVariantDto(color="black")],
    )


_CATALOG = [_product(n) for n in range(1, 7)]


class _FakeProductClient:
    def __init__(self, catalog: list[CatalogProductDto]) -> None:
        self._catalog = catalog

    async def list_catalog(self) -> list[CatalogProductDto]:
        return list(self._catalog)


class _FakeGeminiClient:
    def __init__(self, answer: str) -> None:
        self._answer = answer
        self.calls: list[tuple[str, list[tuple[str, str]]]] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def generate(self, system_instruction: str, contents: list[tuple[str, str]]) -> str:
        self.calls.append((system_instruction, contents))
        return self._answer


def _request(*messages: tuple[str, str]) -> ChatRequest:
    return ChatRequest(messages=[ChatMessage(role=r, content=c) for r, c in messages])


def test_chat_returns_the_reply_and_the_mapped_catalog_products_AC2_AC3() -> None:
    answer = json.dumps(
        {"reply": "Mặt tròn hợp gọng vuông, bạn xem thử nhé.", "productIds": [_pid(2), _pid(1)]}
    )
    gemini = _FakeGeminiClient(answer)
    service = ChatService(_FakeProductClient(_CATALOG), gemini, _SETTINGS)

    response = asyncio.run(
        service.chat(
            _request(
                ("user", "Chào shop"),
                ("assistant", "Chào bạn, mình giúp gì được?"),
                ("user", "Mặt tròn nên đeo gọng gì?"),
            )
        )
    )

    assert response.success is True
    assert response.data.reply == "Mặt tròn hợp gọng vuông, bạn xem thử nhé."
    assert [p.id for p in response.data.products] == [_pid(2), _pid(1)]
    card = response.data.products[0].model_dump(mode="json")
    assert card == {
        "id": _pid(2),
        "sku": "SKU-2",
        "name": "Gọng 2",
        "slug": "gong-2",
        "frameShape": "SQUARE",
        "basePrice": 1_000_002.0,
        "brand": {"id": "brand-2", "name": "Brand 2", "logoUrl": None},
        "images": [
            {
                "id": "img-2",
                "variantId": None,
                "imageUrl": "http://img/2.jpg",
                "isThumbnail": True,
                "sortOrder": 0,
                "kind": "GALLERY",
            }
        ],
    }
    # One Gemini call: the catalog ids are in the prompt; `assistant` is sent as `model`.
    assert len(gemini.calls) == 1
    system_instruction, contents = gemini.calls[0]
    assert all(product.id in system_instruction for product in _CATALOG)
    assert contents == [
        ("user", "Chào shop"),
        ("model", "Chào bạn, mình giúp gì được?"),
        ("user", "Mặt tròn nên đeo gọng gì?"),
    ]


def test_chat_drops_unknown_and_duplicate_ids_and_caps_products_at_4_AC4() -> None:
    answer = json.dumps(
        {
            "reply": "Đây là vài mẫu phù hợp.",
            "productIds": [
                "not-in-catalog",
                _pid(5),
                _pid(5),
                _pid(3),
                "00000000-0000-0000-0000-000000000999",
                _pid(1),
                _pid(6),
                _pid(2),
            ],
        }
    )
    service = ChatService(_FakeProductClient(_CATALOG), _FakeGeminiClient(answer), _SETTINGS)

    response = asyncio.run(service.chat(_request(("user", "Gợi ý giúp mình vài mẫu"))))

    assert [p.id for p in response.data.products] == [_pid(5), _pid(3), _pid(1), _pid(6)]
