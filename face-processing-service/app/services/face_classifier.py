"""Face-shape classifiers behind one interface: the trained ML model or the old rules.

`load_classifier(settings)` picks one by `FACE_SHAPE_CLASSIFIER`. At boot `initialize_classifier`
puts the live classifier in a module-level holder (the version chosen on the admin page when it
loads, else the env one), so a missing/mismatched env model stops the service before it serves
traffic instead of failing on the first request. `activate(version)` swaps the holder at runtime
(admin page); a request keeps the classifier it captured, so a swap never changes a running one.
"""
import asyncio
import json
import logging
import os
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version as package_version
from typing import Any, Literal, Protocol

import joblib
import numpy as np
import sklearn
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.db.models import FaceShape
from app.ml import face_features
from app.repositories.model_settings_repository import IModelSettingsRepository
from app.schemas.face import FaceMeasurements
from app.services.face_shape_service import classify_face_shape

logger = logging.getLogger(__name__)

# Exported models live in `models/face_shape/<version>/` (see ml/face-shape, plan 07).
MODELS_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "models", "face_shape")
_MODEL_FILE = "model.joblib"
_MODEL_CARD_FILE = "model_card.json"

RULE_MODEL_VERSION = "rule-v0"
# Card `algorithm` of an XGBoost export (ml/face-shape ALGO_NAMES["xgb"]).
_XGBOOST_ALGORITHM = "XGBoost"


# Exported model id `<run-name>-<algo>` — validated before it is ever joined into a path.
VERSION_PATTERN = re.compile(r"v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*")

# Short Vietnamese reasons shown to the admin (`ModelLoadError.reason`); the English message
# (with paths / raw errors) is for logs and startup only.
REASON_MISSING_FILE = "thiếu tệp mô hình"
REASON_BAD_CARD = "không đọc được model card"
REASON_FEATURE_SCHEMA = "lược đồ đặc trưng không khớp"
REASON_CLASSES = "danh sách lớp không hợp lệ"
REASON_LIBRARY = "phiên bản thư viện không tương thích"
REASON_MODEL_FILE = "không nạp được tệp mô hình"


class ModelLoadError(Exception):
    """The configured model can't be served (missing files or schema/version mismatch).
    `str(exc)` is the English detail for logs; `reason` is safe to show to a client."""

    def __init__(self, message: str, reason: str = REASON_MODEL_FILE) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ClassificationResult:
    face_shape: FaceShape
    confidence: float
    probabilities: dict[FaceShape, float]
    method: Literal["ml", "rule"]
    model_version: str


class FaceShapeClassifier(Protocol):
    name: str
    version: str
    # The loaded `model_card.json` (ML) or `None` (rule) — read by the admin model-info API.
    model_card: dict | None

    def predict(
        self, features: dict[str, float], legacy: FaceMeasurements
    ) -> ClassificationResult:
        """Classify one face from its geometric `features` (ML) or `legacy` measurements (rule)."""


class RuleBasedClassifier:
    """Wraps the threshold rules (`classify_face_shape`) unchanged. `probabilities` is the
    one-hot of the rule label so downstream scoring (FaceFit) still works."""

    name = "rule"
    version = RULE_MODEL_VERSION
    model_card = None

    def predict(
        self, features: dict[str, float], legacy: FaceMeasurements
    ) -> ClassificationResult:
        face_shape, confidence = classify_face_shape(legacy)
        probabilities = {shape: (1.0 if shape == face_shape else 0.0) for shape in FaceShape}
        return ClassificationResult(
            face_shape=face_shape,
            confidence=confidence,
            probabilities=probabilities,
            method="rule",
            model_version=self.version,
        )


class SklearnFaceShapeClassifier:
    """Serves an exported scikit-learn model (`predict_proba`) with its model card."""

    name = "ml"

    def __init__(self, model: Any, model_card: dict) -> None:
        self._model = model
        self._feature_names: list[str] = list(model_card["feature_names"])
        self._classes = [FaceShape(c) for c in _model_class_names(model, model_card["classes"])]
        self.version: str = model_card["version"]
        self.model_card: dict | None = model_card

    def predict(
        self, features: dict[str, float], legacy: FaceMeasurements
    ) -> ClassificationResult:
        vector = np.array([[features[name] for name in self._feature_names]], dtype=np.float64)
        proba = self._model.predict_proba(vector)[0]
        probabilities = {
            shape: round(float(p), 4) for shape, p in zip(self._classes, proba)
        }
        face_shape = max(probabilities, key=probabilities.__getitem__)
        return ClassificationResult(
            face_shape=face_shape,
            confidence=probabilities[face_shape],
            probabilities=probabilities,
            method="ml",
            model_version=self.version,
        )


