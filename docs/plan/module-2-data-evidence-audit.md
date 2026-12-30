# Mô-đun 2 · Dữ liệu và bằng chứng

Ngày 27/12/2026 · mã nguồn `1201fb5` · Python 3.12.10 · Windows

**INCONCLUSIVE cho nghiệm thu toàn mô-đun.** PASS chỉ áp dụng cho hành vi đã chạy trong bảng dưới. Không đủ căn cứ đóng Gate B/C hoặc ước tính tỷ lệ phát hiện lừa đảo.

## Kết quả đo trực tiếp

Bộ kiểm thử Python trả về `66 passed, 2 subtests passed in 136.07s (0:02:16)`. Hai kiểm thử con nằm trong bộ trên. Không có ca thất bại hoặc bỏ qua.

| Phạm vi theo [ma trận](traceability.csv) | Kết quả | Hành vi và tác động đến người dùng |
|---|---|---|
| WP03 · FR-22, FR-46 | PASS cho mô phỏng và phát lại cục bộ | Kiểm tra tính lặp lại, nhịp phát bằng đồng hồ giả lập và tính toàn vẹn khi xuất bản. Có thể tái hiện tình huống để đối chiếu cảnh báo. |
| WP03 · FR-10, FR-44, NFR-09 | PASS cho cửa sổ Redis và truy vết ngoại tuyến | Kiểm tra mốc thời gian, phiên bản xung đột, phục hồi ghi và thu hồi theo chuỗi phụ thuộc. Giảm nguy cơ dùng giao dịch đến muộn hoặc dữ liệu đã bị thu hồi để đánh giá người gửi. |
| WP04 · FR-38, NFR-03 | PASS cho bộ phân tích | Kiểm tra QR lỗi, nguồn không nhất quán và mã tổ chức không tin cậy. Tránh coi thông tin thiếu căn cứ là xác nhận người nhận. |
| WP04 · NFR-13, NFR-21 | PASS cho xử lý tệp và nhật ký cục bộ | Kiểm tra xử lý ảnh, nhật ký xóa và khôi phục. Người dùng vẫn cần bằng chứng riêng về thời hạn xóa trên mọi kho. |

**PASS · FR-37/38, NFR-03 trong ví TLS.** PostgreSQL 16.13, Flyway V50, JAR có SHA-256 `659BC9C03E493A33C6AFE0E12BB59400EC986E1D41097C0CB9D0BDD1F1343FF5`. Trong 9 tình huống tổng hợp có 1 liên kết xác minh, 2 không khớp, 2 mâu thuẫn, 3 không đủ điều kiện xác minh và 1 ứng viên. Kết quả dòng lệnh riêng ngoài 66 kiểm thử trên là `PASS revision immutability, verified context, amount and destination mismatch, conflicting sources, uncertain OCR, damaged QR, absent evidence fields`.

## Giới hạn nghiệm thu

- **INCONCLUSIVE** · FR-10/44/46, NFR-09/11/15. Chưa đo độ trễ thu hồi xuyên dịch vụ, tải 1.000 sự kiện/giây trong 15 phút hoặc khả năng tổng quát hóa trên tập độc lập. [Mẫu cũ](../../wp/WP03/benchmark-fixture.json) ghi 50.000 tài khoản, 1.000.000 lượt thử và 2.200 ảnh. Lần này không tái tạo tập đó.
- **INCONCLUSIVE** · FR-37/38, NFR-02/03. Danh bạ giả lập và dữ liệu OCR/QR tổng hợp không chứng minh ảnh thật, danh tính ngoài đời, độ chính xác ghép cặp trên tập độc lập hoặc tính hợp lệ của mọi bằng chứng dùng trong quyết định. Khớp người nhận vẫn có thể đi kèm lừa đảo.
- **INCONCLUSIVE** · FR-21/28, NFR-13/21. Chưa chạy lại vòng đời nhãn báo cáo, nguồn bên ngoài, xóa xuyên kho trong 24 giờ hoặc hết hạn bản sao lưu. [Nhật ký WP04](../../wp/WP04/progress.md) và [WP03](../../wp/WP03/progress.md) cung cấp bối cảnh lịch sử. Hai tệp cục bộ `build/tests.log` và `build/purge.log` ban đầu trống.

## Lệnh tái kiểm tra

Chạy tại gốc worktree với Docker, JDK 21, thư viện migration và JAR ví đã dựng sẵn. Dùng thư mục tạm riêng trên ổ D.

```powershell
<<<<<<< HEAD
$py = '.venv/Scripts/python.exe'
$env:TEMP = $env:TMP = "$PWD/build/tmp-wp34"
=======
$py = 'D:/projects/sg-verify-1201/.venv/Scripts/python.exe'
$env:TEMP = $env:TMP = "$PWD/.tmp-wp34"
>>>>>>> codex/verify-data-1201
New-Item -ItemType Directory -Force $env:TEMP
& $py -B -X utf8 -m pytest -p no:cacheprovider -q -rs --tb=short pipeline/batch pipeline/lineage pipeline/features pipeline/evidence simulator/sentinel-pay-sim research/test_benchmark_audit.py
if ($LASTEXITCODE) { throw 'pytest' }
$env:PYTHONPATH = "$PWD"
$env:TESTCONTAINERS_RYUK_DISABLED = 'true'
& $py -B -X utf8 tests/evidence/run_context.py
if ($LASTEXITCODE) { throw 'run_context' }
```
