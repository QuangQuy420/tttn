"""Plan 15 (admin AI analytics): `AdminService` (model info + face-shape distribution) and the
`/admin/*` router (internal-key gate, 400 on a bad date range).

No real DB — the repository and the classifier are small in-memory fakes; the router tests
override `get_admin_service` with a real `AdminService` built on those fakes.
"""
import asyncio
import base64
import datetime as dt
import json
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.db.models import FaceShape
from app.main import app
from app.repositories.model_settings_repository import get_model_settings_repository
from app.services import admin_service, face_classifier
from app.services.admin_service import AdminService, get_admin_service
from app.services.face_classifier import RuleBasedClassifier, load_classifier

_INTERNAL_KEY = {"X-Internal-Key": os.environ["INTERNAL_API_KEY"]}
_VN = ZoneInfo("Asia/Ho_Chi_Minh")

_CARD = {
    "version": "v-test-svm",
    "created_at": "2026-10-05T10:00:00Z",
    "algorithm": "svm",
    "classes": [shape.value for shape in FaceShape],
    "metrics": {
        "test_accuracy": 0.54,
        "test_macro_f1": 0.49,
        "per_class": {"OVAL": {"precision": 0.6, "recall": 0.5, "f1": 0.55, "support": 20}},
    },
}


class FakeFaceAnalysisRepository:
    """Returns fixed per-shape counts and records the `[start, end)` it was asked for."""

    def __init__(self, counts: dict[FaceShape, int]) -> None:
        self.counts = counts
        self.calls: list[tuple[dt.datetime, dt.datetime]] = []

    async def count_by_face_shape(self, start: dt.datetime, end: dt.datetime):
        self.calls.append((start, end))
        return self.counts


def _ml_classifier() -> SimpleNamespace:
    return SimpleNamespace(name="ml", version=_CARD["version"], model_card=_CARD)


# --- AdminService ---------------------------------------------------------------------


def test_model_info_maps_the_ml_model_card_ac1() -> None:
    info = AdminService(FakeFaceAnalysisRepository({}), _ml_classifier()).model_info()

    assert info.method == "ml"
    assert info.modelVersion == "v-test-svm"
    assert info.algorithm == "svm"
    assert info.createdAt == "2026-10-05T10:00:00Z"
    assert info.metrics.accuracy == 0.54
    assert info.metrics.macroF1 == 0.49
    assert info.metrics.perClass["OVAL"].f1 == 0.55


def test_model_info_in_rule_mode_reports_rule_without_metrics_ac3() -> None:
    info = AdminService(FakeFaceAnalysisRepository({}), RuleBasedClassifier()).model_info()

    assert info.method == "rule"
    assert info.modelVersion == "rule-v0"
    assert info.metrics is None
    assert info.algorithm is None


def test_distribution_pads_to_six_shapes_over_vietnam_days_ac7() -> None:
    repo = FakeFaceAnalysisRepository({FaceShape.OVAL: 3, FaceShape.ROUND: 1})
    service = AdminService(repo, RuleBasedClassifier())

    result = asyncio.run(service.face_shape_distribution(dt.date(2026, 9, 1), dt.date(2026, 9, 30)))

    assert [(item.faceShape, item.count) for item in result.items] == [
        (FaceShape.ROUND, 1),
        (FaceShape.SQUARE, 0),
        (FaceShape.OVAL, 3),
        (FaceShape.HEART, 0),
        (FaceShape.DIAMOND, 0),
        (FaceShape.OBLONG, 0),
    ]
    assert result.total == 4
    assert (result.date_from, result.date_to) == (dt.date(2026, 9, 1), dt.date(2026, 9, 30))
    # Inclusive `to` → half-open `[from 00:00, to+1 00:00)` in Asia/Ho_Chi_Minh.
    assert repo.calls == [
        (dt.datetime(2026, 9, 1, tzinfo=_VN), dt.datetime(2026, 10, 1, tzinfo=_VN))
    ]


def test_distribution_with_no_data_returns_six_zero_items_ac10() -> None:
    service = AdminService(FakeFaceAnalysisRepository({}), RuleBasedClassifier())

    result = asyncio.run(service.face_shape_distribution(dt.date(2026, 9, 1), dt.date(2026, 9, 30)))

    assert result.total == 0
    assert [item.count for item in result.items] == [0] * 6


# --- /admin router --------------------------------------------------------------------


@pytest.fixture
def repo() -> FakeFaceAnalysisRepository:
    return FakeFaceAnalysisRepository({FaceShape.HEART: 2})


