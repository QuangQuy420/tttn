import pytest

from app.services.answer_check import replace_unknown_prices
from app.services.guard import REFUSAL_MESSAGES
from app.services.shop_scope import (
    OFF_TOPIC_MESSAGE,
    OUTSIDE_PRODUCT_MESSAGE,
    outside_brand_message,
)
from app.services.writing_style import polish
from tests.conftest import LIVE


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chào bạn. mình gợi ý mẫu này", "Chào bạn. Mình gợi ý mẫu này."),
        ("còn hàng không? đang còn 5 chiếc!", "Còn hàng không? Đang còn 5 chiếc!"),
        ("Hợp lắm nhé.Bạn thử xem .", "Hợp lắm nhé. Bạn thử xem."),
        ("có 2 mẫu:\n- luna Round\n2. halden", "Có 2 mẫu:\n- Luna Round\n2. Halden."),
        ("giá 1.290.000đ", "Giá 1.290.000đ."),
        ("Giao ở TP.HCM, màu đen, vàng, v.v. và đỏ.", "Giao ở TP.HCM, màu đen, vàng, v.v. và đỏ."),
        ("", ""),
    ],
)
def test_polish(text, expected):
    assert polish(text) == expected


def test_fixed_messages_are_already_proper():
    messages = [
        *REFUSAL_MESSAGES.values(),
        OFF_TOPIC_MESSAGE,
        OUTSIDE_PRODUCT_MESSAGE,
        outside_brand_message("gucci", LIVE),
    ]
    for message in messages:
        assert polish(message) == message


def test_price_in_words_is_replaced():
    text = "Luna giá bốn triệu hai trăm nghìn đồng, có hai mẫu, ba màu."
    assert replace_unknown_prices(text, set(), "") == (
        "Luna giá (giá xem ở thẻ kính), có hai mẫu, ba màu."
    )
