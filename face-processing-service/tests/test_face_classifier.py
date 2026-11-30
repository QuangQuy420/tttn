"""Unit tests for the face-shape classifiers (`app/services/face_classifier.py`) and for
`FaceAnalysisService.analyze_and_store` wiring them in (plan 08).

Main flow only. The ML tests use the committed `v2-full-real-20261005-svm` export; no MediaPipe
model or real photo is needed (`analyze_face` is replaced by a stub in the service test).
"""
import asyncio
import threading
import uuid
from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.db.models import FaceShape
from app.ml.face_features import FEATURE_NAMES
from app.schemas.face import FaceMeasurements, FaceQuality
from app.services import face_analysis_service, face_classifier
from app.services.face_analysis_service import FaceAnalysisService
from app.services.face_classifier import (
    ModelLoadError,
    RuleBasedClassifier,
    SklearnFaceShapeClassifier,
    load_classifier,
)
from app.services.face_shape_service import FaceAnalysisOutcome, classify_face_shape

MODEL_VERSION = "v2-full-real-20261005-svm"

_LEGACY = FaceMeasurements(
    face_length=0.4,
    forehead_width=0.3,
    cheekbone_width=0.35,
    jaw_width=0.3,
    length_to_width_ratio=1.3,
    cheekbone_to_jaw_ratio=0.9,
    forehead_to_jaw_ratio=1.0,
)
# Any finite value per feature is enough to exercise `predict_proba`.
_FEATURES = {name: 1.0 for name in FEATURE_NAMES}


def _settings(**overrides) -> Settings:
    return Settings(**{"FACE_SHAPE_MODEL_VERSION": MODEL_VERSION, **overrides})


def test_rule_classifier_matches_classify_face_shape() -> None:
    result = load_classifier(_settings(FACE_SHAPE_CLASSIFIER="rule")).predict(_FEATURES, _LEGACY)

    expected_shape, expected_confidence = classify_face_shape(_LEGACY)
    assert result.face_shape == expected_shape == FaceShape.OBLONG
    assert result.confidence == expected_confidence
    assert result.method == "rule"
    assert result.model_version == "rule-v0"
    assert result.probabilities[FaceShape.OBLONG] == 1.0
    assert sum(result.probabilities.values()) == 1.0


