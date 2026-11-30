"""Admin views: the served face-shape model's card, the face-shape distribution, and the
exported model versions (list, detail, report files, runtime switch).

Days are calendar days in `Asia/Ho_Chi_Minh`. `model-info` uses the card kept in memory by the
classifier — no file I/O per request. The version endpoints (`ModelVersionService`) read the
version folders under `models/face_shape/` off the event loop.
"""
import base64
import json
import logging
import os
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import Depends
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.db.models import FaceShape, ModelSetting
from app.repositories.face_analysis_repository import (
    IFaceAnalysisRepository,
    get_face_analysis_repository,
)
from app.repositories.model_settings_repository import (
    IModelSettingsRepository,
    get_model_settings_repository,
)
from app.schemas.admin import (
    ClassMetrics,
    FaceModelDetail,
    FaceShapeCount,
    FaceShapeDistributionResponse,
    FaceShapeModelInfo,
    FaceShapeModelMetrics,
    HeadlineMetric,
    ModelDetailMetrics,
    ModelFile,
    ModelList,
    ModelReport,
    ModelVersionItem,
    PersonsPerSplit,
    ReportComparisonRow,
    ReportImage,
    TrainingData,
)
from app.services import face_classifier
from app.services.face_classifier import (
    FaceShapeClassifier,
    ModelLoadError,
    get_face_shape_classifier,
)

ADMIN_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_RANGE_DAYS = 30
MAX_RANGE_DAYS = 90
# Dates so extreme that the range bounds overflow (e.g. `to=9999-12-31`, `to=0001-01-05`).
_INVALID_RANGE_MESSAGE = "Khoảng thời gian không hợp lệ"


class InvalidDateRangeError(Exception):
    """`from` after `to`, or a range longer than `MAX_RANGE_DAYS` — carries the Vietnamese
    message the router returns as 400."""


logger = logging.getLogger(__name__)

# Model versions: names are validated before any path is built from them.
_VERSION_PATTERN = face_classifier.VERSION_PATTERN
_FILE_NAME_PATTERN = re.compile(r"[a-z0-9_]+\.png")
_REPORT_DIR = "report"
_MODEL_CARD_FILE = "model_card.json"
_MAX_REPORT_FILE_BYTES = 1024 * 1024
# Rows of the report comparison table, in this order (missing ones skipped).
_COMPARISON_ALGOS = ("rule_v0", "rule_v1_literature", "rule_v1_fitted", "svm", "rf", "xgb")
_INVALID_VERSION_MESSAGE = "Tên phiên bản không hợp lệ"
_INVALID_FILE_NAME_MESSAGE = "Tên tệp không hợp lệ"
_VERSION_NOT_FOUND_MESSAGE = "Không tìm thấy phiên bản mô hình"
_FILE_NOT_FOUND_MESSAGE = "Không tìm thấy tệp báo cáo"
_FILE_TOO_LARGE_MESSAGE = "Tệp báo cáo quá lớn"
_RULE_MODE_MESSAGE = "Service đang ở chế độ luật ngưỡng do cấu hình"


class InvalidModelRequestError(Exception):
    """Bad version / file name, oversized file, or a version that fails the load checks —
    carries the Vietnamese message the router returns as 400."""


class ModelNotFoundError(Exception):
    """Version folder, card or report file not found — the router returns 404."""


class RuleModeError(Exception):
    """`FACE_SHAPE_CLASSIFIER=rule`: the version cannot be switched — the router returns 409."""