@pytest.fixture
def client(repo: FakeFaceAnalysisRepository) -> Iterator[TestClient]:
    service = AdminService(repo, _ml_classifier())
    app.dependency_overrides[get_admin_service] = lambda: service
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_get_model_info_returns_envelope_ac1(client: TestClient) -> None:
    response = client.get("/admin/model-info", headers=_INTERNAL_KEY)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["method"] == "ml"
    assert body["data"]["modelVersion"] == "v-test-svm"
    assert body["data"]["metrics"]["accuracy"] == 0.54
    assert body["data"]["metrics"]["macroF1"] == 0.49


def test_get_face_shapes_serializes_from_to_and_items_ac7(client: TestClient) -> None:
    response = client.get(
        "/admin/analytics/face-shapes",
        params={"from": "2026-09-01", "to": "2026-09-30"},
        headers=_INTERNAL_KEY,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["from"] == "2026-09-01"
    assert data["to"] == "2026-09-30"
    assert data["total"] == 2
    assert len(data["items"]) == 6
    assert {"faceShape": "HEART", "count": 2} in data["items"]


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Key": "wrong-key"}])
def test_admin_routes_without_valid_internal_key_return_403_ac9(
    client: TestClient, headers: dict[str, str]
) -> None:
    for path in ("/admin/model-info", "/admin/analytics/face-shapes"):
        response = client.get(path, headers=headers)

        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"from": "2026-01-01", "to": "2026-04-30"}, "Khoảng thời gian tối đa là 90 ngày"),
        ({"from": "2026-09-30", "to": "2026-09-01"}, "Ngày bắt đầu phải trước hoặc bằng ngày kết thúc"),
    ],
)
def test_get_face_shapes_with_bad_range_returns_400_vietnamese_ac11(
    client: TestClient, repo: FakeFaceAnalysisRepository, params: dict[str, str], message: str
) -> None:
    response = client.get("/admin/analytics/face-shapes", params=params, headers=_INTERNAL_KEY)

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert body["message"] == message
    assert repo.calls == []


# --- Plan 2026-11-30 (admin AI model versions): /admin/models* -----------------------------

_ALL_VERSIONS = [  # newest training run first (items are sorted by `trainedAt` descending)
    "v5-full-real-synth-20261019-xgb",
    "v4-curated-real-synth-20261018-svm",
    "v3-curated-real-20261018-svm",
    "v2-full-real-20261005-svm",
    "v1-full-real-20260930-svm",
]
_ENV_VERSION = "v2-full-real-20261005-svm"
_V1_VERSION = "v1-full-real-20260930-svm"
_ADMIN_ID = "6f1c2a3b-4d5e-4f60-8a7b-9c0d1e2f3a4b"


class FakeModelSettingsRepository:
    """In-memory `model_settings` row — no database."""

    def __init__(self) -> None:
        self.row: SimpleNamespace | None = None
        self.writes: list[tuple[str, uuid.UUID]] = []

    async def get_active_model_version(self):
        return self.row

    async def set_active_model_version(self, version: str, updated_by: uuid.UUID):
        self.writes.append((version, updated_by))
        self.row = SimpleNamespace(
            value=version,
            updated_at=dt.datetime(2026, 11, 30, 9, 0, tzinfo=dt.timezone.utc),
            updated_by=updated_by,
        )
        return self.row


@pytest.fixture
def settings_repo() -> FakeModelSettingsRepository:
    return FakeModelSettingsRepository()


@pytest.fixture
def live_env_model(monkeypatch: pytest.MonkeyPatch):
    """The live classifier holder starts on the env version; restored after the test."""
    monkeypatch.setattr(
        face_classifier,
        "_classifier",
        load_classifier(Settings(FACE_SHAPE_CLASSIFIER="ml", FACE_SHAPE_MODEL_VERSION=_ENV_VERSION)),
    )
    return face_classifier.get_face_shape_classifier()


@pytest.fixture
def models_client(
    settings_repo: FakeModelSettingsRepository, live_env_model
) -> Iterator[TestClient]:
    app.dependency_overrides[get_model_settings_repository] = lambda: settings_repo
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_list_models_returns_every_version_with_exactly_one_active_ac1_ac3(
    models_client: TestClient,
) -> None:
    response = models_client.get("/admin/models", headers=_INTERNAL_KEY)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["mode"] == "ml"
    assert data["activeVersion"] == _ENV_VERSION
    assert data["updatedAt"] is None and data["updatedBy"] is None  # no row stored yet
    assert [item["version"] for item in data["items"]] == _ALL_VERSIONS
    assert [item["version"] for item in data["items"] if item["isActive"]] == [_ENV_VERSION]
    for item in data["items"]:
        assert [metric["key"] for metric in item["headlineMetrics"]] == ["accuracy", "macroF1"]
        assert all(metric["value"] is not None for metric in item["headlineMetrics"])
        assert item["hasReport"] is True