def _check_library_version(model_card: dict) -> None:
    """Different sklearn major → refuse to load; any other difference → warning."""
    trained = str(model_card.get("library_versions", {}).get("sklearn", ""))
    installed = sklearn.__version__
    if not trained:
        logger.warning("Model card has no sklearn version — cannot check it against %s", installed)
        return
    if trained.split(".")[0] != installed.split(".")[0]:
        raise ModelLoadError(
            f"Model was trained with scikit-learn {trained} but {installed} is installed "
            "(different major version).",
            REASON_LIBRARY,
        )
    if trained != installed:
        logger.warning(
            "Model was trained with scikit-learn %s but %s is installed", trained, installed
        )


def _check_xgboost_version(model_card: dict) -> None:
    """XGBoost exports only: the pickle needs xgboost installed; another version → warning.
    Reads the installed version from package metadata, so loading an SVM never imports it."""
    if model_card.get("algorithm") != _XGBOOST_ALGORITHM:
        return
    try:
        installed = package_version("xgboost")
    except PackageNotFoundError as exc:
        raise ModelLoadError(
            "Model is an XGBoost model but xgboost is not installed.", REASON_LIBRARY
        ) from exc
    trained = str(model_card.get("library_versions", {}).get("xgboost") or "")
    if trained != installed:
        logger.warning(
            "Model was trained with xgboost %s but %s is installed", trained or "?", installed
        )


def _model_class_names(model: Any, card_classes: list[str]) -> list[str]:
    """`classes_` as shape names, in `predict_proba` column order. XGBoost models are trained
    on integer labels: `classes_` exactly `0..n-1` maps index → `card_classes[i]`, which is
    only valid when the card lists the names sorted (training encodes labels by sorted name)."""
    classes = list(getattr(model, "classes_", []))
    if (
        classes
        and all(isinstance(c, (int, np.integer)) for c in classes)
        and [int(c) for c in classes] == list(range(len(card_classes)))
    ):
        if list(card_classes) != sorted(card_classes):
            raise ModelLoadError(
                f"Model has integer classes_ but its card classes {card_classes} are not sorted.",
                REASON_CLASSES,
            )
        return [str(card_classes[int(c)]) for c in classes]
    return [str(c) for c in classes]


def model_dir(version: str) -> str:
    """Folder of one exported version (`MODELS_DIR` read at call time)."""
    return os.path.join(MODELS_DIR, version)


def list_model_versions() -> list[str]:
    """Names of every version folder under `MODELS_DIR`, sorted (cards are not read here)."""
    if not os.path.isdir(MODELS_DIR):
        return []
    return sorted(
        name for name in os.listdir(MODELS_DIR) if os.path.isdir(os.path.join(MODELS_DIR, name))
    )


def _load_sklearn_classifier(version: str) -> SklearnFaceShapeClassifier:
    """Pure loader: validates and returns the classifier, assigns nothing."""
    model_dir_path = model_dir(version)
    model_path = os.path.join(model_dir_path, _MODEL_FILE)
    card_path = os.path.join(model_dir_path, _MODEL_CARD_FILE)
    for path in (model_path, card_path):
        if not os.path.isfile(path):
            raise ModelLoadError(
                f"Face-shape model file not found: {os.path.abspath(path)}", REASON_MISSING_FILE
            )

    try:
        with open(card_path, encoding="utf-8") as f:
            model_card = json.load(f)
    except (OSError, ValueError) as exc:
        raise ModelLoadError(f"Model {version} card cannot be read: {exc}", REASON_BAD_CARD) from exc
    if not isinstance(model_card, dict):
        raise ModelLoadError(f"Model {version} card is not a JSON object.", REASON_BAD_CARD)

    schema_version = str(model_card.get("feature_schema_version"))
    if schema_version != face_features.FEATURE_SCHEMA_VERSION:
        raise ModelLoadError(
            f"Model {version} uses feature schema {schema_version}, "
            f"service computes schema {face_features.FEATURE_SCHEMA_VERSION}.",
            REASON_FEATURE_SCHEMA,
        )
    if list(model_card.get("feature_names", [])) != list(face_features.FEATURE_NAMES):
        raise ModelLoadError(
            f"Model {version} feature_names do not match FEATURE_NAMES.", REASON_FEATURE_SCHEMA
        )
    expected_classes = {shape.value for shape in FaceShape}
    card_classes = model_card.get("classes", [])
    if len(card_classes) != len(expected_classes) or set(card_classes) != expected_classes:
        raise ModelLoadError(
            f"Model {version} classes {card_classes} are not the 6 FaceShape values.",
            REASON_CLASSES,
        )
    if model_card.get("version") != version:
        logger.warning(
            "Model card version %s does not match its folder name %s",
            model_card.get("version"),
            version,
        )
    _check_library_version(model_card)
    _check_xgboost_version(model_card)

    try:
        model = joblib.load(model_path)
    except Exception as exc:  # unpickling runs arbitrary class code - any error means "cannot serve"
        raise ModelLoadError(
            f"Model {version} file cannot be loaded: {exc}", REASON_MODEL_FILE
        ) from exc
    model_classes = _model_class_names(model, card_classes)
    if set(model_classes) != expected_classes or len(model_classes) != len(expected_classes):
        raise ModelLoadError(
            f"Model {version} classes_ {model_classes} are not the 6 FaceShape values.",
            REASON_CLASSES,
        )

    logger.info("Loaded face-shape model %s from %s", model_card["version"], model_dir_path)
    return SklearnFaceShapeClassifier(model, model_card)


