# Module 4 · Điều tra, xét duyệt và Protect

Đối chiếu [SPEC](../../SPEC.md), [phân công](traceability.csv), [kế hoạch bàn giao](02-delivery.md) và [hành trình](03-journeys.md) tại `1201fb5`. Phạm vi WP11 chỉ gồm xét duyệt HOLD. Kết quả dưới đây dùng dữ liệu giả, PostgreSQL 16.13, Flyway V50 và Core JAR SHA-256 `3779945F4B0B9C140BE73FEC89840ADE05578DA834A283C65A1B6C680F71E2A4`.

## Kết quả đo được

- **WF-03, FR-16/31, đạt phần phân công.** `run_cases` trên Docker trả hai hồ sơ khác nhau qua hai trang. Khi hai nhân viên cùng nhận một hồ sơ, một người nhận HTTP 200 và người còn lại nhận 404. Gửi lại cùng khóa giữ nguyên kết quả và chỉ có một bản ghi phân công. Dùng phiên bản cũ nhận 412. Sau bàn giao, nhân viên cũ không đọc được liên kết hoặc phát lại lệnh. Thu hồi quyền trả 403.
- **WF-04, FR-20, G08, đọc quyết định.** `run_decision` trên Docker lần đầu dừng ở dòng 39 với `AssertionError` khi kiểm số lượt đọc. PostgreSQL chạy trực tiếp trả đúng hai bản ghi DECISION_READ ứng với hai lần đọc thành công. Người không được giao, người thuộc đơn vị khác và người mất liên kết đều nhận 404. Thu hồi phiên trả 401. Chạy lại Docker với cùng phép kiểm và in thêm số đếm cho kết quả `audit count '2'`, `PASS assigned decision, handover and inactive membership`. Chưa xác định nguyên nhân lần đầu, không sửa mã ứng dụng.
- **FR-42, NFR-18, đạt phần hiển thị tải.** `run_capacity` trên PostgreSQL trực tiếp xác nhận 2 hồ sơ chờ khi chỉ có 1 người duyệt. Truy vấn theo mốc cũ giữ được số liệu ban đầu sau thu hồi quyền. Quá tải không sinh quyền giải ngân. Trong một lượt riêng, `run_routing` gửi đồng thời 4 đề xuất cho 2 người duyệt. Mỗi người thấy đúng 2 đề xuất, cả 4 mã đều duy nhất, 0 chỗ trống và 0 quyền được cấp.
- **WF-02/07, FR-04/05/36/39, đạt các nhánh Chrome đã thử.** Đối chiếu kết quả chạy chung `run_protect` và `run_protect_restart` trên cùng bản dựng. Có 4 giao dịch ghi sổ trong 8 yêu cầu của kịch bản kiểm thử. Sau mất phản hồi xác nhận và tải lại, biên nhận giữ nguyên. Khởi động lại cổng loại cookie cũ và khôi phục một biên nhận mà không gửi lại xác nhận. Khi nhân viên duyệt RELEASE, khách vẫn phải xác nhận. DENY và tải lại không ghi sổ. Bằng chứng STEP_UP dùng xác minh giả lập.

- **WF-04, FR-20/41/42, G05/06/07/08, đạt các nhánh duyệt thủ công đã chạy.** `run_review` ghép hai yêu cầu bằng SQL để kiểm tra một hồ sơ có hai kết quả độc lập. Một yêu cầu bị từ chối, yêu cầu còn lại cần đánh giá lại và xác nhận riêng. Không thể tự duyệt. Quyền được cấp có hạn tối đa 120 giây và bị ràng buộc bởi các hạn gốc. Khi kiểm tra lại thấy thiếu tiền, hệ thống thu hồi quyền và không ghi sổ. Khi tranh chấp với lệnh hủy, Docker ghi nhận CANCELLED và PostgreSQL trực tiếp ghi nhận ALLOW_READY. Không kết quả nào đồng nghĩa với tự động chuyển tiền.

### Sai lệch khi chạy lại xét duyệt

Lần đầu Docker dừng ở `run_review.py:198` với `AssertionError` khi đếm quyền sau hết hạn. Chạy lại cùng bộ, chỉ bổ sung in giá trị SQL, thu được `measured '0'`, `PASS EXPIRED approval denied`, `PASS available funds rechecked after human approval`. Chưa xác định nguyên nhân lần đầu. Không có bằng chứng tái hiện việc cấp sai quyền.

Với trình chạy Windows, lần đầu báo `AssertionError: grant lifetime exceeds review policy`. Hàm NativeWallet.sql chuyển giá trị đúng thành chuỗi `True`, trong khi bài kiểm tra so với `t` của psql. Khi chỉ quy đổi chuỗi boolean True/False về t/f trong bộ gọi tạm, cả hai lần kiểm hạn đều ghi `measured 'True'` và toàn bộ bài đạt. Lệnh Docker bên dưới dùng trực tiếp psql, không cần bước quy đổi.

