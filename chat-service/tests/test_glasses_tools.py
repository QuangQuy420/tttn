import asyncio

import pytest

from app.repositories.gemini_client import FunctionCall
from app.services.glasses_tools import GlassesTools
from tests.conftest import FakeProductClient


def run(function: str, args: dict | None = None):
    async def scenario():
        client = FakeProductClient()
        tools = GlassesTools(client, await client.list_catalog())
        return await tools.run(FunctionCall(function, args or {}))

    return asyncio.run(scenario())


@pytest.mark.parametrize(
    ("args", "codes"),
    [
        ({}, ["SQ-1", "SQ-2", "RD-1"]),
        ({"frame_shape": "SQUARE"}, ["SQ-1", "SQ-2"]),
        ({"brand": "ray-ban"}, ["SQ-2", "RD-1"]),
        ({"color": "den"}, ["SQ-1", "SQ-2"]),
        ({"max_price": 600_000}, ["SQ-1", "RD-1"]),
        ({"min_price": 600_000}, ["SQ-2"]),
        ({"name": "luna"}, ["RD-1"]),
        ({"sort": "price_asc"}, ["RD-1", "SQ-1", "SQ-2"]),
        ({"in_stock_only": True}, ["SQ-1", "RD-1"]),
        ({"color": "Tím"}, []),
        # Wrong types from the model are ignored, not a crash.
        ({"max_price": "rẻ", "brand": 5}, ["SQ-1", "SQ-2", "RD-1"]),
    ],
)
def test_search(args, codes):
    assert [item["code"] for item in run("search_glasses", args)["glasses"]] == codes


def test_results_hold_only_the_allowed_fields():
    assert set(run("search_glasses")["glasses"][0]) == {
        "code",
        "name",
        "brand",
        "frame_shape",
        "colors",
        "price_vnd",
        "availability",
    }


def test_detail_has_price_and_stock_per_variant():
    result = run("get_glasses_detail", {"code": "sq-1"})
    assert result["availability"] == "còn hàng"
    assert result["variants"][1] == {
        "color": "Đen",
        "size": "L",
        "price_vnd": 690_000,
        "availability": "hết hàng",
    }


def test_detail_accepts_a_name():
    assert run("get_glasses_detail", {"code": "Halden"})["code"] == "SQ-1"


def test_unknown_code_and_unknown_function():
    assert "error" in run("get_glasses_detail", {"code": "NOPE"})
    assert "error" in run("get_customer_orders", {"userId": "1"})
