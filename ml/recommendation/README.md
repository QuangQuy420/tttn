# ml/recommendation

Quy trình offline của AI 2 (gợi ý theo hành vi / PreferenceScore): mô phỏng hành vi người dùng -> bộ dữ
liệu xếp hạng với 63 đặc trưng -> các mốc so sánh + XGBoost -> mô hình xuất cho `recommendation-service`.
Đây không phải là một service.

File này là danh sách lệnh theo từng giai đoạn. Phần tổng quan chung của thư mục `ml/` nằm ở
[`../README.md`](../README.md) (mục `recommendation/`).

Mọi lệnh chạy trong thư mục `ml/recommendation/`. Makefile tự dùng `.venv/bin/python` nếu có, nên không
cần kích hoạt venv. Nếu chưa có venv:

```bash
uv venv -p 3.11 .venv
uv pip install -p .venv/bin/python -r requirements.txt
```

**Với thư mục mặc định, các lệnh sẽ ghi đè file thật**: `data/sim/`, `data/models/`, `reports/` (có trong
git) và `recommendation-service/models/preference/` (service đang chạy đọc thư mục này). Các lệnh dưới
đây ghi mọi thứ vào thư mục nháp `data/demo/` (ngoài git), không đụng tới file thật.

## 1. Chuẩn bị dữ liệu

| # | Giai đoạn | Lệnh | Module |
|---|---|---|---|
| 1 | Mô phỏng 2.000 người dùng trong 90 ngày | `make simulate CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | `s1_sources.simulate` |
| 2 | Tạo bộ dữ liệu (mẫu âm, 63 đặc trưng, chia leave-last-out) và thẻ mô tả dữ liệu | `make dataset CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | `s2_dataset.build_dataset` |
| 1-2 | Gộp hai bước trên | `make all CATALOG_SOURCE=seed SIM_DIR=data/demo CARD_DIR=data/demo/reports` | |

`CATALOG_SOURCE=seed` lấy danh mục 60 sản phẩm từ `infra/seed/products.json`, nên không cần bật hệ thống.
Lệnh gộp mất **50 giây** trên máy dev (18/12/2026).

## 2. Huấn luyện -> đánh giá -> xuất

`make evaluate` và `make export` không có biến để đổi thư mục báo cáo / thư mục xuất, nên giai đoạn 4
và 5 gọi Python trực tiếp. Cần chạy dòng này trước:

```bash
export PYTHONPATH=../../recommendation-service:src
```

| # | Giai đoạn | Lệnh | Module |
|---|---|---|---|
| 3 | Huấn luyện các mốc so sánh và mô hình, chọn mô hình tốt nhất trên val | `make train SIM_DIR=data/demo MODELS_DIR=data/demo/models` | `s3_training.train` |
| 4 | Đánh giá trên tập test (NDCG@10, HitRate@10) | `.venv/bin/python -m recsys.s4_evaluation.evaluate --dataset-dir data/demo/dataset --models-dir data/demo/models --reports-dir data/demo/reports` | `s4_evaluation.evaluate` |
| 5 | Đóng gói mô hình tốt nhất | `.venv/bin/python -m recsys.s5_export.export --dataset-dir data/demo/dataset --models-dir data/demo/models --reports-dir data/demo/reports --run-name v0-demo-20261218 --export-dir data/demo/export` | `s5_export.export` |

Thời gian trên máy dev (18/12/2026): huấn luyện **3 phút 30 giây**, đánh giá **42 giây**, xuất vài giây.
Cả giai đoạn 1-5 mất khoảng 5 phút. Các dòng cần tìm trong kết quả in ra:

```text
test: 36288 rows, 1728 groups                                  # dataset
best primary model: xgbrank (val NDCG@10 = 0.3816)             # train
popularity: test NDCG@10 = 0.2046                              # evaluate
xgbrank: test NDCG@10 = 0.2354                                 # evaluate
Exported XGBoost ranker as v0-demo-20261218-xgbrank (2.03 MB)  # export
```

Kết quả trên tập test của lần chạy đó (NDCG@10, toàn bộ 1.728 người dùng), trùng với
`reports/preference_results.md`:

| Phương pháp | NDCG@10 |
|---|---|
| Popularity (phổ biến nhất) | 0,2046 |
| Content-based | 0,1472 |
| Hồi quy logistic | 0,2124 |
| Random Forest | 0,2338 |
| XGBoost (phân loại) | 0,2382 |
| XGBoost ranker (mô hình được chọn và xuất) | 0,2354 |

## 3. Thí nghiệm kết hợp PreferenceScore + FaceFit

```bash
make experiment-hybrid SIM_DIR=data/demo HYBRID_DIR=data/demo/hybrid
```

Mất **6 phút**. Thí nghiệm không dùng mô hình của giai đoạn 5: nó đọc mô hình đã xuất sẵn
`PREF_MODEL_DIR` (`v1-sim-20261110-xgbrank`) và xác suất trên tập test của AI 1 `FACE_PROBS`
(`../face-shape/reports/runs/v2-full-real-20261005/test_probabilities_svm.csv`). Dòng cuối in ra:

```text
selected norm=none alpha=0.995 beta=0.005 (val NDCG@10 0.3829)
```

Kết quả giống hệt `reports/hybrid/SUMMARY.md`.

## Lưu ý

- **Chạy lại ra cùng kết quả**, vì bộ mô phỏng và bước huấn luyện cố định seed. Một ngoại lệ: mốc hồi quy
  logistic lệch ở chữ số thập phân thứ 4 (0,2124 so với 0,2126 trong báo cáo đã lưu).
- `make publish` và `make export-real` không thuộc luồng huấn luyện: chúng đẩy / lấy dữ liệu từ hệ thống
  đang chạy (`docker compose` trong `infra/`).
- Lần chạy minh hoạ có chấm lại tập test. Việc này không sao, miễn là không ra quyết định nào từ kết quả đó.
- Xoá lần chạy nháp: `rm -rf data/demo`.
