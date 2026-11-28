import { expect, test } from "@playwright/test";
import { pickProduct } from "./helpers";

// Main shopping flow, all through the UI:
// product page → add to cart → cart → checkout → saga confirms the order → review → "Dành cho bạn".
test("customer buys a product, the saga confirms the order, then reviews it", async ({
  page,
  request,
}) => {
  const product = await pickProduct(request);

  await test.step("add the product to the cart", async () => {
    await page.goto(`/products/${product.slug}`);
    await expect(page.locator("h1#product-heading")).toBeVisible();
    await page.getByRole("button", { name: "Thêm vào giỏ hàng" }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: product.color, exact: true }).click();
    await dialog
      .getByRole("region", { name: "Chọn kích thước" })
      .getByRole("button", { name: product.size, exact: true })
      .click();
    const confirm = dialog.getByRole("button", { name: "Thêm vào giỏ hàng" });
    await expect(confirm).toBeEnabled();
    await confirm.click();
    await expect(dialog).toBeHidden();
  });

  await test.step("select the item and go to checkout", async () => {
    await page.goto("/cart");
    await page.getByLabel("Chọn tất cả sản phẩm").check();
    await page.getByRole("link", { name: "Tiến hành thanh toán" }).click();
    await page.waitForURL((url) => url.pathname === "/checkout");
  });

  let orderUrl = "";
  await test.step("save an address and place the order", async () => {
    await page.locator("#new-address-receiver-name").fill("Khach Hang Thu");
    await page.locator("#new-address-receiver-phone").fill("0912345678");
    await page.locator("#new-address-line").fill("97 Man Thien, Thu Duc, TP HCM");
    await page.getByRole("button", { name: "Lưu địa chỉ" }).click();
    await expect(page.locator("#checkout-payment-method")).toHaveValue("CARD");
    const placeOrder = page.getByRole("button", { name: "Đặt hàng" });
    await expect(placeOrder).toBeEnabled({ timeout: 30_000 });
    await placeOrder.click();
    await page.waitForURL(/\/orders\/[0-9a-f-]{36}$/, { timeout: 30_000 });
    orderUrl = page.url();
  });

  await test.step("the checkout saga confirms the order", async () => {
    // The order page does not poll, so reload until the saga finishes. The page has two
    // status lines ("Trạng thái: …" and "Thanh toán: …"); read the order one only.
    const status = page.locator("p.order-detail__status", { hasText: "Trạng thái:" });
    const deadline = Date.now() + 60_000;
    let text = "";
    while (Date.now() < deadline) {
      await page.goto(orderUrl);
      await expect(status).toBeVisible();
      text = (await status.textContent()) ?? "";
      // Outside any retry, so a cancelled order fails the test at once.
      if (text.includes("Đã hủy")) throw new Error(`The saga cancelled the order: "${text}"`);
      if (text.includes("Đã xác nhận")) break;
      await page.waitForTimeout(2000);
    }
    expect(text).toContain("Đã xác nhận");
  });

  await test.step("the buyer can review the product", async () => {
    await page.goto(`/products/${product.slug}`);
    await page.getByRole("radio", { name: "5 sao", exact: true }).click();
    await page.getByLabel("Nội dung đánh giá").fill("Gọng đẹp, đeo vừa mặt.");
    await page.getByRole("button", { name: "Gửi đánh giá" }).click();
    await expect(page.getByText("Đánh giá của bạn")).toBeVisible();
  });

  await test.step("the home page shows the personal list", async () => {
    await page.goto("/");
    await expect(page.locator("h2#for-you-heading")).toHaveText("Dành cho bạn");
  });
});
