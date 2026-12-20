"""The number of glasses in stock must reach neither Gemini nor the customer."""
import asyncio
import json
import uuid

import pytest

from app.repositories.product_client import stock_status
from app.services.answer_check import hide_stock_numbers, replace_unknown_prices
from app.services.chat_service import ChatService
from app.services.writing_style import polish
from tests.conftest import (
    FakeChatRepository,
    FakeGeminiClient,
    FakeProductClient,
    call_reply,
    make_glasses,
    text_reply,
)


@pytest.mark.parametrize(
    ("stock", "status"),
    [(None, None), (0, "OUT_OF_STOCK"), (1, "LOW_STOCK"), (3, "LOW_STOCK"), (4, "IN_STOCK")],
)
def test_stock_status(stock, status):
    assert stock_status(stock) == status


def test_number_is_not_sent_to_gemini_or_the_customer(settings):
    shop = [make_glasses("A-1", "Alpha", "SQUARE", 1_000_000, "Đen", "Prada", 7654)]
    gemini = FakeGeminiClient(
        call_reply("get_glasses_detail", {"code": "A-1"}),
        text_reply("Alpha [[A-1]] còn 12 chiếc nhé."),
    )
    service = ChatService(settings, FakeChatRepository(), FakeProductClient(shop), gemini)

    answer = asyncio.run(service.ask(uuid.uuid4(), None, "Alpha còn mấy cái?")).answer

    assert "7654" not in json.dumps([r["contents"] for r in gemini.requests], default=str)
    assert "7654" not in answer.model_dump_json()
    assert answer.content == "Alpha còn hàng nhé."
    assert answer.products[0].stockStatus == "IN_STOCK"


def test_hide_stock_numbers_keeps_other_numbers():
    assert hide_stock_numbers("Còn lại 5 cái.") == "Còn hàng."
    assert hide_stock_numbers("Còn 3 mẫu khác, giá 590.000đ.") == "Còn 3 mẫu khác, giá 590.000đ."


def test_policy_list_keeps_one_idea_per_line():
    text = "Chính sách của cửa hàng:\n* bảo hành gọng: 24 tháng.\n• **Đổi trả**: 14 ngày."
    assert polish(replace_unknown_prices(text, set(), "", has_cards=False)) == (
        "Chính sách của cửa hàng:\n- Bảo hành gọng: 24 tháng.\n- Đổi trả: 14 ngày."
    )
