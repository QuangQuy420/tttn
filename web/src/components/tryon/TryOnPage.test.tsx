import { fireEvent, render, screen } from "@testing-library/react";
import { useFaceTracking } from "@/hooks/useFaceTracking";
import { useForYouRecommendations } from "@/hooks/useForYouRecommendations";
import { useProductBySlug } from "@/hooks/useProduct";
import { useProducts } from "@/hooks/useProducts";
import { resolveTryOnOverlay } from "@/lib/vto/tryOnOverlay";
import { TryOnPage } from "./TryOnPage";

jest.mock("@/hooks/useFaceTracking", () => ({ useFaceTracking: jest.fn() }));
jest.mock("@/hooks/useForYouRecommendations", () => ({ useForYouRecommendations: jest.fn() }));
jest.mock("@/hooks/useProduct", () => ({ useProductBySlug: jest.fn() }));
jest.mock("@/hooks/useProducts", () => ({ useProducts: jest.fn() }));
jest.mock("@/hooks/useTrackTryOn", () => ({ useTrackTryOn: jest.fn() }));
jest.mock("@/lib/vto/tryOnOverlay", () => ({ resolveTryOnOverlay: jest.fn() }));
jest.mock("@/components/cart/AddToCartModal", () => ({ AddToCartModal: () => null }));

const item = (slug: string) => ({ id: slug, slug, name: slug, images: [] });
const strip = () =>
  screen.queryAllByRole("button", { name: /^Thử kính / }).map((b) => b.getAttribute("aria-label"));

function setup(forYou: object) {
  (useForYouRecommendations as jest.Mock).mockReturnValue({ items: [], isLoading: false, error: null, ...forYou });
  (useProducts as jest.Mock).mockReturnValue({ products: [item("newest")] });
  (useProductBySlug as jest.Mock).mockReturnValue({ product: item("current"), isLoading: false, error: null });
  (useFaceTracking as jest.Mock).mockReturnValue({ status: "tracking", errorMessage: null, stats: null });
  (resolveTryOnOverlay as jest.Mock).mockImplementation((_product, color) => ({
    url: `frame-${color ?? "default"}`,
    note: "Gọng minh hoạ",
    colors: [
      { color: "Đỏ", hex: "#E53935" },
      { color: "Xanh", hex: "#1F3A5F" },
    ],
  }));
  render(<TryOnPage slug="current" />);
}

describe("TryOnPage", () => {
  it("offers the personalised picks without the current product, at most 8", () => {
    setup({ items: [item("current"), ...Array.from({ length: 9 }, (_, i) => item(`ai-${i}`))] });
    expect(strip()).toEqual(Array.from({ length: 8 }, (_, i) => `Thử kính ai-${i}`));
    expect(screen.getByText("Gợi ý dành cho bạn")).toBeInTheDocument();
  });

  it.each([
    ["logged out", {}],
    ["the request failed", { error: "lỗi" }],
  ])("falls back to the newest products when %s", (_name, forYou) => {
    setup(forYou);
    expect(strip()).toEqual(["Thử kính newest"]);
  });

  it("shows no strip while the picks are loading", () => {
    setup({ isLoading: true });
    expect(strip()).toEqual([]);
  });

  it("feeds the picked colour's frame to the overlay", () => {
    setup({});
    const overlayUrl = () => (useFaceTracking as jest.Mock).mock.lastCall[0].overlayImageUrl;
    expect(overlayUrl()).toBe("frame-default");
    fireEvent.click(screen.getByRole("button", { name: "Xanh" }));
    expect(overlayUrl()).toBe("frame-Xanh");
  });
});
