"""Mô tả kính Amazon: chỉ còn tên sản phẩm dịch sang tiếng Việt (descriptions_vi.txt).

Phần nguồn gốc và ghi chú (số đo ước lượng, giá quy đổi, màu tham khảo...) chuyển sang products_provenance.csv.
Ghi descriptions_vi.sql và revert_descriptions_vi.sql, chạy bằng psql. Kính đã lưu trữ chưa dịch thì giữ nguyên.
"""

import csv
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SQL = "select sku, name, status, description from ps_products where sku like 'AMZ-%' order by sku"
LONG = ". Đánh giá trên Amazon"


def quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def main() -> None:
    command = ["docker", "exec", "-i", "smart-eyewear-postgres-1", "sh", "-c", 'psql -U "$POSTGRES_USER" -d product_db -At']
    out = subprocess.run(command, input=f"select json_agg(t) from ({SQL}) t", capture_output=True, text=True, encoding="utf-8", check=True).stdout
    products = {p["sku"][4:]: p for p in json.loads(out)}
    if not all(LONG in p["description"] for p in products.values()):
        raise SystemExit("mô tả trong DB đã rút gọn rồi, không tạo lại để khỏi mất bản gốc")
    vi = dict(line.split("|", 1) for line in (HERE / "descriptions_vi.txt").read_text(encoding="utf-8").splitlines())
    live = {a for a, p in products.items() if p["status"] == "PUBLISHED"}
    assert set(vi) == live, (set(vi) ^ live)
    for a, text in vi.items():  # số và mã trong bản dịch phải có trong tên gốc
        title = products[a]["description"].split(LONG)[0]
        source = re.sub(r"\W", "", title).lower()
        odd = [n for n in re.findall(r"\d+", text) if n not in source]
        if odd or products[a]["name"].split()[0].lower() not in text.lower():
            print("xem lại:", a, odd, "|", title, "|", text)
    with (HERE / "products_provenance.csv").open("w", encoding="utf-8-sig", newline="") as f:
        rows = csv.writer(f)
        rows.writerow(["asin", "status", "name", "original_description"])
        rows.writerows([a, p["status"], p["name"], p["description"]] for a, p in products.items())
    row = "UPDATE ps_products SET description = {}, updated_at = now() WHERE sku = {};"
    for name, text in (("descriptions_vi.sql", vi), ("revert_descriptions_vi.sql", {a: products[a]["description"] for a in vi})):
        body = "\n".join(row.format(quote(t), quote("AMZ-" + a)) for a, t in text.items())
        (HERE / name).write_text(f"-- GENERATED bởi build_descriptions_vi.py\nBEGIN;\n{body}\nCOMMIT;\n", encoding="utf-8")
    print(len(vi), "kính")


if __name__ == "__main__":
    main()
