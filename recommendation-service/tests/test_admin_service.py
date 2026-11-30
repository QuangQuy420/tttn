"""Unit tests for `AdminService` (plan 15) — model info, daily events, funnel, top products
and the `from`/`to` range rules.

Boundaries are small fakes: interaction repository (the 3 admin aggregates) and product
client (`list_catalog`). No DB, no network, no committed model (except the model-versions
list, which reads the committed `models/preference/` folder once). Explicit `from`/`to` dates
keep every test independent of today's date.
"""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from app.core import model_registry
from app.core.config import Settings
from app.db.models import BehaviorEventType
from app.repositories.product_client import ProductServiceUnavailableError
from app.schemas.recommend import BrandSummaryDto, CatalogProductDto, ProductImageDto
from app.services.admin_service import AdminService, InvalidDateRangeError

VN = ZoneInfo("Asia/Ho_Chi_Minh")
P_KNOWN = UUID("00000000-0000-0000-0000-00000000000a")
P_UNKNOWN = UUID("00000000-0000-0000-0000-00000000000b")

_SETTINGS = Settings(
    RANK_ALPHA=0.7,
    RANK_BETA=0.3,
    PREFERENCE_NORM="rank",
    PREFERENCE_MODEL_VERSION="",
)


class FakeInteractionRepository:
    def __init__(self, daily=(), users=None, top=()):
        self._daily = list(daily)
        self._users = users or {}
        self._top = list(top)
        self.calls: list[tuple] = []

    async def daily_counts(self, start, end, source):
        self.calls.append(("daily_counts", start, end, source))
        return self._daily

    async def distinct_users_by_type(self, start, end, source):
        self.calls.append(("distinct_users_by_type", start, end, source))
        return self._users

    async def top_products(self, event_type, start, end, source, limit):
        self.calls.append(("top_products", event_type, start, end, source, limit))
        return self._top


class FakeProductClient:
    def __init__(self, products=(), error: Exception | None = None):
        self._products = list(products)
        self._error = error

    async def list_catalog(self):
        if self._error is not None:
            raise self._error
        return self._products


def _product(pid: UUID, images: list[ProductImageDto]) -> CatalogProductDto:
    return CatalogProductDto(
        id=str(pid),
        sku="SKU-A",
        name="Kính A",
        slug="kinh-a",
        frameShape="ROUND",
        genderTarget="UNISEX",
        basePrice=1_000_000.0,
        brand=BrandSummaryDto(id="brand-a", name="Brand A", logoUrl=None),
        images=images,
        faceShapes=[],
    )


def _image(url: str, is_thumbnail: bool) -> ProductImageDto:
    return ProductImageDto(
        id=url, variantId=None, imageUrl=url, isThumbnail=is_thumbnail, sortOrder=0
    )


def _service(repository=None, client=None, model=None) -> AdminService:
    return AdminService(
        repository or FakeInteractionRepository(),
        client or FakeProductClient(),
        _SETTINGS,
        model,
    )


def test_model_info_in_legacy_mode_is_not_loaded_but_has_weights_ac3() -> None:
    info = _service(model=None).model_info()

    assert info.model_dump() == {
        "loaded": False,
        "version": None,
        "algorithm": None,
        "objective": None,
        "createdAt": None,
        "metrics": None,
        "alpha": 0.7,
        "beta": 0.3,
        "preferenceNorm": "rank",
    }


def test_model_info_reads_card_and_test_metrics_ac2() -> None:
    card = {
        "version": "v-test",
        "algorithm": "xgboost",
        "objective": "rank:ndcg",
        "created_at": "2026-09-01T00:00:00Z",
        "metrics": {
            "test": {
                "ndcg@10": {"mean": 0.42},
                "hitrate@10": {"mean": 0.8},
                "precision@10": {"mean": 0.1},
                # recall@10 missing → null
            }
        },
    }

    info = _service(model=(object(), card)).model_info()

    assert info.loaded is True
    assert (info.version, info.algorithm, info.objective, info.createdAt) == (
        "v-test",
        "xgboost",
        "rank:ndcg",
        "2026-09-01T00:00:00Z",
    )
    assert info.metrics.model_dump() == {
        "ndcgAt10": 0.42,
        "hitRateAt10": 0.8,
        "precisionAt10": 0.1,
        "recallAt10": None,
    }
    assert (info.alpha, info.beta, info.preferenceNorm) == (0.7, 0.3, "rank")


