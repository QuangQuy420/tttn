import { expect, test } from "@playwright/test";

// The admin logs in here, so this spec starts without the customer's saved session.
test.use({ storageState: { cookies: [], origins: [] } });

test("admin sees the AI models and the behavior analytics", async ({ page }) => {
  await page.goto("/login");
  await page.locator("#login-identifier").fill("admin");
  await page.locator("#login-password").fill("Admin@123");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 30_000 });

  await page.goto("/admin/ai-models");
  await expect(page.getByRole("heading", { name: "Nhận diện dáng mặt" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Gợi ý sản phẩm (PreferenceScore)" }),
  ).toBeVisible();
  const cards = page.locator(".admin-model-card");
  await expect(cards).toHaveCount(2);
  // Scoped to the stat-tile labels: each card also holds a versions table ("Tên phiên bản",
  // "Dùng phiên bản này"), which a card-wide getByText("Phiên bản") would match too.
  for (const card of await cards.all()) {
    await expect(
      card.locator(".admin-stat-card__label").getByText("Phiên bản", { exact: true }),
    ).toBeVisible();
  }
  // The app's ErrorState; a bare [role=alert] would also match Next.js's route announcer.
  const errorState = page.locator("p[role=alert].error-state");
  await expect(errorState).toHaveCount(0);

  await page.goto("/admin/analytics");
  for (const heading of ["Số event theo ngày", "Phễu chuyển đổi", "Phân bố dáng mặt"]) {
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  }
  await expect(errorState).toHaveCount(0);
  await expect(
    page
      .getByRole("img")
      .or(page.getByText("Chưa có dữ liệu trong khoảng thời gian này."))
      .first(),
  ).toBeVisible();
});
