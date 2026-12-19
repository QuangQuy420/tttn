"""Dựng ảnh thử kính từ ảnh chụp nghiêng: nắn thẳng nửa gọng gần máy ảnh rồi lấy đối xứng.

Với mỗi ảnh trong `tryon_lens_points.json` (tâm tròng gần và tròng xa, chấm bằng mắt):
1. Tách tròng gần từ điểm đã chấm.
2. Nắn: đưa hai tâm tròng về cùng độ cao, rồi giãn ngang cho tròng về tỉ lệ rộng/cao thường gặp của dáng
   gọng đó (nhiều nhất 1,5 lần). Đây là ước lượng, không phải số đo thật.
3. Giữ viền quanh tròng và nửa cầu kính, bỏ càng kính, lấy gương thành nửa còn lại.

Nửa kia của gọng là ảnh gương, nên giao diện ghi "Ảnh thật, dựng đối xứng".

Chạy từ ml/recommendation, sau build_tryon_cutouts.py:
  .venv/Scripts/python.exe ../../infra/seed/amazon/build_tryon_mirrored.py
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.linalg import sqrtm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_tryon_cutouts import (  # noqa: E402
    CANVAS, FRAME_WIDTH, HERE, IMAGES, LENS_CENTER_Y, NEAR_WHITE, ROOT, SCALE, TINTED_ALPHA, background, hull,
)

OUT = ROOT / "web/public/products/frames/amazon/mirrored"
SHEET = ROOT / "ml/recommendation/reports/amazon_cutouts_mirrored.png"
ASPECT = {"ROUND": 1.04, "OVAL": 1.35, "SQUARE": 1.25, "RECTANGLE": 1.6, "WAYFARER": 1.35, "CAT_EYE": 1.4, "AVIATOR": 1.2, "RIMLESS": 1.5}
MAX_STRETCH = 1.5
# Độ nghiêng thường gặp của tròng (tương quan x-y, x hướng ra thái dương, y hướng xuống).
LEAN = {"WAYFARER": -0.05, "CAT_EYE": -0.15, "AVIATOR": 0.06}
HALF_BRIDGE = {"ROUND": 0.2, "AVIATOR": 0.15}  # nửa khoảng cách hai tròng / bề rộng tròng
ZOOM = 2
# Xem bằng mắt rồi loại.
REJECTED: dict[str, str] = {
    "B019OMIPTW": "tròng hoặc viền bị tách thiếu",
    "B07FCSLZS7": "tròng hoặc viền bị tách thiếu",
    "B07K5TLJ4Q": "tròng hoặc viền bị tách thiếu",
    "B07L1NK97D": "tròng hoặc viền bị tách thiếu",
    "B07S4HPPN4": "tròng hoặc viền bị tách thiếu",
    "B07Z1DVBCF": "tròng hoặc viền bị tách thiếu",
    "B08L4SHSTC": "tròng hoặc viền bị tách thiếu",
    "B08DNRLH79": "tròng hoặc viền bị tách thiếu",
    "B08XGZDV1T": "tròng hoặc viền bị tách thiếu",
    "B073WSSTF1": "tròng hoặc viền bị tách thiếu",
    "B09NRBPRZP": "tròng hoặc viền bị tách thiếu",
    "B01M4O32OW": "còn bóng đổ, càng kính hoặc vật khác",
    "B01LWEVXC9": "còn bóng đổ, càng kính hoặc vật khác",
    "B07BHX16WQ": "còn bóng đổ, càng kính hoặc vật khác",
    "B07FKQLSN9": "còn bóng đổ, càng kính hoặc vật khác",
    "B07G9RB4B2": "còn bóng đổ, càng kính hoặc vật khác",
    "B07JGMHTZY": "còn bóng đổ, càng kính hoặc vật khác",
    "B0924QC2DP": "còn bóng đổ, càng kính hoặc vật khác",
    "B0968YQZLM": "còn bóng đổ, càng kính hoặc vật khác",
    "B09YTSZ33T": "còn bóng đổ, càng kính hoặc vật khác",
    "B0BPK2RFWD": "còn bóng đổ, càng kính hoặc vật khác",
    "B0B46PSG8W": "còn bóng đổ, càng kính hoặc vật khác",
    "B07GXC15N4": "còn bóng đổ, càng kính hoặc vật khác",
    "B01MA404NI": "nắn thẳng xong vẫn méo so với kính thật",
    "B0786ZP15T": "nắn thẳng xong vẫn méo so với kính thật",
    "B07G5CC4ND": "nắn thẳng xong vẫn méo so với kính thật",
    "B0846P14D8": "nắn thẳng xong vẫn méo so với kính thật",
    "B0856RHK1L": "nắn thẳng xong vẫn méo so với kính thật",
    "B0926QTZ88": "nắn thẳng xong vẫn méo so với kính thật",
    "B09323NL7B": "nắn thẳng xong vẫn méo so với kính thật",
    "B073WLQNKC": "tròng hoặc viền bị tách thiếu",
    "B092RWHLHG": "tròng hoặc viền bị tách thiếu",
    "B093143CRQ": "tròng hoặc viền bị tách thiếu",
    "B09267XK7P": "tròng hoặc viền bị tách thiếu",
    "B08F3CLH25": "tròng hoặc viền bị tách thiếu",
    "B0BSC32CSZ": "tròng hoặc viền bị tách thiếu",
    "B079GT4RXH": "tròng hoặc viền bị tách thiếu",
    "B00VXIG80Y": "mất thanh ngang phía trên của kính phi công",
    "B0BGL7BTNM": "mất thanh ngang phía trên của kính phi công",
    "B07DN3WHB1": "mất thanh ngang phía trên của kính phi công",
    "B00MMN7R04": "cầu kính bị giãn thấy rõ",
    "B015QNXPI4": "cầu kính bị giãn thấy rõ",
    "B096B6CXWG": "cầu kính bị giãn thấy rõ",
    "B07CHZJ9K2": "cầu kính bị giãn thấy rõ",
    "B0BVHNJPQ1": "cầu kính bị giãn thấy rõ",
    "B01M28CMSY": "cầu kính bị giãn thấy rõ",
    "B0C5ZJTMW9": "cầu kính bị giãn thấy rõ",
    "B00A4SHOYI": "nắn thẳng xong vẫn méo so với kính thật",
    "B07NW24Q5D": "nắn thẳng xong vẫn méo so với kính thật",
    "B01DSR46TW": "nắn thẳng xong vẫn méo so với kính thật",
    "B086GDDX5X": "nắn thẳng xong vẫn méo so với kính thật",
    "B08GQ8JQVR": "gọng trong suốt, lẫn vào nền trắng",
    "B0C5WKYGPS": "gọng trong suốt, lẫn vào nền trắng",
    "B07P82833G": "gọng trong suốt, lẫn vào nền trắng",
}


def near_lens(rgb: np.ndarray, outside: np.ndarray, seed, distance: float) -> np.ndarray | None:
    x, y = seed
    r = max(4, int(distance * 0.12))
    yy, xx = np.ogrid[: rgb.shape[0], : rgb.shape[1]]
    around = (xx - x) ** 2 + (yy - y) ** 2 <= r * r
    smooth = ndimage.gaussian_filter(rgb.astype(float), (0.7, 0.7, 0))
    gradient = np.sqrt(sum(ndimage.sobel(smooth[..., c], a) ** 2 for c in range(3) for a in (0, 1)))
    low = rgb.min(2)
    masks = [(low >= t) & ~outside for t in (222, 232, 240, 246)]
    masks += [(gradient < t) & ~outside for t in (160, 120, 80, 55, 38, 26, 18, 12)]
    near_outside = ndimage.binary_dilation(outside, iterations=1)
    best = None
    for k, mask in enumerate(masks):
        parts, _ = ndimage.label(mask)
        ids = parts[around & (parts > 0)]
        if not len(ids):
            continue
        region = parts == np.bincount(ids).argmax()
        if k >= 4:
            region = ndimage.binary_dilation(ndimage.binary_opening(region, iterations=2), iterations=2) & ~outside
        region = ndimage.binary_fill_holes(region)
        if region.sum() < 0.05 * distance**2 or (region & near_outside).sum() > 0.03 * region.sum():
            continue
        area = region.sum() / distance**2
        shell = hull(region)
        solidity = region.sum() / shell.sum()
        if not 0.2 < area < 1.5 or solidity < 0.86:
            continue
        score = min(solidity, 0.96) + 0.15 * min(area, 0.9)
        if best is None or score > best[0]:
            best = (score, shell & ~outside)
    return best and best[1]


def build(job: tuple[str, dict]) -> tuple[str, Image.Image | None, str]:
    asin, spec = job
    rgb = np.asarray(Image.open(IMAGES / f"{asin}.jpg").convert("RGB")).astype(int)
    rgb = np.pad(rgb, ((20, 20), (20, 20), (0, 0)), constant_values=255)
    (nx, ny), (fx, fy) = [(x + 20, y + 20) for x, y in (spec["near"], spec["far"])]
    distance = float(np.hypot(nx - fx, ny - fy))
    outside = background(rgb.min(2) >= NEAR_WHITE)
    lens = near_lens(rgb, outside, (nx, ny), distance)
    if lens is None:
        return asin, None, "không tách được tròng gần"

    # Nắn thẳng. Ma trận đi từ ảnh kết quả về ảnh gốc, gốc toạ độ ở tâm tròng gần.
    cy, cx = ndimage.center_of_mass(lens)
    side = 1 if nx > fx else -1  # tròng gần nằm bên phải hay bên trái
    slope = (ny - fy) / (nx - fx)
    if spec["mode"] == "rotate":
        length = np.hypot(1, slope)
        forward = np.array([[1, slope], [-slope, 1]]) / length
    else:
        forward = np.array([[1.0, 0.0], [-slope, 1.0]])
    ys, xs = np.nonzero(lens)
    flat = forward @ np.stack([xs - cx, ys - cy])
    width, height = np.ptp(flat, axis=1)
    stretch = 1.0
    if spec["mode"] == "angle":
        stretch = float(np.clip(ASPECT[spec["shape"]] * height / width, 1.0, MAX_STRETCH))
    forward = np.array([[side * stretch, 0], [0, 1.0]]) @ forward
    if spec["mode"] != "front":
        # Ảnh chụp từ trên xuống làm tròng đổ nghiêng: chỉnh bằng phép biến đổi nhỏ nhất đưa độ nghiêng
        # về mức của dáng gọng, giữ nguyên bề rộng và chiều cao.
        spread = np.cov(forward @ np.stack([xs - cx, ys - cy]))
        sx, sy = np.sqrt(np.diag(spread))
        lean = LEAN.get(spec["shape"], 0.0) * sx * sy
        target = np.array([[sx * sx, lean], [lean, sy * sy]])
        root, back = sqrtm(spread), np.linalg.inv(sqrtm(spread))
        forward = (back @ sqrtm(root @ target @ root) @ back) @ forward
    forward = forward * ZOOM  # tròng gần luôn về bên phải
    half_w, half_h = int(distance * 1.5 * ZOOM * stretch), int(distance * 1.1 * ZOOM)
    inverse = np.linalg.inv(forward)
    offset = np.array([cx, cy]) - inverse @ [half_w, half_h]
    matrix = (inverse[0, 0], inverse[0, 1], offset[0], inverse[1, 0], inverse[1, 1], offset[1])
    size = (2 * half_w, 2 * half_h)

    def warp(array, fill, resample):
        return np.asarray(Image.fromarray(array).transform(size, Image.AFFINE, matrix, resample, fillcolor=fill))

    rgb = warp(rgb.astype(np.uint8), (255, 255, 255), Image.BICUBIC).astype(int)
    outside = warp(outside.astype(np.uint8) * 255, 255, Image.BILINEAR) > 127
    lens = ndimage.gaussian_filter((warp(lens.astype(np.uint8) * 255, 0, Image.BILINEAR) > 127).astype(float), 1.5) > 0.5
    far_x = (forward @ [fx - cx, fy - cy])[0] + half_w

    rows, cols = np.nonzero(lens)
    top, bottom, inner_x, outer_x = rows.min(), rows.max(), cols.min(), cols.max()
    lens_h, lens_w = bottom - top, outer_x - inner_x
    cy = rows.mean()
    # Giữa cầu kính: trung điểm hai mép trong, coi hai tròng rộng xấp xỉ nhau sau khi giảm theo phối cảnh.
    axis = int(round(np.clip((half_w + far_x) / 2, inner_x - 0.2 * lens_w, inner_x - 0.05 * lens_w)))

    h, w = outside.shape
    yy, xx = np.mgrid[:h, :w]
    holes, count = ndimage.label((rgb.min(2) >= 242) & ~outside & ~lens)
    if count:
        sizes = ndimage.sum(holes > 0, holes, range(1, count + 1))
        outside = outside | np.isin(holes, [i + 1 for i, s in enumerate(sizes) if s > lens.sum() * 0.004])
    to_lens = ndimage.distance_transform_edt(~lens)
    from_bg = ndimage.distance_transform_edt(~outside)
    edge_y, edge_x = np.nonzero(ndimage.binary_dilation(lens) & ~lens)
    bottom_edge = (edge_y > cy + 0.2 * lens_h) & (edge_x < outer_x - 0.15 * lens_w)
    thickness = from_bg[edge_y, edge_x]
    rim = float(np.clip(np.median(thickness[bottom_edge]), 2, 0.2 * lens_w))
    brow_edge = edge_y < cy - 0.3 * lens_h
    brow = float(np.clip(np.median(thickness[brow_edge]), rim, 2.2 * rim + 2))
    limit = np.where(yy < cy - 0.1 * lens_h, brow * 1.25, rim * 1.25) + 2
    keep = ~outside & (to_lens <= limit)
    # Đầu gọng: một mẩu ngắn ngay chỗ gắn càng.
    hinge = (xx > outer_x - 0.1 * lens_w) & (xx < outer_x + limit + 0.03 * lens_w) & (np.abs(yy - (cy - 0.28 * lens_h)) < 0.16 * lens_h)
    keep |= ~outside & hinge & (to_lens <= limit * 1.6)
    bridge = (xx >= axis) & (xx < inner_x + 2) & (yy > top - brow) & (yy < cy + 0.05 * lens_h)
    keep |= ~outside & bridge
    keep &= xx >= axis
    parts, count = ndimage.label(keep | lens)
    keep &= parts == 1 + int(np.argmax(ndimage.sum(keep | lens, parts, range(1, count + 1))))
    if not keep[:, axis : axis + 3].any():
        return asin, None, "không nối được cầu kính"

    low = rgb.min(2).astype(float)
    core = ndimage.minimum_filter(low, 4 * ZOOM + 1)
    edge_alpha = np.clip((252 - low) / np.maximum(252 - core, 12), 0, 1)
    near_edge = from_bg <= 2 * ZOOM
    soft = np.clip(ndimage.distance_transform_edt(keep | lens) / ZOOM, 0, 1)
    soft[:, axis : axis + 4] = np.where(keep[:, axis : axis + 4], 1, 0)  # không làm mờ đường ghép
    alpha = np.where(near_edge, edge_alpha, 1.0) * keep * soft
    solid = np.maximum(np.where(near_edge, edge_alpha, 1.0), 0.15)[..., None]
    color = np.clip((rgb - (1 - solid) * 255) / solid, 0, 255)

    is_clear = np.median(low[lens]) >= 222
    inner = np.clip(ndimage.distance_transform_edt(lens) / (1.5 * ZOOM), 0, 1) * lens
    tint = np.zeros((h, 3))
    for y in range(top, bottom + 1):
        tint[y] = np.median(rgb[y][lens[y]], axis=0)
    tint[:top], tint[bottom + 1 :] = tint[top], tint[bottom]
    tint = ndimage.gaussian_filter1d(tint, lens_h / 12, axis=0)
    color = color * (1 - inner[..., None]) + tint[:, None, :] * inner[..., None]
    alpha = np.where(lens, alpha * (1 - inner) + (0.06 if is_clear else TINTED_ALPHA) * inner, alpha)

    right = np.dstack([color * alpha[..., None], alpha * 255])[:, axis:]
    if spec["mode"] != "front":
        # Cầu kính bị co theo phối cảnh: giãn riêng dải giữa hai tròng cho đủ rộng.
        strip = max(2, int(inner_x - axis - rim * 0.8))
        want = int(HALF_BRIDGE.get(spec["shape"], 0.17) * lens_w - rim * 0.8)
        if want > strip:
            columns = np.linspace(0, strip - 1, want).round().astype(int)
            right = np.concatenate([right[:, columns], right[:, strip:]], axis=1)
    used = np.nonzero((right[..., 3] > 76).any(0))[0].max() + 1
    right = right[:, :used]
    whole = np.concatenate([right[:, ::-1], right], axis=1).astype(np.float32)
    scale = FRAME_WIDTH * SCALE / whole.shape[1]
    out_size = (round(whole.shape[1] * scale), round(h * scale))
    resized = np.dstack([np.asarray(Image.fromarray(whole[..., c]).resize(out_size, Image.LANCZOS)) for c in range(4)])
    a = np.clip(resized[..., 3], 0, 255)
    rgb_out = np.clip(resized[..., :3] / np.maximum(a / 255, 1e-3)[..., None], 0, 255)
    image = Image.fromarray(np.dstack([rgb_out, a]).astype(np.uint8), "RGBA")
    canvas = Image.new("RGBA", (round(CANVAS[0] * SCALE), round(CANVAS[1] * SCALE)))
    canvas.paste(image, ((canvas.width - out_size[0]) // 2, round(LENS_CENTER_Y * SCALE - cy * scale)))
    return asin, canvas, "tròng trong" if is_clear else "tròng màu"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = json.loads((HERE / "tryon_lens_points.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(4) as pool:
        results = list(pool.map(build, jobs.items(), chunksize=6))
    done = [(asin, image, kind) for asin, image, kind in results if image and asin not in REJECTED]
    for asin, image, _ in done:
        image.save(OUT / f"{asin}.png", optimize=True)
    path = HERE / "tryon_cutouts.json"
    listing = json.loads(path.read_text(encoding="utf-8"))
    listing["mirrored"] = {asin: kind for asin, _, kind in done}
    listing["mirrored_skipped"] = {a: REJECTED.get(a, k) for a, image, k in results if not image or a in REJECTED}
    path.write_text(json.dumps(listing, ensure_ascii=False, indent=1), encoding="utf-8")
    columns, cell = 6, (310, 195)
    sheet = Image.new("RGB", (columns * cell[0], -(-len(done) // columns) * cell[1]), (226, 190, 165))
    draw = ImageDraw.Draw(sheet)
    for i, (asin, image, _) in enumerate(done):
        x, y = i % columns * cell[0], i // columns * cell[1]
        small = image.resize((300, round(300 * image.height / image.width)), Image.LANCZOS)
        sheet.paste(small, (x + 4, y + 20), small)
        draw.text((x + 5, y + 4), asin, fill="black")
    sheet.save(SHEET)
    print(len(done), listing["mirrored_skipped"])


if __name__ == "__main__":
    main()
