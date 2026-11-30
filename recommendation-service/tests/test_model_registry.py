"""Unit tests for `app/core/model_registry.py` — the preference model loaded at startup
(plan 11, T3). The schema-mismatch check runs before `xgboost` is touched, so it uses a
fake model folder; the committed model is loaded once to prove the real card passes.
`activate` and the startup resolution (`app.main._load_startup_preference_model`) run over a
fake settings scope — never the real database.
"""
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest

from app import main
from app.core import model_registry
from app.core.config import Settings
from app.core.model_registry import ModelLoadError, get_preference_model, load_preference_model
from app.ml.features import FEATURE_SCHEMA_VERSION

_COMMITTED_VERSION = "v1-sim-20261110-xgbrank"


@pytest.fixture(autouse=True)
def _reset_singleton(monkeypatch: pytest.MonkeyPatch) -> None:
    # Restored after each test, so a loaded model never leaks into other tests.
    monkeypatch.setattr(model_registry, "_preference_model", None)
    monkeypatch.setattr(model_registry, "_loaded_version", None)


def _write_model(models_dir: Path, version: str, schema: str) -> None:
    folder = models_dir / version
    folder.mkdir(parents=True)
    (folder / "model.json").write_text("{}", encoding="utf-8")
    (folder / "model_card.json").write_text(
        json.dumps({"version": version, "feature_schema_version": schema}), encoding="utf-8"
    )


def test_load_raises_when_the_card_feature_schema_differs_from_the_code_AC12(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_registry, "MODELS_DIR", tmp_path)
    _write_model(tmp_path, "v-old", schema="rec-v0")

    with pytest.raises(ModelLoadError, match="feature_schema_version"):
        load_preference_model("v-old")
    assert get_preference_model() is None


def test_load_raises_when_the_card_has_no_calibration_AC57(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(model_registry, "MODELS_DIR", tmp_path)
    folder = tmp_path / "v-no-calibration"
    folder.mkdir()
    (folder / "model.json").write_text("{}", encoding="utf-8")
    (folder / "model_card.json").write_text(
        json.dumps(
            {
                "version": "v-no-calibration",
                "feature_schema_version": FEATURE_SCHEMA_VERSION,
                "price_band_edges": [900_000.0, 1_800_000.0, 4_200_000.0],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ModelLoadError, match="calibration"):
        load_preference_model("v-no-calibration")
    assert get_preference_model() is None


def test_load_with_an_empty_version_is_legacy_mode() -> None:
    assert load_preference_model("") is None
    assert get_preference_model() is None


def test_load_the_committed_model_holds_booster_and_card_AC12() -> None:
    booster, card = load_preference_model(_COMMITTED_VERSION)

    assert card["feature_schema_version"] == FEATURE_SCHEMA_VERSION
    assert card["version"] == _COMMITTED_VERSION
    assert hasattr(booster, "inplace_predict")
    assert get_preference_model() == (booster, card)


# --- Runtime switch + startup resolution (plan 2026-11-30 admin AI model versions) ---------
# A fake `model_settings` scope stands in for Postgres: no test here may reach the real DB
# (`conftest.py`'s `DATABASE_URL` points at a live local server).


class _FakeSettingsScope:
    """`model_settings_repository_scope` stand-in: one in-memory row store."""

    def __init__(self, rows: dict[str, str] | None = None, error: Exception | None = None):
        self.rows = dict(rows or {})
        self.upserts: list[tuple] = []
        self._error = error

    @asynccontextmanager
    async def __call__(self):
        if self._error is not None:
            raise self._error
        yield self

    async def get(self, key: str):
        value = self.rows.get(key)
        return SimpleNamespace(value=value) if value is not None else None

    async def upsert(self, key: str, value: str, updated_by) -> None:
        self.upserts.append((key, value, updated_by))
        self.rows[key] = value


_ADMIN = UUID("33333333-3333-3333-3333-333333333333")


def test_activate_loads_persists_then_swaps_the_live_model_AC12_AC15() -> None:
    scope = _FakeSettingsScope()

    booster, card = asyncio.run(model_registry.activate(_COMMITTED_VERSION, _ADMIN, scope))

    assert card["version"] == _COMMITTED_VERSION
    assert hasattr(booster, "inplace_predict")
    assert get_preference_model() == (booster, card)
    assert scope.upserts == [("active_model_version", _COMMITTED_VERSION, _ADMIN)]


def test_activate_of_a_missing_version_raises_and_keeps_the_live_model_AC17() -> None:
    live = (object(), {"version": "v0-old-20260101-xgb"})
    model_registry._preference_model = live  # restored by the autouse fixture
    scope = _FakeSettingsScope()

    with pytest.raises(ModelLoadError, match="not found"):
        asyncio.run(model_registry.activate("v9-missing-20990101-xgb", _ADMIN, scope))

    assert get_preference_model() is live
    assert scope.upserts == []


def test_startup_uses_the_admin_chosen_db_version_over_the_env_AC15(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope = _FakeSettingsScope({"active_model_version": _COMMITTED_VERSION})
    monkeypatch.setattr(main, "model_settings_repository_scope", scope)

    asyncio.run(main._load_startup_preference_model(Settings(PREFERENCE_MODEL_VERSION="")))

    assert get_preference_model()[1]["version"] == _COMMITTED_VERSION


def test_startup_falls_back_to_the_env_version_when_the_db_version_cannot_load_AC18(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    scope = _FakeSettingsScope({"active_model_version": "v9-missing-20990101-xgb"})
    monkeypatch.setattr(main, "model_settings_repository_scope", scope)

    with caplog.at_level(logging.WARNING, logger="app.main"):
        asyncio.run(
            main._load_startup_preference_model(Settings(PREFERENCE_MODEL_VERSION=_COMMITTED_VERSION))
        )

    assert get_preference_model()[1]["version"] == _COMMITTED_VERSION
    assert "v9-missing-20990101-xgb" in caplog.text


def test_startup_falls_back_to_the_env_version_when_the_db_is_unreachable_AC18(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    scope = _FakeSettingsScope(error=OSError("connection refused"))
    monkeypatch.setattr(main, "model_settings_repository_scope", scope)

    with caplog.at_level(logging.WARNING, logger="app.main"):
        asyncio.run(
            main._load_startup_preference_model(Settings(PREFERENCE_MODEL_VERSION=_COMMITTED_VERSION))
        )

    assert get_preference_model()[1]["version"] == _COMMITTED_VERSION
    assert "PREFERENCE_MODEL_VERSION" in caplog.text
