# AI 2 trên dữ liệu thật: taobao

Sinh bởi `recsys.experiments.experiment_public_datasets` (seed 42, 750s CPU).
Dữ liệu: 9,890 người, 396,136 sản phẩm, 990,088 sự kiện; nhóm train/val/test = 200,000 / 9,890 / 9,890.
21 đặc trưng (không có dáng gọng/chất liệu/giá vì dữ liệu không có).

**Giao thức test:** mỗi người 1 sản phẩm giữ lại (cuối cùng theo thời gian) + 100 mẫu âm chưa chạm (50 đều + 50 theo độ phổ biến). Đây là sampled metric: chỉ so mô hình với baseline, không so số tuyệt đối với preference_results.md (60 sản phẩm, xếp hạng toàn bộ). CI 95% = bootstrap 1000 lần theo người.

Mô hình chọn trên val: XGBoost ranker {'n_estimators': 100, 'max_depth': 6} (lưới giống train.py).

## Test - tất cả người dùng

| mô hình | HitRate@5 | NDCG@5 | HitRate@10 | NDCG@10 | số người |
|---|---|---|---|---|---|
| Popularity | 0.0657 [0.0609, 0.0708] | 0.0410 [0.0376, 0.0443] | 0.1180 [0.1115, 0.1245] | 0.0577 [0.0543, 0.0611] | 9,890 |
| Content (danh mục) | 0.4170 [0.4069, 0.4269] | 0.3072 [0.2996, 0.3147] | 0.5383 [0.5288, 0.5482] | 0.3463 [0.3394, 0.3541] | 9,890 |
| XGBoost ranker | 0.5781 [0.5681, 0.5882] | 0.4739 [0.4655, 0.4831] | 0.6877 [0.6791, 0.6973] | 0.5092 [0.5012, 0.5177] | 9,890 |

## Test - người có sản phẩm giữ lại là thích/giỏ/mua (nhãn >= 2)

| mô hình | HitRate@5 | NDCG@5 | HitRate@10 | NDCG@10 | số người |
|---|---|---|---|---|---|
| Popularity | 0.0546 [0.0433, 0.0666] | 0.0340 [0.0270, 0.0417] | 0.1145 [0.0992, 0.1312] | 0.0531 [0.0448, 0.0615] | 1,502 |
| Content (danh mục) | 0.4021 [0.3768, 0.4261] | 0.3061 [0.2847, 0.3258] | 0.5206 [0.4953, 0.5466] | 0.3446 [0.3256, 0.3641] | 1,502 |
| XGBoost ranker | 0.5712 [0.5466, 0.5959] | 0.4758 [0.4537, 0.4986] | 0.6791 [0.6551, 0.7044] | 0.5105 [0.4891, 0.5314] | 1,502 |

**XGBoost ranker vs Popularity (NDCG@10, tất cả):** +782.3%, p (bootstrap cặp, một phía) = 0.000.

## Val NDCG@10 (sampled 1:20, chỉ để chọn mô hình)

| cấu hình | val NDCG@10 |
|---|---|
| Popularity | 0.1950 |
| Content (danh mục) | 0.5823 |
| XGBoost ranker n_estimators=100, max_depth=4 | 0.7119 |
| XGBoost ranker n_estimators=100, max_depth=6 | 0.7171 |
| XGBoost ranker n_estimators=300, max_depth=4 | 0.7100 |
| XGBoost ranker n_estimators=300, max_depth=6 | 0.7160 |

## 10 đặc trưng quan trọng nhất (gain)

1. `x_cat_affinity` (3998.7)
2. `x_cat_events` (1672.5)
3. `p_cat_log_pop` (491.2)
4. `u_days_since_last` (311.2)
5. `p_age_days` (295.7)
6. `u_cnt_VIEW_all` (238.2)
7. `u_has_history` (203.8)
8. `p_log_pop` (194.1)
9. `u_n_products` (171.0)
10. `u_cnt_VIEW_30d` (166.8)
