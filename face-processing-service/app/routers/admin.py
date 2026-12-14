"""`/admin/*` — admin views (model info, model versions + face-shape analytics), called by
api-gateway.

Every route requires `X-Internal-Key` (`require_internal_key`, 403 otherwise). `from`/`to`
are `YYYY-MM-DD` calendar days in `Asia/Ho_Chi_Minh`; a malformed date becomes 400
`VALIDATION_FAILED`, a bad range 400 with a Vietnamese message. `/admin/models*` lists the
exported face-shape model versions and switches the live one (`PUT /admin/models/active`,
`X-User-Id` required); see infra/contracts/face-processing-service.md.
"""
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.core.internal_auth import require_internal_key
from app.routers.face import _require_user_id
from app.schemas.admin import (
    ActivateModelRequest,
    FaceModelDetail,
    FaceShapeDistributionResponse,
    FaceShapeModelInfo,
    ModelFile,
    ModelList,
)
from app.schemas.common import ApiResponse, ok
from app.services.admin_service import (
    AdminService,
    InvalidDateRangeError,
    InvalidModelRequestError,
    ModelNotFoundError,
    ModelVersionService,
    RuleModeError,
    get_admin_service,
    get_model_version_service,
)

router = APIRouter(prefix="/admin", dependencies=[Depends(require_internal_key)])


@router.get("/model-info", response_model=ApiResponse[FaceShapeModelInfo])
async def get_model_info(
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[FaceShapeModelInfo]:
    """`GET /admin/model-info` — the live face-shape model: method, version and card metrics.
    Access: internal (`X-Internal-Key`); called by the gateway. Reads the card kept in
    memory by the classifier (no file read). In rule mode: only `method` and version."""
    return ok(service.model_info())


@router.get(
    "/analytics/face-shapes",
    response_model=ApiResponse[FaceShapeDistributionResponse],
)
async def get_face_shape_distribution(
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
    service: AdminService = Depends(get_admin_service),
) -> ApiResponse[FaceShapeDistributionResponse]:
    """`GET /admin/analytics/face-shapes` — how many analyses per face shape in a date range.
    Access: internal (`X-Internal-Key`); called by the gateway. Reads `face_analyses`.
    Default range: the last 30 days (Vietnam time). 400 when `from` > `to` or over 90 days."""
    try:
        distribution = await service.face_shape_distribution(date_from, date_to)
    except InvalidDateRangeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ok(distribution)


def _model_http_error(exc: Exception) -> HTTPException:
    """Model-version domain errors → 400 / 404 / 409 with their Vietnamese message."""
    if isinstance(exc, ModelNotFoundError):
        status_code = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, RuleModeError):
        status_code = status.HTTP_409_CONFLICT
    else:
        status_code = status.HTTP_400_BAD_REQUEST
    return HTTPException(status_code=status_code, detail=str(exc))


_MODEL_ERRORS = (InvalidModelRequestError, ModelNotFoundError, RuleModeError)


@router.get("/models", response_model=ApiResponse[ModelList])
async def list_models(
    service: ModelVersionService = Depends(get_model_version_service),
) -> ApiResponse[ModelList]:
    """`GET /admin/models` — every exported face-shape model version, newest trained first.
    Access: internal (`X-Internal-Key`); called by the gateway. Reads the model folders
    under `models/face_shape/` and the active version row in `model_settings`."""
    return ok(await service.list_models())


# Declared before `/models/{version}` for readability; the methods differ, so they never clash.
@router.put("/models/active", response_model=ApiResponse[ModelList])
async def activate_model(
    body: ActivateModelRequest,
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    service: ModelVersionService = Depends(get_model_version_service),
) -> ApiResponse[ModelList]:
    """`PUT /admin/models/active` — switches the live face-shape model to `body.version`.
    Access: internal (`X-Internal-Key`) plus `X-User-Id` from the gateway.
    Writes `model_settings`. Side effect: swaps the live classifier (old one kept on failure).
    409 in rule mode, 404 for an unknown version, 400 for a bad name or a failed load."""
    user_id = _require_user_id(x_user_id)
    try:
        models = await service.activate(body.version, user_id)
    except _MODEL_ERRORS as exc:
        raise _model_http_error(exc) from exc
    return ok(models)


@router.get("/models/{version}", response_model=ApiResponse[FaceModelDetail])
async def get_model_detail(
    version: str,
    service: ModelVersionService = Depends(get_model_version_service),
) -> ApiResponse[FaceModelDetail]:
    """`GET /admin/models/{version}` — full card and report summary of one model version.
    Access: internal (`X-Internal-Key`); called by the gateway. Reads the version folder
    under `models/face_shape/`. 400 for a bad version name, 404 when it has no card."""
    try:
        detail = await service.model_detail(version)
    except _MODEL_ERRORS as exc:
        raise _model_http_error(exc) from exc
    return ok(detail)


@router.get("/models/{version}/files/{name}", response_model=ApiResponse[ModelFile])
async def get_model_file(
    version: str,
    name: str,
    service: ModelVersionService = Depends(get_model_version_service),
) -> ApiResponse[ModelFile]:
    """`GET /admin/models/{version}/files/{name}` — one `.png` report file, as base64.
    Access: internal (`X-Internal-Key`); called by the gateway. Reads the version's
    `report/` folder. 400 for a bad name or a file over 1 MB, 404 when it is missing."""
    try:
        model_file = await service.model_file(version, name)
    except _MODEL_ERRORS as exc:
        raise _model_http_error(exc) from exc
    return ok(model_file)