def test_daily_events_zero_fills_every_day_and_funnel_type_ac4_ac10() -> None:
    repository = FakeInteractionRepository(
        daily=[
            (date(2026, 9, 2), BehaviorEventType.VIEW, 5),
            (date(2026, 9, 2), BehaviorEventType.UNLIKE, 9),  # not a funnel type → dropped
        ]
    )

    result = asyncio.run(
        _service(repository).daily_events(date(2026, 9, 1), date(2026, 9, 3), "real")
    )

    zeros = {"VIEW": 0, "TRY_ON": 0, "LIKE": 0, "ADD_TO_CART": 0, "PURCHASE": 0}
    assert (result.date_from, result.date_to, result.source) == (
        date(2026, 9, 1),
        date(2026, 9, 3),
        "real",
    )
    assert [(day.date, day.counts) for day in result.days] == [
        (date(2026, 9, 1), zeros),
        (date(2026, 9, 2), {**zeros, "VIEW": 5}),
        (date(2026, 9, 3), zeros),
    ]
    # Window = [start of `from`, start of `to` + 1 day) in Vietnam time.
    assert repository.calls == [
        (
            "daily_counts",
            datetime.combine(date(2026, 9, 1), time.min, tzinfo=VN),
            datetime.combine(date(2026, 9, 4), time.min, tzinfo=VN),
            "real",
        )
    ]


def test_funnel_builds_five_steps_with_conversion_and_null_after_zero_ac5() -> None:
    repository = FakeInteractionRepository(
        users={
            BehaviorEventType.VIEW: 10,
            BehaviorEventType.TRY_ON: 4,
            # LIKE absent → 0
            BehaviorEventType.ADD_TO_CART: 2,
            BehaviorEventType.PURCHASE: 1,
        }
    )

    result = asyncio.run(
        _service(repository).funnel(date(2026, 9, 1), date(2026, 9, 30), "all")
    )

    assert [
        (step.eventType, step.users, step.conversionFromPrevious) for step in result.steps
    ] == [
        ("VIEW", 10, None),
        ("TRY_ON", 4, 0.4),
        ("LIKE", 0, 0.0),
        ("ADD_TO_CART", 2, None),  # previous step is 0
        ("PURCHASE", 1, 0.5),
    ]
    assert result.source == "all"


def test_top_products_enriches_from_catalog_and_nulls_unknown_product_ac6() -> None:
    repository = FakeInteractionRepository(top=[(P_KNOWN, 7), (P_UNKNOWN, 3)])
    client = FakeProductClient(
        [_product(P_KNOWN, [_image("gallery.jpg", False), _image("thumb.jpg", True)])]
    )

    result = asyncio.run(
        _service(repository, client).top_products(
            "TRY_ON", date(2026, 9, 1), date(2026, 9, 30), "simulator", 10
        )
    )

    assert result.eventType == "TRY_ON"
    assert [item.model_dump() for item in result.items] == [
        {
            "productId": str(P_KNOWN),
            "count": 7,
            "name": "Kính A",
            "slug": "kinh-a",
            "thumbnailUrl": "thumb.jpg",
        },
        {
            "productId": str(P_UNKNOWN),
            "count": 3,
            "name": None,
            "slug": None,
            "thumbnailUrl": None,
        },
    ]
    assert repository.calls[0][0] == "top_products"
    assert repository.calls[0][1] == BehaviorEventType.TRY_ON
    assert repository.calls[0][4:] == ("simulator", 10)


def test_top_products_when_catalog_unavailable_returns_items_without_names_ac6() -> None:
    repository = FakeInteractionRepository(top=[(P_KNOWN, 7)])
    client = FakeProductClient(error=ProductServiceUnavailableError("down"))

    result = asyncio.run(
        _service(repository, client).top_products(
            "VIEW", date(2026, 9, 1), date(2026, 9, 30), "real", 10
        )
    )

    assert [item.model_dump() for item in result.items] == [
        {
            "productId": str(P_KNOWN),
            "count": 7,
            "name": None,
            "slug": None,
            "thumbnailUrl": None,
        }
    ]