def test_ml_classifier_returns_calibrated_probabilities() -> None:
    classifier = load_classifier(_settings(FACE_SHAPE_CLASSIFIER="ml"))

    result = classifier.predict(_FEATURES, _LEGACY)

    assert isinstance(classifier, SklearnFaceShapeClassifier)
    assert result.method == "ml"
    assert result.model_version == MODEL_VERSION
    assert set(result.probabilities) == set(FaceShape)
    assert sum(result.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert result.confidence == max(result.probabilities.values())
    assert result.face_shape == max(result.probabilities, key=result.probabilities.__getitem__)


def test_ml_classifier_still_loads_previous_model_version_for_rollback() -> None:
    result = load_classifier(
        _settings(FACE_SHAPE_CLASSIFIER="ml", FACE_SHAPE_MODEL_VERSION="v1-full-real-20260930-svm")
    ).predict(_FEATURES, _LEGACY)

    assert result.model_version == "v1-full-real-20260930-svm"
    assert sum(result.probabilities.values()) == pytest.approx(1.0, abs=1e-3)


def test_classifiers_keep_model_card_for_admin_model_info() -> None:
    ml = load_classifier(_settings(FACE_SHAPE_CLASSIFIER="ml"))
    rule = load_classifier(_settings(FACE_SHAPE_CLASSIFIER="rule"))

    assert ml.model_card["version"] == MODEL_VERSION
    assert "test_accuracy" in ml.model_card["metrics"]
    assert rule.model_card is None


def test_ml_classifier_with_missing_model_version_fails_to_load() -> None:
    with pytest.raises(ModelLoadError):
        load_classifier(_settings(FACE_SHAPE_CLASSIFIER="ml", FACE_SHAPE_MODEL_VERSION="no-such-model"))


class _RecordingRepo:
    def __init__(self) -> None:
        self.created: dict | None = None

    async def create(self, **kwargs):
        self.created = kwargs
        return SimpleNamespace(id=uuid.uuid4())


class _FakeStorage:
    def upload(self, key: str, data: bytes, content_type: str) -> None:
        pass

    def get_presigned_url(self, key: str) -> str:
        return f"http://minio/{key}"


def test_analyze_and_store_runs_off_the_event_loop_and_persists_model_fields(monkeypatch) -> None:
    calls: dict = {}

    def fake_analyze_face(data, classifier, max_yaw_deg, min_cheek_px):
        calls["thread"] = threading.get_ident()
        calls["max_yaw_deg"] = max_yaw_deg
        calls["min_cheek_px"] = min_cheek_px
        return FaceAnalysisOutcome(
            measurements=_LEGACY,
            result=classifier.predict(_FEATURES, _LEGACY),
            quality=FaceQuality(yaw=3.2, pitch=-1.0, roll=0.5),
        )

    monkeypatch.setattr(face_analysis_service, "analyze_face", fake_analyze_face)
    repo = _RecordingRepo()
    service = FaceAnalysisService(_FakeStorage(), repo, RuleBasedClassifier(), 25.0)

    response = asyncio.run(
        service.analyze_and_store(uuid.uuid4(), b"img", "face.jpg", "image/jpeg")
    )

    assert calls["thread"] != threading.get_ident()
    assert calls["max_yaw_deg"] == 25.0
    assert calls["min_cheek_px"] == 80.0
    assert repo.created["method"] == "rule"
    assert repo.created["model_version"] == "rule-v0"
    assert repo.created["probabilities"]["OBLONG"] == 1.0
    assert response.method == "rule"
    assert response.modelVersion == "rule-v0"
    assert response.quality == FaceQuality(yaw=3.2, pitch=-1.0, roll=0.5)
    assert response.probabilities[FaceShape.OBLONG] == 1.0


# --- Plan 2026-11-30 (admin AI model versions): runtime switch, startup resolution, XGBoost ---

V1_VERSION = "v1-full-real-20260930-svm"
V5_XGB_VERSION = "v5-full-real-synth-20261019-xgb"


class _FakeModelSettingsRepository:
    """In-memory `IModelSettingsRepository` — records every write, no database."""

    def __init__(self) -> None:
        self.writes: list[tuple[str, uuid.UUID]] = []

    async def get_active_model_version(self):
        return None

    async def set_active_model_version(self, version: str, updated_by: uuid.UUID):
        self.writes.append((version, updated_by))
        return SimpleNamespace(value=version, updated_by=updated_by)


@pytest.fixture
def live_v2(monkeypatch):
    """The live holder starts on the v2 model; restored after the test."""
    monkeypatch.setattr(face_classifier, "_classifier", load_classifier(_settings()))
    return face_classifier.get_face_shape_classifier()


def _stub_analyze_face(monkeypatch) -> None:
    def fake_analyze_face(data, classifier, max_yaw_deg, min_cheek_px):
        return FaceAnalysisOutcome(
            measurements=_LEGACY,
            result=classifier.predict(_FEATURES, _LEGACY),
            quality=FaceQuality(yaw=0.0, pitch=0.0, roll=0.0),
        )

    monkeypatch.setattr(face_analysis_service, "analyze_face", fake_analyze_face)


def _analyze_with(classifier) -> dict:
    repo = _RecordingRepo()
    service = FaceAnalysisService(_FakeStorage(), repo, classifier, 25.0)
    asyncio.run(service.analyze_and_store(uuid.uuid4(), b"img", "face.jpg", "image/jpeg"))
    return repo.created


def test_activate_swaps_the_classifier_of_the_next_analysis_and_persists_it_ac12_ac13_ac15(
    monkeypatch, live_v2
) -> None:
    _stub_analyze_face(monkeypatch)
    repo = _FakeModelSettingsRepository()
    admin_id = uuid.uuid4()

    activated = asyncio.run(face_classifier.activate(V1_VERSION, repo, admin_id))

    assert activated.version == V1_VERSION
    assert repo.writes == [(V1_VERSION, admin_id)]
    # The next request's dependency returns the new model, and its analysis row records it.
    created = _analyze_with(face_classifier.get_face_shape_classifier())
    assert created["model_version"] == V1_VERSION
    assert created["method"] == "ml"


def test_request_that_captured_the_old_classifier_finishes_with_it(monkeypatch, live_v2) -> None:
    _stub_analyze_face(monkeypatch)
    captured = face_classifier.get_face_shape_classifier()  # captured by a running request

    asyncio.run(face_classifier.activate(V1_VERSION, _FakeModelSettingsRepository(), uuid.uuid4()))

    assert _analyze_with(captured)["model_version"] == MODEL_VERSION


def test_activate_of_a_missing_version_raises_and_keeps_the_live_model_ac17(live_v2) -> None:
    repo = _FakeModelSettingsRepository()

    with pytest.raises(ModelLoadError):
        asyncio.run(face_classifier.activate("v9-no-such-model-svm", repo, uuid.uuid4()))

    assert face_classifier.get_face_shape_classifier() is live_v2
    assert repo.writes == []


def test_startup_uses_the_stored_version_when_it_loads_ac15(monkeypatch) -> None:
    monkeypatch.setattr(face_classifier, "_classifier", None)

    async def stored() -> str:
        return V1_VERSION

    classifier = asyncio.run(face_classifier.initialize_classifier(_settings(), stored))

    assert classifier.version == V1_VERSION
    assert face_classifier.get_face_shape_classifier() is classifier


def test_startup_falls_back_to_env_when_the_stored_version_cannot_load_ac18(
    monkeypatch, caplog
) -> None:
    monkeypatch.setattr(face_classifier, "_classifier", None)

    async def stored() -> str:
        return "v9-no-such-model-svm"

    with caplog.at_level("WARNING", logger=face_classifier.__name__):
        classifier = asyncio.run(face_classifier.initialize_classifier(_settings(), stored))

    assert classifier.version == MODEL_VERSION
    assert face_classifier.get_face_shape_classifier() is classifier
    assert any(
        r.levelname == "WARNING" and "v9-no-such-model-svm" in r.getMessage() for r in caplog.records
    )


def test_xgboost_model_with_integer_classes_loads_and_predicts_ac19() -> None:
    classifier = load_classifier(_settings(FACE_SHAPE_MODEL_VERSION=V5_XGB_VERSION))

    result = classifier.predict(_FEATURES, _LEGACY)

    assert result.method == "ml"
    assert result.model_version == V5_XGB_VERSION
    assert set(result.probabilities) == set(FaceShape)
    assert sum(result.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert result.face_shape == max(result.probabilities, key=result.probabilities.__getitem__)
