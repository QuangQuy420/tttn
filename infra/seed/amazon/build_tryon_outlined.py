"""Ảnh thử kính đo viền bằng tay: 3 kính râm có càng gập lộ phía sau (B0924XVXYK, B0932BTYTY, B0936G9V3D) và 5 kính mà ảnh chụp thẳng nằm trong ảnh quảng cáo (nền cảnh biển, bảng số đo...).

Viền gọng và tròng do người nhìn ảnh đo bằng tay trên nửa trái (toạ độ trong khung cắt rộng 1500), nửa phải là
đối xứng; điểm ảnh của gọng là điểm ảnh thật của ảnh sản phẩm. Ngoại lệ: AkoaDa lấy màu tròng từ ảnh chính
(ảnh chụp thẳng của kính này không có tròng), và phần bản lề lộ ra được lấp bằng màu gọng ngay cạnh.

Chạy từ ml/recommendation, trước fix_bridges.py:
  .venv/Scripts/python.exe ../../infra/seed/amazon/build_tryon_outlined.py
"""

import io
import json
import urllib.request

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
from scipy import ndimage

from build_tryon_cutouts import CANVAS, FRAME_WIDTH, LENS_CENTER_Y, ROOT, SCALE, hull

DATA = ROOT / "ml/recommendation/data/amazon"
RAW = DATA / "cutouts_raw"
# asin: (số thứ tự ảnh, khung cắt theo tỉ lệ ảnh, trục đối xứng)
SOURCES = {
    "B07FKQLSN9": (4, (0.08, 0.3, 0.97, 0.78), 741),
    "B0BCXNRDY1": (1, (0, 0, 1, 1), 749),
    "B09323NL7B": (3, (0.02, 0.58, 0.6, 0.8), 635),
    "B0B88M1B9M": (4, (0.05, 0.18, 0.95, 0.58), 752),
    "B09YTSZ33T": (1, (0, 0, 1, 1), 749.5),
    "B0924XVXYK": (4, (0, 553 / 1203, 1, 1034 / 1203), 768.75),
    "B09YK74TW3": (0, (0, 0, 1, 1), 891.6),
    "B0932BTYTY": (4, (0.133, 228 / 978, 0.886, 568 / 978), 750.75),
    "B0936G9V3D": (1, (2 / 1500, 377 / 1309, 1467 / 1500, 942 / 1309), 744),
}
OUTER = {
    "B07FKQLSN9": [(741, 237), (712, 229), (690, 207), (672, 183), (650, 148), (610, 116), (560, 91), (490, 74), (400, 68), (310, 72), (220, 90), (150, 112), (122, 140), (100, 182), (75, 226), (50, 250), (37, 262), (37, 300), (41, 345), (49, 397), (66, 403), (80, 450), (95, 510), (115, 550), (150, 590), (210, 622), (290, 640), (370, 645), (450, 639), (510, 621), (560, 591), (600, 543), (640, 468), (670, 398), (695, 344), (715, 315), (741, 304)],
    "B0BCXNRDY1": [(749, 112), (715, 106), (690, 93), (650, 64), (600, 42), (540, 23), (470, 11), (390, 5), (300, 6), (200, 15), (100, 29), (40, 37), (9, 45), (6, 70), (9, 100), (29, 118), (41, 160), (53, 210), (69, 270), (86, 330), (106, 385), (136, 430), (176, 462), (230, 482), (300, 494), (370, 496), (440, 489), (510, 469), (560, 439), (600, 399), (640, 339), (668, 274), (690, 215), (705, 182), (725, 165), (749, 160)],
    "B0932BTYTY": [(750.8, 93.0), (705.0, 93.0), (672.0, 99.0), (630.0, 82.5), (570.0, 63.0), (480.0, 42.0), (390.0, 33.0), (300.0, 34.5), (195.0, 48.0), (105.0, 67.5), (42.0, 85.5), (36.0, 112.5), (39.0, 150.0), (63.0, 160.5), (75.0, 187.5), (90.0, 270.0), (108.0, 360.0), (135.0, 420.0), (180.0, 468.0), (240.0, 495.0), (322.5, 507.0), (435.0, 507.0), (517.5, 492.0), (585.0, 450.0), (637.5, 397.5), (667.5, 322.5), (678.0, 255.0), (682.5, 195.0), (705.0, 162.0), (750.8, 147.0)],
    "B0936G9V3D": [(744.0, 67.5), (660.0, 67.5), (600.0, 49.5), (510.0, 27.0), (405.0, 19.5), (300.0, 27.0), (195.0, 45.0), (105.0, 63.0), (30.0, 87.0), (22.5, 120.0), (22.5, 157.5), (42.0, 177.0), (57.0, 202.5), (72.0, 270.0), (90.0, 360.0), (120.0, 435.0), (165.0, 487.5), (240.0, 514.5), (345.0, 519.0), (450.0, 505.5), (532.5, 465.0), (600.0, 397.5), (652.5, 322.5), (682.5, 247.5), (687.0, 202.5), (684.0, 177.0), (705.0, 157.5), (744.0, 151.5)],
    "B09YK74TW3": [(891.6, 80.8), (852.6, 74.7), (811.6, 66.5), (750.0, 50.1), (667.9, 25.4), (585.8, 11.1), (503.7, 6.9), (401.1, 15.2), (298.4, 33.6), (216.3, 52.1), (169.1, 62.4), (167.1, 113.7), (185.5, 142.4), (189.6, 195.8), (195.8, 298.4), (206.1, 380.5), (226.6, 442.1), (267.6, 487.3), (329.2, 520.1), (421.6, 538.6), (503.7, 540.6), (606.3, 528.3), (678.2, 493.4), (739.7, 442.1), (786.9, 370.3), (815.7, 298.4), (836.2, 216.3), (848.5, 165.0), (869.1, 138.3), (891.6, 128.1)],
}
LENS = {
    "B07FKQLSN9": [(400, 114), (320, 118), (240, 135), (185, 165), (150, 200), (125, 250), (113, 310), (114, 380), (125, 440), (150, 510), (190, 560), (250, 592), (330, 606), (400, 606), (470, 590), (530, 555), (570, 510), (600, 460), (625, 400), (642, 340), (650, 290), (645, 235), (625, 185), (590, 150), (520, 124), (460, 116)],
    "B0BCXNRDY1": [(320, 28), (230, 32), (170, 45), (125, 70), (106, 90), (95, 130), (96, 200), (104, 270), (119, 330), (141, 385), (176, 430), (230, 458), (300, 472), (370, 474), (440, 468), (500, 452), (550, 425), (590, 395), (625, 340), (650, 280), (662, 215), (660, 165), (648, 130), (625, 100), (590, 78), (530, 55), (460, 38), (390, 30)],
    "B09YTSZ33T": [(300, 32), (210, 40), (150, 55), (110, 85), (90, 130), (77, 200), (78, 270), (83, 340), (95, 410), (115, 455), (150, 490), (200, 510), (270, 521), (340, 522), (410, 512), (470, 490), (530, 445), (580, 390), (620, 325), (648, 250), (660, 190), (655, 140), (635, 100), (600, 70), (540, 48), (460, 36), (380, 31)],
    "B0924XVXYK": [(405 + 238 * np.cos(t), 232 + 201 * np.sin(t)) for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)],
    "B0932BTYTY": [(375.0, 60.0), (270.0, 66.0), (180.0, 87.0), (138.0, 117.0), (126.0, 165.0), (129.0, 255.0), (142.5, 345.0), (168.0, 412.5), (210.0, 457.5), (277.5, 483.0), (375.0, 489.0), (480.0, 483.0), (547.5, 457.5), (607.5, 405.0), (645.0, 322.5), (657.0, 225.0), (654.0, 157.5), (633.0, 112.5), (577.5, 82.5), (480.0, 64.5)],
    "B0936G9V3D": [(360.0, 60.0), (255.0, 70.5), (165.0, 97.5), (117.0, 120.0), (100.5, 157.5), (105.0, 240.0), (120.0, 330.0), (142.5, 405.0), (180.0, 457.5), (240.0, 483.0), (330.0, 489.0), (435.0, 477.0), (510.0, 442.5), (577.5, 375.0), (630.0, 285.0), (649.5, 195.0), (651.0, 142.5), (630.0, 112.5), (570.0, 82.5), (465.0, 63.0)],
    "B09YK74TW3": [(503.7, 31.6), (606.3, 41.8), (708.9, 68.5), (780.8, 97.3), (805.4, 130.1), (811.6, 175.3), (803.4, 247.1), (778.7, 318.9), (739.7, 390.8), (698.7, 446.2), (637.1, 491.4), (565.3, 513.9), (483.2, 518.1), (380.5, 509.8), (298.4, 483.2), (247.1, 431.8), (222.5, 370.3), (216.3, 277.9), (216.3, 175.3), (228.6, 113.7), (257.4, 76.7), (318.9, 54.2), (401.1, 37.7)],
}
# Chụp nghiêng: lật ảnh cho nửa gọng rõ nhất sang trái rồi lấy đối xứng qua đúng giữa cầu kính.
FLIP = {"B09YK74TW3"}
# AIEYEZO: ảnh chụp từ trên xuống nên tròng tròn bị dẹt; kéo dọc lại cho tròng tròn.
FOLDED = {"B0924XVXYK", "B0932BTYTY", "B0936G9V3D"}
STRETCH_Y = {"B0924XVXYK": 1.17}
STEAMPUNK_PARTS = [
    [(768.8, 69.0), (720.0, 75.0), (675.0, 90.0), (651.0, 109.5), (640.5, 147.0), (639.0, 210.0), (657.0, 213.0), (667.5, 202.5), (667.5, 147.0), (678.0, 133.5), (708.0, 121.5), (768.8, 111.0)],
    [(672.0, 247.5), (685.5, 258.0), (682.5, 279.0), (648.0, 352.5), (630.0, 364.5), (607.5, 360.0), (601.5, 345.0), (627.0, 285.0), (655.5, 249.0)],
    [(78.0, 180.0), (120.0, 165.0), (159.0, 168.0), (159.0, 303.0), (138.0, 285.0), (108.0, 270.0), (97.5, 318.0), (78.0, 318.0), (75.0, 210.0)],
]
# Kính phi công CGID: nền tối nên gọng = viền quanh tròng + các thanh đo bằng tay.
PARTS = [
    [(508, 69), (600, 80), (752, 84), (752, 102), (600, 93), (540, 85)],
    [(684, 188), (700, 189), (752, 187), (752, 202), (706, 203), (694, 226), (682, 230)],
    [(605, 420), (650, 335), (688, 314), (700, 322), (698, 338), (622, 424)],
    [(46, 234), (108, 234), (106, 283), (46, 283)],
]


