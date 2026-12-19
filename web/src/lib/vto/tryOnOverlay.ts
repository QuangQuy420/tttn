import { FRAME_SHAPE_LABELS_VI } from "@/lib/labels";
import { isReferenceColor } from "@/lib/format/color";
import type { ProductImage } from "@/types/product";
import anchorsByFile from "./frameAnchors.json";
import { frameColors, resolveFrameSpec } from "./frameSpec";
import type { FrameColor, FrameSource, FrameSpec } from "./frameSpec";
import type { FrameTint } from "./recolorFrame";

// Where the lenses and the outer edges sit in a frame image, as fractions of its size.
export interface FrameAnchors {
  left: number[];
  right: number[];
  bridgeY: number;
  outer: number[];
}

export interface TryOnOverlay {
  url: string;
  // How to recolour `url` before drawing it; null draws it as it is.
  tint: FrameTint | null;
  anchors: FrameAnchors | null;
  // Says what the picture is (real photo, half of it mirrored, or an illustration).
  note: string | null;
  // Colours the frame can switch between; empty when there is only the photo.
  colors: FrameColor[];
}

const FRAMES = "/products/frames/";
const PHOTO_COLOR = "Theo ảnh sản phẩm";

function anchorsFor(url: string): FrameAnchors | null {
  const anchors: Record<string, FrameAnchors> = anchorsByFile;
  return url.startsWith(FRAMES) ? (anchors[url.slice(FRAMES.length)] ?? null) : null;
}

// The frame photo that stands in for a product without a usable one, by shape and material.
function templateFor(spec: FrameSpec): string {
  if (spec.texture === "tortoise" && !spec.isMetal) {
    return spec.shape === "CAT_EYE" || spec.shape === "ROUND" ? "tortoise-butterfly" : "tortoise";
  }
  switch (spec.shape) {
    case "ROUND":
      return spec.isMetal ? "round-metal" : "round";
    case "OVAL":
      return spec.isMetal ? "soft-metal" : "oval";
    case "CAT_EYE":
      return spec.isMetal ? "soft-metal" : "cat-eye";
    case "AVIATOR":
      return spec.isMetal ? "aviator-metal" : "aviator";
    case "SQUARE":
      return spec.isMetal ? "square-metal" : "square";
    case "RECTANGLE":
      return spec.isMetal ? "square-metal" : "rectangle";
    case "WAYFARER":
      return spec.isMetal ? "square-metal" : "wayfarer";
    case "RIMLESS":
      return "rimless";
  }
}

function photoOverlay(url: string, product: FrameSource, selectedColor?: string | null): TryOnOverlay {
  const isAmazonCutOut = url.startsWith(`${FRAMES}amazon/`);
  const base = { url, anchors: anchorsFor(url) };
  // The first 60 products share photos between them, so their own colours can't be switched.
  if (!isAmazonCutOut) return { ...base, tint: null, note: null, colors: [] };

  let colors = frameColors(product);
  if (colors.length > 0 && isReferenceColor(colors[0].color)) {
    colors = [{ color: PHOTO_COLOR, hex: "#B8B0A2" }, ...colors];
  }
  const picked = colors.find((c) => c.color === selectedColor);
  const note = url.includes("/mirrored/")
    ? "Ảnh thật của sản phẩm, dựng đối xứng từ nửa gọng chụp rõ nhất."
    : "Ảnh thật của sản phẩm (đã tách nền).";
  if (!picked || !isReferenceColor(picked.color)) return { ...base, tint: null, note, colors };
  return {
    ...base,
    tint: { color: picked.hex, opacity: 1, lensColor: null },
    note: "Ảnh thật của sản phẩm, đã đổi sang màu tham khảo.",
    colors,
  };
}

// What to draw on the face: the product's cut-out photo, or a frame photo of the same shape
// recoloured to match. The gallery photo is never used: it has a background and an angle.
export function resolveTryOnOverlay(
  product: FrameSource & { images: ProductImage[] },
  selectedColor?: string | null,
): TryOnOverlay {
  const tryOnImage = product.images.find((image) => image.kind === "TRY_ON");
  if (tryOnImage) return photoOverlay(tryOnImage.imageUrl, product, selectedColor);

  const spec = resolveFrameSpec(product, selectedColor);
  const template = templateFor(spec);
  const url = `${FRAMES}templates/${template}.png`;
  const shape = FRAME_SHAPE_LABELS_VI[product.frameShape].replace(/^Gọng /, "");
  const colors = frameColors(product);
  // Recommendations carry no variants at all, so "no colour data" can't be claimed there.
  const unknownColor = product.variants !== undefined && colors.length === 0;
  return {
    url,
    tint: {
      color: template.startsWith("tortoise") ? null : spec.color,
      opacity: spec.opacity,
      lensColor: spec.lensColor,
    },
    anchors: anchorsFor(url),
    note:
      `Hình minh hoạ: gọng mẫu dáng ${shape} tô theo màu sản phẩm, có thể khác sản phẩm thật.` +
      (unknownColor ? " Sản phẩm chưa có dữ liệu màu nên tạm dùng màu đen." : ""),
    colors,
  };
}
