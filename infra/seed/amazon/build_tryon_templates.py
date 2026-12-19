"""Làm gọng mẫu cho kính không cắt được ảnh, và đo điểm neo của mọi ảnh thử kính.

Gọng mẫu là ảnh thật đã tách nền (10 ảnh của 60 sản phẩm đầu, và vài ảnh Amazon chụp chính diện), mỗi dáng
một mẫu. Web đổi màu mẫu theo màu sản phẩm (`web/src/lib/vto/recolorFrame.ts`), nên vùng tròng được ghi
bằng đúng một mức alpha `LENS_ALPHA` để phân biệt với gọng.

Điểm neo (tỉ lệ theo kích thước ảnh): tâm hai tròng, đỉnh cầu kính, mép trái và phải của gọng.

Chạy từ ml/recommendation, sau hai script kia:
  .venv/Scripts/python.exe ../../infra/seed/amazon/build_tryon_templates.py
"""

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

FRAMES = Path(__file__).resolve().parents[3] / "web/public/products/frames"
ANCHORS = Path(__file__).resolve().parents[3] / "web/src/lib/vto/frameAnchors.json"
LENS_ALPHA, TINTED_ALPHA = 15, 168
OLD = "{}_0-removebg-preview.png"
TEMPLATES = {
    "round": "amazon/B076V8WCGZ.png",
    "round-metal": "amazon/B06WLLJSN7.png",
    "oval": OLD.format("pl6426"),
    "soft-metal": "vogue-eyewear-vo4272-aviator-main.png",
    "square": "amazon/B0C3GCB85J.png",
    "square-metal": OLD.format("mt7480"),
    "rectangle": OLD.format("pl8924"),
    "wayfarer": "amazon/B0BFJ16PFP.png",
    "cat-eye": "vogue-eyewear-vo5285-cat-eye-main.png",
    "aviator": OLD.format("pm1176"),
    "aviator-metal": "amazon/B09LV4L4P7.png",
    "rimless": "eyebuydirect-halden-semi-rimless-main.png",
    "tortoise": OLD.format("pl8733"),
    "tortoise-butterfly": OLD.format("pl8586"),
}


def lens_masks(alpha: np.ndarray) -> list[np.ndarray]:
    """Hai vùng tròng, trái rồi phải."""
    w = alpha.shape[1]
    marked = np.isin(alpha, [LENS_ALPHA, TINTED_ALPHA])
    split = marked.copy()  # kính tròng liền một miếng: cắt đôi ở giữa
    split[:, w // 2 - 1 : w // 2 + 1] = False
    for candidate in (marked, split, alpha < 8, alpha < 40, alpha < 70):
        parts, count = ndimage.label(candidate)
        if not count:
            continue
        index = np.arange(1, count + 1)
        sizes = np.bincount(parts.ravel(), minlength=count + 1)[1:]
        edge = np.concatenate([parts[0], parts[-1], parts[:, 0], parts[:, -1]])
        usable = index[(sizes > alpha.size * 0.04) & ~np.isin(index, edge)]
        best = []
        for low, high in ((0, w // 2), (w // 2, w)):
            inside = [i for i in usable if low <= np.nonzero(parts == i)[1].mean() < high]
            if inside:
                best.append(ndimage.binary_fill_holes(parts == max(inside, key=lambda i: sizes[i - 1])))
        if len(best) == 2:
            return best
    raise ValueError("không tìm thấy tròng")


def main() -> None:
    (FRAMES / "templates").mkdir(exist_ok=True)
    for name, source in TEMPLATES.items():
        pixels = np.asarray(Image.open(FRAMES / source).convert("RGBA")).copy()
        left, right = lens_masks(pixels[..., 3])
        lenses = left | right
        if (pixels[lenses][:, 3] == TINTED_ALPHA).mean() > 0.5:
            # Mẫu từ kính râm: điểm ảnh sát tròng còn lẫn màu tròng, giữ lại đúng phần của gọng.
            near = ndimage.binary_dilation(lenses, iterations=5) & ~lenses
            frame_part = np.clip((pixels[..., 3].astype(float) - TINTED_ALPHA - 2) / (253 - TINTED_ALPHA), 0, 1) * 255
            pixels[near, 3] = frame_part[near]
            lenses |= near & (frame_part < 40)
        pixels[lenses] = (255, 255, 255, LENS_ALPHA)
        image = Image.fromarray(pixels)
        if image.width == 707:  # bỏ lề trống hai bên cho gọng rộng đúng bằng ảnh
            image = image.crop((39, 0, 668, 353))
        image.save(FRAMES / "templates" / f"{name}.png", optimize=True)

    anchors = {}
    for path in sorted(FRAMES.rglob("*.png")):
        alpha = np.asarray(Image.open(path).convert("RGBA"))[..., 3]
        h, w = alpha.shape
        centres = [ndimage.center_of_mass(mask) for mask in lens_masks(alpha)]
        columns = np.nonzero((alpha > 100).any(0))[0]
        bridge = int(np.argmax(alpha[:, w // 2] > 100))
        anchors[path.relative_to(FRAMES).as_posix()] = {
            "left": [round(float(centres[0][1]) / w, 4), round(float(centres[0][0]) / h, 4)],
            "right": [round(float(centres[1][1]) / w, 4), round(float(centres[1][0]) / h, 4)],
            "bridgeY": round(bridge / h, 4),
            "outer": [round(columns[0] / w, 4), round((columns[-1] + 1) / w, 4)],
        }
    ANCHORS.write_text("{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in anchors.items()) + "\n}\n", encoding="utf-8")
    print(len(anchors), {k: v for k, v in list(anchors.items())[-3:]})


if __name__ == "__main__":
    main()
