# Vì sao B0–B2 bỏ sót cả 45 ca dương?

**Đo được (measured).** Trên validation của [thí nghiệm gốc](../../docs/plan/module-3-risk-policy-audit.md), cả ba mô hình đều có recall 0/45 tại hai mức FPR. Muốn bắt ca dương đầu tiên bằng một ngưỡng chung trên điểm đã xuất, B1 phải chấp nhận ít nhất 42 ca âm và B2 cần 56. Ngân sách rộng nhất chỉ cho phép 18.

## Xếp hạng và ngưỡng

Trong 16.000 lượt phát triển, số dương / đủ điều kiện ở train, validation và calibration lần lượt là 243/11.520, 45/1.925 và 30/1.916. Validation loại 75 nhãn chưa biết. Tỷ lệ dương 2,338% là AP của điểm hằng. Brier của dự báo hằng theo tỷ lệ calibration là 0,02288974 (càng thấp càng tốt).

| Mô hình | AP thô → sau hiệu chỉnh | AUC sau | Brier | Số mức điểm thô → sau | FP tại 0,1% / 1% |
|---|---:|---:|---:|---:|---:|
| B0 | 0,02308 → 0,02338 | 0,5000 | 0,02288974 | 5 → 1 | 0 / 0 |
| B1 | 0,02658 → 0,02658 | 0,5051 | 0,02289244 | 1.661 → 1.661 | 1 / 18 |
| B2 | 0,02464 → 0,02464 | 0,4990 | 0,02288943 | 832 → 832 | 1 / 16 |

Với 1.880 ca âm, lấy phần nguyên của 1.880 × FPR được k = 1 hoặc 18. [Hàm fit](../../pipeline/risk/models.py) chọn số thực biểu diễn được kế tiếp phía trên điểm âm cao thứ k+1. So sánh ≥ loại toàn bộ nhóm bằng điểm tại biên. B2 đã lấy 16 ca âm, nhóm kế có 7 ca âm và 0 dương. Lấy cả nhóm sẽ thành 23, vượt 18.

- B0 dùng nhánh dự báo hằng 30/1.916 với hệ số góc 0. Cả 1.925 lượt bằng điểm. Ngay cả nhóm điểm thô cao nhất cũng gồm 71 âm và 1 dương (FPR 3,78%).
- B1 và B2 có hệ số Platt dương 1,01286 và 0,12558. Thứ hạng ca dương đầu tiên vẫn là 43 và 57, tương ứng FPR tối thiểu 2,23% và 2,98%. B2 có Brier thấp hơn dự báo hằng khoảng 0,00000031, dù không bắt được ca nào trong ngân sách.

## Tín hiệu có thể quan sát

[Thống kê từng cột](diagnosis.json) dùng AUC theo chiều giá trị tăng, giữ nguyên chiều dù AUC dưới 0,5. Trên validation, bảy cột biến thiên có AUC từ 0,4762 (số lượt nhận 24 giờ) đến 0,5121 (thiết bị đã gặp). AUC số tiền chuyển từ 0,5193 ở train xuống 0,4824 ở validation. Cả bốn chỉ báo người nhận đều hằng trên ba phần vì [dữ liệu mô phỏng](../../simulator/sentinel-pay-sim/generate.py) không cung cấp kết quả đối chiếu tên. [Bộ tạo đặc trưng](../../pipeline/risk/features.py) luôn trả UNAVAILABLE.

Theo mã sinh dữ liệu, trước các ngoại lệ kịch bản và nhãn chưa biết, xác suất dương là 2% nhân trọng số 0,4 / 1,9 / 0,7 theo loại nội dung được rút ngẫu nhiên, tức 0,8% / 3,8% / 1,4%. Tám chỉ số người gửi đầu có hệ số nhân đôi. Mười một cột không chứa nội dung hoặc chỉ số nội bộ này. Xác suất có đồng ý chia sẻ bằng chứng mặc định chỉ 20% ngoài ngoại lệ. Đây là tham số, chưa phải độ phủ bằng chứng đúng hạn.

**Suy luận (inferred).** Đổi ngưỡng trong ngân sách hoặc hiệu chỉnh đơn điệu tăng không giải quyết được thứ hạng hiện tại. AUC đơn biến gần 0,5 chưa loại trừ tương tác. Nên thử đối chứng trên nhiều seed phát triển, giữ nguyên ngân sách và so sánh cùng tập lượt với và không có tín hiệu nội dung đã đồng ý, có sẵn trước quyết định. Báo cáo riêng độ phủ, số ca dương có tín hiệu, TP và FP trên toàn tập. Không đưa chỉ số giả lập, mẫu nội bộ hoặc nhãn tương lai vào đặc trưng. Validation đã dùng để chọn mô hình và ngưỡng, nên kết quả này chưa đo khả năng tổng quát hay tác động giao dịch thật.

## Tái lập

Từ gốc kho mã, dùng môi trường đã cài phụ thuộc và thư mục đầu ra mới. Chỉ chuyển thư mục development của fixture chuẩn vào lệnh chẩn đoán. Không đọc tập cuối hay gói giữ kín.

~~~powershell
python -B simulator/sentinel-pay-sim/generate.py --output build/world --seed 42 --maturity-gaps
if ($LASTEXITCODE -ne 0) { throw "generator" }
python -B -m research.diagnostics build/world/development d6593f51765db15cc12198ab8b4adce6f13eef163b4e3f8a08bbb941759a2610 --seed 137
~~~

Hai lần chạy cho cùng SHA-256 của JSON tổng hợp. Khi chạy kiểm thử trước khi thêm mô-đun, kết quả là `ModuleNotFoundError: No module named 'research.diagnostics'`. Sau khi thêm, `python -B -m pytest -q research/test_diagnostics.py --tb=line` trả về `3 passed in 13.23s`.
