import path from "node:path";
import { defineConfig, devices } from "@playwright/test";

// The web must be opened on "localhost" (not 127.0.0.1): the gateway's CORS origin and the
// browser's camera permission both depend on it.
const BASE_URL = process.env.E2E_BASE_URL ?? "http://localhost:3000";
const FAKE_CAMERA = path.join(__dirname, "fixtures", "face.y4m");
const CUSTOMER_STATE = path.join(__dirname, ".auth", "customer.json");

export default defineConfig({
  testDir: "./tests",
  // One worker, no retries: the tests share one user and the gateway allows only 5 logins
  // per minute per IP.
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  // Traces/screenshots of failed tests; Playwright empties this folder at the start of a run, so
  // the resilience run (scripts/run-all.sh) uses its own folder and keeps the browser run's files.
  outputDir: process.env.E2E_OUTPUT ?? "test-results",
  reporter: [
    ["list"],
    // Paths come from env so the browser run and the resilience run (scripts/run-all.sh) do not
    // overwrite each other. Playwright empties test-results/ on every run, so JSON goes to results/.
    ["html", { outputFolder: process.env.E2E_HTML ?? "playwright-report", open: "never" }],
    ["json", { outputFile: process.env.E2E_JSON ?? "results/browser.json" }],
  ],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
    video: "retain-on-failure",
    screenshot: "only-on-failure",
    permissions: ["camera"],
    launchOptions: {
      args: [
        "--use-fake-ui-for-media-stream",
        "--use-fake-device-for-media-stream",
        `--use-file-for-fake-video-capture=${FAKE_CAMERA}`,
      ],
    },
  },
  projects: [
    { name: "setup", testMatch: /auth\.setup\.ts/ },
    {
      name: "chromium",
      testIgnore: /resilience\.spec\.ts/,
      testMatch: /.*\.spec\.ts/,
      dependencies: ["setup"],
      use: { ...devices["Desktop Chrome"], storageState: CUSTOMER_STATE },
    },
    // Stops and starts RabbitMQ, so scripts/run-all.sh runs it as a second command (with
    // --no-deps) after the browser flows. It depends on setup only, so a failing browser test
    // does not skip it.
    {
      name: "resilience",
      testMatch: /resilience\.spec\.ts/,
      dependencies: ["setup"],
      use: { ...devices["Desktop Chrome"], storageState: CUSTOMER_STATE },
    },
  ],
});
