"""Lấy danh sách ảnh mọi góc chụp của kính trong Amazon Reviews 2023 (McAuley Lab).

Đọc file danh mục 18 GB qua mạng theo nhiều đoạn song song, không lưu file đó; chỉ ghi link ảnh của
các sản phẩm có trong `ml/recommendation/data/amazon/items.parquet`.

  .venv/Scripts/python.exe ../../infra/seed/amazon/fetch_image_lists.py   # từ ml/recommendation
"""

import json
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/meta_categories/meta_Clothing_Shoes_and_Jewelry.jsonl"
DATA = Path(__file__).resolve().parents[3] / "ml/recommendation/data/amazon"
SIZE = 17_960_532_903
PARTS, WORKERS = 48, 6
KEYS = (b"Eyewear", b"Sunglasses", b"Eyeglass")


def read_part(index: int) -> list[dict]:
    """Các dòng bắt đầu trong đoạn thứ `index`; đứt mạng thì đọc tiếp từ chỗ dở."""
    start, end = SIZE * index // PARTS, SIZE * (index + 1) // PARTS
    position = max(start - 1, 0)  # lùi một byte để biết đoạn có bắt đầu đúng đầu dòng không
    skip_first, rows, failures = start > 0, [], 0
    while position < end:
        try:
            request = urllib.request.Request(URL, headers={"Range": f"bytes={position}-", "User-Agent": "python-urllib"})
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status != 206:
                    raise OSError("máy chủ không trả đúng đoạn")
                for line in response:
                    if not line.endswith(b"\n") and position + len(line) < SIZE:
                        raise OSError("đứt giữa dòng")
                    position += len(line)
                    if skip_first:
                        skip_first = False
                    elif any(k in line for k in KEYS):
                        item = json.loads(line)
                        rows.append({"parent_asin": item["parent_asin"], "images": json.dumps(item.get("images") or [])})
                    if position >= end:
                        break
            failures = 0
        except (OSError, ValueError) as error:
            failures += 1
            if failures > 8:
                raise RuntimeError(f"đoạn {index} hỏng: {error}") from error
            time.sleep(3 * failures)
    return rows


def main() -> None:
    wanted = set(pd.read_parquet(DATA / "items.parquet", columns=["parent_asin"]).parent_asin)
    rows, started = [], time.time()
    with ProcessPoolExecutor(WORKERS) as pool:
        for done, part in enumerate(pool.map(read_part, range(PARTS)), 1):
            rows += [r for r in part if r["parent_asin"] in wanted]
            print(f"{done}/{PARTS} đoạn, {len(rows)} kính, {time.time() - started:.0f}s", flush=True)
    pd.DataFrame(rows).drop_duplicates("parent_asin").to_parquet(DATA / "image_lists.parquet", index=False)


if __name__ == "__main__":
    main()
