"""HTTP-level tests for `/admin/*` (plan 15) — `TestClient` with `get_admin_service`
overridden to a real `AdminService` over fakes, so these exercise the `X-Internal-Key`
gate, the envelope + `from`/`to` aliases and the 400 mapping without Postgres or
product-service. `INTERNAL_API_KEY` comes from `conftest.py`.
"""
import json
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core import model_registry
from app.core.config import Settings
from app.core.model_registry import get_preference_model
from app.db.models import BehaviorEventType
from app.main import app
from app.services.admin_service import AdminService, get_admin_service

client = TestClient(app)

_KEY = {"X-Internal-Key": os.environ["INTERNAL_API_KEY"]}
_PRODUCT = UUID("00000000-0000-0000-0000-00000000000a")
_SETTINGS = Settings(RANK_ALPHA=0.6, RANK_BETA=0.4, PREFERENCE_NORM="rank")


class _FakeInteractionRepository:
    def __init__(self):
        self.calls: list[str] = []

    async def daily_counts(self, start, end, source):
        self.calls.append("daily_counts")
        return []

    async def distinct_users_by_type(self, start, end, source):
        self.calls.append("distinct_users_by_type")
        return {BehaviorEventType.VIEW: 4, BehaviorEventType.TRY_ON: 2}

    async def top_products(self, event_type, start, end, source, limit):
        self.calls.append("top_products")
        return [(_PRODUCT, 3)]


class _FakeProductClient:
    async def list_catalog(self):
        return []


@pytest.fixture
def repository():
    fake = _FakeInteractionRepository()
    service = AdminService(fake, _FakeProductClient(), _SETTINGS, None)
    app.dependency_overrides[get_admin_service] = lambda: service
    yield fake
    app.dependency_overrides.clear()


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Key": "wrong"}], ids=["missing", "wrong"])
@pytest.mark.parametrize(
    "path",
    [
        "/admin/model-info",
        "/admin/analytics/events/daily",
        "/admin/analytics/funnel",
        "/admin/analytics/top-products",
    ],
)
def test_admin_endpoint_without_valid_key_is_forbidden_ac9(repository, headers, path) -> None:
    response = client.get(path, headers=headers)

    assert response.status_code == 403
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "FORBIDDEN"
    assert repository.calls == []


def test_model_info_in_legacy_mode_returns_not_loaded_ac2_ac3(repository) -> None:
    response = client.get("/admin/model-info", headers=_KEY)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"] == {
        "loaded": False,
        "version": None,
        "algorithm": None,
        "objective": None,
        "createdAt": None,
        "metrics": None,
        "alpha": 0.6,
        "beta": 0.4,
        "preferenceNorm": "rank",
    }


def test_daily_events_empty_range_returns_zero_filled_days_with_aliases_ac4_ac10(
    repository,
) -> None:
    response = client.get(
        "/admin/analytics/events/daily",
        params={"from": "2026-09-01", "to": "2026-09-02"},
        headers=_KEY,
    )

    assert response.status_code == 200
    zeros = {"VIEW": 0, "TRY_ON": 0, "LIKE": 0, "ADD_TO_CART": 0, "PURCHASE": 0}
    assert response.json()["data"] == {
        "from": "2026-09-01",
        "to": "2026-09-02",
        "source": "real",
        "days": [
            {"date": "2026-09-01", "counts": zeros},
            {"date": "2026-09-02", "counts": zeros},
        ],
    }


def test_funnel_returns_five_steps_ac5(repository) -> None:
    response = client.get(
        "/admin/analytics/funnel",
        params={"from": "2026-09-01", "to": "2026-09-30", "source": "all"},
        headers=_KEY,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["from"], data["to"], data["source"]) == ("2026-09-01", "2026-09-30", "all")
    assert data["steps"] == [
        {"eventType": "VIEW", "users": 4, "conversionFromPrevious": None},
        {"eventType": "TRY_ON", "users": 2, "conversionFromPrevious": 0.5},
        {"eventType": "LIKE", "users": 0, "conversionFromPrevious": 0.0},
        {"eventType": "ADD_TO_CART", "users": 0, "conversionFromPrevious": None},
        {"eventType": "PURCHASE", "users": 0, "conversionFromPrevious": None},
    ]


