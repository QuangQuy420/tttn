# System test report

Minimal system test of the Smart Eyewear stack: end-to-end (E2E) tests through the browser,
a reliability/failure test with RabbitMQ stopped, and a load test of the two AI services.
Every number below comes from real runs on **2026-11-28** (one run per test; the recommendations
load levels were run a second time after a fix, section 4.1). Sources (all in the repo):

- E2E: `infra/docs/test-evidence/e2e-browser-2026-11-28.json` and
  `infra/docs/test-evidence/e2e-resilience-2026-11-28.json` (copies of the git-ignored
  `e2e/results/browser.json` / `resilience.json`; only the local home path is replaced by
  `<home>` / `<repo>`; test stdout lines are inside them).
- Load test: `infra/loadtest/results/*.json` (k6 summaries) and `infra/loadtest/results/summary.txt`.
  The first recommendations run (before the connection-pool fix, section 4.1) is kept as
  `recommendations-{1,10,25,50}vu-before-fix.json` and `summary-before-fix.txt`; the
  `recommendations-{1,10,25,50}vu.json` files and `summary.txt` are the rerun after the fix.
- Logs, gateway settings after the run, `docker ps` and machine spec:
  `infra/loadtest/results/logs-2026-11-28.txt` (first run) and
  `infra/loadtest/results/logs-2026-11-28-after-fix.txt` (rerun after the fix) — commands and UTC
  timestamps included; ids removed.

A value marked "(earlier run, raw output not kept)" or "(observed during the run; … not kept)"
was seen in the terminal or a container log during the work but has no saved file.
How to run: `e2e/README.md`, `infra/loadtest/README.md`.

## 1. Environment

| Item | Value |
|---|---|
| Run date | 2026-11-28 (E2E 01:15–01:17 UTC, warm load test 01:19–01:23 UTC, cold run 01:26–01:27 UTC, recommendations rerun after the fix 01:40–01:43 UTC) |
| Machine | Laptop, Intel Core i7-7820HQ @ 2.90 GHz, `nproc` = 8, 15 GiB RAM + 4 GiB swap (`free -h`) |
| OS | Windows + WSL2 (kernel 6.18.58.1-microsoft-standard-WSL2), Ubuntu 26.04 LTS |
| Docker | Engine 29.6.1 (client and server), Docker Compose v5.2.0 |
| Stack | `infra/docker-compose.yml`, 12 containers, rebuilt the same day, all healthy before the runs (observed; not kept) and after them (`docker ps` in `logs-2026-11-28.txt`) |
| E2E tool | Playwright 1.65.1, Chromium (headless), Node v24.20.0, 1 worker, 0 retries |
| Load tool | k6 v2.4.0 (`grafana/k6` image, `--network host`, on the same host as the stack) |
| Data | Seeded catalog (60 products, `infra/seed/products.json`), synthetic face photo `e2e/fixtures/face.png` (384×384, fictional person) |

## 2. E2E tests

Run: `npm run test:all` in `e2e/` (two Playwright commands: browser flows, then resilience).
Result: **6 / 6 passed**, 0 failed, 0 skipped, 0 flaky.

| # | Project | Test | Steps | Result | Duration |
|---|---|---|---|---|---|
| 0 | setup | register and log in a new customer | Register in the UI → login → save session | passed | 2.1 s |
| 1 | chromium | customer buys a product, the saga confirms the order, then reviews it | Product page → add to cart (dialog: color, size) → cart → checkout (new address, CARD) → reload until "Đã xác nhận" → 5-star review → home shows "Dành cho bạn" | passed | 5.6 s |
| 2 | chromium | face analysis leads to recommendations and a working virtual try-on | Upload face photo → face shape + confidence → recommended frames → try-on `?debug=1` with fake camera → real `POST /api/events` with `"TRY_ON"` → debug panel FPS > 0 | passed | 20.6 s |
| 3 | chromium | admin sees the AI models and the behavior analytics | Admin login → `/admin/ai-models` (2 cards with "Phiên bản") → `/admin/analytics` (3 chart sections, no error) | passed | 1.8 s |
| 4 | resilience | the same Idempotency-Key sent twice creates only one order | 2 concurrent checkouts with one key → same `orderId`; 3rd call → `Idempotent-Replayed: true`, same `orderId` → `CONFIRMED` | passed | 2.3 s |
| 5 | resilience | checkout still works while RabbitMQ is down and the saga resumes afterwards | `docker compose stop rabbitmq` → checkout 201 → `PENDING` after 5 s → `start rabbitmq` → `CONFIRMED` | passed | 28.1 s |

