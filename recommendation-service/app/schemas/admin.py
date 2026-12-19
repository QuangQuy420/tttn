"""Pydantic DTOs for the `/admin/*` endpoints (responses wrapped in `ApiResponse[T]`).

camelCase field names written directly, like the other DTOs. `from` is a Python keyword, so
the range fields are `date_from` / `date_to` serialized as `from` / `to` (FastAPI serializes
`response_model` by alias).
"""
import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field

# Re-exported: the `source` filter Literal lives with the repository that applies it.
from app.repositories.interaction_repository import AnalyticsSource
# The 5 funnel event types (no UNLIKE) — `eventType` query values of the admin analytics.
FunnelEventType = Literal["VIEW", "TRY_ON", "LIKE", "ADD_TO_CART", "PURCHASE"]


class PreferenceMetricsDto(BaseModel):
    ndcgAt10: float | None
    hitRateAt10: float | None
    precisionAt10: float | None
    recallAt10: float | None


class PreferenceModelInfoDto(BaseModel):
    """`loaded=false` (legacy mode) → the model fields are null; the configured weights are
    always set."""

    loaded: bool
    version: str | None
    algorithm: str | None
    objective: str | None
    createdAt: str | None
    metrics: PreferenceMetricsDto | None
    alpha: float
    beta: float
    preferenceNorm: str


PreferenceMode = Literal["model", "popularity"]


class HeadlineMetricDto(BaseModel):
    key: Literal["ndcgAt10", "hitRateAt10"]
    value: float | None


class ModelVersionItemDto(BaseModel):
    version: str
    algorithm: str | None
    # `card.trained_at ?? card.created_at` (preference cards have no `trained_at`).
    trainedAt: str | None
    # Always 2 entries: `ndcgAt10`, `hitRateAt10`.
    headlineMetrics: list[HeadlineMetricDto]
    isActive: bool
    hasReport: bool


class ModelListDto(BaseModel):
    """`activeVersion` is the in-memory model (null in popularity mode); `updatedAt` /
    `updatedBy` come from the `active_model_version` row, null when there is no row or it
    names another version than `activeVersion`."""

    mode: PreferenceMode
    activeVersion: str | None
    updatedAt: str | None
    updatedBy: str | None
    items: list[ModelVersionItemDto]


class MetricCiDto(BaseModel):
    mean: float | None
    ciLow: float | None
    ciHigh: float | None


class PreferenceTestMetricsDto(BaseModel):
    ndcgAt5: MetricCiDto
    ndcgAt10: MetricCiDto
    hitRateAt5: MetricCiDto
    hitRateAt10: MetricCiDto
    precisionAt5: MetricCiDto
    precisionAt10: MetricCiDto
    recallAt5: MetricCiDto
    recallAt10: MetricCiDto


class PreferenceDetailMetricsDto(BaseModel):
    valNdcgAt10: float | None
    brierVal: float | None
    brierTest: float | None
    nUsers: float | None
    coverageAt10: float | None
    test: PreferenceTestMetricsDto


class PreferenceTrainingDataDto(BaseModel):
    source: str | None
    users: int | None
    items: int | None
    events: int | None
    catalogSource: str | None
    seeds: dict[str, Any] | None


class RankingSettingsDto(BaseModel):
    alpha: float
    beta: float
    preferenceNorm: str


class PreferenceComparisonRowDto(BaseModel):
    key: str
    valNdcgAt10: float | None
    ndcgAt10: MetricCiDto
    hitRateAt10: MetricCiDto
    isBest: bool


class ReportImageDto(BaseModel):
    name: str


class PreferenceReportDto(BaseModel):
    comparison: list[PreferenceComparisonRowDto]
    images: list[ReportImageDto]


class PublicValidationRowDto(BaseModel):
    key: str
    valNdcgAt10: float | None
    ndcgAt10: MetricCiDto
    hitRateAt10: MetricCiDto
    isBest: bool


class PublicValidationDatasetDto(BaseModel):
    key: str
    name: str
    citation: str | None
    users: int | None
    items: int | None
    events: int | None
    testUsers: int | None
    featureCount: int | None
    pValueVsPopularity: float | None
    rows: list[PublicValidationRowDto]


class PublicValidationDto(BaseModel):
    """`report/public_validation.json`: the same ranking protocol re-run on public real
    behavior logs (Taobao KDD 2018, Tmall IJCAI-15) - a side experiment, not this model."""

    generatedAt: str | None
    protocol: str | None
    note: str | None
    datasets: list[PublicValidationDatasetDto]


class PreferenceModelDetailDto(BaseModel):
    """Card fields passed through; `report` is null when the version has no report images."""

    version: str
    algorithm: str | None
    objective: str | None
    labelDefinition: str | None
    trainedAt: str | None
    createdAt: str | None
    isActive: bool
    modelSizeMb: float | None
    bestParams: dict[str, Any] | None
    calibration: dict[str, Any] | None
    featureNames: list[str]
    featureSchemaVersion: str | None
    usesFaceShapeFeatures: bool | None
    priceBandEdges: list[float]
    metrics: PreferenceDetailMetricsDto
    trainingData: PreferenceTrainingDataDto
    libraryVersions: dict[str, Any] | None
    ranking: RankingSettingsDto
    report: PreferenceReportDto | None
    publicValidation: PublicValidationDto | None = None


class ReportFileDto(BaseModel):
    name: str
    contentType: Literal["image/png"]
    dataBase64: str


class ActivateModelRequest(BaseModel):
    # Pattern checked by the service (400 "Tên phiên bản không hợp lệ", not VALIDATION_FAILED).
    version: str


class AnalyticsRangeDto(BaseModel):
    date_from: dt.date = Field(serialization_alias="from")
    date_to: dt.date = Field(serialization_alias="to")
    source: AnalyticsSource


class DailyEventCountsDto(BaseModel):
    date: dt.date
    # One key per funnel event type, zeros filled.
    counts: dict[FunnelEventType, int]


class DailyEventsDto(AnalyticsRangeDto):
    days: list[DailyEventCountsDto]


class FunnelStepDto(BaseModel):
    eventType: FunnelEventType
    users: int
    # `users / users of the previous step`; null for the first step or a previous step of 0.
    conversionFromPrevious: float | None


class FunnelDto(AnalyticsRangeDto):
    steps: list[FunnelStepDto]


class TopProductDto(BaseModel):
    productId: str
    count: int
    # null when the product is not in the published catalog or the catalog is unavailable.
    name: str | None
    slug: str | None
    thumbnailUrl: str | None


class TopProductsDto(AnalyticsRangeDto):
    eventType: FunnelEventType
    items: list[TopProductDto]
