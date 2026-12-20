"""The ONLY data source of the chatbot: product-service's public catalog, over two GET calls
(`/products`, `/products/{id}`).

`Glasses` keeps just the fields the bot may know — name, brand, frame shape, colors, price and
stock (plus id / slug / thumbnail for the product card, which are never sent to Gemini).
Everything else in the response is dropped here.
"""
import asyncio
import logging
import time
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.core.request_id import request_id_headers

logger = logging.getLogger(__name__)

CATALOG_PAGE_SIZE = 100


class StockStatus(StrEnum):
    """All the bot and the customer get to know: the numbers stay inside chat-service."""

    IN_STOCK = "IN_STOCK"
    LOW_STOCK = "LOW_STOCK"
    OUT_OF_STOCK = "OUT_OF_STOCK"


LOW_STOCK_MAX = 3


def stock_status(stock: int | None) -> StockStatus | None:
    if stock is None:
        return None
    if stock <= 0:
        return StockStatus.OUT_OF_STOCK
    return StockStatus.LOW_STOCK if stock <= LOW_STOCK_MAX else StockStatus.IN_STOCK


class ProductServiceError(Exception):
    """product-service timed out, is unreachable or answered something unusable."""


@dataclass(frozen=True)
class Variant:
    color: str
    size: str
    price: float
    # None until read from the detail endpoint (the list endpoint has no stock).
    stock: int | None = None


@dataclass(frozen=True)
class Glasses:
    id: str
    sku: str
    name: str
    slug: str
    brand: str
    frame_shape: str
    price: float
    variants: tuple[Variant, ...]
    thumbnail_url: str | None = None

    @property
    def stock(self) -> int | None:
        if any(variant.stock is None for variant in self.variants):
            return None
        return sum(variant.stock or 0 for variant in self.variants)

    @property
    def colors(self) -> list[str]:
        return list(dict.fromkeys(variant.color for variant in self.variants))


class IProductClient(Protocol):
    async def list_catalog(self) -> list[Glasses]:
        """Every published product, without stock (cached `CATALOG_TTL_SECONDS`)."""

    async def with_stock(self, products: list[Glasses]) -> list[Glasses]:
        """The same products re-read with live price and stock. One that cannot be read keeps
        `stock = None`; one that is no longer on sale is left out."""


class HttpxProductClient:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.PRODUCT_SERVICE_URL
        self._timeout = settings.PRODUCT_SERVICE_TIMEOUT_SECONDS
        self._ttl = settings.CATALOG_TTL_SECONDS
        self._catalog: list[Glasses] | None = None
        self._expires_at = 0.0
        self._lock = asyncio.Lock()

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, headers=request_id_headers()
        )

    async def list_catalog(self) -> list[Glasses]:
        async with self._lock:
            if self._catalog is None or time.monotonic() >= self._expires_at:
                self._catalog = await self._fetch_catalog()
                self._expires_at = time.monotonic() + self._ttl
            return self._catalog

    async def _fetch_catalog(self) -> list[Glasses]:
        products: dict[str, Glasses] = {}
        page, total_pages = 1, 1
        try:
            async with self._client() as client:
                while page <= total_pages:
                    response = await client.get(
                        "/products", params={"page": page, "limit": CATALOG_PAGE_SIZE}
                    )
                    response.raise_for_status()
                    body = response.json()
                    for item in body["data"]:
                        product = _parse(item)
                        products.setdefault(product.id, product)
                    total_pages = int(body["meta"]["totalPages"])
                    page += 1
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise ProductServiceError(f"cannot read the catalog: {exc!r}") from exc
        return list(products.values())

    async def with_stock(self, products: list[Glasses]) -> list[Glasses]:
        async with self._client() as client:
            found = await asyncio.gather(*(self._read_one(client, item) for item in products))
        return [product for product in found if product is not None]

    async def _read_one(self, client: httpx.AsyncClient, product: Glasses) -> Glasses | None:
        try:
            response = await client.get(f"/products/{product.id}")
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return _parse(response.json()["data"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            logger.warning("Cannot read the stock of product %s: %r", product.id, exc)
            return replace(
                product, variants=tuple(replace(v, stock=None) for v in product.variants)
            )


def _parse(item: dict[str, Any]) -> Glasses:
    price = float(item["basePrice"])
    images = [image for image in item.get("images") or [] if image.get("imageUrl")]
    thumbnail = next((image for image in images if image.get("isThumbnail")), None) or (
        images[0] if images else None
    )
    return Glasses(
        id=item["id"],
        sku=item["sku"],
        name=item["name"],
        slug=item["slug"],
        brand=item["brand"]["name"],
        frame_shape=item["frameShape"],
        price=price,
        variants=tuple(
            Variant(
                color=variant["color"],
                size=variant["size"],
                price=price + float(variant.get("extraPrice") or 0),
                stock=variant.get("stock"),
            )
            for variant in item.get("variants") or []
        ),
        thumbnail_url=thumbnail["imageUrl"] if thumbnail else None,
    )


@lru_cache
def get_product_client() -> HttpxProductClient:
    return HttpxProductClient(get_settings())
