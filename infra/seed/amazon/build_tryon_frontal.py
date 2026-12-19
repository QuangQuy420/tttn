"""Thay ảnh dựng đối xứng bằng ảnh chụp thẳng thật, lấy từ các ảnh góc khác của cùng sản phẩm.

`CHOSEN`: asin -> (số thứ tự ảnh, khung cắt theo tỉ lệ ảnh hoặc None = tự tìm khối nằm thẳng). Chọn bằng mắt.
Tải bản nét nhất của ảnh đó, cắt lấy gọng rồi tách nền bằng `cut_out`; càng kính giơ lên hoặc xoè ra hai bên bị bỏ.

Chạy từ ml/recommendation, trước fix_bridges.py:
  .venv/Scripts/python.exe ../../infra/seed/amazon/build_tryon_frontal.py
"""

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

import build_tryon_cutouts as cutouts
from build_tryon_outlined import DATA, RAW, photo
from build_tryon_outlined import area as area_of
from build_tryon_templates import lens_masks

WORK = DATA / "frontal_crops"
CHOSEN = {
    "B007CKQQEU": (1, None), "B00GVA9W0W": (3, None), "B00RYNUXL2": (1, None), "B017LN3E2Y": (3, None),
    "B019IE208I": (2, (0, 0, 1, 1)), "B01C50N45K": (1, None), "B01DSR34J0": (1, None), "B074J1KZMJ": (2, None),
    "B075B1XZ8Q": (2, (0, 0, 1, 0.35)), "B07CL1P2SQ": (1, None), "B07CLTCQHV": (1, None),
    "B07JM8DVRH": (2, None), "B07N5LJC4B": (1, (0, 0.24, 1, 0.6)), "B07NXW8XFH": (1, None), "B07PZDB9WX": (1, None),
    "B07QQPRXZ9": (2, (0, 0, 1, 0.49)), "B07QR7VHH1": (0, None), "B07ZMGNWSB": (1, None), "B07ZTG7B7N": (1, None),
    "B081Q3NCP1": (3, None), "B08DXRHYMZ": (4, None), "B08HCNLJCX": (1, None), "B08KD6NL46": (4, (0.07, 0.53, 0.52, 0.75)),
    "B091Y1GXBT": (1, None), 
    "B096B2DYMR": (4, None), "B096G4SP71": (2, None), "B09FF514JS": (4, (0.1, 0.17, 0.97, 0.53)), "B09FFD2WSN": (5, (0.1, 0.17, 0.97, 0.53)), "B0BG3YJG1K": (1, (0, 0, 1, 0.42)),
    "B09GLSXXTJ": (4, None), "B09L12MW55": (3, None), "B09LLTPLS5": (5, None), "B09M6Z5K18": (4, None),
    "B09S9RTZGP": (1, (0, 0, 1, 0.5)), "B0B7DNTLPV": (3, None), "B0BGBVP6LR": (4, None),
    "B0BHQKTVCX": (1, None), "B0C1HGPXP7": (1, None), "B0C51MVP85": (1, None), "B0C676M7BP": (1, None),
}
TEMPLES_UP = {"B00RYNUXL2", "B01DSR34J0", "B07CLTCQHV", "B07NXW8XFH", "B07QR7VHH1", "B07CL1P2SQ", "B00GVA9W0W", "B017LN3E2Y", "B0924XVXYK", "B0BHQKTVCX"}


GREY_BACKGROUND = {"B07CL1P2SQ"}
# Chữ, đường kích thước hoặc mẩu càng dính vào gọng: hình chữ nhật hoặc đa giác trong ảnh cắt rộng 760.
ERASE: dict[str, list] = {
    "B09FF514JS": [(0, 18, 120, 31), (0, 286, 115, 300), (296, 215, 316, 250), (305, 216, 440, 240), (430, 222, 442, 325), (686, 215, 706, 325), (732, 0, 760, 90)],
    "B09FFD2WSN": [(0, 12, 95, 23), (0, 283, 110, 295), (732, 0, 760, 72), (302, 200, 318, 240), (305, 205, 432, 232), (426, 205, 437, 325), (702, 200, 716, 325)],
    "B09GLSXXTJ": [(341, 190, 416, 222)],
    "B0B7DNTLPV": [(349, 168, 426, 186)],
    "B0C676M7BP": [
        [(0, 0), (110, 0), (110, 20), (70, 27), (40, 32), (12, 38), (0, 40)],
        [(650, 0), (760, 0), (760, 42), (748, 38), (715, 30), (650, 20)],
    ],
    "B09S9RTZGP": [
        [(0, 0), (170, 0), (170, 40), (120, 43), (60, 48), (20, 54), (0, 56)],
        [(590, 0), (760, 0), (760, 56), (745, 54), (700, 46), (640, 41), (590, 40)],
    ],
}
# Tròng trái đo bằng mắt (càng kính hoặc màu gọng lẫn vào tròng), tròng phải là đối xứng qua `AXIS`.
LENS_POINTS: dict[str, list] = {
    "B07QQPRXZ9": [(198 + 134 * np.cos(t), 153 + 117 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)],
    "B019IE208I": [(66, 75), (90, 50), (150, 45), (250, 42), (310, 52), (333, 80), (325, 130), (310, 180), (285, 215), (240, 226), (170, 226), (110, 216), (80, 187), (65, 130)],
}
AXIS: dict[str, float] = {"B07QQPRXZ9": 380, "B019IE208I": 380}


def rim_run(line: np.ndarray) -> int:
    """Từ mép tròng tới hết viền (mép tròng có vài điểm ảnh mờ)."""
    start = np.nonzero(line[:14])[0]
    if not len(start):
        return 4
    gaps = np.nonzero(~line[start[0] :])[0]
    return int(start[0] + (gaps[0] if len(gaps) else 60))


