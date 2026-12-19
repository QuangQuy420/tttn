# AI 2 trên dữ liệu thật: tmall

Sinh bởi `recsys.experiments.experiment_public_datasets` (seed 42, 553s CPU).
Dữ liệu: 8,468 người, 244,395 sản phẩm, 1,110,762 sự kiện; nhóm train/val/test = 200,000 / 8,468 / 8,468.
24 đặc trưng (không có dáng gọng/chất liệu/giá vì dữ liệu không có).

**Giao thức test:** mỗi người 1 sản phẩm giữ lại (cuối cùng theo thời gian) + 100 mẫu âm chưa chạm (50 đều + 50 theo độ phổ biến). Đây là sampled metric: chỉ so mô hình với baseline, không so số tuyệt đối với preference_results.md (60 sản phẩm, xếp hạng toàn bộ). CI 95% = bootstrap 1000 lần theo người.

Mô hình chọn trên val: XGBoost ranker {'n_estimators': 300, 'max_depth': 6} (lưới giống train.py).

## Test - tất cả người dùng

| mô hình | HitRate@5 | NDCG@5 | HitRate@10 | NDCG@10 | số người |
|---|---|---|---|---|---|
| Popularity | 0.1294 [0.1223, 0.1371] | 0.0754 [0.0710, 0.0802] | 0.2356 [0.2265, 0.2443] | 0.1094 [0.1049, 0.1142] | 8,468 |
| Content (danh mục) | 0.1809 [0.1723, 0.1886] | 0.1160 [0.1107, 0.1219] | 0.2611 [0.2520, 0.2707] | 0.1420 [0.1363, 0.1476] | 8,468 |
| XGBoost ranker | 0.3668 [0.3563, 0.3773] | 0.2833 [0.2744, 0.2915] | 0.4700 [0.4594, 0.4800] | 0.3164 [0.3084, 0.3242] | 8,468 |

## Test - người có sản phẩm giữ lại là thích/giỏ/mua (nhãn >= 2)

| mô hình | HitRate@5 | NDCG@5 | HitRate@10 | NDCG@10 | số người |
|---|---|---|---|---|---|
| Popularity | 0.1576 [0.1447, 0.1712] | 0.0906 [0.0826, 0.0997] | 0.2879 [0.2717, 0.3052] | 0.1326 [0.1239, 0.1414] | 2,716 |
| Content (danh mục) | 0.1620 [0.1484, 0.1745] | 0.1059 [0.0969, 0.1154] | 0.2224 [0.2069, 0.2382] | 0.1253 [0.1166, 0.1347] | 2,716 |
| XGBoost ranker | 0.3196 [0.3023, 0.3380] | 0.2407 [0.2274, 0.2549] | 0.4275 [0.4091, 0.4466] | 0.2754 [0.2626, 0.2903] | 2,716 |

**XGBoost ranker vs Popularity (NDCG@10, tất cả):** +189.1%, p (bootstrap cặp, một phía) = 0.000.

## Val NDCG@10 (sampled 1:20, chỉ để chọn mô hình)

| cấu hình | val NDCG@10 |
|---|---|
| Popularity | 0.3408 |
| Content (danh mục) | 0.3095 |
| XGBoost ranker n_estimators=100, max_depth=4 | 0.5357 |
| XGBoost ranker n_estimators=100, max_depth=6 | 0.5500 |
| XGBoost ranker n_estimators=300, max_depth=4 | 0.5530 |
| XGBoost ranker n_estimators=300, max_depth=6 | 0.5637 |

## 10 đặc trưng quan trọng nhất (gain)

1. `x_brand_affinity` (1242.6)
2. `x_brand_events` (491.3)
3. `x_cat_affinity` (300.4)
4. `p_log_pop` (192.6)
5. `p_age_days` (144.0)
6. `u_cnt_VIEW_30d` (128.0)
7. `x_cat_events` (109.1)
8. `u_n_products` (91.5)
9. `u_cnt_VIEW_7d` (71.6)
10. `p_cat_log_pop` (69.1)
