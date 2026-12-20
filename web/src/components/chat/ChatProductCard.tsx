import Link from "next/link";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { formatPriceVnd } from "@/lib/format/price";
import type { ChatProduct } from "@/types/chat";

interface ChatProductCardProps {
  product: ChatProduct;
  onSelect?: () => void;
}

// AC3: compact product card under an assistant reply (image, name, price) linking to the product
// detail page. Same thumbnail pick as RecommendationCard.
export function ChatProductCard({ product, onSelect }: ChatProductCardProps) {
  const thumbnail = product.images.find((image) => image.isThumbnail) ?? product.images[0];

  return (
    <Link href={`/products/${product.slug}`} className="chat-product" onClick={onSelect}>
      {thumbnail ? (
        <ImageWithFallback
          src={thumbnail.imageUrl}
          alt={product.name}
          className="chat-product__image"
          placeholderClassName="chat-product__image chat-product__image--placeholder"
        />
      ) : (
        <div className="chat-product__image chat-product__image--placeholder" />
      )}
      <span className="chat-product__body">
        <span className="chat-product__brand">{product.brand?.name}</span>
        <span className="chat-product__name">{product.name}</span>
        <span className="chat-product__price">{formatPriceVnd(product.basePrice)}</span>
      </span>
    </Link>
  );
}
