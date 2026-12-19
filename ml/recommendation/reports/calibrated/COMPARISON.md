# So sánh trước và sau: catalog kính thật + mô phỏng hiệu chỉnh + AI 2 phiên bản mới (18/12/2026)

## Tóm tắt

- **Cập nhật cuối ngày 18/12: máy đang chạy v3 cân bằng (mục 7).** Mục 1–6 viết khi v2 đang chạy; từ đó 200 kính Amazon cũng đã có màu và thử kính AR bằng gọng vẽ.
- Shop từ 60 lên **260 sản phẩm**: thêm 200 kính thật từ Amazon Reviews 2023. 60 sản phẩm cũ không đổi.
- Simulator được chỉnh **tham số** (không đổi thuật toán) theo hành vi thật của Taobao. Các tỉ lệ giỏ, mua và số sự kiện mỗi người lệch dưới 10% so với Taobao; một số đại lượng vẫn lệch (mục 2).
- Model mới `v2-calib-20261218-xgb` **tốt hơn v1** trên cùng tập test mới: NDCG@10 0,0971 so với 0,0481 (chênh +0,049, CI 95% [0,038; 0,061], p < 0,001).
- **Chưa model nào hơn Popularity trên dữ liệu mới.** Popularity đạt 0,1060, v2 đạt 0,0971; chênh −0,0088, CI [−0,0174; +0,0006], p = 0,062, chưa có ý nghĩa thống kê. Kết luận "AI 2 hơn Popularity" chỉ có trên mô phỏng cũ và trên log Taobao/Tmall.
- Dữ liệu train vẫn là **mô phỏng**. Thứ lấy từ thật là thống kê để chỉnh simulator và thông tin 200 sản phẩm.

## 1. Catalog: 60 → 260

| | trước | sau |
|---|---|---|
| Sản phẩm | 60 (minh hoạ cho khoá luận) | 260 = 60 cũ + 200 Amazon (100 gọng kính, 100 kính mát) |
| Hãng | 8 | 103 (thêm 95) |

Nguồn: Amazon Reviews 2023 (Hou et al., McAuley Lab). Lấy sản phẩm nhiều đánh giá nhất, tối đa 6 sản phẩm mỗi hãng; bỏ phụ kiện, kính trẻ em, kính đọc sách, gói nhiều chiếc. SKU dạng `AMZ-<ASIN>`.

| trường | nguồn |
|---|---|
| Tên, hãng, ảnh, điểm và số đánh giá, loại kính | **Thật** (điểm Amazon chỉ ghi trong mô tả) |
| Giá | **Thật** theo USD, đổi cố định 1 USD = 25.000 VND |
| Giới tính | 122 có sẵn (department), 74 suy ra từ tên, 4 mặc định |
| Dáng gọng | 0 có sẵn, **152 suy ra từ tên, 48 mặc định** SQUARE |
| Chất liệu | 1 có sẵn, 51 suy ra từ tên, **148 mặc định** (nhựa; kim loại cho aviator/rimless) |
| Màu | 25 suy ra từ tên, 175 không rõ, ghi "Theo hình ảnh" |
| Số đo | **Ước lượng** theo dáng, bảng cỡ M của bộ seed cũ |
| Khuôn mặt phù hợp | Tính từ dáng gọng, cùng quy tắc với seed cũ |
| Tồn kho | Giả định 20 |

## 2. Hành vi: thật, mô phỏng cũ, mô phỏng mới

Taobao: 9.890 người, 990.088 sự kiện, 9 ngày. Tmall: 8.468 người, 1.110.762 sự kiện, 184 ngày. Mô phỏng: 2.000 người, 90 ngày. Số sự kiện mỗi người không tính TRY_ON vì log thật không có thử kính.

