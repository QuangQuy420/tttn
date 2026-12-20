# E2E tests (Playwright)

End-to-end tests that drive the real stack (`docker compose` in `infra/`) through the browser and
the gateway. Nothing is mocked: the web, the gateway, all services, RabbitMQ, Redis, Postgres and
MinIO are the ones from `infra/docker-compose.yml`.

## Tests

| Project | Spec | What it checks |
|---|---|---|
| `setup` | `tests/auth.setup.ts` | Registers a new customer and logs in through the UI; saves the session to `.auth/customer.json`. |
| `chromium` | `tests/purchase-flow.spec.ts` | Product page → add to cart → cart → checkout → the saga confirms the order ("Đã xác nhận", fails at once on "Đã hủy") → 5-star review → home page shows "Dành cho bạn". |
| `chromium` | `tests/face-and-tryon.spec.ts` | Upload `fixtures/face.png` → face shape + confidence → recommended frames → try-on with `?debug=1`. Passes only when the web sends a real `POST /api/events` with `"TRY_ON"` (sent after 3 s of face tracking) and the debug panel shows a positive FPS. |
| `chromium` | `tests/admin.spec.ts` | Admin login → `/admin/ai-models` (exactly 2 model cards, each with a "Phiên bản" stat tile; the cards also hold the versions tables) → `/admin/analytics` (charts or the empty-state text, no error). |
| `resilience` | `tests/resilience.spec.ts` | (a) Two concurrent checkouts with the same `Idempotency-Key` return the same `orderId`; a third one has `Idempotent-Replayed: true`. (b) `docker compose stop rabbitmq` → checkout still returns 201 and the order stays `PENDING` → `start rabbitmq` → the order becomes `CONFIRMED` within 180 s (the time is printed). |

## Run

```bash
# 1. Stack up and healthy
cd infra && docker compose up -d --build --wait && cd ..

# 2. Once: install deps and the browser
cd e2e
npm install
npx playwright install chromium

# 3. Wait for the stack, seed the catalog, build the fake-camera video
npm run prepare-stack          # = bash scripts/prepare.sh

# 4. Run everything
npm run test:all               # = bash scripts/run-all.sh
npm run test:all -- --headed   # open Chromium ui
```

`scripts/run-all.sh` runs two Playwright commands and fails if either fails:

1. `--project=setup --project=chromium` → `results/browser.json`, `playwright-report/`, `test-results/`
2. `--project=resilience --no-deps` → `results/resilience.json`, `playwright-report-resilience/`,
   `test-results-resilience/`

The resilience run comes last because it stops RabbitMQ for the whole stack. It reuses
`.auth/customer.json` from the first run (`--no-deps`), so it does not register or log in again.
`npm test` (plain `playwright test`) would run all three projects in one go and may stop RabbitMQ
before the browser flows; use `npm run test:all`. `npm run test:resilience` runs only the resilience
project, but together with its `setup` dependency, so it registers and logs in a new customer each
time (counts against the auth rate limit). To reuse the saved session instead:
`npx playwright test --project=resilience --no-deps`.

Open a report: `npx playwright show-report` (or `npx playwright show-report playwright-report-resilience`).
Traces, videos and screenshots are kept only for failed tests (`test-results*/`).

Run one spec again without a new login (needs `.auth/customer.json` from an earlier run):

```bash
npx playwright test --project=chromium --no-deps tests/admin.spec.ts
```

Environment variables: `E2E_BASE_URL` (default `http://localhost:3000`), `E2E_API_URL`
(default `http://localhost:8080`). Open the web on `localhost`, not `127.0.0.1`: the gateway's CORS
origin and the camera permission depend on it.

## Notes

- **Face photo:** `fixtures/face.png` is a synthetic face of a fictional person, made with
  `tool-generate-image/` (class OVAL, `oval-001`), resized to 384×384 PNG, no EXIF.
- **ffmpeg** is needed once: `prepare.sh` turns `fixtures/face.png` into `fixtures/face.y4m`
  (640×480, 15 fps, 5 s, padded, not stretched; about 35 MB, git-ignored). Chromium plays it as the
  webcam (`--use-file-for-fake-video-capture`). Delete the `.y4m` to rebuild it.
- **Internet** is needed: the try-on loads the MediaPipe WASM and model from a CDN.
- **Auth rate limit:** the gateway allows 5 register and 5 login requests per minute per IP. One
  full run uses 1 register + 2 logins (customer, admin). Wait about a minute between full runs, or
  you get 429 in `auth.setup.ts`.
- **Admin precondition:** the `admin` / `Admin@123` account exists, and recommendation-service
  serves a model: a version chosen on `/admin/ai-models` (saved in its database) or, when none was
  chosen, `PREFERENCE_MODEL_VERSION` in `recommendation-service/.env`. In popularity mode the
  PreferenceScore card shows no "Phiên bản" tile and `admin.spec.ts` fails.
- **Mock payment** succeeds only when the order total is at least 1,000,000 VND, so the specs buy
  products with `minPrice=1000000` (the purchase flow takes the cheapest one, the resilience tests the
  2nd and 3rd).
- **Fake camera FPS is not a device benchmark.** The FPS in the try-on debug panel comes from
  headless Chromium on a looped still image; do not report it as the VTO measurement.
- **Workers 1, retries 0:** the tests share one user, and a failure must show up as a failure.

## Data left behind

Each full run adds to the local DB (allowed for local dev only):

- 1 new customer `e2e<timestamp>` (email `e2e+<timestamp>@example.com`).
- 3 orders for that customer (all `CONFIRMED`) with their payments, saga logs and outbox rows;
  stock of the 3 bought variants goes down by 1 each.
- 1 five-star review on the cheapest product with price ≥ 1,000,000.
- 1 face analysis (row only; the photo is not stored) and the behavior events sent by the web
  (views, try-on…).
