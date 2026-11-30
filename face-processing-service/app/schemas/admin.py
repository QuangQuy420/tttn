"""Response DTOs for the `/admin/*` endpoints (face-shape model info, model versions + analytics).

Field names are camelCase on purpose (no alias generator). `from`/`to` are the exception:
`from` is a Python keyword, so the range fields are `date_from`/`date_to` and serialize
by alias (FastAPI serializes `response_model` by alias).
"""
import uuid
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.db.models import FaceShape


class ClassMetrics(BaseModel):
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    support: int | None = None


class FaceShapeModelMetrics(BaseModel):
    accuracy: float | None = None
    macroF1: float | None = None
    perClass: dict[str, ClassMetrics] | None = None


class FaceShapeModelInfo(BaseModel):
    """`method = "rule"` → `modelVersion = "rule-v0"` and every other field is `None`."""

    method: Literal["ml", "rule"]
    modelVersion: str
    algorithm: str | None = None
    classes: list[str] | None = None
    metrics: FaceShapeModelMetrics | None = None
    createdAt: str | None = None


class DateRangeResponse(BaseModel):
    """Inclusive calendar-day range (`Asia/Ho_Chi_Minh`) echoed back as `from`/`to`."""

    date_from: date = Field(serialization_alias="from")
    date_to: date = Field(serialization_alias="to")


class FaceShapeCount(BaseModel):
    faceShape: FaceShape
    count: int


class FaceShapeDistributionResponse(DateRangeResponse):
    """Always 6 `items`, in `FaceShape` enum order (zero-filled)."""

    total: int
    items: list[FaceShapeCount]


# --- Model versions (plan 2026-11-30) — field names follow infra/contracts ----------------


class HeadlineMetric(BaseModel):
    key: Literal["accuracy", "macroF1"]
    value: float | None = None


class ModelVersionItem(BaseModel):
    version: str
    algorithm: str | None = None
    trainedAt: str | None = None
    headlineMetrics: list[HeadlineMetric]
    isActive: bool
    hasReport: bool


class ModelList(BaseModel):
    """`mode = "rule"` → `activeVersion` is `None` and no item is active. `updatedAt` /
    `updatedBy` come from the stored row, `None` when it is not the active version."""

    mode: Literal["ml", "rule"]
    activeVersion: str | None = None
    updatedAt: str | None = None
    updatedBy: uuid.UUID | None = None
    items: list[ModelVersionItem]


class ModelDetailMetrics(BaseModel):
    accuracy: float | None = None
    macroF1: float | None = None
    brier: float | None = None
    nTest: int | None = None
    cvMacroF1: float | None = None
    cvFolds: int | None = None
    cvMacroF1Calibrated: float | None = None
    perClass: dict[str, ClassMetrics] | None = None


class PersonsPerSplit(BaseModel):
    train: int | None = None
    val: int | None = None
    test: int | None = None


class TrainingData(BaseModel):
    nImages: int | None = None
    nPersons: int | None = None
    personsPerSplit: PersonsPerSplit | None = None
    counts: dict[str, dict[str, int]] | None = None


class ReportComparisonRow(BaseModel):
    algo: str
    name: str | None = None
    accuracy: float | None = None
    macroPrecision: float | None = None
    macroRecall: float | None = None
    macroF1: float | None = None
    weightedF1: float | None = None
    cvMacroF1: float | None = None
    brier: float | None = None
    isBest: bool


class ReportImage(BaseModel):
    name: str


class ModelReport(BaseModel):
    comparison: list[ReportComparisonRow]
    images: list[ReportImage]


class FaceModelDetail(BaseModel):
    """One version's card (+ its `report/` folder; `report` is `None` without one)."""

    version: str
    algorithm: str | None = None
    estimator: str | None = None
    trainedAt: str | None = None
    createdAt: str | None = None
    isActive: bool
    modelSizeMb: float | None = None
    bestParams: dict[str, Any] | None = None
    calibration: dict[str, Any] | None = None
    selection: str | None = None
    classes: list[str] | None = None
    featureNames: list[str] | None = None
    featureSchemaVersion: str | None = None
    metrics: ModelDetailMetrics
    trainingData: TrainingData
    libraryVersions: dict[str, Any] | None = None
    report: ModelReport | None = None


class ModelFile(BaseModel):
    name: str
    contentType: Literal["image/png"] = "image/png"
    dataBase64: str


class ActivateModelRequest(BaseModel):
    version: str
