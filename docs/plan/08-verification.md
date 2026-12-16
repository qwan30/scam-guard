# 08 · Xác minh trước WP02 ngày 16/12/2026

[Quyết định](06-pre-wp02.md) · [Nguồn](07-sources.md) · [Hợp đồng](../adr/031-assessment-id.md) · [Trạng thái thực thi](../implementation-status.md)

## Mốc được bảo toàn

- [Gate A](../release-gates.md) PASS cho `9da883df80b92c68ca2b9f05aacfb99860aa1368`, phê duyệt sandbox K1–K7 và ADR-024–030. [Biên bản](../../evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/manifest.json) và [log](../../evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/runner.txt) giữ nguyên. Thời gian 69,50 giây của 17 bài thuộc log gốc, 37,95 giây do báo cáo ghi nhận riêng. Không dùng thời gian kiểm thử làm chỉ số dịch vụ.
- `293d683` cập nhật bằng chứng sau A. SHA-256 SPEC khi đó là `9e89fe0651db2ea88979259c6da648c096e061f02ec23cb68388a5a164abf4fc`. [Ma trận](../traceability.csv) có 275 dòng, gồm 34 PASS, 23 IN_PROGRESS và 218 NOT_STARTED. 57 dòng có bằng chứng hợp đồng. Không sửa những dòng này để gán kết quả mới cho bản cũ. Cả 21 thí nghiệm đều NOT_STARTED. Kế hoạch 27 trường đều null, cost.csv chỉ có tiêu đề, chưa có đích make benchmark. Không dùng số minh họa lấp khoảng trống đó.
- [Mô phỏng host](../../contracts/fixtures/host-comparison.json) tái sinh đúng từng byte. Kết quả không đổi 6/6 cặp. accepted ALLOW → POSTED, warn WARN → CANCELLED, extra-check STEP_UP → DECLINED, review HOLD → UNKNOWN, refusal DENY → POSTED, timeout UNAVAILABLE với action null → CANCELLED. Cả trường hợp DENY vẫn ghi sổ và WARN vốn đã hủy cho thấy giới hạn của shadow.

## Vòng kiểm tra, sửa và kiểm tra lại

1. **Lỗi tái hiện.** Trên `293d683`, dùng [host.json](../../contracts/fixtures/host.json) với Draft 2020-12. `shadow_1` đạt cả ba vị trí. `a.b` và `a:b` đạt phản hồi nhưng trượt GET và Outcome. Kiểm thử hồi quy mới chạy trước sửa dừng ở `AssertionError: PartnerDecision`. Thử thêm hai đoạn đường dẫn đặc biệt và xuống dòng cuối để kiểm tra trường hợp regex cũ nhận ngoài ý muốn.
2. **Sửa có giới hạn.** [SPEC](../../SPEC.md#review-1) ở `75dc0ab` giữ số dòng yêu cầu gốc và bổ sung Review 1. [Chỉ mục](../contract-index.json) gắn SHA-256 `dbf540e71dba3665a5e3f971d40a23ff0c2ea1a411b92a6ff2a597f46ea25cdc`. 85 → 86 hiện vật, 93 đường dẫn và 95 thao tác không đổi. 55 decision, 24 → 32 projection, 12 replay. Không đổi migration, hợp đồng thanh toán, role, idempotency hoặc quyền gửi bằng chứng.
3. **Kiểm tra độc lập phần mã.** Reviewer tái hiện bản cũ và xác nhận tám mã khác nhau trong fixture lịch sử cùng hai mã có dấu đều đọc, trả và phản hồi được theo schema. [Kiểm tra API](../../tests/api/run.py) so cấu trúc và thử trường hợp biên. [Vector](../../tests/decision/vectors.py) qua ba ngôn ngữ. Mã rỗng, dấu chấm đặc biệt, ký tự ngoài tập, xuống dòng và độ dài 129 bị loại. Kiểm tra này chưa chạy qua máy chủ HTTP thật. WP14 sở hữu thử nghiệm đó theo ADR-031.
4. **Kiểm tra độc lập phép tính.** Python reviewer xác nhận sáu mức precision, ước tính từ SynSEPA, năng lực trực, dự toán mẫu, chi phí và điểm hòa vốn theo [script](../../research/experiments/check_review.py). Một số kết quả in ra đã được đối chiếu riêng. Chưa có thí nghiệm mô hình hoặc người dùng. Kiểm tra mypy bổ sung của reviewer thiếu stub PyYAML, không tính là một lượt kiểm tra kiểu đã đạt.
5. **Rà soát kế hoạch.** Reviewer yêu cầu sửa mẫu số AML HI Small trong mục 07 và tách điều kiện H-CTX khỏi phương án tiết kiệm chi phí ở mục 06. Đã sửa theo bảng 1 của GFP và §11.2. Bổ sung tỷ lệ nối nhãn theo từng hành động, quy tắc cho HOLD chưa phân giải và mẫu kết quả E01–E21. Kiểm tra cả hai đường dẫn còn thiếu khi reviewer phần mã đọc bản đang soạn.

6. **Đọc lại sau sửa · PASS.** Reviewer xác nhận cả hai phát hiện đã đóng, liên kết điều hướng hoạt động, commit và hash của SPEC đúng, phê duyệt gốc tách khỏi kết quả hồi quy. Kiểm tra bổ sung đối chiếu đủ 35 liên kết ngoài trong báo cáo với mục 07, băm tệp đầu vào, các dòng trạng thái, fixture host và đường dẫn cục bộ. B–E vẫn chưa đạt. Không triển khai WP02 trong vòng rà soát này.

## Kết quả chạy lại sau thay đổi hợp đồng

Bản `443c8991825da56f3bfde8c25321fadf2bf2a345` trong clone cục bộ sạch có lịch sử. Lệnh `python -X utf8 gate_a.py` kết thúc mã 0. Trích đầu ra theo thứ tự chạy.

```text
All checks passed!
PASS OpenAPI 3.1.1 95 operations, error catalog and replay
Python / JSON Schema passed {'decisions': 55, 'projections': 32, 'replays': 12}
TypeScript / Ajv passed shared vectors
Java / networknt passed shared vectors
17 passed in 28.97s
Flyway validated clean V8
Flyway validated upgrade V1
Flyway validated upgrade V8
PASS PostgreSQL clean, upgrade and restore
11:52AM INF no leaks found
No issues found
PASS Gate A automated checks
```

Gitleaks kiểm lịch sử Git và OSV-Scanner kiểm các tệp phụ thuộc trong [runner](../../gate_a.py). Đây là kiểm tra tự động cục bộ sau A. Không thay thế phê duyệt nghiệp vụ, chứng nhận pháp lý hay bằng chứng B–E.

## Cách chạy lại

Dùng môi trường [README](../../README.md) từ gốc checkout sạch. Muốn tái hiện đúng log, dùng bản dựng `443c899` trong clone riêng. Giữ báo cáo gốc ngoài clone vì runner kiểm trạng thái Git sạch. Không cần sinh lại chỉ mục khi chỉ kiểm chứng.

```powershell
git rev-parse HEAD
Get-FileHash -Algorithm SHA256 -LiteralPath SPEC.md
python -X utf8 -m alpha.inventory
python -X utf8 research/experiments/check_review.py
python -X utf8 gate_a.py
git diff --exit-code 293d683 -- evidence/A docs/traceability.csv docs/plan/traceability.csv
```
