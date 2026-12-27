# Sentinel AI · Kiểm định thanh toán và mô hình

**Giữ mô hình ở chế độ quan sát.** Core tiếp tục quyết định và ghi sổ theo quyền, quy tắc và xác nhận hiện hành. Người dùng có thể kiểm tra trước khi gửi, dừng giao dịch, lấy lại biên nhận sau mất kết nối và yêu cầu xem xét. Chưa có bằng chứng đủ để dùng điểm B0–B2 làm căn cứ can thiệp, xác nhận tiết kiệm tiền hay mở pilot.

[Phạm vi 5 mô-đun và 13 vấn đề](../../docs/plan/09-sandbox-audit.md) · [49 FR, 22 NFR, 10 hành trình và 13 UI](../../docs/plan/10-acceptance-matrix.md) · [Tiêu chuẩn gốc](../../SPEC.md#L1027) · [Kết quả V52](runs.txt) · [Kết quả V53](runs-v53.txt) · [Chạy lại và lỗi đã sửa](reproduce.md)

## Phạm vi phiên bản

**Bản tích hợp cuối** · `codex/validation-v54` tại `D:/projects/sg-integration-v54` kết hợp mốc V53 đã kiểm chứng `8cb9737` với hai commit 9Router đã hoàn tất đến `2fd11be`. Không thay đổi nhánh nguồn. [Bằng chứng V54](runs-v54.txt) tách các lần kiểm tra này khỏi kết quả V52 và V53. Đối với luồng thiếu tiền sau duyệt, Chrome qua cả ba ca có và không mất phản hồi. Thông báo cho biết tiền chưa chuyển, khách có thể đánh giá lại hoặc hủy. Không sử dụng lại quyền duyệt cũ.

**measured** · V54 qua Gate A tự động tại `79dd6d3`, 217 kiểm thử Python và 2 kiểm thử con, 48 kiểm thử Java. Với từng bên gửi và nhận, thử lần lượt số dư thiếu, sai, cũ và ở trạng thái bất thường. Cả 8/8 ca đều chặn hai lần xác nhận cùng khóa bằng HTTP 503. Sau 16 lượt thử, không thấy thay đổi ngoài ý muốn trong 13 bảng được theo dõi. Phép thử chỉ so sánh trạng thái trước và sau các lần xác nhận khi đã đưa lỗi vào.

Nhánh cục bộ `codex/validation-v52` bắt đầu từ mã 9Router đã commit `62b28bc` và bản sửa 5 mô-đun `d777b25`. Sau khi đóng băng kết quả V52, nhánh tích hợp thêm commit `6db50f4` tại `4e4e902`. Giữ giao diện tối và thêm bộ chọn cho đối chiếu tên. Chỉ giải quyết xung đột tại worktree riêng. Không thay đổi mã đang sửa ở phiên 9Router. Kết quả mô hình được đo tại V52. V53 và V54 kiểm tra tích hợp lại các mô hình đó.

**measured** · Gate A tự động qua trên cả `d3629df` và `4e4e902`. V53 qua 213 kiểm thử Python và 2 kiểm thử con, 48 kiểm thử Java, 101 thao tác OpenAPI và 53 migration PostgreSQL. Chrome 320 px qua bốn kết quả đối chiếu tên, mất phản hồi và thu hồi sau hủy với 0 bút toán. Kafka đối chiếu 30 sự kiện trong kịch bản người nhận, kể cả phát lại. Danh bạ thay đổi rồi khôi phục không làm sống lại kết quả cũ. Kiểm thử bổ sung `e566998` nhận HTTP 503 và 0 bút toán trong cả hai trường hợp số dư lưu tạm bị sai và bị thiếu. OSV không báo vấn đề trong phần đã quét, riêng lượt kiểm tra POM của Core lọc 6 gói nội bộ hoặc không quét được.

## Quyết định theo bằng chứng

| Phần | Đo được và tác động | Quyết định |
|---|---|---|
| 1 · Ví và sổ cái | 32 lần xác nhận đồng thời với cùng khóa trả cùng biên nhận. Hết quyền duyệt và thu hồi trước đều ghi 0 lần. Xác nhận trước ghi 1 lần. Hai lệnh 5 triệu đồng đi qua ALLOW và WARN theo chính sách, hủy WARN không chuyển tiền. | Reviewer độc lập duyệt [các ca tài chính V52](runs.txt) trong phạm vi kỹ thuật. Thu hồi dùng SQL mô phỏng, xác nhận dùng HTTP. [Gate B chính thức](../../docs/release-gates.md) còn mở. |
| 2 · Dữ liệu và bằng chứng | [1 triệu giao dịch, 50.000 tài khoản](data.md). 767.675 nhãn dùng được trong 800.000 dòng phát triển. 32.324 chưa rõ, 1 bị thu hồi. Thử khôi phục bản sao trước thu hồi, phát lại hai lần và đối chiếu số dư. | Có dữ liệu để chạy lại. Chưa chứng minh đại diện người dùng thật. Trạng thái BACKUP_PENDING chưa phải xóa hết bản sao. |
| 3 · Risk, chính sách và cảnh báo | [9 cặp tiếng Việt](scenarios.md) qua TLS. Sau sửa, số cặp khác nhãn tăng 7 lên 9, khác hướng dẫn tăng 5 lên 7. Bài học OTP đứng riêng được báo thiếu ngữ cảnh. Đặt cọc cho người lạ được nhắc xác minh chuyển khoản. | Cải thiện trên 18 mẫu hồi quy. Tránh suy độ chính xác từ chính các mẫu đã dùng để sửa. Không mở rộng graph hay MAS để giải quyết lỗi xếp hạng hiện tại. |
| 4 · Protect và điều tra | Chrome thử mất phản hồi, tải lại, hủy, bằng chứng, báo cáo, khiếu nại. Bốn đề xuất đồng thời vào hai hàng đợi duyệt. Người khác phê duyệt từng lệnh. | Tiếp tục quy trình có người duyệt. Chưa có bộ đánh giá AG3 và nhiều agent dùng mô hình thật. |
| 5 · Hiệu năng và giá trị | [200 yêu cầu tạo lệnh](create-probe.json) được xếp lịch trong 1 giây. [Phân tích giá trị](value.md) cho ba kịch bản giả định từ âm 13,54 đến dương 64,16 triệu đồng/tháng trên một triệu ý định. | Tải và hiệu quả kinh doanh chưa đạt điều kiện mở rộng. Kịch bản cơ sở giả định âm 7,6 triệu đồng/tháng. Sổ chi phí thực tế có 0 dòng. |

## Trạng thái Gate B

**IN_PROGRESS** trong [sổ nghiệm thu](../../docs/release-gates.md). Reviewer độc lập chấp nhận các kiểm thử tài chính đã chạy. Các dòng sau đối chiếu [ma trận RC](../../SPEC.md#L2572) với [lịch chạy V53](runs-v53.txt) và [hồi quy V54](runs-v54.txt). Không có chữ ký phát hành hoặc chứng nhận bên ngoài.

| Mã | Kết quả kỹ thuật | Giới hạn |
|---|---|---|
| RC-T01 | 55 quyết định, 32 phép chiếu, 12 replay và các nhánh null action. | Dùng tín hiệu được cấp trong sandbox. |
| RC-T02 | Kiểm số dư, cạnh tranh chi, 32 xác nhận, bắt lỗi số dư thiếu và sai trước ghi. | Trên Core, PostgreSQL và các tài khoản giả lập. |
| RC-T03 | Xung đột key và reference, hết lease, khởi động lại, 7 ngày và kiểm quyền. | Tombstone được thử bằng dịch thời gian trong fixture. |
| RC-T05 | [Kiểm tra ánh xạ thao tác và 50 seed](../../tests/contract/test_alpha.py), tranh chấp khi hủy, duyệt và thu hồi. | Bộ kiểm tra hợp đồng không chứng minh mọi trạng thái phụ đã có giao diện. |
| RC-T08 | [Bộ đọc v1/v2 theo hai thứ tự](../../alpha/events.py), cắt sau khi Kafka xác nhận, phát lặp, khôi phục, thiếu sự kiện giữa chuỗi và cô lập replay. | V2 mới được kiểm ở mức hợp đồng. Chưa triển khai song song hai bộ đọc trên hệ thống đang phục vụ. |
| RC-T09 | [Kiểm liên kết báo cáo](../../tests/db/associations.sql) không có khóa trực tiếp tới case. Tái dựng đúng bản 1 trước khi sửa và bản 2 tại thời điểm sửa, cả trên DB mới lẫn DB nâng cấp. | Tái dựng trên tình huống kiểm thử, chưa đo tải tái dựng quy mô lớn. |
| RC-T13 | Sau duyệt, số dư thay đổi khiến giao dịch phải đánh giá lại. Thử thông báo V54 sau tải lại, từ chối bản cũ và hủy. | Chưa có phép đo mức hiểu của người dùng. |

## Mô hình và độ tin cậy

**measured** · [Chẩn đoán seed 42](diagnosis.md) tái lập 0/45 trên từng mô hình. Chỉ cho phép 1 cảnh báo nhầm tại mức 0,1%. Ca dương tính tốt nhất của B1 đứng sau 42 ca âm tính và B2 sau 56. B0 cho cùng một xác suất sau hiệu chỉnh. Tăng số mẫu giải quyết độ phân giải của ngưỡng, chưa cung cấp những tín hiệu ngữ cảnh mà mô hình không quan sát được.

[Thiết kế đăng ký trước](study-plan.yaml) ở `dd0a8e3` · [Tập phát triển lớn](diagnosis-scaled.json) · [Mã băm mô hình](models.json) · [Manifest từng phép thử](workload.json) · [Kết quả độc lập và khoảng tin cậy](aggregate.json)

| Mô hình | Phát triển TP / 1.970 | FP / 94.048 | Độc lập TP / 480 | FP / 480 | Recall độc lập | FPR độc lập | AP độc lập |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 · quy tắc | 0 | 0 | 0 | 0 | 0% | 0% | 0,5000 |
| B1 · logistic | 2 | 94 | 160 | 160 | 33,33% | 33,33% | 0,5035 |
| B2 · LightGBM | 1 | 94 | 21 | 24 | 4,375% | 5% | 0,5018 |

Các cột phát triển dùng phần validation, nơi chọn mô hình và ngưỡng. Mục tiêu kết hợp là recall ≥30% và FPR ≤0,1% với ngưỡng đã chọn. **0/3 đạt cả hai**. B2 tăng recall 4,375 điểm phần trăm so với B0, khoảng tin cậy ghép cặp 95% từ 1,63 đến 6,95 điểm. Khoảng này chỉ xét bộ đề và mô hình đã khóa với một seed huấn luyện. Chưa đo biến thiên khi huấn luyện lại hay đổi chiến dịch. Chưa đủ cơ sở xác nhận FPR ngoài mẫu. FPR quan sát của B2 cao gấp 50 lần trần. Nhóm chưa có lịch sử của B2 đúng 0/240 ca dương, nhóm đã có lịch sử đúng 21/240. Với ngưỡng phụ 1% có 43 TP và 37 FP. Không đổi ngưỡng sau mở nhãn.

Bộ độc lập gồm 1.440 hộ giả lập, trong đó 480 chưa rõ được giữ trong mẫu số xử lý và loại khỏi chỉ số nhị phân. Cả ba mô hình đều có 1.440 kết quả, mỗi loại lỗi, dở dang và quá giờ đều bằng 0. Một FP đã tương đương 0,2083%. Ngay cả B0 có 0 FP, cận trên chính xác hai phía 95% vẫn là 0,766%. Cần ít nhất 3.688 âm tính độc lập với 0 FP để cận trên này xuống 0,1%. Phân bố cân bằng, người nhận quen hay mới và số tiền được ghép giữa các lớp. Không có kênh xác minh tên hay thiết bị trong bộ này. Mã hóa là không có kết quả tên, chưa thấy thiết bị. Điểm không đọc nội dung, nhãn, mã định danh hay thứ tự. AP gần 0,5 trên tập cân bằng. Không dùng tỷ lệ lớp, Brier hoặc ECE của tập này để suy xác suất mất tiền thực tế.

**Giới hạn độc lập.** Agent giữ bộ đề có cùng họ mô hình với nhóm triển khai, dùng khóa riêng và một lượt mở được ghi nhận. Các tiến trình dùng chung tài khoản máy. Việc chia vai và thư mục cùng tệp khóa mở một lần không tạo cách ly cấp hệ điều hành. Đây là PROXY_ONLY. Không dùng kết quả này thay kiểm định độc lập bên ngoài. Dữ liệu phát triển có người gửi lặp lại, còn bộ độc lập khác ID, thời gian và mẫu kịch bản. Kiểm tra lineage theo intent và ngữ cảnh người gửi trả `PASS lineage build\lineage.tsv`. SHA-256 của bảng tạm là `4ab80771c45276223774527964e72790eec568eaafea52c0d20e7458ba5e1808`. Lượt đọc khi bảng đang được ghi báo `BLOCKED: missing source_group_id`, kiểm tra trên bảng hoàn tất mới đạt. Đây là kiểm tra bổ sung sau chạy.

## Mười hành trình

[Tiêu chí đầy đủ](../../docs/plan/03-journeys.md) yêu cầu cùng một ca từ giao diện đến Core, quyền, audit, sổ cái và vết kiểm thử đã che thông tin. Không có đủ hồ sơ đó cho cả 10 ca. Dưới đây là phần chạy thực tế và khoảng trống ở Gate E.

| Mã | Đã kiểm tra trên chức năng hiện có | Còn thiếu để ký duyệt |
|---|---|---|
| WF-01 | Chrome chọn ảnh, OCR cách ly, liên kết đúng phiên bản, từ chối xác nhận cũ, hủy không ghi sổ. QR hỏng và nguồn mâu thuẫn ở kiểm thử dịch vụ. | Cùng chuỗi trên UI cho mọi biến thể, gồm ảnh sai một số và worker chậm. |
| WF-02 | Hai lệnh 5 triệu, 32 retry, đủ nhánh, thay số dư, hết quyền và thứ tự hủy/xác nhận. | Bộ vết UI và quyền đồng nhất cho mọi biến thể. |
| WF-03 | Cursor, giao ca, phân công, SLA và quá tải. | Dữ liệu 1 triệu đã sinh riêng. Chưa nạp toàn bộ vào queue để đo tách/gộp, đếm lại và so đối chứng. |
| WF-04 | Duyệt độc lập trên case chung, release và deny, quyền bị thu hồi, xác nhận riêng. | Timeline, nguồn, phản chứng và xuất bản đã che toàn hành trình. |
| WF-05 | Biên nhận, hạn mức, tag hết hạn, thu hồi, yêu cầu xóa, khôi phục. | Theo dấu đủ một ca duy nhất qua báo cáo, khiếu nại và xóa khỏi bản sao. |
| WF-06 | Chấm nền, cô lập tenant, từ chối checksum sai, đổi chính sách làm mất hiệu lực quyết định cũ. | So sánh với host thật sự được phép, hai cấp duyệt, canary, drift và rollback. |
| WF-07 | Không tải ảnh, mất phản hồi, khởi động lại, dùng lại key, một biên nhận. | Kiểm chứng mọi biến thể bằng chứng trễ và mất quyền trên UI. |
| WF-08 | Incident và appeal qua Chrome, biên nhận sau retry, hộp thư, từ chối bổ sung, tiền không đổi. | Theo đến ý định mới sau khiếu nại được chấp nhận và đủ thời hạn hỗ trợ. |
| WF-09 | Hai thứ tự thu hồi, đối soát phát hiện dữ liệu lệch, phục hồi và phát lặp. | Đã thử nhà cung cấp giả lập trả UNKNOWN và sửa có phê duyệt ở dịch vụ. Thiếu chuỗi đầy đủ trên giao diện. |
| WF-10 | Duyệt thủ công vẫn có sẵn. | Chưa có so sánh deterministic, AG3, multi, auto cùng ngân sách. Không dùng kết quả giả để thay thế. |

## Tải và hành vi người dùng

**measured** · V52, Ryzen 5 7535HS, 6 lõi vật lý, 15.557 MiB RAM, JVM giới hạn 2 CPU và heap 256 MiB, Chrome và PostgreSQL 16.13 trên máy dùng chung. [Bài thử](../../tests/wallet/run_capacity_probe.py) dùng một người gửi, 10 lần khởi động sau hai lệnh đối chứng, 32 luồng, từng yêu cầu HTTPS mới, không xác nhận các lệnh đo tải. 200/200 trả OK/ALLOW, 0/200 trong 400 ms. Tính từ thời điểm gửi dự kiến đến khi nhận phản hồi, p50/p95/p99 lần lượt 5.856/8.638/8.822 ms. Thời gian thoát hết hàng đợi 9,828 giây. p95 chờ phía máy phát khoảng 7.243 ms. Chỉ có một bút toán của lệnh đối chứng.

**inferred** · Không thể quy toàn bộ độ trễ cho Core. Chưa có số đo Risk API riêng ở 200 RPS liên tục cùng 1.000 event/s trong 15 phút. Mốc p95 ≤100 ms, p99 ≤250 ms và yêu cầu phản hồi đúng hạn chưa được xác nhận. Cần tách máy phát tải, dùng kết nối thường trực, nhiều khách và đo riêng từng chặng trước khi tối ưu.

**Chưa đo trên người thật.** [NFR-12](../../SPEC.md#L966) đặt mục tiêu thành công tác vụ ≥90%. Cần đo riêng việc hiểu đúng tình trạng tiền và bước tiếp theo. Mốc hoàn tất hợp lệ 95% là giả định tính cỡ mẫu. [Đề xuất](../../docs/plan/06-pre-wp02.md#L68) yêu cầu cận dưới một phía 95% của chênh lệch hoàn tất lớn hơn −1 điểm phần trăm. Giảm thời gian điều tra ≥20% cũng là mục tiêu. [Kế hoạch đo, điểm hòa vốn và giả định năng lực](value.md) tách chi phí lỗi khỏi chi phí thành công. Chưa có số tiền ngăn mất, ROI hoặc kết quả khảo sát thực tế.

## Quyết định sản phẩm tiếp theo

1. Giữ đối chiếu tên và Scam Check là lựa chọn của người gửi. Quyền chuyển tiền vẫn do Core kiểm tra. Không tự chặn giao dịch bằng mô hình hoặc suy rằng không thấy dấu hiệu nghĩa là an toàn.
2. Chỉ thử nghiệm mô hình tiếp theo trên dữ liệu phát triển có tín hiệu thực sự đến trước lúc quyết định và được phép dùng. So sánh cùng giao dịch giữa quy tắc của host và quy tắc cộng tư vấn. Khóa trước nhóm thiếu ngữ cảnh, tín hiệu mâu thuẫn, độ phủ, chi phí và chỉ số cảnh báo nhầm. Dùng bộ giữ kín mới. Không điều chỉnh theo 1.440 hộ vừa chấm.
3. Ưu tiên kiểm thử hiệu năng trên thiết bị tách biệt và hoàn thiện bằng chứng UI theo từng hành trình. Chưa có lý do dựa trên kết quả này để tăng chi phí graph hay nhiều agent. Gate C–E chưa đủ điều kiện và pilot vẫn bị chặn.
