BEGIN;
UPDATE ps_products SET material = 'Nhựa', material_type = 'PLASTIC',
  description = replace(description, 'chất liệu: theo ảnh', 'chất liệu: mặc định (tên không ghi)'), updated_at = now() WHERE sku = 'AMZ-B0927C6CK2';
UPDATE ps_product_variants v SET color = d.color, color_hex = d.hex, updated_at = now() FROM (VALUES
  ('AMZ-B0927C6CK2-M', 'Vàng · tròng hồng', '#C9A646'),
  ('AMZ-B0927C6CK2-R1', 'Đen · tròng xám (tham khảo)', '#1A1A1A'),
  ('AMZ-B0927C6CK2-R2', 'Đồi mồi · tròng nâu (tham khảo)', '#7B4A2A'),
  ('AMZ-B0927C6CK2-R3', 'Mật ong · tròng xanh G15 (tham khảo)', '#C67A44'),
  ('AMZ-B0927C6CK2-R4', 'Trong suốt · tròng xám (tham khảo)', '#E8E8E8')
) AS d(sku, color, hex) WHERE v.sku_variant = d.sku;
UPDATE ps_products SET frame_shape = 'SQUARE',
  description = replace(description, 'Dáng gọng: theo ảnh', 'Dáng gọng: mặc định (tên không ghi)'), updated_at = now() WHERE sku = 'AMZ-B08KD6NL46';
COMMIT;