| đại lượng | Taobao | Tmall | mô phỏng cũ | **mô phỏng mới** | nguồn mục tiêu |
|---|---|---|---|---|---|
| Sự kiện/người, trung bình | 100,1 | 131,2 | 18,4 | **102,3** | Taobao |
| Sự kiện/người, trung vị | 74 | 74 | 15 | **80** | Taobao |
| Sự kiện/người, p90 | 215 | 286 | 38 | **213** | Taobao |
| Giỏ / xem | 6,28% | 0,16% (1) | 6,26% | **6,49%** | Taobao |
| Mua / giỏ | 35,6% | không dùng (1) | 47,7% | **35,4%** | Taobao |
| Mua / xem | 2,24% | 6,74% | 2,99% | **2,30%** | Taobao |
| Người có mua | 67,4% | 100% (2) | 32,7% | **63,7%** | Taobao (kết quả kéo theo) |
| Số lần mua/người, p99 | 12 | 37 | 3 | **12** | Taobao |
| Thích / xem | 3,12% | 6,53% | 12,78% | **7,23%** | không đạt được mức Taobao (3) |
| Lượt xem là xem lại | 20,7% | 37,2% | 32,8% | **31,8%** | Taobao, khớp một phần (4) |
| Gini lượt xem, mẫu 60 sản phẩm | 0,434 | 0,559 | 0,285 | **0,365** | Taobao, khớp một phần |
| Top 10% sản phẩm, mẫu 60 sản phẩm | 38,5% | 47,0% | 21,4% | **27,9%** | Taobao, khớp một phần |
| Top 1% sản phẩm, toàn catalog (5) | 12,5% | 18,7% | 4,2% | **6,2%** | chỉ tham khảo |
| Lượt xem/phiên, trung bình | 5,80 | không có giờ | 2,60 | **5,86** | Taobao |
| Lượt xem/phiên, trung vị / p90 | 3 / 14 | không có giờ | 2 / 4 | **6 / 9** | chưa khớp (6) |
| Phiên/người | 16,4 | không có giờ | 5,8 | **15,1** | Taobao |
| Khoảng cách sự kiện trong phiên, trung bình | 138 s | không có giờ | 104 s | **117 s** | Taobao, khớp một phần |
| Thử kính / xem | không có | không có | 35,7% | **36,4%** | **không có nguồn thật**, giữ mức cũ |

1. Tmall gần như không ghi sự kiện giỏ, nên giỏ và mua/giỏ chỉ lấy từ Taobao.
2. Bộ Tmall Repeat Buyers chỉ gồm người đã mua.
3. Simulator đi theo chuỗi Xem → Thử → Thích → Giỏ → Mua, nên lượt thích không thể ít hơn lượt giỏ. Ở Taobao thì ngược lại. Tôi ưu tiên khớp giỏ và mua, đặt thích ở mức gần thấp nhất chuỗi cho phép.
4. 260 sản phẩm so với 396.136 sản phẩm: cùng số lượt xem thì tỉ lệ xem lại khó xuống mức Taobao.
5. Không so trực tiếp được giữa các catalog khác cỡ.
6. Số lượt xem mỗi phiên theo phân phối Poisson nên không có đuôi dài như thật; sửa phải đổi thuật toán.

Khác biệt cần nhớ: 100 sự kiện/người của Taobao là trong 9 ngày, trên mọi ngành hàng. Mô phỏng trải số đó ra 90 ngày, chỉ trong một shop kính.

Tham số đã đổi (`configs/sim.yaml` → `configs/sim_calibrated.yaml`):

| tham số | cũ | mới | để khớp |
|---|---|---|---|
| `activity_shape` / `activity_scale` | 2,0 / 0,03 | 1,461 / 0,11418 | sự kiện/người, phiên/người |
| `view_rate` | 1,6 | 4,798 | lượt xem/phiên |
| `view_gap_s` | 20–180 | 5–250 | khoảng cách sự kiện |
| `max_purchases_per_user` | 3 | 12 | p99 số lần mua |
| `a` của thử / thích / giỏ / mua | −4,4 / −3,9 / −3,9 / −4,2 | −5,587 / −7,152 / −3,929 / −7,608 | tỉ lệ phễu |
| `noise_scale`, `t_browse`, `k` | 0,5; 1,0; 12 | 1,22; 2,2; 26 | xem lại, độ tập trung |
| `browse_share`, `home_pop_share`, `pop_bias_max` | 0,6; 0,5; 0,5 | 0,34; 0,57; 1,63 | độ tập trung |

Nhóm cuối tìm bằng 32 bộ ngẫu nhiên (seed 7). Tiêu chí chọn không dùng chất lượng model. Dữ liệu cuối chạy với seed 42.

## 3. Model AI 2: v1 và v2

Cùng 63 đặc trưng, cùng lưới tham số, cùng cách chia và chỉ số. Pipeline chọn model theo val NDCG@10: v1 là XGBoost ranker, **v2 là XGBoost binary** (0,3279; ranker 0,3201), nên tên phiên bản kết thúc bằng `-xgb`. Tập train v2: 112.254 nhóm, 2.357.334 dòng.

### 3a. So công bằng: cùng tập test mới

