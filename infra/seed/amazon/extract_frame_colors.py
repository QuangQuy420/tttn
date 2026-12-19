"""Trích màu gọng và màu tròng từ ảnh sản phẩm Amazon (chạy offline, một lần).

Cách làm, cho mỗi ảnh:
1. Tách nền: vùng gần trắng nối với viền ảnh. Ảnh có viền không trắng (ảnh người mẫu, ảnh ghép) bị đánh
   dấu tin cậy thấp.
2. Gọng = phần nằm sát mép ngoài của kính; tròng = phần nằm sâu bên trong (chỉ lấy cho kính mát).
3. k-means (k=4, không gian Lab) trên điểm ảnh của gọng, lấy cụm lớn nhất làm màu gọng.
4. Vân đồi mồi: gọng có cả phần hổ phách lẫn phần nâu đậm với tỉ lệ đáng kể.

Kết quả là ước lượng từ ảnh, không phải dữ liệu của Amazon.

Chạy từ ml/recommendation:
  .venv/Scripts/python.exe ../../infra/seed/amazon/extract_frame_colors.py
"""

import io
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from sklearn.cluster import KMeans

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CACHE = ROOT / "ml/recommendation/data/amazon/images"
SHEET = ROOT / "ml/recommendation/reports/amazon_frame_colors.png"
NEAR_WHITE = 232

# Tên màu dùng chung với 60 sản phẩm cũ khi có thể, để AI 2 hiểu là cùng một màu.
NAMED = {
    "Đen": ["#1A1A1A", "#2E2C2C", "#3A3636"],
    "Xám khói": ["#6B6B6B", "#55565A"],
    "Bạc": ["#B8B8B8", "#9A9A9C"],
    "Vàng": ["#C9A646", "#A58A50", "#C8B080"],
    "Vàng hồng": ["#B76E79", "#C09080"],
    "Hồng nude": ["#E8B4A8"],
    "Nâu": ["#6B4A35", "#4A3226", "#8A6248"],
    "Xanh navy": ["#1F3A5F", "#2A3350"],
    "Xanh dương": ["#3A78C2", "#6FA3D8"],
    "Xanh lá": ["#3F7A4A", "#5E7A5A"],
    "Đỏ rượu vang": ["#7B1E2B"],
    "Đỏ": ["#E53935", "#B8282C"],
    "Tím": ["#6A4A8C"],
    "Hồng cánh sen": ["#D6336C"],
    "Cam": ["#E07A30"],
    "Trong suốt": ["#E0E0E0"],
}


def rgb_of(hex_color: str) -> list[int]:
    return [int(hex_color[i : i + 2], 16) for i in (1, 3, 5)]


def hex_of(rgb) -> str:
    return "#%02X%02X%02X" % tuple(int(round(float(c))) for c in rgb)


def to_lab(rgb) -> np.ndarray:
    c = np.asarray(rgb, dtype=float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]])
    xyz = xyz / [0.9505, 1.0, 1.089]
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


PALETTE = [(name, to_lab(rgb_of(h))) for name, hexes in NAMED.items() for h in hexes]


def nearest_name(rgb) -> str:
    lab = to_lab(rgb)
    return min(PALETTE, key=lambda item: float(np.linalg.norm(item[1] - lab)))[0]


def lens_name(rgb) -> str:
    lightness, a, b = to_lab(rgb)
    if np.hypot(a, b) < 9:
        return "xám"
    hue = np.degrees(np.arctan2(b, a)) % 360
    if hue < 95 or hue > 340:
        return "nâu"
    return "xanh lá" if hue < 200 else "xanh dương"


def load(product: dict) -> Image.Image:
    asin = product["sku"].removeprefix("AMZ-")
    path = CACHE / f"{asin}.jpg"
    if not path.exists():
        with urllib.request.urlopen(product["images"][0]["image_url"], timeout=30) as response:
            path.write_bytes(response.read())
    return Image.open(io.BytesIO(path.read_bytes())).convert("RGB")


def dominant(pixels: np.ndarray) -> tuple[np.ndarray, float]:
    if len(pixels) > 6000:
        pixels = pixels[np.random.default_rng(42).choice(len(pixels), 6000, replace=False)]
    labels = KMeans(4, n_init=3, random_state=42).fit_predict(to_lab(pixels))
    sizes = np.bincount(labels, minlength=4)
    best = int(sizes.argmax())
    return np.median(pixels[labels == best], axis=0), sizes[best] / len(pixels)


