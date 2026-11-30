"""PreferenceScore model — `(xgboost.Booster, model_card)` held in the module global
`_preference_model` (loaded at startup, swappable at runtime from the admin page).

`load_preference_model` runs inside the app lifespan (`app/main.py`) with the version resolved
there (admin-chosen DB row, else `PREFERENCE_MODEL_VERSION`). It raises when the version folder
is missing, the card's `feature_schema_version` differs from
`app.ml.features.FEATURE_SCHEMA_VERSION`, or the card lacks `price_band_edges` /
`calibration.{method,a,b,raw_score}`, so the app never serves scores from a mismatched model.

`activate(version, ...)` (admin `PUT /admin/models/active`) loads the candidate off the event
loop, persists it as the `active_model_version` row, then swaps the global. A failed load or
a failed write leaves the live model unchanged; requests already running keep the model they
captured (`get_preference_model()` is read once per request).

An empty version is legacy mode: nothing is loaded and `get_preference_model()` returns None
(tests stay model-free). `xgboost` is imported lazily so `import app.main` works without it.
`MODELS_DIR` is read at call time (tests monkeypatch it). The folder name a model was loaded
from is kept next to it (`get_active_version()`); the card `version` stays what `for-you` reports.
"""
import asyncio
import json
import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi.concurrency import run_in_threadpool

from app.ml.features import FEATURE_SCHEMA_VERSION
from app.repositories.model_settings_repository import (
    ACTIVE_MODEL_VERSION_KEY,
    IModelSettingsRepository,
    model_settings_repository_scope,
)

logger = logging.getLogger(__name__)

# Resolved from this file, not the CWD (tests run from `tests/`): <service>/models/preference.
MODELS_DIR = Path(__file__).resolve().parents[2] / "models" / "preference"
MODEL_FILE = "model.json"
CARD_FILE = "model_card.json"
# `calibration` keys `rank()` needs (with `price_band_edges`).
CALIBRATION_KEYS = ("method", "a", "b", "raw_score")

PreferenceModel = tuple[Any, dict[str, Any]]  # (xgboost.Booster, model_card)

_preference_model: PreferenceModel | None = None
# (model, folder name it was loaded from) — only trusted while that model is still
# `_preference_model`, so resetting `_preference_model` alone (tests) leaves no active version.
_loaded_version: tuple[PreferenceModel, str] | None = None
# Serializes `activate` so the persisted row and the in-memory model always end on the same version.
_activate_lock = asyncio.Lock()

SettingsScope = Callable[[], AbstractAsyncContextManager[IModelSettingsRepository]]


# Short Vietnamese reasons for the admin page (same wording as face-processing-service).
REASON_MISSING_FILES = "thiếu tệp mô hình"
REASON_BAD_CARD = "không đọc được model card"
REASON_SCHEMA_MISMATCH = "lược đồ đặc trưng không khớp"
REASON_INCOMPLETE_CARD = "model card thiếu thông tin bắt buộc"
REASON_BAD_MODEL_FILE = "không nạp được tệp mô hình"


class ModelLoadError(Exception):
    """The configured preference model cannot be served (missing files / schema mismatch).
    `str(exc)` is the English detail for logs; `reason` is a short Vietnamese text safe to show
    to the admin (no paths)."""

    def __init__(self, message: str, reason: str = REASON_BAD_MODEL_FILE) -> None:
        super().__init__(message)
        self.reason = reason


def load_preference_model(version: str) -> PreferenceModel | None:
    """Load `models/preference/{version}/` into the singleton; None (legacy mode) when
    `version` is empty. Raises `ModelLoadError` on a missing folder or schema mismatch."""
    global _preference_model, _loaded_version
    if not version.strip():
        _preference_model = None
        _loaded_version = None
        logger.warning("No preference model version set — legacy mode (preference = popularity)")
        return None
    _preference_model = _load(version)
    _loaded_version = (_preference_model, version.strip())
    logger.info("Loaded preference model %s", _preference_model[1].get("version", version))
    return _preference_model


