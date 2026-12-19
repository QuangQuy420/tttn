import type { FrameShape } from "@/types/product";
import { DEFAULT_FRAME_COLOR, frameColors, resolveFrameSpec } from "./frameSpec";

function source(overrides = {}) {
  return { name: "Frame", frameShape: "ROUND" as FrameShape, ...overrides };
}

describe("resolveFrameSpec", () => {
  it("uses the variant colour, material and category", () => {
    const spec = resolveFrameSpec(
      source({
        materialType: "METAL",
        variants: [
          { color: "Theo hình ảnh", colorHex: null },
          { color: "Vàng", colorHex: "#C0A060" },
        ],
        category: { slug: "sunglasses" },
      }),
    );
    expect(spec).toMatchObject({ color: "#C0A060", isMetal: true, isSunglasses: true });
  });

  it("falls back to a dark colour when no variant has a usable colour", () => {
    const variants = [{ color: "Theo hình ảnh", colorHex: null }];
    expect(resolveFrameSpec(source({ variants })).color).toBe(DEFAULT_FRAME_COLOR);
  });

  it("uses the selected colour, by hex or by known name", () => {
    const variants = [
      { color: "Đỏ", colorHex: "#E53935" },
      { color: "Xanh navy", colorHex: null },
    ];
    expect(resolveFrameSpec(source({ variants })).color).toBe("#E53935");
    expect(resolveFrameSpec(source({ variants }), "Xanh navy").color).toBe("#1F2A44");
  });

  it("reads sunglasses from the name only when the category is missing", () => {
    const name = "X Sunglasses";
    expect(resolveFrameSpec(source({ name })).isSunglasses).toBe(true);
    expect(resolveFrameSpec(source({ name, category: { slug: "optical-frames" } })).isSunglasses).toBe(false);
  });

  it.each([
    ["Đồi mồi", "X", "tortoise"],
    ["Nâu ánh kim", "X", "solid"],
    ["Vân gỗ", "X", "grain"],
    ["Đen", "X", "solid"],
    ["Đen", "X Pink Havana", "tortoise"],
    ["Đen", "X Brown Lens", "solid"],
  ])("colour %s of product %s is %s", (color, name, texture) => {
    const variants = [{ color, colorHex: "#7B4A2A" }];
    expect(resolveFrameSpec(source({ name, variants })).texture).toBe(texture);
  });

  it("ignores the product name when several colours can be picked", () => {
    const variants = [
      { color: "Đen", colorHex: "#1A1A1A" },
      { color: "Đồi mồi", colorHex: "#7B4A2A" },
    ];
    const product = source({ name: "X Havana", variants });
    expect(resolveFrameSpec(product, "Đen").texture).toBe("solid");
    expect(resolveFrameSpec(product, "Đồi mồi").texture).toBe("tortoise");
  });

  it("reads the lens tint from the variant name and keeps the eyes visible", () => {
    const lens = (color: string) =>
      resolveFrameSpec(
        source({ category: { slug: "sunglasses" }, variants: [{ color, colorHex: "#E8E8E8" }] }),
      ).lensColor;
    expect(lens("Vàng · tròng nâu (tham khảo)")).toBe(lens("Đen · tròng nâu"));
    expect(lens("Đen · tròng xanh G15")).not.toBe(lens("Đen · tròng nâu"));
    expect(lens("Đen")).toBe(lens("Đen · tròng xám"));
    expect(Number(/([\d.]+)\)$/.exec(lens("Đen"))![1])).toBeLessThan(0.7);
  });

  it("makes clear frames see-through", () => {
    const variants = [{ color: "Trong suốt", colorHex: "#E8E8E8" }];
    expect(resolveFrameSpec(source({ variants })).opacity).toBeLessThan(0.6);
  });
});

it("lists the real colour before the reference ones", () => {
  const variants = ["Bạc (tham khảo)", "Vàng"].map((color) => ({ color, colorHex: "#C9A646" }));
  expect(frameColors(source({ variants })).map((c) => c.color)).toEqual(["Vàng", "Bạc (tham khảo)"]);
});
