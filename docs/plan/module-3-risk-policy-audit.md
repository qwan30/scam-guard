# Mô-đun 3 — Chính sách rủi ro, Scam Check và đồ thị

Đối chiếu [traceability.csv](traceability.csv) tại `1201fb5`. **Chưa đủ điều kiện nghiệm thu WP05, WP06 hoặc WP07.** Không đề xuất đưa mô hình vào quyết định chuyển tiền.

## Kết quả đo (measured)

<<<<<<< HEAD
Trên bản gốc giải nén bằng `git archive` với hai tệp kiểm thử mới, chạy `python -B -m pytest -q pipeline/risk -k "boolean_is_not or attempts" --tb=line`. Cả hai ca trả về `Failed: DID NOT RAISE ValueError`, tổng kết `2 failed, 22 deselected in 28.69s`. Python coi true bằng 1. Sau khi yêu cầu phiên bản là số nguyên 1 ở cả đầu vào huấn luyện và đầu vào dự đoán, cả hai ca đều từ chối true. Kiểm tra này cũng loại 1.0. Không đổi ngưỡng hay chính sách Java.
=======
Trên bản gốc giải nén bằng `git archive` với hai tệp kiểm thử mới, chạy `python -B -m pytest -q pipeline/risk -k "boolean_is_not or attempts" --tb=line`. Cả hai ca trả về `Failed: DID NOT RAISE ValueError`, tổng kết `2 failed, 22 deselected in 11.62s`. Python coi true bằng 1. Sau khi yêu cầu phiên bản là số nguyên 1 ở cả đầu vào huấn luyện và đầu vào dự đoán, cả hai ca đều từ chối true. Kiểm tra này cũng loại 1.0. Không đổi ngưỡng hay chính sách Java.
>>>>>>> codex/verify-risk

- `python -B -m pytest -q pipeline/risk pipeline/graph pipeline/evidence --tb=line` → `64 passed in 46.97s`.
- `mvn -o -f services/core/pom.xml "-Dtest=RiskCandidateTest,RiskPolicyTest,CheckSignalsTest" test` → `Tests run: 24, Failures: 0, Errors: 0, Skipped: 0` (2, 18, 4 theo thứ tự).

Dùng dữ liệu của `test_reproduce_without_oracle` (16.000 lượt mô phỏng, seed 42, maturity gaps, huấn luyện seed 137). Từ `prepare`, lấy phần validation, bỏ 75 nhãn chưa biết, còn 45 dương và 1.880 âm. Với mỗi JSON trong thư mục first, tính Brier trung bình (p − y)² từ `predict`, đếm nhãn dương/âm có p ≥ ngưỡng lưu trong mô hình. AP là average precision sau hiệu chỉnh.

| Mô hình | AP | Brier | TP / FP ở ngân sách FPR 0,1% | TP / FP ở 1% |
|---|---:|---:|---:|---:|
| B0 | 0,02338 | 0,022890 | 0 / 0 | 0 / 0 |
| B1 | 0,02658 | 0,022892 | 0 / 1 | 0 / 18 |
| B2 | 0,02464 | 0,022889 | 0 / 1 | 0 / 16 |

**Cả ba phát hiện 0/45 ở cả hai ngưỡng.** Đây là tập dùng chọn ngưỡng, chưa đo trên tập cuối. Các FP này là lượt vượt ngưỡng mô phỏng. Chưa đo số giao dịch thực bị cảnh báo, giữ hoặc từ chối.

<<<<<<< HEAD
**Kiểm tra bổ sung sau vòng riêng của M3.** [Bộ tích hợp](../../wp/verification/results.txt) chạy Chrome, TLS, PostgreSQL và OCR với ảnh giả lập. Luồng hỗn hợp dùng dữ liệu OCR tổng hợp. Kafka phát lại 33 sự kiện mà không thay đổi biên nhận và ghi sổ. Kết quả này chứng minh hành vi vận hành trong mẫu. Chưa có đánh giá độ chính xác trên khách hàng.

## Đánh giá nghiệm thu của vòng riêng M3 (inferred)
=======
## Đánh giá nghiệm thu (inferred)
>>>>>>> codex/verify-risk

| Phạm vi | Trạng thái và phần còn thiếu |
|---|---|
| WP05 · FR-03, FR-14 | Một phần. Đã thử chính sách, thời hạn cục bộ và phương án dự phòng. Cần xác nhận lại ràng buộc đúng giao dịch, hết hạn, phát lại và chống bỏ qua khi ghi sổ trên DB. |
| WP05 · FR-10, FR-11, FR-23 | Một phần. Có đặc trưng theo thời điểm, kiểm tra độ chín nhãn và tái tạo B0–B2. Còn thiếu bằng chứng phát lại toàn bộ quyết định, quản lý phiên bản và đánh giá độc lập. |
| WP05 · FR-25 | Chưa xác minh cảnh báo dịch chuyển dữ liệu và diễn tập khôi phục. |
| WP06 · FR-06, FR-07, FR-38 | Một phần. Đã thử xử lý bằng chứng và tín hiệu. [Biên bản Kafka trước đây](../../wp/WP06/check-kafka.txt) ghi nhận đồng ý, thu hồi, hủy, hết hạn và phát lại. Chưa chạy lại Kafka, PostgreSQL hoặc kiểm tra toàn bộ luồng giao diện, OCR/QR sai và liên kết nhầm. |
| WP06 / WP05 · FR-13 | Chưa xác minh phân biệt thiếu bằng chứng với bằng chứng lành tính trong quyết định kết hợp. Còn thiếu so sánh M0–M4. |
| WP06 · FR-28, FR-29 | Có điều kiện. Chưa xác minh quyết định bật nguồn bên ngoài hoặc âm thanh M5. |
| WP07 · FR-12, FR-17, FR-33 | Một phần. Kiểm thử SQLite bao phủ truy vấn theo thời điểm và giới hạn duyệt. Chưa chứng minh phân quyền theo vụ việc, phân trang, tải lớn và xử lý đặc trưng cũ khi phục vụ trực tuyến. |
| WP07 · FR-24, FR-47 | Chưa đủ so sánh B3/B3a/B4/B4a cùng dữ liệu, chi phí, độ bất định và phương án CPU. B4b có điều kiện. |
| NFR-01, NFR-11, NFR-14 | Chưa đo độ trễ HTTP ở 200 yêu cầu/giây, tải đồ thị triệu lượt và chi phí trên 1.000 giao dịch. |
| NFR-03 | Một phần. Chưa chứng minh 100% bằng chứng dùng để quyết định có quyền và liên kết hợp lệ. |
| NFR-04, NFR-05, NFR-15 | Một phần. Có kết quả âm ở hai ngân sách FPR và Brier. Thiếu ECE, độ tin cậy theo nhóm, khoảng tin cậy, chiến dịch chưa thấy và lỗi can thiệp thực tế. |

Phạm vi triển khai và biên bản cũ nằm trong [WP05](../../wp/WP05/progress.md), [WP06](../../wp/WP06/progress.md) và [WP07](../../wp/WP07/progress.md). Ưu tiên kiểm tra khả năng phân tách của đặc trưng trên dữ liệu phát triển trước khi mở rộng mô hình. Giữ kín tập cuối.
