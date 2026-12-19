// Recolours a cut-out frame photo, keeping its light and shadow. The lenses are told apart from the
// frame by their exact alpha, written by infra/seed/amazon/build_tryon_*.py.
const CLEAR_LENS_ALPHA = 15;
const TINTED_LENS_ALPHA = 168;

export interface FrameTint {
  // "#rrggbb"; null keeps the photo's own colours (tortoise templates).
  color: string | null;
  opacity: number;
  // "rgba(r, g, b, a)"; null leaves the lenses as they are.
  lensColor: string | null;
}

const luminance = (r: number, g: number, b: number) => 0.299 * r + 0.587 * g + 0.114 * b;

// Pixels in canvas ImageData order (RGBA), changed in place.
export function tintPixels(data: Uint8ClampedArray, width: number, tint: FrameTint): void {
  const height = data.length / 4 / width;
  const target = tint.color && [1, 3, 5].map((i) => parseInt(tint.color!.slice(i, i + 2), 16));
  const lens = tint.lensColor?.match(/[\d.]+/g)?.map(Number);

  let sum = 0;
  let count = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 200) continue;
    sum += luminance(data[i], data[i + 1], data[i + 2]);
    count += 1;
  }
  const mean = count ? sum / count : 0;

  for (let i = 0; i < data.length; i += 4) {
    const alpha = data[i + 3];
    if (alpha === 0) continue;
    if (alpha === CLEAR_LENS_ALPHA || alpha === TINTED_LENS_ALPHA) {
      if (!lens) continue;
      // Darker at the top, like a real gradient lens.
      const y = Math.floor(i / 4 / width) / height;
      const fade = Math.min(Math.max(1.35 - 0.7 * y, 0.75), 1.15);
      data.set([lens[0], lens[1], lens[2], Math.round(Math.min(lens[3] * fade, 1) * 255)], i);
      continue;
    }
    if (target) {
      const light = (luminance(data[i], data[i + 1], data[i + 2]) - mean) * 0.8;
      for (let c = 0; c < 3; c++) data[i + c] = target[c] + light;
    }
    data[i + 3] = alpha * tint.opacity;
  }
}

const cache = new Map<string, Promise<string>>();

// PNG data URL of the recoloured image, made once per image and tint.
export function recolorFrame(url: string, tint: FrameTint): Promise<string> {
  const key = `${url}|${tint.color}|${tint.opacity}|${tint.lensColor}`;
  const cached = cache.get(key);
  if (cached) return cached;
  const result = (async () => {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("no 2D canvas");
    ctx.drawImage(image, 0, 0);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
    tintPixels(pixels.data, canvas.width, tint);
    ctx.putImageData(pixels, 0, 0);
    return canvas.toDataURL("image/png");
  })();
  cache.set(key, result);
  result.catch(() => cache.delete(key));
  return result;
}
