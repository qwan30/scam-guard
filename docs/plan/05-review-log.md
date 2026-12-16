# 05 · Nhật ký rà soát kế hoạch

Các ghi nhận dưới đây thuộc đợt 13/12. Xem [Gate A](../release-gates.md) và [vòng review sau A ngày 16/12](08-verification.md) để biết trạng thái tiếp theo.

[Trang chính](README.md) · [Quyết định cần chốt](01-contract-review.md) · [Ma trận truy vết](traceability.csv)

**Kết luận ngày 13/12/2026** — Kế hoạch đủ để bắt đầu WP01 và chuẩn bị hợp đồng. Cần đóng K1–K7 và chạy CI trên các artifact thật trước khi qua A. Mọi cổng A–E vẫn ở trạng thái NOT_STARTED. Pilot thật đang bị chặn.

## Vòng rà soát và thay đổi

| Vòng | Phát hiện và kết luận lúc kiểm | Thay đổi | Kiểm tra lại |
|---|---|---|---|
| 1 · Nguồn | Chưa thể triển khai trực tiếp. Bản cũ dùng chín giai đoạn, bản mới dùng 15 WP. Tên file ảnh A bị thiếu. Rà soát độc lập tìm thấy sáu điểm cần chốt trong hợp đồng | Ghi quy tắc ưu tiên và hash nguồn. Dùng DESIGN v2 cho hướng thị giác. Giữ z.jpg là giả định. Đưa sáu điểm vào K1–K6, thêm K7 để không bỏ lệnh worker và tài nguyên phụ | Đối chiếu dòng nguồn với từng quyết định, owner, cổng và ca thử. Đếm lại 152 hàng command trong 19 nhóm, đủ G01–G20. Chưa có registry thực thi |
| 2 · Bản kế hoạch đầu | Reviewer độc lập yêu cầu sửa. Có đủ ID nhưng thiếu 5 quan hệ BP–FR và 3 bàn giao theo cổng. FR-29 trỏ tới thử nghiệm không có audio. Nhận xét về created_at bỏ sót quy tắc chung A2.1 | Thêm BP-01 tới FR-05/13, BP-07 tới FR-40, BP-08 tới FR-45, BP-11 tới FR-41. Nối trực tiếp NFR theo A14.1. Bổ sung WP03 tại B, WP06/12 tại D. Ghi rõ M5, đồng bộ liên kết hai chiều và sửa K7 | Duyệt lại đủ quan hệ tối thiểu A14.1 và các WP theo §18.2. Đối chiếu A16 từng test với owner và gate. Mã QA-E tách khỏi thí nghiệm E |
| 3 · Đọc chéo kế hoạch | Hai FR tùy điều kiện chỉ ghi E trong CSV, trong khi cần quyết định trước C. Hai cách viết tên benchmark manifest có thể tạo bản lệch nhau. Một số mã RC viết tắt khó tìm riêng | Chốt ADR cho FR-28/29 trước C, kiểm lại tại E. Thêm danh mục bàn giao A9.2, A11.5 và §16.5, yêu cầu cùng hash manifest. Viết đầy đủ mã RC tại mỗi cổng | Đối chiếu cột gates với văn bản từng cổng, tên artifact, 19 lệnh make và liên kết nội bộ. Thêm nhật ký này để khép liên kết từ README |
| 4 · Kết luận kế hoạch | Một lần gọi lại reviewer dừng vì giới hạn sử dụng. Một reviewer độc lập mới đọc lại README, 01–04 và CSV, kết luận APPROVE ở mức kế hoạch, không thấy thiếu sót trọng yếu hoặc vòng phụ thuộc | Giữ nguyên điều kiện an toàn và thực thi. Ghi riêng các quyết định do người thực hiện đề xuất và giới hạn kiểm chứng | Chạy lại kiểm tra trên toàn bộ tệp đã lưu. Phạm vi duyệt độc lập là kế hoạch và ma trận, không bao gồm kết quả triển khai trong tương lai |

## Cách đối chiếu kết quả

| Phạm vi | Phương pháp và kết quả |
|---|---|
| Nguồn | So SHA-256 của sáu tệp đầu vào trước và sau khi lập kế hoạch. Không thay đổi. Đối chiếu 63 ID riêng của v1.2 gồm 9 BP, 6 WF, 36 FR và 12 thí nghiệm. Sáu mã thí nghiệm xuất hiện thêm ở A6.4 được tính một lần |
| Phạm vi mới | 275 dòng dữ liệu với 275 ID và 275 mã kiểm tra riêng. Gồm 13 BP, 10 WF, 49 FR, 22 NFR, 15 WP, 18 RC-T, 21 E, 84 câu hỏi, 13 UI và 30 ADR |
| Truy vết | Đọc CSV bằng Import-Csv, tra từng ID tại đúng dòng nguồn. Kiểm tra 23 P0, 24 P1, 2 P2. Mở rộng khoảng mã trong A14.1 thành 195 liên kết tối thiểu tới WF, FR, NFR và WP. Kiểm tra tham chiếu đích tồn tại và đường về giữa BP, WF, FR, NFR và E khi có liên kết |
| Thứ tự | Áp dụng phụ thuộc đóng gói ở §10.1, tách giao diện và phần thực thi sớm theo §18.2. Một thứ tự đóng hợp lệ là WP01 → 02 → 03 → 04 → 05 → 06 và 07 → 08 → 09 và 10 → 11 → 12 → 13 → 14 → 15. Các phần triển khai và thử nghiệm có thể bắt đầu sớm hơn theo bảng đợt |
| Sử dụng tài liệu | Kiểm tra liên kết nội bộ, cột bảng, dấu định dạng, ID trùng hoặc rỗng, 15 mục WP, 10 ca WF, danh mục regression theo cổng và các lệnh A9.3. Cột evidence chỉ địa điểm dự kiến lưu kết quả |

### Bằng chứng trước và sau khi sửa

Lần kiểm tra trước khi thêm nhật ký trả về `dead link 05-review-log.md`. Kiểm tra lại trên bảy tệp đã lưu không còn lỗi. ConvertFrom-Markdown nhận đúng sáu tiêu đề cấp một, 16 bảng và 41 liên kết, gồm 37 liên kết nội bộ và 4 liên kết tham khảo bên ngoài. Gitleaks báo `no leaks found` trong thư mục kế hoạch.

## Ranh giới kiểm chứng

Quy trình wf-review dùng kiểm tra tệp trực tiếp vì thư mục không có Git và CodeGraph chưa có chỉ mục. OCR delegate preview yêu cầu repo Git. OSV không thấy nguồn package để phân tích. Gitleaks kiểm tra bản tài liệu, không kiểm chứng an toàn của hệ thống sẽ xây. Không có bằng chứng từ hệ thống chạy, khảo sát người dùng, mô hình hoặc dữ liệu đối tác.

Khi sửa phạm vi, chủ WP cập nhật ma trận và đăng ký ảnh hưởng. QA kiểm các quan hệ liên quan, chạy lại ca âm và dương, ghi nhận phát hiện, người sửa và bằng chứng. Nếu còn lỗi nội dung, thiếu đầu vào hoặc có đường đi vòng qua cổng, tiếp tục sửa và review. Mọi thay đổi về quyền quyết định phải qua quy trình ADR và cập nhật nguồn ở Gate A.
