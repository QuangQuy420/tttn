# 200 kính thật từ Amazon Reviews 2023

Nguồn: Amazon Reviews 2023 (Hou et al., McAuley Lab), category Clothing_Shoes_and_Jewelry, đã lọc kính
(`ml/recommendation/data/amazon/items.parquet`). 100 gọng kính + 100 kính mát, nhiều đánh giá nhất,
tối đa 6 sản phẩm mỗi hãng, bỏ phụ kiện / trẻ em / kính đọc sách / gói nhiều chiếc. SKU = `AMZ-<ASIN>`.

| file | nội dung |
|---|---|
| `build_amazon_seed.py` | sinh lại 3 file dưới (không ngẫu nhiên) |
| `products-amazon.json` | file seed, cùng schema với `../products.json` |
| `products-amazon.csv` | bảng kiểm: cột `*_source` cho biết giá trị có sẵn hay suy ra |
| `delete_amazon_products.sql` | gỡ đúng các sản phẩm này (chưa chạy) |

**Thật:** tên, hãng, giá USD, ảnh, điểm và số đánh giá, loại kính, department.
**Suy ra / mặc định:** dáng gọng và chất liệu (Amazon gần như luôn để trống), số đo (điển hình theo dáng),
màu ("Theo hình ảnh" khi tên không ghi), tồn kho (20), giới tính khi tên ghi cả nam và nữ.
Giá: 1 USD = 25.000 VND (cố định). Ảnh thử kính: xem mục cuối.

Nạp (từ `infra/`, chạy lại không tạo trùng):

```bash
docker compose exec -e SEED_FILE_PATH=/infra/seed/amazon/products-amazon.json product-service node dist/seed.js
docker compose exec redis redis-cli DEL rec:catalog:v1
```

Gỡ (từ `infra/`; giỏ/đơn hàng đã trỏ tới các sản phẩm này sẽ không tra được nữa):

```bash
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d product_db' < seed/amazon/delete_amazon_products.sql
docker compose exec redis redis-cli DEL rec:catalog:v1
```

## Màu (thêm 18/12/2026)

| file | nội dung |
|---|---|
| `extract_frame_colors.py` → `frame_colors.json` | màu gọng, màu tròng máy ước lượng từ ảnh |
| `frame_colors_review.json` | 94 kính được sửa bằng mắt, vì máy hay sai với gọng kim loại mảnh, đồi mồi, trong suốt |
| `build_color_variants.py` → `color_variants.sql` | 175 màu gốc + 743 màu "(tham khảo)" |
| `revert_color_variants.sql` | trả về một màu như trước (chưa chạy) |

Màu "(tham khảo)" chỉ để minh hoạ, không có trên Amazon; AI 2 bỏ qua chúng. Nạp lại từ đầu thì chạy
`color_variants.sql` sau bước seed ở trên, rồi xoá `rec:catalog:v1`.

## Ảnh thử kính (thêm 19/12/2026)

| file | nội dung |
|---|---|
| `build_tryon_cutouts.py` | tách nền ảnh chính diện: 34 kính, ảnh thật |
| `build_tryon_mirrored.py` + `tryon_lens_points.json` | ảnh chụp nghiêng: lấy nửa gần máy rồi lật đối xứng: 54 kính. Nửa kia và tỉ lệ rộng/cao là ước lượng |
| `build_tryon_templates.py` | 14 gọng mẫu cho 112 kính còn lại (gọng của kính khác cùng dáng, đổi màu, web ghi "Hình minh hoạ"); đo điểm neo mọi ảnh |
| `tryon_cutouts.json` | kính nào cắt được, kính nào bỏ và vì sao |
| `tryon_images.sql` / `revert_tryon_images.sql` | thêm / gỡ 88 dòng `TRY_ON` |

Chạy ba script đúng thứ tự trên, build lại web, rồi nạp (từ `infra/`):

