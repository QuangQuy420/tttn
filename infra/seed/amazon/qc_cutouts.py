"""Chạy các quy tắc trong cutout_qc_rules.md trên mọi kính đang bán, theo đúng thứ tự của shop.

Cần shop đang chạy (http://localhost:8088). Kết quả: qc_report.json, đọc bởi build_review_page.py.
  .venv/Scripts/python.exe ../../infra/seed/amazon/qc_cutouts.py
"""

import json
import urllib.request
from functools import lru_cache

import numpy as np
from PIL import Image
from scipy import ndimage

from build_tryon_cutouts import HERE
from build_tryon_templates import FRAMES, lens_masks
from fix_bridges import RAW

API = "http://localhost:8088/api/products?limit=8&page="  # 8 kính một trang, như trang chủ của shop
REMOVED = {  # đã đối chiếu với ảnh càng mở của cùng sản phẩm
    "B09MFPCTVK": "thanh dưới là càng kính gập phía sau",
    "B0BVG2V2SV": "mảng dưới cầu là càng kính gập phía sau",
    "B07DY9JTRC": "là đường kích thước vẽ trên ảnh",
}


def listing() -> list[dict]:
    load = lambda page: json.loads(urllib.request.urlopen(API + str(page), timeout=30).read())  # noqa: E731
    first = load(1)
    return first["data"] + [p for page in range(2, first["meta"]["totalPages"] + 1) for p in load(page)["data"]]


