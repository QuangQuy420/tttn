"""Hybrid ranking: `final = α·PreferenceScore + β·FaceFitScore`, diversity re-rank, reasons.

Pure functions over plain inputs (no FastAPI, no I/O) so the offline evaluation (plan 12)
can reuse the same math. The caller (`RecommendationService`) fetches the catalog, the
events and the face analysis, and passes the effective weights (`effective_weights`).

- Features come only from `app.ml.features` and scores from `app.ml.preference` — the same
  code training used. The user profile and cross features always get the FULL catalog
  (purchases and request filters only remove candidates), like `build_dataset.py`.
- Cold start (`profile.has_history == 0`) or legacy mode (no model) → preference =
  `pop_norm`, the rank-normalized decayed popularity over the full catalog.
- FaceFit is added after inference, never a model input (roadmap C5).
- Closeness to the wishlist (`app.ml.like_similarity`) is a third, optional term: it takes the
  share `like_weight` from both α and β. Off (0) or with an empty wishlist nothing changes.
- `like_slots` can reserve the first places for the products closest to the latest likes.
- With a model, the preferences are rescaled over the candidate list by
  `PREFERENCE_NORM` (`app.ml.hybrid.normalize_preference`) before FinalScore.
"""
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from app.core.model_registry import PreferenceModel
from app.ml import features as F
from app.ml.face_fit import face_fit
from app.ml.hybrid import (
    final_score,
    like_weights,
    normalize_preference,
    rank_normalize,
)
from app.ml.like_similarity import LikeItem, nearest_liked, similarity, wishlist_ids
from app.ml.preference import predict_preference
from app.schemas.recommend import FaceShape

# Reason thresholds (see `_reasons`).
REASON_FACE_FIT_MIN = 0.8
REASON_SHAPE_COS_MIN = 0.5
REASON_BRAND_AFFINITY_MIN = 0.3
REASON_PRICE_ABS_Z_MAX = 1.0
REASON_POPULAR_POP_NORM_MIN = 0.8  # top 20% of the catalog by popularity
REASON_LIKE_SIMILARITY_MIN = 0.65
REASON_NAME_MAX_LENGTH = 40
MAX_REASONS = 2

# Diversity caps apply to this many first positions only.
DIVERSITY_TOP_N = 10

# Copy of the face-shape labels of `web/src/lib/labels.ts` (FACE_SHAPE_LABELS_VI).
FACE_SHAPE_LABELS_VI: dict[FaceShape, str] = {
    FaceShape.OVAL: "Oval",
    FaceShape.ROUND: "Tròn",
    FaceShape.SQUARE: "Vuông",
    FaceShape.HEART: "Tim",
    FaceShape.DIAMOND: "Kim cương",
    FaceShape.OBLONG: "Dài",
}


@dataclass(frozen=True)
class FaceInput:
    """Face-shape probabilities of one analysis (one-hot when only the label is known)
    plus its top-1 `face_shape` (used in the reason text)."""

    probabilities: Mapping[FaceShape, float]
    face_shape: FaceShape


@dataclass(frozen=True)
class ScoredProduct:
    product_id: str
    preference: float
    face_fit: float
    final: float
    pop_norm: float
    reasons: tuple[str, ...]
    like_similarity: float = 0.0


def effective_weights(
    alpha: float, beta: float, has_model: bool, has_face: bool
) -> tuple[float, float]:
    """(α, β) actually used: α=0 in legacy mode (no model), β=0 without a face analysis."""
    return (alpha if has_model else 0.0, beta if has_face else 0.0)


def popularity_scores(
    catalog: Mapping[str, F.Product], stats: F.ProductStats, now: datetime
) -> tuple[dict[str, float], dict[str, float]]:
    """ no history user (decayed popularity, pop_norm) per catalog product. `pop_norm` is the rank of the
    popularity scaled to [0, 1] (average rank for ties); all popularities 0 → all 0."""
    ids = list(catalog)
    popularity = {pid: stats.snapshot(pid, now)[0] for pid in ids}
    n = len(ids)
    values = np.array([popularity[pid] for pid in ids], dtype=np.float64)
    if n == 0 or not np.any(values > 0):
        return popularity, {pid: 0.0 for pid in ids}
    norm = rank_normalize(values)
    return popularity, {pid: float(norm[i]) for i, pid in enumerate(ids)}


