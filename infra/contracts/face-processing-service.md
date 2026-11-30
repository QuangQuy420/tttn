# face-processing-service — HTTP Contract

Face-shape analysis of a user photo. Public routes go through `api-gateway`
(`/api/face-analysis/*`); `/internal/*` routes are only reachable on the Docker network (the
service has no published port and the gateway does not route them). Every body uses the shared
response envelope (see `README.md`). Added in `.planning/2026-09-29-08-face-shape-model-serving.md`
(plan 08).

## `AnalyzeResponse` (`POST /analyze`, each item of `GET /analyses`)

```jsonc
{
  "id": "uuid",
  "faceShape": "ROUND|SQUARE|OVAL|HEART|DIAMOND|OBLONG",
  "measurements": {                    // pixel distances / image width (≈ 0–1.5), ratios unit-free
    "face_length": 0.41, "forehead_width": 0.30, "cheekbone_width": 0.36, "jaw_width": 0.31,
    "length_to_width_ratio": 1.14, "cheekbone_to_jaw_ratio": 0.86, "forehead_to_jaw_ratio": 0.97
  },
  "confidence": 0.57,                  // ML: max probability; rule: old heuristic score
  "imageUrl": "presigned GET url",
  // added in plan 08 (null on rows created before it)
  "probabilities": { "DIAMOND": 0.03, "HEART": 0.03, "OBLONG": 0.09,
                     "OVAL": 0.01, "ROUND": 0.27, "SQUARE": 0.57 },  // all 6 shapes, sum ≈ 1
  "method": "ml|rule",
  "modelVersion": "v2-full-real-20261005-svm", // "rule-v0" when method = rule
  "quality": { "yaw": 3.2, "pitch": -5.1, "roll": 0.8 }  // degrees; only on POST /analyze, null in history
}
```

- `method = rule` (`FACE_SHAPE_CLASSIFIER=rule`): `probabilities` is one-hot of the rule label.
- Files over 10 MB → 400 `BAD_REQUEST`, message `"Ảnh quá lớn — dung lượng tối đa cho phép là 10MB."`
  (the gateway already stops bodies over 10 MB with 413 `PAYLOAD_TOO_LARGE`).
- Images with more than `FACE_MAX_PIXELS` pixels (width × height, default 25 000 000, read from
  the image header before decoding) → 400 `BAD_REQUEST`, message
  `"Ảnh quá lớn — kích thước tối đa cho phép là 25 triệu điểm ảnh."`
- Image storage (MinIO / S3) unreachable or timing out → 503 `SERVICE_UNAVAILABLE`, message
  `"Không thể lưu ảnh lúc này — vui lòng thử lại sau."` Stored object keys are `<uuid><ext>`
  (the uploaded file name is not used).
- Photos with `|yaw| > FACE_MAX_YAW_DEG` (default 25°) → 400 `BAD_REQUEST`, message
  `"Khuôn mặt đang quay nghiêng quá nhiều — vui lòng nhìn thẳng vào camera và chụp lại."`
- Faces with cheekbone width < `FACE_MIN_CHEEK_PX` pixels (default 80, same as the training
  data filter) → 400 `BAD_REQUEST`, message `"Khuôn mặt quá nhỏ trong ảnh — vui lòng chụp gần hơn."`
- Degenerate landmarks / head pose → 400 `BAD_REQUEST`, message
  `"Không thể phân tích khuôn mặt trong ảnh — vui lòng chụp lại rõ mặt, nhìn thẳng."`

## `GET /internal/users/{userId}/latest-analysis`

Newest analysis of one user. Consumer: `recommendation-service` (plan 11, FaceFitScore).

