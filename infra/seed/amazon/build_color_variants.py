"""Sinh SQL thêm màu cho 200 kính Amazon, từ frame_colors.json + frame_colors_review.json.

- Biến thể 1 (gốc): kính đang ghi "Theo hình ảnh" nhận màu trích từ ảnh; kính mà tên Amazon đã ghi màu
  thì giữ nguyên.
- Thêm 3-4 màu "(tham khảo)": màu thường gặp của chất liệu đó, KHÔNG phải biến thể có trên Amazon.
  AI 2 bỏ qua các màu này (recommendation-service/app/ml/colors.py).
- Kính mát ghi thêm màu tròng sau " · tròng ".

Xuất: color_variants.sql (chạy lại không tạo trùng) và revert_color_variants.sql.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACEHOLDER = "Theo hình ảnh"
NOTE = (
    " Màu đầu tiên là màu gốc (theo tên hoặc ước lượng từ ảnh sản phẩm);"
    " các màu ghi (tham khảo) là màu minh hoạ, không phải biến thể gốc trên Amazon."
)
HEX = {
    "Đen": "#1A1A1A", "Xám khói": "#6B6B6B", "Bạc": "#B8B8B8", "Vàng": "#C9A646", "Vàng hồng": "#B76E79",
    "Hồng nude": "#E8B4A8", "Nâu": "#6B4A35", "Xanh navy": "#1F3A5F", "Xanh dương": "#3A78C2",
    "Đỏ rượu vang": "#7B1E2B", "Cam": "#E07A30", "Trong suốt": "#E8E8E8", "Trắng": "#F2F2F2",
    "Xanh ngọc": "#3FBFAE", "Đồi mồi": "#7B4A2A", "Đồi mồi cam đất": "#B5651D", "Mật ong": "#C67A44",
    "Đen nhám": "#2B2B2D",
}
PLASTIC_EXTRAS = ["Đen", "Đồi mồi", "Mật ong", "Trong suốt", "Xanh navy"]
METAL_EXTRAS = ["Vàng", "Bạc", "Đen nhám", "Vàng hồng"]
EXTRA_LENSES = ["xám", "nâu", "xanh G15", "xám"]


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def main() -> None:
    products = json.loads((HERE / "products-amazon.json").read_text(encoding="utf-8"))["products"]
    extracted = json.loads((HERE / "frame_colors.json").read_text(encoding="utf-8"))
    review = json.loads((HERE / "frame_colors_review.json").read_text(encoding="utf-8"))
    updates, inserts, summary = [], [], {}
    for product in products:
        asin = product["sku"].removeprefix("AMZ-")
        original = product["variants"][0]
        is_sunglasses = product["category"] != "Gọng kính"
        auto, fixed = extracted[asin], review.get(asin, {})
        base = original["color"]
        if base == PLACEHOLDER:
            base = fixed.get("name") or auto["name"]
            # Máy đọc đúng tên thì giữ mã màu đo được; sửa bằng mắt thì dùng mã chuẩn của tên đó.
            keep_hex = base == auto["name"] and base in ("Đen", "Xám khói", "Xanh dương", "Nâu", "Hồng nude")
            color_hex = auto["frameHex"] if keep_hex else HEX[base]
            lens = fixed.get("lensName") or auto.get("lensName", "xám")
            color = f"{base} · tròng {lens}" if is_sunglasses else base
            updates.append((original["sku_variant"], color, color_hex))
            summary[base] = summary.get(base, 0) + 1
        is_metal = product["material_type"] in ("METAL", "TITANIUM")
        pool = METAL_EXTRAS if is_metal else PLASTIC_EXTRAS
        same = {base, "Đen nhám" if base == "Đen" else "", "Đồi mồi" if base.startswith("Đồi mồi") else ""}
        extras = [c for c in pool if c not in same][:4]
        for i, name in enumerate(extras):
            lens = f" · tròng {EXTRA_LENSES[i]}" if is_sunglasses else ""
            inserts.append(
                (product["sku"], f"{name}{lens} (tham khảo)", original["size"], f"AMZ-{asin}-R{i + 1}", HEX[name])
            )

    def rows(values) -> str:
        return ",\n".join("  (" + ", ".join(quote(v) for v in row) + ")" for row in values)

    (HERE / "color_variants.sql").write_text(
        "-- GENERATED bởi build_color_variants.py\nBEGIN;\n"
        "UPDATE ps_product_variants v SET color = d.color, color_hex = d.hex, updated_at = now()\n"
        f"FROM (VALUES\n{rows(updates)}\n) AS d(sku, color, hex)\n"
        f"WHERE v.sku_variant = d.sku AND v.color = {quote(PLACEHOLDER)};\n\n"
        "INSERT INTO ps_product_variants (product_id, color, size, extra_price, sku_variant, color_hex, quantity)\n"
        f"SELECT p.id, d.color, d.size, 0, d.sku_variant, d.hex, 20\nFROM (VALUES\n{rows(inserts)}\n"
        ") AS d(sku, color, size, sku_variant, hex)\nJOIN ps_products p ON p.sku = d.sku\n"
        "ON CONFLICT DO NOTHING;\n\n"
        f"UPDATE ps_products SET description = description || {quote(NOTE)}\n"
        "WHERE sku LIKE 'AMZ-%' AND description NOT LIKE '%(tham khảo)%';\nCOMMIT;\n",
        encoding="utf-8", newline="\n",
    )
    (HERE / "revert_color_variants.sql").write_text(
        "-- GENERATED bởi build_color_variants.py. Trả 200 kính Amazon về một màu như trước.\nBEGIN;\n"
        "UPDATE ps_product_variants SET deleted_at = now() WHERE sku_variant ~ '^AMZ-.*-R[0-9]$';\n"
        f"UPDATE ps_product_variants SET color = {quote(PLACEHOLDER)}, color_hex = NULL WHERE sku_variant IN (\n"
        + ",\n".join("  " + quote(u[0]) for u in updates)
        + f"\n);\nUPDATE ps_products SET description = replace(description, {quote(NOTE)}, '') WHERE sku LIKE 'AMZ-%';\nCOMMIT;\n",
        encoding="utf-8", newline="\n",
    )
    print(len(updates), "màu gốc;", len(inserts), "màu tham khảo;", sorted(summary.items(), key=lambda x: -x[1]))


if __name__ == "__main__":
    main()