class AdminService:
    """Constructed with its dependencies injected — never opens a DB session itself."""

    def __init__(
        self, repository: IFaceAnalysisRepository, classifier: FaceShapeClassifier
    ) -> None:
        self._repository = repository
        self._classifier = classifier

    def model_info(self) -> FaceShapeModelInfo:
        card = self._classifier.model_card
        if card is None:
            return FaceShapeModelInfo(method="rule", modelVersion=self._classifier.version)
        metrics = card.get("metrics")
        return FaceShapeModelInfo(
            method="ml",
            modelVersion=self._classifier.version,
            algorithm=card.get("algorithm"),
            classes=card.get("classes"),
            metrics=_map_metrics(metrics) if isinstance(metrics, dict) else None,
            createdAt=card.get("created_at"),
        )

    async def face_shape_distribution(
        self, date_from: date | None, date_to: date | None
    ) -> FaceShapeDistributionResponse:
        date_from, date_to = resolve_date_range(date_from, date_to)
        try:
            start = datetime.combine(date_from, datetime.min.time(), tzinfo=ADMIN_TIMEZONE)
            end = datetime.combine(
                date_to + timedelta(days=1), datetime.min.time(), tzinfo=ADMIN_TIMEZONE
            )
            # The DB driver converts to UTC; `0001-01-01 00:00+07` has no UTC value.
            start.astimezone(timezone.utc)
        except OverflowError as exc:
            raise InvalidDateRangeError(_INVALID_RANGE_MESSAGE) from exc
        counts = await self._repository.count_by_face_shape(start, end)
        items = [
            FaceShapeCount(faceShape=shape, count=counts.get(shape, 0)) for shape in FaceShape
        ]
        return FaceShapeDistributionResponse(
            date_from=date_from,
            date_to=date_to,
            total=sum(item.count for item in items),
            items=items,
        )


def resolve_date_range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    """Apply defaults (`to` = today in Vietnam, `from` = `to` − 29 days) and validate."""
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
        raise InvalidDateRangeError("Khoảng thời gian tối đa là 90 ngày")
    return date_from, date_to


def _map_metrics(metrics: dict) -> FaceShapeModelMetrics:
    """Card `metrics` → API shape; missing keys become `None`."""
    per_class = metrics.get("per_class")
    return FaceShapeModelMetrics(
        accuracy=metrics.get("test_accuracy"),
        macroF1=metrics.get("test_macro_f1"),
        perClass=(
            {
                shape: ClassMetrics(
                    precision=values.get("precision"),
                    recall=values.get("recall"),
                    f1=values.get("f1"),
                    support=values.get("support"),
                )
                for shape, values in per_class.items()
            }
            if isinstance(per_class, dict)
            else None
        ),
    )


def get_admin_service(
    repository: IFaceAnalysisRepository = Depends(get_face_analysis_repository),
    classifier: FaceShapeClassifier = Depends(get_face_shape_classifier),
) -> AdminService:
    """FastAPI `Depends` provider — constructs the service with its deps injected."""
    return AdminService(repository, classifier)


class ModelVersionService:
    """Exported face-shape model versions: list, detail, report files, runtime switch.
    `classifier` is the live one captured for this request."""

    def __init__(
        self,
        settings_repository: IModelSettingsRepository,
        classifier: FaceShapeClassifier,
        settings: Settings,
    ) -> None:
        self._settings_repository = settings_repository
        self._classifier = classifier
        self._settings = settings

    async def list_models(self) -> ModelList:
        row = await self._settings_repository.get_active_model_version()
        return await run_in_threadpool(_build_model_list, self._classifier, row)

    async def model_detail(self, version: str) -> FaceModelDetail:
        _validate_version(version)
        return await run_in_threadpool(
            _build_model_detail, version, _active_version(self._classifier)
        )

    async def model_file(self, version: str, name: str) -> ModelFile:
        _validate_version(version)
        if not _FILE_NAME_PATTERN.fullmatch(name):
            raise InvalidModelRequestError(_INVALID_FILE_NAME_MESSAGE)
        return await run_in_threadpool(_read_report_file, version, name)

    async def activate(self, version: str, updated_by: uuid.UUID) -> ModelList:
        """Load → persist → swap (see `face_classifier.activate`); the live model is unchanged
        on any failure. Returns the list after the change."""
        if self._settings.FACE_SHAPE_CLASSIFIER == "rule":
            raise RuleModeError(_RULE_MODE_MESSAGE)
        _validate_version(version)
        if await run_in_threadpool(_read_card, version) is None:
            raise ModelNotFoundError(_VERSION_NOT_FOUND_MESSAGE)
        try:
            classifier = await face_classifier.activate(
                version, self._settings_repository, updated_by
            )
        except ModelLoadError as exc:
            # Full detail (paths, raw errors) stays in the log; the client gets a short reason.
            logger.warning("Cannot activate face-shape model %s: %s", version, exc)
            raise InvalidModelRequestError(f"Không thể nạp phiên bản này: {exc.reason}") from exc
        row = await self._settings_repository.get_active_model_version()
        return await run_in_threadpool(_build_model_list, classifier, row)


