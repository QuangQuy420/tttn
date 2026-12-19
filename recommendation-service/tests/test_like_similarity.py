"""Closeness to the wishlist (`app/ml/like_similarity.py`) and its term in the ranking."""
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from app.ml import features as F
from app.ml.hybrid import like_weights
from app.ml.like_similarity import (
    WEIGHTS,
    LikeItem,
    hex_to_lab,
    nearest_liked,
    similarity,
    to_like_item,
    wishlist_ids,
)
from app.schemas.recommend import CatalogProductDto
from app.services.ranking_service import ScoredProduct, diversify, like_slots, rank

NOW = datetime(2026, 12, 18, tzinfo=UTC)
CARD = {
    "price_band_edges": [900_000.0, 1_800_000.0, 4_200_000.0],
    "calibration": {"method": "sigmoid", "raw_score": "margin", "a": 1.0, "b": 0.0},
}


class FirstIsBest:
    """Model that prefers the earlier candidates."""

    def inplace_predict(self, X: np.ndarray, predict_type: str = "value") -> np.ndarray:
        return -np.arange(X.shape[0], dtype=np.float64)


def item(shape="ROUND", color="#1A1A1A", **changes) -> LikeItem:
    values = dict(
        name=f"Kính {shape}",
        brand="A",
        frame_shape=shape,
        material_type="METAL",
        gender_target="UNISEX",
        price=1_000_000.0,
        face_shapes=frozenset({"OVAL"}),
        colors=(hex_to_lab(color),) if color else (),
    )
    return LikeItem(**(values | changes))


def event(pid: str, kind: str, days_ago: float) -> F.Event:
    return F.Event("u", pid, kind, NOW - timedelta(days=days_ago))


def test_weights_sum_to_one_and_identical_products_score_one() -> None:
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)
    assert similarity(item(), item()) == pytest.approx(1.0)


def test_a_missing_attribute_is_left_out_instead_of_counting_as_a_mismatch() -> None:
    assert similarity(item(color=None, material_type=None), item()) == pytest.approx(1.0)


def test_closer_colour_and_same_material_family_score_higher() -> None:
    black = item()
    assert similarity(item(color="#2E2C2C"), black) > similarity(item(color="#E8E8E8"), black)
    titanium, plastic = item(material_type="TITANIUM"), item(material_type="PLASTIC")
    assert similarity(titanium, black) > similarity(plastic, black)


def test_wishlist_ignores_unliked_products() -> None:
    events = [event("a", F.LIKE, 9), event("b", F.LIKE, 8), event("a", F.UNLIKE, 7)]
    assert wishlist_ids(events) == ["b"]


def test_a_product_is_never_compared_to_itself() -> None:
    items = {"a": item(), "b": item("SQUARE")}
    assert nearest_liked("a", ["a"], items) == (0.0, None)
    assert nearest_liked("a", ["a", "b"], items)[1] == "b"


def test_reference_colours_are_not_compared() -> None:
    dto = CatalogProductDto(
        id="a", sku="a", name="a", slug="a", frameShape="ROUND", genderTarget="UNISEX", basePrice=1,
        brand={"id": "1", "name": "A", "logoUrl": None}, images=[], faceShapes=[],
        variants=[
            {"color": "Đen", "colorHex": "#1A1A1A"},
            {"color": "Bạc (tham khảo)", "colorHex": "#B8B8B8"},
            {"color": "Theo hình ảnh", "colorHex": None},
        ],
    )  # fmt: skip
    assert to_like_item(dto).colors == (hex_to_lab("#1A1A1A"),)


def test_old_likes_keep_full_weight_only_when_they_do_not_decay() -> None:
    catalog = {p: _product(p, s) for p, s in (("a", "ROUND"), ("b", "SQUARE"))}
    events = [event("a", F.LIKE, 60), event("b", F.TRY_ON, 1)]
    share = lambda **kw: F.build_user_profile(events, catalog, NOW, **kw).shape_dist.max()  # noqa: E731
    round_share = F.build_user_profile(events, catalog, NOW, decay_likes=False).shape_dist[
        F.FRAME_SHAPES.index("ROUND")
    ]
    assert round_share > 0.5
    assert share() > 0.9  # decayed: the recent try-on dominates


def test_like_weights_keep_the_total_and_the_alpha_beta_ratio() -> None:
    alpha, beta, gamma = like_weights(0.6, 0.4, 0.25)
    assert (alpha + beta + gamma, alpha / beta) == pytest.approx((1.0, 1.5))
    assert like_weights(0.6, 0.4, 0.0) == (0.6, 0.4, 0.0)


