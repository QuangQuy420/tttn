import { execSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import path from "node:path";
import { expect, test } from "@playwright/test";
import {
  addToCartViaApi,
  checkoutViaApi,
  customerToken,
  pickProduct,
  waitForOrderStatus,
} from "./helpers";

const COMPOSE_FILE = path.join(__dirname, "..", "..", "infra", "docker-compose.yml");

function compose(args: string): void {
  execSync(`docker compose -f "${COMPOSE_FILE}" ${args}`, { stdio: "inherit" });
}

// System-level reliability checks (API level, no browser).
test.describe("checkout reliability", () => {
  test.describe.configure({ mode: "serial" });
  // Safety net: the broker must be running after this file, even if a test was killed mid-way.
  test.afterAll(() => compose("start rabbitmq"));

  test("the same Idempotency-Key sent twice creates only one order", async ({ request }) => {
    const token = customerToken();
    const product = await pickProduct(request, 1);
    await addToCartViaApi(request, token, product);

    const key = randomUUID();
    const [first, second] = await Promise.all([
      checkoutViaApi(request, token, product, key),
      checkoutViaApi(request, token, product, key),
    ]);
    expect(first.status()).toBe(201);
    expect(second.status()).toBe(201);
    const firstId = (await first.json()).data.orderId;
    const secondId = (await second.json()).data.orderId;
    expect(firstId).toBeTruthy();
    expect(secondId).toBe(firstId);

    const replay = await checkoutViaApi(request, token, product, key);
    expect(replay.status()).toBe(201);
    expect(replay.headers()["idempotent-replayed"]).toBe("true");
    expect((await replay.json()).data.orderId).toBe(firstId);

    await waitForOrderStatus(request, token, firstId, "CONFIRMED");
  });

  test("checkout still works while RabbitMQ is down and the saga resumes afterwards", async ({
    request,
  }) => {
    test.setTimeout(300_000);
    const token = customerToken();
    const product = await pickProduct(request, 2);
    await addToCartViaApi(request, token, product);

    let orderId = "";
    compose("stop rabbitmq");
    try {
      const res = await checkoutViaApi(request, token, product);
      expect(res.status()).toBe(201);
      orderId = (await res.json()).data.orderId;

      // The saga cannot move without the broker: the order must stay PENDING.
      await new Promise((resolve) => setTimeout(resolve, 5000));
      const pending = await request.get(
        `${process.env.E2E_API_URL ?? "http://localhost:8080"}/api/orders/${orderId}`,
        { headers: { Authorization: `Bearer ${token}` } },
      );
      expect((await pending.json()).data.status).toBe("PENDING");
    } finally {
      compose("start rabbitmq");
    }

    // The outbox relay retries with backoff (max 60 s) and the consumers reconnect.
    const done = await waitForOrderStatus(request, token, orderId, "CONFIRMED", 180_000);
    console.log(`[resilience] order confirmed ${done.elapsedMs} ms after RabbitMQ came back`);
  });
});
