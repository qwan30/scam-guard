# Mô-đun 1 · Ví Core WP02

Đối chiếu [SPEC §6, §17 và A16](../../SPEC.md) với [bốn tiêu chí WP02](02-delivery.md) trên nền `1201fb5` ngày 27/12/2026. Phạm vi gồm API Java chạy cục bộ và PostgreSQL 16.13 dùng một lần, hai tenant có mã tài khoản trùng nhau. Kết quả chỉ áp dụng cho các ca đã chạy. [Biên bản WP02 cũ](../../wp/WP02/exit.md) dùng bản khác.

## Lỗi trong phép đối chiếu

**Đã đo (measured).** Xóa snapshot của tài khoản trả tiền trong một giao dịch thử nghiệm rồi chạy [invariants.sql](../../tests/wallet/invariants.sql). Bản cũ bỏ tài khoản đó khỏi phép nối nên ca thử báo `AssertionError: missing snapshot accepted`. Bản sửa dùng `LEFT JOIN` và `IS DISTINCT FROM` để so tổng bút toán với cả giá trị thiếu. PostgreSQL phát hiện sai lệch và giao dịch thử bị hoàn tác. [Ca hồi quy](../../tests/wallet/run.py) kiểm tra dữ liệu hợp lệ trước khi tạo lỗi, sau đó yêu cầu đúng thông báo `balance snapshot mismatch`.

**Suy luận (inferred).** Trước đây bộ kiểm thử có thể báo đạt dù thiếu số dư lưu sẵn của một người dùng. Thay đổi chỉ tăng khả năng phát hiện lỗi khi kiểm thử. Không sửa dữ liệu ví hay logic chuyển tiền, cũng chưa có bằng chứng người dùng bị trừ tiền sai vì lỗi này.

## Dữ liệu thử duyệt HOLD

**Đã đo (measured).** Lần chạy đầu sau khi sửa phép đối chiếu ghi `PASS missing snapshot rejected`, sau đó dừng ở `ERROR:  REEVALUATION_REQUIRED` trong `check_tag_grant()`. [Dữ liệu thử](../../tests/wallet/review.sql) thiếu mã quyết định khi đề xuất duyệt. Sau khi lấy `current_decision_id` của đúng tenant và intent như V14, V49 vẫn kiểm tra quyền và kết quả là `PASS amount and ownership, expiry, authority change, scoped review release and revocation`. Đây là kiểm thử bằng dữ liệu SQL, chưa kiểm tra giao diện nhân viên duyệt.

## Tiêu chí và tác động

| Tiêu chí | Kết quả quan sát | Ý nghĩa cho người dùng |
|---|---|---|
| WP02.1 · FR-01, FR-02 | Đạt các ca API. Đọc khác tenant hoặc chủ trả 404. Thu hồi vai trò trả 403, thu hồi phiên trả 401 khi gửi lại. USD, số tiền 2⁵³ và người nhận không hợp lệ bị từ chối. | Người khác không lấy được biên nhận trong các ca thử. Chưa đánh giá màn hình đăng nhập. |
| WP02.2 · FR-03, FR-14 | Đạt phần Core. 32 yêu cầu tạo đồng thời cùng khóa chỉ có một lần tạo mới. Đổi nội dung bị 409. Hết lease chặn kết quả cũ, đổi phiên bản chính sách buộc đánh giá lại. | Có thể tiếp tục cùng yêu cầu sau gián đoạn. Chưa xác nhận hiệu quả mô hình Risk. |
| WP02.3 · FR-04 | Đạt hành vi đã thử với ALLOW, WARN, STEP_UP, HOLD, DENY và các nhánh suy giảm, thử lại, không khả dụng. Bốn lần xác nhận đua với hủy đều cho một 200 và một 412. | Chỉ một hành động thắng. Chưa chứng minh mọi đường chạy tuân thủ thứ tự khóa hoặc không gọi mạng khi giữ khóa. |
| WP02.4 · FR-05, NFR-08 | 32 xác nhận cùng khóa trả cùng biên nhận, một bút toán kép. Hai lệnh 6.000.000 VND cạnh tranh trả 200 và 422. Hai lượt đối chiếu kiểm tra số dư, trình tự, quyền đã dùng, nhật ký và outbox. | Trong các ca đã chạy, không thấy trừ trùng, số dư âm hoặc mất cân đối. HOLD không giữ tiền, thiếu tiền sau duyệt trả 422 và yêu cầu đánh giá lại. |
| Khôi phục · FR-39, NFR-10 | Đạt phần gửi lại. Dừng JVM trước commit để lại 0 posting. Mất phản hồi sau commit rồi khởi động lại vẫn còn 1 posting và cùng biên nhận. Mốc 7 ngày được mô phỏng bằng tuổi bản ghi. | Không phải tạo lệnh mới khi mất phản hồi. Chưa đo RTO 60 giây, khôi phục DB hay trải nghiệm giao diện. |

**Chưa đủ bằng chứng.** NFR-16 chưa đo p95 tạo/đánh giá ≤400 ms và ghi sổ ≤300 ms. NFR-20 có 50 migration được Flyway xác thực, chưa đo bao phủ nhánh ≥80% hoặc rollback độc lập. FR-45 và NFR-19 cần kiểm tra đối soát nhà cung cấp và xử lý sai lệch ở WP12. Kiểm tra outbox không chứng minh broker giao đúng một lần. Báo cáo này không đóng Gate B.

## Chạy lại

Lượt cuối trả mã 0 và in 12 dòng PASS, gồm hai lần kiểm tra sổ cái trước và sau sự cố. Hai mốc cuối về khôi phục là `PASS JVM crash before commit, lost reply after commit, restart and one posting` và `PASS restart, pagination, receipt replay`.

Dùng Docker, Java, Maven và môi trường Python của dự án từ thư mục gốc. Các lệnh tương ứng phần build và chạy ví của [Makefile](../../Makefile).

```powershell
$env:JAVA_TOOL_OPTIONS='-Xms32m -Xmx256m -XX:+UseSerialGC -XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1'
mvn -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
if ($LASTEXITCODE) { throw "DB dependencies" }
mvn -B -ntp -f services/core/pom.xml clean package
if ($LASTEXITCODE) { throw "Core build" }
python -B -u -X utf8 tests/wallet/run.py
if ($LASTEXITCODE) { throw "Wallet" }
```

Nhật ký build có sẵn tại chỗ ghi `Tests run: 45, Failures: 0, Errors: 0, Skipped: 0`. Nhật ký quét phụ thuộc trên nền này nêu GHSA-hjgg-fgrg-v37h cho Tomcat 11.0.27. Việc cập nhật và quét lại được đánh giá riêng.
