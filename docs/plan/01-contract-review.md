# 01 · Rà soát nguồn và công việc trước Gate A

[Trang chính](README.md) · [Lộ trình tiếp theo](02-delivery.md)

> **Hồ sơ lịch sử trước Gate A.** K1–K7 đã đóng trên [9da883df](../release-gates.md). Khi triển khai đọc [SPEC hiện hành](../../SPEC.md), [ADR](../adr/README.md) và [thay đổi sau A](08-verification.md). Hash bên dưới nhận diện tài liệu gốc.

## Căn cứ chọn nguồn

| Nguồn đã kiểm tra | Kết quả đối chiếu | Quy tắc sử dụng |
|---|---|---|
| [SPEC v1.3.1](../Sentinel_AI_SPEC_v1.3.1_Contract_Closure.md) | SHA-256 `33a8899cc33cf06821db811b9468ef01fca62f2bf99a3f41a0700c9d69c2fd99`. Dòng 5–21 và 1005–1040 ghi rõ trạng thái đề xuất | Dùng §0–10 cho phạm vi, §12–18 cho nghiệp vụ và các mục chuyên trách A1–A3, A7–A10 cho hợp đồng. A14 và A16 giúp truy vết |
| [SPEC v1.2](../Sentinel_AI_SPEC_v1.2_Product_First.md) | SHA-256 `e9aae46f5011b7cbd70bcbc5d86242ba99bc255ca3254f741ce4e737d30356df` khớp dòng 17 của v1.3.1. Đối chiếu 36 FR cũ thấy FR-27 bổ sung danh tính dịch vụ có giới hạn quyền. Ưu tiên và tiêu chí của 36 FR được giữ | Lưu làm lịch sử. Dùng WP01–15 và cổng A–E của bản mới thay cho chín giai đoạn cũ. Giữ BP, WF, FR và thí nghiệm gốc khi mở rộng |
| [DESIGN v2](../DESIGN_v2.md) | SHA-256 `bd31efe02d28717a843b8425399388ce2b83e3b4908d9d36733f032d34948f70`. Dòng 3–8, 22–28, 655–673 phân biệt hướng đã chọn với chi tiết còn thử nghiệm | Dùng hướng Reference A cho workstation. Xác minh token và tương tác bằng tác vụ. Quyền, ý nghĩa số liệu và khả năng tiếp cận có ưu tiên cao hơn hình mẫu |
| [z.jpg](../z.jpg), [Reference B](../295e50cf6f63aa3ddc0c370fc2d2fb9a.webp), ảnh `wm_…jpg` | Đã xem cả ba. `download.webp` không có trong thư mục. `z.jpg` có thanh điều hướng rời, biểu đồ tiền vào/ra và lịch sử bên phải phù hợp mô tả A. B có bố cục đỏ, ảnh wm là màn hình incident nền sáng | Xem z là ảnh đối chiếu tạm. UX xác nhận nguồn trước duyệt hình ảnh. Chỉ mượn ý tưởng xem bằng chứng từ B, không thêm quyền khóa tài khoản. Không sao chép người, nhãn hiệu hay dữ liệu trên ảnh |

Thư mục khảo sát có ba Markdown và ba ảnh, chưa có kho Git, mã nguồn, migration, tập kiểm thử hay log đo lường. Không sửa hoặc đổi tên các nguồn này. Khi lập repo triển khai, WP01 tạo một `SPEC.md` có hiệu lực, ghi xuất xứ và hash vào `docs/contract-index.json` bên ngoài spec. Bản cũ chỉ ở khu vực lưu trữ có version. Chỉ tạo `DESIGN.md` chính thức sau khi duyệt. A15 giữ trạng thái xác minh nguồn nghiên cứu riêng, không suy ra quyền sử dụng dữ liệu từ một trích dẫn.

## Bảy quyết định hợp đồng cần chốt

