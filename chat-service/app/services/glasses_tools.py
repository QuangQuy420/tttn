"""The bot's functions (Gemini function calling). All are read-only and only know glasses (name,
brand, frame shape, color, price, in stock or not) and the shop's own policy text. Nothing here
takes a user id, so no prompt can make the bot read customer data. Stock numbers are never sent.

Gemini only *asks* for a call; this class runs it. Arguments come from the model, so they are
treated as untrusted input: unknown functions and bad values give an error or empty result.
"""
import json
from typing import Any

from app.core.text import fold
from app.repositories.gemini_client import FunctionCall
from app.repositories.product_client import Glasses, IProductClient, StockStatus, stock_status
from app.services.budget import BUDGET_TOLERANCE
from app.services.shop_policy import durations_in, policy_for_gemini

MAX_RESULTS = 5

FRAME_SHAPE_LABELS: dict[str, str] = {
    "ROUND": "Gọng tròn",
    "SQUARE": "Gọng vuông",
    "OVAL": "Oval",
    "CAT_EYE": "Mắt mèo",
    "AVIATOR": "Phi công",
    "RECTANGLE": "Chữ nhật",
    "WAYFARER": "Wayfarer",
    "RIMLESS": "Không viền",
}

STOCK_STATUS_LABELS: dict[StockStatus, str] = {
    StockStatus.IN_STOCK: "còn hàng",
    StockStatus.LOW_STOCK: "sắp hết",
    StockStatus.OUT_OF_STOCK: "hết hàng",
}

FUNCTION_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "search_glasses",
        "description": (
            "Tìm kính đang bán theo giá, dáng gọng, màu, hãng hoặc tên. Trả về tối đa "
            f"{MAX_RESULTS} kính kèm giá và tình trạng còn hàng."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "name": {"type": "STRING", "description": "Một phần tên kính"},
                "frame_shape": {"type": "STRING", "enum": list(FRAME_SHAPE_LABELS)},
                "color": {"type": "STRING", "description": "Màu tiếng Việt, ví dụ: Đen"},
                "brand": {"type": "STRING", "description": "Tên hãng"},
                "min_price": {"type": "NUMBER", "description": "Giá thấp nhất (VND)"},
                "max_price": {"type": "NUMBER", "description": "Ngân sách của khách (VND)"},
                "in_stock_only": {"type": "BOOLEAN", "description": "Chỉ lấy kính còn hàng"},
                "sort": {"type": "STRING", "enum": ["price_asc", "price_desc"]},
            },
        },
    },
    {
        "name": "get_glasses_detail",
        "description": "Xem giá và tình trạng còn hàng của từng màu, từng size của một kính.",
        "parameters": {
            "type": "OBJECT",
            "properties": {"code": {"type": "STRING", "description": "Mã kính"}},
            "required": ["code"],
        },
    },
    {
        "name": "get_shop_policy",
        "description": (
            "Chính sách của cửa hàng: bảo hành, đổi trả. Một chính sách chung cho mọi hãng."
        ),
    },
]


class GlassesTools:
    """One instance per question: `seen` collects the products read for it (by sku)."""

    def __init__(
        self, product_client: IProductClient, catalog: list[Glasses], budget: int | None = None
    ) -> None:
        self._product_client = product_client
        self.catalog = catalog
        # Read from the question by code; wins over the price filters Gemini chooses.
        self._budget = budget
        self.seen: dict[str, Glasses] = {}
        # Every duration ("12 tháng") in the policy text read for this question, in days.
        self.policy_durations: set[int] = set()

    async def run(self, call: FunctionCall) -> dict[str, Any]:
        if call.name == "search_glasses":
            return await self._search(call.args)
        if call.name == "get_glasses_detail":
            return await self._detail(call.args)
        if call.name == "get_shop_policy":
            return self.read_policy()
        return {"error": "Không có hàm này."}

    def read_policy(self) -> dict[str, Any]:
        policy = policy_for_gemini()
        self.policy_durations |= durations_in(json.dumps(policy, ensure_ascii=False))
        return policy

    async def _search(self, args: dict[str, Any]) -> dict[str, Any]:
        matches = self._filter(args)
        sort = args.get("sort")
        if sort not in ("price_asc", "price_desc") and self._budget is not None:
            # Closest to what the customer wants to spend first.
            sort = "price_desc"
        if sort in ("price_asc", "price_desc"):
            matches.sort(key=lambda item: item.price, reverse=sort == "price_desc")
        # The catalog has no stock, so read a few more than needed when filtering on it.
        in_stock_only = args.get("in_stock_only") is True
        products = await self._read(matches[: MAX_RESULTS * 2 if in_stock_only else MAX_RESULTS])
        if in_stock_only:
            products = [item for item in products if item.stock]
        return {
            "total_matches": len(matches),
            "glasses": [_summary(item) for item in products[:MAX_RESULTS]],
        }

    def _filter(self, args: dict[str, Any], use_budget: bool = True) -> list[Glasses]:
        name, color, brand = (_text(args.get(key)) for key in ("name", "color", "brand"))
        shape = args.get("frame_shape")
        low, high = _number(args.get("min_price")), _number(args.get("max_price"))
        if use_budget and self._budget is not None:
            low, high = None, self._budget
        if high is not None:
            high += BUDGET_TOLERANCE
        return [
            item
            for item in self.catalog
            if (not name or set(name.split()) <= set(fold(item.name).split()))
            and (not brand or brand in fold(item.brand))
            and (not color or any(f" {color} " in f" {fold(value)} " for value in item.colors))
            and (not shape or item.frame_shape == shape)
            and (low is None or item.price >= low)
            and (high is None or item.price <= high)
        ]

    async def _detail(self, args: dict[str, Any]) -> dict[str, Any]:
        code = str(args.get("code", "")).strip().upper()
        found = [item for item in self.catalog if item.sku.upper() == code]
        if not found and code:
            # Customers know names, not codes: "Carrera CA7252" arrives here as the code.
            found = self._filter({"name": code}, use_budget=False)[:1]
        products = await self._read(found)
        if not products:
            return {"error": "Không có kính mã này."}
        return {
            **_summary(products[0]),
            "variants": [
                {
                    "color": variant.color,
                    "size": variant.size,
                    "price_vnd": round(variant.price),
                    "availability": _availability(variant.stock),
                }
                for variant in products[0].variants
            ],
        }

    async def _read(self, products: list[Glasses]) -> list[Glasses]:
        fresh = await self._product_client.with_stock(products)
        self.seen.update({item.sku: item for item in fresh})
        return fresh


def _summary(item: Glasses) -> dict[str, Any]:
    """What Gemini sees of one product."""
    return {
        "code": item.sku,
        "name": item.name,
        "brand": item.brand,
        "frame_shape": FRAME_SHAPE_LABELS.get(item.frame_shape, item.frame_shape),
        "colors": item.colors,
        "price_vnd": round(item.price),
        "availability": _availability(item.stock),
    }


def _availability(stock: int | None) -> str:
    status = stock_status(stock)
    return STOCK_STATUS_LABELS[status] if status else "chưa kiểm tra được"


def _text(value: Any) -> str:
    return fold(value) if isinstance(value, str) else ""


def _number(value: Any) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