def _short_name(name: str) -> str:
    """`name` cut at a word boundary (Amazon titles are very long)."""
    if len(name) <= REASON_NAME_MAX_LENGTH:
        return name
    return name[:REASON_NAME_MAX_LENGTH].rsplit(" ", 1)[0].rstrip(" ,-") + "…"


def _reasons(
    face: FaceInput | None,
    fit: float,
    cross: F.CrossFeatures,
    profile: F.UserProfile,
    popularity: float,
    pop_norm: float,
    liked_name: str | None = None,
) -> tuple[str, ...]:
    """Vietnamese reasons in priority order, at most `MAX_REASONS`."""
    reasons: list[str] = []
    if liked_name is not None:
        reasons.append(f"Giống kính bạn đã thích: {_short_name(liked_name)}")
    if face is not None and fit >= REASON_FACE_FIT_MIN:
        reasons.append(f"Hợp dáng mặt {FACE_SHAPE_LABELS_VI[face.face_shape]}")
    if cross.cos_shape >= REASON_SHAPE_COS_MIN:
        reasons.append("Giống kiểu gọng bạn hay xem")
    if cross.brand_affinity >= REASON_BRAND_AFFINITY_MIN:
        reasons.append("Thương hiệu bạn yêu thích")
    if profile.has_history and cross.price_abs_z < REASON_PRICE_ABS_Z_MAX:
        reasons.append("Trong khoảng giá bạn quan tâm")
    if popularity > 0 and pop_norm >= REASON_POPULAR_POP_NORM_MIN:
        reasons.append("Được nhiều người mua")
    return tuple(reasons[:MAX_REASONS])


def rank(
    catalog: Mapping[str, F.Product],
    candidate_ids: Sequence[str],
    user_events: Sequence[F.Event],
    stats: F.ProductStats,
    now: datetime,
    model: PreferenceModel | None,
    face: FaceInput | None,
    alpha: float,
    beta: float,
    preference_norm: str = "none",
    like_items: Mapping[str, LikeItem] | None = None,
    like_weight: float = 0.0,
) -> list[ScoredProduct]:
    """Score `candidate_ids` (all keys of `catalog`) and sort by `final` desc, ties by
    `pop_norm` desc, then by candidate order. `alpha`/`beta` are the effective weights.
    `preference_norm` (`app.ml.hybrid.PREFERENCE_NORMS`) rescales the model preferences
    over the candidates; `ScoredProduct.preference` holds the rescaled value, so
    `final = alpha * preference + beta * face_fit` always holds. Cold start / legacy use
    `pop_norm` as is (already rank-normalized).

    With `like_weight` > 0 and a wishlist, closeness to the nearest wishlist item joins the sum
    (see `app.ml.hybrid.like_weights`), on the same `preference_norm` scale."""
    if not candidate_ids:
        return []

    liked = (
        [pid for pid in wishlist_ids(user_events) if pid in like_items]
        if like_items and like_weight > 0
        else []
    )
    profile = F.build_user_profile(user_events, catalog, now, decay_likes=not liked)
    popularity, pop_norm = popularity_scores(catalog, stats, now)
    products = [catalog[pid] for pid in candidate_ids]
    crosses = [F.build_cross_features(profile, product) for product in products]

    if model is not None and profile.has_history:
        booster, card = model
        rows = [
            F.vectorize(
                profile,
                F.build_product_features(
                    product,
                    stats.snapshot(product.product_id, now),
                    card["price_band_edges"],
                    now,
                ),
                cross,
            )[0]
            for product, cross in zip(products, crosses)
        ]
        preferences = normalize_preference(
            predict_preference(booster, card["calibration"], np.stack(rows)), preference_norm
        ).tolist()
    else:
        preferences = [pop_norm[pid] for pid in candidate_ids]

    nearest = [nearest_liked(pid, liked, like_items or {}) for pid in candidate_ids]
    like_scores = normalize_preference(np.array([s for s, _ in nearest]), preference_norm).tolist()
    alpha, beta, gamma = like_weights(alpha, beta, like_weight if liked else 0.0)

    scored: list[ScoredProduct] = []
    for product, cross, preference, like_score, (closeness, liked_id) in zip(
        products, crosses, preferences, like_scores, nearest
    ):
        pid = product.product_id
        liked_name = (
            like_items[liked_id].name
            if like_items and liked_id and closeness >= REASON_LIKE_SIMILARITY_MIN
            else None
        )
        fit = face_fit(face.probabilities, product.frame_shape) if face is not None else 0.0
        scored.append(
            ScoredProduct(
                product_id=pid,
                preference=float(preference),
                face_fit=fit,
                final=final_score(float(preference), fit, alpha, beta) + gamma * like_score,
                pop_norm=pop_norm[pid],
                reasons=_reasons(
                    face, fit, cross, profile, popularity[pid], pop_norm[pid], liked_name
                ),
                like_similarity=closeness,
            )
        )
    # `sort` is stable, so equal keys keep the candidate order.
    scored.sort(key=lambda item: (item.final, item.pop_norm), reverse=True)
    return scored


