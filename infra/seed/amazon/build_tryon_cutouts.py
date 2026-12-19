"""Tách nền ảnh Amazon chụp chính diện thành PNG thử kính (chạy offline, một lần).

1. Tìm ảnh chính diện: một khối nằm ngang, hai nửa trái phải đối xứng, không nghiêng. Ảnh có nhiều kính thì
   lấy khối đối xứng nhất.
2. Tìm hai tròng: vùng gần trắng bên trong gọng (kính trong) hoặc vùng đều màu quanh tâm tròng (kính râm).
3. Bỏ nền trắng, bóng đổ và càng kính lòi ra phía dưới. Giữ nguyên điểm ảnh thật của gọng.
4. Tròng: giữ màu thật theo từng hàng (dải màu dọc) nhưng cho trong suốt, nên cảnh phản chiếu và càng kính
   nằm sau tròng không còn.
5. Đặt vào khung giống gọng vẽ trong `web/src/lib/vto/proceduralFrame.ts`: rộng 626/630, tâm tròng ở 176/353.

`REJECTED` là những ảnh qua bước tự động nhưng bị loại khi xem bằng mắt.

Chạy từ ml/recommendation:
  .venv/Scripts/python.exe ../../infra/seed/amazon/build_tryon_cutouts.py
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial import ConvexHull

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
IMAGES = ROOT / "ml/recommendation/data/amazon/images"
OUT = ROOT / "web/public/products/frames/amazon"
SHEET = ROOT / "ml/recommendation/reports/amazon_cutouts.png"

REJECTED = {
    "B007RT6LZU": "càng kính giơ lên phía trên",
    "B07HB6H6T9": "càng kính giơ lên phía trên",
    "B07QR7VHH1": "càng kính giơ lên phía trên",
    "B01N1LPHJ1": "cảnh phản chiếu làm mất phần dưới của tròng",
    "B085WSJK27": "kính thể thao cong, tròng tách thiếu",
    "B08L4SHSTC": "càng kính nằm sau tròng làm đứt gọng",
    "B0B8D8DH78": "gọng trong suốt, lẫn vào nền trắng",
    "B08DNRLH79": "nửa dưới gọng trong suốt, lẫn vào nền trắng",
    "B07JGMHTZY": "còn bóng đổ và càng kính phía sau",
    "B086ZLDFVJ": "còn bóng đổ dưới gọng",
    "B0968YQZLM": "còn bóng đổ và càng kính phía sau",
}
# Tròng có mảng phản chiếu tối nên không tách tự động được: elip đo bằng mắt (cx, cy, rx, ry) trong khung cắt.
LENS_ELLIPSES = {"B0927C6CK2": [(176, 145, 129, 127), (576, 144, 129, 127)]}
# Ảnh thấy càng kính gập nằm phía sau, ngay dưới cầu kính: cắt phần dưới cầu cao hơn.
TEMPLES_BEHIND = {"B07Q9Z2KKB", "B086ZLDFVJ", "B0BG3YJG1K", "B0BG3ZSGS2", "B0BV1G1X6V", "B07B7KJCGG", "B0927C6CK2"}

# Các script khác thêm vào khi gọi `cut_out`: ảnh gọng chụp càng mở, hình bóng ngoài sạch nên giữ nguyên;
# mặt nạ tròng đo bằng tay (trái, phải).
WHOLE_SHAPE: set[str] = set()
LENS_MASKS: dict[str, list[np.ndarray]] = {}
CLEAR_LENSES: set[str] = set()

NEAR_WHITE = 238
SCALE = 1.5
CANVAS = (630, 353)
FRAME_WIDTH, LENS_CENTER_Y = 626, 176
TINTED_ALPHA = 0.66


def frontal_box(rgb: np.ndarray) -> tuple[slice, slice] | None:
    white = rgb.min(2) >= NEAR_WHITE
    body = ~background(white)
    parts, _ = ndimage.label(ndimage.binary_dilation(body, iterations=3))
    best = None
    for index, box in enumerate(ndimage.find_objects(parts), 1):
        filled = ndimage.binary_fill_holes((parts[box] == index) & body[box])
        h, w = filled.shape
        if w < rgb.shape[1] * 0.35 or not 1.7 <= w / h <= 4.2:
            continue
        shifts = range(-int(w * 0.04), int(w * 0.04) + 1, max(1, w // 150))
        mirrored = [np.roll(filled[:, ::-1], s, 1) for s in shifts]
        symmetry = max((filled & m).sum() / (filled | m).sum() for m in mirrored)
        centres = [ndimage.center_of_mass(half)[0] for half in (filled[:, : w // 2], filled[:, w // 2 :])]
        if symmetry >= 0.8 and abs(centres[0] - centres[1]) / w < 0.03 and (best is None or symmetry > best[0]):
            best = (symmetry, box)
    return best and best[1]


def background(white: np.ndarray) -> np.ndarray:
    regions, _ = ndimage.label(white)
    edge = set(np.concatenate([regions[0], regions[-1], regions[:, 0], regions[:, -1]])) - {0}
    return np.isin(regions, list(edge))


def hull(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    points = np.column_stack([xs, ys])
    image = Image.new("L", mask.shape[::-1])
    ImageDraw.Draw(image).polygon([tuple(map(int, p)) for p in points[ConvexHull(points).vertices]], fill=1)
    return np.asarray(image).astype(bool)


def find_lens(rgb: np.ndarray, outside: np.ndarray, side: int, skip_gap: bool = False) -> tuple[np.ndarray, bool] | None:
    """(mask, is_clear) of one lens, or None."""
    h, w = outside.shape
    half = np.zeros((h, w), bool)
    half[:, : w // 2] = side == 0
    half[:, w // 2 :] = side == 1
    area = h * w / 2
    clear = (rgb.min(2) >= 222) & ~outside & half
    parts, count = ndimage.label(clear)
    if count:
        sizes = ndimage.sum(clear, parts, range(1, count + 1))
        middle = [x for _, x in ndimage.center_of_mass(clear, parts, range(1, count + 1))]
        gap = [skip_gap and abs(x / w - 0.5) < 0.075 for x in middle]  # khoảng trống dưới cầu, không phải tròng
        if skip_gap:  # mảng trắng giữa càng giơ lên và viền trên: nằm hẳn phía trên tròng
            usable = [0 if g else s for g, s in zip(gap, sizes)]
            main = np.nonzero(parts == int(np.argmax(usable)) + 1)[0]
            rows = [np.nonzero((parts == i + 1).any(1))[0].max() if s > area * 0.015 else 0 for i, s in enumerate(sizes)]
            gap = [g or r < main.min() + 0.25 * (main.max() - main.min()) for g, r in zip(gap, rows)]
        clear = np.isin(parts, [i + 1 for i, s in enumerate(sizes) if s > area * 0.015 and not gap[i]])
        if clear.sum() > area * 0.2:
            return hull(clear), True
    smooth = ndimage.gaussian_filter(rgb.astype(float), (0.8, 0.8, 0))
    gradient = np.sqrt(sum(ndimage.sobel(smooth[..., c], a) ** 2 for c in range(3) for a in (0, 1)))
    near_outside = ndimage.binary_dilation(outside, iterations=3)
    cx = int(w * (0.25 if side == 0 else 0.75))
    for limit in (120, 80, 55, 38, 26, 18, 12):
        parts, _ = ndimage.label((gradient < limit) & half & ~outside)
        window = parts[int(h * 0.35) : int(h * 0.65), cx - w // 12 : cx + w // 12]
        ids = np.bincount(window[window > 0]) if (window > 0).any() else np.array([0])
        region = parts == ids.argmax()
        if not ids.max() or (region & near_outside).sum() > 4:
            continue
        region = ndimage.binary_dilation(region, iterations=2)
        if area * 0.28 < region.sum() < area * 0.85:
            return hull(region), False
    return None


def complete(lens: np.ndarray, other: np.ndarray) -> np.ndarray:
    """Tròng bị càng kính che một phần: bù bằng ảnh gương của tròng bên kia, đặt khớp nhất."""
    mirrored = other[:, ::-1]
    columns = lambda m: np.nonzero(m.any(0))[0]  # noqa: E731
    best = (0.0, lens)
    for anchor in (0, -1):
        for nudge in range(-3, 4):
            moved = np.roll(mirrored, columns(lens)[anchor] - columns(mirrored)[anchor] + nudge, 1)
            for dy in range(-4, 5):
                candidate = np.roll(moved, dy, 0)
                overlap = (lens & candidate).sum() / min(lens.sum(), candidate.sum())
                if overlap > best[0]:
                    best = (overlap, candidate)
    union = lens | best[1]
    return hull(union) if lens.sum() / union.sum() < 0.93 else lens


def cut_out(path: Path) -> tuple[str, Image.Image | None, str]:
    asin = path.stem
    rgb = np.asarray(Image.open(path).convert("RGB")).astype(int)
    box = (slice(0, rgb.shape[0]), slice(0, rgb.shape[1])) if asin in WHOLE_SHAPE else frontal_box(rgb)
    if box is None:
        return asin, None, "không chính diện"
    pad = 6
    box = tuple(slice(max(0, s.start - pad), s.stop + pad) for s in box)
    rgb = rgb[box]
    outside = background(np.pad(rgb.min(2) >= NEAR_WHITE, 1, constant_values=True))[1:-1, 1:-1]
    yy, xx = np.mgrid[: rgb.shape[0], : rgb.shape[1]]
    found = [
        (((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2 <= 1, False) for x, y, rx, ry in LENS_ELLIPSES.get(asin, [])
    ] or [(mask, asin in CLEAR_LENSES) for mask in LENS_MASKS.get(asin, [])]
    found = found or [find_lens(rgb, outside, side, asin in WHOLE_SHAPE) for side in (0, 1)]
    if None in found:
        return asin, None, "không tách được tròng"
    (left, clear_l), (right, clear_r) = found
    if clear_l != clear_r or not 0.8 < left.sum() / right.sum() < 1.25:
        return asin, None, "hai tròng không khớp nhau"
    if asin not in LENS_ELLIPSES and asin not in LENS_MASKS:
        left, right = complete(left, right) & ~outside, complete(right, left) & ~outside
    lenses = left | right

    # Bỏ càng kính và bóng đổ: nửa dưới chỉ giữ phần sát mép tròng (độ dày viền).
    to_lens = ndimage.distance_transform_edt(~lenses)
    rows, cols = np.nonzero(lenses)
    cy = rows.mean()
    h, w = outside.shape
    from_bg = ndimage.distance_transform_edt(~outside)
    edge = ndimage.binary_dilation(lenses) & ~lenses
    ys, xs = np.nonzero(edge)
    beside = np.abs(ys - cy) < 0.6 * (rows.max() - rows.min()) / 2
    rim = float(np.percentile(from_bg[ys, xs][~beside], 35))
    upper = np.arange(h)[:, None] < cy + 0.12 * (rows.max() - rows.min())
    between = (np.arange(w) > cols[cols < w / 2].max()) & (np.arange(w) < cols[cols >= w / 2].min())
    if asin in TEMPLES_BEHIND:
        upper = upper & ~(between & (np.arange(h)[:, None] > cy - (0.04 if asin in LENS_ELLIPSES else 0.14) * (rows.max() - rows.min())))
        between = between & False
    # Khoảng trống khép kín giữa hai thanh cầu hoặc giữa càng và tròng: là nền, không phải gọng.
    holes, count = ndimage.label((rgb.min(2) >= 244) & ~outside & ~lenses)
    sizes = ndimage.sum(holes > 0, holes, range(1, count + 1)) if count else []
    outside = outside | np.isin(holes, [i + 1 for i, size in enumerate(sizes) if size > h * w * 0.0015])
    from_bg = ndimage.distance_transform_edt(~outside)
    keep = ~outside & (upper | (to_lens <= rim * 1.25 + 2) | (between & (np.arange(h)[:, None] < cy + 0.2 * h)))
    if asin in WHOLE_SHAPE:
        keep = ~outside
    parts, count = ndimage.label(keep | lenses)
    keep &= parts == 1 + int(np.argmax(ndimage.sum(keep | lenses, parts, range(1, count + 1))))

    # Mép mềm: điểm ảnh sát nền đã trộn với màu trắng, tách phần trắng ra.
    low = rgb.min(2).astype(float)
    core = ndimage.minimum_filter(low, 5)
    edge_alpha = np.clip((252 - low) / np.maximum(252 - core, 12), 0, 1)
    alpha = np.where(from_bg <= 2, edge_alpha, 1.0) * keep
    color = rgb.astype(float)
    solid = np.maximum(alpha, 0.15)[..., None]
    color = np.where((from_bg <= 2)[..., None], np.clip((color - (1 - solid) * 255) / solid, 0, 255), color)

    inner = np.clip(ndimage.distance_transform_edt(lenses) / 1.5, 0, 1)
    for lens in (left, right):
        tint = np.full((h, 3), np.nan)
        for y in np.unique(np.nonzero(lens)[0]):
            tint[y] = np.median(rgb[y][lens[y]], axis=0)
        known = ~np.isnan(tint[:, 0])
        for c in range(3):
            tint[:, c] = np.interp(np.arange(h), np.nonzero(known)[0], tint[known, c])
        tint = ndimage.gaussian_filter1d(tint, max(3, known.sum() / 14), axis=0)
        mix = (inner * lens)[..., None]
        color = color * (1 - mix) + tint[:, None, :] * mix
        lens_alpha = 0.06 if clear_l else TINTED_ALPHA
        alpha = np.where(lens, np.maximum(alpha, 0) * (1 - inner) + lens_alpha * inner, alpha)

    xs = np.nonzero((alpha > 0.3).any(0))[0]
    scale = FRAME_WIDTH * SCALE / (xs.max() - xs.min() + 1)
    layers = np.dstack([color * alpha[..., None], alpha * 255])
    size = (round(w * scale), round(h * scale))
    resized = np.dstack([
        np.asarray(Image.fromarray(layers[..., c].astype(np.float32)).resize(size, Image.LANCZOS)) for c in range(4)
    ])
    a = np.clip(resized[..., 3], 0, 255)
    rgb_out = np.clip(resized[..., :3] / np.maximum(a / 255, 1e-3)[..., None], 0, 255)
    image = Image.fromarray(np.dstack([rgb_out, a]).astype(np.uint8), "RGBA")
    canvas = Image.new("RGBA", (round(CANVAS[0] * SCALE), round(CANVAS[1] * SCALE)))
    canvas.paste(image, (round((canvas.width / 2) - (xs.min() + xs.max() + 1) / 2 * scale), round(LENS_CENTER_Y * SCALE - cy * scale)))
    return asin, canvas, "tròng trong" if clear_l else "tròng màu"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(cut_out, sorted(IMAGES.glob("*.jpg")), chunksize=8))
    done = [(asin, image, kind) for asin, image, kind in results if image and asin not in REJECTED]
    for asin, image, _ in done:
        image.save(OUT / f"{asin}.png", optimize=True)
    reasons = {asin: REJECTED.get(asin, kind) for asin, image, kind in results if not image or asin in REJECTED}
    listing = {"cutouts": {asin: kind for asin, _, kind in done}, "skipped": reasons}
    (HERE / "tryon_cutouts.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1), encoding="utf-8")

    columns, cell = 7, (270, 175)
    sheet = Image.new("RGB", (columns * cell[0], -(-len(done) // columns) * cell[1]), (226, 190, 165))
    draw = ImageDraw.Draw(sheet)
    for i, (asin, image, kind) in enumerate(done):
        x, y = i % columns * cell[0], i // columns * cell[1]
        small = image.resize((260, round(260 * image.height / image.width)), Image.LANCZOS)
        sheet.paste(small, (x + 5, y + 24), small)
        draw.text((x + 6, y + 5), f"{asin} {'trong' if 'trong' in kind.split()[-1] else 'mau'}", fill="black")
    sheet.save(SHEET)
    print(len(done), "cut-outs;", {k: v for k, v in reasons.items() if v != "không chính diện"})


if __name__ == "__main__":
    main()
