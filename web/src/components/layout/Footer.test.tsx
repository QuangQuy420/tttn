import { existsSync } from "node:fs";
import { join } from "node:path";
import { act, render, screen } from "@testing-library/react";
import { removeAccessToken, saveAccessToken } from "@/lib/auth/session";
import { onOpenChat } from "@/lib/chat-events";
import { Footer } from "./Footer";

describe("Footer", () => {
  it("renders the face-photo trust note", () => {
    render(<Footer />);

    expect(
      screen.getByText(/ảnh khuôn mặt của bạn không bao giờ được lưu trữ/i),
    ).toBeInTheDocument();
  });

  it("still shows a copyright line", () => {
    render(<Footer />);

    expect(screen.getByText(/© \d{4} smart eyewear/i)).toBeInTheDocument();
  });

  it("links only to pages that exist", () => {
    render(<Footer />);

    for (const link of screen.getAllByRole("link")) {
      const page = join(process.cwd(), "src/app/(shop)", link.getAttribute("href") ?? "?", "page.tsx");
      expect(existsSync(page)).toBe(true);
    }
  });

  it("opens the AI assistant", () => {
    const listener = jest.fn();
    const stop = onOpenChat(listener);
    render(<Footer />);

    act(() => screen.getByRole("button", { name: "Trợ lý AI" }).click());

    expect(listener).toHaveBeenCalledTimes(1);
    stop();
  });

  it("offers sign-in only to signed-out customers", () => {
    render(<Footer />);
    expect(screen.getByRole("link", { name: "Đăng nhập" })).toBeInTheDocument();

    act(() => saveAccessToken("token"));
    expect(screen.queryByRole("link", { name: "Đăng nhập" })).not.toBeInTheDocument();
    act(() => removeAccessToken());
  });
});
