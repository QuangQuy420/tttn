-- Hiện lại các màu "(tham khảo)" mà one_color.sql đã ẩn.
BEGIN;
UPDATE ps_product_variants SET deleted_at = NULL, updated_at = now()
WHERE sku_variant ~ '^AMZ-.*-R[0-9]$' AND deleted_at = '2026-12-19 00:00:00+07';
COMMIT;
