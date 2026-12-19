import type { ProductImage } from "@/types/product";

// Thumbnail in the try-on switcher (the overlay itself: lib/vto/tryOnOverlay.ts): the product's
// TRY_ON PNG when it has one, else the product-level thumbnail (seed has variant-scoped
// thumbnails too, so several images may be isThumbnail), else any thumbnail, else the first image.
export function pickTryOnImage(product: { images: ProductImage[] }): ProductImage | undefined {
  const { images } = product;
  return (
    images.find((image) => image.kind === "TRY_ON") ??
    images.find((image) => image.isThumbnail && image.variantId === null) ??
    images.find((image) => image.isThumbnail) ??
    images[0]
  );
}
