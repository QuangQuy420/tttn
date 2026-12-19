"use client";

import { useEffect, useState } from "react";
import { recolorFrame } from "@/lib/vto/recolorFrame";
import type { TryOnOverlay } from "@/lib/vto/tryOnOverlay";

// URL of the overlay image to draw. A recoloured one takes a moment to make; until then (or when
// it fails) this is null and nothing is drawn.
export function useFrameImage(overlay: TryOnOverlay | null): string | null {
  const [recolored, setRecolored] = useState<{ key: string; url: string } | null>(null);
  const tint = overlay?.tint ?? null;
  const key = overlay && tint ? JSON.stringify([overlay.url, tint]) : null;

  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    const [url, tint] = JSON.parse(key);
    recolorFrame(url, tint).then(
      (result) => !cancelled && setRecolored({ key, url: result }),
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [key]);

  if (!key) return overlay?.url ?? null;
  return recolored?.key === key ? recolored.url : null;
}