| | NDCG@10 [CI 95%] | HitRate@10 [CI 95%] |
|---|---|---|
| **260 sản phẩm, 1.925 người, khoảng 201 ứng viên/người** | | |
| Ngẫu nhiên | 0,0211 [0,0166; 0,0260] | 0,0494 [0,0400; 0,0603] |
| Popularity | **0,1060 [0,0953; 0,1154]** | **0,2109 [0,1927; 0,2286]** |
| v1 | 0,0481 [0,0414; 0,0550] | 0,1055 [0,0919; 0,1184] |
| **v2** | 0,0971 [0,0871; 0,1072] | 0,1844 [0,1673; 0,2016] |
| **Chỉ 60 sản phẩm cũ, 349 người, khoảng 47 ứng viên/người** | | |
| Ngẫu nhiên | 0,0903 [0,0706; 0,1125] | 0,2006 [0,1604; 0,2464] |
| Popularity | 0,3116 [0,2738; 0,3460] | 0,5244 [0,4728; 0,5759] |
| v1 | 0,2308 [0,1991; 0,2613] | 0,4499 [0,3983; 0,4986] |
| **v2** | 0,3101 [0,2746; 0,3463] | 0,5530 [0,5014; 0,6074] |

So từng cặp trên cùng người dùng (bootstrap 1.000 lần), NDCG@10:

| | 260 sản phẩm | 60 sản phẩm cũ |
|---|---|---|
| v2 − v1 | **+0,0490** [0,0376; 0,0606], p < 0,001 | **+0,0792** [0,0473; 0,1108], p < 0,001 |
| v2 − Popularity | −0,0088 [−0,0174; +0,0006], p = 0,062 | −0,0015 [−0,0211; +0,0189], p = 0,916 |

Tập test này sinh từ cùng simulator mà v2 đã học, nên so sánh có lợi cho v2.

### 3b. Tất cả model, mỗi phiên bản trên tập test của chính nó

**Không so ngang hai cột**: v1 xếp hạng 60 sản phẩm, v2 xếp hạng 260 sản phẩm nên khó hơn nhiều.

| model | v1: NDCG@10 | v1: HitRate@10 | v2: NDCG@10 | v2: HitRate@10 |
|---|---|---|---|---|
| Popularity | 0,2046 [0,1924; 0,2184] | 0,4138 | **0,1060 [0,0953; 0,1154]** | **0,2109** |
| Content-based | 0,1472 [0,1352; 0,1587] | 0,3154 | 0,0359 [0,0296; 0,0429] | 0,0712 |
| Logistic Regression | 0,2126 [0,1994; 0,2267] | 0,4265 | 0,0854 [0,0758; 0,0942] | 0,1740 |
| Random Forest | 0,2338 [0,2200; 0,2483] | **0,4578** | 0,1000 [0,0895; 0,1094] | 0,1948 |
| XGBoost binary | **0,2382 [0,2238; 0,2535]** | 0,4554 | 0,0971 [0,0871; 0,1072] (**đang dùng**) | 0,1844 |
| XGBoost ranker | 0,2354 [0,2203; 0,2500] (v1) | 0,4462 | 0,0779 [0,0684; 0,0870] | 0,1553 |

Độ phủ catalog trong top 10: v2 83%, Popularity 43%. v2 gợi ý đa dạng hơn ở mức chính xác tương đương.

### 3c. Vì sao không hơn Popularity

Đây là các khả năng hợp lý, **chưa kiểm chứng riêng từng cái**:

- Mô phỏng mới nhiễu hơn và phụ thuộc độ phổ biến hơn (`noise_scale`, `pop_bias_max` và phần trang chủ đều tăng).
- Test là sản phẩm **mới** cuối cùng của mỗi người. Trung vị một người đã chạm 54 sản phẩm trước đó, nên các món hợp gu nhất thường đã nằm trong lịch sử. 63,5% nhãn test chỉ là một lượt xem.
- 148/200 sản phẩm mới có chất liệu mặc định và 175/200 không rõ màu, nên đặc trưng sản phẩm kém phân biệt.

Tôi không chỉnh lại simulator để model thắng, vì làm vậy là chọn dữ liệu theo kết quả mong muốn.

### 3d. Câu nên nói khi bảo vệ

"Khi chỉnh mô phỏng sát hành vi Taobao và mở rộng catalog bằng kính thật, model train lại tốt hơn bản cũ khoảng 2 lần NDCG@10 trên cùng tập test, nhưng chưa hơn baseline Popularity có ý nghĩa thống kê. Trên log thật Taobao và Tmall, cùng cách làm XGBoost ranker hơn Popularity rõ rệt. Cần dữ liệu thật của shop để kết luận cuối cùng."

