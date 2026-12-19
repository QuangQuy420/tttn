"""Admin use-cases: preference model info and behavior analytics (plan 15, read-only), plus
the model versions of the "Model AI" page (list, detail, report file, switch the live model).

Date ranges are calendar days in `Asia/Ho_Chi_Minh`, both ends inclusive: `to` defaults to
today there, `from` to `to` − 29 days, at most `MAX_RANGE_DAYS` days. Every count is
aggregated in SQL by `IInteractionRepository`; this layer zero-fills, orders and enriches.
UNLIKE is not part of the admin analytics (only the 5 funnel types).

Model versions are the folders of `models/preference/` (`model_registry.MODELS_DIR`, read at
call time); a folder's optional `report/` holds the report bundle (`ml/recommendation`
`make export` / `make export-report`). `version` / `name` are checked against their patterns
before any path is built.
"""
import asyncio
import base64
import json
import logging
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends
from fastapi.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core import model_registry
from app.core.model_registry import (
    CARD_FILE,
    ModelLoadError,
    PreferenceModel,
    SettingsScope,
    get_preference_model,
)
from app.db.models import BehaviorEventType
from app.repositories.interaction_repository import (
    ADMIN_TIMEZONE_NAME,
    IInteractionRepository,
    get_interaction_repository,
)
from app.repositories.model_settings_repository import (
    ACTIVE_MODEL_VERSION_KEY,
    model_settings_repository_scope,
)
from app.repositories.product_client import (
    IProductServiceClient,
    get_product_service_client,
)
from app.schemas.admin import (
    AnalyticsSource,
    DailyEventCountsDto,
    DailyEventsDto,
    FunnelDto,
    FunnelEventType,
    FunnelStepDto,
    HeadlineMetricDto,
    MetricCiDto,
    ModelListDto,
    ModelVersionItemDto,
    PreferenceComparisonRowDto,
    PreferenceDetailMetricsDto,
    PreferenceMetricsDto,
    PreferenceModelDetailDto,
    PreferenceModelInfoDto,
    PreferenceReportDto,
    PreferenceTestMetricsDto,
    PreferenceTrainingDataDto,
    PublicValidationDatasetDto,
    PublicValidationDto,
    PublicValidationRowDto,
    RankingSettingsDto,
    ReportFileDto,
    ReportImageDto,
    TopProductDto,
    TopProductsDto,
)
from app.schemas.recommend import CatalogProductDto

logger = logging.getLogger(__name__)

ADMIN_TIMEZONE = ZoneInfo(ADMIN_TIMEZONE_NAME)
MAX_RANGE_DAYS = 90
DEFAULT_RANGE_DAYS = 30
# Bound on the top-products catalog enrichment (a cold cache reads every product-service page,
# each up to PRODUCT_SERVICE_TIMEOUT_SECONDS). Must stay well under api-gateway's 5 s
# downstream timeout, so a slow catalog gives null names (200) instead of a gateway 504.
ADMIN_CATALOG_TIMEOUT_SECONDS = 2.0

FUNNEL_EVENT_TYPES: tuple[BehaviorEventType, ...] = (
    BehaviorEventType.VIEW,
    BehaviorEventType.TRY_ON,
    BehaviorEventType.LIKE,
    BehaviorEventType.ADD_TO_CART,
    BehaviorEventType.PURCHASE,
)

# Model card `metrics.test` keys → response fields.
_CARD_METRIC_KEYS = {
    "ndcgAt10": "ndcg@10",
    "hitRateAt10": "hitrate@10",
    "precisionAt10": "precision@10",
    "recallAt10": "recall@10",
}


# Model card `metrics.test` keys of the detail's `metrics.test` block.
_DETAIL_TEST_METRIC_KEYS = {
    "ndcgAt5": "ndcg@5",
    "ndcgAt10": "ndcg@10",
    "hitRateAt5": "hitrate@5",
    "hitRateAt10": "hitrate@10",
    "precisionAt5": "precision@5",
    "precisionAt10": "precision@10",
    "recallAt5": "recall@5",
    "recallAt10": "recall@10",
}

