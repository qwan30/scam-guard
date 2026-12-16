# Phân tích sản phẩm và tích hợp giả lập

## Quyết định mua cần kiểm tra

Một giao dịch do chính người trả tiền xác nhận vẫn có thể xuất phát từ lời dụ dỗ. Đội chống gian lận của ví hoặc ngân hàng cần quyết định khi nào nên can thiệp, khách cần cách kiểm tra người nhận và dừng lệnh, còn điều tra viên cần biết bằng chứng nào đã xác minh. Một cảnh báo có thể ngăn tổn thất hoặc làm chậm giao dịch hợp lệ. Vì vậy phép so sánh phải giữ cùng ngân sách cảnh báo nhầm, năng lực duyệt và thời điểm quan sát.

Bước thử đầu tiên dùng host giả lập chạy shadow. Host giữ quyền thanh toán. Sentinel trả tư vấn, ghi nguồn và nhận phản hồi chưa xác minh. Không suy ra gian lận từ việc người dùng hủy lệnh. Không dùng số tiền cảnh báo làm số tiền cứu được.

## Sổ nguồn và quyền sử dụng

[Sổ gốc A15](../SPEC.md) trong SPEC.md lưu từng liên kết, giới hạn và mốc kiểm tra được kế thừa. Các kết luận dưới đây chỉ sử dụng nội dung đã được cung cấp. WP01 chưa kiểm tra độc lập quyền truy cập dữ liệu hoặc dịch vụ nào.

| Nhóm tham chiếu | Cách dùng trong sandbox | Giới hạn và điều kiện mở |
|---|---|---|
| A15.2, R01–32 | Bối cảnh và thuật ngữ kế thừa | Xác minh lại từng nguồn và quyền trước khi tải hoặc huấn luyện |
| R33–34 | Đặt đối chứng graph feature mạnh trước graph transformer | Kết quả trên AML hay phishing không đo APP trên ví mô phỏng |
| R35–37 | Thiết kế kiểm tra người nhận, cảnh báo và phản hồi | Nội dung hỗ trợ và tổng hợp công khai không cấp API, nhãn hoặc quyền dùng dữ liệu |
| Các mục còn lại ở A15.1 và A15.1a | Đối chiếu điều tra, tiêu chuẩn kỹ thuật, kiểm thử và quản trị với từng dòng nguồn | Ghi nguồn, ngày, license, purpose và retention trong data card trước khi chấp nhận. Mặc định chặn khi thiếu quyền |
| Fixture nội bộ WP01 | Chỉ dùng bản ghi giả lập có ID tách biệt và thời gian cố định | Không đại diện cho tỷ lệ lừa đảo hoặc chi phí thực tế |

## Hợp đồng host

[Ví dụ](../contracts/fixtures/host.json) mô tả một lệnh 1.500.000 VND. Client có scope assess gửi Assessment tới POST /api/v1/integrations/assessments, lưu ID shadow_1, rồi đọc lại theo cùng tenant và host. PartnerDecision chỉ trả WARN và nhóm PAYEE, trạng thái, thời hạn và ID. Scope feedback gửi Outcome CANCELLED kèm phiên bản và thời điểm. Lặp cùng fingerprint và khóa lấy lại kết quả đã lưu sau khi kiểm tra quyền. Khác scope, tenant hay host không truy cập được. Không chuyển tư vấn thành grant. [OpenAPI](../contracts/openapi/openapi.yaml) quy định header, kiểu dữ liệu và lỗi.

## So sánh trên cùng traffic

[Sáu tình huống](../contracts/fixtures/host-comparison.json) cố định cả giao dịch và kết quả do host chọn. Luồng gốc ghi kết quả host. Luồng shadow thêm tư vấn và phản hồi chưa xác minh. Cùng hash đầu vào, từng cặp phải giữ cùng mã lệnh và kết quả. Trường hợp host ghi POSTED khi tư vấn DENY cố tình kiểm tra ranh giới quyền. Nhánh timeout trả null. Xem [nguồn và quyền](data-cards/host.md) trước khi mở rộng.