@pytest.mark.parametrize(
    ("date_from", "date_to", "message"),
    [
        (date(2026, 9, 2), date(2026, 9, 1), "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc"),
        (date(2026, 6, 1), date(2026, 8, 30), "Khoảng thời gian tối đa là 90 ngày"),  # 91 days
    ],
    ids=["from-after-to", "over-90-days"],
)
def test_invalid_range_raises_with_vietnamese_message_ac11(date_from, date_to, message) -> None:
    repository = FakeInteractionRepository()

    with pytest.raises(InvalidDateRangeError) as exc_info:
        asyncio.run(_service(repository).daily_events(date_from, date_to, "real"))

    assert str(exc_info.value) == message
    assert repository.calls == []


# --- Model versions of the "Model AI" page (plan 2026-11-30 admin AI model versions) -------
# `MODELS_DIR` is monkeypatched to a tmp folder (or left on the committed one) and the
# `model_settings` scope is a fake — never the real database.

_ADMIN = UUID("33333333-3333-3333-3333-333333333333")
_CHANGED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=UTC)
_COMMITTED_VERSION = "v1-sim-20261110-xgbrank"


class FakeSettingsScope:
    """`model_settings_repository_scope` stand-in holding at most the one row."""

    def __init__(self, value: str | None = None):
        self._value = value

    @asynccontextmanager
    async def __call__(self):
        yield self

    async def get(self, key: str):
        if self._value is None:
            return None
        return SimpleNamespace(value=self._value, updated_at=_CHANGED_AT, updated_by=_ADMIN)

    async def upsert(self, key, value, updated_by) -> None:
        raise AssertionError("not expected in these tests")


def _ci(mean: float) -> dict:
    return {"mean": mean, "ci_low": mean - 0.01, "ci_high": mean + 0.01}


def _write_version(models_dir: Path, version: str, created_at: str, report: dict | None = None) -> None:
    folder = models_dir / version
    folder.mkdir(parents=True)
    card = {
        "version": version,
        "algorithm": "XGBoost ranker",
        "objective": "rank:ndcg",
        "label_definition": "purchase or add-to-cart",
        "created_at": created_at,
        "model_size_mb": 2.03,
        "best_params": {"max_depth": 4},
        "calibration": {"method": "sigmoid", "a": 1.0, "b": 0.0, "raw_score": "margin"},
        "feature_names": ["f1", "f2"],
        "feature_schema_version": "rec-v1",
        "uses_face_shape_features": False,
        "price_band_edges": [900_000.0, 1_800_000.0],
        "metrics": {
            "val": {"ndcg@10": 0.38},
            "brier": {"val": 0.11, "test": 0.12},
            "test": {
                "ndcg@5": _ci(0.18),
                "ndcg@10": _ci(0.24),
                "hitrate@5": _ci(0.30),
                "hitrate@10": _ci(0.45),
                "precision@5": _ci(0.06),
                "precision@10": _ci(0.05),
                "recall@5": _ci(0.30),
                "recall@10": _ci(0.45),
                "n_users": {"mean": 1859.0},
                "coverage@10": {"mean": 0.9},
            },
        },
        "training_data_summary": {
            "source": "simulated",
            "users": 1859,
            "items": 60,
            "events": 44390,
            "catalog_source": "seed",
            "seeds": {"sim": 42},
        },
        "library_versions": {"xgboost": "3.2.0"},
    }
    (folder / "model.json").write_text("{}", encoding="utf-8")
    (folder / "model_card.json").write_text(json.dumps(card), encoding="utf-8")
    if report is not None:
        (folder / "report").mkdir()
        (folder / "report" / "preference_results.json").write_text(json.dumps(report), encoding="utf-8")
        for name in ("reliability.png", "metrics_bar.png"):
            (folder / "report" / name).write_bytes(b"\x89PNG fake")


_REPORT = {
    "best": "xgbrank",
    "models": {"popularity": {"val_ndcg@10": 0.29}, "xgbrank": {"val_ndcg@10": 0.38}},
    "all_users": {
        "popularity": {"ndcg@10": _ci(0.20), "hitrate@10": _ci(0.40)},
        "xgbrank": {"ndcg@10": _ci(0.24), "hitrate@10": _ci(0.45)},
    },
}


def _model_service(model=None, row: str | None = None) -> AdminService:
    return AdminService(
        FakeInteractionRepository(),
        FakeProductClient(),
        _SETTINGS,
        model,
        settings_scope=FakeSettingsScope(row),
    )