# Same patterns as api-gateway's `PatternPipe`s; checked before any path is built.
_VERSION_PATTERN = re.compile(r"v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*")
_FILE_NAME_PATTERN = re.compile(r"[a-z0-9_]+\.png")
REPORT_DIR = "report"
REPORT_RESULTS_FILE = "preference_results.json"
PUBLIC_VALIDATION_FILE = "public_validation.json"
MAX_REPORT_FILE_BYTES = 1024 * 1024

_INVALID_RANGE_MESSAGE = "Khoảng thời gian không hợp lệ"
_INVALID_VERSION_MESSAGE = "Tên phiên bản không hợp lệ"
_INVALID_FILE_NAME_MESSAGE = "Tên tệp không hợp lệ"
_VERSION_NOT_FOUND_MESSAGE = "Không tìm thấy phiên bản mô hình"
_FILE_NOT_FOUND_MESSAGE = "Không tìm thấy tệp báo cáo"
_FILE_TOO_LARGE_MESSAGE = "Tệp báo cáo quá lớn"
_LOAD_FAILED_MESSAGE = "Không thể nạp phiên bản này: {reason}"


class InvalidDateRangeError(Exception):
    """The requested `from`/`to` range is invalid — carries the Vietnamese message."""


class InvalidModelRequestError(Exception):
    """Bad version / file name, oversized file or a version that cannot be loaded (400) —
    carries the Vietnamese message."""


class ModelVersionNotFoundError(Exception):
    """Unknown version folder or report file (404) — carries the Vietnamese message."""