| Actor | Nhiệm vụ | Dữ liệu được phép | Hành động | Biên nhận |
|---|---|---|---|---|
| Người chuyển | Xác minh và quyết định | Lệnh của mình, thông báo đã lọc | Gắn hoặc thu hồi bằng chứng, xác nhận, hủy | Receipt, trạng thái xóa theo ID |
| Host | Thử shadow | Tham chiếu của đúng client và tenant | Xin tư vấn, gửi kết quả | Assessment ID, feedback ID |
| Core và Risk | Đánh giá | Snapshot có phiên bản và quyền hiện hành | Risk tư vấn, Core kiểm tra và lưu | Decision ID và hash |
| Analyst | Điều tra | Ca được giao, phản chứng còn quyền | Đề xuất và yêu cầu dữ kiện | Proposal và phiên bản ca |
| Reviewer | Duyệt độc lập | Đúng yêu cầu, intent và thời hạn | Duyệt hoặc trả lại | Grant có phạm vi hoặc quyết định từ chối |
| Risk Engineer và Approver | Quản lý phiên bản | Artifact, checksum và báo cáo | Tác giả trình, người khác duyệt | Approval và activation revision |
| Admin và vận hành | Đối soát hoặc sửa sai | Chỉ hàng đợi được cấp quyền | Mở việc, kiểm tra và chuyển duyệt | Audit ID và trạng thái việc |
| Lab Operator | So sánh phương án | Dữ liệu mô phỏng riêng | Chạy workload đã khóa | Manifest hash và kết quả |
| Support | Tra cứu cùng khách | Chỉ biên nhận khách được phép chia sẻ | Hướng dẫn khách tự đọc trạng thái | Mã yêu cầu, không cấp thêm quyền API |

## Câu hỏi phỏng vấn chưa kiểm chứng

| Người tham gia | Yêu cầu minh chứng | Điều làm thay đổi hướng |
|---|---|---|
| Chủ ngân sách chống gian lận | Trong tuần gần nhất, ai chịu phần mất mát, chi phí hỗ trợ và bao nhiêu ca có thể duyệt mỗi giờ? | Không có mẫu số đủ tin cậy thì chỉ báo cáo chi phí theo kịch bản |
| Điều tra viên và reviewer | Hãy dựng lại một ca nhầm người nhận và chỉ ra bằng chứng phản bác, thời gian, thao tác trùng và bước chuyển cấp | Nếu nhóm ca che mất thành viên, giữ hàng đợi từng ca và đánh giá lại |
| Hỗ trợ và người trả tiền | Sau cảnh báo hoặc thu hồi đồng ý, khách tìm trạng thái, hủy hoặc khiếu nại ở đâu? | Nếu không hoàn thành độc lập, sửa hướng dẫn và thử lại bằng nhiệm vụ quan sát |
| Đội tích hợp và Security | Host nhận biết timeout, lệnh trùng và mất quyền bằng tín hiệu nào? | Không có readback và ràng buộc scope thì chỉ chạy mô phỏng |
| Risk Lead | Điều tra viên được phép dùng nguồn nào, ai phê duyệt và khi nào quyền đó hết hiệu lực? | Thiếu chủ nguồn hoặc căn cứ sử dụng thì cách ly dữ liệu |
| Analyst và Support | Thời hạn phản hồi cảnh báo, duyệt HOLD, yêu cầu xóa và chuyển cấp là bao lâu? | Ghi giới hạn theo từng hàng đợi và thử lại với ca sát hạn |

Chưa phỏng vấn người thật. Mọi giả thuyết về người mua là UNVALIDATED. Tác vụ mô phỏng là PROXY_ONLY. [Các giả thuyết](research-hypotheses.md) là kế hoạch đo. Không có kết luận ROI, tính mới, hiệu quả hay quyền triển khai thực tế.
