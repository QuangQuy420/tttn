# AI 2 trên dữ liệu hành vi THẬT công khai (thí nghiệm phụ, 18/12/2026)

Mục đích: kiểm chứng cách làm của AI 2 (XGBoost `rank:ndcg`, nhãn 0–4, leave-last-out, 20 mẫu âm)
trên log hành vi thật, bổ sung cho kết quả trên dữ liệu mô phỏng (`../preference_results.md`).
Mô hình chạy trong hệ thống KHÔNG đổi: vẫn là bản train trên dữ liệu mô phỏng với 63 đặc trưng kính.

## Dữ liệu (thư mục `data/`, không vào git)

| bộ | nguồn công bố | đã cắt | hành vi |
|---|---|---|---|
| Taobao UserBehavior | Zhu và cs., *Learning Tree-based Deep Model for Recommender Systems*, KDD 2018 (Alibaba, Tianchi) | 1% người: 9.890 người, 396.136 sp, 990.088 sự kiện (25/11–03/12/2017) | xem, thích, giỏ, mua |
| Tmall Repeat Buyers | cuộc thi IJCAI-15 (Alibaba, Tianchi) | 2% người: 8.468 người, 244.395 sp, 1.110.762 sự kiện (11/05–11/11/2014) | xem, thích, giỏ (rất ít), mua; có tuổi/giới tính |
| Amazon Reviews 2023 – kính | Hou và cs. 2024 (McAuley Lab, UCSD); bản 2018: Ni, Li, McAuley, EMNLP 2019 | 92.355 kính râm + gọng kính, 1.185.465 đánh giá, 1.015.290 người | chỉ đánh giá sao (coi là mua) |

Amazon quá thưa (trung vị 1 đánh giá/người) nên không dùng để train xếp hạng theo người; dùng làm
catalog kính thật (tên, hãng, giá, ảnh) và độ phổ biến.

## Kết quả (test: 1 sản phẩm giữ lại + 100 mẫu âm, CI 95% bootstrap theo người)

| bộ | Popularity NDCG@10 | Content (danh mục) NDCG@10 | **XGBoost ranker NDCG@10** | HitRate@10 XGB | p (XGB > Pop) |
|---|---|---|---|---|---|
| Taobao | 0,058 [0,054; 0,061] | 0,346 [0,339; 0,354] | **0,509 [0,501; 0,518]** | 0,688 | < 0,001 |
| Tmall | 0,109 [0,105; 0,114] | 0,142 [0,136; 0,148] | **0,316 [0,308; 0,324]** | 0,470 | < 0,001 |

Chi tiết: `taobao_results.md`, `tmall_results.md` (+ `.json`).

## Đọc kết quả thế nào

- Cùng kết luận với dữ liệu mô phỏng: XGBoost ranker hơn Popularity và Content có ý nghĩa thống kê
  (CI không chồng nhau). Trên dữ liệu thật khoảng cách còn lớn hơn.
- Popularity rất thấp một phần do giao thức: một nửa mẫu âm được chọn theo độ phổ biến (giống ghi chú
  trong preference_results.md). Vì vậy chỉ nên nói "mô hình hơn baseline", không nói "hơn 8 lần".
- Đặc trưng mạnh nhất: sở thích thương hiệu/danh mục của người dùng (`x_brand_affinity`,
  `x_cat_affinity`) - tương ứng `x_brand_affinity`, `x_cos_shape` trong 63 đặc trưng kính.
- Số tuyệt đối KHÔNG so được với bảng mô phỏng (60 sản phẩm, xếp hạng toàn bộ) vì ở đây là
  sampled metric trên catalog hàng trăm nghìn sản phẩm.
- Giới hạn: không có dáng gọng/chất liệu/giá/thử kính; mẫu âm theo độ phổ biến dùng số đếm cả log;
  train giới hạn 200.000 nhóm.

## Chạy lại (từ ml/recommendation/)

    python -m recsys.experiments.experiment_public_datasets --data-dir data/taobao --name taobao
    python -m recsys.experiments.experiment_public_datasets --data-dir data/tmall --name tmall

Cắt dữ liệu: `recsys.s1_sources.sample_taobao`, `sample_tmall`, `amazon_eyewear` + `amazon_reviews`.