## 4. Đang chạy trên máy

- recommendation-service dùng `v2-calib-20261218-xgb`. Đã gọi thử `/recommendations/for-you` trực tiếp vào service với 2 người dùng có lịch sử: trả 10 sản phẩm, có cả hàng cũ và hàng Amazon. `POST /api/recommendations` qua gateway cũng chạy (không đăng nhập).
- Chưa thử "Gợi ý cho bạn" bằng cách đăng nhập trên web.
- v1 còn nguyên. Quay lại v1: đổi `PREFERENCE_MODEL_VERSION=v1-sim-20261110-xgbrank` trong `recommendation-service/.env`, rồi trong `infra/` chạy `docker compose up -d --no-deps recommendation-service`. Cũng có thể chọn v1 ở trang admin "Model AI".

## 5. Chưa làm được / giới hạn

- **Thử kính AR cho 200 sản phẩm Amazon:** không có ảnh PNG trong suốt. Nút "Thử kính AR" vẫn hiện; theo code, web sẽ lấy ảnh thường nền trắng để ghép nên sẽ xấu. Khi demo, chỉ thử kính với 60 sản phẩm cũ.
- Ảnh Amazon tải từ `m.media-amazon.com`, cần có mạng khi demo.
- Shop xếp sản phẩm mới trước, nên hàng Amazon hiện ở các trang đầu.
- Thí nghiệm hybrid (PreferenceScore + FaceFit, alpha = 0,6) chưa chạy lại cho v2; alpha vẫn là giá trị chọn cùng v1.
- Baseline ALS bị bỏ qua vì chưa cài `implicit`, giống v1.
- `public_validation.json` trong v2 chép từ v1, không chạy lại.

## 6. File

| việc | đường dẫn |
|---|---|
| Sản phẩm Amazon: script, JSON, bảng kiểm CSV, SQL gỡ (chưa chạy), hướng dẫn | `infra/seed/amazon/` |
| Cấu hình mô phỏng mới | `ml/recommendation/configs/sim_calibrated.yaml` |
| Đo hành vi / hiệu chỉnh | `ml/recommendation/src/recsys/s1_sources/behavior_stats.py`, `calibrate_sim.py` |
| So v1 và v2 trên cùng test | `ml/recommendation/src/recsys/experiments/compare_versions.py` |
| Số liệu gốc của báo cáo | `ml/recommendation/reports/calibrated/` (`behavior_stats.json`, `calibration_trace.json`, `preference_results.md`, `version_comparison.json`, `dataset_card.md`) |
| Dữ liệu và model trung gian (không vào git) | `ml/recommendation/data/sim_calibrated/`, `data/models_calibrated/` |
| Model mới | `recommendation-service/models/preference/v2-calib-20261218-xgb/` |
| Sao lưu | `backups/20261218/` |

## 7. v3 cân bằng

### 7a. Quy tắc, viết trước khi chạy (18/12/2026)

- **Lý do:** v2 nghiêng về hàng phổ biến nên gợi ý không bám kính yêu thích. Mục tiêu độ tập trung và xem lại (Gini, top 10%, tỉ lệ xem lại) lấy từ catalog 396.136 sản phẩm của Taobao, không so được với shop 260 sản phẩm, nên bỏ.
- **Giữ theo Taobao:** số sự kiện và số phiên mỗi người, lượt xem mỗi phiên, khoảng cách lượt xem, giỏ/xem, mua/giỏ, mua/xem, trần số lần mua.
- **Trả về giá trị v1 (`sim.yaml`):** `noise_scale`, `t_browse`, `k`, `browse_share`, `home_pop_share`, `pop_bias_max`.
- Hằng số `a` của phễu phụ thuộc các tham số trên, nên được khớp lại với **cùng mục tiêu Taobao** bằng `calibrate_sim --polish 6` (seed 7), cùng với `activity_scale`. Bước này không nhìn chất lượng model.
- **Chạy đúng một lần:** mô phỏng seed 42, cùng 63 đặc trưng, cùng lưới tham số, chọn model theo val NDCG@10.
- **Đánh giá:** (a) tập test của v2, (b) tập test của v3, (c) phần 60 sản phẩm cũ của mỗi tập; và 8 tài khoản demo có 5 kính thích.
- **Chỉ chuyển sang v3 khi đủ cả hai:** v3 không kém v1 có ý nghĩa ở NDCG@10 trên cả (a) và (b) (cận trên CI 95% của v3 − v1 không dưới 0); và hạng giữa của kính đã thích tốt hơn v2. Không đủ thì giữ v2.

