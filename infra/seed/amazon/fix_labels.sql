-- Sửa nhãn theo ảnh sản phẩm, sau khi chủ dự án soát. Chạy lại được. Gỡ bỏ: revert_labels.sql.
BEGIN;
-- Joopin Hippie Round: gọng kim loại vàng; ảnh thử dùng chiếc tròng tím trong ảnh sản phẩm.
UPDATE ps_products SET material = 'Kim loại', material_type = 'METAL',
  description = replace(description, 'chất liệu: mặc định (tên không ghi)', 'chất liệu: theo ảnh'), updated_at = now() WHERE sku = 'AMZ-B0927C6CK2';
UPDATE ps_product_variants v SET color = d.color, color_hex = d.hex, updated_at = now() FROM (VALUES
  ('AMZ-B0927C6CK2-M', 'Vàng · tròng tím', '#C9A646'),
  ('AMZ-B0927C6CK2-R1', 'Bạc · tròng xám (tham khảo)', '#B8B8B8'),
  ('AMZ-B0927C6CK2-R2', 'Đen nhám · tròng nâu (tham khảo)', '#2B2B2D'),
  ('AMZ-B0927C6CK2-R3', 'Vàng hồng · tròng xanh G15 (tham khảo)', '#B76E79'),
  ('AMZ-B0927C6CK2-R4', 'Xám khói · tròng xám (tham khảo)', '#6B6B6B')
) AS d(sku, color, hex) WHERE v.sku_variant = d.sku;
-- TOREGE: tròng chữ nhật (rộng/cao khoảng 1,5).
UPDATE ps_products SET frame_shape = 'RECTANGLE',
  description = replace(description, 'Dáng gọng: mặc định (tên không ghi)', 'Dáng gọng: theo ảnh'), updated_at = now() WHERE sku = 'AMZ-B08KD6NL46';
COMMIT;