def tidy(asin: str, image: Image.Image) -> Image.Image:
    """Bỏ bóng đổ sáng màu dưới gọng tối, và càng kính thò ra ngoài viền."""
    px = np.asarray(image).copy()
    alpha = px[..., 3]
    lenses = lens_masks(alpha)
    if len(lenses) < 2:
        return image
    lens = lenses[0] | lenses[1]
    to_lens = ndimage.distance_transform_edt(~lens)
    ys, xs = np.nonzero(lens)
    top, bottom, height = ys.min(), ys.max(), ys.max() - ys.min()
    yy, xx = np.mgrid[: alpha.shape[0], : alpha.shape[1]]
    light = px[..., :3] @ [0.299, 0.587, 0.114]
    solid = (alpha > 200) & ~lens
    tone = np.median(light[solid & (to_lens > 2) & (to_lens < 12)])
    drop = np.zeros_like(lens)
    # Vệt bóng dưới gọng: dưới đáy tròng chỉ giữ đúng bề dày viền dưới.
    for side in lenses[:2]:
        columns = np.nonzero(side.any(0))[0]
        inner = range(columns[0] + len(columns) // 6, columns[-1] - len(columns) // 6)
        low = {x: np.nonzero(side[:, x])[0].max() for x in inner}
        runs = [rim_run(solid[y:, x]) for x, y in low.items()]
        thick = np.percentile(runs, 30) * 1.2 + 3
        for x, y in low.items():
            drop[int(y + thick) :, x] = True
    if tone < 110:
        near_bottom = yy > bottom - 0.25 * height
        drop |= near_bottom & ~lens & (to_lens > 6) & (light > tone + 75)
    if asin in {"B07CL1P2SQ", "B07QR7VHH1"}:  # mẩu càng ló lên sát viền trên
        for side in lenses[:2]:
            columns = np.nonzero(side.any(0))[0]
            high = {x: np.nonzero(side[:, x])[0].min() for x in columns[len(columns) // 10 : -len(columns) // 10]}
            thick = np.percentile([rim_run(solid[:y, x][::-1]) for x, y in high.items()], 30) * 1.1 + 2
            for x, y in high.items():
                drop[: max(0, int(y - thick)), x] = True
    if asin in TEMPLES_UP:
        left, right = xs.min(), xs.max()
        beyond = np.maximum(left - xx, xx - right)
        rim = float(np.median(runs))
        limit = rim * 1.15 + 3 if asin in {"B07CL1P2SQ", "B07QR7VHH1"} else max(rim * 1.5, 14) + 4
        gap = (xx > lenses[0].nonzero()[1].max() - 25) & (xx < lenses[1].nonzero()[1].min() + 25)
        hinge = (yy > top - 0.02 * height) & (yy < top + 0.55 * height) & (beyond > 0) & (beyond < 0.16 * height)
        drop |= ~lens & ~gap & ~hinge & (to_lens > limit)
    alpha[drop] = 0
    parts, count = ndimage.label((alpha > 40))
    sizes = ndimage.sum(alpha > 40, parts, range(1, count + 1))
    alpha[(parts > 0) & (parts != 1 + int(np.argmax(sizes)))] = 0
    return Image.fromarray(px, "RGBA")


def make(asin: str) -> tuple[str, str, Image.Image | None]:
    index, box = CHOSEN[asin]
    im = photo(asin, index)
    if box:
        im = im.crop([int(v * s) for v, s in zip(box, im.size * 2)])
    small = im.copy()
    small.thumbnail((600, 600))
    found = cutouts.frontal_box(np.asarray(small).astype(int))
    k = im.width / small.width
    if found:
        y, x = found
        pad = 14 * k
        im = im.crop([
            int(max(0, x.start * k - pad)), int(max(0, y.start * k - pad)),
            min(im.width, int(x.stop * k + pad)), min(im.height, int(y.stop * k + pad)),
        ])
    board = Image.new("RGB", (im.width + 40, im.height + 40), "white")
    board.paste(im, (20, 20))
    board = board.resize((760, round(board.height * 760 / board.width)), Image.LANCZOS)
    if asin in GREY_BACKGROUND:
        board = board.point(lambda v: min(255, round(v * 255 / 236)))
    draw = ImageDraw.Draw(board)
    for area in ERASE.get(asin, []):
        (draw.rectangle if isinstance(area, tuple) else draw.polygon)(area, fill="white")
    cutouts.WHOLE_SHAPE.add(asin)
    if asin in LENS_POINTS:
        half = LENS_POINTS[asin]
        axis = AXIS[asin]
        if asin == "B019IE208I":
            cutouts.CLEAR_LENSES.add(asin)
        cutouts.LENS_MASKS[asin] = [
            area_of(points, (board.height, board.width)) > 0.5
            for points in (half, [(2 * axis - x, y) for x, y in half])
        ]
    board.save(WORK / f"{asin}.png")
    try:
        _, image, kind = cutouts.cut_out(WORK / f"{asin}.png")
    except Exception as error:
        return asin, f"lỗi {error}", None
    if image:
        image = tidy(asin, image)
    return asin, f"{kind} {'' if found else '(không tự tìm được khối)'} {board.size}", image


def main() -> None:
    WORK.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda a: photo(a, CHOSEN[a][0]), CHOSEN))
    with ProcessPoolExecutor(5) as pool:
        for asin, kind, image in pool.map(make, sorted(CHOSEN)):
            print(asin, kind)
            if image:
                image.save(RAW / f"{asin}.png", optimize=True)


if __name__ == "__main__":
    main()
