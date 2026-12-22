import { fireEvent, render, screen } from "@testing-library/react";
import type { Product } from "@/types/product";
import { ProductGrid } from "./ProductGrid";

// ProductCard's ❤ button reads the shared wishlist store (useRouter + wishlist API).
jest.mock("@/hooks/useWishlist", () => ({
  useWishlist: () => ({ isLiked: () => false, toggle: jest.fn() }),
}));

function buildProduct(overrides: Partial<Product> = {}): Product {
  return {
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
    category: { id: "c1", name: "Sunglasses", slug: "sunglasses" },
    variants: [],
    images: [{ id: "img1", imageUrl: "/img.jpg", isThumbnail: true, sortOrder: 0, variantId: null, kind: "GALLERY" }],
    ...overrides,
  };
}

describe("ProductGrid", () => {
  it("renders a card for each product", () => {
    render(<ProductGrid products={[buildProduct(), buildProduct({ id: "p2", name: "Wayfarer Pro" })]} />);

    expect(screen.getByText("Aviator Classic")).toBeInTheDocument();
    expect(screen.getByText("Wayfarer Pro")).toBeInTheDocument();
  });

  it("shows an empty-state message when there are no products", () => {
    render(<ProductGrid products={[]} />);

    expect(screen.getByText(/không tìm thấy sản phẩm/i)).toBeInTheDocument();
  });

  it("falls back to the placeholder box instead of a broken image icon", () => {
    render(<ProductGrid products={[buildProduct()]} />);

    fireEvent.error(screen.getByRole("img", { name: "Aviator Classic" }));

    expect(screen.getByRole("img", { name: "Aviator Classic" }).tagName).toBe("DIV");
  });
});
