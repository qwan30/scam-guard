# 03 · Kiểm thử xuyên suốt và thiết kế tương tác

[Trang chính](README.md) · [Các WP](02-delivery.md) · [Ma trận](traceability.csv)

## Dựng môi trường kiểm thử

WP10/08 viết wireframe theo tác vụ, WP02/11 duyệt trạng thái và hành động được phép, WP15 chuyển từng dòng dưới đây thành ca Playwright trong `tests/e2e`. Mỗi ca có tài khoản giả, quyền, thời gian server, seed, bản policy, input và kết quả chuẩn. Dùng cùng tình huống để đối chiếu trình duyệt với lệnh HTTP, trạng thái Core, audit và sổ cái qua bộ kiểm thử được phân quyền. Không đưa quyền đọc DB cho web.

Tạo tenant A và B có ID tài nguyên giống nhau. Trong A, tách chủ lệnh, khách khác, analyst được giao, reviewer, người soạn và người duyệt policy, admin, Lab Operator, dịch vụ và host giả. Với mỗi luồng nhạy cảm, thử một người đúng quyền, một người sai quyền và một người vừa bị thu hồi quyền. Dữ liệu ở B không được xuất hiện kể cả trong gợi ý tìm kiếm, lỗi, log, báo cáo, link tải hay checkpoint.

## Bộ hành trình bắt buộc tại E

Lưu vết đã che thông tin theo `e2e/WF-xx/trace.zip` cùng phiên bản, ảnh các trạng thái, kết quả đối chiếu và lý do nếu thất bại. Đóng ca sau khi kiểm cả giao diện và hiệu ứng phía server. Cổng sớm chỉ kiểm phần được chỉ định ở [01](01-contract-review.md) và [04](04-validation-release.md).

| ID và chủ trì | Thiết lập và thao tác | Kết quả quan sát được và trường hợp phải thử lại |
|---|---|---|
| WF-01 · WP06/10 | Người gửi tự chọn text, ảnh hoặc QR giả lập. Xin consent theo mục đích, đọc đoạn đáng chú ý, đối chiếu người nhận, liên kết với lệnh phù hợp, xem cảnh báo rồi hủy | Hiện nguồn, độ bất định và cách xác minh độc lập. Thử QR không rõ, ảnh sai một số, nội dung không liên quan và worker chậm. Không truy cập URL hay tự đổi đích. Hủy trước ghi sổ có 0 posting |
| WF-02 · WP02/10/11 | Dùng hai lệnh cùng giá trị 5.000.000 VND, một người nhận mới hợp lệ và một trường hợp cần thêm kiểm tra. Chạy từng dòng trong bảng quyết định bên dưới | ALLOW hoàn tất bằng xác nhận thông thường, đúng một receipt. Số tiền lớn và người nhận mới không tự tạo kết luận gian lận. Kiểm 32 retry, thay số dư, sai nonce, thay epoch và hai thứ tự cancel/commit |
| WF-03 · WP08 | Nạp 1 triệu attempts, 50.000 tài khoản, 90 ngày. Thêm alert lặp, hub hợp lệ, case quá hạn và nhiều report cho một intent. Lọc theo SLA, phân công, tách/gộp và mở thành viên | Đối chiếu unique intents, attempts, posted, alerts, case và group theo cutoff. Đếm lại sau replay, đổi trang, mất worker và giao ca. Không trùng số tiền, không mất case hoặc lộ tenant. So với hàng đợi chỉ dedup |
| WF-04 · WP08/11 | Mở case có hai intent, bằng chứng ủng hộ lẫn bác bỏ. Chọn mốc thời gian, mở liên hệ và nguồn gốc. Một lệnh đề xuất release, lệnh khác chờ thêm thông tin | Reviewer độc lập xử lý từng intent, có lựa chọn INCONCLUSIVE. Kiểm tra xung đột người sửa, link hết quyền, xuất bản đã che dữ liệu và thao tác khi tắt graph/AI. Mở lại case không mở lại thanh toán |
| WF-05 · WP08/10/12 | Gửi report liên tiếp, nhận biên nhận, analyst kiểm nguồn và xét tag có thời hạn. Rút báo cáo, khiếu nại và yêu cầu xóa bằng chứng đang được dùng | Report trùng bị giới hạn và gộp theo luật. Không tự biến report thành nhãn. Tag hết hạn hoặc bị rút không còn ảnh hưởng. Theo dõi tiến độ xóa cả khi dữ liệu gốc mất quyền. Lịch sử tài chính giữ nguyên |
| WF-06 · WP11/13/15 | Risk Engineer so sánh host với host cộng advisory trên cùng replay. Preview policy, thử tự duyệt, nhờ người khác duyệt, chạy shadow và canary được phép. Gây drift và quay về bản trước | Không tự duyệt. Shadow không phát sinh hành động khách hàng, thay đổi được audit. Model sai checksum không được kích hoạt. Đối chiếu khác biệt theo cohort, số lỗi, chi phí và tải. Test outcome chưa xác minh không thành nhãn |
| WF-07 · WP02/10 | Tạo lệnh không có Scam Check. Ngắt kết nối trước và sau confirm, mở lại app. Thử dữ liệu người nhận không khả dụng và bằng chứng tới sau | Luôn đánh giá rủi ro. Lấy lại trạng thái server, giữ reference và key khi chưa rõ kết quả. Nếu chưa biết ID thì replay lệnh tạo y hệt để lấy ID. Không ép upload, không tạo lệnh kép. Bằng chứng đến muộn không tự sửa lịch sử |
| WF-08 · WP08/10 | Chọn giao dịch đã POSTED, mở incident có sẵn reference, nhận hướng dẫn và yêu cầu bổ sung. Thử từ chối, hết hạn, kết quả không rõ. Chạy thêm appeal cho intent bị từ chối nhầm | Có thời điểm cập nhật dự kiến, tình trạng tiền, kênh hỗ trợ chính thức và thông báo không trùng. Xác nhận đã đọc tách khỏi trạng thái giao. Không hứa hoàn tiền. Appeal được chấp nhận cho phép khởi tạo lệnh mới |
| WF-09 · WP04/12 | Sửa liên kết sai, rút quyền lúc confirm, phát lặp event, làm lệch projection và giả lập host chưa biết kết quả. Chạy đối soát, sửa có phê duyệt và restore | Nếu thu hồi commit trước thì lệnh cũ không thể post. Nếu post trước thì giữ lịch sử và tạo correction. Brief cũ mất hiệu lực. Phát lại không tăng số dư. Unknown còn hiển thị đến khi có bằng chứng. Không tự gửi lại hoặc đảo sổ |
| WF-10 · WP08/09 | Trên cùng case phức tạp chạy deterministic, AG3, multi và auto. Mở trích dẫn, đánh dấu nhận định sai, đổi quyền và hủy trong lúc chạy. Thử worker trễ và mâu thuẫn nguồn | Phản chứng và dữ liệu còn thiếu hiển thị rõ. Chỉ xuất kết quả đã qua verifier. Nguồn bị rút không dùng lại. Giới hạn chi phí toàn job có hiệu lực. Quyết định do người có quyền đưa ra, xử lý thủ công vẫn tiếp tục |