### 7b. Kết quả

**v3 đạt cả hai điều kiện ở 7a, nên đang chạy trên máy: `v3-bal-20261218-xgb`.** Pipeline chọn XGBoost binary (val NDCG@10 0,3712; ranker 0,3700).

NDCG@10 [CI 95%], mọi model xếp hạng cùng ứng viên của cùng người dùng:

| | (a) test của v2, 1.925 người | (b) test của v3, 1.929 người | (c) 60 sp cũ, test v2, 349 người | (c) 60 sp cũ, test v3, 442 người |
|---|---|---|---|---|
| Ngẫu nhiên | 0,0211 [0,0166; 0,0260] | 0,0207 [0,0160; 0,0256] | 0,0903 [0,0706; 0,1125] | 0,1138 [0,0935; 0,1363] |
| Popularity | **0,1060 [0,0953; 0,1154]** | 0,0575 [0,0490; 0,0657] | **0,3116 [0,2738; 0,3460]** | 0,2255 [0,1974; 0,2557] |
| v1 | 0,0481 [0,0414; 0,0550] | 0,0578 [0,0501; 0,0659] | 0,2308 [0,1991; 0,2613] | 0,2112 [0,1830; 0,2402] |
| v2 | 0,0971 [0,0871; 0,1072] | 0,0712 [0,0632; 0,0799] | 0,3101 [0,2746; 0,3463] | 0,2376 [0,2089; 0,2656] |
| **v3** | 0,0611 [0,0533; 0,0694] | **0,0802 [0,0705; 0,0903]** | 0,2389 [0,2080; 0,2698] | **0,2567 [0,2270; 0,2881]** |

Chênh từng cặp (bootstrap 1.000 lần):

| | (a) | (b) | (c) test v2 | (c) test v3 |
|---|---|---|---|---|
| v3 − v1 | **+0,0131** [0,0041; 0,0227] | **+0,0223** [0,0121; 0,0329] | +0,0081 [−0,0169; 0,0326] | **+0,0455** [0,0191; 0,0711] |
| v3 − v2 | **−0,0360** [−0,0455; −0,0273] | **+0,0090** [0,0007; 0,0177] | **−0,0711** [−0,0990; −0,0435] | +0,0191 [−0,0068; 0,0448] |
| v3 − Popularity | **−0,0448** [−0,0556; −0,0326] | **+0,0227** [0,0119; 0,0339] | **−0,0726** [−0,1055; −0,0382] | +0,0312 [−0,0005; 0,0641] |

In đậm: CI không chứa 0.

Bám kính yêu thích, trung bình 8 tài khoản demo có 5 kính thích (dùng sự kiện trước 19:00 ngày 18/12, có giới hạn 3 món mỗi dáng/hãng):

| | v1 | v2 | **v3** | Popularity |
|---|---|---|---|---|
| Hạng giữa của kính đã thích (nhỏ là tốt) | 29,4 | 78,9 | **16,5** | 23,9 |
| Số kính đã thích trong top 10 | **1,38** | 0,25 | 1,00 | 0,50 |
| Số món top 10 cùng dáng với kính thích | **6,25** | 5,25 | 6,12 | 2,88 |
| Số món top 10 cùng hãng với kính thích | 4,00 | 3,62 | 5,12 | **5,88** |

Model dựa vào đâu (tỉ trọng total gain):

| nhóm đặc trưng | v1 | v2 | **v3** |
|---|---|---|---|
| Độ hợp gu giữa người và sản phẩm | 35,1% | 16,2% | **37,3%** |
| Độ phổ biến (`p_log_pop`, `p_purchase_rate`) | 8,7% | 25,7% | **3,4%** |
| Thuộc tính sản phẩm khác | 15,8% | 28,0% | 24,5% |
| Hồ sơ người dùng | 40,4% | 30,0% | 34,7% |

Hành vi mô phỏng so với Taobao:

| đại lượng | Taobao | v2 | **v3** | |
|---|---|---|---|---|
| Sự kiện/người, trung bình | 100,1 | 102,3 | **98,2** | khớp |
| Giỏ / xem | 6,28% | 6,49% | **6,44%** | khớp |
| Mua / giỏ | 35,6% | 35,4% | **35,2%** | khớp |
| Mua / xem | 2,24% | 2,30% | **2,26%** | khớp |
| Lượt xem/phiên | 5,80 | 5,86 | **5,83** | khớp |
| Phiên/người | 16,4 | 15,1 | **14,6** | lệch 11% |
| Số lần mua/người, p99 | 12 | 12 | **12** | khớp |
| Lượt xem là xem lại | 20,7% | 31,8% | **36,6%** | không khớp, đã bỏ mục tiêu |
| Gini lượt xem, mẫu 60 sản phẩm | 0,434 | 0,365 | **0,295** | không khớp, đã bỏ mục tiêu |
| Top 10% sản phẩm, mẫu 60 sản phẩm | 38,5% | 27,9% | **21,4%** | không khớp, đã bỏ mục tiêu |