class AdminService:
    def __init__(
        self,
        repository: IInteractionRepository,
        product_client: IProductServiceClient,
        settings: Settings,
        preference_model: PreferenceModel | None,
        *,
        settings_scope: SettingsScope = model_settings_repository_scope,
    ) -> None:
        self._repository = repository
        self._product_client = product_client
        self._settings = settings
        self._preference_model = preference_model
        self._settings_scope = settings_scope

    def model_info(self) -> PreferenceModelInfoDto:
        weights = {
            "alpha": self._settings.RANK_ALPHA,
            "beta": self._settings.RANK_BETA,
            "preferenceNorm": self._settings.PREFERENCE_NORM,
        }
        if self._preference_model is None:
            return PreferenceModelInfoDto(
                loaded=False,
                version=None,
                algorithm=None,
                objective=None,
                createdAt=None,
                metrics=None,
                **weights,
            )
        _, card = self._preference_model
        metrics = card.get("metrics")
        test = metrics.get("test") if isinstance(metrics, dict) else None
        return PreferenceModelInfoDto(
            loaded=True,
            version=card.get("version"),
            algorithm=card.get("algorithm"),
            objective=card.get("objective"),
            createdAt=card.get("created_at"),
            metrics=(
                PreferenceMetricsDto(
                    **{
                        field: _metric_mean(test, key)
                        for field, key in _CARD_METRIC_KEYS.items()
                    }
                )
                if isinstance(test, dict)
                else None
            ),
            **weights,
        )

    async def list_models(self) -> ModelListDto:
        return await self._model_list(self._preference_model)

    async def model_detail(self, version: str) -> PreferenceModelDetailDto:
        # File reads off the event loop, like the model load.
        return await run_in_threadpool(self._model_detail, version)

    async def report_file(self, version: str, name: str) -> ReportFileDto:
        return await run_in_threadpool(_report_file, version, name)

    def _model_detail(self, version: str) -> PreferenceModelDetailDto:
        model_dir, card = _version_card(version)
        test = _card_test_metrics(card)
        metrics = card.get("metrics") if isinstance(card.get("metrics"), dict) else {}
        val = metrics.get("val") if isinstance(metrics.get("val"), dict) else {}
        brier = metrics.get("brier") if isinstance(metrics.get("brier"), dict) else {}
        summary = card.get("training_data_summary")
        summary = summary if isinstance(summary, dict) else {}
        return PreferenceModelDetailDto(
            version=version,
            algorithm=card.get("algorithm"),
            objective=card.get("objective"),
            labelDefinition=card.get("label_definition"),
            trainedAt=_trained_at(card),
            createdAt=card.get("created_at"),
            isActive=version == model_registry.version_of(self._preference_model),
            modelSizeMb=_number(card.get("model_size_mb")),
            bestParams=card.get("best_params"),
            calibration=card.get("calibration"),
            featureNames=card.get("feature_names") or [],
            featureSchemaVersion=card.get("feature_schema_version"),
            usesFaceShapeFeatures=card.get("uses_face_shape_features"),
            priceBandEdges=card.get("price_band_edges") or [],
            metrics=PreferenceDetailMetricsDto(
                valNdcgAt10=_number(val.get("ndcg@10")),
                brierVal=_number(brier.get("val")),
                brierTest=_number(brier.get("test")),
                nUsers=_metric_mean(test, "n_users"),
                coverageAt10=_metric_mean(test, "coverage@10"),
                test=PreferenceTestMetricsDto(
                    **{
                        field: _metric_ci(test, key)
                        for field, key in _DETAIL_TEST_METRIC_KEYS.items()
                    }
                ),
            ),
            trainingData=PreferenceTrainingDataDto(
                source=summary.get("source"),
                users=summary.get("users"),
                items=summary.get("items"),
                events=summary.get("events"),
                catalogSource=summary.get("catalog_source"),
                seeds=summary.get("seeds"),
            ),
            libraryVersions=card.get("library_versions"),
            ranking=RankingSettingsDto(
                alpha=self._settings.RANK_ALPHA,
                beta=self._settings.RANK_BETA,
                preferenceNorm=self._settings.PREFERENCE_NORM,
            ),
            report=_report(model_dir / REPORT_DIR),
            publicValidation=_public_validation(model_dir / REPORT_DIR),
        )

    async def activate_model(self, version: str, user_id: UUID) -> ModelListDto:
        """Switch the live preference model (also out of popularity mode) and persist the
        choice; the live model is unchanged when the candidate fails to load."""
        await run_in_threadpool(_version_card, version)
        try:
            model = await model_registry.activate(version, user_id, self._settings_scope)
        except ModelLoadError as exc:
            # Full English detail (may hold a path) only in the log; the admin gets the short reason.
            logger.warning("Activating preference model %r failed: %s", version, exc)
            raise InvalidModelRequestError(
                _LOAD_FAILED_MESSAGE.format(reason=exc.reason)
            ) from exc
        return await self._model_list(model)

    async def _model_list(self, active_model: PreferenceModel | None) -> ModelListDto:
        # Folder name the live model was loaded from (what `activate` persists), not card `version`.
        active_version = model_registry.version_of(active_model)
        async with self._settings_scope() as settings_repository:
            row = await settings_repository.get(ACTIVE_MODEL_VERSION_KEY)
        row_matches = row is not None and active_version is not None and row.value == active_version
        items = await run_in_threadpool(_version_items, active_version)
        return ModelListDto(
            mode="model" if active_model is not None else "popularity",
            activeVersion=active_version,
            updatedAt=row.updated_at.isoformat() if row_matches else None,
            updatedBy=(
                str(row.updated_by) if row_matches and row.updated_by is not None else None
            ),
            items=items,
        )

    async def daily_events(
        self, date_from: date | None, date_to: date | None, source: AnalyticsSource
    ) -> DailyEventsDto:
        date_from, date_to = _resolve_range(date_from, date_to)
        start, end = _window(date_from, date_to)
        rows = await self._repository.daily_counts(start, end, source)
        counts: dict[date, dict[FunnelEventType, int]] = {}
        for offset in range((date_to - date_from).days + 1):
            counts[date_from + timedelta(days=offset)] = {
                event_type.value: 0 for event_type in FUNNEL_EVENT_TYPES
            }
        for day, event_type, count in rows:
            if day in counts and event_type in FUNNEL_EVENT_TYPES:
                counts[day][event_type.value] = count
        return DailyEventsDto(
            date_from=date_from,
            date_to=date_to,
            source=source,
            days=[
                DailyEventCountsDto(date=day, counts=day_counts)
                for day, day_counts in counts.items()
            ],
        )

    async def funnel(
        self, date_from: date | None, date_to: date | None, source: AnalyticsSource
    ) -> FunnelDto:
        date_from, date_to = _resolve_range(date_from, date_to)
        start, end = _window(date_from, date_to)
        users_by_type = await self._repository.distinct_users_by_type(start, end, source)
        steps: list[FunnelStepDto] = []
        previous: int | None = None
        for event_type in FUNNEL_EVENT_TYPES:
            users = users_by_type.get(event_type, 0)
            conversion = users / previous if previous else None
            steps.append(
                FunnelStepDto(
                    eventType=event_type.value, users=users, conversionFromPrevious=conversion
                )
            )
            previous = users
        return FunnelDto(date_from=date_from, date_to=date_to, source=source, steps=steps)

    async def top_products(
        self,
        event_type: FunnelEventType,
        date_from: date | None,
        date_to: date | None,
        source: AnalyticsSource,
        limit: int,
    ) -> TopProductsDto:
        date_from, date_to = _resolve_range(date_from, date_to)
        start, end = _window(date_from, date_to)
        rows = await self._repository.top_products(
            BehaviorEventType(event_type), start, end, source, limit
        )
        catalog = await self._catalog_by_id() if rows else {}
        return TopProductsDto(
            date_from=date_from,
            date_to=date_to,
            source=source,
            eventType=event_type,
            items=[_to_top_product(product_id, count, catalog) for product_id, count in rows],
        )

    async def _catalog_by_id(self) -> dict[str, CatalogProductDto]:
        """Published catalog keyed by product id; empty when the catalog cannot be read
        within `ADMIN_CATALOG_TIMEOUT_SECONDS` or fails in any way (names are optional: the
        items are then returned without name/slug/thumbnail). `CancelledError` is not
        caught (BaseException)."""
        try:
            catalog = await asyncio.wait_for(
                self._product_client.list_catalog(), ADMIN_CATALOG_TIMEOUT_SECONDS
            )
        except TimeoutError:
            logger.warning(
                "Top products without catalog data: catalog not read within %ss",
                ADMIN_CATALOG_TIMEOUT_SECONDS,
            )
            return {}
        except Exception as exc:
            # Only the exception type: the message may echo downstream content.
            logger.warning(
                "Top products without catalog data: catalog read failed (%s)",
                type(exc).__name__,
            )
            return {}
        return {product.id: product for product in catalog}


