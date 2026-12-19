"""Cắt một phần nhỏ của Taobao UserBehavior (KDD 2018) cho AI 2.

File gốc UserBehavior.csv (~3,5 GB, ~100 triệu dòng, không có header):
    user_id,item_id,category_id,behavior_type,timestamp
    behavior_type: pv (xem) | fav (thích) | cart (bỏ giỏ) | buy (mua)

Script đọc từng khúc (không nạp cả file vào RAM), giữ khoảng --percent % người dùng
(chọn cố định theo user_id % 100, nên chạy lại vẫn ra đúng nhóm người đó), bỏ dòng ngoài
khoảng 25/11–03/12/2017, chỉ giữ người có >= --min-items sản phẩm khác nhau, rồi ghi ra
cùng schema với data/sim/interactions.parquet:
    event_id, user_id, product_id, event_type, occurred_at, source="taobao", context="{}"
Kèm items.csv (item_id -> category_id) để sau này dùng làm "catalog".

Chạy (máy mình hoặc Kaggle Notebook, chỉ cần pandas + pyarrow):
    python sample_taobao.py --csv UserBehavior.csv --out data/taobao --percent 1
    # đọc thẳng file .zip cũng được: --csv userbehavior.zip
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

COLUMNS = ["user_id", "item_id", "category_id", "behavior_type", "timestamp"]
SCHEMA = pa.schema([  # giống INTERACTIONS_SCHEMA trong recsys/common.py
    ("event_id", pa.string()), ("user_id", pa.string()), ("product_id", pa.string()),
    ("event_type", pa.string()), ("occurred_at", pa.timestamp("us", tz="UTC")),
    ("source", pa.string()), ("context", pa.string()),
])
EVENT_TYPE = {"pv": "VIEW", "fav": "LIKE", "cart": "ADD_TO_CART", "buy": "PURCHASE"}
START = pd.Timestamp("2017-11-25", tz="UTC").value // 10**9
END = pd.Timestamp("2017-12-04", tz="UTC").value // 10**9  # hết ngày 03/12


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--csv", required=True, help="UserBehavior.csv hoặc file .zip chứa nó")
    p.add_argument("--out", default="data/taobao")
    p.add_argument("--percent", type=int, default=1, help="giữ bao nhiêu %% người dùng (1 = ~10 nghìn người)")
    p.add_argument("--min-items", type=int, default=3, help="giống build_dataset: cần >= 3 sản phẩm")
    p.add_argument("--chunksize", type=int, default=2_000_000)
    args = p.parse_args()

    parts, n_read = [], 0
    reader = pd.read_csv(
        args.csv, header=None, names=COLUMNS, chunksize=args.chunksize,
        dtype={"user_id": "int64", "item_id": "int64", "category_id": "int64",
               "behavior_type": "category", "timestamp": "int64"},
    )
    for chunk in reader:
        n_read += len(chunk)
        keep = (chunk["user_id"] % 100 < args.percent) & chunk["timestamp"].between(START, END - 1)
        parts.append(chunk[keep])
        print(f"đã đọc {n_read:,} dòng, giữ {sum(len(x) for x in parts):,}", flush=True)

    df = pd.concat(parts, ignore_index=True)
    df = df[df["behavior_type"].astype(str).isin(EVENT_TYPE)]
    n_items = df.groupby("user_id")["item_id"].nunique()
    df = df[df["user_id"].isin(n_items[n_items >= args.min_items].index)]
    df = df.sort_values(["timestamp", "user_id", "item_id"], kind="stable").reset_index(drop=True)

    out = pd.DataFrame({
        "event_id": "tb-" + df.index.astype(str),
        "user_id": "tb-u" + df["user_id"].astype(str),
        "product_id": "tb-i" + df["item_id"].astype(str),
        "event_type": df["behavior_type"].astype(str).map(EVENT_TYPE),
        "occurred_at": pd.to_datetime(df["timestamp"], unit="s", utc=True).astype("datetime64[us, UTC]"),
        "source": "taobao",
        "context": "{}",
    })
    out = out.sort_values(["occurred_at", "event_id"], kind="stable")

    dest = Path(args.out)
    dest.mkdir(parents=True, exist_ok=True)
    table = pa.Table.from_pandas(out, schema=SCHEMA, preserve_index=False)
    pq.write_table(table, dest / "interactions.parquet", compression="zstd")
    (df[["item_id", "category_id"]].drop_duplicates("item_id")
       .assign(product_id=lambda x: "tb-i" + x["item_id"].astype(str))
       .to_csv(dest / "items.csv", index=False))

    print("\n== Kết quả ==")
    print(f"người dùng: {out['user_id'].nunique():,} | sản phẩm: {out['product_id'].nunique():,} | sự kiện: {len(out):,}")
    print(out["event_type"].value_counts().to_string())
    print(f"đã ghi {dest / 'interactions.parquet'} và {dest / 'items.csv'}")


if __name__ == "__main__":
    main()