### 7c. Đọc kết quả cho đúng

- Mỗi model thắng trên tập test sinh từ mô phỏng của chính nó: v2 ở (a), v3 ở (b). Vì vậy **không thể nói v3 tốt hơn v2 nói chung**.
- Trên (a), nơi người mua chuộng hàng phổ biến, v3 **thua rõ** cả v2 lẫn Popularity. Trên (b), v3 hơn Popularity có ý nghĩa thống kê, nhưng đây là dữ liệu mô phỏng ít phụ thuộc độ phổ biến hơn.
- Chọn v3 là chọn **mục tiêu**: gợi ý bám gu từng người. Nếu shop thật hành xử giống (a) thì v2 hoặc Popularity đoán đúng món tiếp theo hơn.
- Phần kính yêu thích chỉ có 8 tài khoản demo, không có kiểm định. v1 vẫn đưa nhiều kính đã thích vào top 10 hơn v3.
- Các số trên dùng catalog trước khi thêm màu. Sau đó 175 kính Amazon được đổi từ "Theo hình ảnh" sang màu ước lượng từ ảnh, và AI 2 có dùng màu này; chưa đánh giá lại.
- `public_validation.json` trong v3 chép từ v1, không chạy lại. `alpha` = 0,6 vẫn là giá trị chọn cùng v1.

Câu nên nói: "v3 giảm ảnh hưởng của độ phổ biến từ 26% xuống 3%, nên kính khách đã thích tăng từ khoảng hạng 79 lên khoảng hạng 17. Đổi lại, khi khách chủ yếu chuộng hàng phổ biến thì v3 đoán kém v2. Cần dữ liệu thật của shop để biết trường hợp nào đúng."

### 7d. Chạy và quay lại

Số liệu gốc: `reports/balanced/` (`compare_test_v2.json`, `compare_test_v3.json`, `behavior_stats.json`, `preference_results.md`). Quay lại v2: đổi `PREFERENCE_MODEL_VERSION=v2-calib-20261218-xgb` trong `recommendation-service/.env`, rồi trong `infra/` chạy `docker compose up -d --no-deps recommendation-service`.

## 8. Gợi ý sát kính đã thích

### 8a. Quy tắc, viết trước khi chạy (18/12/2026)

Model v3 giữ nguyên, không train lại. Thêm hai thứ vào bước xếp hạng:

1. **Yêu thích không phai:** kính còn trong danh sách yêu thích luôn giữ đủ trọng số 3 trong hồ sơ gu, không giảm theo thời gian. Bỏ thích thì mất ngay. Các hành vi khác vẫn giảm theo exp(−Δt/14 ngày).
2. **Điểm giống kính đã thích (`likeSim`):** với mỗi kính ứng viên, lấy độ giống với kính đã thích **gần nó nhất**.

| thành phần | trọng số | cách tính |
|---|---|---|
| Dáng gọng | 0,30 | trùng = 1 |
| Chất liệu | 0,15 | trùng = 1; cùng nhóm kim loại hoặc cùng nhóm nhựa = 0,5 |
| Màu thật | 0,15 | 1 − ΔE/50 (Lab), cặp màu gần nhất; bỏ màu "(tham khảo)" |
| Hãng | 0,15 | trùng = 1 |
| Giá | 0,10 | 1 − \|ln(giá₁/giá₂)\|/ln 3 |
| Khuôn mặt phù hợp | 0,10 | Jaccard |
| Giới tính | 0,05 | trùng = 1, có Unisex = 0,5 |

Trọng số này đặt theo phán đoán, **không dò theo kết quả**. Thuộc tính thiếu thì bỏ ra và chia lại. Một kính không được so với chính nó, để các số đo về kính đã thích không tự đúng.

`điểm cuối = (1 − w) · (α·sở thích + β·hợp mặt) + w · (α + β) · likeSim`, với `likeSim` xếp theo hạng giống điểm sở thích. Tỉ lệ α : β không đổi. `w = 0` hoặc chưa thích kính nào thì kết quả y như trước.