Run totals: browser run 31.7 s (started 01:15:54 UTC), resilience run 31.1 s (started 01:16:28 UTC).

Try-on debug panel at the end of test 2: `FPS: 4`, `Latency p50/p95: 304.8 / 386.8 ms`,
`Delegate: GPU` (headless WebGL may be software-emulated). This comes from headless Chromium playing a looped still image as the webcam; it
proves tracking works end to end, but it is **not** a VTO performance measurement (see section 6).

Earlier run the same day (before the final run, earlier run, raw output not kept): 5 / 6 passed. `admin.spec.ts` failed because its
check "no `[role=alert]` on the page" also matched Next.js's built-in route announcer
(`next-route-announcer`, an empty `role="alert"`). This was a test bug; the check now looks only for
the app's error component (`p[role=alert].error-state`) on both admin pages. No product code changed.

## 3. Failure test (RabbitMQ down)

| Check | Result |
|---|---|
| Checkout while RabbitMQ is stopped | HTTP 201, order created |
| Order status 5 s later, broker still down | `PENDING` (the saga cannot move without the broker) |
| Time from "RabbitMQ started" to order `CONFIRMED` | **20.5 s** (20,544 ms, final run) |
| Same measure, earlier run the same day | 31.7 s (31,692 ms) (earlier run, raw output not kept) |
| Limit in the test | 180 s |
| Stack after the test | All 12 containers healthy again (`docker ps`) |

The time includes the broker's own start-up, the outbox relay's retry back-off and the consumers
reconnecting by themselves; no service was restarted by hand.

## 4. Load test

Run: `infra/loadtest/run.sh` (30 s per level), then `MODE=cold infra/loadtest/run.sh` (10 VUs).
After the fix in section 4.1, only the recommendations levels were run again:
`FACE_VUS="" infra/loadtest/run.sh` (01:40–01:43 UTC). Face analysis (4.2) and the cold run were
not rerun; their numbers are from the first run.
During the run the gateway rate limits were lifted and the gateway downstream timeout was raised from
5 s to 30 s (overlay `infra/loadtest/docker-compose.loadtest.yml`); afterwards the gateway was back
to normal (`RATE_LIMIT_DEFAULT=100`, `RATE_LIMIT_AUTH=5`, `DOWNSTREAM_TIMEOUT_MS` unset → 5000 ms;
see `logs-2026-11-28.txt`). All VUs of a step share one k6 user and one token (registered by
`run.sh`), so `for-you` reads the same user's history and the per-user rows grow for that one user.

Thresholds (from the plan, used only for pass/fail): recommendations p95 < 500 ms per endpoint,
face analysis p95 < 3000 ms, error rate < 1 %. "req/s" is the total of all requests of the step.

### 4.1 Recommendations (`POST /api/recommendations` + `GET /api/recommendations/for-you`)

Each VU does one request to each endpoint, then waits 0.2 s. The first run found a connection-pool
deadlock in `for-you` at 25 and 50 VUs; it was fixed the same day and the four warm levels were run
again. Both runs are shown.

**Before the fix** (01:19–01:21 UTC, `recommendations-*vu-before-fix.json`, `summary-before-fix.txt`):

| VUs | Cache | Requests | req/s | Error rate | recommend p50 / p95 (ms) | for-you p50 / p95 (ms) | Result |
|---|---|---|---|---|---|---|---|
| 1 | warm | 222 | 7.37 | 0 % | 19.8 / 37.0 | 45.9 / 58.0 | pass |
| 10 | warm | 1,162 | 38.40 | 0 % | 103.1 / 202.1 | 196.9 / 399.7 | pass |
| 10 | cold | 1,086 | 35.58 | 0 % | 115.2 / 217.3 | 236.9 / 378.2 | pass |
| 25 | warm | 54 | 1.72 | 42.59 % | 454.5 / 567.7 | 30,004.2 / 30,012.2 | **fail** |
| 50 | warm | 102 | 3.18 | 48.04 % | 946.2 / 1,171.1 | 30,006.5 / 30,015.2 | **fail** |