Số dòng dưới đây áp dụng cho SPEC v1.3.1 đúng hash trên. Đây là phát hiện trên tài liệu. Chưa có lỗi runtime nào được tái hiện. **Không tự chọn cách xử lý khi triển khai.** Với mỗi xung đột, dừng phần phụ thuộc, mở mục P0 theo §18.1, đối chiếu đề xuất với chủ nghiệp vụ và Security, duyệt ADR, sửa nguồn đang có hiệu lực, sinh lại artifact và chạy ca âm lẫn ca dương. Chỉ đóng khi có bằng chứng CI. Có thể tiếp tục thiết kế fixture và các phần độc lập.

| Mã và vị trí | Tình huống gây sai | Đề xuất để duyệt tại A | Chủ trì và phép thử cần chạy lại |
|---|---|---|---|
| K1 · §12.7 L638, A3 L1492, 1514–1515 | `/risk/evaluate` được mô tả vừa nội bộ vừa B2B. Ánh xạ cùng DTO có thể đưa lý do nội bộ sang host | ADR-013/028 phân quyền theo principal. Dành endpoint này cho nội bộ. Partner dùng `/integrations/assessments` và bản chiếu đã lọc. Chốt cả quyền đọc decision theo ID | WP02/05/14, E. Thử credential đối tác cùng và khác tenant. Chỉ nhận trường được phép, không có quyền cấp phép hay ghi sổ |
| K2 · L1181–1182, 1208, 1333–1342, 1369–1371 | Hàng `bind_or_revoke_evidence` chỉ ghi G11. Sinh máy trạng thái từ đó làm mất kiểm tra G10 khi gắn mới | ADR-014/027 tách hai lệnh hoặc ghi điều kiện lựa chọn guard có thể thực thi. Gắn cần G10, thu hồi dùng G11. Kiểm tra lại đồng ý, hash lệnh, epoch và kết quả quét theo từng bước | WP02/04, B. Gắn hợp lệ không tạo deletion job. Thu hồi khi đang đánh giá làm kết quả cũ vô hiệu. Gắn lại khi HELD tăng revision, hủy grant cũ, giữ hạn gốc |
| K3 · L636, 1164, 1184, 1242–1250, 1530 | API có approve/promote, khối model thiếu lệnh approve. G13 một mình không mô tả ai ghi nhận phê duyệt ở bước nào | ADR-006/027 ghi lệnh duyệt theo version, điều kiện vào canary, quan hệ với promote/activate và active pointer. Ràng buộc duyệt độc lập trước kích hoạt, kiểm tra cả rollback | WP05/11, C và E. Tác giả tự duyệt, thiếu duyệt hoặc đổi checksum phải bị từ chối. Phiên bản đã duyệt đúng hash mới được dùng. Rollback tăng epoch |
| K4 · L511, 529–545, 1206, 1369, 1579, 1976 | Dòng xử lý timeout gộp DEGRADED với retry. Client có thể coi retry là quyết định có action | ADR-002/024 phân ba nhánh. Fallback được duyệt và đủ authority mới cho DEGRADED kèm action. Nếu đã lưu retry thì 2xx với action null. Không lưu được kết quả trả 503 và đọc trạng thái | WP02/05/14, B và E. Ngắt Risk với và không có fallback, rồi ngắt DB. So HTTP, envelope, trạng thái đọc lại và số posting. Hai nhánh cuối không cấp phép |
| K5 · L533, 1207, 1501–1504, 1571–1575 | UI có `CONFIRM_WARNING` nhưng chưa quy định adapter ghi `WARN_ACK`. Dễ bỏ qua bước xác nhận hoặc dùng lại trên lệnh khác | ADR-026/027 định nghĩa lệnh ghi nhận riêng hoặc adapter nguyên tử, ràng buộc decision, hash, expiry, phiên bản và nonce. Ghi nhận cảnh báo không thay xác nhận cuối | WP02/10, B. Thiếu, quá hạn, sai intent, bấm hai lần rồi mất mạng. Lệnh hợp lệ chỉ có một receipt, mọi lần replay đều kiểm tra quyền |
| K6 · L1356–1366, 1371, 1507–1508, 1960–1964 | Sau khi mất quyền đọc evidence, khách vẫn cần biết yêu cầu xóa đã tới bước nào | ADR-010/028 thêm bản chiếu trạng thái theo mã yêu cầu opaque, ví dụ `GET /deletion-requests/{id}`. Tách quyền xem biên nhận khỏi quyền đọc nội dung | WP04/10/12/14, E. Thu hồi ngay, thử lỗi một store, kiểm tra PARTIAL, COMPLETED_ONLINE, hết hạn backup rồi COMPLETED. Tenant khác không xem được. Restore không làm sống lại dữ liệu |
| K7 · L1164, 1193–1367, 1371, 1417 | Bảng seed chưa phủ mọi tài nguyên có thể sửa. L1371 yêu cầu bổ sung các lệnh ngoài seed. Với DDL, L1379 đã quy định trường thời gian dùng chung, cần kiểm tra migration áp dụng đúng cho index L1417 | ADR-025/027 buộc đối chiếu DDL với truy vấn, khai báo trường thời gian và tie-breaker. Bổ sung command map cho tags, links, interventions, client, outcome, membership, consent, batch, export, lab và tác vụ nền | WP01/02/03/08/14, A. Migration trên DB trống, tạo toàn bộ index, thử phân trang khi trùng giờ. So tập mutation và worker với registry hai chiều. Bỏ một adapter phải làm CI đỏ |

