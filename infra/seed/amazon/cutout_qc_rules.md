# Quy tắc soát ảnh thử kính

Mỗi quy tắc rút ra từ một kính chủ dự án báo sai. `qc_cutouts.py` chạy các quy tắc này trên mọi kính đang bán.

| Mã | Kính gốc | Quy tắc chung | Tự động làm gì |
|---|---|---|---|
| R1 | Joopin Big Square (B0BVG2V2SV) | Khoảng hở dưới cầu kính chỉ có da mặt: không để càng kính gập, bóng đổ, chữ số đo. Có hai đệm mũi nhỏ, đối xứng. | Xoá phần đã đối chiếu (`BEHIND`, `BARS` trong `fix_bridges.py`), thêm đệm nếu chưa có |
| R2 | Joopin Hippie Round (B0927C6CK2) | Thanh nối cả hai tròng là cầu kính, mặc định **giữ**. Chỉ xoá khi ảnh khác của cùng kính (càng mở) cho thấy thanh đó không thuộc gọng. | So số thanh ở giữa cầu trước và sau khi sửa, báo mọi thanh bị mất |
| R3 | YDAOWKN Aviator (B09YTSZ33T) | Cầu đôi phải đủ hai thanh, đúng tỉ lệ dày mỏng như ảnh thật. | Không cắt cầu đôi; báo nếu tỉ lệ hai thanh đổi quá 15% |
| R4 | TOREGE (B08KD6NL46) | Giữa cầu kính lấy từ ảnh thật, không lấy nửa cầu lật gương. Có ảnh chụp thẳng thì bắt buộc dùng. | Gắn cờ mọi ảnh còn dựng đối xứng |
| R5 | AIEYEZO Steampunk (B0924XVXYK) | Cầu thẳng phải thẳng: không có đỉnh nhọn hay hõm nhọn ở giữa do lật gương. | Đo độ gãy của mép trên cầu ngay tại trục giữa |
| R6 | AkoaDa (B07FKQLSN9) | Có ảnh thật thì không dùng hình minh hoạ. Nhãn dáng và màu phải khớp ảnh. | So dáng với tỉ lệ rộng/cao và độ vuông của tròng; so màu ghi với màu gọng |
| R7 | Joopin Hippie Round (B0927C6CK2) | Nhãn chất liệu phải khớp: viền rất mảnh thường là kim loại, viền dày thường là nhựa. | So bề dày viền với chiều cao tròng |

R4 đến R7 là dấu hiệu nghi ngờ, không phải kết luận: ảnh có cờ vẫn cần người xem. Gọng nhựa mảnh hoặc gọng
nửa viền có thể bị gắn cờ R7 dù nhãn đúng.

## Khi một thanh "cầu" thực ra là càng kính gập

Ảnh quảng cáo hay chụp kính gập càng: hai càng nằm ngang phía sau, lộ ra dưới cầu như một thanh thẳng, và hai
đuôi càng thò ra dưới tròng. Đeo lên thì càng mở ra nên thanh này không còn. Cách kiểm tra: xem ảnh càng mở của
cùng sản phẩm. Các kính đã xoá theo cách này: B0927C6CK2, B09MFPCTVK, B0BVG2V2SV. B07DY9JTRC là đường kích thước
"Nose bridge" vẽ trên ảnh.

## Thứ tự chạy

`build_tryon_cutouts.py` → `build_tryon_mirrored.py` → chép vào `data/amazon/cutouts_raw` → `build_tryon_outlined.py`
→ `build_tryon_frontal.py` → `fix_bridges.py` → `build_tryon_templates.py` → `qc_cutouts.py` → `build_review_page.py`.
