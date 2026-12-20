import { readFileSync } from "node:fs";
import { join } from "node:path";
import { SHOP_POLICY } from "./shop-policy";

it("is the same policy the AI assistant answers from", () => {
  const file = join(process.cwd(), "../chat-service/app/data/shop_policy.json");
  const assistantPolicy = JSON.parse(readFileSync(file, "utf-8")).chinh_sach;

  expect(assistantPolicy).toMatchObject(SHOP_POLICY);
});
