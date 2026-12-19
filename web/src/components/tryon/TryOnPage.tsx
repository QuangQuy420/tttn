"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { AddToCartModal } from "@/components/cart/AddToCartModal";
import { ErrorState } from "@/components/common/ErrorState";
import { ImageWithFallback } from "@/components/common/ImageWithFallback";
import { LoadingState } from "@/components/common/LoadingState";
import { useDebugFlag } from "@/hooks/useDebugFlag";
import { useFaceTracking } from "@/hooks/useFaceTracking";
import { useForYouRecommendations } from "@/hooks/useForYouRecommendations";
import { useProductBySlug } from "@/hooks/useProduct";
import { useProducts } from "@/hooks/useProducts";
import { useTrackTryOn } from "@/hooks/useTrackTryOn";
import { pickTryOnImage } from "@/lib/productImages";
import { DEFAULT_FILTER_PARAMS } from "@/lib/vto/oneEuro";
import type { OneEuroParams, SmoothingMode } from "@/lib/vto/oneEuro";
import { widthFactorFor } from "@/lib/vto/pose";
import { SwatchCaption } from "@/components/products/SwatchCaption";
import { useFrameImage } from "@/hooks/useFrameImage";
import { resolveTryOnOverlay } from "@/lib/vto/tryOnOverlay";

interface TryOnPageProps {
  // Omitted for the camera-first landing state (nav's "Thử Kính" tab, no product chosen yet) —
  // present when arriving from a specific product's "Thử kính AR" button.
  slug?: string;
}

// Vietnamese hint shown for each non-"tracking" status, mirroring
// face_shape_service.py's MultipleFacesDetectedError wording style (AC5).
const STATUS_HINTS: Partial<Record<string, string>> = {
  "requesting-camera": "Đang yêu cầu quyền truy cập camera...",
  "loading-model": "Đang tải mô hình nhận diện khuôn mặt...",
  "no-face": "Không phát hiện khuôn mặt nào. Vui lòng nhìn thẳng vào camera.",
  "multiple-faces": "Phát hiện nhiều hơn 1 khuôn mặt. Vui lòng chỉ để 1 người trong khung hình.",
  "turned-away": "Vui lòng quay mặt thẳng vào camera.",
};

// How many other products to offer in the switcher/picker strip.
const SWITCHER_LIMIT = 8;

// Benchmark length offered by the debug panel (?debug=1).
const BENCHMARK_SECONDS = 10;

const SMOOTHING_OPTIONS: { value: SmoothingMode; label: string }[] = [
  { value: "raw", label: "Raw" },
  { value: "ema", label: "EMA" },
  { value: "oneEuro", label: "One Euro" },
];

// Benchmark only while the render loop is running (otherwise it would never finish).
const BENCHMARK_READY_STATUSES = new Set<string>(["tracking", "turned-away", "no-face"]);

// Debug-panel number input → a finite number (> 0 for minCutoff, since 0 freezes the filter;
// ≥ 0 for beta), or null to keep the previous value.
function parseFilterParam(key: "minCutoff" | "beta", value: string): number | null {
  if (value.trim() === "") return null;
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return null;
  if (key === "minCutoff" ? parsed <= 0 : parsed < 0) return null;
  return parsed;
}