def _resolve_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """Apply the defaults and validate — raises `InvalidDateRangeError`."""
    if date_to is None:
        date_to = datetime.now(ADMIN_TIMEZONE).date()
    if date_from is None:
        try:
            date_from = date_to - timedelta(days=DEFAULT_RANGE_DAYS - 1)
        except OverflowError as exc:
            raise InvalidDateRangeError(_INVALID_RANGE_MESSAGE) from exc
    if date_from > date_to:
        raise InvalidDateRangeError("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc")
    if (date_to - date_from).days + 1 > MAX_RANGE_DAYS:
        raise InvalidDateRangeError(f"Khoảng thời gian tối đa là {MAX_RANGE_DAYS} ngày")
    return date_from, date_to


def _window(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    """`[start of date_from, start of date_to + 1 day)` in `Asia/Ho_Chi_Minh`, as UTC
    datetimes (same instants). Raises `InvalidDateRangeError` at the edges of the `datetime`
    range (e.g. `to=9999-12-31`, or `from=0001-01-01` whose UTC instant is in year 0)."""
    try:
        start = datetime.combine(date_from, time.min, tzinfo=ADMIN_TIMEZONE)
        end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=ADMIN_TIMEZONE)
        return start.astimezone(UTC), end.astimezone(UTC)
    except OverflowError as exc:
        raise InvalidDateRangeError(_INVALID_RANGE_MESSAGE) from exc