def like_slots(
    ranked: Sequence[ScoredProduct],
    user_events: Sequence[F.Event],
    like_items: Mapping[str, LikeItem],
    slots: int,
) -> list[ScoredProduct]:
    """Products for the first places of the list: the closest one to each of the `slots` most
    recently liked products, newest like first. Wishlist items are never picked, nothing is
    picked twice, and a like without a match of at least `REASON_LIKE_SIMILARITY_MIN` gives no
    slot. Equal similarity keeps the order of `ranked`."""
    if slots <= 0:
        return []
    liked = [pid for pid in wishlist_ids(user_events) if pid in like_items]
    taken = set(liked)
    picked: list[ScoredProduct] = []
    for liked_id in liked[:-slots - 1 : -1]:
        source = like_items[liked_id]
        free = [item for item in ranked if item.product_id not in taken]
        if not free:
            break
        scores = [similarity(like_items[item.product_id], source) for item in free]
        best = max(range(len(free)), key=scores.__getitem__)  # first one wins a tie
        if scores[best] < REASON_LIKE_SIMILARITY_MIN:
            continue
        picked.append(free[best])
        taken.add(free[best].product_id)
    return picked


def diversify(
    ranked: Sequence[ScoredProduct],
    catalog: Mapping[str, F.Product],
    limit: int,
    max_per_frame_shape: int,
    max_per_brand: int,
    top_n: int = DIVERSITY_TOP_N,
    reserved: Sequence[ScoredProduct] = (),
) -> list[ScoredProduct]:
    """Greedy re-rank: among the first `top_n` picks, at most `max_per_frame_shape` per
    frame shape and `max_per_brand` per brand. The rest (positions after `top_n`, or
    fill-up when the caps leave too few items) follows plain score order. `reserved` items
    (`like_slots`) come first whatever their score, and count towards the caps."""
    picked: list[ScoredProduct] = list(reserved[:limit])
    picked_ids: set[str] = {item.product_id for item in picked}
    shape_counts: dict[str, int] = defaultdict(int)
    brand_counts: dict[str, int] = defaultdict(int)
    for item in picked:
        shape_counts[catalog[item.product_id].frame_shape] += 1
        brand_counts[catalog[item.product_id].brand] += 1
    capped = min(top_n, limit)
    for item in ranked:
        if len(picked) >= capped:
            break
        if item.product_id in picked_ids:
            continue
        product = catalog[item.product_id]
        if (
            shape_counts[product.frame_shape] >= max_per_frame_shape
            or brand_counts[product.brand] >= max_per_brand
        ):
            continue
        picked.append(item)
        picked_ids.add(item.product_id)
        shape_counts[product.frame_shape] += 1
        brand_counts[product.brand] += 1

    rest = [item for item in ranked if item.product_id not in picked_ids]
    return picked + rest[: max(0, limit - len(picked))]
