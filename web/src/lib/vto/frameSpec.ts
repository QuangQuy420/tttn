import type { FrameShape, MaterialType } from "@/types/product";
import { getColorSwatch, realColorsFirst } from "@/lib/format/color";

// What a product's frame looks like, read from its attributes: used to pick and recolour a frame
// template (tryOnOverlay.ts) for products whose photo could not be cut out.

export const DEFAULT_FRAME_COLOR = "#1f1f22";

export type FrameTexture = "solid" | "tortoise" | "grain";

export interface FrameSpec {
  shape: FrameShape;
  color: string;
  texture: FrameTexture;
  // Below 1 the skin shows through (clear frames).
  opacity: number;
  // CSS colour of the lenses.
  lensColor: string;
  isMetal: boolean;
  isSunglasses: boolean;
}

// Structural subset shared by Product and RecommendedProduct (the latter has no variants,
// material or category, so those fall back to defaults).
export interface FrameSource {
  name: string;
  frameShape: FrameShape;
  materialType?: MaterialType | null;
  variants?: { color: string; colorHex: string | null }[];
  category?: { slug: string };
}

const HEX_COLOR = /^#[0-9a-f]{6}$/i;

const TORTOISE = /đồi mồi|tortoise|havana|leopard/i;
const GRAIN = /vân gỗ|mật ong|hổ phách|wood|honey|amber|bamboo/i;

// From the colour name; the product name also counts when there is no other colour to pick.
function textureFor(colorName: string, productName: string): FrameTexture {
  if (TORTOISE.test(colorName)) return "tortoise";
  if (GRAIN.test(colorName)) return "grain";
  if (TORTOISE.test(productName)) return "tortoise";
  return GRAIN.test(productName) ? "grain" : "solid";
}

// Stand-ins when the texture is known from the name but the colour is not.
const TEXTURE_COLOR: Record<FrameTexture, string> = {
  solid: DEFAULT_FRAME_COLOR,
  tortoise: "#7B4A2A",
  grain: "#C98A3C",
};

const CLEAR_LENS = "rgba(214, 230, 245, 0.06)";
const DEFAULT_LENS = "rgba(36, 38, 44, 0.64)";

// Sunglasses variants name their lens tint after the frame colour: "Đen · tròng nâu".
const LENS_COLORS: Record<string, string> = {
  "xám": DEFAULT_LENS,
  "nâu": "rgba(84, 52, 30, 0.62)",
  "xanh g15": "rgba(44, 62, 48, 0.64)",
  "xanh lá": "rgba(46, 128, 92, 0.58)",
  "xanh dương": "rgba(42, 112, 184, 0.56)",
  "hồng": "rgba(222, 130, 146, 0.48)",
  "tím": "rgba(134, 88, 190, 0.53)",
  "cam": "rgba(222, 108, 38, 0.54)",
  "vàng": "rgba(222, 168, 52, 0.50)",
  "trong": CLEAR_LENS,
};

function lensColorFor(colorName: string): string {
  const tint = /tròng ([^(]+)/i.exec(colorName)?.[1].trim().toLowerCase();
  return (tint && LENS_COLORS[tint]) || DEFAULT_LENS;
}

const isClearFrame = (colorName: string) => /^trong suốt/i.test(colorName);

export interface FrameColor {
  color: string;
  hex: string;
}

// The product's distinct variant colours that can be drawn: a valid colorHex, else a known colour
// name. Placeholder names such as "Theo hình ảnh" have no colour and are left out.
export function frameColors(source: FrameSource): FrameColor[] {
  const colors = new Map<string, string>();
  for (const { color, colorHex } of source.variants ?? []) {
    if (colors.has(color)) continue;
    if (colorHex && HEX_COLOR.test(colorHex)) {
      colors.set(color, colorHex);
      continue;
    }
    const swatch = getColorSwatch(color);
    if (swatch.isKnown) colors.set(color, swatch.hex);
  }
  return [...colors]
    .map(([color, hex]) => ({ color, hex }))
    .sort((a, b) => realColorsFirst(a.color, b.color));
}

export function resolveFrameSpec(source: FrameSource, selectedColor?: string | null): FrameSpec {
  const colors = frameColors(source);
  const picked = colors.find((c) => c.color === selectedColor) ?? colors[0];
  const texture = textureFor(picked?.color ?? "", colors.length > 1 ? "" : source.name);
  // Aviators and rimless frames are wire frames unless the product says otherwise.
  const material =
    source.materialType ??
    (source.frameShape === "AVIATOR" || source.frameShape === "RIMLESS" ? "METAL" : "PLASTIC");
  const isSunglasses = source.category
    ? source.category.slug === "sunglasses"
    : /sunglass|kính mát/i.test(source.name);
  const colorName = picked?.color ?? "";
  return {
    shape: source.frameShape,
    color: picked?.hex ?? TEXTURE_COLOR[texture],
    texture,
    opacity: isClearFrame(colorName) ? 0.55 : 1,
    lensColor: isSunglasses ? lensColorFor(colorName) : CLEAR_LENS,
    isMetal: material === "METAL" || material === "TITANIUM",
    isSunglasses,
  };
}
