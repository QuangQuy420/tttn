"""Closeness of a product to the products in a user's wishlist, in [0, 1].

Weighted match of the attributes a customer can see. The weights are a judgement call, not
tuned on any metric. An attribute missing on either side is left out and the remaining weights
are rescaled. Pure, no I/O — shared by serving and the offline evaluation.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.ml.colors import is_real_color
from app.ml.features import LIKE, Event, apply_unlike_cancellation
from app.schemas.recommend import CatalogProductDto

WEIGHTS: dict[str, float] = {
    "shape": 0.30,
    "material": 0.15,
    "color": 0.15,
    "brand": 0.15,
    "price": 0.10,
    "face": 0.10,
    "gender": 0.05,
}
MAX_COLOR_DISTANCE = 50.0  # CIE76 ΔE at which two colours count as unrelated
MAX_PRICE_RATIO = 3.0
_METALS = frozenset({"METAL", "TITANIUM"})
_PLASTICS = frozenset({"PLASTIC", "ACETATE", "TR90"})

Lab = tuple[float, float, float]


@dataclass(frozen=True)
class LikeItem:
    """The visible attributes of one product. `colors` holds real variants only."""

    name: str
    brand: str
    frame_shape: str
    material_type: str | None
    gender_target: str
    price: float
    face_shapes: frozenset[str]
    colors: tuple[Lab, ...]


def hex_to_lab(value: str | None) -> Lab | None:
    """CIE Lab (D65) of `#rrggbb`; None when it is missing or malformed."""
    if value is None or len(value) != 7 or value[0] != "#":
        return None
    try:
        channels = [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    except ValueError:
        return None
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    fx, fy, fz = (math.cbrt(v) if v > 0.008856 else 7.787 * v + 16 / 116 for v in (x, y, z))
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def to_like_item(dto: CatalogProductDto) -> LikeItem:
    """The product as `like_similarity` compares it, without the "(tham khảo)" colours."""
    labs = (hex_to_lab(v.colorHex) for v in dto.variants if v.color and is_real_color(v.color))
    return LikeItem(
        name=dto.name,
        brand=dto.brand.name,
        frame_shape=dto.frameShape.value,
        material_type=dto.materialType,
        gender_target=dto.genderTarget.value,
        price=float(dto.basePrice),
        face_shapes=frozenset(shape.value for shape in dto.faceShapes),
        colors=tuple(lab for lab in labs if lab is not None),
    )


def _material(a: str, b: str) -> float:
    if a == b:
        return 1.0
    same_family = {a, b} <= _METALS or {a, b} <= _PLASTICS
    return 0.5 if same_family else 0.0


def _gender(a: str, b: str) -> float:
    if a == b:
        return 1.0
    return 0.5 if "UNISEX" in (a, b) else 0.0


def similarity(a: LikeItem, b: LikeItem) -> float:
    parts = {
        "shape": float(a.frame_shape == b.frame_shape),
        "brand": float(a.brand == b.brand),
        "gender": _gender(a.gender_target, b.gender_target),
    }
    if a.material_type and b.material_type:
        parts["material"] = _material(a.material_type, b.material_type)
    if a.colors and b.colors:
        distance = min(math.dist(x, y) for x in a.colors for y in b.colors)
        parts["color"] = max(0.0, 1 - distance / MAX_COLOR_DISTANCE)
    if a.price > 0 and b.price > 0:
        parts["price"] = max(0.0, 1 - abs(math.log(a.price / b.price)) / math.log(MAX_PRICE_RATIO))
    if a.face_shapes and b.face_shapes:
        parts["face"] = len(a.face_shapes & b.face_shapes) / len(a.face_shapes | b.face_shapes)
    total = sum(WEIGHTS[key] for key in parts)
    return sum(WEIGHTS[key] * value for key, value in parts.items()) / total


def wishlist_ids(user_events: Iterable[Event]) -> list[str]:
    """Products the user likes now: LIKE events left after UNLIKE cancellation, oldest first."""
    return list(
        dict.fromkeys(
            event.product_id
            for event in apply_unlike_cancellation(user_events)
            if event.event_type == LIKE
        )
    )


def nearest_liked(
    product_id: str, liked_ids: Sequence[str], items: Mapping[str, LikeItem]
) -> tuple[float, str | None]:
    """(similarity, id) of the closest wishlist item. A product is never compared to itself:
    a liked product scores by how well it fits the rest of the wishlist."""
    best: tuple[float, str | None] = (0.0, None)
    for liked_id in liked_ids:
        if liked_id == product_id or liked_id not in items:
            continue
        score = similarity(items[product_id], items[liked_id])
        if score > best[0]:
            best = (score, liked_id)
    return best
