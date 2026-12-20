import asyncio
import uuid

import pytest

from app.repositories.gemini_client import FunctionCall
from app.services.answer_check import replace_unknown_prices
from app.services.budget import find_budget
from app.services.chat_service import ChatService
from app.services.glasses_tools import GlassesTools
from tests.conftest import (
    FakeChatRepository,
    FakeGeminiClient,
    FakeProductClient,
    call_reply,
    make_glasses,
    text_reply,
)


@pytest.mark.parametrize(
    ("question", "budget"),
    [
        ("Giá kính nào 2tr", 2_000_000),
        ("tui có 2 triệu", 2_000_000),
        ("dưới 2.000.000đ", 2_000_000),
        ("tầm 2000k", 2_000_000),
        ("khoảng 2000000", 2_000_000),
        ("kính 900k", 900_000),
        ("1.5tr thôi", 1_500_000),
        ("1,5 triệu", 1_500_000),
        ("2tr5", 2_500_000),
        ("1tr500", 1_500_000),
        ("2 triệu rưỡi", 2_500_000),
        ("hai triệu", 2_000_000),
        ("2 trieu", 2_000_000),
        ("500 nghìn", 500_000),
        ("từ 1 triệu đến 2 triệu", 2_000_000),
        ("500k-1tr", 1_000_000),
        ("trên 2 triệu", None),
        ("từ 3 triệu trở lên", None),
        ("2 triệu trở lên", None),
        ("2 kính tròn", None),
        ("Gucci GG1170O còn 5 chiếc không", None),
        ("bảo hành 12 tháng", None),
    ],
)
def test_find_budget(question, budget):
    assert find_budget(question) == budget


SHOP = [
    make_glasses("A-1", "Alpha", "SQUARE", 1_000_000, "Đen", "Prada", 3),
    make_glasses("B-1", "Bravo", "SQUARE", 1_990_000, "Đen", "Prada", 3),
    make_glasses("C-1", "Charlie", "ROUND", 2_100_000, "Đen", "Prada", 3),
    make_glasses("D-1", "Delta", "ROUND", 2_110_000, "Đen", "Prada", 3),
]


@pytest.mark.parametrize(
    ("budget", "args", "codes"),
    [
        # What Gemini really sent for "Giá kính nào 2tr": exactly 2,000,000.
        (2_000_000, {"min_price": 2e6, "max_price": 2e6}, ["C-1", "B-1", "A-1"]),
        (2_000_000, {"sort": "price_asc"}, ["A-1", "B-1", "C-1"]),
        (2_000_000, {"frame_shape": "SQUARE"}, ["B-1", "A-1"]),
        (None, {"max_price": 2e6}, ["A-1", "B-1", "C-1"]),
        (None, {"min_price": 2e6}, ["C-1", "D-1"]),
    ],
)
def test_search_within_the_budget(budget, args, codes):
    async def search():
        client = FakeProductClient(SHOP)
        tools = GlassesTools(client, await client.list_catalog(), budget)
        return await tools.run(FunctionCall("search_glasses", args))

    assert [item["code"] for item in asyncio.run(search())["glasses"]] == codes


def test_budget_question_always_searches(settings):
    gemini = FakeGeminiClient(
        call_reply("search_glasses", {"min_price": 2e6, "max_price": 2e6}),
        text_reply("Với 2.000.000đ, bạn thử Bravo [[B-1]] giá 1.990.000đ."),
    )
    service = ChatService(settings, FakeChatRepository(), FakeProductClient(SHOP), gemini)

    answer = asyncio.run(service.ask(uuid.uuid4(), None, "Giá kính nào 2tr")).answer

    assert gemini.requests[0]["function_mode"] == "ANY"
    assert answer.content == "Với 2.000.000đ, bạn thử Bravo giá 1.990.000đ."
    assert [item.name for item in answer.products] == ["Bravo"]


def test_unknown_price_without_a_card_drops_the_sentence():
    text = "Chưa có mẫu đó. Bạn xem từ 300.000đ đến 500.000đ nhé? Cho mình biết dáng gọng."
    assert replace_unknown_prices(text, set(), "", has_cards=False) == (
        "Chưa có mẫu đó. Cho mình biết dáng gọng."
    )
