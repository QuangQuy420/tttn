"""Bước 2 của amazon_eyewear: quét file review 28 GB, tự nối lại khi mạng đứt (HTTP Range)."""
import json, re, sys, subprocess
from pathlib import Path
import pandas as pd, pyarrow as pa, pyarrow.parquet as pq
URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/review_categories/Clothing_Shoes_and_Jewelry.jsonl"
TOTAL = 27810080533
OUT = Path(sys.argv[1])
items = pd.read_csv(OUT / "items.csv", usecols=["parent_asin"])
asins = set(items["parent_asin"])
rx = re.compile(rb'"parent_asin": "([^"]+)"')
rows, n, offset, buf = [], 0, 0, b""
while offset < TOTAL:
    p = subprocess.Popen(["curl", "-sS", "-L", "-H", f"Range: bytes={offset}-", URL], stdout=subprocess.PIPE)
    while True:
        chunk = p.stdout.read(1 << 22)
        if not chunk: break
        offset += len(chunk)
        buf += chunk
        lines = buf.split(b"\n"); buf = lines.pop()
        for line in lines:
            n += 1
            m = rx.search(line)
            if not m or m.group(1).decode() not in asins: continue
            r = json.loads(line)
            rows.append((r["user_id"], r["parent_asin"], float(r["rating"]), int(r["timestamp"]), bool(r.get("verified_purchase")), int(r.get("helpful_vote") or 0)))
        if n % 2_000_000 < 3000: print(f"review ~{n:,} dòng, {offset/TOTAL:.0%}, giữ {len(rows):,}", flush=True)
    p.wait()
    print(f"kết nối kết thúc tại {offset:,}/{TOTAL:,} byte", flush=True)
if buf.strip():
    n += 1
print(f"review xong: {n:,} dòng, giữ {len(rows):,}", flush=True)
df = pd.DataFrame(rows, columns=["user_id", "parent_asin", "rating", "timestamp_ms", "verified_purchase", "helpful_vote"])
df.to_csv(OUT / "ratings.csv", index=False)
df = df.sort_values(["timestamp_ms", "user_id", "parent_asin"], kind="stable").reset_index(drop=True)
out = pd.DataFrame({
    "event_id": "am-" + df.index.astype(str).str.zfill(9),
    "user_id": "am-u" + df["user_id"], "product_id": "am-i" + df["parent_asin"], "event_type": "PURCHASE",
    "occurred_at": pd.to_datetime(df["timestamp_ms"], unit="ms", utc=True).astype("datetime64[us, UTC]"),
    "source": "amazon",
    "context": [json.dumps({"rating": r, "verified": v}) for r, v in zip(df["rating"], df["verified_purchase"])],
})
schema = pa.schema([("event_id", pa.string()), ("user_id", pa.string()), ("product_id", pa.string()), ("event_type", pa.string()), ("occurred_at", pa.timestamp("us", tz="UTC")), ("source", pa.string()), ("context", pa.string())])
pq.write_table(pa.Table.from_pandas(out, schema=schema, preserve_index=False), OUT / "interactions.parquet", compression="zstd")
print("== Kết quả ==")
print(f"đánh giá: {len(df):,} | người: {df.user_id.nunique():,} | sản phẩm có review: {df.parent_asin.nunique():,}")
print(df.rating.value_counts().sort_index().to_string())