**Các điểm đã có quy tắc áp dụng.** §14.3 và A6.4 yêu cầu ít nhất 5 seed cho so sánh ngẫu nhiên, đáp ứng cả mức 3+ trong A5.4. §18.2 L1029 liệt kê đầy đủ nhóm đóng góp Gate A, rộng hơn ví dụ L419. A2.3 L1454 yêu cầu tiền tố tenant kể cả khi cột key chỉ ghi ID. §8.2 và A3.1 hạn chế công bố ngưỡng, vì vậy chỉ hiển thị thông tin timeline rủi ro theo projection đã duyệt. Khi chưa có quyền, ẩn trường ở server.

## Trình tự triển khai WP01

| Bước | Đầu ra trong repo triển khai | Kiểm chứng trước khi bàn giao |
|---|---|---|
| A0 · Product và Tech Lead | Chốt actor, host giả lập, giả thuyết §11, nguồn dùng được, mã yêu cầu, đường dẫn bằng chứng. Tạo repo theo A9.2, pin toolchain, CI và tệp trạng thái. Chuyển K1–K7 thành quyết định được quản lý | Cố đưa hai spec active hoặc đổi một schema mà không sinh lại index. CI phải từ chối. Đối chiếu nguồn, commit, migration, owner, gate và hash từng artifact |
| A1 · Core, Data, Security | Viết fixture hợp lệ và không hợp lệ trước. Tạo Flyway theo A2.1, §5.4, §12.7, A7.2b và `contracts/state-machines/transitions.yaml` từ A1.5a. Tách phiên bản intent khỏi phiên bản workflow. Khóa FK và unique theo tenant | Chạy từ DB trống, nâng cấp fixture cũ và phục hồi. Sinh tích Descartes state × command, kiểm tra actor, guard, lock, sự kiện, lỗi, replay, thời hạn và trạng thái không được mở lại. Lưu seed phản ví dụ |
| A2 · Core, Risk, Web | `contracts/model-schemas/decision-envelope.schema.json`, advisory, projection consumer/partner, `contracts/openapi/`, Problem Details, danh mục lỗi, ETag và idempotency. Bao gồm §5.4, §12.7 và A3. Định nghĩa duy nhất cho alias disposition/approval | Chạy cùng vectors bằng Java, Python, TypeScript, DB và schema. Thử đủ 5 action, null khác thiếu key, DEGRADED thiếu fallback, hash sai, hết hạn, thiếu control, sai chữ số tiền, version không hỗ trợ, sai quyền |
| A3 · Data và Core | `contracts/events/envelope.schema.json`, schema từng topic, ma trận producer/consumer, khóa partition, thứ tự và adapter CloudEvents. Định nghĩa outbox, dedup, replay, journal và kiểm soát tài khoản | Reader cũ/mới đọc hai chiều, bảo toàn ID và thời gian khi redelivery. Thay đổi không tương thích đi v2 với dedup theo lần phát sinh nghiệp vụ. Gỡ v1 sau xác nhận consumer và replay |
| A4 · Security và các chủ dữ liệu | `contracts/fixtures/` chứa ma trận allow/deny từng role × operation × store, retention, mục phái sinh cần xóa, threat model, giới hạn tool và quyền đọc khi phục hồi | Cùng UUID ở hai tenant, đổi quyền giữa phiên, thu hồi khi job đang chạy, kiểm tra journal ngoài backup. Từ chối đọc hoặc ghi sai quyền cả trên cache hit và cache miss |
| A5 · Evaluation và SRE | `contracts/benchmark/`, mẫu study plan, mẫu cost sheet, `docs/runbooks/slo-map.yaml` cho 22 NFR. Khai báo numerator, denominator, cửa sổ, điều kiện lỗi, người trực, cách thử và phục hồi | Validator phát hiện thiếu trường, workload không tương đương, thiếu NFR hoặc bỏ thất bại khỏi mẫu. Chưa khóa phần cứng giả định thành kết quả |
| A6 · QA độc lập | CI chạy A0–A5 và phần A của RC-T01, RC-T03, RC-T04, RC-T05, RC-T06, RC-T07, RC-T08, RC-T09, RC-T17, RC-T18. Lưu so sánh từng adapter, migration, hash, lỗi và phê duyệt | Chặn nếu còn một xung đột P0, lệnh không có quyền/guard/test, hoặc sinh lại artifact làm thay đổi nội dung. Chỉ mở B–D trên commit đã duyệt |