<<<<<<< HEAD
**Kiểm tra sau sửa tại `27e9013`.** NativeWallet đã chuyển boolean và NULL theo định dạng psql, có phép kiểm riêng cho số, chuỗi và giá trị rỗng. Bộ `run_review` qua đủ tám kịch bản cùng hồ sơ chung trên PostgreSQL trực tiếp. Trên Docker, chạy nguyên bản `run_decision` và `run_review` hai lần mỗi bài cho 4/4 lần mã thoát 0. Hai kết quả đua hủy và duyệt là CANCELLED và ALLOW_READY. Không kết luận đã biết nguyên nhân hai lần trượt ban đầu.

[Kết quả tích hợp](../../wp/verification/results.txt) bổ sung Chrome, sự cố, khiếu nại, báo cáo, thẻ, kiểm tra ảnh và Kafka ở V50. [Ảnh giao diện và phạm vi](09-sandbox-audit.md) ghi rõ phần kiểm chứng được. Các kết quả này không đóng toàn bộ hành trình.

=======
>>>>>>> codex/verify-cases
## Những tiêu chí nghiệm thu còn mở

| Yêu cầu | Kết luận và phần cần chứng minh |
|---|---|
| WP08 · FR-16/31/32/42, NFR-11/18 | Một phần. Chưa đo phân phối thời gian chờ và phục vụ theo mức ưu tiên, chuyển cấp khẩn, sửa nhóm có thể hoàn tác hay hàng đợi 1 triệu lần thử trên 50.000 tài khoản. Số chỗ suy ra từ quyền đang hiệu lực không đo năng suất. |
| WP08 · FR-17/18/30/33/34 | Lịch sử phân công chưa chứng minh truy nguyên từng nguồn theo quyền và thời điểm. Cần kiểm tra quan hệ nhiều nhánh, giới hạn kết quả, nguồn không truy cập được và xuất hồ sơ đã che dữ liệu. |
| WP09 · WF-10, FR-19/43/47, G17, NFR-06/14/17 | Chưa xác minh. Hợp đồng sự kiện không chứng minh tác tử hoạt động. Cần chạy mô hình thật với phản chứng, bộ xác minh, giới hạn chi phí, thu hồi quyền, quá hạn và so sánh AG0–AG7 cùng dữ liệu. |
| WP08/10 · WF-05/08, FR-08/09/21/40 | [WP08](../../wp/WP08/progress.md) và [WP10](../../wp/WP10/progress.md) ghi nhận kiểm thử báo cáo, thẻ, khiếu nại, sự cố, yêu cầu bằng chứng và thông báo. Nhật ký cũ không xác nhận toàn bộ G12/16/18/20 ở V50. Chưa đo SLA hỗ trợ hay chứng minh xóa vật lý. |
| WP10 · WF-01, FR-06/07/29 | Đánh giá nội dung, ảnh và QR thuộc luồng kiểm tra riêng. Không suy ra độ chính xác từ việc chuyển tiền thành công. Âm thanh là P2. |
| WP11 · FR-15/25 | Quản trị phiên bản, canary và quay lui nằm ngoài phần duyệt thủ công. |
| NFR-04/12/13/16/21 | Có kiểm tra quyền và khôi phục phiên trong phạm vi trên. Còn thiếu tỷ lệ chặn nhầm, thử với người dùng và trình đọc màn hình, độ trễ p95, kiểm tra toàn diện dữ liệu nhạy cảm, xóa và phục hồi sau sửa sai. |

Không suy ra tỷ lệ thành công thực tế từ số lượng giao dịch trong kịch bản. Chưa đủ bằng chứng để đóng WP08–11 hoặc công nhận các cổng B–E.

## Cách chạy lại

Từ thư mục gốc, dùng môi trường Python của dự án, JDK và các phụ thuộc kiểm thử WP02. Kiểm tra mã băm sau khi dựng nếu cần đối chiếu đúng bản nhị phân. Mỗi lần chạy mở PostgreSQL riêng.

```powershell
$env:JAVA_TOOL_OPTIONS='-Xms32m -Xmx256m -XX:+UseSerialGC -XX:ActiveProcessorCount=2 -XX:TieredStopAtLevel=1'
Get-FileHash services/core/target/wallet-1.0.0.jar
foreach ($suite in 'run_cases','run_decision','run_review') {
    python "tests/cases/$suite.py"
    if ($LASTEXITCODE) { throw $suite }
}
```

Với PostgreSQL 16.13 trên Windows, đặt PG_BIN tới thư mục chứa initdb.exe và pg_ctl.exe. Hai bài tải và điều phối dùng hàm run của từng bộ qua trình khởi chạy có sẵn.

```powershell
$env:PYTHONPATH='tests/cases;tests/wallet;.'
<<<<<<< HEAD
foreach ($suite in 'run_decision','run_capacity','run_routing','run_review') {
=======
foreach ($suite in 'run_decision','run_capacity','run_routing') {
>>>>>>> codex/verify-cases
    python -c "from run_restart_native import run,TemporaryDirectory,Path; import $suite; t=TemporaryDirectory(); run(Path(t.name),$suite.run); t.cleanup()"
    if ($LASTEXITCODE) { throw $suite }
}
```

Kịch bản trình duyệt do nhóm kiểm tra Protect chạy bằng `python tests/wallet/run_protect.py` và `python tests/wallet/run_protect_restart.py`.
