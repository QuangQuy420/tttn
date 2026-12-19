"""Tải ảnh mọi góc chụp, tìm ảnh chính diện và tách nền: cho kính chưa có ảnh thử kính, hoặc cho kính dự phòng.

Kết quả tự động nằm ở thư mục tạm và một bảng ảnh để xem bằng mắt; ảnh được chọn ghi trong
`tryon_angles.json` ({"asin": số thứ tự ảnh}) rồi `--apply` mới chép vào web.

Chạy từ ml/recommendation, sau fetch_image_lists.py:
  .venv/Scripts/python.exe ../../infra/seed/amazon/pick_frontal_images.py products
  .venv/Scripts/python.exe ../../infra/seed/amazon/pick_frontal_images.py candidates
"""

import io
import json
import shutil
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_amazon_seed import CATEGORY, KIDS_DEPARTMENT, MIN_PRICE_USD, SKIP, frame_shape, slugify, text  # noqa: E402
from build_tryon_cutouts import HERE, OUT, ROOT, cut_out  # noqa: E402

DATA = ROOT / "ml/recommendation/data/amazon"
ANGLES = DATA / "images_angles"
DRAFTS = DATA / "cutout_drafts"
CHOSEN = HERE / "tryon_angles.json"
MAX_IMAGES = 9
OUTLINED = ["B07FKQLSN9", "B0BCXNRDY1", "B09323NL7B", "B0B88M1B9M", "B09YTSZ33T", "B0924XVXYK", "B0932BTYTY", "B0936G9V3D"]  # build_tryon_outlined.py
CANDIDATES_PER_SLOT = 6


def missing() -> dict[str, dict]:
    listing = json.loads((HERE / "tryon_cutouts.json").read_text(encoding="utf-8"))
    have = set(listing["cutouts"]) | set(listing["mirrored"])
    have |= set(OUTLINED)
    have |= set(json.loads(CHOSEN.read_text())) if CHOSEN.exists() else set()
    products = json.loads((HERE / "products-amazon.json").read_text(encoding="utf-8"))["products"]
    return {p["sku"][4:]: p for p in products if p["sku"][4:] not in have}


def candidates() -> list[str]:
    """Kính ngoài danh sách 200, cùng loại và dáng với kính còn thiếu ảnh, nhiều đánh giá nhất trước."""
    products = json.loads((HERE / "products-amazon.json").read_text(encoding="utf-8"))["products"]
    taken, names = {p["sku"][4:] for p in products}, {slugify(p["name"]) for p in products}
    need: dict[tuple[str, str], int] = {}
    for p in missing().values():
        key = (p["category"], p["frame_shape"])
        need[key] = need.get(key, 0) + CANDIDATES_PER_SLOT
    df = pd.read_parquet(DATA / "items.parquet").dropna(subset=["price", "image", "store", "title"])
    df = df[df.leaf_category.isin(CATEGORY) & (df.price >= MIN_PRICE_USD) & ~df.parent_asin.isin(taken)]
    df = df.sort_values(["rating_number", "parent_asin"], ascending=[False, True])
    chosen, brands = [], {}
    for r in df.itertuples():
        shape, _ = frame_shape(r.title, text(r.frame_shape))
        key, name, brand = (CATEGORY[r.leaf_category], shape), slugify(r.title), slugify(r.store)
        if need.get(key, 0) <= 0 or name in names or brands.get(brand, 0) >= 12:
            continue
        if SKIP.search(r.title) or KIDS_DEPARTMENT.search(text(r.department)):
            continue
        need[key] -= 1
        names.add(name)
        brands[brand] = brands.get(brand, 0) + 1
        chosen.append(r.parent_asin)
    return chosen


def download(job: tuple[Path, str]) -> int:
    path, url = job
    if path.exists():
        return path.stat().st_size
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            raw = r.read()
        Image.open(io.BytesIO(raw)).convert("RGB").save(path, quality=95)
        return len(raw)
    except Exception as error:  # ảnh đã bị gỡ khỏi Amazon
        print("bỏ", path.name, error)
        return 0


def attempt(path: Path):
    try:
        return cut_out(path)
    except Exception as error:  # ảnh quá khác thường (hộp, người mẫu, bảng số đo)
        return path.stem, None, f"lỗi: {error}"