**Chọn `w`:** chỉ trên tập validation của v3 (LIKE mô phỏng đóng vai danh sách yêu thích), lưới 0; 0,1; 0,2; 0,3; 0,4; 0,5, đo NDCG@10 ở những nhóm mà người dùng đã thích ít nhất một kính.
- `w_val` = giá trị có NDCG@10 cao nhất.
- **Giá trị chạy thật = `w` lớn nhất không kém `w_val` có ý nghĩa thống kê** (CI 95% của chênh lệch còn chứa 0). Lý do: chủ dự án yêu cầu gợi ý "phải sát" kính đã thích, nên khi độ chính xác ngang nhau thì ưu tiên sát hơn.
- Tập test chỉ dùng để báo cáo, không dùng để chọn lại.

### 8b. Kết quả

Bản đang chạy: model `v3-bal-20261218-xgb` (không đổi) với `RANK_LIKE=0.3`. Số đầy đủ: `reports/balanced/like_weight.json`.

**Validation** (1.708 nhóm có ít nhất một kính đã thích, mỗi nhóm 21 ứng viên):

| w | NDCG@10 | CI 95% | chênh so với w = 0 |
|---|---|---|---|
| 0 | 0,3744 | 0,3597–0,3897 | – |
| **0,1** | **0,3845** | 0,3695–0,3995 | +0,0101 [+0,0036; +0,0169] |
| 0,2 | 0,3802 | 0,3660–0,3946 | +0,0057 [−0,0023; +0,0141] |
| 0,3 | 0,3796 | 0,3650–0,3938 | +0,0051 [−0,0040; +0,0138] |
| 0,4 | 0,3728 | 0,3576–0,3871 | −0,0016 [−0,0120; +0,0089] |
| 0,5 | 0,3659 | 0,3499–0,3812 | −0,0086 [−0,0200; +0,0026] |

`w_val` = 0,1. Theo quy tắc 8a, giá trị lớn nhất không kém `w_val` có ý nghĩa thống kê là **0,3**, nên bản chạy thật dùng 0,3.

**Test** (xếp hạng trên toàn bộ kính, chỉ báo cáo):

| w | test v3, 1.929 người | chênh | test v2, 1.925 người | chênh |
|---|---|---|---|---|
| 0 | 0,0802 | – | 0,0611 | – |
| 0,1 | 0,0789 | −0,0012 [−0,0073; +0,0050] | 0,0635 | +0,0023 [−0,0036; +0,0075] |
| 0,2 | 0,0764 | −0,0038 [−0,0111; +0,0031] | 0,0630 | +0,0018 [−0,0048; +0,0081] |
| **0,3** | 0,0765 | −0,0036 [−0,0109; +0,0040] | 0,0615 | +0,0004 [−0,0065; +0,0071] |
| 0,4 | 0,0737 | −0,0065 [−0,0143; +0,0015] | 0,0599 | −0,0013 [−0,0085; +0,0059] |
| 0,5 | 0,0743 | −0,0059 [−0,0143; +0,0026] | 0,0579 | −0,0032 [−0,0105; +0,0038] |

Không mức nào khác 0 có ý nghĩa thống kê trên test. Như vậy thay đổi này **không làm gợi ý chính xác hơn trên test**; nó đổi lấy độ sát với kính đã thích.

**8 tài khoản mẫu, mỗi tài khoản 5 kính đã thích** (hành vi trước 12:00 UTC 18/12, có giới hạn 3 món mỗi hãng và mỗi dáng, không dùng khuôn mặt). Tỉ lệ tính trên những món *chưa* thích trong top 10:

| w | cùng dáng | cùng chất liệu | cùng hãng | màu gần (ΔE ≤ 15) | `likeSim` TB | hạng giữa của kính đã thích | kính đã thích trong top 10 |
|---|---|---|---|---|---|---|---|
| 0 | 57,6% | 63,3% | 44,7% | 87,8% | 0,55 | 16,3 | 1,00 |
| 0,1 | 61,4% | 68,7% | 50,3% | 86,7% | 0,58 | 14,5 | 0,88 |
| 0,2 | 66,7% | 71,1% | 47,9% | 88,0% | 0,61 | 18,5 | 0,88 |
| **0,3** | **70,4%** | **74,9%** | **47,9%** | **88,3%** | **0,63** | 23,4 | 0,62 |
| 0,5 | 74,6% | 72,4% | 51,9% | 86,7% | 0,66 | 36,6 | 0,62 |

### 8c. Hạn chế