def spline(points: list, steps: int = 12) -> list:
    p = np.array(points, float)
    out = []
    for i in range(len(p)):
        a, b, c, d = p[i - 1], p[i], p[(i + 1) % len(p)], p[(i + 2) % len(p)]
        for t in np.linspace(0, 1, steps, endpoint=False):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [tuple(q) for q in out]


def area(points: list, shape: tuple, smooth: bool = True) -> np.ndarray:
    """Độ phủ 0..1, vẽ lớn gấp 3 rồi thu lại cho mép mịn."""
    image = Image.new("L", (shape[1] * 3, shape[0] * 3))
    ImageDraw.Draw(image).polygon([(x * 3, y * 3) for x, y in (spline(points) if smooth else points)], fill=255)
    return np.asarray(image.resize(shape[::-1], Image.BOX)) / 255


def symmetric(half: np.ndarray, axis: float) -> np.ndarray:
    other = ndimage.shift(half[:, ::-1], (0, 2 * axis - (half.shape[1] - 1)), order=1)
    return np.maximum(half, np.clip(other, 0, 1))


def photo(asin: str, index: int) -> Image.Image:
    path = DATA / "images_angles" / f"{asin}__{index}_hi.png"
    if not path.exists():
        lists = pd.read_parquet(DATA / "image_lists.parquet").set_index("parent_asin").images
        item = json.loads(lists[asin])[index]
        request = urllib.request.Request(item.get("hi_res") or item["large"], headers={"User-Agent": "Mozilla/5.0"})
        Image.open(io.BytesIO(urllib.request.urlopen(request, timeout=30).read())).convert("RGB").save(path)
    return Image.open(path).convert("RGB")