**After the fix** (01:40–01:43 UTC, `recommendations-*vu.json`, `summary.txt`; cold run not
repeated):

| VUs | Cache | Requests | req/s | Error rate | recommend p50 / p95 (ms) | for-you p50 / p95 (ms) | Result |
|---|---|---|---|---|---|---|---|
| 1 | warm | 222 | 7.34 | 0 % | 17.8 / 36.9 | 45.6 / 60.9 | pass |
| 10 | warm | 1,232 | 40.55 | 0 % | 101.2 / 192.0 | 182.6 / 309.0 | pass |
| 25 | warm | 1,106 | 36.11 | 0 % | 366.0 / 523.1 | 807.0 / 1,063.2 | **fail** (p95 both endpoints) |
| 50 | warm | 1,122 | 35.44 | 0 % | 778.1 / 1,100.7 | 1,781.0 / 2,329.4 | **fail** (p95 both endpoints) |

Max latency, 10 VUs warm vs cold (first run): recommend 281 vs 409 ms, for-you 474 vs 466 ms. The
cold cache only affects the first requests after the restart, so its cost is small at this scale.

**Finding (first run, 25 and 50 VUs).** All failed requests are `for-you` (25 VUs: 23 of 27 failed;
50 VUs: 49 of 51 failed; k6 checks in the JSON); every `recommend` request returned 2xx, but its p95
is also over the 500 ms threshold (567.7 ms at 25 VUs, 1,171.1 ms at 50 VUs). The gateway logged
`GET /api/recommendations/for-you 504 ~30000ms` with `recommendation-service timed out on
/recommendations/for-you: timeout of 30000ms exceeded` (observed during the run; gateway log not
kept — the container was recreated when the overlay was removed). recommendation-service logged
`sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out,
timeout 30.00` 9 times, each one in `_log_impression` ("Failed to log recommendation impression"),
at 01:21:00 (end of the 25-VU step) and 01:21:33 (end of the 50-VU step) UTC
(`logs-2026-11-28.txt`). Cause: each `for-you` request kept its request session (`get_db_session`)
— and so one pooled connection, because its SELECTs open a transaction — until the end of the
request, and then asked the same pool (default 5 + 10 overflow = 15 connections) for a second
session to save the impression (`impression_repository_scope`). With ~15 requests in flight every
connection was held by a request waiting for one more, until the 30 s pool timeout. The pool timeout
(30 s) is the same as the raised gateway timeout (30 s), so the gateway cut the request at about the
moment the pool gave up. `_log_impression` catches and only logs the `TimeoutError`
(`recommendation-service/app/services/recommendation_service.py:269-270`), so without the gateway
cut-off the request would answer 200 after ~30 s and the impression row would be lost.

**Fix.** `for-you` now gives its read connection back to the pool as soon as its reads are done:
the new `IInteractionRepository.release()`
(`recommendation-service/app/repositories/interaction_repository.py:253-256`) rolls back the
read-only transaction (this path never writes), and `for_you` calls it right after the last read
(`recommendation-service/app/services/recommendation_service.py:162`), before the face-analysis call
and the impression write. Pool sizes and the impression's own unit of work are unchanged.

**Result after the fix.** The deadlock is gone: 0 % errors at every level, all 1,841 `for-you`
requests returned 200, `recommendation_impressions` got 1,841 new rows (no impression lost), and
recommendation-service logged 0 `QueuePool` / `TimeoutError` / "Failed to log recommendation
impression" lines (`logs-2026-11-28-after-fix.txt`). At 25 VUs throughput went from 1.72 to
36.11 req/s and for-you p95 from 30,012 ms to 1,063 ms. **Still failing:** the p95 < 500 ms
threshold at 25 VUs (recommend 523.1 ms, for-you 1,063.2 ms) and at 50 VUs (recommend 1,100.7 ms,
for-you 2,329.4 ms). Throughput stops at about 35–41 req/s from 10 to 50 VUs, so above ~10
concurrent users the extra requests only wait; this run does not show which resource is the limit
(CPU of the single laptop shared with k6, the 15-connection pool, or the ranking work) — not
investigated further.