- Chính những kính đã thích tụt hạng (16,3 → 23,4), vì một kính không được so với chính nó. Chỗ trống được nhường cho kính *giống* chúng.
- Các số "cùng dáng, cùng chất liệu" tăng một phần là đương nhiên, vì `likeSim` được tính từ chính các thuộc tính đó. Chúng cho biết gợi ý sát hơn, không chứng minh người dùng thích hơn.
- Màu hầu như không đổi: danh sách thích có nhiều màu nên gần như kính nào cũng có màu gần một trong số đó.
- Trọng số từng thuộc tính đặt theo phán đoán. LIKE trong dữ liệu đo là mô phỏng.
- Tắt: đặt `RANK_LIKE=0` rồi khởi động lại recommendation-service; thứ hạng trở về như mục 7.

## 9. Danh mục đổi sau khi đánh giá v3 (19/12/2026)

76 kính Amazon không có ảnh thử kính thật, chưa ai tương tác, đã được ẩn và thay bằng 76 kính Amazon khác cùng loại
(62 kính cùng dáng, 14 kính khác dáng). Mọi con số ở các mục trên đo trên danh mục cũ. Mô hình chưa train lại và
chưa đo lại trên danh mục mới.

## 10. Ba ô đầu dành cho kính giống kính vừa thích (19/12/2026)

Chủ dự án chọn cách này: 3 vị trí đầu của "Dành cho bạn" (và dải kính ở trang thử kính) luôn là kính giống nhất với từng kính trong 3 kính vừa thích, kính thích mới nhất đứng trước. Độ giống là `likeSim` ở mục 8 (dáng, chất liệu, màu, hãng, giá, dáng mặt, giới tính). Không lấy kính đã thích, kính đã mua hay kính trùng; độ giống dưới 0,65 thì bỏ ô đó. Các vị trí sau xếp như mục 8. Ai chưa thích kính nào thì danh sách không đổi.

Số ô (3) là **lựa chọn sản phẩm, không chọn bằng số đo**. Model vẫn là `v3-bal-20261218-xgb`, `RANK_LIKE=0.3`.

**8 tài khoản mẫu có từ 5 kính đã thích** (hành vi và danh mục ngày 19/12, có giới hạn 3 món mỗi hãng và mỗi dáng, không dùng khuôn mặt):

| | không dành ô | dành 3 ô |
|---|---|---|
| top 3 cùng cả dáng lẫn chất liệu với một kính đã thích | 79,2% | 79,2% |
| độ giống trung bình của top 3 | 0,74 | 0,77 |
| bản giống nhất của các kính đã thích lọt vào top 10 | 2,12 | **3,88** |
| chính kính đã thích lọt vào top 10 | 0,88 | 0,50 |
| hạng giữa của kính đã thích | 30,8 | 34,3 |

Riêng `minhanh_tran` (7 kính đã thích): bản giống nhất trong top 10 từ 2 lên 3; top 3 cùng dáng và chất liệu từ 0% lên 67%; kính đã thích trong top 10 giữ nguyên 1.

**Test mô phỏng** (xếp hạng trên toàn bộ kính của danh mục cũ, `w = 0,3`, NDCG@10, chênh so với không dành ô):

| số ô | test v3, 1.929 người | chênh | test v2, 1.925 người | chênh |
|---|---|---|---|---|
| 0 | 0,0765 | – | 0,0615 | – |
| 1 | 0,0727 | −0,0038 [−0,0077; +0,0003] | 0,0558 | −0,0058 [−0,0087; −0,0026] |
| 2 | 0,0724 | −0,0041 [−0,0091; +0,0007] | 0,0528 | −0,0087 [−0,0124; −0,0049] |
| **3** | 0,0714 | **−0,0052 [−0,0108; −0,0001]** | 0,0510 | **−0,0105 [−0,0148; −0,0062]** |

**Đọc cho đúng:** dành 3 ô làm NDCG@10 **giảm có ý nghĩa thống kê** trên cả hai tập test (khoảng 7% và 17%). Đổi lại, danh sách bám kính vừa thích rõ hơn: gần 2 bản giống nhất nữa lọt vào top 10. Dữ liệu test là mô phỏng nên chưa biết người thật thích cách nào hơn. Kính *đã thích* không được đưa lên, vì cách này tìm kính *giống* chúng.

Tắt: đặt `RANK_LIKE_SLOTS=0` trong `recommendation-service/.env` rồi tạo lại recommendation-service. Số đầy đủ: `reports/balanced/like_slots.json`.