// Thin page component: only wires the product fetch + camera/canvas elements together. All
// MediaPipe/canvas frame-processing logic lives in useFaceTracking (coder.md §4).
export function TryOnPage({ slug }: TryOnPageProps) {
  // `activeSlug` starts at whatever product the user arrived with (null when landing on the
  // tab directly, with no product chosen yet). Picking a frame from the strip below only
  // updates this local state — it never navigates, so the <video>/<canvas> below (and the
  // camera stream/face-tracking session useFaceTracking owns) stay mounted and keep running
  // across a pick/switch instead of re-requesting camera permission each time.
  const [activeSlug, setActiveSlug] = useState<string | null>(slug ?? null);
  const { product, isLoading, error } = useProductBySlug(activeSlug);
  // The strip shows the AI picks of the logged-in user (one extra, since the frame on screen is
  // left out); the newest products stand in when logged out or when the request fails.
  const forYou = useForYouRecommendations(SWITCHER_LIMIT + 1);
  const { products: newestProducts } = useProducts({ limit: SWITCHER_LIMIT });
  const [selectedColor, setSelectedColor] = useState<string | null>(null);
  const [isAddToCartOpen, setIsAddToCartOpen] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const overlay = product ? resolveTryOnOverlay(product, selectedColor) : null;
  const frameImage = useFrameImage(overlay);

  // `?debug=1` shows the FPS/latency/yaw panel, the smoothing controls and the benchmark button.
  const debug = useDebugFlag();
  const [smoothing, setSmoothing] = useState<SmoothingMode>("oneEuro");
  const [filterParams, setFilterParams] = useState<OneEuroParams>(DEFAULT_FILTER_PARAMS);

  // Once the camera view has rendered once, it must never be replaced by a full-page
  // loading/error state again — that would unmount the <video>/<canvas> the running camera
  // stream is attached to, orphaning it (the freshly re-mounted <video> has no srcObject, so it
  // just shows solid black). This bit latches permanently true the first time `cameraReady`
  // clears, so a *later* switch's loading/error never re-triggers it, even though `product`
  // briefly reads null while that switch's fetch is in flight, same as it did before anything
  // ever loaded. Setting state during render like this (guarded so it only fires on the render
  // where the condition first flips) is React's documented pattern for state that needs to
  // remember "has this ever been true" — a ref can't be read/written during render
  // (react-hooks/refs), and syncing it from a useEffect instead re-triggers
  // react-hooks/set-state-in-effect. See https://react.dev/learn/you-might-not-need-an-effect.
  const cameraReady = activeSlug === null || Boolean(product);
  const [hasShownCamera, setHasShownCamera] = useState(cameraReady);
  if (cameraReady && !hasShownCamera) {
    setHasShownCamera(true);
  }

  const { status, errorMessage, stats, isBenchmarking, startBenchmark } = useFaceTracking({
    videoRef,
    canvasRef,
    overlayImageUrl: frameImage,
    anchors: overlay?.anchors,
    // Camera-first (Q: "Thử Kính" nav tab): the camera starts right away even with no frame
    // picked yet — useFaceTracking already no-ops the draw step whenever overlayImageUrl is
    // null, so this just shows a plain live tracking preview until a frame is chosen. It waits
    // for `hasShownCamera`, i.e. until the <video> below is mounted (the loading / error states
    // above replace it) — otherwise the stream would start with nothing to attach to (AC62).
    enabled: hasShownCamera,
    smoothing,
    filterParams,
    widthFactor: widthFactorFor(product?.frameWidthMm),
    debug,
  });

  function updateFilterParam(key: "minCutoff" | "beta", value: string) {
    const parsed = parseFilterParam(key, value);
    if (parsed === null) return;
    setFilterParams((prev) => ({ ...prev, [key]: parsed }));
  }
  // Plan 05 (AC6): one TRY_ON once the face has been tracked for 3 s in total with this frame.
  useTrackTryOn(product?.id ?? null, status === "tracking");

  if (!hasShownCamera) {
    // Only a chosen product (activeSlug set, e.g. arrived via a product's "Thử kính AR"
    // button) can fail to load — landing on the tab with no product picked at all is not an
    // error state, so it's excluded here rather than blocking the whole camera-first page.
    if (activeSlug && isLoading && !product) return <LoadingState label="Đang tải sản phẩm..." />;
    if (activeSlug && error && !product) return <ErrorState message={error} />;
  }

  // A switch that fails after the camera is already showing shouldn't blank the page (see
  // above) — surface it as a small inline notice next to the switcher instead, keeping
  // whichever frame was showing before the failed switch.
  const switchError = hasShownCamera && activeSlug && error && !product ? error : null;

  const hint = status === "camera-denied" || status === "unsupported" || status === "error"
    ? errorMessage
    : STATUS_HINTS[status];

  const isPersonalized = forYou.items.length > 0;
  const otherProducts = isPersonalized ? forYou.items : forYou.isLoading ? [] : newestProducts;
  const switchableProducts = otherProducts
    .filter((item) => item.slug !== activeSlug)
    .slice(0, SWITCHER_LIMIT);

  return (
    <section aria-labelledby="try-on-heading" className="face-analysis">
      {product && (
        <Link href={`/products/${product.slug}`} className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          Về trang sản phẩm
        </Link>
      )}

      <p className="face-analysis__eyebrow">Thử kính AR</p>
      <h1 id="try-on-heading" className="face-analysis__title">
        {product ? `Thử kính ${product.name}` : "Thử kính AR"}
      </h1>
      <p className="face-analysis__subtitle">
        {product
          ? "Cho phép camera để xem gọng kính này theo dõi khuôn mặt của bạn trực tiếp trên trình duyệt — không có hình ảnh hay video nào được gửi lên máy chủ."
          : "Cho phép camera, sau đó chọn 1 gọng kính bên dưới để xem gọng kính đó theo dõi khuôn mặt của bạn trực tiếp trên trình duyệt — không có hình ảnh hay video nào được gửi lên máy chủ."}
      </p>

      <div className="face-analysis__card">
        <div className="try-on__video-frame">
          <video ref={videoRef} className="try-on__video" playsInline muted aria-hidden="true" />
          <canvas ref={canvasRef} className="try-on__canvas" aria-hidden="true" />
          {debug && (
            <div className="try-on__debug">
              <p>FPS: {stats ? stats.fps : "-"}</p>
              <p>
                Latency p50/p95: {stats ? `${stats.latencyP50.toFixed(1)} / ${stats.latencyP95.toFixed(1)} ms` : "-"}
              </p>
              <p>Delegate: {stats?.delegate ?? "-"}</p>
              <p>Yaw: {stats ? `${stats.yawDeg.toFixed(1)}°` : "-"}</p>
              <label>
                Bộ lọc{" "}
                <select
                  value={smoothing}
                  onChange={(event) => setSmoothing(event.target.value as SmoothingMode)}
                >
                  {SMOOTHING_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                minCutoff{" "}
                <input
                  type="number"
                  min={0}
                  step={0.1}
                  defaultValue={filterParams.minCutoff}
                  onChange={(event) => updateFilterParam("minCutoff", event.target.value)}
                />
              </label>
              <label>
                beta{" "}
                <input
                  type="number"
                  min={0}
                  step={0.001}
                  defaultValue={filterParams.beta}
                  onChange={(event) => updateFilterParam("beta", event.target.value)}
                />
              </label>
              <button
                type="button"
                onClick={() => startBenchmark(BENCHMARK_SECONDS)}
                disabled={isBenchmarking || !BENCHMARK_READY_STATUSES.has(status)}
              >
                {isBenchmarking ? "Đang ghi..." : `Ghi benchmark ${BENCHMARK_SECONDS} giây`}
              </button>
            </div>
          )}
        </div>
        {hint && (
          <p role="status" className="try-on__hint">
            {hint}
          </p>
        )}
        {overlay?.note && <p className="try-on__hint">{overlay.note}</p>}
        {overlay && overlay.colors.length > 1 && (
          <ul className="product-detail__swatches try-on__colors" aria-label="Màu gọng">
            {overlay.colors.map(({ color, hex }, index) => {
              const isSelected = selectedColor ? color === selectedColor : index === 0;
              return (
                <li key={color} className="swatch-item">
                  <button
                    type="button"
                    className={`swatch swatch--selectable${isSelected ? " swatch--selected" : ""}`}
                    style={{ backgroundColor: hex }}
                    aria-pressed={isSelected}
                    aria-label={color}
                    title={color}
                    onClick={() => setSelectedColor(color)}
                  />
                </li>
              );
            })}
          </ul>
        )}
        {overlay && overlay.colors.length > 1 && (
          <SwatchCaption selectedColor={selectedColor ?? overlay.colors[0].color} />
        )}
        {product && (
          <div className="product-detail__actions try-on__actions">
            <button
              type="button"
              className="btn btn--outline"
              onClick={() => setIsAddToCartOpen(true)}
              aria-label="Thêm vào giỏ hàng"
            >
              Thêm vào giỏ hàng
            </button>
          </div>
        )}
      </div>

      {product && isAddToCartOpen && (
        <AddToCartModal product={product} onClose={() => setIsAddToCartOpen(false)} />
      )}

      {switchableProducts.length > 0 && (
        <div className="face-analysis__card">
          <p className="face-analysis__section-label">
            {isPersonalized
              ? "Gợi ý dành cho bạn"
              : product
                ? "Thử sản phẩm khác"
                : "Chọn 1 gọng kính để thử"}
          </p>
          {switchError && (
            <p role="status" className="try-on__hint">
              {switchError}
            </p>
          )}
          <div className="try-on__switcher">
            {switchableProducts.map((item) => {
              const itemThumbnail = pickTryOnImage(item);
              return (
                <button
                  key={item.id}
                  type="button"
                  className="try-on__switcher-item"
                  onClick={() => {
                    setActiveSlug(item.slug);
                    setSelectedColor(null);
                  }}
                  aria-label={`Thử kính ${item.name}`}
                >
                  {itemThumbnail ? (
                    <ImageWithFallback
                      src={itemThumbnail.imageUrl}
                      alt={item.name}
                      className="try-on__switcher-image"
                      placeholderClassName="try-on__switcher-image try-on__switcher-placeholder"
                    />
                  ) : (
                    <div className="try-on__switcher-image try-on__switcher-placeholder" />
                  )}
                  <span className="try-on__switcher-name">{item.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