def test_model_detail_of_v5_has_training_date_comparison_and_images_ac5_ac7_ac8_ac26(
    models_client: TestClient,
) -> None:
    response = models_client.get(
        "/admin/models/v5-full-real-synth-20261019-xgb", headers=_INTERNAL_KEY
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["algorithm"] == "XGBoost"
    assert data["trainedAt"] == "2026-10-19T03:19:03+00:00"  # run time, not export time
    assert data["isActive"] is False
    assert set(data["metrics"]["perClass"]) == {shape.value for shape in FaceShape}
    comparison = data["report"]["comparison"]
    assert [row["algo"] for row in comparison] == [
        "rule_v0", "rule_v1_literature", "rule_v1_fitted", "svm", "rf", "xgb"
    ]
    assert [row["algo"] for row in comparison if row["isBest"]] == ["xgb"]
    assert {"name": "confusion_xgb.png"} in data["report"]["images"]


def test_model_file_returns_the_png_as_base64_ac8(models_client: TestClient) -> None:
    response = models_client.get(
        f"/admin/models/{_ENV_VERSION}/files/confusion_svm.png", headers=_INTERNAL_KEY
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "confusion_svm.png"
    assert data["contentType"] == "image/png"
    assert base64.b64decode(data["dataBase64"]).startswith(b"\x89PNG")


@pytest.mark.parametrize(
    ("path", "message"),
    [
        (f"/admin/models/{_ENV_VERSION}/files/..%5Cmodel_card.json", "Tên tệp không hợp lệ"),
        ("/admin/models/v2..%5Cx/files/confusion_svm.png", "Tên phiên bản không hợp lệ"),
    ],
)
def test_model_file_with_dotdot_returns_400_without_reading_a_file_ac22(
    models_client: TestClient, monkeypatch: pytest.MonkeyPatch, path: str, message: str
) -> None:
    def must_not_read(*args, **kwargs):
        raise AssertionError("a report file was read for an invalid name")

    monkeypatch.setattr(admin_service, "_read_report_file", must_not_read)

    response = models_client.get(path, headers=_INTERNAL_KEY)

    assert response.status_code == 400
    assert response.json()["message"] == message


def test_activate_switches_the_live_model_and_persists_the_row_ac12_ac15_ac30(
    models_client: TestClient, settings_repo: FakeModelSettingsRepository
) -> None:
    response = models_client.put(
        "/admin/models/active",
        json={"version": _V1_VERSION},
        headers={**_INTERNAL_KEY, "X-User-Id": _ADMIN_ID},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["activeVersion"] == _V1_VERSION
    assert [item["version"] for item in data["items"] if item["isActive"]] == [_V1_VERSION]
    assert data["updatedBy"] == _ADMIN_ID
    assert data["updatedAt"] is not None
    assert settings_repo.writes == [(_V1_VERSION, uuid.UUID(_ADMIN_ID))]
    # Next request (no restart) is served by the new model.
    assert face_classifier.get_face_shape_classifier().version == _V1_VERSION


def test_activate_of_a_broken_version_returns_400_and_keeps_the_live_model_ac17(
    models_client: TestClient,
    settings_repo: FakeModelSettingsRepository,
    live_env_model,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    # A version folder with a card but no `model.joblib`.
    broken = tmp_path / "v9-broken-20261130-svm"
    broken.mkdir()
    card = json.loads(
        (Path(face_classifier.MODELS_DIR) / _ENV_VERSION / "model_card.json").read_text()
    )
    (broken / "model_card.json").write_text(json.dumps({**card, "version": broken.name}))
    monkeypatch.setattr(face_classifier, "MODELS_DIR", str(tmp_path))

    response = models_client.put(
        "/admin/models/active",
        json={"version": broken.name},
        headers={**_INTERNAL_KEY, "X-User-Id": _ADMIN_ID},
    )

    assert response.status_code == 400
    assert response.json()["message"].startswith("Không thể nạp phiên bản này: ")
    assert face_classifier.get_face_shape_classifier() is live_env_model
    assert settings_repo.writes == []


def test_activate_in_rule_mode_returns_409_ac29(
    models_client: TestClient,
    settings_repo: FakeModelSettingsRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(face_classifier, "_classifier", RuleBasedClassifier())
    app.dependency_overrides[get_settings] = lambda: Settings(FACE_SHAPE_CLASSIFIER="rule")

    response = models_client.put(
        "/admin/models/active",
        json={"version": _V1_VERSION},
        headers={**_INTERNAL_KEY, "X-User-Id": _ADMIN_ID},
    )

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "CONFLICT"
    assert body["message"] == "Service đang ở chế độ luật ngưỡng do cấu hình"
    assert settings_repo.writes == []
    assert face_classifier.get_face_shape_classifier().version == "rule-v0"