Đếm theo từng hàng `- [command, …]` tại L1194–1366 cho 152 hàng, 19 nhóm trạng thái và 20 mã guard. Đây là số khởi đầu để phát hiện mất dòng khi chuyển đổi. Số lượng sau khi bổ sung lệnh sẽ thay đổi. CI phải so tập ID, kiểm tra trạng thái đích và predicate cho từng giai đoạn, không chỉ đếm dòng.

## Quyết định kỹ thuật và chủ sở hữu

WP01 quản lý ADR-001–030 theo A13. Mỗi quyết định ghi bối cảnh, phương án, lý do, người duyệt, test, hệ quả khi vô hiệu và cách quay lại. Chốt hợp đồng trước A, các tham số cần đo để trạng thái đề xuất đến khi khóa benchmark. ADR-024–030 cần phê duyệt và bằng chứng thực thi tại A.

- Product và Risk giữ 001, 012, 013, 023 về đối tượng, giá trị, host và giới hạn pilot.
- Core và Security giữ 002, 003, 004, 015, 016, 017, 024–029 về quyền, dữ liệu, state, khóa, sự kiện, đối soát và audit.
- Data và ML giữ 005, 006, 007, 010, 014, 018, 019. Investigation giữ 008, 009, 011, 020.
- Evaluation và SRE giữ 021, 022, 030 về thiết kế phép đo, môi trường, chi phí và quyết định phát hành.

### Đối chiếu kỹ thuật bên ngoài

Dùng [OpenAPI 3.1.1 §4.8.24](https://spec.openapis.org/oas/v3.1.1.html#schema-object) để kiểm tra tương thích JSON Schema 2020-12 và [RFC 9457 §3](https://www.rfc-editor.org/rfc/rfc9457.html#section-3) cho `application/problem+json`. Các trường riêng của Sentinel lấy từ A3.2. Kiểm tra bằng role dịch vụ không sở hữu bảng, không có BYPASSRLS và có giới hạn theo tenant. [Tài liệu PostgreSQL về row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) giải thích ngoại lệ của chủ bảng và ràng buộc tham chiếu. Khi chốt phiên bản, đối chiếu lại công cụ sinh mã và hành vi thực tế bằng fixture.