def load_classifier(settings: Settings) -> FaceShapeClassifier:
    """Build the classifier chosen by `FACE_SHAPE_CLASSIFIER`. Raises `ModelLoadError` when
    the ML model can't be served. `rule` mode never touches the model folder."""
    if settings.FACE_SHAPE_CLASSIFIER == "rule":
        logger.info("Using the rule-based face-shape classifier (%s)", RULE_MODEL_VERSION)
        return RuleBasedClassifier()
    return _load_sklearn_classifier(settings.FACE_SHAPE_MODEL_VERSION)


# The live classifier. Empty until startup (or the first `get_face_shape_classifier()` call
# when the startup hook did not run, e.g. in tests); replaced by `activate`.
_classifier: FaceShapeClassifier | None = None
# Serializes concurrent `activate` calls so the DB row and the live model end up the same.
_activate_lock = asyncio.Lock()


def get_face_shape_classifier() -> FaceShapeClassifier:
    """Process-wide live classifier — also a FastAPI `Depends` provider. Loads the env
    version on first access when the holder is empty."""
    global _classifier
    if _classifier is None:
        _classifier = load_classifier(get_settings())
    return _classifier


async def initialize_classifier(
    settings: Settings, read_stored_version: Callable[[], Awaitable[str | None]]
) -> FaceShapeClassifier:
    """Startup: `rule` mode wins (stored row ignored) → stored admin-page version when it
    loads → env version. A stored version that fails to load, or a DB read error, logs a
    WARNING and falls back to env; an env model that fails still raises `ModelLoadError`."""
    global _classifier
    if settings.FACE_SHAPE_CLASSIFIER != "rule":
        try:
            stored = await read_stored_version()
        except Exception:
            logger.warning(
                "Cannot read the stored face-shape model version - using %s from env",
                settings.FACE_SHAPE_MODEL_VERSION,
                exc_info=True,
            )
            stored = None
        if stored and not VERSION_PATTERN.fullmatch(stored):
            logger.warning(
                "Stored face-shape model version %r is not a valid version name - using %s from env",
                stored,
                settings.FACE_SHAPE_MODEL_VERSION,
            )
            stored = None
        if stored:
            try:
                _classifier = await run_in_threadpool(_load_sklearn_classifier, stored)
                return _classifier
            except ModelLoadError as exc:
                logger.warning(
                    "Stored face-shape model %s cannot be loaded (%s) - using %s from env",
                    stored,
                    exc,
                    settings.FACE_SHAPE_MODEL_VERSION,
                )
    _classifier = await run_in_threadpool(load_classifier, settings)
    return _classifier


async def activate(
    version: str, repository: IModelSettingsRepository, updated_by: uuid.UUID
) -> SklearnFaceShapeClassifier:
    """Runtime swap: load `version` off the event loop → persist it → swap the live model.
    A failed load (`ModelLoadError`) or a failed write leaves the live model unchanged."""
    global _classifier
    async with _activate_lock:
        candidate = await run_in_threadpool(_load_sklearn_classifier, version)
        await repository.set_active_model_version(version, updated_by)
        _classifier = candidate
    logger.info("Activated face-shape model %s (by %s)", version, updated_by)
    return candidate