def test_list_models_returns_the_committed_version_in_popularity_mode_AC2() -> None:
    result = asyncio.run(_model_service(model=None).list_models())

    assert (result.mode, result.activeVersion, result.updatedAt, result.updatedBy) == (
        "popularity",
        None,
        None,
        None,
    )
    assert [item.version for item in result.items] == [_COMMITTED_VERSION]
    item = result.items[0]
    assert item.isActive is False
    assert item.hasReport is True
    assert [metric.key for metric in item.headlineMetrics] == ["ndcgAt10", "hitRateAt10"]


def test_list_models_marks_only_the_live_version_active_and_sorts_newest_first_AC3_AC30(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_registry, "MODELS_DIR", tmp_path)
    _write_version(tmp_path, "v1-sim-20261110-xgbrank", "2026-11-10T10:00:00+00:00", _REPORT)
    _write_version(tmp_path, "v2-sim-20261120-xgbrank", "2026-11-20T10:00:00+00:00")
    (tmp_path / "v3-sim-20261125-xgbrank").mkdir()  # no card -> skipped
    # Tracked by the registry the way `load_preference_model` / `activate` leave it: the active
    # version is the FOLDER the live model came from (a model built outside the registry has none).
    live = (object(), {"version": "v1-sim-20261110-xgbrank"})
    monkeypatch.setattr(model_registry, "_preference_model", live)
    monkeypatch.setattr(model_registry, "_loaded_version", (live, "v1-sim-20261110-xgbrank"))

    result = asyncio.run(
        _model_service(
            model=model_registry.get_preference_model(), row="v1-sim-20261110-xgbrank"
        ).list_models()
    )

    assert (result.mode, result.activeVersion) == ("model", "v1-sim-20261110-xgbrank")
    assert (result.updatedAt, result.updatedBy) == (_CHANGED_AT.isoformat(), str(_ADMIN))
    assert [(item.version, item.isActive, item.hasReport) for item in result.items] == [
        ("v2-sim-20261120-xgbrank", False, False),
        ("v1-sim-20261110-xgbrank", True, True),
    ]
    assert [m.model_dump() for m in result.items[1].headlineMetrics] == [
        {"key": "ndcgAt10", "value": 0.24},
        {"key": "hitRateAt10", "value": 0.45},
    ]


def test_model_detail_maps_card_metrics_with_ci_and_report_comparison_AC9_AC10(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_registry, "MODELS_DIR", tmp_path)
    _write_version(tmp_path, "v1-sim-20261110-xgbrank", "2026-11-10T10:00:00+00:00", _REPORT)

    detail = asyncio.run(_model_service().model_detail("v1-sim-20261110-xgbrank"))

    assert (detail.algorithm, detail.objective, detail.trainedAt, detail.isActive) == (
        "XGBoost ranker",
        "rank:ndcg",
        "2026-11-10T10:00:00+00:00",
        False,
    )
    assert detail.bestParams == {"max_depth": 4}
    assert detail.trainingData.model_dump() == {
        "source": "simulated",
        "users": 1859,
        "items": 60,
        "events": 44390,
        "catalogSource": "seed",
        "seeds": {"sim": 42},
    }
    metrics = detail.metrics
    assert (metrics.valNdcgAt10, metrics.brierVal, metrics.brierTest) == (0.38, 0.11, 0.12)
    assert (metrics.nUsers, metrics.coverageAt10) == (1859.0, 0.9)
    assert metrics.test.ndcgAt5.model_dump() == pytest.approx(
        {"mean": 0.18, "ciLow": 0.17, "ciHigh": 0.19}
    )
    assert metrics.test.hitRateAt5.model_dump() == pytest.approx(
        {"mean": 0.30, "ciLow": 0.29, "ciHigh": 0.31}
    )
    assert metrics.test.ndcgAt10.mean == 0.24 and metrics.test.hitRateAt10.mean == 0.45
    assert detail.ranking.model_dump() == {"alpha": 0.7, "beta": 0.3, "preferenceNorm": "rank"}

    assert [
        (row.key, row.valNdcgAt10, row.ndcgAt10.mean, row.hitRateAt10.ciHigh, row.isBest)
        for row in detail.report.comparison
    ] == [
        ("popularity", 0.29, 0.20, pytest.approx(0.41), False),
        ("xgbrank", 0.38, 0.24, pytest.approx(0.46), True),
    ]
    assert [image.name for image in detail.report.images] == ["metrics_bar.png", "reliability.png"]
