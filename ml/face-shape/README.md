# ml/face-shape

Quy trình offline của AI 1 (phân loại dáng mặt): ảnh gốc -> 20 đặc trưng hình học -> SVM / Random
Forest / XGBoost -> mô hình xuất cho `face-processing-service`. Đây không phải là một service.

File này là danh sách lệnh theo từng giai đoạn. Phần cài đặt (thư viện hệ thống, venv Python 3.11,
khoá API) và chi tiết từng bước nằm ở [`../README.md`](../README.md).

Mọi lệnh chạy trong thư mục `ml/face-shape/`. Makefile tự dùng `.venv/bin/python` nếu có, nên không cần
kích hoạt venv.

## 1. Chuẩn bị dữ liệu

Kết quả của các bước này đã có sẵn trong `data/datasets/full-real/` (ngoài git), nên không cần chạy lại
trước khi huấn luyện.

| # | Giai đoạn | Lệnh | Module |
|---|---|---|---|
| 0 | Tải mô hình MediaPipe | `make model` | - |
| 1 | Tải ảnh gốc (cần mạng + khoá API trong `.env`) | `make download` | `s1_sources.download` |
| 2 | Lập danh sách ảnh, gán lại nhãn | `make manifest` | `s1_sources.manifest` |
| 3 | Tạo bảng ảnh để rà soát bằng mắt | `make review` | `s2_cleaning.contact_sheet` |
| 4 | Khử ảnh trùng | `make dedup` | `s2_cleaning.dedup` |
| 5 | Gom ảnh theo người | `make identity` | `s3_split.identity` |
| 6 | Trích 478 điểm mốc | `make landmarks` | `s2_cleaning.extract_landmarks` |
| 7 | Tính 20 đặc trưng hình học | `make features` | `s4_features.build_features` |
| 8 | Chia train / val / test theo người | `make split` | `s3_split.split` |
| 9 | Viết thẻ mô tả dữ liệu | `make card` | `s3_split.dataset_card` |
| 0-9 | Tất cả các bước trên | `make all` | |

## 2. Huấn luyện -> đánh giá -> xuất

Các lệnh này cần tên lần chạy (`RUN_NAME`). **Nếu thiếu ba thư mục nháp bên dưới, lệnh sẽ ghi vào file
thật**: `reports/runs/<RUN_NAME>/` (có trong git) và `face-processing-service/models/face_shape/`
(service đang chạy đọc thư mục này).

Chạy minh hoạ vào thư mục nháp (ngoài git), không đụng tới file thật:

```bash
ARGS="RUN_NAME=v0-demo-20261218 REPORTS=data/runs/demo-check/reports MODELS=data/runs/demo-check/models EXPORT_DIR=data/runs/demo-check/export"
```

| # | Giai đoạn | Lệnh | Module |
|---|---|---|---|
| 10 | Dò tham số (kiểm định chéo 5 phần, chia theo người), rồi huấn luyện lại và hiệu chỉnh xác suất | `make train $ARGS` | `s5_training.tune`, `s5_training.calibrate` |
| 10b | Chỉ hiệu chỉnh lại, giữ tham số đã dò | `make calibrate $ARGS` | `s5_training.calibrate` |
| 11 | Đánh giá một lần trên tập test, kèm Rule v0 / Rule v1 | `make evaluate $ARGS` | `s6_evaluation.evaluate` |
| 11b | Thử bỏ từng nhóm đặc trưng (không bắt buộc) | `make ablation $ARGS` | `s6_evaluation.ablation` |
| 12 | Đóng gói mô hình tốt nhất (`model.joblib` + `model_card.json`) | `make export $ARGS` | `s7_export.export` |
| 10-12 | Gộp một lệnh | `make train evaluate export $ARGS` | |

Lệnh gộp mất **7 phút 12 giây** trên máy dev (18/12/2026); phần lâu nhất là dò tham số.
Các dòng cần tìm trong kết quả in ra:

```text
SVM (RBF): CV macro-F1 0.5157 with C=10, gamma=0.01        # train, phần 1 (dò tham số)
calibrated CV macro-F1 0.4865                              # train, phần 2 (hiệu chỉnh)
SVM (RBF): accuracy 0.5407, macro-F1 0.4851                # evaluate
Exported SVM (RBF) as v0-demo-20261218-svm (0.39 MB)       # export
```

Kết quả trên tập test của lần chạy đó, trùng với lần chạy đang triển khai `v2-full-real-20261005`
(quy trình cố định seed nên chạy lại ra cùng kết quả):

| Phương pháp | Accuracy | Macro-F1 |
|---|---|---|
| Rule v0 (luật đang dùng trước đây) | 0,1940 | 0,1113 |
| Rule v1 (luật mẫu gần nhất, mẫu lấy từ tập train) | 0,4608 | 0,4085 |
| SVM (RBF) | 0,5407 | 0,4851 |
| Random Forest | 0,5093 | 0,4596 |
| XGBoost | 0,5164 | 0,4650 |

## 3. Thí nghiệm ảnh tổng hợp (các lần chạy v3, v4, v5)

```bash
make curated          # curated-synth -> curated-data -> curated-train -> curated-compare
make curated-compare  # chỉ dựng lại bảng so sánh từ các chỉ số đã lưu (không đổi chỉ số)
```

`make curated` huấn luyện lại v3, v4, v5 và **ghi đè báo cáo đã có trong git** ở `reports/runs/` và
`reports/comparisons/20261019-curated-vs-current/`. Không dùng lệnh này để minh hoạ.

## Lưu ý

- **Lệnh thử nhanh trên tập mẫu ghi ở đầu Makefile không chạy được.** `make train ... DATA=data/datasets/sample
  CV_FOLDS=2` dừng ở bước hiệu chỉnh với lỗi `every calibrated CV fold was skipped (calibration parts
  too small)`: tập mẫu 100 ảnh có quá ít ảnh DIAMOND. Hãy dùng bộ dữ liệu đầy đủ.
- Lần chạy minh hoạ có chấm lại tập test. Việc này không sao, miễn là không ra quyết định nào từ kết quả đó.
- Xoá lần chạy nháp: `rm -rf data/runs/demo-check`.