def _load(version: str) -> PreferenceModel:
    """Pure loader: validate and build `models/preference/{version}/` without touching the
    singleton. Raises `ModelLoadError` (also for an empty version)."""
    version = version.strip()
    if not version:
        raise ModelLoadError("Preference model version is empty", REASON_MISSING_FILES)

    model_dir = MODELS_DIR / version
    model_path = model_dir / MODEL_FILE
    card_path = model_dir / CARD_FILE
    if not model_path.is_file() or not card_path.is_file():
        raise ModelLoadError(
            f"Preference model {version!r} not found in {model_dir}", REASON_MISSING_FILES
        )

    try:
        card: dict[str, Any] = json.loads(card_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ModelLoadError(
            f"Preference model {version!r} card is not valid JSON", REASON_BAD_CARD
        ) from exc
    if not isinstance(card, dict):
        raise ModelLoadError(
            f"Preference model {version!r} card is not a JSON object", REASON_BAD_CARD
        )
    schema = card.get("feature_schema_version")
    if schema != FEATURE_SCHEMA_VERSION:
        raise ModelLoadError(
            f"Preference model {version!r} has feature_schema_version {schema!r}, "
            f"code expects {FEATURE_SCHEMA_VERSION!r}",
            REASON_SCHEMA_MISMATCH,
        )
    # `rank()` reads these per request — fail at startup, not on the first recommendation.
    if not isinstance(card.get("price_band_edges"), list) or not card["price_band_edges"]:
        raise ModelLoadError(
            f"Preference model {version!r} card has no price_band_edges", REASON_INCOMPLETE_CARD
        )
    calibration = card.get("calibration")
    missing = [
        key
        for key in CALIBRATION_KEYS
        if not isinstance(calibration, dict) or calibration.get(key) is None
    ]
    if missing:
        raise ModelLoadError(
            f"Preference model {version!r} card has no calibration.{', calibration.'.join(missing)}",
            REASON_INCOMPLETE_CARD,
        )

    import xgboost

    try:
        booster = xgboost.Booster(model_file=str(model_path))
    except xgboost.core.XGBoostError as exc:
        raise ModelLoadError(
            f"Preference model {version!r} file cannot be read by xgboost", REASON_BAD_MODEL_FILE
        ) from exc
    return (booster, card)


def get_preference_model() -> PreferenceModel | None:
    """The live model (startup or last `activate`), or None in legacy mode."""
    return _preference_model


def get_active_version() -> str | None:
    """Folder name of the live model, or None in legacy mode."""
    return version_of(_preference_model)


def version_of(model: PreferenceModel | None) -> str | None:
    """Folder name `model` was loaded from by this module, or None (legacy mode, or a model
    that is no longer the tracked one)."""
    if model is None or _loaded_version is None or _loaded_version[0] is not model:
        return None
    return _loaded_version[1]


async def activate(
    version: str,
    updated_by: UUID | None,
    settings_scope: SettingsScope = model_settings_repository_scope,
) -> PreferenceModel:
    """Make `version` the live model: load it in a worker thread (`xgboost.Booster` blocks),
    upsert the `active_model_version` row, then swap the global. Raises `ModelLoadError` (or
    the DB error) with the live model unchanged."""
    global _preference_model, _loaded_version
    version = version.strip()
    async with _activate_lock:
        model = await run_in_threadpool(_load, version)
        async with settings_scope() as repository:
            await repository.upsert(ACTIVE_MODEL_VERSION_KEY, version, updated_by)
        _preference_model = model
        _loaded_version = (model, version)
    logger.info("Activated preference model %s (by %s)", version, updated_by)
    return model


def list_version_dirs() -> list[Path]:
    """Every version folder under `MODELS_DIR` (read at call time), sorted by name."""
    if not MODELS_DIR.is_dir():
        return []
    return sorted(path for path in MODELS_DIR.iterdir() if path.is_dir())
