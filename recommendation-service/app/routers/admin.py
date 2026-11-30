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
    return ok(service.model_info())


@router.get("/models", response_model=ApiResponse[ModelListDto])
async def list_models(
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[ModelListDto]:
    return ok(await service.list_models())


# Declared before `/models/{version}`; the methods differ anyway (PUT vs GET).
@router.put("/models/active", response_model=ApiResponse[ModelListDto])
async def activate_model(
    body: ActivateModelRequest,
    x_user_id: str | None = Header(default=None),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[ModelListDto]:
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
    try:
        return ok(await service.top_products(event_type, date_from, date_to, source, limit))
    except InvalidDateRangeError as exc:
        raise _bad_range(exc) from exc
