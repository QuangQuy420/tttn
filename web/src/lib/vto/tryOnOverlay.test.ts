import { existsSync } from "fs";
import { join } from "path";
import { FRAME_SHAPES } from "@/lib/labels";
import type { FrameShape, MaterialType, ProductImage } from "@/types/product";
import anchorsByFile from "./frameAnchors.json";
import { tintPixels } from "./recolorFrame";
import { resolveTryOnOverlay } from "./tryOnOverlay";

function image(imageUrl: string, kind: ProductImage["kind"] = "TRY_ON"): ProductImage {
  return { id: "img", imageUrl, isThumbnail: true, sortOrder: 0, variantId: null, kind };
}

function product(overrides = {}) {
  return { name: "Frame", frameShape: "ROUND" as FrameShape, images: [] as ProductImage[], ...overrides };
}

const CUT_OUT = "/products/frames/amazon/B0927C6CK2.png";

describe("resolveTryOnOverlay", () => {
  it("keeps the shared photos of the first products as they are", () => {
    const url = "/products/frames/pl8924_0-removebg-preview.png";
    const overlay = resolveTryOnOverlay(product({ images: [image("/a.jpg", "GALLERY"), image(url)] }));
    expect(overlay).toMatchObject({ url, tint: null, note: null, colors: [] });
    expect(overlay.anchors).not.toBeNull();
  });

  it("labels a cut-out photo and a mirrored one", () => {
    const note = (url: string) => resolveTryOnOverlay(product({ images: [image(url)] })).note;
    expect(note(CUT_OUT)).toContain("đã tách nền");
    expect(note("/products/frames/amazon/mirrored/B07KJYJKL3.png")).toContain("dựng đối xứng");
  });

  it("recolours a cut-out only for a reference colour, lenses untouched", () => {
    const variants = [
      { color: "Bạc (tham khảo)", colorHex: "#B8B8B8" },
      { color: "Vàng", colorHex: "#C9A646" },
    ];
    const gold = product({ images: [image(CUT_OUT)], variants });
    expect(resolveTryOnOverlay(gold).tint).toBeNull();
    expect(resolveTryOnOverlay(gold, "Vàng").tint).toBeNull();
    const silver = resolveTryOnOverlay(gold, "Bạc (tham khảo)");
    expect(silver.tint).toEqual({ color: "#B8B8B8", opacity: 1, lensColor: null });
    expect(silver.note).toContain("tham khảo");
  });

  it("offers the photo itself first when every listed colour is a reference one", () => {
    const variants = [{ color: "Bạc (tham khảo)", colorHex: "#B8B8B8" }];
    const overlay = resolveTryOnOverlay(product({ images: [image(CUT_OUT)], variants }));
    expect(overlay.colors).toHaveLength(2);
    expect(overlay.tint).toBeNull();
  });

  it.each(FRAME_SHAPES.flatMap((s) => (["METAL", "ACETATE"] as MaterialType[]).map((m) => [s, m] as const)))(
    "has a template with anchors for %s in %s",
    (frameShape, materialType) => {
      const overlay = resolveTryOnOverlay(product({ frameShape, materialType }));
      expect(existsSync(join(process.cwd(), "public", overlay.url))).toBe(true);
      expect(overlay.anchors).not.toBeNull();
      expect(overlay.note).toContain("Hình minh hoạ");
    },
  );

  it("says so when the product has no colour data", () => {
    const variants = [{ color: "Theo hình ảnh", colorHex: null }];
    expect(resolveTryOnOverlay(product({ variants })).note).toContain("chưa có dữ liệu màu");
  });
});

it("has a file for every anchor entry, with the lenses on either side of the middle", () => {
  for (const [file, { left, right, outer }] of Object.entries(anchorsByFile)) {
    expect(existsSync(join(process.cwd(), "public/products/frames", file))).toBe(true);
    expect([left[0] < 0.4, right[0] > 0.6, outer[0] < outer[1]]).toEqual([true, true, true]);
    expect(Math.abs(left[1] - right[1])).toBeLessThan(0.03);
  }
});

describe("tintPixels", () => {
  // One column: lens, dark frame, light frame, empty.
  const pixels = () => new Uint8ClampedArray([9, 9, 9, 15, 20, 20, 20, 255, 60, 60, 60, 255, 0, 0, 0, 0]);

  it("moves the frame to the new colour and keeps its shading", () => {
    const data = pixels();
    tintPixels(data, 1, { color: "#804020", opacity: 1, lensColor: null });
    expect([...data.slice(4, 8)]).toEqual([112, 48, 16, 255]);
    expect([...data.slice(8, 12)]).toEqual([144, 80, 48, 255]);
    expect([...data.slice(0, 4)]).toEqual([9, 9, 9, 15]);
    expect(data[15]).toBe(0);
  });

  it("tints the lens and can leave the frame alone", () => {
    const data = pixels();
    tintPixels(data, 1, { color: null, opacity: 1, lensColor: "rgba(80, 50, 30, 0.5)" });
    expect([...data.slice(0, 3)]).toEqual([80, 50, 30]);
    expect(data[3]).toBeGreaterThan(100);
    expect([...data.slice(4, 8)]).toEqual([20, 20, 20, 255]);
  });
});