## Các nhánh thanh toán cần chứng minh ở B, kiểm lại ở E

| Kết quả Core | Hành động người dùng và trạng thái | Điều làm ca thất bại |
|---|---|---|
| ALLOW | ALLOW_READY → xác nhận đúng intent và còn hạn → POSTED | UI đòi thêm bằng chứng hoặc tự post khi chưa xác nhận |
| WARN | WARN_PENDING → đọc lý do → xác minh độc lập, hủy hoặc ghi nhận cảnh báo rồi xác nhận theo policy | Ghi nhận thay cho control bắt buộc, dùng lại acknowledgement sai phiên bản |
| STEP_UP | STEP_UP_PENDING → hoàn tất đúng loại IDENTITY hoặc CONTEXT_VERIFICATION → xác nhận còn hiệu lực | Dùng lời tự xác nhận thay cho challenge, cho qua khi challenge hết hạn |
| HOLD | HELD kèm case và review request bền vững. Hiện “Tiền chưa chuyển. Số dư chưa bị giữ và sẽ được kiểm tra lại khi bạn xác nhận.” Có hạn, trạng thái, hủy và quyền yêu cầu xem lại | Giữ tiền, tự gia hạn hoặc tự post. Tạo HOLD khi không lưu được case. Đổi trạng thái mọi intent cùng group |
| DENY | DENIED theo policy xác minh được hoặc xét duyệt đúng phạm vi. Cho biết cách đề nghị xem lại | DENY vì score, OCR, dữ liệu thiếu hoặc report đơn lẻ. Mở lại chính intent terminal |
| RETRY_REQUIRED hoặc UNAVAILABLE | Action null, không cấp quyền. Hiển thị sự cố kỹ thuật và thao tác thử lại, hủy, xem trạng thái theo Core. Có kết quả lưu bền trả 2xx, không lưu được trả 503 | Hiện thành công theo suy đoán, gán lỗi thành gian lận hay im lặng cho qua |

**Thử theo đồng hồ kiểm soát được.** Mốc đề xuất là quyết định 120 giây, review 10 phút khi có người trực, HOLD tối đa 30 phút và grant 120 giây giới hạn bởi hạn gốc. Thử ngay trước, đúng lúc và sau từng hạn. TTL của quyết định không thay cho deadline của HOLD. Mỗi lần duyệt release phải đánh giá lại, yêu cầu xác nhận mới và tiêu thụ grant cùng posting. Lý do cũ được miễn đúng phạm vi, lý do mới có thể giữ lại. Hết tiền sau khi duyệt trả `422 INSUFFICIENT_FUNDS_AFTER_REVIEW`, vô hiệu grant và quyền trong cùng giao dịch, về RETRY_REQUIRED hoặc EXPIRED. Không ghi sổ.

