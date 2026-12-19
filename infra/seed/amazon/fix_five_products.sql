-- 5 kính trước đây chỉ có hình minh hoạ: gắn ảnh thử kính thật và sửa nhãn theo ảnh sản phẩm.
-- Chạy lại được. Gỡ bỏ: revert_five_products.sql.
BEGIN;
INSERT INTO ps_product_images (product_id, image_url, is_thumbnail, sort_order, kind)
SELECT p.id, v.url, false, 1, 'TRY_ON' FROM (VALUES
  ('AMZ-B07FKQLSN9', '/products/frames/amazon/B07FKQLSN9.png'),
  ('AMZ-B0BCXNRDY1', '/products/frames/amazon/B0BCXNRDY1.png'),
  ('AMZ-B09323NL7B', '/products/frames/amazon/B09323NL7B.png'),
  ('AMZ-B0B88M1B9M', '/products/frames/amazon/B0B88M1B9M.png'),
  ('AMZ-B09YTSZ33T', '/products/frames/amazon/B09YTSZ33T.png')
) AS v(sku, url) JOIN ps_products p ON p.sku = v.sku
ON CONFLICT (product_id) WHERE kind = 'TRY_ON' DO UPDATE SET image_url = EXCLUDED.image_url, updated_at = now();

-- AkoaDa: gọng nâu trong, nhạt dần về cầu kính (trước ghi "Hồng nude").
UPDATE ps_product_variants SET color = 'Nâu trong · tròng nâu', color_hex = '#C08A68', updated_at = now()
WHERE sku_variant = 'AMZ-B07FKQLSN9-M';
UPDATE ps_products SET description = replace(description, 'Dáng gọng: mặc định (tên không ghi)', 'Dáng gọng: theo ảnh, vuông bo tròn cỡ lớn'), updated_at = now()
WHERE sku = 'AMZ-B07FKQLSN9';

-- YDAOWKN: ảnh cận cảnh là gọng nhựa liền khối, đệm mũi liền gọng; chỉ bản lề là kim loại.
UPDATE ps_products SET material = 'Nhựa', material_type = 'PLASTIC',
  description = replace(description, 'chất liệu: mặc định (tên không ghi)', 'chất liệu: theo ảnh'), updated_at = now()
WHERE sku = 'AMZ-B09YTSZ33T';
UPDATE ps_product_variants v SET color = d.color, color_hex = d.hex, updated_at = now() FROM (VALUES
  ('AMZ-B09YTSZ33T-R1', 'Đồi mồi · tròng xám (tham khảo)', '#7B4A2A'),
  ('AMZ-B09YTSZ33T-R2', 'Mật ong · tròng nâu (tham khảo)', '#C67A44'),
  ('AMZ-B09YTSZ33T-R3', 'Trong suốt · tròng xanh G15 (tham khảo)', '#E8E8E8')
) AS d(sku, color, hex) WHERE v.sku_variant = d.sku;
COMMIT;
