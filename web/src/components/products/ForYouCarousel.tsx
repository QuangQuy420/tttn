"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { useDebugFlag } from "@/hooks/useDebugFlag";
import type { RecommendedProduct } from "@/types/recommendation";
import { RecommendationCard } from "./RecommendationCard";

interface ForYouCarouselProps {
  products: RecommendedProduct[];
  // The section title, shown on the left of the header row (arrow buttons sit on the right).
  heading: ReactNode;
}

// Cards visible at once on a wide screen (see .for-you__track in globals.css). With this many
// products or fewer everything fits, so the arrow buttons are not rendered.
const CARDS_PER_VIEW = 4;

// Home "Dành cho bạn": one horizontal row of RecommendationCards (CSS scroll-snap, no library,
// no auto-play). The arrows scroll by one full view; each is disabled at its end of the track.
export function ForYouCarousel({ products, heading }: ForYouCarouselProps) {
  // `?debug=1` shows the Preference/FaceFit score bars on each card (same as RecommendationGrid).
  const showScores = useDebugFlag();
  const trackRef = useRef<HTMLDivElement>(null);
  const [canScrollPrev, setCanScrollPrev] = useState(false);
  const [canScrollNext, setCanScrollNext] = useState(true);
  const hasArrows = products.length > CARDS_PER_VIEW;

  useEffect(() => {
    const track = trackRef.current;
    if (!track || !hasArrows) return;

    function updateScrollState() {
      if (!track) return;
      setCanScrollPrev(track.scrollLeft > 0);
      setCanScrollNext(track.scrollLeft + track.clientWidth < track.scrollWidth - 1);
    }

    track.addEventListener("scroll", updateScrollState, { passive: true });
    // Fires once on observe (initial state) and again whenever the track's width changes.
    const resizeObserver =
      typeof ResizeObserver !== "undefined" ? new ResizeObserver(updateScrollState) : null;
    resizeObserver?.observe(track);

    return () => {
      track.removeEventListener("scroll", updateScrollState);
      resizeObserver?.disconnect();
    };
  }, [hasArrows, products.length]);

  function scrollByView(direction: -1 | 1) {
    const track = trackRef.current;
    if (!track) return;
    // No `behavior` here: it follows the track's CSS `scroll-behavior: smooth`, which the global
    // prefers-reduced-motion rule turns back to instant.
    track.scrollBy({ left: direction * track.clientWidth });
  }

  return (
    <>
      <div className="for-you__header">
        {heading}
        {hasArrows && (
          <div className="for-you__nav">
            <button
              type="button"
              className="for-you__arrow"
              aria-label="Sản phẩm trước"
              onClick={() => scrollByView(-1)}
              disabled={!canScrollPrev}
            >
              <span aria-hidden="true">‹</span>
            </button>
            <button
              type="button"
              className="for-you__arrow"
              aria-label="Sản phẩm tiếp theo"
              onClick={() => scrollByView(1)}
              disabled={!canScrollNext}
            >
              <span aria-hidden="true">›</span>
            </button>
          </div>
        )}
      </div>
      <div ref={trackRef} className="for-you__track">
        {products.map((product) => (
          <RecommendationCard
            key={product.id}
            product={product}
            showScores={showScores}
            showReasons={false}
          />
        ))}
      </div>
    </>
  );
}