def analyse(image: Image.Image, is_sunglasses: bool) -> dict:
    image.thumbnail((500, 500))
    rgb = np.asarray(image).astype(int)
    white = rgb.min(axis=2) >= NEAR_WHITE
    border = np.concatenate([white[0], white[-1], white[:, 0], white[:, -1]])
    regions, _ = ndimage.label(white)
    edge = set(np.concatenate([regions[0], regions[-1], regions[:, 0], regions[:, -1]])) - {0}
    body = ~np.isin(regions, list(edge))
    # Chỉ giữ khối lớn nhất: bỏ chữ, logo, hộp nhỏ trong ảnh.
    parts, count = ndimage.label(ndimage.binary_dilation(body, iterations=2))
    if count == 0:
        return {"confidence": "none"}
    sizes = ndimage.sum(body, parts, range(1, count + 1))
    body &= parts == int(np.argmax(sizes)) + 1

    width = np.ptp(np.nonzero(body.any(axis=0))[0]) + 1
    solid = ndimage.binary_fill_holes(body)
    depth = ndimage.distance_transform_edt(body & ~white)
    outer = ndimage.distance_transform_edt(solid)
    # Bỏ 1 px sát mép (bị pha với nền trắng).
    frame = body & ~white & (depth > 1) & (outer <= max(4, width * 0.022))
    pixels = rgb[frame]
    if len(pixels) < 150:
        return {"confidence": "none"}
    color, share = dominant(pixels)

    lab = to_lab(pixels)
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = np.degrees(np.arctan2(lab[:, 2], lab[:, 1])) % 360
    warm = (hue > 35) & (hue < 85)
    amber = float(np.mean(warm & (chroma > 22) & (lab[:, 0] > 30) & (lab[:, 0] < 72)))
    dark = float(np.mean(lab[:, 0] < 24))

    result = {
        "frameHex": hex_of(color),
        "name": nearest_name(color),
        "amberShare": round(amber, 3),
        "darkShare": round(dark, 3),
        "pattern": "tortoise" if amber > 0.15 and dark > 0.15 else "solid",
        "share": round(float(share), 3),
        "whiteBorder": round(float(border.mean()), 3),
        "confidence": "high" if border.mean() > 0.9 and share > 0.35 else "low",
    }
    if is_sunglasses:
        lens = rgb[body & (outer > width * 0.05)]
        if len(lens) > 150:
            tint, _ = dominant(lens)
            result |= {"lensHex": hex_of(tint), "lensName": lens_name(tint)}
    return result


def contact_sheet(products: list[dict], images: list[Image.Image], rows: dict) -> None:
    cell_w, cell_h, columns = 190, 150, 10
    sheet = Image.new("RGB", (cell_w * columns, cell_h * -(-len(products) // columns)), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("arial.ttf", 12)
    for i, (product, image) in enumerate(zip(products, images)):
        x, y = i % columns * cell_w, i // columns * cell_h
        row = rows[product["sku"].removeprefix("AMZ-")]
        thumb = image.copy()
        thumb.thumbnail((120, 100))
        sheet.paste(thumb, (x + 4, y + 4))
        if "frameHex" in row:
            draw.rectangle((x + 130, y + 8, x + 180, y + 48), fill=row["frameHex"], outline="black")
        if "lensHex" in row:
            draw.rectangle((x + 130, y + 54, x + 180, y + 80), fill=row["lensHex"], outline="black")
        mark = "" if row["confidence"] == "high" else " (?)"
        tortoise = " ĐM" if row.get("pattern") == "tortoise" else ""
        draw.text((x + 4, y + 108), f"{i}. {row.get('name', '-')}{tortoise}{mark}", fill="black", font=font)
        color = product["variants"][0]["color"]
        detail = "" if color == "Theo hình ảnh" else f"tên ghi: {color}"
        lens = f"tròng {row['lensName']} " if "lensName" in row else ""
        draw.text((x + 4, y + 124), lens + detail, fill="#555", font=font)
    sheet.save(SHEET)


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    products = json.loads((HERE / "products-amazon.json").read_text(encoding="utf-8"))["products"]
    with ThreadPoolExecutor(8) as pool:
        images = list(pool.map(load, products))
    rows = {
        p["sku"].removeprefix("AMZ-"): analyse(image.copy(), p["category"] != "Gọng kính")
        for p, image in zip(products, images)
    }
    (HERE / "frame_colors.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    contact_sheet(products, images, rows)
    known = [(p["variants"][0]["color"], rows[p["sku"].removeprefix("AMZ-")]) for p in products
             if p["variants"][0]["color"] != "Theo hình ảnh"]
    for color, row in known:
        print(color, "->", row.get("name"), row.get("pattern"), row["confidence"])
    values = list(rows.values())
    print({c: sum(r["confidence"] == c for r in values) for c in ("high", "low", "none")})


if __name__ == "__main__":
    main()