def to_lab(rgb) -> np.ndarray:
    c = np.asarray(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = c @ np.array([[0.4124, 0.2126, 0.0193], [0.3576, 0.7152, 0.1192], [0.1805, 0.0722, 0.9505]]) / [0.9505, 1, 1.089]
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def bars(alpha: np.ndarray) -> list[int]:
    """Bề dày từng thanh ngang ở giữa hai tròng."""
    middle = alpha.shape[1] // 2
    rows = np.nonzero((alpha[:, middle - 12 : middle + 12] > 60).mean(1) > 0.5)[0]
    return [len(p) for p in np.split(rows, np.nonzero(np.diff(rows) > 1)[0] + 1) if len(p) > 3] if len(rows) else []


@lru_cache(None)
def measure(file: str) -> dict:
    px = np.asarray(Image.open(FRAMES / file).convert("RGBA")).astype(float)
    alpha = px[..., 3].astype(np.uint8)
    left, right = lens_masks(alpha)[:2]
    lens = left | right
    ys, xs = np.nonzero(left)
    height, width = np.ptp(ys) + 1, np.ptp(xs) + 1
    solid = ndimage.binary_closing((alpha > 60) | lens, iterations=4) & ~lens
    rim = []
    for side in (left, right):
        columns = np.nonzero(side.any(0))[0]
        for x in columns[len(columns) // 6 : -len(columns) // 6 : 4]:
            below = solid[np.nonzero(side[:, x])[0].max() + 1 :, x]
            rim.append(np.argmin(below) if not below.all() else len(below))
    frame = px[(alpha > 220) & ~lens][:, :3]
    # Mép trên của cầu: độ dốc ngay hai bên trục giữa. Lật gương một nửa cầu nghiêng tạo ra góc nhọn.
    middle, kink = alpha.shape[1] // 2, 0.0
    tops = [np.argmax(alpha[:, middle + d] > 120) for d in range(-22, 23) if (alpha[:, middle + d] > 120).any()]
    if len(tops) == 45:
        kink = float(np.polyfit(range(19), tops[26:], 1)[0] - np.polyfit(range(19), tops[:19], 1)[0])
    return {"aspect": width / height, "fill": left.sum() / (width * height), "rim": float(np.median(rim)) / height,
            "frame": frame[:: max(1, len(frame) // 4000)], "kink": kink, "bars": bars(alpha)}


def check(product: dict) -> list[list[str]]:
    url = next((i["imageUrl"] for i in product["images"] if i["kind"] == "TRY_ON"), None)
    if url is None:
        return [["R6", "chưa có ảnh thật, đang dùng hình minh hoạ"]]
    file, asin = url.removeprefix("/products/frames/"), product["sku"].removeprefix("AMZ-")
    m, shape, material, found = measure(file), product["frameShape"], product["materialType"], []
    aspect, fill, rim = m["aspect"], m["fill"], m["rim"]
    if file.startswith("amazon/"):
        before = bars(np.asarray(Image.open(RAW / file.removeprefix("amazon/")).convert("RGBA"))[..., 3])
        after = m["bars"]
        if len(after) < len(before) and asin not in REMOVED:
            found.append(["R2", "mất một thanh nối hai tròng so với ảnh cắt ban đầu"])
        if len(before) == len(after) == 2 and abs(after[0] / after[1] / (before[0] / before[1]) - 1) > 0.15:
            found.append(["R3", "tỉ lệ hai thanh cầu đã đổi"])
        if "/mirrored/" in file:
            found.append(["R4", "dựng đối xứng từ nửa gọng, không có ảnh chụp thẳng"])
        if abs(m["kink"]) > 0.55:
            found.append(["R5", "giữa cầu kính bị nhọn"])
    say = lambda text: found.append(["R6", text])  # noqa: E731
    if shape == "ROUND" and (aspect > 1.28 or fill > 0.88):
        say("ghi dáng tròn nhưng tròng không tròn")
    if shape == "SQUARE" and aspect > 1.45:
        say(f"ghi dáng vuông nhưng tròng dài như chữ nhật ({aspect:.2f})")
    if shape == "SQUARE" and aspect < 1.12 and fill < 0.815:
        say("ghi dáng vuông nhưng tròng gần tròn")
    if shape == "RECTANGLE" and aspect < 1.22:
        say("ghi chữ nhật nhưng tròng gần vuông")
    if shape == "OVAL" and (fill > 0.9 or aspect < 1.08):
        say("ghi bầu dục nhưng tròng không giống")
    if shape == "AVIATOR" and fill > 0.88:
        say("ghi phi công nhưng tròng vuông vức")
    real = [v for v in product["variants"] if "(tham khảo)" not in v["color"] and v.get("colorHex")]
    shiny = material in ("METAL", "TITANIUM") or rim < 0.07  # kim loại bóng, màu loá theo đèn chụp
    plain = real and not shiny and not any(k in real[0]["color"].lower() for k in ("đồi mồi", "trong", "mật ong", "hoa"))
    if plain and file.startswith("amazon/"):
        wanted = to_lab([int(real[0]["colorHex"][i : i + 2], 16) for i in (1, 3, 5)])
        distance = np.linalg.norm((to_lab(m["frame"]) - wanted) * [0.5, 1, 1], axis=1)
        if (distance < 26).mean() < 0.15:
            say(f"ghi màu {real[0]['color'].split(' ·')[0]} nhưng gọng trong ảnh màu khác")
    if material in ("PLASTIC", "ACETATE", "TR90") and rim < 0.06:
        found.append(["R7", f"ghi nhựa nhưng viền mảnh như kim loại ({rim:.0%} cao tròng)"])
    if material in ("METAL", "TITANIUM") and rim > 0.115:
        found.append(["R7", f"ghi kim loại nhưng viền dày như nhựa ({rim:.0%} cao tròng)"])
    return found


def main() -> None:
    products = listing()
    assert len({p["id"] for p in products}) == len(products), "danh sách shop bị trùng giữa các trang"
    rows = [{"number": n, "sku": p["sku"], "name": p["name"], "flags": check(p)} for n, p in enumerate(products, 1)]
    (HERE / "qc_report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for rule in ("R2", "R3", "R4", "R5", "R6", "R7"):
        hits = [f"{r['number']}:{r['sku'][4:]}" for r in rows if any(f[0] == rule for f in r["flags"])]
        print(rule, len(hits), " ".join(hits))
    print(sum(bool(r["flags"]) for r in rows), "kính có cờ trên", len(rows))


if __name__ == "__main__":
    main()
