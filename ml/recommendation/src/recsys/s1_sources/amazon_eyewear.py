"""Lọc sản phẩm kính (Sunglasses & Eyewear, Eyeglasses) từ Amazon Reviews 2023 (McAuley Lab),
category Clothing_Shoes_and_Jewelry, đọc dạng stream (không lưu file gốc 46 GB)."""
import json, re, sys, subprocess, csv
from pathlib import Path
import pandas as pd, pyarrow as pa, pyarrow.parquet as pq

BASE = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/"
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
KEYS = ("Eyewear", "Sunglasses", "Eyeglass")

def stream(url):
    p = subprocess.Popen(["curl", "-sS", "-L", "--retry", "5", url], stdout=subprocess.PIPE, bufsize=1 << 24)
    yield from p.stdout
    p.wait()

items, n = [], 0
for line in stream(BASE + "meta_categories/meta_Clothing_Shoes_and_Jewelry.jsonl"):
    n += 1
    if n % 1_000_000 == 0: print(f"meta {n:,} dòng, kính {len(items):,}", flush=True)
    if b"Eyewear" not in line and b"Sunglasses" not in line and b"Eyeglass" not in line: continue
    m = json.loads(line); cats = m.get("categories") or []
    path = " > ".join(cats)
    if not any(k in path for k in KEYS): continue
    if "Accessories" in (cats[-1] if cats else "") and "Eyewear" in cats[-1]: pass
    d = m.get("details") or {}
    imgs = m.get("images") or []
    items.append({
        "parent_asin": m["parent_asin"], "title": m.get("title"), "store": m.get("store"),
        "price": m.get("price"), "average_rating": m.get("average_rating"), "rating_number": m.get("rating_number"),
        "category_path": path, "leaf_category": cats[-1] if cats else None,
        "frame_material": d.get("Frame Material"), "lens_material": d.get("Lens Material"),
        "frame_shape": d.get("Frame Shape") or d.get("Shape"), "department": d.get("Department"),
        "image": (imgs[0].get("large") if imgs else None),
    })
print(f"meta xong: {n:,} dòng, {len(items):,} sản phẩm kính", flush=True)
pd.DataFrame(items).to_csv(OUT / "items.csv", index=False)
asins = {it["parent_asin"] for it in items}

rx = re.compile(rb'"parent_asin": "([^"]+)"')
rows, n = [], 0
for line in stream(BASE + "review_categories/Clothing_Shoes_and_Jewelry.jsonl"):
    n += 1
    if n % 2_000_000 == 0: print(f"review {n:,} dòng, giữ {len(rows):,}", flush=True)
    mm = rx.search(line)
    if not mm or mm.group(1).decode() not in asins: continue
    r = json.loads(line)
    rows.append((r["user_id"], r["parent_asin"], float(r["rating"]), int(r["timestamp"]), bool(r.get("verified_purchase")), int(r.get("helpful_vote") or 0)))
print(f"review xong: {n:,} dòng, giữ {len(rows):,}", flush=True)
df = pd.DataFrame(rows, columns=["user_id", "parent_asin", "rating", "timestamp_ms", "verified_purchase", "helpful_vote"])
df.to_csv(OUT / "ratings.csv", index=False)
df = df.sort_values(["timestamp_ms", "user_id", "parent_asin"], kind="stable").reset_index(drop=True)
out = pd.DataFrame({
    "event_id": "am-" + df.index.astype(str).str.zfill(9),
    "user_id": "am-u" + df["user_id"], "product_id": "am-i" + df["parent_asin"],
    "event_type": "PURCHASE",
    "occurred_at": pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True).astype("datetime64[us, UTC]"),
    "source": "amazon",
    "context": [json.dumps({"rating": r, "verified": v}) for r, v in zip(df["rating"], df["verified_purchase"])],
})
schema = pa.schema([("event_id", pa.string()), ("user_id", pa.string()), ("product_id", pa.string()), ("event_type", pa.string()), ("occurred_at", pa.timestamp("us", tz="UTC")), ("source", pa.string()), ("context", pa.string())])
pq.write_table(pa.Table.from_pandas(out, schema=schema, preserve_index=False), OUT / "interactions.parquet", compression="zstd")
print("== Kết quả ==")
print(f"sản phẩm kính: {len(items):,} | đánh giá: {len(df):,} | người: {df.user_id.nunique():,} | sản phẩm có review: {df.parent_asin.nunique():,}")
print(df.rating.value_counts().sort_index().to_string())
print(pd.Series([it['leaf_category'] for it in items]).value_counts().head(12).to_string())