def _metric_mean(test_metrics: dict[str, Any], key: str) -> float | None:
    value = test_metrics.get(key)
    mean = value.get("mean") if isinstance(value, dict) else None
    return float(mean) if isinstance(mean, (int, float)) else None


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _metric_ci(metrics: dict[str, Any], key: str) -> MetricCiDto:
    """`{mean, ci_low, ci_high}` of a test metric; nulls when the metric is absent."""
    value = metrics.get(key)
    value = value if isinstance(value, dict) else {}
    return MetricCiDto(
        mean=_number(value.get("mean")),
        ciLow=_number(value.get("ci_low")),
        ciHigh=_number(value.get("ci_high")),
    )


def _check_version(version: str) -> None:
    if not _VERSION_PATTERN.fullmatch(version):
        raise InvalidModelRequestError(_INVALID_VERSION_MESSAGE)


def _read_card(model_dir: Path) -> dict[str, Any] | None:
    """The parsed `model_card.json`, or None when it is missing or unreadable."""
    try:
        card = json.loads((model_dir / CARD_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return card if isinstance(card, dict) else None


def _version_card(version: str) -> tuple[Path, dict[str, Any]]:
    """Validate `version`, then return its folder + card. Raises `InvalidModelRequestError`
    (bad pattern, nothing read) or `ModelVersionNotFoundError`."""
    _check_version(version)
    model_dir = model_registry.MODELS_DIR / version
    card = _read_card(model_dir)
    if card is None:
        raise ModelVersionNotFoundError(_VERSION_NOT_FOUND_MESSAGE)
    return model_dir, card


def _card_test_metrics(card: dict[str, Any]) -> dict[str, Any]:
    metrics = card.get("metrics")
    test = metrics.get("test") if isinstance(metrics, dict) else None
    return test if isinstance(test, dict) else {}


def _trained_at(card: dict[str, Any]) -> str | None:
    return card.get("trained_at") or card.get("created_at")


def _version_items(active_version: str | None) -> list[ModelVersionItemDto]:
    """One item per version folder with a readable card, newest `trainedAt` first (blocking
    file reads — called through `run_in_threadpool`)."""
    items: list[ModelVersionItemDto] = []
    for model_dir in model_registry.list_version_dirs():
        if not _VERSION_PATTERN.fullmatch(model_dir.name):
            continue
        card = _read_card(model_dir)
        if card is None:
            continue
        test = _card_test_metrics(card)
        items.append(
            ModelVersionItemDto(
                version=model_dir.name,
                algorithm=card.get("algorithm"),
                trainedAt=_trained_at(card),
                headlineMetrics=[
                    HeadlineMetricDto(key="ndcgAt10", value=_metric_mean(test, "ndcg@10")),
                    HeadlineMetricDto(key="hitRateAt10", value=_metric_mean(test, "hitrate@10")),
                ],
                isActive=model_dir.name == active_version,
                hasReport=bool(_report_images(model_dir / REPORT_DIR)),
            )
        )
    items.sort(key=lambda item: item.trainedAt or "", reverse=True)
    return items


def _report_file(version: str, name: str) -> ReportFileDto:
    """Blocking read of one report PNG — called through `run_in_threadpool`."""
    _check_version(version)
    if not _FILE_NAME_PATTERN.fullmatch(name):
        raise InvalidModelRequestError(_INVALID_FILE_NAME_MESSAGE)
    model_dir, _ = _version_card(version)
    path = model_dir / REPORT_DIR / name
    if not path.is_file():
        raise ModelVersionNotFoundError(_FILE_NOT_FOUND_MESSAGE)
    if path.stat().st_size > MAX_REPORT_FILE_BYTES:
        raise InvalidModelRequestError(_FILE_TOO_LARGE_MESSAGE)
    return ReportFileDto(
        name=name,
        contentType="image/png",
        dataBase64=base64.b64encode(path.read_bytes()).decode("ascii"),
    )


def _report_images(report_dir: Path) -> list[str]:
    """Servable `.png` names of a report bundle, sorted (empty when there is no `report/`)."""
    if not report_dir.is_dir():
        return []
    return sorted(
        path.name
        for path in report_dir.glob("*.png")
        if path.is_file() and _FILE_NAME_PATTERN.fullmatch(path.name)
    )


def _report(report_dir: Path) -> PreferenceReportDto | None:
    """The detail's `report` block, or None when the version has no report images."""
    images = _report_images(report_dir)
    if not images:
        return None
    results: dict[str, Any] = {}
    try:
        loaded = json.loads((report_dir / REPORT_RESULTS_FILE).read_text(encoding="utf-8"))
        results = loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        logger.warning("Report %s has no readable %s", report_dir, REPORT_RESULTS_FILE)
    all_users = results.get("all_users") if isinstance(results.get("all_users"), dict) else {}
    models = results.get("models") if isinstance(results.get("models"), dict) else {}
    comparison = []
    for key, test_metrics in all_users.items():
        test_metrics = test_metrics if isinstance(test_metrics, dict) else {}
        model_entry = models.get(key) if isinstance(models.get(key), dict) else {}
        comparison.append(
            PreferenceComparisonRowDto(
                key=key,
                valNdcgAt10=_number(model_entry.get("val_ndcg@10")),
                ndcgAt10=_metric_ci(test_metrics, "ndcg@10"),
                hitRateAt10=_metric_ci(test_metrics, "hitrate@10"),
                isBest=key == results.get("best"),
            )
        )
    return PreferenceReportDto(
        comparison=comparison, images=[ReportImageDto(name=name) for name in images]
    )


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else None


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _public_validation(report_dir: Path) -> PublicValidationDto | None:
    """The detail's `publicValidation` block (`report/public_validation.json`, written by
    `ml/recommendation` `recsys.experiments.experiment_public_datasets`), or None when the
    file is missing or unreadable. Malformed entries are skipped, never a 500."""
    try:
        loaded = json.loads((report_dir / PUBLIC_VALIDATION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(loaded, dict):
        return None
    datasets = []
    for entry in loaded.get("datasets") or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("key"), str):
            continue
        rows = [
            PublicValidationRowDto(
                key=row["key"],
                valNdcgAt10=_number(row.get("valNdcgAt10")),
                ndcgAt10=_metric_ci(row, "ndcgAt10"),
                hitRateAt10=_metric_ci(row, "hitRateAt10"),
                isBest=row["key"] == entry.get("best"),
            )
            for row in entry.get("rows") or []
            if isinstance(row, dict) and isinstance(row.get("key"), str)
        ]
        datasets.append(
            PublicValidationDatasetDto(
                key=entry["key"],
                name=_text(entry.get("name")) or entry["key"],
                citation=_text(entry.get("citation")),
                users=_int(entry.get("users")),
                items=_int(entry.get("items")),
                events=_int(entry.get("events")),
                testUsers=_int(entry.get("testUsers")),
                featureCount=_int(entry.get("featureCount")),
                pValueVsPopularity=_number(entry.get("pValueVsPopularity")),
                rows=rows,
            )
        )
    if not datasets:
        return None
    return PublicValidationDto(
        generatedAt=_text(loaded.get("generatedAt")),
        protocol=_text(loaded.get("protocol")),
        note=_text(loaded.get("note")),
        datasets=datasets,
    )


def _to_top_product(
    product_id: UUID, count: int, catalog: dict[str, CatalogProductDto]
) -> TopProductDto:
    product = catalog.get(str(product_id))
    if product is None:
        return TopProductDto(
            productId=str(product_id), count=count, name=None, slug=None, thumbnailUrl=None
        )
    thumbnail = next((image for image in product.images if image.isThumbnail), None)
    if thumbnail is None and product.images:
        thumbnail = product.images[0]
    return TopProductDto(
        productId=str(product_id),
        count=count,
        name=product.name,
        slug=product.slug,
        thumbnailUrl=thumbnail.imageUrl if thumbnail is not None else None,
    )


def get_admin_service(
    repository: IInteractionRepository = Depends(get_interaction_repository),
    product_client: IProductServiceClient = Depends(get_product_service_client),
    settings: Settings = Depends(get_settings),
) -> AdminService:
    """FastAPI `Depends` provider — request-scoped repository + process-wide client/model."""
    return AdminService(repository, product_client, settings, get_preference_model())
