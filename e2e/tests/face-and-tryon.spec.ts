import path from "node:path";
import { expect, test } from "@playwright/test";

const FACE_IMAGE = path.join(__dirname, "..", "fixtures", "face.png");
const TRY_ON_ERRORS = [
  "Trình duyệt này không hỗ trợ truy cập camera.",
  "Không thể truy cập camera. Vui lòng cho phép quyền camera để thử kính AR.",
  "Không thể tải mô hình nhận diện khuôn mặt. Vui lòng thử lại.",
];

// AI flow: upload a face photo → face shape → recommended frames → live try-on with a fake
// camera (the browser plays fixtures/face.y4m as the webcam).
test("face analysis leads to recommendations and a working virtual try-on", async ({ page }) => {
  await test.step("analyze a face photo", async () => {
    await page.goto("/face-analysis");
    await page.getByLabel("Tải lên ảnh khuôn mặt").setInputFiles(FACE_IMAGE);
    // The upload starts the analysis by itself (no submit button).
    const card = page.locator(".face-analysis__result-card");
    await expect(card.getByText("Dáng khuôn mặt")).toBeVisible({ timeout: 60_000 });
    await expect(card.getByText("Độ tin cậy")).toBeVisible();
    await expect(page.locator("p[role=alert].error-state")).toHaveCount(0);
  });

  let tryOnHref = "";
  await test.step("open the frames recommended for this face shape", async () => {
    await page.getByRole("link", { name: "Xem tất cả gọng kính phù hợp" }).click();
    await page.waitForURL(/\/recommendations\?faceShape=/);
    await expect(page.locator(".product-card").first()).toBeVisible({ timeout: 30_000 });
    const href = await page.getByRole("link", { name: "Thử kính AR" }).first().getAttribute("href");
    expect(href).toBeTruthy();
    tryOnHref = href as string;
  });

  await test.step("try the frame on with the camera", async () => {
    // The web sends TRY_ON only after 3 s of real face tracking, so this request proves the
    // landmark model loaded and followed the face.
    const tryOnEvent = page.waitForRequest(
      (req) =>
        req.method() === "POST" &&
        req.url().includes("/api/events") &&
        (req.postData() ?? "").includes('"TRY_ON"'),
      { timeout: 90_000 },
    );
    await page.goto(`${tryOnHref}${tryOnHref.includes("?") ? "&" : "?"}debug=1`);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Thử kính");
    await tryOnEvent;

    for (const message of TRY_ON_ERRORS) {
      await expect(page.getByText(message)).toHaveCount(0);
    }
    const debug = page.locator(".try-on__debug");
    await expect(debug).toContainText(/FPS: [1-9]\d*/);
    console.log(`[try-on debug] ${((await debug.textContent()) ?? "").replace(/\s+/g, " ")}`);
  });
});