**Kiểm tra retry.** Lease claim đề xuất 30 giây, thời hạn client retry 24 giờ, cửa sổ trả lại kết quả 7 ngày. Tách lease xử lý job. Với request giống hệt đã hoàn thành, kiểm quyền hiện tại trước khi trả biên nhận cũ đã lọc. Thay body hoặc expected version trên cùng key trả 409. Với mutation mới thiếu hoặc sai If-Match trả 428 hoặc 412. Replay tài chính quá hạn trả 410 và tham chiếu nếu còn quyền. Giữ tombstone suốt vòng đời ledger. Test crash lúc giao quyền xử lý, worker cũ không thể ghi.

## Nghiệm thu thiết kế theo nhiệm vụ

Áp dụng [DESIGN v2](../DESIGN_v2.md) cho ngôn ngữ thị giác chung. Dùng các mốc dưới đây để tạo bản thử, sau đó đo trên giao diện có dữ liệu thật của sandbox. Bằng chứng từng mục UI-01–13 gồm ảnh, thao tác bàn phím, cây accessibility, dữ liệu kỳ vọng và quyết định của UX/QA.

| Checklist | Cần xây | Cách kiểm tra |
|---|---|---|
| UI-01–04 | Bộ token dùng chung, lưới 4 px, nền đen, shell `#131313`, panel `#222222`. Cam `#E97407` với chữ tối `#14100C`. Desktop có rail rời, khung bo góc, hai tầng công cụ, vùng biểu đồ/lịch sử khoảng 62:38. Lịch sử tìm kiếm được là panel phải mặc định | So ảnh tại 1280 và 1600 px. Mở decision inspector theo yêu cầu, quay lại đúng dòng. Queue và admin có thể dùng bảng toàn chiều rộng. Protect ưu tiên lệnh, người nhận, số tiền và hành động |
| UI-05–07 | Tiền vào trên trục zero, tiền ra bên dưới, cùng thang đo. Ghi đơn vị, múi giờ, bucket, cutoff, phạm vi và bộ lọc. Lựa chọn khác cảnh báo, chiều tiền khác mức rủi ro. Hiện điều đã biết, phản chứng, phần thiếu và việc được phép | Đối chiếu tổng bucket với danh sách đã lọc, phân biệt attempted và posted. Chọn bằng bàn phím làm nổi dòng tương ứng, không tự ra quyết định. Timeline, bảng và đồ thị giữ cùng scope. Không biểu diễn khoảng trống thành số 0 |
| UI-08–09 | Server lọc, sắp xếp ổn định, cursor và kết quả giới hạn. Bắt đầu thử 50 dòng, 1–2 hop, tối đa 50 node/100 cạnh mỗi lần, timeout 2 giây. Xem quan hệ bằng danh sách, có thể bật đồ thị 2D khi cần | Đo trên hub lớn, kiểm has_more/truncated, độ mới, nguồn và khả năng mở chi tiết. Test tắt graph. Chỉ hiện score có thang đo và quyền. Không hiển thị xác suất giả, ngưỡng nội bộ cho khách hoặc phần trăm readiness không có phép đo |
| UI-10–12 | Thiết kế các trạng thái đang tải, rỗng, thiếu, một phần, cũ, lỗi, quá hạn, vô hiệu, mất quyền. Dưới 768 px dùng một cột, 768–1023 dùng drawer, 1024–1279 chỉ chia khi đủ rộng, từ 1280 dùng bố cục desktop | Thử 360, 768, 1024, 1280, 1600 px, zoom và chuyển kích thước giữa tác vụ. Giữ selection, filter, vị trí, focus. Test screen reader tiếng Việt, thứ tự tab, giảm chuyển động, vùng chạm mục tiêu 44 px, bảng thay canvas. Nêu rõ thao tác không hỗ trợ trên mobile |
| UI-13 | Trình bày nguồn, thời điểm, mức độ chắc chắn, nhân vật thực hiện và hậu quả theo từng lệnh. Hiển thị đề xuất AI tách khỏi phê duyệt có lý do | Thử sai role và đổi quyền ngay trước gửi. Kiểm tra server từ chối, audit và thông báo. Không có hành động khóa tài khoản lấy từ ảnh mẫu |

**Kiểm tra nhanh token.** Tính theo độ chói tương đối sRGB của các màu đặc trong DESIGN v2 L83–87. Chữ `#14100C` trên nền cam thường, hover và pressed lần lượt đạt 6,28:1, 8,00:1 và 5,46:1. Chữ trắng trên cam thường chỉ đạt 3,01:1. Dùng chữ tối như bảng token quy định. Phép tính này chưa tính lớp phủ, trạng thái khác và cách trình duyệt kết xuất.

Đối chiếu [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/#contrast-minimum) trên các luồng chính, gồm tương phản chữ thường tối thiểu 4,5:1 và chữ lớn 3:1 theo tiêu chí áp dụng. Đo trên nền và trạng thái thực tế, kiểm tra cả focus, lỗi biểu mẫu, thông báo trạng thái, thao tác không dùng chuột và hoàn tất thanh toán có thể kiểm tra lại. Kiểm thử tự động đi cùng thao tác thủ công. Nếu chưa có nghiên cứu người dùng, giữ kết quả hành vi ở mức `PROXY_ONLY`.