def _product(pid: str, shape: str) -> F.Product:
    return F.Product(pid, "A", shape, "METAL", "UNISEX", 1_000_000.0, ("Đen",))


def _rank(events: list[F.Event], weight: float):
    shapes = {"x": "SQUARE", "y": "CAT_EYE", "near": "ROUND", "liked": "ROUND"}
    return rank(
        {pid: _product(pid, shape) for pid, shape in shapes.items()},
        ["x", "y", "near"],
        events,
        F.ProductStats(),
        NOW,
        (FirstIsBest(), CARD),
        None,
        0.6,
        0.0,
        "rank",
        {pid: item(shape) for pid, shape in shapes.items()},
        weight,
    )


def test_a_high_weight_lifts_the_product_close_to_the_wishlist_and_says_why() -> None:
    likes = [event("liked", F.LIKE, 30)]
    assert [s.product_id for s in _rank(likes, 0.0)] == ["x", "y", "near"]
    top = _rank(likes, 0.9)[0]
    assert top.product_id == "near"
    assert top.reasons[0] == "Giống kính bạn đã thích: Kính ROUND"


def test_weight_zero_or_an_empty_wishlist_changes_nothing() -> None:
    views = [event("liked", F.VIEW, 3)]
    assert _rank(views, 0.5) == _rank(views, 0.0)
    assert all("đã thích" not in r for s in _rank([event("liked", F.LIKE, 3)], 0.0) for r in s.reasons)


def _slots(likes, slots=3, shapes=None, weight=0.0):
    shapes = shapes or {"old": "ROUND", "new": "SQUARE", "x": "OVAL", "r": "ROUND", "s": "SQUARE"}
    catalog = {pid: _product(pid, shape) for pid, shape in shapes.items()}
    items = {pid: item(shape, name=f"Kính {pid}") for pid, shape in shapes.items()}
    ranked = rank(
        catalog, list(catalog), likes, F.ProductStats(), NOW, (FirstIsBest(), CARD), None,
        0.6, 0.0, "rank", items, weight,
    )  # fmt: skip
    reserved = like_slots(ranked, likes, items, slots)
    return reserved, ranked, diversify(ranked, catalog, 10, 3, 3, reserved=reserved)


def test_slots_follow_the_newest_like_first() -> None:
    likes = [event("old", F.LIKE, 9), event("new", F.LIKE, 1)]
    reserved, ranked, top = _slots(likes, weight=0.3)
    assert [s.product_id for s in reserved] == ["s", "r"]
    assert [s.product_id for s in top[:2]] == ["s", "r"]
    # The rest keeps its order and nothing is lost or shown twice.
    assert [s.product_id for s in top[2:]] == [
        s.product_id for s in ranked if s.product_id not in {"s", "r"}
    ]


def test_slots_use_only_the_latest_likes_and_never_repeat_a_product() -> None:
    likes = [event("old", F.LIKE, 9), event("new", F.LIKE, 1)]
    assert [s.product_id for s in _slots(likes, slots=1)[0]] == ["s"]
    twins = {"old": "ROUND", "new": "ROUND", "r1": "ROUND", "r2": "ROUND"}
    assert [s.product_id for s in _slots(likes, shapes=twins)[0]] == ["r1", "r2"]


def test_no_slot_when_off_without_a_wishlist_or_without_a_close_product() -> None:
    likes = [event("old", F.LIKE, 9)]
    assert _slots(likes, slots=0)[0] == []
    assert _slots([event("old", F.VIEW, 9)])[0] == []
    assert _slots([*likes, event("old", F.UNLIKE, 1)])[0] == []
    far = {"old": item(), "far": item("SQUARE", "#E8E8E8", brand="B", material_type="PLASTIC")}
    ranked = [ScoredProduct("far", 0.5, 0.0, 0.5, 0.0, ())]
    assert like_slots(ranked, likes, far, 3) == []


def test_reserved_products_count_towards_the_caps() -> None:
    catalog = {f"p{i}": _product(f"p{i}", "ROUND") for i in range(5)} | {"q": _product("q", "OVAL")}
    ranked = [ScoredProduct(pid, 0.0, 0.0, 0.0, 0.0, ()) for pid in catalog]
    top = diversify(ranked, catalog, 4, 3, 9, reserved=[ranked[4]])
    assert [s.product_id for s in top] == ["p4", "p0", "p1", "q"]
