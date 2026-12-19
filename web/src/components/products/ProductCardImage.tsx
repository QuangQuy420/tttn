import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { pickTryOnImage } from "@/lib/productImages";
import type { ProductImage } from "@/types/product";

// Every card shows its frame the same way: facing front and the same width whenever the product has
// a cut-out, on one light background. Other photos keep their angle; their white background is
// blended into the tile.
export function ProductCardImage({ product }: { product: { name: string; images: ProductImage[] } }) {
  const image = pickTryOnImage(product);
  const isCutOut = image?.kind === "TRY_ON";
  return (
    <div className="product-card__media">
      {image ? (
        <ImageWithFallback
          src={image.imageUrl}
          alt={product.name}
          className={`product-card__image${isCutOut ? " product-card__image--cut-out" : ""}`}
          placeholderClassName="product-card__image"
        />
      ) : (
        <div className="product-card__image" />
      )}
    </div>
  );
}
