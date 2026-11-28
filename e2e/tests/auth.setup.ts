import fs from "node:fs";
import path from "node:path";
import { expect, test as setup } from "@playwright/test";
import { CUSTOMER_STATE } from "./helpers";

// Registers a fresh customer through the UI, logs in and saves the session for the specs.
setup("register and log in a new customer", async ({ page }) => {
  const stamp = Date.now();
  const username = `e2e${stamp}`;
  const password = "Matkhau123";

  await page.goto("/register");
  await page.locator("#register-username").fill(username);
  await page.locator("#register-full-name").fill("Khach Hang Thu");
  await page.locator("#register-email").fill(`e2e+${stamp}@example.com`);
  await page.locator("#register-password").fill(password);
  await page.locator("#register-confirm-password").fill(password);
  await page.getByRole("button", { name: "Đăng ký", exact: true }).click();
  await page.waitForURL("**/login", { timeout: 30_000 });

  await page.locator("#login-identifier").fill(username);
  await page.locator("#login-password").fill(password);
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL((url) => url.pathname === "/", { timeout: 30_000 });
  await expect
    .poll(() => page.evaluate(() => window.localStorage.getItem("accessToken")))
    .not.toBeNull();

  fs.mkdirSync(path.dirname(CUSTOMER_STATE), { recursive: true });
  await page.context().storageState({ path: CUSTOMER_STATE });
});