```bash
docker compose exec -T postgres sh -c 'psql -v ON_ERROR_STOP=1 -U $POSTGRES_USER -d product_db' < seed/amazon/tryon_images.sql
docker compose exec redis redis-cli DEL rec:catalog:v1
```

### Thêm góc chụp và kính thay (19/12/2026)

| file | nội dung |
|---|---|
| `fetch_image_lists.py` | đọc danh mục 18 GB qua mạng (không lưu), lấy link ảnh mọi góc chụp |
| `pick_frontal_images.py` + `tryon_angles.json` | 31 kính có ảnh chính diện ở góc chụp khác; `--apply` ghi lại `tryon_images.sql` (119 ảnh) |
| `build_replacements.py` + `replacement_approved.txt`, `replacement_colors.json`, `untouched_asins.txt` | 76 kính thay, màu gốc ghi theo ảnh |
| `products-amazon-replacements.json` | nạp bằng `dist/seed.js` như file seed ở trên |
| `archive_replaced.sql` / `revert_replacements.sql` | ẩn 76 kính cũ (`ARCHIVED`, không xoá) / hiện lại kính cũ và ẩn kính thay |

Kết quả: 141 ảnh thật chính diện (34 + 31 + 76), 54 dựng đối xứng, 5 kính giữ hình minh hoạ vì đã có người tương tác.
Nạp lại từ đầu: chạy `tryon_images.sql`, nạp `products-amazon-replacements.json`, `archive_replaced.sql`, rồi xoá `rec:catalog:v1`.

## Sửa theo lượt soát của chủ dự án (19/12/2026)

Quy tắc và thứ tự chạy: `cutout_qc_rules.md`. Ảnh cắt chưa sửa cầu nằm ở `ml/recommendation/data/amazon/cutouts_raw`.
Ảnh trước khi sửa: `backups/20261219-bridge`. SQL: `fix_five_products.sql`, `fix_labels.sql`, `tryon_images.sql`; gỡ bằng
`revert_five_products.sql`, `revert_labels.sql`.

## Cập nhật 19/12/2026: 6 kính và mô tả tiếng Việt

- `match_samples.py` sửa 5 kính theo yêu cầu khi soát (Joopin Hippie, YDAOWKN, TOREGE, AIEYEZO, AkoaDa). `fix_bridges.py` ghi lại mọi ảnh từ bản gốc nên sau nó phải chạy `match_samples.py` rồi `build_tryon_templates.py`.
- `descriptions_vi.txt` là tên 200 kính đang bán dịch sang tiếng Việt; `build_descriptions_vi.py` tạo `descriptions_vi.sql` và `revert_descriptions_vi.sql`. Nếu nạp lại seed thì chạy lại `descriptions_vi.sql`.
- `products_provenance.csv` giữ nguyên mô tả dài cũ của 276 kính: ASIN, nguồn, điểm Amazon, phần suy ra hoặc ước lượng, giá quy đổi.
- Bản nháp chưa dùng (17 kính vẽ lại theo ảnh, sửa nhãn 51 kính): `ml/recommendation/data/amazon/drafts_20261219/`.
- `one_color.sql` ẩn mọi màu "(tham khảo)" để mỗi kính Amazon chỉ còn màu gốc; chạy sau `color_variants.sql` nếu nạp lại seed. Gỡ bằng `revert_one_color.sql` (đừng dùng `revert_color_variants.sql`: nó đổi cả tên màu gốc).

## Dọn ảnh (19/12/2026)

Ảnh trung gian, ảnh nháp và ảnh chụp kiểm tra (`cutouts_raw`, `images_angles`, `frontal_raw`, `cutout_drafts`, ảnh trong `drafts_20261219`…) đã chuyển ra `D:\git\tttn_trash_20261219`, giữ nguyên đường dẫn; danh sách ở `moved_files.csv`. Web không cần các ảnh này. Muốn chạy lại script cắt ảnh thì chép chúng về chỗ cũ trước.
