-- Mỗi kính Amazon chỉ còn màu gốc: ẩn các màu "(tham khảo)". Không xoá dòng nào; gỡ bằng revert_one_color.sql.
BEGIN;
UPDATE ps_product_variants SET deleted_at = '2026-12-19 00:00:00+07', updated_at = now()
WHERE sku_variant ~ '^AMZ-.*-R[0-9]$' AND color LIKE '%(tham khảo)' AND deleted_at IS NULL;
COMMIT;
