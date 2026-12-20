# face-processing-service

**Face Processing Service** — Python + FastAPI + MediaPipe. Detects facial landmarks from an
uploaded photo and classifies the **face shape** with measurements.

## Responsibilities
- `POST /analyze` — accepts an image → returns landmarks + measurements
  (face length, forehead/cheekbone/jaw width, ratios) + `faceShape`
  (`oval | round | square | heart | oblong | diamond`) with a confidence/explanation.
- Validates the image (format, exactly one face) and handles "no face" errors.
- **Does not store the photo**: the upload is processed in memory and dropped after the request.
  Only the result row (face shape, measurements, confidence, probabilities) is saved in
  `face_analyses`. The S3/MinIO client is still wired (the `face-images` bucket is created at
  startup) but is not used for uploads.
- Admin routes (header `X-Internal-Key`, via api-gateway): `GET /admin/model-info`
  (served classifier + model card metrics), `GET /admin/analytics/face-shapes?from=&to=`
  (analyses per face shape, `Asia/Ho_Chi_Minh` days), and the model versions:
  `GET /admin/models`, `GET /admin/models/{version}`, `GET /admin/models/{version}/files/{name}`
  (report PNG as base64) and `PUT /admin/models/active` (switch the live model, no restart).
  Contract: [`infra/contracts/face-processing-service.md`](../infra/contracts/face-processing-service.md).
- Model versions live in `models/face_shape/<version>/` (`model.joblib`, `model_card.json`,
  `report/`). Which one is served: `FACE_SHAPE_CLASSIFIER=rule` wins → the version chosen on the
  admin page "Model AI" (table `model_settings`, kept across restarts) → `FACE_SHAPE_MODEL_VERSION`
  in `.env` (the default until a version is chosen on the page). A stored version that fails to
  load falls back to the env one with a WARNING. `xgboost` is installed for the XGBoost model (v5).

## Structure (router → service → repository → db, with DI / SOLID)
```
app/
  routers/        # FastAPI routers, request/response wiring
  services/       # landmark extraction, face-shape classification (rule-based)
  repositories/   # DB persistence + S3/MinIO client (kept, not used for uploads)
  db/             # (optional) analysis metadata persistence
  schemas/        # Pydantic DTOs (request/response models)
  core/           # config (pydantic-settings), DI, app bootstrap
tests/            # unit tests incl. face-shape classifier thresholds
```
> `app/main.py` (FastAPI entrypoint) is added with the implementation.

## Notes
- Face-shape thresholds are documented for the thesis report.
- MediaPipe/OpenCV need system libs (`libgl1`, `libglib2.0-0`) — already in the Dockerfile.
- See [`.env.example`](.env.example) for S3/MinIO settings (still required at startup, even
  though no photo is uploaded).
