# ADR-031 · Mã đánh giá của đối tác

**16/12/2026 · Sửa hợp đồng sandbox sau A.** Phạm vi là [Review 1](../../SPEC.md#review-1). Quyết định kỹ thuật này tách khỏi phê duyệt ADR-024–030 và K1–K7. Không đổi quyền, lệnh, schema nội bộ của Risk hay dữ liệu sổ cái.

## Lý do và lựa chọn

Ở bản 293d683, PartnerDecision cho phép `a.b` và `a:b`. GET và Outcome loại cả hai. Thu hẹp mã đầu ra về ID chung sẽ bỏ rơi tham chiếu cũ. Mở rộng mọi ID sẽ đổi hợp đồng không liên quan. Dùng [schema riêng](../../contracts/model-schemas/assessment-id.schema.json) cho ba vị trí và bản JSON Schema độc lập. Giới hạn độ dài và loại ký tự ngoài tập bằng phủ định để loại cả xuống dòng cuối. Loại hai đoạn đường dẫn đặc biệt theo [RFC 3986 §5.2.4](https://www.rfc-editor.org/rfc/rfc3986#section-5.2.4).

## Tương thích và chuyển đổi

- OpenAPI info 1.3.2, định dạng bản tin v1 giữ nguyên. Phiên bản tài liệu không bảo đảm tương thích. GET và Outcome nhận thêm dấu chấm, hai chấm trong mã hợp lệ. Đầu ra chặt hơn với mã đặc biệt. Triển khai bên đọc trước, sinh mới trong tập giao cũ gồm chữ, số, gạch ngang và gạch dưới cho tới khi kiểm chứng hết client. Không đổi kiểu chữ hay cắt khoảng trắng.
- Chưa có sổ đăng ký mã phát hành thật trong sandbox. Trước kết nối, chủ tích hợp kiểm kê theo tenant và host. Cô lập mã ngoài hợp đồng, cấp ánh xạ thay thế một-một có kiểm toán sau xác minh chủ sở hữu, giữ tham chiếu nghiệp vụ và chống xử lý Outcome hai lần. Cấm tự sửa mã hoặc phát lại lệnh tiền. Chưa giải quyết được xung đột thì chặn chuyển đổi.
- WP14 thử qua SDK, proxy và router thật với dấu chấm, hai chấm, mã hóa URL, đường dẫn bất thường và chéo host. Kiểm tra đường dẫn trước chuẩn hóa, giải mã đúng một lần và từ chối trường hợp mơ hồ. Đọc đúng một bản ghi được phép, replay không nhân bản. Nếu lỗi, dừng phát hành mới, giữ bên đọc tương thích và đối soát. Không hạ bên đọc xuống bản cũ khi còn mã không đọc được.
- [Kiểm tra HTTP](../../tests/api/run.py) so sánh chính xác schema và dùng cả payload thật của fixture. [Vector chung](../../tests/decision/vectors.py) chạy trên Python, Java và TypeScript. Đây là kiểm chứng hợp đồng. Chưa có bằng chứng vận hành router hoặc migration khách hàng.
