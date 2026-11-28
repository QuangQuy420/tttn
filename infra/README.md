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
docker compose up -d --build --wait                      # builds 8 images, starts 12 containers
docker compose exec product-service node dist/seed.js   # once: 60 products, 8 brands, 5 categories
```

`--wait` returns when every container is `healthy`. The first build takes several minutes (Maven
and npm downloads, and the MediaPipe model for `face-processing-service`).

### Every other time

```bash
cd infra
docker compose up -d --wait     # no --build: reuses the images, much faster than the first run
docker compose ps               # all 12 must show "healthy"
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

   The same versions and their metrics are shown at http://localhost:3000/admin/ai-models.
4. Open the web at `http://localhost:3000`, not at an IP address: the browser only allows the
   camera on `localhost` or HTTPS.
5. The machine needs **internet** for the try-on: the browser loads the MediaPipe WASM + model
   from a CDN.

Things worth knowing during the demo:

- **Payment is a mock.** An order total of at least 1,000,000 ₫ succeeds (order → "Đã xác nhận");
  a lower total fails (order → "Đã hủy", stock released). This shows both saga branches.
- **Recommendations.** A new account has no behavior, so "Dành cho bạn" starts from popularity
  plus the face-shape score. To show the XGBoost ranker at work, use one account to open a few
  products (stay ≥ 2 s each), try some on, add to the wishlist / cart, then reload the home page.
  The reasons under each product ("Hợp dáng mặt …", "Giống kiểu gọng bạn hay xem") change with it.
- **Rate limits.** Login / register allow 5 requests per minute and face analysis 10 per minute,
  per user or IP. If a 429 appears, wait one minute or run `docker compose restart api-gateway`.
- **Saga logs.** Every step of an order is listed at `/admin/saga-logs`.
- **RabbitMQ failure demo.** `docker compose stop rabbitmq` → check out (the order stays
  "Chờ xác nhận") → `docker compose start rabbitmq` → the order is confirmed after about 20–30 s.
- **Automated run.** `cd ../e2e && npm run test:all` runs the whole flow in a browser in about
  one minute (see [`../e2e/README.md`](../e2e/README.md)).

## AI models

The stack serves two models. Both are plain files inside the service image; nothing is trained
at startup.

| | AI 1 — face shape | AI 2 — preference ranker |
|---|---|---|
| Service | `face-processing-service` | `recommendation-service` |
| Model | calibrated SVM (RBF), 20 geometric features | XGBoost ranker (`rank:ndcg`), 63 features |
| Model files | `face-processing-service/models/face_shape/<version>/` | `recommendation-service/models/preference/<version>/` |
| Served version (in the service `.env`) | `FACE_SHAPE_MODEL_VERSION=v2-full-real-20261005-svm` | `PREFERENCE_MODEL_VERSION=v1-sim-20261110-xgbrank` |
| Training code | `ml/face-shape/` | `ml/recommendation/` |
| Training data | 4,923 real face images (Kaggle + Roboflow; 3,521 train / 701 val / 701 test), git-ignored | simulated behavior (2,000 users, 90 days), git-ignored |
| Reports | `ml/face-shape/reports/runs/<run>/` | `ml/recommendation/reports/` |

Each version folder holds the model file and a `model_card.json` (metrics, parameters, library
versions). A service does not start when the version in its `.env` has no folder or when the
model's feature schema does not match the code. `FACE_SHAPE_CLASSIFIER=rule` switches AI 1 to
the old threshold rules; an empty `PREFERENCE_MODEL_VERSION` makes AI 2 fall back to popularity.

The full pipelines (download, dedup, landmarks, simulator, …) are described in
[`../ml/README.md`](../ml/README.md) and [`../ml/recommendation/README.md`](../ml/recommendation/README.md).
The commands below are the short path: train again on the data that is already prepared.

### Run the trained models again (no retraining)

Nothing to do: `docker compose up -d --wait` loads both. To show the saved evaluation without
training, open the committed reports:

- AI 1: `ml/face-shape/reports/runs/v2-full-real-20261005/summary.md` (+ confusion / calibration PNGs)
- AI 2: `ml/recommendation/reports/preference_results.md` (+ `figures/`), hybrid α / β study in
  `ml/recommendation/reports/hybrid/SUMMARY.md`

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
  CV macro-F1) and writes its model card.
- Use a **new** `RUN_NAME` (`v<N>-<data>-<YYYYMMDD>`) each time: reports go to
  `reports/runs/<RUN_NAME>/`, and `export` refuses a version that already exists. Re-using
  `v2-full-real-20261005` would overwrite the reports of the served model.
- Results to show: `reports/runs/<RUN_NAME>/summary.md`.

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
- `export` refuses a version that already exists — pick a new `RUN_NAME`.
- Skip `make all` if `data/sim/dataset/` is already there and you only want to train again.

### Serve a newly exported model

The model folder is copied into the image at build time, so a new version needs a rebuild.

1. Set the new version in the service `.env` (the folder name printed by `make export`):
   - `face-processing-service/.env` → `FACE_SHAPE_MODEL_VERSION=v6-full-real-20261208-svm`
   - `recommendation-service/.env` → `PREFERENCE_MODEL_VERSION=v2-sim-20261208-xgbrank`
2. Rebuild and restart only that service:

   ```bash
   cd infra
   docker compose up -d --build --wait face-processing-service
   docker compose up -d --build --wait recommendation-service
   docker compose logs face-processing-service recommendation-service | grep "Loaded"
   ```

3. Check `/admin/ai-models` shows the new version.

To go back, put the old version in `.env` and run the same `up -d --build` command. The old
model folders stay in place.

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

If a container fails with "port is already allocated", another local program uses that port
(Postgres 5432, Redis 6379, MinIO 9000 / 9001, RabbitMQ 5672 / 15672). Add a gitignored
`docker-compose.override.yml` that remaps the host port; Compose loads it automatically.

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
