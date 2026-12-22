# infra

Glue repo for the Smart Eyewear system (local only). Orchestration, seed data, shared
contracts, docs — no business logic.

- [Start the full stack](#start-the-full-stack) — first run, daily start, stop, reset
- [Demo checklist](#demo-checklist)
- [AI models](#ai-models) — which model is served, how to retrain and deploy both
- [Hot-reload (watch mode)](#hot-reload-watch-mode)
- [Postgres databases](#postgres-databases)
- [Seed data](#seed-data)
- Tests: [`../e2e/README.md`](../e2e/README.md), [`loadtest/README.md`](loadtest/README.md),
  results in [`docs/test-report.md`](docs/test-report.md)

## Start the full stack

Prerequisite: Docker Desktop / Docker Engine. All `docker compose` commands run from `infra/`.

### First run on a machine

```bash
# From the repo root: create the .env files
cp infra/.env.example infra/.env
for s in api-gateway user-service product-service order-service payment-service face-processing-service recommendation-service web; do cp $s/.env.example $s/.env; done
```

Then set two secrets by hand (see the warning in the root [`README.md`](../README.md#running-locally)):
`JWT_SECRET` (same value in `user-service/.env` and `api-gateway/.env`) and `INTERNAL_API_KEY`
(same non-empty value in the six services that have it).

```bash
cd infra
docker compose up -d --build --wait                      # builds 9 images, starts 14 containers
docker compose exec product-service node dist/seed.js   # once: 60 products, 8 brands, 5 categories
```

`--wait` returns when every container is `healthy`. The first build takes several minutes (Maven
and npm downloads, and the MediaPipe model for `face-processing-service`).

# Test Sepay
1. Lấy mã (xid) của tài khoản ngân hàng test:
docker compose exec sepay-listener sepay bank-account list
2. Bắn giao dịch tiền vào, với đúng số tiền và nội dung trên trang đơn hàng:
docker compose exec sepay-listener sepay sandbox simulate payment_in \
  --bank-account 3ea39b50-f324-11f1-8895-0afffe87053b --amount 990000 \
  --override content=DH73967207
3. Xem webhook có về không:
docker compose logs -f sepay-listener

### Every other time

```bash
cd infra
docker compose up -d --wait     # no --build: reuses the images, much faster than the first run
docker compose ps               # all 12 must show "healthy" (`sepay-listener` has no healthcheck: "running")
```

Add `--build` only after a code change or after exporting a new model (see [AI models](#ai-models)).

| What | URL |
|---|---|
| Web app | http://localhost:3000 |
| Admin | http://localhost:3000/admin — username `admin`, password `Admin@123` |
| API gateway | http://localhost:8080 (`/api/...`, `/health`) |
| RabbitMQ management | http://localhost:15672 (user / password from `infra/.env`) |
| MinIO console | http://localhost:9001 (user / password from `infra/.env`) |

### Logs, stop, reset

```bash
docker compose logs -f recommendation-service   # follow one service
docker compose restart api-gateway              # restart one service (also clears its rate-limit counters)
docker compose stop                             # stop, keep containers and data
docker compose down                             # remove containers, keep data (volumes)
docker compose down -v                          # remove everything, including Postgres and MinIO data
```

After `down -v`, the next `up` creates the databases again; run the seed command again.

**One-time cleanup of old face photos.** face-processing-service no longer stores user photos
(it only keeps the analysis result), but photos uploaded before that change are still in the
`face-images` bucket. Delete them once, by hand (run from `infra/`, the stack must be up):

```bash
docker compose exec minio sh -c 'mc alias set local http://localhost:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc rm --recursive --force local/face-images'
```

Or empty the bucket in the MinIO console (http://localhost:9001). This cannot be undone. The
bucket itself stays (empty): the service creates it again on every startup. Do **not** use
`docker compose down -v` for this — it also wipes the `product-images` bucket and all databases.

More ways to read the logs (run from `infra/`):

```bash
docker compose logs --tail 100 api-gateway        # last 100 lines of one service
docker compose logs --since 10m order-service     # only the last 10 minutes
docker compose logs -f api-gateway order-service  # follow several services at once
docker compose logs --no-color | grep <request-id>   # every line of one request, in all services
```

`<request-id>` is the `X-Request-Id` response header of the request (browser DevTools → Network).
Services only print to stdout; Docker keeps the lines per container, so they are lost when the
container is removed (`down`, or a rebuild that recreates it).

## Demo checklist

Before the demo:

1. `docker compose up -d --wait`, then `docker compose ps` → 12 × `healthy`.
2. Check the catalog has products (home page). If it is empty, run the seed command.
3. Check both models are loaded:

   ```bash
   docker compose logs face-processing-service recommendation-service | grep "Loaded"
   # Loaded face-shape model v2-full-real-20261005-svm ...
   # Loaded preference model v1-sim-20261110-xgbrank
   ```

   The versions are the ones last chosen on http://localhost:3000/admin/ai-models, or the `.env`
   versions above when nothing was chosen there yet. That page lists every version of both models
   with the active one marked "Đang dùng".
4. Pick the versions to show on `/admin/ai-models` ("Dùng phiên bản này"), and open each
   version's detail page ("Xem chi tiết") once to check the report images load. A version without
   a report shows "Chưa có báo cáo".
5. Open the web at `http://localhost:3000`, not at an IP address: the browser only allows the
   camera on `localhost` or HTTPS.
6. The machine needs **internet** for the try-on: the browser loads the MediaPipe WASM + model
   from a CDN.

Things worth knowing during the demo:

- **Card payment is a mock.** An order total of at least 1,000,000 ₫ succeeds (order → "Đã xác nhận");
  a lower total fails (order → "Đã hủy", stock released). This shows both saga branches.
- **Recommendations.** A new account has no behavior, so "Dành cho bạn" starts from popularity
  plus the face-shape score. To show the XGBoost ranker at work, use one account to open a few
  products (stay ≥ 2 s each), try some on, add to the wishlist / cart, then reload the home page.
  The reasons under each product ("Hợp dáng mặt …", "Giống kiểu gọng bạn hay xem") change with it.
- **Rate limits.** Login / register allow 5 requests per minute, face analysis 10 per minute and
  the AI chat 10 messages per minute, per user or IP. Inside Docker all guests share one IP, so
  guests together get 10 chat messages per minute (`RATE_LIMIT_CHAT` in `api-gateway/.env`). If a
  429 appears, wait one minute or run `docker compose restart api-gateway`.
- **Saga logs.** Every step of an order is listed at `/admin/saga-logs`.
- **Model versions.** On `/admin/ai-models`, "Dùng phiên bản này" switches the served model at
  once, without a restart; the next face analysis and the next "Dành cho bạn" use it (the new
  version name is stored with them). The detail page of a version shows its training data,
  metrics, the comparison with the other methods of the same run, and the report figures
  (confusion matrices, calibration plots, α / β study). Switching the face model also changes the
  face-shape probabilities that the FaceFit score of the recommendations uses.
- **RabbitMQ failure demo.** `docker compose stop rabbitmq` → check out (the order stays
  "Chờ xác nhận") → `docker compose start rabbitmq` → the order is confirmed after about 20–30 s.
- **Automated run.** `cd ../e2e && npm run test:all` runs the whole flow in a browser in about
  one minute (see [`../e2e/README.md`](../e2e/README.md)).

## AI models

The stack serves two models. Every version is a plain folder inside the service image; nothing
is trained at startup. The admin page `/admin/ai-models` lists the versions and switches the
served one at runtime.

| | AI 1 — face shape | AI 2 — preference ranker |
|---|---|---|
| Service | `face-processing-service` | `recommendation-service` |
| Model | calibrated classifier on 20 geometric features: SVM (RBF) for v1–v4, XGBoost for v5 | XGBoost ranker (`rank:ndcg`), 63 features |
| Versions | 5: `v1-full-real-20260930-svm`, `v2-full-real-20261005-svm`, `v3-curated-real-20261018-svm`, `v4-curated-real-synth-20261018-svm`, `v5-full-real-synth-20261019-xgb` | 1: `v1-sim-20261110-xgbrank` |
| Model files | `face-processing-service/models/face_shape/<version>/` | `recommendation-service/models/preference/<version>/` |
| Default version (in the service `.env`) | `FACE_SHAPE_MODEL_VERSION=v2-full-real-20261005-svm` | `PREFERENCE_MODEL_VERSION=v1-sim-20261110-xgbrank` |
| Training code | `ml/face-shape/` | `ml/recommendation/` |
| Training data | v1 / v2: 4,923 real face images (Kaggle + Roboflow; 3,521 train / 701 val / 701 test); v3–v5: curated and / or synthetic sets (see each version's detail page). Git-ignored | simulated behavior (2,000 users, 90 days), git-ignored |
| Reports | `<version>/report/` (shown on the detail page); source `ml/face-shape/reports/runs/<run>/` | `<version>/report/` (shown on the detail page); source `ml/recommendation/reports/` |

Each version folder holds the model file, a `model_card.json` (metrics, parameters, library
versions) and a `report/` folder (metrics JSON + PNG figures copied at export time; may be
missing, then the detail page shows "Chưa có báo cáo").

**Which version is served.** At startup each service uses, in this order:

1. AI 1 only: `FACE_SHAPE_CLASSIFIER=rule` → the old threshold rules; the page shows this mode and
   hides the "Dùng phiên bản này" buttons.
2. The version last chosen on `/admin/ai-models`, saved in the service's own database (table
   `model_settings`). If it cannot be loaded, the service logs a warning and goes on with step 3.
3. The version in the service `.env` (`FACE_SHAPE_MODEL_VERSION` / `PREFERENCE_MODEL_VERSION`).
   A service does not start when this version has no folder or when the model's feature schema
   does not match the code.
4. AI 2 only: no saved choice and an empty `PREFERENCE_MODEL_VERSION` → popularity mode. The
   page shows this mode; choosing a version there turns the ranker on.

Switching on the page needs the `order:manage` permission, takes effect at once (no restart) and
survives a restart. A version that fails to load is refused with a Vietnamese error and the
served version stays the same.

The full pipelines (download, dedup, landmarks, simulator, …) are described in
[`../ml/README.md`](../ml/README.md) and [`../ml/recommendation/README.md`](../ml/recommendation/README.md).
The commands below are the short path: train again on the data that is already prepared.

### Run the trained models again (no retraining)

Nothing to do: `docker compose up -d --wait` loads both. To show the saved evaluation without
training, open a version's detail page on `/admin/ai-models` ("Xem chi tiết"), or the committed
reports:

- AI 1: `face-processing-service/models/face_shape/<version>/report/` (copied from
  `ml/face-shape/reports/runs/<run>/`: `summary.md`, confusion / calibration PNGs)
- AI 2: `recommendation-service/models/preference/<version>/report/` (copied from
  `ml/recommendation/reports/`: `preference_results.md`, `figures/`, and the hybrid α / β study
  `hybrid/SUMMARY.md`)

### Retrain AI 1 (face shape)

Needs the Python 3.11 venv `ml/face-shape/.venv` and the prepared dataset
`ml/face-shape/data/datasets/full-real/processed/{features.parquet,splits.csv}` (git-ignored; on
a new machine build them first with `make all`, see `ml/README.md` — that part downloads ~720 MB
and is too slow for a live demo).

```bash
cd ml/face-shape
make train evaluate RUN_NAME=v6-full-real-20261208    # ~6 min train + ~10 s evaluate (CPU)
make export RUN_NAME=v6-full-real-20261208            # -> face-processing-service/models/face_shape/v6-full-real-20261208-<algo>/
```

- `train` tunes SVM / Random Forest / XGBoost with grouped cross-validation on train + val, then
  calibrates them. `evaluate` scores the test split once. `export` copies the best model (highest
  CV macro-F1), writes its model card (with `trained_at`, the training time of the run) and
  copies the run's report (metrics, confusion / calibration PNGs, `summary.md`) into
  `<version>/report/`.
- Use a **new** `RUN_NAME` (`v<N>-<data>-<YYYYMMDD>`) each time: reports go to
  `reports/runs/<RUN_NAME>/`, and `export` refuses a version that already exists. Re-using
  `v2-full-real-20261005` would overwrite the reports of the served model.
- Results to show: the version's detail page on `/admin/ai-models`, or
  `reports/runs/<RUN_NAME>/summary.md`.
- An exported version without a `report/` folder gets one with
  `make export-report RUN_NAME=<run> VERSION=<version>` (the model files are not touched).

### Retrain AI 2 (preference ranker)

Needs the venv `ml/recommendation/.venv`. The dataset is simulated, so it can be rebuilt from
nothing in about one minute.

```bash
cd ml/recommendation
make all CATALOG_SOURCE=seed            # optional (~1 min): simulate behavior again + build the dataset
make train                              # ~3 min: LR / RF / XGBoost / XGBoost ranker
make evaluate                           # ~35 s: reports/preference_results.{md,csv,json} + figures
make export RUN_NAME=v2-sim-20261208    # -> recommendation-service/models/preference/v2-sim-20261208-<algo>/
```

- Every step is seeded, so the same data and `TRAIN_SEED` give the same numbers as the committed
  report (within 0.001). `make evaluate` rewrites the files in `reports/`.
- `export` refuses a version that already exists — pick a new `RUN_NAME`. It also copies
  `preference_results.{json,md}` and the `figures/` PNGs into `<version>/report/`.
- The hybrid α / β study runs against the exported folder (`make experiment-hybrid`, see
  `ml/recommendation/README.md`); afterwards `make export-report VERSION=<version>` adds its
  figures and summary to `<version>/report/`.
- Skip `make all` if `data/sim/dataset/` is already there and you only want to train again.

### Serve a newly exported model

The model folder is copied into the image at build time, so a new version needs one rebuild to
appear in the list. Choosing it after that needs no restart.

1. Rebuild and restart only that service:

   ```bash
   cd infra
   docker compose up -d --build --wait face-processing-service
   docker compose up -d --build --wait recommendation-service
   ```

2. Open `/admin/ai-models`: the new version (the folder name printed by `make export`) is in the
   versions table. Click "Dùng phiên bản này" and confirm. The choice is saved and kept after a
   restart.
3. Optional: also make it the default for a fresh database by setting it in the service `.env`
   (`FACE_SHAPE_MODEL_VERSION=v6-full-real-20261208-svm` /
   `PREFERENCE_MODEL_VERSION=v2-sim-20261208-xgbrank`). A version chosen on the page wins over
   `.env`.

To go back, choose the old version on the same page. The old model folders stay in place.

## Hot-reload (watch mode)

```bash
docker compose -f docker-compose.yml -f docker-compose.watch.yml watch
```

If you also have a local, gitignored `docker-compose.override.yml` (e.g. a remapped Postgres
port), list it explicitly too — passing any `-f` disables Compose's auto-loaded override:

```bash
docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.watch.yml watch
```

This syncs source changes for `api-gateway`, `product-service`, `payment-service`, `web` and
`face-processing-service` straight into their running dev containers. `order-service`,
`user-service` and `recommendation-service` have no dev target: a source change rebuilds the
image and restarts the container (1–2 minutes for the Java services). Use the normal
`docker compose up` for a demo, not watch mode.

## Postgres databases

One Postgres server, one database per service (`POSTGRES_MULTIPLE_DATABASES` in `.env`).
`scripts/init-multiple-dbs.sh` creates them only on the **first** boot of the `pgdata` volume.
If your volume already exists, create a newly added database by hand, e.g.:

```bash
docker compose exec postgres createdb -U app recommendation_db
```

### PgBouncer

The six services do not connect to Postgres directly. Their `DATABASE_URL` points to
`pgbouncer:6432`, a PgBouncer connection pooler in **session mode** that forwards to
`postgres:5432` ([ADR 0006](docs/adr/0006-pgbouncer-connection-pooling.md)). Migrations at
startup use the same URL. Admin and seed commands (`docker compose exec postgres ...`, port
`5432` on the host) still go to the `postgres` container directly, on purpose.

PgBouncer is published on host port `6432`. Its admin console is the virtual `pgbouncer`
database (the commands read the user and password already set in the container):

```bash
docker compose exec pgbouncer sh -c 'PGPASSWORD="$DB_PASSWORD" psql -h 127.0.0.1 -p 6432 -U "$DB_USER" pgbouncer -c "SHOW POOLS;"'
docker compose exec pgbouncer sh -c 'PGPASSWORD="$DB_PASSWORD" psql -h 127.0.0.1 -p 6432 -U "$DB_USER" pgbouncer -c "SHOW STATS;"'
```

Pools are created on first connection, so a database appears in `SHOW POOLS` only after its
service has connected.

Pool settings are `PGBOUNCER_POOL_MODE`, `PGBOUNCER_DEFAULT_POOL_SIZE` and
`PGBOUNCER_MAX_CLIENT_CONN` in `.env`. The image writes its config only when the container is
created, so `docker compose restart` does not apply a change; recreate the container instead:

```bash
docker compose up -d --force-recreate pgbouncer
```

Recreating `pgbouncer` drops every service's open database connections. Services reconnect on
next use; the Java services (`order-service`, `user-service`) log HikariCP "Failed to validate
connection" warnings once while they recover.

The service `.env` files are not tracked by git. Every developer must change `DATABASE_URL` in
their own six service `.env` files from `postgres:5432` to `pgbouncer:6432` (the same one-line
change as in each `.env.example`). Without it the stack still works, but that service skips the
pooler.

If a container fails with "port is already allocated", another local program uses that port
(Postgres 5432, PgBouncer 6432, Redis 6379, MinIO 9000 / 9001, RabbitMQ 5672 / 15672). Add a
gitignored `docker-compose.override.yml` that remaps the host port; Compose loads it automatically.

## Seed data

Loads `seed/products.json` into `product_db` (`product-service` only). Safe to run again:
existing SKUs are skipped. Categories in the seed are one level only (`name` and legacy-valid
`slug`); do not add a `parent` field. Products continue to reference categories by their names.

Inside a running container (the usual way):

```bash
docker compose exec product-service node dist/seed.js
```

Local, without Docker:

```bash
cd ../product-service && npm run seed
```

To wipe and reseed the catalog, see [`seed/README.md`](seed/README.md).
