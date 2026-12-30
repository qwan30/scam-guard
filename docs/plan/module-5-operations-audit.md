# Mô-đun 5 · Quản trị, đối soát và khả năng phát hành

Kiểm tra cục bộ tại `1201fb5`. **FAIL cho quyết định phát hành** vì kiểm tra hợp đồng thất bại và chưa có hồ sơ E. [Sổ phát hành](../release-gates.md) ghi A đạt ở bản cũ, B đang thực hiện, C–E chưa bắt đầu. Kết quả này không sửa trạng thái lịch sử.

<<<<<<< HEAD
**Cập nhật trên nhánh tích hợp.** Đã sửa 29 checksum sai do xuống dòng, giữ nguyên nội dung SQL. 17/17 kiểm thử hợp đồng đạt. Bộ đối soát trên PostgreSQL 16.13 và kiểm tra phân quyền admin đã qua. Tại bản tích hợp, hai bài kiểm tra hợp đồng host và shadow đã qua, gồm sáu cặp cùng dữ liệu giữ nguyên quyết định host. Chưa thử trên hệ thống đối tác. Các phép thử chạy lại không thay thế hồ sơ B–E. Xem [bằng chứng](../../wp/verification/results.txt) và [kết luận chung](09-sandbox-audit.md).

## Tiêu chí nghiệm thu tại mốc gốc (AC)
=======
## Tiêu chí nghiệm thu (AC)
>>>>>>> codex/verify-ops

| Phạm vi | AC và kết quả | Tác động đo được |
|---|---|---|
| WP11 · FR-20/41/42 | INCONCLUSIVE cho bản hiện tại. [Log cũ](../../wp/WP11/local-run.txt) ghi PASS khi chặn duyệt stale, hết hạn, hủy đồng thời và kiểm lại số dư | Hai tình huống quyết định cũ hoặc hết hạn bị từ chối trong log. Chưa đo lịch trực và chuyển cấp |
| WP12 · FR-45, NFR-08/19 | PASS cho so khớp sao kê ký và xác nhận đúng tham chiếu | 3/3 loại sai lệch giữ UNKNOWN và số tiền 5000 đơn vị nhỏ nhất. Trong 3 trạng thái chỉ SETTLED chứng minh đã thanh toán. Chỉ FAILED kèm bút toán đảo hợp lệ được tính đã bù |
| WP12 · FR-45, NFR-10 | PASS cho từ chối cấu hình và lệnh phục hồi sai | 4/4 cấu hình trả mã 2, 7/7 lệnh phát lại sai không gọi kết nối hay bộ phát giả lập. Không đo số giao dịch thật được cứu |
| WP13 · FR-46/47 | PASS cho kiểm tra đầu vào đánh giá | 1 dòng hợp lệ đọc được, 3 đầu vào bị từ chối gồm dữ liệu sai hash, khóa JSON trùng và manifest sai hash |
| WP14 · NFR-20 | FAIL khi so chỉ mục hợp đồng | 1 kiểm thử thất bại. Chưa chứng minh có lỗi giao dịch do sai lệch này |
| WP15 · FR-27/49 | INCONCLUSIVE cho tích hợp host | Chưa chạy vòng đời khóa, cô lập tenant và đối chiếu shadow trên bản này |

Số đếm trên là ca thử, không phải số khách hàng. [Log bù trừ trước đây](../../wp/WP12/compensation-run.txt) ghi nhận hai inbox nhận sự kiện và đối chiếu sổ thành công. Kiểm thử đơn vị ở đây không ghi sổ, không chạy Kafka và không xác nhận phục hồi sau mất dữ liệu.

## Phần chưa đủ bằng chứng

Theo [39 dòng FR/NFR liên quan](traceability.csv) có owner_wp chứa WP11–15, **INCONCLUSIVE cho toàn bộ từng yêu cầu**, kể cả khi một AC hẹp ở trên đạt. Các nhóm còn thiếu bằng chứng tích hợp theo [kế hoạch](02-delivery.md) gồm

- FR-01/04/09/15/20/21/30/41/42/44 và NFR-09/13/18/21 cần kiểm tra quyền, phiên bản policy, thu hồi, xóa và phạm vi sửa sai xuyên dịch vụ.
- FR-45 và NFR-08/10/19 cần đối chiếu sổ với provider theo cutoff, khôi phục, kiểm đếm lệch và đo thời gian tồn đọng trên cùng bản.
- FR-23/24/25/35/46/47 và NFR-04/05/14/15 cần dữ liệu đóng băng, nhãn độc lập, L1–L7, chi phí và kết quả ngoài mẫu.
- FR-26/27/48/49 và NFR-01/07/11/12/16/20/22 cần đo tải kết hợp, độ trễ, cảnh báo, khả năng sử dụng và bàn giao host.

## Tái hiện từ thư mục gốc

Dùng Python trong môi trường dự án với OMP_NUM_THREADS=1 và thư mục tạm riêng.

```text
python -m pytest -q pipeline/test_provider.py pipeline/test_reconcile.py pipeline/test_stream_recovery.py tests/contract --tb=short
E   ValueError: contract-index.json drift
1 failed, 33 passed in 58.91s

python -m pytest -q pipeline/test_provider.py pipeline/test_reconcile.py pipeline/test_stream_recovery.py research/test_benchmark_audit.py --tb=short
18 passed in 13.11s
```

<<<<<<< HEAD
Hai lần chạy trùng 17 ca pipeline. Lần thứ hai thay bộ hợp đồng bằng kiểm tra dữ liệu đánh giá. Phép thử `tests/contract/test_alpha.py::test_drift_and_duplicate` đã qua khi kiểm tra lại bản tích hợp.
=======
Hai lần chạy trùng 17 ca pipeline. Lần thứ hai thay bộ hợp đồng bằng kiểm tra dữ liệu đánh giá nên không chứng minh lỗi chỉ mục đã hết. Cần chạy lại `tests/contract/test_alpha.py::test_drift_and_duplicate` sau khi cập nhật chỉ mục.
>>>>>>> codex/verify-ops
