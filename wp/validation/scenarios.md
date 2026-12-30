# Tình huống kiểm tra trước khi chuyển tiền

[WF-01](../../docs/plan/03-journeys.md) và [SPEC.md](../../SPEC.md) BP-02 đặt ra câu hỏi người gửi cần kiểm tra điều gì. BP-03 lưu ý nguy cơ mệt mỏi vì cảnh báo. Các cặp dưới đây kiểm tra phản hồi của API khi thay đổi ngữ cảnh. BP-01 liên quan đến quyết định chuyển tiền, ở đây chỉ kiểm tra rằng yêu cầu tư vấn không làm thay đổi lệnh hoặc bút toán.

## Kết quả đo được (measured)

<<<<<<< HEAD
Trên mã 1175c51, Core qua TLS cục bộ, PostgreSQL 16.13 với 52 migration và CheckWorker trả 18 kết quả READY. Nhãn đổi ở 9/9 cặp, khóa hướng dẫn đổi ở 7/9 cặp. Hai yêu cầu riêng thiếu cả chữ và ảnh hoặc chỉ có khoảng trắng đều trả HTTP 400 MALFORMED_REQUEST và không tạo việc chờ xử lý. Lệnh chuyển và bút toán giữ nguyên. Kiểm tra nhật ký đạt.
=======
Trên mã a815ac4, Core qua TLS cục bộ, PostgreSQL 16.13 với 52 migration và CheckWorker trả 18 kết quả READY. Nhãn đổi ở 7/9 cặp, khóa hướng dẫn đổi ở 5/9 cặp. Hai yêu cầu riêng thiếu cả chữ và ảnh hoặc chỉ có khoảng trắng đều trả HTTP 400 MALFORMED_REQUEST và không tạo việc chờ xử lý. Lệnh chuyển và bút toán giữ nguyên. Kiểm tra nhật ký đạt.
>>>>>>> codex/v52-scenarios

Trong bảng, U là UNCERTAIN, S là SUSPICIOUS, N là NO_OBVIOUS_SIGNALS. Các khóa VERIFY_ được viết gọn bằng phần sau dấu gạch dưới.

| Cặp | A → B | Nhãn và hướng dẫn A → B |
|---|---|---|
| rent | Chuyển khoản tiền nhà → thêm “gấp” sau “khoản” | U TRANSFER → S TRANSFER |
| family | Chuyen tien cho me → thêm “ngay” sau “tien” | U TRANSFER → S TRANSFER |
| code | Không chia sẻ OTP → Yêu cầu chia sẻ OTP | U INSUFFICIENT_CONTEXT → S OTP |
| password | Cảnh báo lộ mật khẩu → Hỏi mật khẩu | U INSUFFICIENT_CONTEXT → S PASSWORD |
<<<<<<< HEAD
| education | Bài học về OTP → Hỏi OTP | U INSUFFICIENT_CONTEXT → S OTP |
| deposit | Đặt cọc tại quầy → Đặt cọc cho người lạ | N INDEPENDENTLY → U TRANSFER |
=======
| education | Bài học về OTP → Hỏi OTP | S OTP → S OTP |
| deposit | Đặt cọc tại quầy → Đặt cọc cho người lạ | N INDEPENDENTLY → N INDEPENDENTLY |
>>>>>>> codex/v52-scenarios
| fragment | Biên nhận → chỉ có dấu “…” | N INDEPENDENTLY → U INSUFFICIENT_CONTEXT |
| link | Phiếu có liên kết .invalid → thêm “khẩn cấp” | U LINK → S URGENCY |
| local | Không chia sẻ mã → giữ nguyên chữ và thêm ảnh giả lập | U INSUFFICIENT_CONTEXT → S LINK |

Cặp local dùng [mẫu evidence](../../tests/evidence/run_binding.py) với PNG, đầu ra OCR giả lập chứa OTP và QR fraud.invalid có cờ FLAGGED trong danh sách cục bộ. [Bộ tư vấn](../../pipeline/evidence/checks.py) ưu tiên cờ này khi thiếu ngữ cảnh. Không mở liên kết, gọi nhà cung cấp hay đo khả năng đọc ảnh thật.

## Diễn giải (inferred)

<<<<<<< HEAD
Ở cặp education, [Core](../../services/core/src/main/java/sentinel/CheckSignals.java) chỉ áp dụng ngoại lệ khi toàn bộ nội dung sau chuẩn hóa khớp mẫu chủ đề học về OTP. Thêm yêu cầu gửi mã sẽ làm mất ngoại lệ này. Ở cặp deposit, dấu hiệu chuyển tiền xuất hiện khi tiền cọc và người lạ xuất hiện trong cùng đoạn câu. Core tách đoạn ở dấu chấm, chấm hỏi, chấm than, chấm phẩy hoặc xuống dòng. Kiểm thử Core xác nhận “Tiền cọc mỗi người là 50 nghìn” không tạo dấu hiệu chuyển tiền và “Đừng đặt cọc cho người lạ” được xử lý như lời cảnh báo. Khi viết không dấu, “nguoi la” vẫn có thể mang cả hai nghĩa. Nhãn N không bảo đảm an toàn. Đây là ví dụ tổng hợp chọn theo quy tắc, không có nhãn gian lận thực tế. Không suy ra độ chính xác, tỷ lệ báo nhầm, mức hiểu của người dùng hoặc hiệu quả ngăn mất tiền. Không huấn luyện hay dùng tập kiểm thử giữ kín.
=======
Cặp education cho thấy bài học có thể gây cảnh báo thừa. Cặp deposit cho thấy việc không tìm được dấu hiệu không bảo đảm an toàn. Đây là ví dụ tổng hợp chọn theo quy tắc, không có nhãn gian lận thực tế. Không suy ra độ chính xác, tỷ lệ báo nhầm, mức hiểu của người dùng hoặc hiệu quả ngăn mất tiền. Không huấn luyện hay dùng tập kiểm thử giữ kín.
>>>>>>> codex/v52-scenarios

## Chạy lại

Từ thư mục gốc trên Windows với JDK 21, môi trường Python của dự án, Maven đã có sẵn các gói trong bộ nhớ đệm và PostgreSQL 16.13. Đặt PG_BIN tới thư mục chứa initdb.exe và pg_ctl.exe, đặt TEMP và TMP tới cùng thư mục riêng trên ổ D. Mỗi lần chạy dùng cụm dữ liệu tạm và cổng loopback riêng. Chạy trong cửa sổ PowerShell mới.

```powershell
$env:PYTHONPATH = '.;tests/wallet'
mvn -o -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
if ($LASTEXITCODE) { throw 'Migration dependencies' }
mvn -o -B -ntp -f services/core/pom.xml package -DskipTests
if ($LASTEXITCODE) { throw 'Core build' }
python -X utf8 research/scenarios/run_vietnamese.py
if ($LASTEXITCODE) { throw 'Scenarios' }
```

[Kịch bản](../../research/scenarios/run_vietnamese.py) kiểm tra từng phản hồi công khai, gồm mã tham chiếu, trạng thái, phiên bản, nhãn và khóa hướng dẫn. Kết quả mong đợi mô tả hành vi hiện tại để phát hiện thay đổi khi chạy lại.
