BEGIN;
DELETE FROM ps_product_images i USING ps_products p WHERE i.product_id = p.id AND i.kind = 'TRY_ON'
  AND p.sku IN ('AMZ-B07FKQLSN9', 'AMZ-B0BCXNRDY1', 'AMZ-B09323NL7B', 'AMZ-B0B88M1B9M', 'AMZ-B09YTSZ33T');
UPDATE ps_product_variants SET color = 'Hồng nude · tròng nâu', color_hex = '#E8B4A8', updated_at = now() WHERE sku_variant = 'AMZ-B07FKQLSN9-M';
UPDATE ps_products SET description = replace(description, 'Dáng gọng: theo ảnh, vuông bo tròn cỡ lớn', 'Dáng gọng: mặc định (tên không ghi)'), updated_at = now() WHERE sku = 'AMZ-B07FKQLSN9';
UPDATE ps_products SET material = 'Kim loại', material_type = 'METAL',
  description = replace(description, 'chất liệu: theo ảnh', 'chất liệu: mặc định (tên không ghi)'), updated_at = now() WHERE sku = 'AMZ-B09YTSZ33T';
UPDATE ps_product_variants v SET color = d.color, color_hex = d.hex, updated_at = now() FROM (VALUES
  ('AMZ-B09YTSZ33T-R1', 'Vàng · tròng xám (tham khảo)', '#C9A646'),
  ('AMZ-B09YTSZ33T-R2', 'Bạc · tròng nâu (tham khảo)', '#B8B8B8'),
  ('AMZ-B09YTSZ33T-R3', 'Vàng hồng · tròng xanh G15 (tham khảo)', '#B76E79')
) AS d(sku, color, hex) WHERE v.sku_variant = d.sku;
COMMIT;