def _validate_version(version: str) -> None:
    if not _VERSION_PATTERN.fullmatch(version):
        raise InvalidModelRequestError(_INVALID_VERSION_MESSAGE)


def _active_version(classifier: FaceShapeClassifier) -> str | None:
    """Version of the live ML model; `None` in rule mode."""
    return classifier.version if classifier.model_card is not None else None


def _read_json(path: str) -> dict | None:
    """A JSON object file, or `None` when it is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _read_card(version: str) -> dict | None:
    return _read_json(os.path.join(face_classifier.model_dir(version), _MODEL_CARD_FILE))


def _report_dir(version: str) -> str:
    return os.path.join(face_classifier.model_dir(version), _REPORT_DIR)


def _report_images(version: str) -> list[str]:
    """Servable `.png` names in the version's `report/` folder, sorted."""
    report_dir = _report_dir(version)
    if not os.path.isdir(report_dir):
        return []
    return sorted(
        name
        for name in os.listdir(report_dir)
        if _FILE_NAME_PATTERN.fullmatch(name) and os.path.isfile(os.path.join(report_dir, name))
    )


def _trained_at(card: dict) -> str | None:
    """Training time of the run; cards exported before `trained_at` existed use `created_at`."""
    return card.get("trained_at") or card.get("created_at")


def _card_metrics(card: dict) -> dict:
    metrics = card.get("metrics")
    return metrics if isinstance(metrics, dict) else {}


def _build_model_list(classifier: FaceShapeClassifier, row: ModelSetting | None) -> ModelList:
    active_version = _active_version(classifier)
    items: list[ModelVersionItem] = []
    for version in face_classifier.list_model_versions():
        if not _VERSION_PATTERN.fullmatch(version):
            continue
        card = _read_card(version)
        if card is None:
            continue
        metrics = _card_metrics(card)
        items.append(
            ModelVersionItem(
                version=version,
                algorithm=card.get("algorithm"),
                trainedAt=_trained_at(card),
                headlineMetrics=[
                    HeadlineMetric(key="accuracy", value=metrics.get("test_accuracy")),
                    HeadlineMetric(key="macroF1", value=metrics.get("test_macro_f1")),
                ],
                isActive=version == active_version,
                hasReport=bool(_report_images(version)),
            )
        )
    items.sort(key=lambda item: item.trainedAt or "", reverse=True)
    stored = row is not None and active_version is not None and row.value == active_version
    return ModelList(
        mode="rule" if active_version is None else "ml",
        activeVersion=active_version,
        updatedAt=row.updated_at.isoformat() if stored else None,
        updatedBy=row.updated_by if stored else None,
        items=items,
    )


