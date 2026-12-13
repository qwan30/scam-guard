# Giả thuyết trước thí nghiệm

Nguồn là §11.2, A5, A6 và A14 trong [SPEC.md](../SPEC.md). Mọi hàng đều chưa đo. Chủ đánh giá khóa [kế hoạch](../contracts/benchmark/study-plan.yaml), dữ liệu, tập ca, rubric, giới hạn tính toán, điểm vận hành, biên chấp nhận và ≥5 seed cho so sánh ngẫu nhiên trước thí nghiệm. Dùng cặp cùng mẫu, giữ timeout, lỗi và nhãn chưa chín trong báo cáo, công bố bất đồng và CI theo nhóm.

| ID | So sánh có kiểm soát | Điều kiện không chọn ứng viên |
|---|---|---|
| H-CTX | Thêm bằng chứng tự nguyện đã gắn đúng lệnh so với giao dịch đơn thuần | Không tăng recall APP ở cùng mức cảnh báo nhầm hoặc giảm an toàn khi thiếu bằng chứng |
| H-GRAPH | Đồ thị theo thời gian so với hành vi cục bộ | Không cải thiện ở cùng năng lực duyệt hoặc có thông tin tương lai |
| H-EFF | B3a so với B4 và B4a trên cùng phần cứng | Không đạt biên chất lượng, độ trễ hay tài nguyên đã khóa |
| H-TRUST | Xác minh, từ chối khi thiếu dữ kiện và chặn phiên bản cũ sau sửa sai | Còn hành động sai quyền hay dựa trên dữ kiện đã thu hồi |
| H-MAS | AG0–AG7 cùng ca, công cụ, hạn và ngân sách | Không đạt biên thời gian xử lý hoặc giảm độ chính xác, độ phủ phản chứng hay an toàn |
| H-UX | Cảnh báo có bước hành động so với thông báo chung | Tăng ma sát hợp lệ quá biên hoặc không cải thiện chọn đúng bước |
| H-OPS | Nhóm ca và quy trình sửa sai so với hàng đợi từng ca | Che ca thành viên, không giảm việc trùng hoặc tăng tuổi hàng đợi |

Khi thiếu người tham gia, ghi PROXY_ONLY. Khi thiếu quyền, môi trường hay nguồn dữ liệu bắt buộc, ghi BLOCKED. Đánh giá đầy đủ cả ứng viên thua và báo chi phí trên 1.000 lần thử, mỗi ca duyệt và mỗi ca đúng, kể cả chi phí thất bại.
