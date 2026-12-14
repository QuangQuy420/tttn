"""`/admin/*` — admin views: preference model info and behavior analytics (plan 15), and the
model versions of the "Model AI" page (`/admin/models*`, the only write: `PUT /admin/models/active`).

Every route requires `X-Internal-Key` (`require_internal_key`, 403 otherwise); api-gateway
enforces the admin JWT + permission in front. Thin: delegates to `AdminService` and maps
`InvalidDateRangeError` / `InvalidModelRequestError` to 400 and `ModelVersionNotFoundError`
to 404. Malformed dates, an unknown `source`/`eventType` (UNLIKE included), an out-of-range
`limit` or a PUT body without `version` become 400 `VALIDATION_FAILED` via `app/main.py`.
"""
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.core.internal_auth import require_internal_key
from app.routers.recommend import _require_user_id
from app.schemas.admin import (
    ActivateModelRequest,
    AnalyticsSource,
    DailyEventsDto,
    FunnelDto,
    FunnelEventType,
    ModelListDto,
    PreferenceModelDetailDto,
    PreferenceModelInfoDto,
    ReportFileDto,
    TopProductsDto,
)
from app.schemas.common import ApiResponse, ok
from app.services.admin_service import (
    AdminService,
    InvalidDateRangeError,
    InvalidModelRequestError,
    ModelVersionNotFoundError,
    get_admin_service,
)

router = APIRouter(prefix="/admin", dependencies=[Depends(require_internal_key)])


def _bad_range(exc: InvalidDateRangeError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


def _model_error(exc: InvalidModelRequestError | ModelVersionNotFoundError) -> HTTPException:
    status_code = (
        status.HTTP_404_NOT_FOUND
        if isinstance(exc, ModelVersionNotFoundError)
        else status.HTTP_400_BAD_REQUEST
    )
    return HTTPException(status_code=status_code, detail=str(exc))


@router.get("/model-info", response_model=ApiResponse[PreferenceModelInfoDto])
async def model_info(
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[PreferenceModelInfoDto]:
    """`GET /admin/model-info` — the live preference model (version, metrics) and ranking
    weights. Access: internal (`X-Internal-Key`). `loaded` is false when no model is live
    (popularity mode)."""
    return ok(service.model_info())


@router.get("/models", response_model=ApiResponse[ModelListDto])
async def list_models(
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[ModelListDto]:
    """`GET /admin/models` — lists the model versions and marks the live one.
    Access: internal (`X-Internal-Key`). Reads: version folders under `models/preference/`
    and `model_settings` (who switched the live model, and when)."""
    return ok(await service.list_models())


# Declared before `/models/{version}`; the methods differ anyway (PUT vs GET).
@router.put("/models/active", response_model=ApiResponse[ModelListDto])
async def activate_model(
    body: ActivateModelRequest,
    x_user_id: str | None = Header(default=None),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[ModelListDto]:
    """`PUT /admin/models/active` — makes the body's `version` the live preference model.
    Access: internal (`X-Internal-Key`); needs `X-User-Id` (400 otherwise). Writes
    `model_settings`. Side effect: swaps the live model; 400 when the version is bad or
    cannot load (live model unchanged), 404 when unknown. Returns the new model list."""
    user_id = _require_user_id(x_user_id)
    try:
        return ok(await service.activate_model(body.version, user_id))
    except (InvalidModelRequestError, ModelVersionNotFoundError) as exc:
        raise _model_error(exc) from exc


@router.get("/models/{version}", response_model=ApiResponse[PreferenceModelDetailDto])
async def model_detail(
    version: str,
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[PreferenceModelDetailDto]:
    """`GET /admin/models/{version}` — one model version: metrics, training data, report.
    Access: internal (`X-Internal-Key`). Reads: the version folder (model card, `report/`).
    400 for a bad version name, 404 when the folder has no readable card."""
    try:
        return ok(await service.model_detail(version))
    except (InvalidModelRequestError, ModelVersionNotFoundError) as exc:
        raise _model_error(exc) from exc


@router.get("/models/{version}/files/{name}", response_model=ApiResponse[ReportFileDto])
async def report_file(
    version: str,
    name: str,
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[ReportFileDto]:
    """`GET /admin/models/{version}/files/{name}` — one report PNG, as base64.
    Access: internal (`X-Internal-Key`). Reads: `report/{name}` in the version folder.
    400 for a bad version / name or a file over 1 MB; 404 when the version or file is
    missing."""
    try:
        return ok(await service.report_file(version, name))
    except (InvalidModelRequestError, ModelVersionNotFoundError) as exc:
        raise _model_error(exc) from exc


@router.get("/analytics/events/daily", response_model=ApiResponse[DailyEventsDto])
async def daily_events(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    source: AnalyticsSource = Query(default="real"),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[DailyEventsDto]:
    """`GET /admin/analytics/events/daily` — event counts per day for the 5 funnel types.
    Access: internal (`X-Internal-Key`). Reads: `interactions`, filtered by `source`.
    Days are in `Asia/Ho_Chi_Minh`; default range is the last 30 days, max 90 (else 400)."""
    try:
        return ok(await service.daily_events(date_from, date_to, source))
    except InvalidDateRangeError as exc:
        raise _bad_range(exc) from exc


@router.get("/analytics/funnel", response_model=ApiResponse[FunnelDto])
async def funnel(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    source: AnalyticsSource = Query(default="real"),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[FunnelDto]:
    """`GET /admin/analytics/funnel` — distinct users per funnel step (VIEW to PURCHASE)
    and the conversion from the step before. Access: internal (`X-Internal-Key`).
    Reads: `interactions`, filtered by `source`. Same date range rules as daily events."""
    try:
        return ok(await service.funnel(date_from, date_to, source))
    except InvalidDateRangeError as exc:
        raise _bad_range(exc) from exc


@router.get("/analytics/top-products", response_model=ApiResponse[TopProductsDto])
async def top_products(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    source: AnalyticsSource = Query(default="real"),
    event_type: FunnelEventType = Query(default="VIEW", alias="eventType"),
    limit: int = Query(default=10, ge=1, le=50),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[TopProductsDto]:
    """`GET /admin/analytics/top-products` — products with the most `eventType` events.
    Access: internal (`X-Internal-Key`). Reads: `interactions`, then the catalog via Redis
    `rec:catalog:v1` for names; names are null when the catalog is slow or down."""
    try:
        return ok(await service.top_products(event_type, date_from, date_to, source, limit))
    except InvalidDateRangeError as exc:
        raise _bad_range(exc) from exc
