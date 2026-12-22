import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRouter, useSearchParams } from "next/navigation";
import { useAvailableFrameShapes } from "@/hooks/useAvailableFrameShapes";
import { useBrands } from "@/hooks/useBrands";
import { useCategories } from "@/hooks/useCategories";
import { useProducts } from "@/hooks/useProducts";
import type { Product } from "@/types/product";
import { parsePageSize, ProductListPage } from "./ProductListPage";

jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
  useSearchParams: jest.fn(),
  usePathname: jest.fn(() => "/"),
}));
jest.mock("@/hooks/useProducts", () => ({ useProducts: jest.fn() }));
jest.mock("@/hooks/useCategories", () => ({ useCategories: jest.fn() }));
jest.mock("@/hooks/useAvailableFrameShapes", () => ({ useAvailableFrameShapes: jest.fn() }));
jest.mock("@/hooks/useBrands", () => ({ useBrands: jest.fn() }));

const mockedUseRouter = useRouter as jest.Mock;
const mockedUseSearchParams = useSearchParams as jest.Mock;
const mockedUseProducts = useProducts as jest.Mock;
const mockedUseCategories = useCategories as jest.Mock;
const mockedUseAvailableFrameShapes = useAvailableFrameShapes as jest.Mock;
const mockedUseBrands = useBrands as jest.Mock;

const sampleProduct: Product = {
  id: "p1",
  sku: "SKU-1",
  name: "Aviator Classic",
  slug: "aviator-classic",
  description: null,
  faceFitNote: null,
  faceShapes: [],
  frameShape: "AVIATOR",
  genderTarget: "UNISEX",
  material: "Metal",
  basePrice: 99.99,
  status: "PUBLISHED",
  brand: { id: "b1", name: "RayShade", logoUrl: null },
  category: { id: "cat-1", name: "Sunglasses", slug: "sunglasses" },
  variants: [],
  images: [],
};

function setSearchParams(params: Record<string, string> = {}) {
  const searchParams = new URLSearchParams(params);
  mockedUseSearchParams.mockReturnValue(searchParams);
}