### 4.2 Face analysis (`POST /api/face-analysis/analyze`, multipart upload)

No pause between requests. Not rerun after the section 4.1 fix (that fix touches only
recommendation-service); these are the numbers of the first run.

| VUs | Requests | req/s | Error rate | p50 (ms) | p95 (ms) | Result |
|---|---|---|---|---|---|---|
| 1 | 544 | 18.11 | 0 % | 53 | 67 | pass |
| 5 | 1,183 | 39.34 | 0 % | 123 | 168 | pass |
| 10 | 1,169 | 38.72 | 0 % | 255 | 326 | pass |

All 2,896 responses were 2xx (k6 check `analyze 2xx`). They were real ML analyses: the
face-processing log has 2,898 `analyze_face took … ms (method=ml, model=v2-full-real-20261005-svm)`
lines (the 2,896 load requests + 1 upload from each of the two E2E runs), between 18 and 283 ms of
service time; the 283 ms maximum is the upload of the earlier E2E run, not load traffic
(`logs-2026-11-28.txt`). Throughput stops at about 39 req/s from 5 to 10 VUs and the
latency doubles: face detection runs one request at a time behind a lock, so extra users only wait
in the queue.

## 5. Unit tests per service

Tracked test files (`git ls-files`, 2026-11-28). Counted, not run as part of this report.

| Service | Test files | Kind |
|---|---|---|
| api-gateway | 27 | 22 `*.spec.ts` (jest) + 5 `*.e2e-spec.ts` (supertest) |
| product-service | 14 | 13 `*.spec.ts` + 1 `*.e2e-spec.ts` |
| payment-service | 3 | 3 `*.spec.ts` |
| order-service | 20 | JUnit 5 (`*Test.java`, `*Tests.java`) |
| user-service | 5 | JUnit 5 (`*Test.java`) |
| recommendation-service | 18 | pytest `test_*.py` |
| face-processing-service | 7 | pytest `test_*.py` |
| web | 35 | 27 `*.test.ts` + 8 `*.test.tsx` (jest) |
| ml (training pipeline) | 10 | pytest `test_*.py` |
| **E2E** (`e2e/`, this plan) | 5 specs + 1 setup | Playwright, 6 tests (section 2) |

## 6. Known limits

- **Gateway timeout raised during the load test:** 5 s → 30 s (and rate limits lifted), so the
  numbers show service latency, not gateway limits. With normal settings, slow requests end as 504
  after 5 s and bursts get 429.
- **Face detection is serialized** by a lock in face-processing-service: throughput is capped at
  one detection at a time, whatever the number of users.
- **Single machine:** all 12 containers and the load generator (k6) run on one laptop under WSL2;
  k6 competes with the services for CPU. Numbers are indicative, not capacity figures.
- **Simulated data:** seeded catalog, a synthetic face photo (small 384×384 PNG; real photos are
  larger), test users created by the runs.
- **Fake camera ≠ real device:** try-on FPS in the E2E test comes from headless Chromium with a
  looped still image (the panel showed `Delegate: GPU`; headless WebGL may be software-emulated).
  It is not the
  VTO measurement; that must be done in front of a real camera with `?debug=1`.
- **Recommendations p95 over the threshold at 25 and 50 VUs, also after the fix:** errors are 0 %
  since the pool fix, but p95 is 523.1 / 1,063.2 ms (recommend / for-you) at 25 VUs and
  1,100.7 / 2,329.4 ms at 50 VUs (threshold 500 ms); throughput stays at about 35–41 req/s. The
  limiting resource was not investigated (section 4.1).
- **Short steps:** 30 s per load level, one run per level (the recommendations levels: one run
  before and one after the fix), no warm-up step.
- **Not run in this report:** integration tests of order-service / recommendation-service, the
  unit-test suites themselves (only counted; the recommendation-service suite was run once as a
  regression check of the section 4.1 fix — 101 passed, output not kept), any CI run (local only), real-camera VTO benchmark,
  load at more than 50 VUs.
