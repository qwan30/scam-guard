# WP02 · Nghiệm thu Core trong sandbox

**PASS T-WP02** ngày 16/12/2026 trên commit `8e4638af51a8483a42b19bbd80516beb652568c2`. [Gate B](../../docs/release-gates.md) đang mở. Bản phê duyệt Gate A vẫn gắn với `9da883df`. Đợt này chạy lại kiểm thử tự động của A trên một bản sao Git sạch.

Đối chiếu [SPEC](../../SPEC.md), [bốn tiêu chí triển khai](../../docs/plan/02-delivery.md#wp02--core--sổ-cái-và-danh-tính-thao-tác), [trạng thái](../../docs/implementation-status.md) và [nhật ký review](decision.tsv). Dùng [hướng dẫn chạy](../../README.md#run-the-wp02-wallet) để lặp lại. [Kết quả trích từ lần chạy](checks.txt) chỉ chứa dữ liệu kiểm thử.

## Theo dấu một giao dịch

| Bước | Quy tắc thực thi | Kiểm chứng |
|---|---|---|
| 1. Đăng nhập và đọc ví | Dịch vụ đối chiếu chữ ký, thời hạn, tenant, tài khoản, phiên và vai trò với PostgreSQL. Hai tenant có các UUID trùng nhau. Mỗi ví nguồn nhận 10.000.000 VND từ bút toán mở sổ cân bằng. | [Seed](../../tests/wallet/seed.sql), [HTTP](../../services/core/src/test/java/sentinel/WalletHttpTest.java) và `races` thử đọc chéo, thu hồi vai trò và thu hồi phiên trước khi phát lại. |
| 2. Tạo intent | Kiểm tra chủ sở hữu, người nhận, VND nguyên dương và giới hạn số. Khóa theo chủ thể, thao tác và tài nguyên. Cùng tham chiếu với nội dung khác trả 409. Đổi nội dung cần tạo intent mới. | [Claims](../../services/core/src/main/java/sentinel/Claims.java) lưu dấu yêu cầu và lease. 32 lệnh tạo cùng khóa cho một kết quả gốc. Gửi lại cùng tham chiếu bằng khóa khác khôi phục đúng intent. |
| 3. Đánh giá | Giao dịch đầu lưu EVALUATING. Core nhả khóa trước khi hỏi Risk. Giao dịch sau kiểm tra quyền, lease, phiên bản và epoch. Nếu chính sách thay đổi, trả RETRY_REQUIRED có thể đọc và đánh giá lại. | [Quyết định](../../services/core/src/main/java/sentinel/Decisions.java) và `expired_lease`. Yêu cầu hết lease bị chặn, cùng intent hoàn thành với fence 2. |
| 4. Hoàn thành kiểm soát | WARN cần xác nhận cảnh báo, STEP_UP cần bằng chứng kiểm tra bổ sung. HOLD chờ quyết định đúng hồ sơ, lý do và intent. Kiểm tra lại thời hạn, quyền và liên kết đang hoạt động khi xác nhận. | `actions`, `boundaries` và [fixture duyệt](../../tests/wallet/review.sql) thử thiếu kiểm soát, thay quyết định, mất liên kết, thu hồi grant, hết hạn và từ chối. |
| 5. Ghi sổ | [V9](../../services/core/src/main/resources/db/migration/V9__wallet.sql) lập thứ tự khóa và yêu cầu thử lại nếu tập phụ thuộc đổi. [V10](../../services/core/src/main/resources/db/migration/V10__wallet_sessions.sql) đối chiếu phiên và nhận lệnh duyệt từ nguồn tin cậy. Xác nhận tiêu thụ quyền một lần, ghi POSTED, hai dòng Nợ/Có, snapshot, sequence, audit, outbox và kết quả trong cùng giao dịch. | 32 confirm cùng khóa cho một posting và một biên nhận lưu bền. Hai lệnh 6.000.000 VND cạnh tranh trả 200 và 422. Bốn lần tranh chấp xác nhận với hủy đều có một 200 và một 412. Lệnh thiếu tiền sau duyệt chuyển sang RETRY_REQUIRED. |
| 6. Khôi phục | GET trả trạng thái hiện tại. Gửi lại thao tác trả kết quả đã lưu sau khi kiểm tra quyền. Khi hết cửa sổ 168 giờ, trả 410 và mã tham chiếu. | `crash` dừng JVM trong lúc ghi trước commit, xác minh chưa ghi sổ. Sau đó relay bỏ phản hồi đã commit, client mất kết nối. Khởi động lại và gửi cùng khóa trả biên nhận trùng GET và đúng một posting. `expired_replay` mô phỏng tuổi bản ghi trên DB dùng một lần. |

## Kiểm thử và kết quả

- [Bộ Java](../../services/core/src/test/java/sentinel) chạy 31 ca, không lỗi và không bỏ qua ca nào. [Kiểm thử tích hợp](../../tests/wallet/run.py) dùng JAR đóng gói, HTTP trên loopback và PostgreSQL 16.13 thật. Kiểm tra schema nội dung và header theo OpenAPI, gồm cả lỗi.
- `model_sequences` dùng seed 93455 với 10 số tiền, đối chiếu trạng thái, phiên bản, phát lại và số dư sau từng bước. [Đối soát SQL](../../tests/wallet/invariants.sql) kiểm lại từ entries theo tiền tệ, sequence, số dư không âm, quyền đã tiêu thụ, receipt, audit, một sự kiện thanh toán và một sự kiện cho mỗi tài khoản. Kiểm tra schema và khóa phân vùng outbox trước và sau sự cố. Không quan sát thấy vi phạm trong bộ này.
- [Gate A](../../gate_a.py) chạy lại 95 thao tác OpenAPI, vector dùng chung, 17 kiểm thử contract, cài mới, nâng từ V1 lên V10 và phục hồi PostgreSQL. [Ca SQL bổ sung](../../tests/db/wallet.sql) kiểm tra giới hạn quyền ghi trực tiếp. Gitleaks và OSV hoàn tất. POM Core được kiểm tra riêng trong [bước WP02](../../.github/workflows/contract-alpha.yml).
- Hai reviewer độc lập đã yêu cầu sửa lỗi đổi epoch giữa hai giao dịch và mất liên kết case. Cả hai duyệt lại sau sửa. Reviewer Java và reviewer kiểm thử đã duyệt lại phần nâng cấp, kiểm tra lease và mất phản hồi. Kết quả chạy cục bộ do người triển khai xác minh riêng.

## Giới hạn và phụ thuộc

[RiskSandbox](../../services/core/src/main/java/sentinel/RiskPolicy.java) dùng người nhận tổng hợp. Đuôi 0001–0008 lần lượt kích hoạt ALLOW, WARN, STEP_UP, HOLD, DENY, RETRY_REQUIRED, cảnh báo DEGRADED và UNAVAILABLE. Giới hạn chờ 250 ms là cấu hình kiểm thử. Proof STEP_UP và việc cấp grant dùng fixture tin cậy. Máy chủ kiểm tra phiên và quyền thật trên dữ liệu giả lập. Không gửi tiền hay gọi nhà cung cấp bên ngoài.

WP03 cung cấp dữ liệu và luồng sự kiện. WP04 nối bằng chứng, hiện Core từ chối danh sách evidence khác rỗng. WP05 thay tín hiệu giả lập bằng tính điểm và chính sách. WP08 và WP11 nối nghiệp vụ duyệt, cấp và thu hồi quyền. WP10 phụ trách giao diện. WP12 đối soát liên hệ thống và sửa sai. WP14 kiểm tra vận hành. Chưa đo SLO, chưa kiểm tra chuyển phát qua broker và chưa phê duyệt pilot.