describe("ProductListPage", () => {
  const push = jest.fn();

  beforeEach(() => {
    mockedUseRouter.mockReturnValue({ push });
    mockedUseCategories.mockReturnValue({
      categories: [{ id: "cat-1", name: "Sunglasses", slug: "sunglasses" }],
      isLoading: false,
      error: null,
    });
    mockedUseAvailableFrameShapes.mockReturnValue({ frameShapes: ["AVIATOR"] });
    mockedUseBrands.mockReturnValue({
      brands: [{ id: "brand-1", name: "RayShade", logoUrl: null }],
      isLoading: false,
      error: null,
    });
    setSearchParams();
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("shows a loading indicator while products are being fetched", () => {
    mockedUseProducts.mockReturnValue({ products: [], isLoading: true, error: null });

    render(<ProductListPage />);

    expect(screen.getByRole("status")).toHaveTextContent(/đang tải/i);
  });

  it("shows an error message when the fetch fails", () => {
    mockedUseProducts.mockReturnValue({
      products: [],
      isLoading: false,
      error: "product-service is unreachable",
    });

    render(<ProductListPage />);

    expect(screen.getByRole("alert")).toHaveTextContent("product-service is unreachable");
  });

  it("shows an empty-state message when there are no products", () => {
    mockedUseProducts.mockReturnValue({ products: [], isLoading: false, error: null });

    render(<ProductListPage />);

    expect(screen.getByText(/không tìm thấy sản phẩm/i)).toBeInTheDocument();
  });

  it("renders the product grid once products load", () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });

    render(<ProductListPage />);

    expect(screen.getByText("Aviator Classic")).toBeInTheDocument();
  });

  it("pushes the categoryId filter onto the URL when selected in the filter panel", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    const user = userEvent.setup();

    render(<ProductListPage />);

    await user.click(screen.getByRole("button", { name: /^filter$/i }));
    await user.selectOptions(screen.getByLabelText("Danh mục"), "cat-1");
    expect(push).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Xong" }));

    expect(push).toHaveBeenCalledWith("/?categoryId=cat-1");
  });

  it("pushes minPrice/maxPrice onto the URL when a price range is selected", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    const user = userEvent.setup();

    render(<ProductListPage />);

    await user.click(screen.getByRole("button", { name: /^filter$/i }));
    await user.selectOptions(screen.getByLabelText("Giá tiền"), "0");
    expect(push).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Xong" }));

    expect(push).toHaveBeenCalledWith("/?maxPrice=1500000");
  });

  it("pushes the brandIds filter onto the URL when a brand is checked in the filter panel", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    const user = userEvent.setup();

    render(<ProductListPage />);

    await user.click(screen.getByRole("button", { name: /^filter$/i }));
    await user.click(screen.getByRole("checkbox", { name: "RayShade" }));
    expect(push).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Xong" }));

    expect(push).toHaveBeenCalledWith("/?brandIds=brand-1");
  });

  it("pushes a debounced search filter to the URL after the user stops typing", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    jest.useFakeTimers();
    const user = userEvent.setup({ delay: null });

    render(<ProductListPage />);

    await user.type(screen.getByRole("searchbox", { name: /tìm sản phẩm/i }), "aviator");

    act(() => {
      jest.advanceTimersByTime(300);
    });

    expect(push).toHaveBeenCalledWith("/?search=aviator");

    jest.useRealTimers();
  });

  it("cancels a pending debounced search push if the input changes again before it fires", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    jest.useFakeTimers();
    const user = userEvent.setup({ delay: null });

    render(<ProductListPage />);

    const input = screen.getByRole("searchbox", { name: /tìm sản phẩm/i });
    await user.type(input, "avi");

    act(() => {
      jest.advanceTimersByTime(200);
    });
    expect(push).not.toHaveBeenCalled();

    await user.type(input, "ator");

    act(() => {
      jest.advanceTimersByTime(200);
    });
    expect(push).not.toHaveBeenCalled();

    act(() => {
      jest.advanceTimersByTime(100);
    });

    expect(push).toHaveBeenCalledTimes(1);
    expect(push).toHaveBeenCalledWith("/?search=aviator");

    jest.useRealTimers();
  });

  it("applies a pending debounced search on top of a filter pill clicked in the meantime, not the stale filters from when typing started", async () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });
    jest.useFakeTimers();
    const user = userEvent.setup({ delay: null });

    const { rerender } = render(<ProductListPage />);

    await user.type(screen.getByRole("searchbox", { name: /tìm sản phẩm/i }), "avi");

    // Before the search debounce fires, the user selects a category. In the real app this
    // pushes a new URL and next/navigation's useSearchParams() re-renders the page with it —
    // simulate that here by updating the mocked search params and re-rendering.
    await user.click(screen.getByRole("button", { name: /^filter$/i }));
    await user.selectOptions(screen.getByLabelText("Danh mục"), "cat-1");
    await user.click(screen.getByRole("button", { name: "Xong" }));
    expect(push).toHaveBeenCalledWith("/?categoryId=cat-1");
    setSearchParams({ categoryId: "cat-1" });
    rerender(<ProductListPage />);

    act(() => {
      jest.advanceTimersByTime(300);
    });

    // The debounced search push must be layered on top of the category filter that was applied
    // in between, not reconstructed from the stale (pre-click) URL params.
    expect(push).toHaveBeenLastCalledWith(
      expect.stringMatching(/^\/\?(categoryId=cat-1&search=avi|search=avi&categoryId=cat-1)$/),
    );

    jest.useRealTimers();
  });

  it("asks for 8 products per page by default and for the `limit` URL value when it is allowed", () => {
    mockedUseProducts.mockReturnValue({ products: [sampleProduct], isLoading: false, error: null });

    const { unmount } = render(<ProductListPage />);
    expect(mockedUseProducts).toHaveBeenLastCalledWith(expect.objectContaining({ limit: 8 }));
    unmount();

    setSearchParams({ limit: "24" });
    render(<ProductListPage />);
    expect(mockedUseProducts).toHaveBeenLastCalledWith(expect.objectContaining({ limit: 24 }));
  });

  it("pushes the chosen page size to the URL, keeps the filters and goes back to page 1", async () => {
    setSearchParams({ frameShape: "AVIATOR", page: "3" });
    mockedUseProducts.mockReturnValue({
      products: [sampleProduct],
      meta: { page: 3, limit: 8, total: 60, totalPages: 8 },
      isLoading: false,
      error: null,
    });
    const user = userEvent.setup();

    render(<ProductListPage />);
    await user.selectOptions(screen.getByLabelText("Số sản phẩm mỗi trang"), "24");

    expect(push).toHaveBeenCalledWith("/?frameShape=AVIATOR&limit=24");
  });
});

describe("parsePageSize", () => {
  it("keeps an allowed size and falls back to 8 for anything else", () => {
    expect(parsePageSize("24")).toBe(24);
    expect(parsePageSize(null)).toBe(8);
    expect(parsePageSize("7")).toBe(8);
    expect(parsePageSize("abc")).toBe(8);
  });
});