def place(color, alpha, lens, clear: bool, stretch: float = 1) -> Image.Image:
    """Thu ảnh về khung chuẩn 945x530, tâm tròng đúng chỗ, tròng đúng hai mức alpha mà web dùng."""
    h, w = alpha.shape
    ys = np.nonzero((lens > 0.5).any(1))[0]
    top, bottom = ys.min(), ys.max()
    xs = np.nonzero((alpha > 80).any(0))[0]
    scale = FRAME_WIDTH * SCALE / (xs.max() - xs.min() + 1)
    size = (round(w * scale), round(h * scale * stretch))
    weight = alpha / 255
    resize = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize(size, Image.LANCZOS))  # noqa: E731
    a = np.clip(resize(weight), 0, 1)
    rgb_out = np.dstack([resize(color[..., c] * weight) for c in range(3)]) / np.maximum(a, 1e-3)[..., None]
    a8 = np.round(a * 255)
    inside = resize(lens) > 0.97
    a8 = np.where(inside, 15 if clear else 168, np.where(np.isin(a8, [15, 168]), a8 + 1, a8))
    image = Image.fromarray(np.dstack([np.clip(rgb_out, 0, 255), a8]).astype(np.uint8), "RGBA")
    canvas = Image.new("RGBA", (round(CANVAS[0] * SCALE), round(CANVAS[1] * SCALE)))
    cy = (top + bottom) / 2 * scale * stretch
    canvas.paste(image, (round(canvas.width / 2 - (xs.min() + xs.max() + 1) / 2 * scale), round(LENS_CENTER_Y * SCALE - cy)))
    return canvas


