# Sentinel AI · Kế hoạch triển khai toàn bộ sandbox

**Kiểm định V52 và tích hợp V53** · [Quyết định, 10 hành trình và kết quả mô hình](../../wp/validation/README.md) · [Bằng chứng thực thi](../../wp/validation/runs.txt) · [Giá trị và chi phí giả định](../../wp/validation/value.md)

**Rà soát trên PostgreSQL V50** · [Kết luận theo 5 mô-đun và 13 vấn đề người dùng](09-sandbox-audit.md) · [49 FR, 22 NFR, 10 hành trình và 13 tiêu chí UI](10-acceptance-matrix.md) · [Kết quả kiểm thử](../../wp/verification/results.txt)

**Cập nhật 16/12/2026** · Dự án ScamGuard AI · Sản phẩm Sentinel AI · [SPEC hiện hành](../../SPEC.md#review-1)

**Lịch sử WP01 và WP02.** WP01 đã qua Gate A trên bản 9da883df. [WP02](../../wp/WP02/exit.md) đã có dịch vụ Core, sổ cái và kiểm thử giao dịch. [Bản rà soát trước WP02](06-pre-wp02.md) giữ nguyên quyết định về sản phẩm, dữ liệu và chi phí. Xem kết luận kiểm định theo phiên bản ở đầu trang.

Kết quả cần bàn giao là một sandbox B2B2C chạy từ yêu cầu chuyển tiền đến quyết định, ghi sổ, điều tra, khiếu nại, sửa sai và đánh giá lại chính sách. Mọi giao dịch dùng dữ liệu giả lập. Người chuyển tiền vẫn được bảo vệ khi không gửi ảnh. Nhân viên xử lý được vụ việc khi AI hoặc đồ thị ngừng hoạt động. Đội Risk có thể lặp lại phép đo và quay về phiên bản an toàn.

| Cần làm gì | Tài liệu làm việc | Ai chủ trì |
|---|---|---|
| Chốt nguồn, xử lý mâu thuẫn, dựng bộ hợp đồng đầu tiên | [01 · Rà soát nguồn và Gate A](01-contract-review.md) | Tech Lead và chủ nghiệp vụ |
| Chia đầu việc, xác định đầu vào, thứ tự tích hợp và điểm kết thúc từng WP | [02 · Lộ trình WP01–WP15](02-delivery.md) | Delivery Lead và từng chủ WP |
| Thiết kế luồng, tạo fixture và viết kiểm thử xuyên suốt | [03 · Mười hành trình và nghiệm thu UI](03-journeys.md) | Product, UX và QA |
| Chốt phép đo, xử lý sự cố, triển khai và thu hồi bản phát hành | [04 · Đánh giá và phát hành](04-validation-release.md) | Evaluation Lead, SRE và người duyệt độc lập |
| Tra yêu cầu, ca thử, chủ sở hữu và bằng chứng | [Trạng thái thực thi](../traceability.csv) và [ma trận kế hoạch gốc](traceability.csv) | QA quản lý cùng các chủ WP |
| Xem các vòng kiểm tra, chỉnh sửa và giới hạn của kết quả | [05 · Nhật ký review](05-review-log.md) | Người rà soát kế hoạch |
| Quyết định trước WP02, kiểm tra nguồn và kết quả hồi quy | [06 · Kế hoạch](06-pre-wp02.md) · [07 · Nguồn](07-sources.md) · [08 · Xác minh](08-verification.md) | Product, Risk và Evaluation Lead |

## Đường đi tới bản phát hành

| Cổng | Điều kiện vào và việc cần chứng minh | [Trạng thái](../release-gates.md) |
|---|---|---|
| A · Contract Alpha | WP01 cùng phần hợp đồng WP02/03/04/05/08/09/11/12/13/14. [Biên bản bản dựng gốc](../release-gates.md) và [hồi quy sau A](08-verification.md) tách riêng | PASS · 9da883df |
| B · An toàn tài chính | [Các ca thanh toán, duyệt và đối soát](../../wp/validation/README.md) đã có bằng chứng sandbox. Chờ hoàn tất ma trận RC và phê duyệt chính thức. | IN_PROGRESS |
| C · Dữ liệu và đánh giá | [Đã đo B0–B2](../../wp/validation/aggregate.json). Không mô hình nào đạt đồng thời hai ngưỡng. Còn các nhóm B, M, P và kiểm định dữ liệu. | IN_PROGRESS |
| D · Điều tra | Sau A, WP08/09 phối hợp WP06/07/11/12. Kiểm tra thao tác thủ công, truy nguồn và so sánh các tác tử trên mô hình thật | NOT_STARTED |
| E · Tích hợp sandbox | A–D đạt, đóng WP01–14, WP15 và L1–L7. Chạy đủ hành trình, tải hỗn hợp, phục hồi, khả năng tiếp cận, host giả lập và demo CPU | NOT_STARTED |

B, C, D có thể chuẩn bị đồng thời sau A. B chỉ lấy **phần tài chính** của WP11/12. C có thể dùng bản phát lại chính sách đã khóa trước khi WP11 hoàn tất. D dùng giao diện sửa sai đã kiểm thử rồi chạy lại trên bản tích hợp. Không yêu cầu toàn bộ WP13 hoàn tất trước C hoặc D. Cách chia này giữ đúng phụ thuộc tại §10.1 và §18.2, tránh vòng chờ giữa tích hợp và đánh giá.

## Phạm vi và quyền quyết định

- **Bắt buộc** gồm 23 FR mức P0, 24 FR mức P1, đủ 15 WP, 10 WF, 22 NFR, 18 ca hồi quy A16 và các thí nghiệm bắt buộc. Luôn triển khai và đo B4/B4a cùng phương án nhiều tác tử. Chỉ bật mặc định nếu kết quả và phê duyệt cho phép. Kết quả âm vẫn phải công bố.
- **Có điều kiện** gồm FR-28 và FR-29. Đề xuất để tắt khi chưa có căn cứ về quyền sử dụng và lợi ích. WP01 mở ADR, chủ tính năng ghi quyết định trước khi khóa benchmark, WP15 kiểm tra lại trước E. Tra bảng điều kiện trong [04](04-validation-release.md). Kiểm tra QR/link cục bộ, ảnh, OCR và xử lý văn bản vẫn bắt buộc.
- **Giới hạn** gồm tiền giả lập, host mô phỏng, không dùng dữ liệu riêng của ngân hàng, không kết nối MoMo/SIMO, không tự phong tỏa tài khoản, không giám sát nền và không hứa hoàn tiền. Pilot thật giữ trạng thái `BLOCKED_REAL_PILOT`.
- **Quyền duyệt** thuộc về người khác với tác giả ở bước nhạy cảm. Product chịu trách nhiệm hành vi khách hàng, Core giữ quyền ghi sổ, Risk duyệt quy tắc, chủ dữ liệu duyệt nguồn, QA/Evaluation giữ tập kiểm thử, Security và SRE ký bằng chứng an toàn và phục hồi. Các vai trò là đề xuất phân công, chưa gán nhân sự hay ngày giao hàng.

## Dùng ma trận trong buổi lập kế hoạch

1. Lọc `owner_wp` theo mã WP. Cột `gates` cho biết nơi phải nộp bằng chứng, có thể gồm nhiều cổng. Cột `source_line` dùng số dòng từ 1 trong đúng phiên bản nguồn. `links` nối sang các mã liên quan. Trên hàng WP, `gates` liệt kê các mốc bàn giao chính. Để tìm đầy đủ phần việc phối hợp, lọc theo cả `owner_wp` và `gates` trên mọi loại hàng. Ví dụ, WP14 hỗ trợ RC-T14 tại C dù điểm kết thúc của WP14 nằm ở E. Tiền tố `QA-` phân biệt 84 câu hỏi A14 với các thí nghiệm E và mã guard G. `UI-` đánh số theo thứ tự checklist DESIGN v2.
2. Mỗi hàng là một yêu cầu hoặc một nhóm kiểm thử có ID ổn định. Trước khi viết tính năng, tách nhóm thành các ca cụ thể trong `docs/traceability.csv` của repo triển khai. Mã kiểm thử trong ma trận là mã dự kiến. Gắn lệnh chạy, fixture, kết quả mong đợi, đường dẫn kết quả thực, hash bản dựng, người duyệt và trạng thái từng ca. Với yêu cầu qua nhiều cổng, phân biệt bằng chứng hợp đồng, chạy thực và kiểm thử lại ở E.
3. Ví dụ, lọc `FR-41` rồi theo `WF-02` tới ca cấp phép lại. Thử chi tiêu ở lệnh khác trong thời gian chờ, đối chiếu `RC-T13` và `NFR-08`. Xác minh phản hồi 422, grant cũ mất hiệu lực, bút toán không phát sinh và người dùng biết bước tiếp theo.
4. Khi nguồn thay đổi, đối chiếu hash và ID, đánh dấu lại các bằng chứng bị ảnh hưởng, cập nhật ADR, sinh lại hợp đồng và chạy lại kiểm thử tương ứng. Hồ sơ thực thi nằm trong `docs/implementation-status.md` và `docs/release-gates.md` của repo triển khai.

**Tiêu chí dừng vòng review kế hoạch** là mọi yêu cầu có đường thực hiện và kiểm chứng, không còn phụ thuộc vòng hoặc cam kết chưa có bằng chứng, mọi quyết định còn mở có người xử lý và thời điểm chặn cụ thể. Việc hoàn thành kế hoạch không cấp quyền triển khai tiền thật hay xác nhận bất kỳ cổng sản phẩm nào.