def apply() -> None:
    """Chép ảnh đã chọn vào web và ghi lại tryon_images.sql cho mọi ảnh thử kính đang có."""
    chosen = json.loads(CHOSEN.read_text())
    for asin, index in chosen.items():
        shutil.copyfile(DRAFTS / f"{asin}__{index}.png", OUT / f"{asin}.png")  # rồi chép vào cutouts_raw, chạy fix_bridges.py
    from build_tryon_frontal import CHOSEN as FRONTAL  # ảnh thẳng tìm được sau, thay ảnh dựng đối xứng

    listing = json.loads((HERE / "tryon_cutouts.json").read_text(encoding="utf-8"))
    listing["mirrored"] = [a for a in listing["mirrored"] if a not in FRONTAL and a not in OUTLINED]
    listing["cutouts"] = [*listing["cutouts"], *(a for a in FRONTAL if a not in listing["cutouts"])]
    rows = [(a, f"{a}.png") for a in [*listing["cutouts"], *chosen, *OUTLINED]] + [(a, f"mirrored/{a}.png") for a in listing["mirrored"]]
    values = ",\n".join(f"  ('AMZ-{a}', '/products/frames/amazon/{file}')" for a, file in rows)
    (HERE / "tryon_images.sql").write_text(f"""-- GENERATED bởi pick_frontal_images.py --apply. Chạy lại được nhiều lần. Gỡ bỏ: revert_tryon_images.sql.
INSERT INTO ps_product_images (product_id, image_url, is_thumbnail, sort_order, kind)
SELECT p.id, v.url, false, 1, 'TRY_ON'
FROM (VALUES
{values}
) AS v(sku, url)
JOIN ps_products p ON p.sku = v.sku
ON CONFLICT (product_id) WHERE kind = 'TRY_ON' DO UPDATE SET image_url = EXCLUDED.image_url, updated_at = now();
""", encoding="utf-8")
    print(len(rows), "ảnh thử kính")


def main(mode: str) -> None:
    ANGLES.mkdir(exist_ok=True)
    DRAFTS.mkdir(exist_ok=True)
    asins = list(missing()) if mode == "products" else candidates()
    if mode == "products":
        lists = pd.read_parquet(DATA / "image_lists.parquet").set_index("parent_asin").images
    else:  # kính dự phòng: chỉ xét ảnh chính, vì đó cũng là ảnh hiện trong shop
        main_images = pd.read_parquet(DATA / "items.parquet", columns=["parent_asin", "image"]).set_index("parent_asin").image
        lists = main_images.map(lambda url: json.dumps([{"large": url}]))
    jobs = []
    for asin in asins:
        for i, image in enumerate(json.loads(lists.get(asin, "[]"))[:MAX_IMAGES]):
            url = image.get("large") or image.get("hi_res")
            if url and url.startswith("https://m.media-amazon.com/"):
                jobs.append((ANGLES / f"{asin}__{i}.jpg", url))
    with ThreadPoolExecutor(8) as pool:
        sizes = list(pool.map(download, jobs))
    print(f"{len(asins)} kính, {sum(s > 0 for s in sizes)} ảnh, {sum(sizes) / 1e6:.1f} MB", flush=True)

    with ProcessPoolExecutor(5) as pool:
        results = [r for r in pool.map(attempt, [p for p, _ in jobs if p.exists()], chunksize=8) if r[1]]
    cell, columns, rows = (270, 175), 6, 10
    for page in range(0, len(results), columns * rows):
        part = results[page : page + columns * rows]
        sheet = Image.new("RGB", (columns * cell[0], -(-len(part) // columns) * cell[1]), (226, 190, 165))
        draw = ImageDraw.Draw(sheet)
        for k, (name, image, kind) in enumerate(part):
            image.save(DRAFTS / f"{name}.png")
            x, y = k % columns * cell[0], k // columns * cell[1]
            small = image.resize((260, round(260 * image.height / image.width)), Image.LANCZOS)
            sheet.paste(small, (x + 5, y + 24), small)
            draw.text((x + 6, y + 5), f"{name} {kind[6:]}".encode("latin-1", "ignore").decode("latin-1"), fill="black")
        sheet.save(DRAFTS / f"sheet_{mode}_{page // (columns * rows)}.png")
    print(len(results), "ảnh tách được, của", len({r[0].split("__")[0] for r in results}), "kính")


if __name__ == "__main__":
    apply() if sys.argv[1] == "--apply" else main(sys.argv[1])
