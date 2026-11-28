import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import type { APIRequestContext } from "@playwright/test";

export const API_URL = process.env.E2E_API_URL ?? "http://localhost:8080";
export const CUSTOMER_STATE = path.join(__dirname, "..", ".auth", "customer.json");

// The mock payment succeeds only when the order total is at least this amount.
const MIN_PAID_TOTAL = 1_000_000;

export interface PickedProduct {
  id: string;
  slug: string;
  name: string;
  variantId: string;
  color: string;
  size: string;
  unitPrice: number;
}

// The web keeps the JWT only in localStorage["accessToken"]; auth.setup.ts saved it.
export function customerToken(): string {
  const state = JSON.parse(fs.readFileSync(CUSTOMER_STATE, "utf8")) as {
    origins: { localStorage: { name: string; value: string }[] }[];
  };
  for (const origin of state.origins) {
    const entry = origin.localStorage.find((item) => item.name === "accessToken");
    if (entry) return entry.value;
  }
  throw new Error("No accessToken in the saved storage state — did auth.setup.ts run?");
}

export function authHeaders(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}` };
}

// Picks a PUBLISHED product whose price makes the mock payment succeed, and one of its
// in-stock variants. `skip` chooses another product so two tests do not buy the same one.
export async function pickProduct(request: APIRequestContext, skip = 0): Promise<PickedProduct> {
  const list = await request.get(
    `${API_URL}/api/products?minPrice=${MIN_PAID_TOTAL}&sort=price_asc&limit=20`,
  );
  if (!list.ok()) throw new Error(`GET /api/products failed: ${list.status()}`);
  const products = ((await list.json()) as { data: { slug: string }[] }).data;

  let skipped = 0;
  for (const item of products) {
    const detailRes = await request.get(`${API_URL}/api/products/slug/${item.slug}`);
    if (!detailRes.ok()) continue;
    const detail = ((await detailRes.json()) as { data: any }).data;
    const variant = (detail.variants ?? []).find((v: any) => Number(v.stock) > 0);
    if (!variant) continue;
    if (skipped < skip) {
      skipped += 1;
      continue;
    }
    return {
      id: detail.id,
      slug: detail.slug,
      name: detail.name,
      variantId: variant.id,
      color: variant.color,
      size: variant.size,
      unitPrice: Number(detail.basePrice) + Number(variant.extraPrice ?? 0),
    };
  }
  throw new Error("No in-stock product with price >= 1,000,000 — run the product seed first.");
}

export async function addToCartViaApi(
  request: APIRequestContext,
  token: string,
  product: PickedProduct,
): Promise<void> {
  const res = await request.post(`${API_URL}/api/cart/items`, {
    headers: authHeaders(token),
    data: { productId: product.id, variantId: product.variantId, quantity: 1 },
  });
  if (!res.ok()) throw new Error(`POST /api/cart/items failed: ${res.status()} ${await res.text()}`);
}

export function checkoutViaApi(
  request: APIRequestContext,
  token: string,
  product: PickedProduct,
  idempotencyKey: string = randomUUID(),
) {
  return request.post(`${API_URL}/api/orders/checkout`, {
    headers: { ...authHeaders(token), "Idempotency-Key": idempotencyKey },
    data: {
      receiverName: "Khach Hang Thu",
      receiverPhone: "0912345678",
      shippingAddress: "97 Man Thien, Thu Duc, TP HCM",
      paymentMethod: "CARD",
      variantIds: [product.variantId],
    },
  });
}

// Polls the order until the saga reaches `wanted`. Fails at once when it is cancelled.
export async function waitForOrderStatus(
  request: APIRequestContext,
  token: string,
  orderId: string,
  wanted: string,
  timeoutMs = 60_000,
): Promise<{ status: string; elapsedMs: number }> {
  const started = Date.now();
  let last = "";
  while (Date.now() - started < timeoutMs) {
    const res = await request.get(`${API_URL}/api/orders/${orderId}`, {
      headers: authHeaders(token),
    });
    if (res.ok()) {
      last = ((await res.json()) as { data: { status: string } }).data.status;
      if (last === wanted) return { status: last, elapsedMs: Date.now() - started };
      if (last === "CANCELLED") throw new Error(`Order ${orderId} was cancelled by the saga`);
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`Order ${orderId} did not reach ${wanted} in ${timeoutMs} ms (last: ${last})`);
}