def build(asin: str) -> Image.Image:
    index, box, axis = SOURCES[asin]
    im = photo(asin, index)
    crop = im.crop([int(v * s) for v, s in zip(box, im.size * 2)])
    crop = crop.resize((1500, round(crop.height * 1500 / crop.width)), Image.LANCZOS)
    rgb = np.asarray(crop).astype(float)
    if asin in FLIP:
        rgb = rgb[:, ::-1]
        rgb = np.pad(rgb, ((0, 0), (0, 500), (0, 0)), constant_values=255)  # chỗ cho nửa đối xứng
    h, w = rgb.shape[:2]
    if asin in LENS:
        lens = symmetric(area(LENS[asin], (h, w)), axis)
        if asin == "B07FKQLSN9":  # phủ hết đường viền tối quanh ô tròng trống
            lens = np.clip(ndimage.gaussian_filter((ndimage.distance_transform_edt(lens < 0.5) <= 5).astype(float), 1), 0, 1)
    else:
        r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
        colored = (g - r > 70) if asin == "B09323NL7B" else (b - r > 70)
        colored[:, 1250 if asin == "B09323NL7B" else w :] = False
        parts, count = ndimage.label(ndimage.binary_opening(colored, iterations=2))
        sizes = ndimage.sum(colored, parts, range(1, count + 1))
        lens = np.zeros((h, w))
        for i in np.argsort(sizes)[-2:]:
            lens = np.maximum(lens, hull(parts == i + 1))
        lens = np.clip(ndimage.gaussian_filter(lens, 1), 0, 1)
    to_lens = ndimage.distance_transform_edt(lens < 0.5)
    if asin in OUTER:
        half = OUTER[asin]  # khép thành một đường quanh cả gọng để giữa cầu không bị khuyết
        whole = half + [(2 * axis - x, y) for x, y in reversed(half[1:-1])]
        outer = area(whole, (h, w))
    elif asin == "B0924XVXYK":
        outer = np.clip(12.5 - to_lens, 0, 1)
        shown = np.clip((246 - rgb.min(2)) / 30, 0, 1)
        for part in STEAMPUNK_PARTS:
            outer = np.maximum(outer, symmetric(area(part, (h, w), False), axis) * shown)
    elif asin == "B0B88M1B9M":
        outer = np.clip(11.5 - to_lens, 0, 1)
        for part in PARTS:
            outer = np.maximum(outer, symmetric(area(part, (h, w), False), axis))
    else:
        low = rgb.min(2)
        outer = np.clip((250 - low) / 30, 0, 1)
        solid, _ = ndimage.label((outer > 0.5) | (lens > 0.5))
        keep = solid == solid[int(h * 0.45), int(axis - 250)]
        outer = outer * ndimage.binary_dilation(keep, iterations=1)
        yy = np.arange(h)[:, None]
        if asin == "B09323NL7B":
            outer = outer * ((to_lens < 22) | (yy < 400))
        outer = outer * ((yy < 480) | (to_lens < 25))

    if asin == "B07FKQLSN9":
        for x0, x1 in ((50, 108), (1374, 1434)):  # bản lề: nối màu gọng phía trên và phía dưới
            for y in range(296, 362):
                t = (y - 296) / 66
                rgb[y, x0:x1] = rgb[290, x0:x1] * (1 - t) + rgb[366, x0:x1] * t
        main = np.asarray(photo(asin, 0)).astype(float)
        # Dải màu tròng trong ảnh chính, từ đậm ở trên xuống nhạt ở dưới (bỏ vệt phản chiếu bằng đường thẳng khớp nhất).
        mh, mw = main.shape[:2]
        column = np.median(main[int(0.1 * mh) : int(0.62 * mh), int(0.78 * mw) : int(0.82 * mw)], axis=1)
        at = np.linspace(0, 1, len(column))
        tone = np.array([np.polyval(np.polyfit(at, column[:, c], 1), np.linspace(0, 1, 64)) for c in range(3)]).T
        print("màu tròng AkoaDa trên, dưới:", tone[0].round(), tone[-1].round())
    frame_alpha = outer.copy()
    if asin == "B0BCXNRDY1":  # gọng trong suốt: phần càng sáng càng trong
        frame_alpha = outer * np.clip(0.5 + (240 - rgb.min(2)) / 120, 0.5, 1)
    clear = asin in {"B0BCXNRDY1", "B09YK74TW3"}
    if asin in FLIP:
        other = np.clip(np.round(2 * axis - np.arange(w)), 0, w - 1).astype(int)
        right = np.arange(w) > axis
        rgb[:, right] = rgb[:, other[right]]
    color, alpha = rgb.copy(), frame_alpha * 255
    ys = np.nonzero((lens > 0.5).any(1))[0]
    top, bottom = ys.min(), ys.max()
    tint = np.full((h, 3), 235.0)
    if not clear:
        for y in range(top, bottom + 1):
            if asin == "B07FKQLSN9":
                tint[y] = tone[min(63, int((y - top) / (bottom - top) * 64))]
            else:
                tint[y] = np.median(rgb[y][lens[y] > 0.9], axis=0) if (lens[y] > 0.9).any() else np.nan
        for c in range(3):
            known = np.arange(top + 3, bottom - 2)
            known = known[~np.isnan(tint[known, c])]
            tint[:, c] = ndimage.gaussian_filter1d(np.interp(np.arange(h), known, tint[known, c]), 25)
            if asin in FOLDED:  # càng gập lộ qua tròng làm dải màu loang: lấy đường thẳng khớp nhất
                tint[:, c] = np.polyval(np.polyfit(known, tint[known, c], 1), np.clip(np.arange(h), top, bottom))
    color = color * (1 - lens[..., None]) + tint[:, None] * lens[..., None]
    alpha = alpha * (1 - lens) + (15 if clear else 168) * lens

    return place(color, alpha, lens, clear, STRETCH_Y.get(asin, 1))


def main() -> None:
    for asin in SOURCES:
        build(asin).save(RAW / ("mirrored" if asin in FLIP else "") / f"{asin}.png", optimize=True)


if __name__ == "__main__":
    main()