def test_top_products_returns_items_ac6(repository) -> None:
    response = client.get(
        "/admin/analytics/top-products",
        params={"from": "2026-09-01", "to": "2026-09-30", "eventType": "PURCHASE", "limit": 5},
        headers=_KEY,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["eventType"] == "PURCHASE"
    assert data["items"] == [
        {
            "productId": str(_PRODUCT),
            "count": 3,
            "name": None,
            "slug": None,
            "thumbnailUrl": None,
        }
    ]


def test_top_products_unlike_event_type_is_validation_error(repository) -> None:
    response = client.get(
        "/admin/analytics/top-products", params={"eventType": "UNLIKE"}, headers=_KEY
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"
    assert repository.calls == []


@pytest.mark.parametrize(
    ("params", "message"),
    [
        (
            {"from": "2026-09-02", "to": "2026-09-01"},
            "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc",
        ),
        ({"from": "2026-06-01", "to": "2026-08-30"}, "Khoảng thời gian tối đa là 90 ngày"),
    ],
    ids=["from-after-to", "over-90-days"],
)
def test_invalid_range_is_bad_request_with_vietnamese_message_ac11(
    repository, params, message
) -> None:
    response = client.get("/admin/analytics/funnel", params=params, headers=_KEY)

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["message"] == message
    assert body["error"]["code"] == "BAD_REQUEST"
    assert repository.calls == []


# --- Model versions of the "Model AI" page (plan 2026-11-30 admin AI model versions) -------
# The service gets a fake `model_settings` scope — no test may reach the real database.

_COMMITTED_VERSION = "v1-sim-20261110-xgbrank"
_ADMIN = "33333333-3333-3333-3333-333333333333"


class _FakeSettingsScope:
    def __init__(self):
        self.rows: dict[str, SimpleNamespace] = {}
        self.upserts: list[tuple] = []

    @asynccontextmanager
    async def __call__(self):
        yield self

    async def get(self, key):
        return self.rows.get(key)

    async def upsert(self, key, value, updated_by):
        self.upserts.append((key, value, updated_by))
        self.rows[key] = SimpleNamespace(
            value=value, updated_at=datetime(2026, 11, 30, tzinfo=UTC), updated_by=updated_by
        )


@pytest.fixture
def settings_scope(monkeypatch: pytest.MonkeyPatch):
    # Popularity mode to start with; the live model is restored after each test.
    monkeypatch.setattr(model_registry, "_preference_model", None)
    monkeypatch.setattr(model_registry, "_loaded_version", None)
    scope = _FakeSettingsScope()
    service = AdminService(
        _FakeInteractionRepository(), _FakeProductClient(), _SETTINGS, None, settings_scope=scope
    )
    app.dependency_overrides[get_admin_service] = lambda: service
    yield scope
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("path", "message"),
    [
        (f"/admin/models/{_COMMITTED_VERSION}/files/..model_card.png", "Tên tệp không hợp lệ"),
        ("/admin/models/v1-..-x/files/metrics_bar.png", "Tên phiên bản không hợp lệ"),
    ],
    ids=["name", "version"],
)
def test_report_file_with_dot_dot_is_bad_request_AC22(settings_scope, path, message) -> None:
    response = client.get(path, headers=_KEY)

    assert response.status_code == 400
    body = response.json()
    assert body["message"] == message
    assert body["error"]["code"] == "BAD_REQUEST"


def test_activate_in_popularity_mode_switches_to_the_model_and_persists_AC12_AC29(
    settings_scope,
) -> None:
    response = client.put(
        "/admin/models/active",
        json={"version": _COMMITTED_VERSION},
        headers={**_KEY, "X-User-Id": _ADMIN},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["mode"], data["activeVersion"], data["updatedBy"]) == (
        "model",
        _COMMITTED_VERSION,
        _ADMIN,
    )
    # Other committed versions may sit next to it; exactly one is active.
    assert [item["version"] for item in data["items"] if item["isActive"]] == [_COMMITTED_VERSION]
    assert settings_scope.upserts == [("active_model_version", _COMMITTED_VERSION, UUID(_ADMIN))]
    assert get_preference_model()[1]["version"] == _COMMITTED_VERSION


def test_activate_of_a_broken_version_is_bad_request_and_keeps_the_live_model_AC17(
    settings_scope, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_registry, "MODELS_DIR", tmp_path)
    folder = tmp_path / "v2-sim-20261120-xgbrank"
    folder.mkdir()
    (folder / "model.json").write_text("{}", encoding="utf-8")
    (folder / "model_card.json").write_text(
        json.dumps({"version": folder.name, "feature_schema_version": "rec-v0"}), encoding="utf-8"
    )

    response = client.put(
        "/admin/models/active",
        json={"version": folder.name},
        headers={**_KEY, "X-User-Id": _ADMIN},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["message"].startswith("Không thể nạp phiên bản này: ")
    assert "/" not in body["message"]  # short reason only, never the model path
    assert body["error"]["code"] == "BAD_REQUEST"
    assert get_preference_model() is None
    assert settings_scope.upserts == []
