# ScamGuard AI · Nghiệm thu phần đã triển khai

**Kết luận. Tiếp tục thử nghiệm trong sandbox, chưa đưa vào luồng tiền thật.** Người chuyển có thể dừng để kiểm chứng người nhận, từ chối gửi ảnh, lấy lại biên nhận khi mất kết nối và yêu cầu hỗ trợ. Trong phép thử đối chứng hiện có, chưa có bằng chứng mô hình phát hiện thêm ca lừa đảo so với luật đơn giản.

[Ma trận nghiệm thu](10-acceptance-matrix.md) · [Bằng chứng chạy lại](../../wp/verification/results.txt) · [Nhật ký sửa và kiểm lại](../../wp/verification/decision.tsv) · [Sổ cổng phát hành](../release-gates.md)

## Phạm vi và cách kết luận

Mốc gốc `1201fb5` là phần đã commit trên nhánh sandbox khi bắt đầu. Nhánh kiểm tra `codex/verify-five-1201` dùng PostgreSQL 16.13, 50 migration và dữ liệu giả lập. Bộ kiểm thử tích hợp chạy trên `27e9013`. Sau đó `3e54dd7` chỉ giữ lại màu đường kẻ giữa các biên nhận để tránh xung đột với nhánh song song. Không đưa vào đây phần demo đang phát triển, lịch sử biên nhận xóa V51 hay thay đổi của 9Router sau mốc gốc. Không có Git remote để đối chiếu trực tiếp nội dung PR. Đã đọc lịch sử conversation 9Router, [kế hoạch đã review](06-pre-wp02.md), [SPEC](../../SPEC.md), [thiết kế](../DESIGN_v2.md), [mười hành trình](03-journeys.md) và báo cáo đầu vào ngày 16/12 có SHA-256 trùng với mục 06.

**Định hướng sản phẩm.** Ngân hàng, ví hoặc nhà cung cấp thanh toán là bên tích hợp dự kiến. Họ giữ quyền thanh toán. Người dùng có thể tự nhập đúng OTP và vẫn chuyển nhầm cho kẻ lừa đảo. Giá trị cần kiểm chứng là giúp họ kiểm tra đúng lúc, trong giới hạn báo nhầm và năng lực duyệt. Chưa có số liệu khách hàng thật, cam kết mua, tỷ lệ tiền thu hồi hoặc lợi ích ròng. Sáu cặp giao dịch host mô phỏng giữ nguyên kết quả khi chạy thêm chấm điểm song song.

**Đã đo** là kết quả từ lệnh, trình duyệt hoặc cơ sở dữ liệu. **Suy luận** là lợi ích dự kiến từ hành vi đó. FR là yêu cầu chức năng, NFR là yêu cầu phi chức năng, AC là điều kiện nghiệm thu. Một posting là một lần ghi sổ, có thể bao gồm nhiều dòng nợ và có. Một lần hủy hoặc một cảnh báo không chứng minh đã ngăn một vụ lừa đảo.

## Năm phạm vi đã kiểm tra

| Báo cáo | Kết quả đo trên dữ liệu thử | Giới hạn chính |
|---|---|---|
| [M1 · Ví và sổ cái](module-1-core-wallet-audit.md) | 32 yêu cầu tạo và 32 xác nhận đồng thời cùng khóa cho một lần ghi sổ. Hai lệnh 6 triệu VND cạnh tranh cho một 200 và một 422. Mất phản hồi rồi khởi động lại vẫn chỉ một biên nhận. | Chưa có cam kết độ trễ hoặc phục hồi mất toàn bộ DB. |
| [M2 · Dữ liệu và bằng chứng](module-2-data-evidence-audit.md) | 66 kiểm thử, 2 kiểm thử con và 9 tình huống đối chiếu qua TLS. Chỉ một trường hợp đạt trạng thái liên kết xác minh. | Mẫu chủ động chứa lỗi. Không dùng 1/9 làm tỷ lệ chính xác. |
| [M3 · Risk, Scam Check và đồ thị](module-3-risk-policy-audit.md) | B0, B1 và B2 đều tìm được 0 trong 45 ca dương. Chrome thử văn bản, ảnh, QR và rút đồng ý. Kafka phát lại 33 sự kiện thuộc 8 loại, biên nhận và thanh toán không đổi. | Tập validation được dùng để chọn ngưỡng. Chưa chứng minh hiệu quả ngoài mẫu. |
| [M4 · Điều tra, hỗ trợ và Protect](module-4-cases-protect-audit.md) | Hai người cùng nhận việc cho một 200, một 404. Bốn đề xuất chia đều cho hai người, 0 quyền giải ngân tự động. Đã kiểm ba loại kết quả khiếu nại. | Chưa có giao diện điều tra hoàn chỉnh, agent thực hay đánh giá với người dùng. |
| [M5 · Quản trị và đối soát](module-5-operations-audit.md) | Đối soát 10 tài khoản, 2 posting gồm một thanh toán và số dư đầu kỳ. Nợ và có cùng 10.005.000 VND, 7 nhóm sai lệch đều bằng 0 trước khi tiêm lỗi. Phát hiện thiếu số dư và thiếu sự kiện sau tiêm lỗi. | Chưa đo đủ thời gian tồn đọng, phục hồi toàn hệ hoặc hiệu quả chi phí. |

