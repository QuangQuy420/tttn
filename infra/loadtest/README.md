# Load test (k6)

Measures latency (p50/p95), throughput (requests/s) and error rate of the two AI services through
the gateway, at several numbers of concurrent virtual users (VUs). k6 runs from the `grafana/k6`
Docker image with `--network host`, so no local k6 install is needed.

## Run

```bash
# Stack up, healthy and seeded (see e2e/README.md: `npm run prepare-stack` seeds and builds the fixture)
cd infra && docker compose up -d --wait && cd ..

infra/loadtest/run.sh                  # warm: recommendations 1/10/25/50 VUs, face analysis 1/5/10 VUs
DURATION=60s infra/loadtest/run.sh     # longer steps (default 30s per step)
REC_VUS="10" FACE_VUS="" infra/loadtest/run.sh   # pick the levels
MODE=cold infra/loadtest/run.sh        # cold catalog cache, recommendations only (default 10 VUs)
```

Needs `docker`, `curl`, `jq`, and `e2e/fixtures/face.png` (the face-analysis upload).

`run.sh` writes to `results-local/` (git-ignored; each run overwrites the one before). `results/`
is the committed run of 2026-11-28 used in `infra/docs/test-report.md`; `run.sh` never changes it.

What `run.sh` does:

1. Restarts `api-gateway` with the overlay `docker-compose.loadtest.yml`.
2. Registers a fresh user `k6u<timestamp>` and logs in (the token is used by `for-you` and `analyze`).
3. Runs each VU level for `DURATION`; each step writes
   `results-local/<script>-<N>vu[-cold].json` (full k6 summary) and one line in
   `results-local/summary.txt`.
4. On exit (also on error or Ctrl-C) restores the gateway with `docker compose up -d --wait api-gateway`,
   which drops the overlay.

A failing threshold makes k6 exit with code 99. That is a result, not a script error: the run goes on
and `summary.txt` gets a line `(… k6 exit 99 — 99 = a threshold failed)` after the numbers.

## Scripts

| Script | Requests per iteration | Thresholds (pass/fail only) |
|---|---|---|
| `recommendations.k6.js` | `POST /api/recommendations` `{faceShape, limit: 20}` (anonymous, the face shape rotates over the 6 classes), then `GET /api/recommendations/for-you?limit=10` with the token; 0.2 s pause | p95 < 500 ms per endpoint (tag `endpoint:recommend` / `endpoint:for-you`), errors < 1 % |
| `face-analysis.k6.js` | `POST /api/face-analysis/analyze` multipart `file=face.png`; no pause | p95 < 3000 ms, errors < 1 % |

Script variables: `VUS`, `DURATION`, `K6_API_URL` (default `http://localhost:8080`), `K6_TOKEN`,
`K6_FACE` (face-analysis only), `SUMMARY_OUT` (path of the JSON summary written by `handleSummary`).
Do not call it `K6_OUT`: k6 reads that name itself as an output plugin (`--out`) and fails.

## The overlay (`docker-compose.loadtest.yml`)

During the test the gateway would answer 429 long before the services are busy (normal limits:
100 requests/min/IP default, 5 auth, 10 face analyze, 60 events). The overlay sets all four limits
to 1,000,000 and raises `DOWNSTREAM_TIMEOUT_MS` from the default 5000 ms to **30000 ms**, so the
numbers show the real service latency instead of the gateway's 5 s cut-off (504). Compose
`environment` wins over `env_file`, so `api-gateway/.env` is never edited.

Check that the gateway is back to normal after a run:

```bash
cd infra && docker compose exec api-gateway printenv RATE_LIMIT_DEFAULT DOWNSTREAM_TIMEOUT_MS
# 100 and nothing (unset → 5000 ms default)
```

## Warm vs cold cache

recommendation-service keeps the whole catalog in Redis under `rec:catalog:v1` (refreshed by
product events). A normal (warm) run reads it from Redis. `MODE=cold` deletes the key and restarts
`recommendation-service` right before the step, so the first requests must load the catalog from
product-service again. Only the first seconds of the step are cold, so compare `max` and the first
requests, not only p95. Results: `results-local/recommendations-10vu-cold.json` and a
`recommendations-10vu-cold:` line appended to `summary.txt` (cold mode does not clear the file).

## Limits of these numbers

- One dev machine; k6 runs on the same host as the stack, so it competes for the same CPU.
- The fixture is a small 384×384 PNG; real phone photos are larger and slower to analyze.
- face-processing-service runs face detection one request at a time (a lock), so throughput of
  `analyze` stops growing once the lock is the bottleneck.
- Every `analyze` request stores one analysis row (the photo is not stored) for the k6 user, and
  every `for-you` request stores one recommendation impression.
- Results of the 2026-11-28 run and their reading: `infra/docs/test-report.md`.