def _build_model_detail(version: str, active_version: str | None) -> FaceModelDetail:
    card = _read_card(version)
    if card is None:
        raise ModelNotFoundError(_VERSION_NOT_FOUND_MESSAGE)
    metrics = _card_metrics(card)
    summary = card.get("training_data_summary")
    summary = summary if isinstance(summary, dict) else {}
    persons = summary.get("persons_per_split")
    feature_schema_version = card.get("feature_schema_version")
    return FaceModelDetail(
        version=version,
        algorithm=card.get("algorithm"),
        estimator=card.get("estimator"),
        trainedAt=_trained_at(card),
        createdAt=card.get("created_at"),
        isActive=version == active_version,
        modelSizeMb=card.get("model_size_mb"),
        bestParams=card.get("best_params"),
        calibration=card.get("calibration"),
        selection=card.get("selection"),
        classes=card.get("classes"),
        featureNames=card.get("feature_names"),
        featureSchemaVersion=(
            str(feature_schema_version) if feature_schema_version is not None else None
        ),
        metrics=ModelDetailMetrics(
            accuracy=metrics.get("test_accuracy"),
            macroF1=metrics.get("test_macro_f1"),
            brier=metrics.get("test_brier"),
            nTest=metrics.get("n_test"),
            cvMacroF1=metrics.get("cv_macro_f1"),
            cvFolds=metrics.get("cv_folds"),
            cvMacroF1Calibrated=metrics.get("cv_macro_f1_calibrated"),
            perClass=_map_metrics(metrics).perClass,
        ),
        trainingData=TrainingData(
            nImages=summary.get("n_images"),
            nPersons=summary.get("n_persons"),
            personsPerSplit=(
                PersonsPerSplit(
                    train=persons.get("train"), val=persons.get("val"), test=persons.get("test")
                )
                if isinstance(persons, dict)
                else None
            ),
            counts=summary.get("counts"),
        ),
        libraryVersions=card.get("library_versions"),
        report=_build_report(version),
    )


def _build_report(version: str) -> ModelReport | None:
    """`None` when `report/` holds no `.png` (same rule as `hasReport`; e.g. exported before
    reports were copied)."""
    report_dir = _report_dir(version)
    images = _report_images(version)
    if not images:
        return None
    best = version.rsplit("-", 1)[-1]
    comparison: list[ReportComparisonRow] = []
    for algo in _COMPARISON_ALGOS:
        metrics = _read_json(os.path.join(report_dir, f"metrics_{algo}.json"))
        if metrics is None:
            continue
        comparison.append(
            ReportComparisonRow(
                algo=algo,
                name=metrics.get("name"),
                accuracy=metrics.get("accuracy"),
                macroPrecision=metrics.get("macro_precision"),
                macroRecall=metrics.get("macro_recall"),
                macroF1=metrics.get("macro_f1"),
                weightedF1=metrics.get("weighted_f1"),
                cvMacroF1=metrics.get("cv_macro_f1"),
                brier=metrics.get("test_brier"),
                isBest=algo == best,
            )
        )
    return ModelReport(
        comparison=comparison,
        images=[ReportImage(name=name) for name in images],
    )


def _read_report_file(version: str, name: str) -> ModelFile:
    """`version` and `name` are already validated against their patterns."""
    if _read_card(version) is None:
        raise ModelNotFoundError(_VERSION_NOT_FOUND_MESSAGE)
    path = os.path.join(_report_dir(version), name)
    if not os.path.isfile(path):
        raise ModelNotFoundError(_FILE_NOT_FOUND_MESSAGE)
    if os.path.getsize(path) > _MAX_REPORT_FILE_BYTES:
        raise InvalidModelRequestError(_FILE_TOO_LARGE_MESSAGE)
    with open(path, "rb") as f:
        data = f.read()
    return ModelFile(name=name, dataBase64=base64.b64encode(data).decode("ascii"))


def get_model_version_service(
    settings_repository: IModelSettingsRepository = Depends(get_model_settings_repository),
    classifier: FaceShapeClassifier = Depends(get_face_shape_classifier),
    settings: Settings = Depends(get_settings),
) -> ModelVersionService:
    """FastAPI `Depends` provider — constructs the service with its deps injected."""
    return ModelVersionService(settings_repository, classifier, settings)