Các báo cáo mô-đun ghi mốc chạy riêng. Kết quả tích hợp dưới đây cập nhật các kết luận tại mốc gốc. Không cộng bộ con vào bộ tổng. Không dùng thời gian chạy pytest làm thời gian đáp ứng của dịch vụ.

## Đã đủ tiêu chí chưa?

**Chưa.** [Ma trận](10-acceptance-matrix.md) liệt kê từng yêu cầu và điều kiện gốc, liên kết đến đặc tả và bằng chứng. Trong 49 FR, có 8 đạt hành vi trong mẫu, 30 mới đạt một phần, 9 chưa đủ bằng chứng và 2 phụ thuộc quyết định bật tính năng. Trong 22 NFR, 17 có bằng chứng một phần và 5 chưa có phép đo phù hợp. Chưa NFR nào có đủ chứng cứ để ký duyệt toàn hệ. Chín hành trình có bằng chứng một phần. WF-10 chưa chứng minh được điều tra đa agent. Cả 13 tiêu chí thiết kế còn mở.

- **A** đã qua kiểm tra tự động trên `27e9013` cho hợp đồng, API, dữ liệu mẫu, migration, khôi phục và quét phụ thuộc. Bằng chứng lần chạy cụ thể ở [nhật ký](../../wp/verification/results.txt). Việc duyệt lịch sử chỉ áp dụng cho `9da883df`.
- **B** còn thiếu ma trận đồng thời và lỗi phối hợp xuyên gói. Hai lần kiểm đếm đầu ở Docker từng trượt. Khi chạy lại nguyên bản ở bản tích hợp, cả hai bài qua hai lần liên tiếp, tức 4/4 lượt. Chưa xác định nguyên nhân hai lần đầu.
- **C** cần bộ nhãn độc lập và so sánh cùng giới hạn báo nhầm. [Fixture quy mô lớn](../../wp/WP03/benchmark-fixture.json) có 1 triệu lượt trên 50.000 tài khoản nhưng có 0 nhãn validation và 0 nhãn calibration đủ tuổi trước lần chia kế tiếp.
- **D** cần trình điều tra, kiểm chứng nguồn, phản chứng, phân quyền và đánh giá con người. **E** cần tải phối hợp, phục hồi, chi phí và hồ sơ phát hành. Thử nghiệm với tiền thật vẫn bị chặn.

## Người dùng nhận được gì?

| Vấn đề gốc | Hành vi quan sát được và ý nghĩa | Còn phải đo |
|---|---|---|
| BP-01 · Xác thực đúng vẫn bị dụ | Với lệnh 5.000 VND, Chrome yêu cầu gọi lại qua số đã biết. DB có 0 thanh toán khi màn hình cảnh báo đang mở. | Số lệnh APP thực sự tránh được so với kiểm soát hiện hữu. |
| BP-02 · Khó hiểu tin nhắn | Luồng OTP, ảnh và hỗn hợp đưa lời khuyên. QR không rõ không mở liên kết. Rút đồng ý từ tab thứ hai loại nội dung chờ gửi. | Tỷ lệ hiểu đúng và chọn đúng bước tiếp theo. |
| BP-03 · Mệt mỏi vì cảnh báo | Có thể đi qua luồng thông thường không đính kèm. 8 lệnh mẫu cho 4 lần ghi sổ theo kịch bản. | Tỷ lệ bỏ dở giao dịch hợp lệ so với cảnh báo chung. |
| BP-04 · Hàng đợi quá tải | 4 đề xuất cho 2 người duyệt, mỗi người nhận 2, không tự cấp quyền khi hết chỗ. | Độ trễ hàng đợi và số hồ sơ bỏ sót mỗi ca trực. |
| BP-05 · Nguồn phân tán | Hai lệnh cùng hồ sơ vẫn nhận hai kết quả riêng. Quyền đọc chuyển theo phân công. | Độ đầy đủ của nguồn và chi phí điều tra liên hồ sơ. |
| BP-06 · Mất thời gian tổng hợp | Có lịch sử và API phân công. Chưa có phép đo số phút tiết kiệm. | Thời gian từ mở hồ sơ đến kết luận đã duyệt, kể cả thời gian sửa. |
| BP-07 · Báo cáo sai hại người nhận | Chuyển chủ không kế thừa báo cáo cũ. Thu hồi thẻ làm mất hiệu lực cảnh báo phụ thuộc. | Số người nhận hợp lệ bị ảnh hưởng và thời gian sửa sai. |
| BP-08 · Risk gặp lỗi | K4 trả 503 khi không lưu được quyết định. Tra cứu và thử lại cùng khóa vẫn chỉ một posting. | Tỷ lệ đáp ứng dưới lỗi hỗn hợp trong cửa sổ SLO. |
| BP-09 · AI có đáng dùng? | Ở ngân sách FPR 1%, số dương thật của B0/B1/B2 cùng bằng 0. Số âm bị gắn cờ lần lượt là 0, 18 và 16 trên 1.880. | Mức tăng recall ngoài mẫu, chi phí xử lý và bất lợi theo nhóm. |
| BP-10 · Nhầm bằng chứng | 9 tình huống gồm 2 sai khớp và 2 mâu thuẫn được tách khỏi liên kết xác minh. | Tỷ lệ gộp sai với danh tính và nguồn độc lập. |
| BP-11 · Không rõ tình trạng sau chuyển | Hỗ trợ có mã và lịch sử. Khiếu nại giữ nguyên, đảo kết luận hoặc chưa đủ căn cứ đều có thông báo, không tự hoàn tiền. | Thời gian phản hồi và tỷ lệ thu hồi có xác nhận. |
| BP-12 · AI lan truyền sai sót | Chưa có so sánh đa agent. Không có cơ sở gán mức giảm lỗi. | Sai sót lan truyền và tuyên bố thiếu nguồn trong AG0–AG7. |
| BP-13 · Sổ lệch trạng thái | Bảy nhóm đối soát khớp trên dữ liệu sạch. Thử làm sai biên nhận, số dư và outbox đều bị phát hiện. | Số tiền và tuổi sai lệch chưa giải quyết giữa host và sổ. |

