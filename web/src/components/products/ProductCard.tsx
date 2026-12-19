import Link from "next/link";
import { useState } from "react";
import { AddToCartModal } from "@/components/cart/AddToCartModal";
import { ProductCardImage } from "@/components/products/ProductCardImage";
import { RatingStars } from "@/components/reviews/RatingStars";
import { WishlistButton } from "@/components/wishlist/WishlistButton";
import { isReferenceColor } from "@/lib/format/color";
import { formatPriceVnd } from "@/lib/format/price";
import { formatFrameShapeVi } from "@/lib/labels";
import { frameColors } from "@/lib/vto/frameSpec";
import type { Product } from "@/types/product";

interface ProductCardProps {
  product: Product;
}

export function ProductCard({ product }: ProductCardProps) {
  const colors = frameColors(product).filter(({ color }) => !isReferenceColor(color));
  const [isAddToCartOpen, setIsAddToCartOpen] = useState(false);

  return (
    <div className="product-card">
      <Link href={`/products/${product.slug}`} className="product-card__link">
        <ProductCardImage product={product} />
        <div className="product-card__body">
          {colors.length > 0 && (
            <ul className="product-card__colors" aria-label="Màu có bán">
              {colors.map(({ color, hex }) => (
                <li key={color} title={color} aria-label={color} style={{ backgroundColor: hex }} />
              ))}
            </ul>
          )}
          <h3 className="product-card__name">{product.name}</h3>
          <p className="product-card__shape">{formatFrameShapeVi(product.frameShape)}</p>
          {product.reviewCount != null && product.reviewCount > 0 && (
            <p className="product-card__rating">
              <RatingStars rating={product.avgRating ?? 0} />
              <span className="product-card__rating-count">({product.reviewCount})</span>
            </p>
          )}
          <p className="product-card__price">{formatPriceVnd(product.basePrice)}</p>
        </div>
      </Link>
      <div className="product-card__actions">
        <Link
          href={`/products/${product.slug}/try-on`}
          className="btn btn--primary btn--small"
          aria-label="Thử kính AR"
        >
          Thử kính AR
        </Link>
        <button
          type="button"
          className="btn btn--outline btn--small"
          onClick={() => setIsAddToCartOpen(true)}
          aria-label="Thêm vào giỏ hàng"
        >
          Thêm vào giỏ hàng
        </button>
        <WishlistButton productId={product.id} />
      </div>

      {isAddToCartOpen && (
        <AddToCartModal product={product} onClose={() => setIsAddToCartOpen(false)} />
      )}
    </div>
  );
}
