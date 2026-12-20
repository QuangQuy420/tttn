import pytest

from app.services.shop_scope import find_outside_brand, is_off_topic, mentions_outside_product
from tests.conftest import LIVE


@pytest.mark.parametrize(
    "question",
    ["Thời tiết hôm nay thế nào?", "Viết code Python giúp mình", "Kể chuyện cười đi"],
)
def test_off_topic(question):
    assert is_off_topic(question)


@pytest.mark.parametrize(
    "question",
    ["Đeo kính khi xem phim thì chọn loại nào?", "Cái nào rẻ nhất?", "Gọng đen", "Chào shop"],
)
def test_on_topic_or_unclear(question):
    assert not is_off_topic(question)


def test_outside_brand_depends_on_the_catalog():
    # The test catalog sells Ray-Ban and EyeBuyDirect.
    assert find_outside_brand("Có Ray-Ban không?", LIVE) is None
    assert find_outside_brand("Shop có GUCCI không?", LIVE) == "gucci"
    assert find_outside_brand("Kính Tom Ford", LIVE) == "tom ford"


@pytest.mark.parametrize(
    ("answer", "outside"),
    [
        ("Bạn thử Halden Square, gọng TR90 rất nhẹ", False),
        ("Mã SQ-1 còn 5 chiếc, giá 590.000đ", False),
        ("Bạn thử Ray-Ban RB3025 nhé", True),
        ("Kính Oakley cũng đẹp", True),
    ],
)
def test_outside_products_in_an_answer(answer, outside):
    assert mentions_outside_product(answer, LIVE) is outside
