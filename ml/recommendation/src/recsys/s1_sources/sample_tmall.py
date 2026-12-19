"""Cắt một phần nhỏ của Tmall Repeat Buyers (cuộc thi IJCAI-15, Alibaba/Tianchi) cho AI 2.

File gốc data_format1/user_log_format1.csv (~1,9 GB, ~55 triệu dòng, có header):
    user_id,item_id,cat_id,seller_id,brand_id,time_stamp,action_type
    time_stamp: MMDD (năm 2014, khoảng 6 tháng trước và đúng ngày 11/11), không có giờ
    action_type: 0 click | 1 thêm giỏ | 2 mua | 3 yêu thích
user_info_format1.csv: user_id,age_range,gender

Giữ khoảng --percent % người dùng (user_id % 100), người có >= --min-items sản phẩm, rồi ghi
cùng schema với data/sim/interactions.parquet (source="tmall"). Vì không có giờ, các sự kiện
trong cùng một ngày giữ thứ tự như trong file gốc (event_id tăng dần). Kèm items.csv và users.csv.

    python sample_tmall.py --log user_log_format1.csv --users user_info_format1.csv --out data/tmall --percent 2
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA = pa.schema([  # giống INTERACTIONS_SCHEMA trong recsys/common.py
    ("event_id", pa.string()), ("user_id", pa.string()), ("product_id", pa.string()),
    ("event_type", pa.string()), ("occurred_at", pa.timestamp("us", tz="UTC")),
    ("source", pa.string()), ("context", pa.string()),
])
EVENT_TYPE = {0: "VIEW", 1: "ADD_TO_CART", 2: "PURCHASE", 3: "LIKE"}
YEAR = 2014


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--log", required=True)
    p.add_argument("--users", required=True)
    p.add_argument("--out", default="data/tmall")
    p.add_argument("--percent", type=int, default=2)
    p.add_argument("--min-items", type=int, default=3)
    p.add_argument("--chunksize", type=int, default=5_000_000)
    args = p.parse_args()

    parts, n_read = [], 0
    for chunk in pd.read_csv(args.log, chunksize=args.chunksize,
                             dtype={"time_stamp": "string", "brand_id": "Int64"}):
        chunk["row"] = range(n_read, n_read + len(chunk))  # thứ tự gốc trong file
        n_read += len(chunk)
        parts.append(chunk[chunk["user_id"] % 100 < args.percent])
        print(f"đã đọc {n_read:,} dòng, giữ {sum(len(x) for x in parts):,}", flush=True)

    df = pd.concat(parts, ignore_index=True)
    df = df[df["action_type"].isin(EVENT_TYPE)]
    n_items = df.groupby("user_id")["item_id"].nunique()
    df = df[df["user_id"].isin(n_items[n_items >= args.min_items].index)]
    df["date"] = pd.to_datetime(str(YEAR) + df["time_stamp"].str.zfill(4), format="%Y%m%d", utc=True)
    df = df.sort_values(["date", "row"], kind="stable").reset_index(drop=True)

    out = pd.DataFrame({
        "event_id": "tm-" + df.index.astype(str).str.zfill(9),  # sort theo chuỗi vẫn đúng thứ tự
        "user_id": "tm-u" + df["user_id"].astype(str),
        "product_id": "tm-i" + df["item_id"].astype(str),
        "event_type": df["action_type"].map(EVENT_TYPE),
        "occurred_at": df["date"].astype("datetime64[us, UTC]"),
        "source": "tmall",
        "context": "{}",
    })

    dest = Path(args.out)
    dest.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(out, schema=SCHEMA, preserve_index=False),
                   dest / "interactions.parquet", compression="zstd")
    (df[["item_id", "cat_id", "seller_id", "brand_id"]].drop_duplicates("item_id")
       .assign(product_id=lambda x: "tm-i" + x["item_id"].astype(str))
       .to_csv(dest / "items.csv", index=False))
    users = pd.read_csv(args.users)
    users = users[users["user_id"].isin(df["user_id"].unique())].drop_duplicates("user_id")
    users.assign(user_id="tm-u" + users["user_id"].astype(str)).to_csv(dest / "users.csv", index=False)

    print("\n== Kết quả ==")
    print(f"người dùng: {out['user_id'].nunique():,} | sản phẩm: {out['product_id'].nunique():,} | sự kiện: {len(out):,}")
    print(f"từ {out['occurred_at'].min():%d/%m/%Y} đến {out['occurred_at'].max():%d/%m/%Y}")
    print(out["event_type"].value_counts().to_string())
    print(f"đã ghi {dest}/interactions.parquet, items.csv, users.csv")


if __name__ == "__main__":
    main()