## Đối chiếu mẫu và giới hạn

Protect giữ luồng chuyển tiền một cột. Đã áp dụng nền đen, panel than, cam với chữ tối và màu riêng cho cảnh báo từ [DESIGN v2](../DESIGN_v2.md). Hai vùng mở rộng tại 360, 375, 768, 1024, 1280 và 1600 px có **3/12** lượt đạt 44 px trước sửa và **12/12** sau sửa. Enter và Space mở, đóng báo cáo và giữ focus ở 375 px. Chưa chứng nhận WCAG, chưa đo khả năng hoàn thành tác vụ với người dùng. Bố cục timeline và lịch sử 62:38 của nhân viên không thuộc màn hình chuyển tiền này.

| Nhập lệnh | Trước khi ghi sổ |
|---|---|
| ![Tạo lệnh giả lập](../../wp/verification/protect-draft.png) | ![Yêu cầu xác minh độc lập](../../wp/verification/protect-warning.png) |

## Kiểm tra độc lập

Người thực hiện và người kết luận review tách biệt. Reviewer Core kiểm 128 mã băm, ba thư viện Tomcat trong JAR, dữ liệu thử HOLD và trường hợp thiếu số dư. Reviewer Python đối chiếu M2, M3 và M5, chạy 51 kiểm thử tập trung cùng 40 kiểm thử đồ thị và bằng chứng. Reviewer nghiệp vụ đối chiếu 94/94 dòng với nguồn. Review trình duyệt, mã JavaScript và trình chạy PostgreSQL xác nhận phần thay đổi trong phạm vi đã thử. Các kết quả không thay thế phê duyệt nghiệp vụ hay đánh giá người dùng.

Bản đầu có `3 failed, 187 passed, 2 subtests passed`. Bản sau có `193 passed, 2 subtests passed` gồm ba ca bổ sung, cùng 45 kiểm thử Java. Tomcat 11.0.27 được nâng lên 11.0.30 sau cảnh báo GHSA-hjgg-fgrg-v37h. Một lần OSV không tải được Jackson BOM và báo các bản cũ. JAR thực tế dùng 2.21.7. Khi truy vấn lại đủ năm đầu vào, OSV trả `No issues found`, có 6 gói cục bộ hoặc không quét được. Đã giữ nguyên các cổng kiểm tra.

## Ưu tiên tiếp theo theo tầm nhìn sản phẩm

1. Giữ quyền ghi sổ ở Core. Dùng bộ ca lỗi xuyên dịch vụ và các lần thử lại để đóng Gate B. Ghi lại giá trị truy vấn trong hai lần kiểm quyền nếu còn trượt.
2. Trước khi thử thêm mô hình, khóa cách lấy nhãn và kiểm tra vì sao 45 ca dương chưa được tách khỏi ca hợp lệ. So với host và đối chứng mạnh nhất trên cùng lưu lượng, trần FPR và nhân lực. Không điều chỉnh trên tập cuối.
3. Thử với người dùng được đồng ý, đo riêng tỷ lệ hiểu đúng, giao dịch hợp lệ hoàn tất, thời gian duyệt và tổn thất. Chỉ quy đổi ra VND khi có nhãn kết quả, mẫu số và chi phí thực.
