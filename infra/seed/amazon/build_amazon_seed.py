"""Chọn ~200 kính thật từ Amazon Reviews 2023 và ghi ra file seed cho product-service.

Nguồn: Amazon Reviews 2023 (Hou et al., McAuley Lab), file đã lọc
ml/recommendation/data/amazon/items.parquet. Chạy từ gốc repo:

    ml/recommendation/.venv/Scripts/python.exe infra/seed/amazon/build_amazon_seed.py

Ghi (cùng thư mục): products-amazon.json (đúng schema của infra/seed/products.json, nạp bằng
dist/seed.js, xem README.md), products-amazon.csv (bảng kiểm: giá trị nào CÓ SẴN, giá trị nào
SUY RA), delete_amazon_products.sql. Chạy lại cho ra đúng kết quả cũ (không ngẫu nhiên).

THẬT: tên, hãng (store), giá USD, ảnh, điểm/số đánh giá, loại kính, department.
SUY RA: dáng gọng / chất liệu khi Amazon để trống (gần như luôn vậy), giới tính khi tên ghi cả
nam lẫn nữ, số đo (giá trị điển hình theo dáng), màu khi tên không ghi, tồn kho.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "infra" / "scripts"))
gen = __import__("importlib").import_module("generate-seed-products")  # cùng bảng số đo / face_shapes

N_PER_CATEGORY = 100
MAX_PER_BRAND = 6
MIN_PRICE_USD = 5.0
USD_TO_VND = 25_000  # tỉ giá cố định
STOCK = 20

CATEGORY = {"Eyewear Frames": "Gọng kính", "Sunglasses": "Kính mát"}
# Bỏ phụ kiện, trẻ em, kính đọc sách, đồ hoá trang, bảo hộ, gói nhiều chiếc.
SKIP = re.compile(
    r"\bclip|glass(es)? cases?\b|accessor|leash|\brings\b|bundle|care kit|^test\b|myopia|nearsighted|replacement|lens(es)? for|strap|cleaner|cleaning|retainer|holder|chain"
    r"|\bkids?\b|\bchild(ren)?s?\b|toddler|\bbab(y|ies)\b|infant|\bboys?\b|\bgirls?\b|junior|youth|teen"
    r"|reading|readers?\b|magnif|bifocal|goggle|safety|fit[- ]?over|over (the )?glasses|over prescription|wear over"
    r"|heart|party|costume|novelty|halloween|cosplay|\b\d+[- ]?(pack|pairs?|pcs|pieces?)\b|pack of|\bset of\b|bulk|dozen"
    r"|ski\b|swim|sleep|3d glasses|camera|bluetooth|nose pads?|screws?|\bparts?\b|eclipse|welding|color ?blind",
    re.I,
)
KIDS_DEPARTMENT = re.compile(r"girl|boy|child|baby|kid", re.I)

# Dáng đặc trưng (theo thứ tự ưu tiên), rồi dáng cơ bản (từ xuất hiện sớm nhất trong tên).
SPECIFIC_SHAPES = [
    ("CAT_EYE", r"cat[- ]?eyes?\b|butterfly"),
    ("AVIATOR", r"aviators?\b|\bpilot\b|navigator"),
    ("RIMLESS", r"rimless|half[- ]?(frame|rim)|frameless"),
    ("WAYFARER", r"wayfarers?\b|clubmasters?\b|browline|horn(ed)?[- ]?rim|\bnerd"),
]
BASIC_SHAPES = [
    ("ROUND", r"\bround\b|circle|circular"),
    ("RECTANGLE", r"rectang(le|ular)|narrow"),
    ("SQUARE", r"\bsquared?\b|geometric|polygon|hexagon|octagon|flat top"),
    ("OVAL", r"\boval\b"),
]
MATERIALS = [
    ("TITANIUM", r"titanium"),
    ("TR90", r"\btr[- ]?90\b|grilamid"),
    ("ACETATE", r"acetate|\bzyl\b"),
    ("MIXED", r"composite|metal.*plastic|plastic.*metal"),
    ("METAL", r"metal|stainless|alumi|\bsteel\b|alloy|\bal-mg\b"),
    ("PLASTIC", r"plastic|polycarbonate|nylon|propionate|\(?pc\)?$|rubber|injected"),
]
# Chất liệu mặc định khi cả Amazon lẫn tên đều không nói gì (theo dáng).
DEFAULT_MATERIAL = {"AVIATOR": "METAL", "RIMLESS": "METAL"}
COLORS = [
    ("TRT", r"tortoise|havana|leopard"), ("RGD", r"rose gold"), ("CLR", r"crystal|transparent|clear frame"),
    ("BLK", r"\bblack\b"), ("GLD", r"\bgold(en)?\b"), ("SLV", r"\bsilver\b"), ("GRY", r"\bgr[ae]y\b|gunmetal"),
    ("NVY", r"\bnavy\b|\bblue\b(?! (light|ray|block))"), ("WIN", r"burgundy|\bred\b|\bwine\b"), ("NUD", r"\bpink\b|\bnude\b"),
]
UNKNOWN_COLOR = ("Theo hình ảnh", None)


def text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def first_match(table, value: str) -> str | None:
    return next((name for name, rx in table if re.search(rx, value, re.I)), None)


def frame_shape(title: str, amazon: str) -> tuple[str | None, str]:
    for value, source in ((amazon, "có sẵn"), (title, "suy ra từ tên")):
        shape = first_match(SPECIFIC_SHAPES, value)
        if shape is None:
            hits = [(m.start(), name) for name, rx in BASIC_SHAPES if (m := re.search(rx, value, re.I))]
            shape = min(hits)[1] if hits else ("SQUARE" if re.search("oversized", value, re.I) else None)
        if shape:
            return shape, source
    return None, "mặc định (tên không ghi)"


def material(title: str, amazon: str, shape: str) -> tuple[str, str]:
    if found := first_match(MATERIALS, amazon):
        return found, "có sẵn"
    if found := first_match(MATERIALS, title):
        return found, "suy ra từ tên"
    return DEFAULT_MATERIAL.get(shape, "PLASTIC"), "mặc định (tên không ghi)"


def gender(title: str, department: str) -> tuple[str, str]:
    women = re.search(r"\b(wom[ae]n'?s?|womens|lad(y|ies))\b", title, re.I)
    men = re.search(r"\b(m[ae]n'?s?|mens)\b", title, re.I)
    if (women and men) or re.search("unisex", title, re.I):
        return "UNISEX", "suy ra từ tên"
    dep = department.lower()
    if "unisex" in dep:
        return "UNISEX", "có sẵn"
    if "wom" in dep:
        return "FEMALE", "có sẵn"
    if dep.startswith("men"):
        return "MALE", "có sẵn"
    if women or men:
        return ("FEMALE" if women else "MALE"), "suy ra từ tên"
    return "UNISEX", "mặc định (không ghi)"


def slugify(value: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")


def shorten(title: str, limit: int = 90) -> str:
    title = re.sub(r"\s+", " ", title).strip(" ,-")
    return title if len(title) <= limit else title[:limit].rsplit(" ", 1)[0].rstrip(" ,-&(/")


def measurements(shape: str) -> dict[str, int]:
    """Cỡ M điển hình của dáng (bảng của generate-seed-products.py), không có phần ngẫu nhiên."""
    lens, bridge = gen.BASE_LENS_WIDTH[shape], gen.BASE_BRIDGE_WIDTH[shape]
    return {"lens_width_mm": lens, "bridge_width_mm": bridge, "temple_length_mm": 140, "frame_width_mm": 2 * lens + bridge + 8}


def select(items: pd.DataFrame) -> pd.DataFrame:
    df = items[items["leaf_category"].isin(CATEGORY)].dropna(subset=["price", "image", "store", "title"]).copy()
    df = df[(df["price"] >= MIN_PRICE_USD) & df["image"].str.startswith("https://m.media-amazon.com/")]
    df = df[~df["title"].map(lambda t: bool(SKIP.search(t))) & ~df["department"].map(lambda d: bool(KIDS_DEPARTMENT.search(text(d))))]
    df["title_key"] = df["title"].map(slugify)
    df["brand_key"] = df["store"].map(slugify)  # "Livhò" và "livho" là một hãng
    df = df.sort_values(["rating_number", "parent_asin"], ascending=[False, True]).drop_duplicates("title_key")
    taken: dict[str, int] = {}
    counts = dict.fromkeys(CATEGORY, 0)
    rows = []
    # Xen kẽ hai loại để trần số lượng mỗi hãng chia đều.
    queues = {c: iter(df[df["leaf_category"] == c].itertuples()) for c in CATEGORY}
    while any(counts[c] < N_PER_CATEGORY for c in CATEGORY):
        for c in CATEGORY:
            if counts[c] >= N_PER_CATEGORY:
                continue
            row = next(r for r in queues[c] if taken.get(r.brand_key, 0) < MAX_PER_BRAND)
            taken[row.brand_key] = taken.get(row.brand_key, 0) + 1
            counts[c] += 1
            rows.append(row.Index)
    return df.loc[rows]


def product_of(r, shape: str, shape_src: str, face_fit: dict, brand_names: dict) -> tuple[dict, dict]:
    """Một dòng của items.parquet -> sản phẩm đúng schema seed, và dòng bảng kiểm."""
    mat, mat_src = material(r.title, text(r.frame_material), shape)
    sex, sex_src = gender(r.title, text(r.department))
    color_code = first_match(COLORS, r.title)
    color, color_hex = gen.PALETTE[color_code] if color_code else UNKNOWN_COLOR
    brand = brand_names.setdefault(slugify(r.store), r.store.strip())
    sku, name = f"AMZ-{r.parent_asin}", shorten(r.title)
    price = round(r.price * USD_TO_VND / 1000) * 1000
    description = (
        f"{re.sub(chr(92) + 's+', ' ', r.title).strip()}. Đánh giá trên Amazon: {r.average_rating:.1f}/5 ({r.rating_number:,} lượt). "
        f"Nguồn: Amazon Reviews 2023 (Hou et al., McAuley Lab), ASIN {r.parent_asin}. "
        f"Dáng gọng: {shape_src}; chất liệu: {mat_src}; số đo: ước lượng theo dáng. "
        f"Giá quy đổi từ {r.price:.2f} USD (1 USD = {USD_TO_VND:,} VND)."
    )
    dims = measurements(shape)
    product = {
        "sku": sku, "name": name, "slug": f"{slugify(name)[:80].strip('-')}-{r.parent_asin.lower()}",
        "description": description, "brand": brand, "category": CATEGORY[r.leaf_category],
        "frame_shape": shape, "face_shapes": face_fit[shape], "gender_target": sex,
        "material": gen.MATERIAL_LABEL_VI[mat], "material_type": mat, **dims,
        "base_price": price, "status": "PUBLISHED",
        "variants": [{"color": color, "color_hex": color_hex, "size": "M", "extra_price": 0, "sku_variant": f"{sku}-M", "stock": STOCK}],
        "images": [{"image_url": r.image, "is_thumbnail": True, "sort_order": 0, "kind": "GALLERY"}],
    }
    audit = {
        "asin": r.parent_asin, "sku": sku, "title": r.title, "brand": brand, "category": r.leaf_category,
        "price_usd": r.price, "price_vnd": price, "rating": r.average_rating, "rating_number": r.rating_number,
        "department": text(r.department), "gender_target": sex, "gender_source": sex_src,
        "frame_shape": shape, "frame_shape_source": shape_src, "material_type": mat, "material_source": mat_src,
        "color": color, "color_source": "suy ra từ tên" if color_code else "không rõ", "measurements": "ước lượng", "image": r.image,
    }
    return product, audit


def main() -> None:
    items = pd.read_parquet(REPO / "ml" / "recommendation" / "data" / "amazon" / "items.parquet")
    chosen = select(items)
    shapes = [frame_shape(r.title, text(r.frame_shape)) for r in chosen.itertuples()]
    default_shape = pd.Series([s for s, _ in shapes if s]).mode()[0]
    face_fit = gen.load_face_fit()
    existing = json.loads((REPO / "infra" / "seed" / "products.json").read_text(encoding="utf-8"))
    brand_names = {slugify(b["name"]): b["name"] for b in existing["brands"]}
    brand_names |= {"vogue": "Vogue Eyewear"}

    products, audit = [], []
    for r, (shape, shape_src) in zip(chosen.itertuples(), shapes):
        shape = shape or default_shape
        product, row = product_of(r, shape, shape_src, face_fit, brand_names)
        products.append(product)
        audit.append(row)

    used = list(dict.fromkeys(p["brand"] for p in products))
    old = {b["name"] for b in existing["brands"]}
    seed = {
        "$comment": "GENERATED by infra/seed/amazon/build_amazon_seed.py. Nguồn: Amazon Reviews 2023 (McAuley Lab).",
        "brands": [{"name": b} for b in used],
        "categories": [c for c in existing["categories"] if c["name"] in CATEGORY.values()],
        "products": products,
    }
    (HERE / "products-amazon.json").write_text(json.dumps(seed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    table = pd.DataFrame(audit)
    table.to_csv(HERE / "products-amazon.csv", index=False, encoding="utf-8-sig", lineterminator="\n")

    def sql_list(values) -> str:
        return ",\n  ".join("'" + v.replace("'", "''") + "'" for v in values)

    new_brands = sorted(b for b in used if b not in old)
    (HERE / "delete_amazon_products.sql").write_text(
        "-- GENERATED by build_amazon_seed.py. Xoá CHỈ các sản phẩm Amazon trong products-amazon.json\n"
        "-- (variant/ảnh/wishlist/review xoá theo ON DELETE CASCADE) và các hãng do lần nạp này tạo mà không còn sản phẩm.\n"
        "-- Giỏ hàng / đơn hàng đã trỏ tới các sản phẩm này sẽ không tra được nữa. Xem README.md.\nBEGIN;\n"
        f"DELETE FROM ps_products WHERE sku IN (\n  {sql_list(p['sku'] for p in products)}\n);\n"
        f"DELETE FROM ps_brands b WHERE b.name IN (\n  {sql_list(new_brands)}\n) AND NOT EXISTS (SELECT 1 FROM ps_products p WHERE p.brand_id = b.id);\n"
        "COMMIT;\n", encoding="utf-8")
    print(f"{len(products)} sản phẩm, {len(used)} hãng ({len(new_brands)} mới), dáng mặc định {default_shape}")
    for col in ("category", "frame_shape", "frame_shape_source", "material_type", "material_source", "gender_target", "gender_source", "color"):
        print(table[col].value_counts().to_dict())
    print(table["price_vnd"].describe().round().to_dict())


if __name__ == "__main__":
    main()