| | |
|---|---|
| Header | `X-Internal-Key: <INTERNAL_API_KEY>` (same value in both services' `.env`) |
| Path | `userId` — uuid (invalid → 400 `VALIDATION_FAILED`) |

**200**

```jsonc
{ "success": true, "message": "Thành công",
  "data": {
    "analysisId": "uuid",
    "userId": "uuid",
    "faceShape": "SQUARE",
    "probabilities": { "DIAMOND": 0.03, "HEART": 0.03, "OBLONG": 0.09,
                       "OVAL": 0.01, "ROUND": 0.27, "SQUARE": 0.57 },  // null for pre-plan-08 rows
    "method": "ml",                 // null for pre-plan-08 rows
    "modelVersion": "v2-full-real-20261005-svm", // null for pre-plan-08 rows
    "createdAt": "2026-09-30T10:00:00Z"
  } }
```

**403** — header missing, wrong, or `INTERNAL_API_KEY` empty in the service:

```json
{ "success": false, "message": "Không có quyền truy cập nội bộ",
  "error": { "code": "FORBIDDEN", "details": null } }
```

**404** — the user has no analysis yet:

```json
{ "success": false, "message": "Người dùng chưa có kết quả phân tích khuôn mặt.",
  "error": { "code": "NOT_FOUND", "details": null } }
```

## `GET /internal/analyses/{analysisId}?userId=<uuid>`

One specific analysis of one user. Consumer: `recommendation-service`
(`GET /recommendations/for-you?faceAnalysisId=`, FaceFitScore). Added in
`.planning/2026-09-29-11-hybrid-recommendation-serving.md` (plan 11).

| | |
|---|---|
| Header | `X-Internal-Key: <INTERNAL_API_KEY>` (same as `latest-analysis`) |
| Path | `analysisId` — uuid (invalid → 400 `VALIDATION_FAILED`) |
| Query | `userId` — uuid, required: the user who must own the analysis (missing / invalid → 400 `VALIDATION_FAILED`) |

**200** — same `data` shape as `latest-analysis` above (`analysisId`, `userId`, `faceShape`,
`probabilities|null`, `method|null`, `modelVersion|null`, `createdAt`).

**403** — same as `latest-analysis`.

**404** `NOT_FOUND` — no analysis with this id, **or** it belongs to another user (the two cases
are not told apart, so a caller cannot probe other users' analyses).
`recommendation-service` treats a 404 as "no analysis" (β = 0).

## Admin endpoints (`/admin/*`)

Admin views (`.planning/2026-09-29-15-admin-ai-analytics.md`, plan 15) and the model versions
(`.planning/2026-11-30-admin-ai-model-versions.md`). Gateway: `/api/admin/ai/face-shape-model`,
`/api/admin/ai/face-shape-models*`, `/api/admin/analytics/face-shapes` (JWT + `order:manage`,
see `api-gateway/README.md`). Header `X-Internal-Key` on every route — **403** same as
`latest-analysis`.

### `GET /admin/model-info`

The live classifier (see "Active model version" below), from its loaded `model_card.json`:

```jsonc
{ "method": "ml",                                  // "ml" | "rule"
  "modelVersion": "v2-full-real-20261005-svm",     // "rule-v0" when method = rule
  "algorithm": "SVM (RBF)",
  "classes": ["DIAMOND", "HEART", "OBLONG", "OVAL", "ROUND", "SQUARE"],
  "metrics": { "accuracy": 0.5407,                 // card metrics.test_accuracy (full float, rounded here)
               "macroF1": 0.4851,                  // card metrics.test_macro_f1
               "perClass": { "OVAL": { "precision": 0.3235, "recall": 0.3259, "f1": 0.3247, "support": 135 } /* … all classes */ } },
  "createdAt": "2026-10-05T04:01:08+00:00" }       // card created_at
```

`method = "rule"` → every field except `method` / `modelVersion` is `null`. A key missing from
the card → `null`.

### `GET /admin/analytics/face-shapes?from=&to=`

Number of analyses (`face_analyses.created_at`) per face shape.

| | |
|---|---|
| Query `from`, `to` | `YYYY-MM-DD`, both inclusive, calendar days in **`Asia/Ho_Chi_Minh`**. Default `to` = today there, `from` = `to` − 29 days. Malformed → 400 `VALIDATION_FAILED` |

```jsonc
{ "from": "2026-10-13", "to": "2026-11-11", "total": 52,
  "items": [ { "faceShape": "OVAL", "count": 20 } /* … */ ] }
```

- Always 6 `items`, in `FaceShape` enum order (`ROUND`, `SQUARE`, `OVAL`, `HEART`, `DIAMOND`,
  `OBLONG`), zero-filled; `total` = sum of the counts.
- No `source` filter.
- **400** `BAD_REQUEST` — `from > to` → `"Ngày bắt đầu phải trước hoặc bằng ngày kết thúc"`;
  range longer than 90 days → `"Khoảng thời gian tối đa là 90 ngày"`; an extreme date whose
  window cannot be computed (e.g. `to=9999-12-31`, `from=0001-01-01`) → `"Khoảng thời gian không hợp lệ"`.

## Model versions (`/admin/models*`)

Every exported face-shape model is a folder `models/face_shape/<version>/` (in the image) with
`model.joblib`, `model_card.json` and an optional `report/` folder (copied by `make export` /
`make export-report` in `ml/face-shape`, see `ml/README.md`). Committed today:
`v1-full-real-20260930-svm`, `v2-full-real-20261005-svm`, `v3-curated-real-20261018-svm`,
`v4-curated-real-synth-20261018-svm`, `v5-full-real-synth-20261019-xgb`.

### Active model version

- Table `model_settings` (`key` varchar(64) PK, `value` text, `updated_at` timestamptz,
  `updated_by` uuid null); row `key = "active_model_version"` = the version chosen on the admin page.
- **At startup:** `FACE_SHAPE_CLASSIFIER=rule` wins (rule mode, the row is ignored) → the stored
  version if present and loadable → `FACE_SHAPE_MODEL_VERSION` from env. A stored version that
  fails to load (or is not a valid version name), or a DB read error, logs a WARNING and uses
  the env version; an env version
  that fails to load stops the service (as before). No row → env, exactly as before.
- **At runtime** (`PUT /admin/models/active`): the candidate is loaded off the event loop with the
  same checks as at boot → the row is upserted → the in-memory model is swapped. A failed load or
  a failed DB write leaves the live model unchanged. Requests already running finish with the
  model they started with; the next analyses store the new `modelVersion`. One process only
  (no workers), so the swap is per process.
- Switching changes the `probabilities` that recommendation-service reads for FaceFit.

Errors on these routes (`message`, envelope `error.code` from the status):

| Case | Status | `message` |
|---|---|---|
| `version` does not match `^v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*$` | 400 | `Tên phiên bản không hợp lệ` |
| `name` does not match `^[a-z0-9_]+\.png$` | 400 | `Tên tệp không hợp lệ` |
| version folder (or its card) not found | 404 | `Không tìm thấy phiên bản mô hình` |
| file not in that version's `report/` | 404 | `Không tìm thấy tệp báo cáo` |
| file larger than 1 MB | 400 | `Tệp báo cáo quá lớn` |
| candidate fails the load checks (PUT) | 400 | `Không thể nạp phiên bản này: <lý do>` — a short reason, never a path or raw error: `thiếu tệp mô hình`, `không đọc được model card`, `lược đồ đặc trưng không khớp`, `danh sách lớp không hợp lệ`, `phiên bản thư viện không tương thích`, `không nạp được tệp mô hình` (the full detail is logged as a WARNING) |
| `FACE_SHAPE_CLASSIFIER=rule` (PUT) | 409 | `Service đang ở chế độ luật ngưỡng do cấu hình` |
| `X-User-Id` missing / not a UUID (PUT) | 400 | `Thiếu header bắt buộc 'X-User-Id'.` / `Header 'X-User-Id' phải là UUID hợp lệ.` |

Names are validated before any file is touched.

### `GET /admin/models` → `ModelList`

```jsonc
{ "mode": "ml",                                    // "ml" | "rule"
  "activeVersion": "v2-full-real-20261005-svm",    // the in-memory model; null in rule mode
  "updatedAt": "2026-11-30T09:50:00+00:00",        // model_settings row; null when no row or row.value != activeVersion
  "updatedBy": "uuid",                             // same rule as updatedAt
  "items": [ { "version": "v5-full-real-synth-20261019-xgb", "algorithm": "XGBoost",
               "trainedAt": "2026-10-19T03:19:03+00:00",   // card trained_at ?? created_at
               "headlineMetrics": [ { "key": "accuracy", "value": 0.5207 },   // card metrics.test_accuracy
                                    { "key": "macroF1", "value": 0.4694 } ],  // card metrics.test_macro_f1
               "isActive": false,
               "hasReport": true } ] }             // report/ holds at least one .png
```

- `items` sorted by `trainedAt` descending; a folder without a readable `model_card.json` (or
  whose name does not match the version pattern) is skipped. `headlineMetrics` always has these
  2 entries in this order; `value` is null when the card lacks it.
- Rule mode: `activeVersion` null and no item has `isActive: true`.

### `GET /admin/models/{version}` → `FaceModelDetail`

```jsonc
{ "version": "…", "algorithm": "SVM (RBF)", "estimator": "CalibratedClassifierCV(…)",
  "trainedAt": "…", "createdAt": "…",              // createdAt = export time (card created_at)
  "isActive": true, "modelSizeMb": 0.14,
  "bestParams": { "clf__C": 10, "clf__gamma": 0.01 },        // card best_params as is
  "calibration": { "method": "sigmoid", "sample_weight": "balanced" } | null,  // absent on v1
  "selection": "calibrated_cv" | null,                                         // absent on v1
  "classes": ["DIAMOND", …], "featureNames": [ /* 20 */ ], "featureSchemaVersion": "1",
  "metrics": { "accuracy", "macroF1", "brier", "nTest", "cvMacroF1", "cvFolds",
               "cvMacroF1Calibrated": 0.59 | null,
               "perClass": { "OVAL": { "precision", "recall", "f1", "support" } /* … */ } },
  "trainingData": { "nImages", "nPersons",
                    "personsPerSplit": { "train", "val", "test" },
                    "counts": { "train": { "OVAL": 677 /* … */ }, "val": {…}, "test": {…} } },
  "libraryVersions": { "sklearn": "1.9.1", "xgboost": "3.2.0" /* … as is */ },
  "report": null | {                                // null when report/ holds no .png (same rule as hasReport)
     "comparison": [ { "algo": "svm", "name": "SVM (RBF)", "accuracy", "macroPrecision", "macroRecall",
                       "macroF1", "weightedF1", "cvMacroF1": 0.51 | null, "brier": 0.10 | null,
                       "isBest": true } ],
     "images": [ { "name": "calibration_rf.png" } /* … */ ] } }
```

- Metrics map from the card: `accuracy` ← `metrics.test_accuracy`, `macroF1` ← `test_macro_f1`,
  `brier` ← `test_brier`, `nTest` ← `n_test`, `cvMacroF1` ← `cv_macro_f1`, `cvFolds` ← `cv_folds`,
  `cvMacroF1Calibrated` ← `cv_macro_f1_calibrated`; `trainingData` ← `training_data_summary`.
  A key missing from the card → null.
- `comparison`: one row per `report/metrics_<algo>.json`, in the order `rule_v0,
  rule_v1_literature, rule_v1_fitted, svm, rf, xgb` (missing ones skipped); `cvMacroF1` / `brier`
  are null for the rule rows; `isBest` = `algo` equals the version's suffix after the last `-`.
- `images`: every `.png` in `report/`, sorted by name.

### `GET /admin/models/{version}/files/{name}` → `ModelFile`

```jsonc
{ "name": "confusion_svm.png", "contentType": "image/png", "dataBase64": "iVBORw0KGgo…" }
```

PNG only, one file per request (each ≤ 1 MB on disk).

### `PUT /admin/models/active`

Body `{ "version": "v5-full-real-synth-20261019-xgb" }` (missing / not a string → 400
`VALIDATION_FAILED`), header `X-User-Id` (the admin, forwarded by api-gateway). **200** → the full
`ModelList` after the change (`activeVersion` = the new version, `updatedAt` / `updatedBy` set).
Activating the version that is already active is allowed (it only refreshes the row).
