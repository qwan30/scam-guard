# ScamGuard AI / Sentinel có đáng triển khai?

**Rà soát ngày 16/12/2026 · Việt Nam · Quyết định đầu tư từ PoC đến vận hành thật**

> **Tiếp tục đầu tư theo từng phép thử trong sandbox. Chưa đưa vào luồng tiền thật.** Câu hỏi cần trả lời trước tiên là với những lệnh mà ví vẫn cho qua, một bước xác minh đúng lúc có giúp người đang bị dụ dừng chuyển tiền, trong khi người chuyển đúng vẫn hoàn tất giao dịch hay không.

| Câu hỏi | Câu trả lời để ra quyết định |
|---|---|
| Dự án làm gì? | Đưa thông tin có thể kiểm tra vào thời điểm người gửi còn có thể đổi ý. Khi có nghi vấn, chuyển hồ sơ sang đội chống gian lận để kiểm tra, xử lý và sửa sai. |
| Giải quyết vấn đề gì? | Trong lừa đảo chuyển tiền do chính chủ xác nhận (APP scam), người gửi có thể nhập đúng OTP, đúng tên người nhận và vẫn trả tiền theo một câu chuyện bịa. Sau ghi sổ, cơ hội ngăn lần chuyển đó đã qua. |
| Ai mua? | Giả thuyết B2B2C của spec. Ngân hàng, ví hoặc nhà cung cấp dịch vụ thanh toán (PSP) tích hợp và chi trả. Người chuyển hưởng lợi. Đội chống gian lận và hỗ trợ phải xử lý được khối lượng phát sinh. Chưa có bằng chứng cam kết mua. |
| Giải pháp có gì đáng thử? | Ghép giao dịch, hành vi người nhận và ngữ cảnh tự nguyện. Kiểm tra bằng chứng có thuộc đúng lệnh và còn hiệu lực, đề xuất hành động rồi theo dõi kết quả. Hệ thống thanh toán của đối tác (host) giữ quyền quyết định. |
| Đã đạt gì? | **Gate A đã qua** cho hợp đồng sandbox. Bản sao sạch vượt qua **17/17 kiểm thử hợp đồng** khi chạy lại. Sáu cặp mô phỏng giữ nguyên kết quả host. Kiểm tra bổ sung phát hiện một bất nhất về mã đánh giá. **0/21 thí nghiệm E01–E21 có kết quả nghiệm thu** trong sổ theo dõi. |
| Tác động bao nhiêu? | Chưa đo được tổn thất tránh được, tỷ lệ báo nhầm hay lợi ích ròng của Sentinel. Trong kịch bản giả định ở mục 6, phát hiện thêm 15 lệnh trên một triệu, giảm kỳ vọng 30 triệu đồng tổn thất chung nhưng bên mua vẫn **âm 7,6 triệu đồng**. Bên chịu thiệt hại và bên trả phí có thể khác nhau. |
| Khi nào mở rộng? | Khi đối tác xác nhận có khoảng trống sau kiểm soát hiện tại, có đường lấy nhãn hợp lệ, và phép thử đủ lực chứng minh lợi ích tăng thêm ở cùng giới hạn báo nhầm và năng lực duyệt. Nếu thiếu hai điều đầu, dừng mở rộng chức năng chấm điểm. |

**Đọc nhanh** · [Repo](#2-bằng-chứng-trong-repo) · [Thị trường](#3-thị-trường-và-benchmark-bên-ngoài) · [Báo nhầm](#4-một-triệu-lệnh-sẽ-tạo-ra-bao-nhiêu-cảnh-báo) · [Phép thử](#5-thiết-kế-benchmark-để-quyết-định) · [Hòa vốn](#6-ai-hưởng-lợi-và-ai-trả-tiền) · [Triển khai](#7-từ-poc-đến-vận-hành-thật) · [Điểm dừng](#8-thứ-tự-đầu-tư-và-điểm-dừng)

**Quy ước.** Số đã kiểm tra trong repo chỉ áp dụng cho hiện vật được dẫn. Số công bố ngoài giữ nguyên thị trường, thời kỳ và mẫu số của nguồn. Mục tiêu spec là điều phải thử. Mọi kịch bản tính toán đều ghi giả định. “Điểm %” là chênh lệch tuyệt đối giữa hai tỷ lệ. Lần rà soát này không có dữ liệu khách hàng, phỏng vấn người thật hay quyền truy cập SIMO.

## 1. Tầm nhìn qua một lần chuyển tiền

**Phân khúc thử nghiệm đề xuất là lệnh chuyển cho người nhận mới khi người gửi có lý do nghi ngờ, dù tên tài khoản khớp và host chưa phát cảnh báo mạnh.** Có thể so sánh với một phương án rất rẻ, quan sát thời điểm đổi ý và kiểm tra giá trị của ngữ cảnh. Chưa có số liệu chứng minh đây là phân khúc lớn nhất tại Việt Nam. Phải đo thêm trên toàn bộ lưu lượng đủ điều kiện để tránh chọn riêng những người vốn đã cảnh giác.

### Ví dụ đặt cọc 1.500.000 đồng

Người bán vừa nhắn đổi tài khoản và giục trả ngay. Ví hiển thị đúng tên chủ tài khoản mới. Tên khớp trả lời được “tiền sẽ đến tài khoản nào”. Người mua còn cần biết “người bán mình đã liên hệ có thực sự yêu cầu đổi tài khoản hay không”.

1. **Trước khi xác nhận.** Host kiểm tra người nhận và các quy tắc sẵn có. Người mua có thể tự chọn kiểm tra tin nhắn hoặc QR. Nếu không chia sẻ, luồng thông thường vẫn hoạt động. Không đọc nền SMS, danh bạ hay màn hình.
2. **Khi có nội dung.** Đối chiếu nguồn, thời điểm, số tiền, người nhận và phiên bản lệnh. Ảnh cũ, thông tin mơ hồ hoặc khác người nhận chỉ phục vụ tư vấn về nội dung. Gắn đúng lệnh cũng chưa chứng minh người gửi tin nói thật. Người dùng có thể gỡ bằng chứng.
3. **Lúc còn có thể dừng.** Nếu đủ căn cứ về việc đổi tài khoản, có thể hiện “Tin nhắn bạn gửi đề nghị đổi tài khoản nhận tiền. Hãy gọi cho người bán bằng số bạn đã lưu trước đó để xác nhận.” Cho chọn **Kiểm tra lại**, **Hủy lệnh** và bước tiếp tục thích hợp theo chính sách. Bấm đã đọc cảnh báo không được xác nhận chuyển tiền.
4. **Nếu phải chờ.** Màn hình nói rõ tiền đã đi chưa, ai xử lý, hạn chờ và quyền hủy. Trong sandbox, `HOLD` chỉ giữ lệnh, không phong tỏa số dư. Duyệt xong phải đánh giá lại, kiểm tra số dư và xác nhận hợp lệ. Hết hạn không tự chuyển.
5. **Sau khi đã chuyển.** Giữ biên nhận, hướng tới kênh hỗ trợ chính thức của host, tiếp nhận báo cáo, lưu mốc thời gian, cho theo dõi và khiếu nại. Điều tra viên xem cả dữ kiện bác bỏ nghi ngờ. Không hứa thu hồi tiền. Báo cáo, hủy và chuyển thành công đều chưa phải nhãn lừa đảo.

Đây là hành trình mong muốn theo [SPEC §0–4, §12–13 và sửa đổi WP01](SPEC.md), có bổ sung ví dụ tự xây dựng. **Phép thử quan trọng nhất** là so ba cách trên cùng tình huống. A dùng luồng hiện tại. B thêm bước gọi xác minh và hủy rõ ràng theo quy tắc, không dùng AI. C giữ giao diện B và thêm ngữ cảnh đã kiểm tra. B thắng A chứng minh giá trị thiết kế. C phải thắng B mới có lý do trả thêm tiền xử lý ngữ cảnh.

### Ba hướng kinh doanh cần kiểm chứng riêng

| Đề xuất | Ai quyết định sử dụng | Đối chứng phải thắng | Lý do giữ hoặc dừng |
|---|---|---|---|
| Hỗ trợ trước chuyển tiền, ưu tiên đầu tiên | Chủ luồng chuyển tiền và phụ trách rủi ro | Kiểm soát hiện tại, tín hiệu người nhận, cảnh báo có hành động và hạn mức đã có | Giữ khi giảm thêm tổn thất ở cùng giới hạn ma sát. Dừng nếu tín hiệu chỉ đến sau chuyển. |
| Hồ sơ điều tra và sửa sai | Quản lý vận hành chống gian lận | Tra cứu có cấu trúc, dòng thời gian, mẫu báo cáo, phân công thủ công | Có thể đáng mua độc lập nếu giảm thời gian toàn ca, không che ca hoặc làm sai quyết định. |
| Công cụ mô phỏng và kiểm định chính sách | Đội kỹ thuật rủi ro và kiểm định mô hình | Phát lại giao dịch bằng quy tắc và báo cáo nội bộ | Vẫn có giá trị kỹ thuật khi thiếu đối tác thật. Chỉ bán được nếu thay thế một công việc có ngân sách. |

**Khác biệt đáng bảo vệ** là trả lời được tại sao đã can thiệp vào đúng lệnh đó, tín hiệu nào còn hợp lệ lúc ấy, điều gì thay đổi sau sửa sai và có hơn phương án rẻ nhất ở cùng mức rủi ro hay không. Lợi thế lâu dài, nếu có, đến từ tích hợp đúng quyền và chuỗi kết quả được kiểm chứng. Dự án hiện chưa sở hữu lợi thế dữ liệu này.

## 2. Bằng chứng trong repo

**Bản chốt kiểm thử** `9da883df80b92c68ca2b9f05aacfb99860aa1368`, Python 3.12.10, [SPEC.md](SPEC.md) v1.3.1 + WP01, SHA-256 `9e89fe0651db2ea88979259c6da648c096e061f02ec23cb68388a5a164abf4fc`. Đọc bản hiện hành và sửa đổi cuối tệp theo [README](README.md). Biên bản A và sổ nghiệm thu đã được cập nhật trong lúc rà soát. Phân biệt số chạy trên commit với trạng thái tài liệu sau đó.

| Đã kiểm tra | Quan sát | Giới hạn kết luận |
|---|---|---|
| [Biên bản A](evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/manifest.json), [trạng thái](docs/implementation-status.md), [các cổng](docs/release-gates.md) | A đạt trên bản chốt, CI cục bộ và phê duyệt sandbox. B tài chính, C dữ liệu, D điều tra, E vận hành chưa bắt đầu. Thí điểm thật bị chặn. | Đã đối chiếu biên bản và log. Lần rà soát này trực tiếp chạy lại bộ test Python và phép thử lược đồ, không tự chạy lại toàn bộ CI. |
| [Kiểm thử hợp đồng](tests/contract/test_alpha.py) và [kiểm thử ranh giới](tests/contract/test_boundaries.py) trên bản sao sạch | `17 passed in 37.95s` | 37,95 giây là thời gian chạy bộ test cục bộ. Không suy được thời gian phản hồi một lệnh. |
| [Chỉ mục](docs/contract-index.json), [OpenAPI](contracts/openapi/openapi.yaml), [vector](contracts/fixtures/decision-vectors.json) | 85 hiện vật trong chỉ mục, 93 đường dẫn, 95 thao tác HTTP, 55 vector quyết định, 24 ca kiểm tra dữ liệu trả về và lỗi, 12 ca phát lại | Đây là số lượng hợp đồng và dữ liệu kiểm thử. Chưa có bằng chứng 95 API đang phục vụ. |
| [Trình tạo](alpha/host.py), [kết quả](contracts/fixtures/host-comparison.json), [thẻ dữ liệu](docs/data-cards/host.md) | Dựng lại tệp khớp từng byte. 6/6 cặp giữ kết quả host, 0 thay đổi | Đầu ra hai phía đều viết sẵn. Không có mô hình, nhãn APP hay can thiệp thật. |
| [Ma trận truy vết](docs/traceability.csv) và [E01–E21](research/experiments/README.md) | Bản cập nhật sau A có 275 dòng, 34 PASS, 23 IN_PROGRESS, 218 NOT_STARTED. Cả 21 thí nghiệm đều NOT_STARTED. | Các hàng có trọng số và mức độ phụ thuộc khác nhau. Không lấy 34/275 làm phần trăm hoàn thành sản phẩm. |
| [Kế hoạch](contracts/benchmark/study-plan.yaml), [chi phí](contracts/benchmark/cost.csv), [Makefile](Makefile) | 27 trường kế hoạch đều null, bảng chi phí mới có tiêu đề. Chưa có đích `make benchmark` như §16.5 dự kiến. | Chưa có cấu hình đánh giá cuối, bảng giá hay kết quả để công bố ROI. |

Ở bản trước `c16680d`, bản sao sạch cho `1 failed, 15 passed` với `contract-index.json drift`. Trong thư mục đang thay đổi từng có thêm lỗi `exception_code`. Chạy lại trên bản chốt mới đã qua cả hai. Phép thử bổ sung bên dưới độc lập với các lỗi cũ.

| Lệnh mô phỏng | Tư vấn shadow | Kết quả host ở cả hai nhánh |
|---|---|---|
| accepted | ALLOW | POSTED |
| warn | WARN | CANCELLED |
| extra-check | STEP_UP | DECLINED |
| review | HOLD | UNKNOWN |
| refusal | DENY | POSTED |
| timeout | null, UNAVAILABLE | CANCELLED |

Trong chế độ **shadow**, host tự quyết như cũ và Sentinel chỉ quan sát. Hàng `refusal` thể hiện rõ ranh giới này. Hàng `warn` đã bị hủy ngay ở nhánh gốc. Nếu đếm nó là một vụ cứu tiền thì phép đo đã sai ngay từ thiết kế.

### Ba khoảng trống đáng sửa trước khi mở rộng

**1. Mã trả về có thể làm đứt đường phản hồi. Đã tái hiện trên lược đồ.** [OpenAPI, dòng 76–81, 218–219 và 281](contracts/openapi/openapi.yaml#L76) cho phép dấu chấm và dấu hai chấm trong `PartnerDecision.assessment_id`. Tham số đọc lại và `Outcome.assessment_id` chỉ nhận chữ, số, gạch dưới và gạch ngang. Giữ nguyên [mẫu hợp lệ](contracts/fixtures/host.json), thay đúng một mã và kiểm tra bằng JSON Schema Draft 2020-12 cho kết quả sau.

| Mã thử | Trả quyết định | GET theo mã | Gửi Outcome |
|---|---|---|---|
| `shadow_1` | Đạt | Đạt | Đạt |
| `a.b` | Đạt | Trượt | Trượt |
| `a:b` | Đạt | Trượt | Trượt |

Đây là bất nhất hợp đồng. Chưa chứng minh dịch vụ thật từng sinh mã đó. Hậu quả có thể là không đọc lại được sau mất phản hồi và mất liên kết khi đo kết quả. WP01 nên dùng một kiểu mã chung, kiểm tra tương thích dữ liệu cũ và thử mọi mã phát ra đều dùng được cho cả GET lẫn phản hồi. Xem cách lặp lại ở cuối bài.

**2. Kênh đối tác chưa chứng minh được giả thuyết ngữ cảnh.** `Assessment` có đúng sáu trường về lệnh, người trả, người nhận, số tiền, tiền tệ và thời điểm. Lược đồ đóng. Không có trường trực tiếp cho bằng chứng đã gắn, chất lượng nguồn hay phiên bản chính sách đối chứng. Mã tham chiếu có thể dùng để tra cứu trong hệ thống đã được cấp quyền. Cần chứng minh đường tra cứu ấy, thời điểm dữ liệu sẵn có, cách thu hồi và cách đối chiếu với phiên bản lệnh. Nếu chỉ có sáu trường và không có nguồn liên kết, chỉ thử mô hình giao dịch cơ bản. Không thêm ảnh thô vào API thanh toán để lấp khoảng trống.

**3. Kết quả giao dịch chưa đủ để học.** `Outcome.result` có bốn giá trị POSTED, DECLINED, CANCELLED, UNKNOWN. Phải nối sang nguồn nhãn độc lập có loại vụ việc, thời điểm biết, độ chín, người xác minh, số tiền tổn thất, thu hồi và lịch sử sửa nhãn. Đo tỷ lệ nối được ở từng nhánh hành động. Nếu chỉ xác minh ca đã cảnh báo, hệ thống sẽ không biết mình bỏ sót bao nhiêu. [Thiết kế dữ liệu §14, A2 và A5](SPEC.md) đã đặt hướng này, phần còn thiếu là chứng cứ vận hành.

## 3. Thị trường và benchmark bên ngoài

### 3.1 Việt Nam đã có gì?

| Giải pháp và nguồn | Khả năng hoặc số liệu công khai đến ngày rà soát | Điều Sentinel phải chứng minh thêm |
|---|---|---|
| [SIMO qua Bảo hiểm tiền gửi Việt Nam](https://div.gov.vn/chuyen-doi-so-nganh-ngan-hang-nam-2026-du-lieu-dan-loi-ai-dong-hanh-ngan-hang-kien-tao-he-sinh-thai-so) và [Tạp chí Thị trường Tài chính Tiền tệ](https://thitruongtaichinhtiente.vn/an-toan-giao-dich-so-ngan-hang-siet-la-chan-nguoi-dung-giu-chot-chan-cuoi-87700.html) | Đến 06/08/2026 có hơn 4,9 triệu lượt nhận cảnh báo, hơn 1,6 triệu lượt dừng/hủy, giá trị tương ứng hơn 5,5 nghìn tỷ đồng. Nguồn thứ hai dẫn báo cáo đến 29/11/2026 lần lượt là **hơn 7,7 triệu, hơn 3 triệu và trên 10,1 nghìn tỷ đồng**. | Hai mốc lũy kế, không cộng lại. Đây là lượt và giá trị lệnh dừng/hủy có nghi vấn. Thiếu nhãn, nhóm đối chứng, mẫu số toàn bộ lệnh, thông tin chuyển lại. Không tính được recall, tiền tiết kiệm hay quy mô doanh thu. |
| [Zalopay, 28/11/2025](https://zalopay.vn/zalopay-trien-khai-thi-diem-tinh-nang-canh-bao-tai-khoan-nhan-tien-nghi-ngo-gian-lan-lua-dao-7993) | Công bố thí điểm trong ví và qua NAPAS 24/7, kết hợp đánh giá nội bộ với SIMO. | Đối chứng phải có kiểm soát cục bộ và tín hiệu người nhận tương đương về loại thông tin. Không được nhận công của tín hiệu đối tác. |
| [MoMo, 31/07/2026](https://www.momo.vn/tin-tuc/thong-cao-bao-chi/momo-cung-chinh-phu-xay-dung-phan-xa-kiem-truoc-8964) | Công bố cảnh báo người nhận trước chuyển, xử lý bất thường thời gian thực, kiểm soát hạn mức và báo cáo lừa đảo. | Trình diễn cảnh báo đỏ và nút báo cáo trùng năng lực đã công bố. Cần đo ca nào được xử lý đúng hơn, nhanh hơn hoặc ít gây phiền hơn. |
| [Chống Lừa Đảo trên Zalo](https://chongluadao.vn/blog/2026/01/huong-dan-su-dung-chatbot-ai-cua-chong-lua-dao-tren-zalo/) và [ScamShield Singapore](https://www.scamshield.gov.sg/check-for-scams/how-to-check-for-scams-on-scamshield-app/) | Người dùng đã có thể kiểm tra đường dẫn, số điện thoại và ảnh tin nhắn. | So sánh Scam Check độc lập với kiểm tra gắn đúng lệnh. Đo số lượt hoàn tất xác minh, gắn sai, độ trễ và tác động lên lệnh hợp lệ. |
| [Hạn mức và thời gian chờ theo lựa chọn của khách hàng](https://www.div.gov.vn/giao-dich-ngan-hang-truc-tuyen-an-toan-tang-cuong-chot-chn-bao-ve-khach-hang) | Nguồn này nêu yêu cầu ngân hàng, chi nhánh ngân hàng nước ngoài xây dựng phương án và thực hiện trước 01/03/2027. | Đưa lựa chọn chờ và hạn mức vào đối chứng chi phí thấp. Tách thời gian chờ do khách đăng ký với giữ lệnh để điều tra. Xác minh phạm vi cho từng loại đối tác. |

**Kết luận cạnh tranh.** Nhu cầu phòng ngừa có thật và đã được đầu tư. Tần suất người dùng gặp cảnh báo không chứng minh còn ngân sách cho Sentinel. Đối thủ trực tiếp khi bán cho một ví có thể là đội nội bộ sửa màn hình xác nhận trong một chu kỳ phát triển. Cần đề nghị họ mô tả những vụ gần đây mà cách này vẫn bỏ sót, trong phạm vi được phép. Không suy đoán đối thủ thiếu đồ thị, AI hoặc dữ liệu chỉ vì không công bố.

### 3.2 Các mốc quốc tế có thể đối chiếu

| Nguồn và loại bằng chứng | Kết quả theo đơn vị gốc | Cách dùng và giới hạn |
|---|---|---|
| [UK Finance, nửa đầu 2026, tr. 6](https://www.ukfinance.org.uk/system/files/2026-11/HalfYearFraudReport2026_November.pdf#page=6), thống kê ngành | 138.345 vụ APP, thiệt hại 316,0 triệu GBP. Cùng kỳ 2025 có 110.822 vụ và 258,2 triệu GBP. | Tách số vụ và giá trị. Một vụ có thể có nhiều lần chuyển. Không chuyển tỷ lệ của Anh thành dự báo cho Việt Nam. |
| [PSR, Metric B, tr. 10](https://www.psr.org.uk/media/b50p3mlm/psr-2024-app-scam-performance-data-february-2026.pdf#page=10), 14 nhóm ngân hàng Anh | Từ 01/01 đến 06/10/2024, thấp nhất và cao nhất trong bảng là 30 và 131 giao dịch APP được báo cáo trên một triệu giao dịch gửi đi. | Lý do cần thử kịch bản hiếm. Mẫu số là lệnh đã gửi, khác với mọi ý định trước chuyển. Không dùng làm tỷ lệ thật của host. |
| [ASIC REP 761, mục phát hiện và dừng](https://download.asic.gov.au/media/mbhoz0pc/rep761-published-20-april-2023.pdf#page=13), bốn ngân hàng lớn Australia | 07/2021–06/2022, phát hiện và dừng khoảng 109 triệu AUD trên 845 triệu AUD giao dịch lừa đảo, xấp xỉ 13% theo giá trị. | Mốc lịch sử về kết quả vận hành. Không đồng nhất với số cảnh báo, recall theo số lệnh hay hiệu quả hiện nay. |
| [Pay.UK Confirmation of Payee](https://www.wearepay.uk/what-we-do/overlay-services/confirmation-of-payee/faqs/), đặc tả dịch vụ | Bốn nhóm kết quả đối chiếu tên gồm khớp, gần khớp, sai và không kiểm tra được. | Đưa cả bốn vào B0. Tên đúng vẫn có thể là tài khoản do bên lừa đảo kiểm soát. |
| [Visa A2A Protect và Pay.UK](https://www.visa.co.uk/products/visa-protect-a2a-payments.html), nhà cung cấp công bố | Visa nêu đã nhận ra 54% giao dịch gian lận lọt qua hệ thống hiện hữu trong thí điểm. | Mẫu số là phần lọt qua. Không cộng 54 điểm % vào recall toàn hệ thống. Chưa có ma trận nhầm lẫn và ngân sách cảnh báo tương đương Sentinel. |
| [Mastercard Consumer Fraud Risk](https://www.mastercard.com/europe/en/business/cybersecurity-fraud-prevention/financial-crime-management/consumer-fraud-risk.html), dữ liệu nội bộ 2026 | 99% điểm rủi ro được tạo trong dưới 200 ms. | Mốc tham khảo cho chấm điểm. Chưa biết tải, đường mạng, lỗi và cách đếm tương ứng. Không xếp hạng tốc độ API đầu cuối của Sentinel từ con số này. |
| [GSMA Scam Signal, nghiên cứu tình huống tại Anh](https://www.gsma.com/solutions-and-impact/industries/connected-fintech/wp-content/uploads/2026/01/Final-GSMA-Scam-Signal-Case-Study-UK.pdf), tuyên bố triển khai | Độ phủ 85% người dùng di động, đối tác nêu cải thiện phát hiện tới 40% tùy tình huống. | Lợi thế có thể đến từ dữ liệu viễn thông. Đây là hai chỉ số khác nhau. Dự án không có quyền tương tự. Tỷ số 3:1 trong báo cáo không đủ để suy ra FPR trên giao dịch hợp lệ. |

Một đối chứng rất gần với Sentinel là [thí điểm của Synectics Solutions cùng Pay.UK](https://www.synectics-solutions.com/resources/case-studies/pay.uk-unlocks-100m-in-preventable-app-scams-losses). Nhà cung cấp nêu hơn 1,7 tỷ dòng giao dịch trong một năm và ba cấu hình lần lượt dùng giao dịch, thêm đặc trưng tài khoản liên tổ chức, rồi thêm dữ liệu khi mở tài khoản của từng đơn vị. Họ công bố hiệu quả phát hiện tăng 68% so với chỉ dùng giao dịch và **dự phóng** tránh hơn 112 triệu GBP/năm. Không có đủ TP, FP, TN, FN để chuyển chỉ số đó thành recall hay FPR chuẩn. Đây là cùng bối cảnh thí điểm Pay.UK với các đối tác, không cộng lợi ích với số của Visa. Điều có thể học là cách tách giá trị từng nguồn dữ liệu và so với chi phí xin quyền sử dụng.

### 3.3 Bốn kết quả nghiên cứu làm thay đổi thiết kế

**Cảnh báo có thể làm mất giao dịch tốt.** [Open Banking, báo cáo sơ bộ, thí nghiệm 1, bảng 1, tr. 5–6](https://www.openbanking.org.uk/wp-content/uploads/2021/04/Preliminary-Analysis-Effective-Warning-20210201.pdf#page=5) phân nhóm ngẫu nhiên trong ứng dụng giả lập. Có 8.606 quan sát trong hồi quy. Mỗi người gặp một yêu cầu giả và hai yêu cầu hợp lệ. Các tỷ lệ dưới đây tính từ hằng số và hệ số đã làm tròn trong cùng bảng.

| Nhánh | Người thực hiện lệnh giả | Tỷ phần lệnh hợp lệ hoàn tất trung bình |
|---|---:|---:|
| Đối chứng | 22% | 57% |
| Đối chứng + nút hành động | 10% | 43% |
| Theo rủi ro | 23% | 65% |
| Theo rủi ro + nút hành động | 4% | 50% |

So với đối chứng, hàng cuối giảm 18 điểm % ở lệnh giả và giảm 7 điểm % ở lệnh hợp lệ. Nếu chỉ so hai hàng cuối để xem tác dụng thêm nút, chênh lệch quan sát là −19 và −15 điểm %. Đây là phép trừ từ bảng, chưa kiểm định riêng tương phản đó. Tần suất lừa đảo giả lập rất cao. Không mang hệ số này sang mô hình tài chính Việt Nam. Thử lại dưới tần suất phơi nhiễm thực tế, đo cả quay lại hoàn tất và mệt mỏi do cảnh báo lặp.

**Tín hiệu mạng lưới cần quyền quan sát.** [BIS và Bank of England, Project Hertha](https://www.bis.org/publications/project-hertha-identifying-financial-crime-patterns-real-time-retail-payment-systems) mô phỏng 1,8 triệu tài khoản và 308 triệu giao dịch. Thông tin từ hệ thống thanh toán giúp tìm thêm 12% tài khoản bất hợp pháp, mức cải thiện 26% khi nhận diện hành vi chưa thấy. Đơn vị là tài khoản và bài toán tội phạm tài chính rộng hơn APP. Tách thí nghiệm một ví nhìn được gì khỏi thí nghiệm thuật toán nào tốt hơn. Không trộn dữ liệu giữa các tổ chức để nâng điểm.

**Đặc trưng đồ thị đơn giản là đối thủ mạnh.** [Graph Feature Preprocessor, bảng 1 và 4, bản tác giả](https://arxiv.org/pdf/2402.08593#page=7) báo cáo F1 lớp thiểu số trên AML HI Small, khoảng 5 triệu giao dịch mô phỏng, tỷ lệ dương 0,102%. LightGBM đạt 21,30%, PNA đạt 56,77%, GFP + LightGBM với lô 128 đạt 62,86%. Trên AML LI Medium, PNA đạt 27,73% so với 24,74% của GFP + LightGBM cùng cấu hình lô. Thứ tự đổi theo dữ liệu. Đây là phát hiện rửa tiền, khác nhãn APP. Đo B3/B3a trước khi dành tài nguyên cho GNN, tính cả thời gian cập nhật đặc trưng.

**Thu thập lời kể đã có tiền lệ trong thanh toán thật.** [CASE trên Google Pay India, bản tác giả v2, tr. 5–6](https://arxiv.org/pdf/2508.19932#page=5) dùng tác tử hội thoại thu thập thông tin và bộ trích xuất cấu trúc. Với 3.000 hội thoại thực được người đánh giá gán nhãn, độ chính xác là 83,8% cho câu hỏi nhị phân và 75,1% cho phân loại thủ đoạn. [Tóm tắt](https://arxiv.org/abs/2508.19932) nêu tăng 21% khối lượng xử lý vi phạm, trong thân bài dùng từ recall. Do khác cách gọi, không dùng 21% làm mức giảm thiệt hại hoặc mức tăng recall mục tiêu. Thử mẫu hỏi có cấu trúc trước, đo chất lượng lời kể và chi phí xác minh. Không đưa hội thoại lên đường xác nhận tiền.

### 3.4 Nguồn dữ liệu thực sự dùng được đến đâu?

| Nguồn | Có thể trả lời | Điều kiện và điểm mù |
|---|---|---|
| Sáu ca nội bộ và thế giới tổng hợp WP03 | Đúng hợp đồng, cách ly khách hàng, tình huống khó, sai lệch thời gian | Chỉ sáu ca host là sẵn có trong phép so sánh này. Tách người viết kịch bản, người viết luật và bộ chấm. Không để nhãn sinh trực tiếp từ luật đang thi. |
| [Bộ APP tổng hợp của FCA](https://www.fca.org.uk/firms/digital-sandbox/authorised-push-payment-synthetic-data) | Mô phỏng khoảng 20.000 người trong hai năm, 15 triệu giao dịch, bốn ngân hàng và hai nhà mạng. Hữu ích để thiết kế chuỗi sự kiện và thử giới hạn quan sát. | Kiểm tra quyền Digital Sandbox trước khi dùng. [Đánh giá của FCA, tr. 17](https://www.fca.org.uk/publication/external-research/app-fraud-dataset-evaluation-report.pdf#page=17) ghi nhận lo ngại về độ sát thực. Không đưa dữ liệu viễn thông mà host không có vào phép so sánh chính. |
| [SynSEPA, tài liệu bộ dữ liệu năm 2026](https://github.com/epiphanytech/SynSEPA) | 1.839.560 giao dịch tổng hợp, 10.000 tài khoản, 7.112 giao dịch APP thuộc bốn kịch bản. Có thể thử chuỗi giao dịch và cụm nhiều lần chuyển của cùng nạn nhân. | Tác giả công bố CC BY 4.0. Cần kiểm tra bản phát hành, ghi công, quyền và hàm băm trước khi dùng. Đặc trưng địa lý của SEPA dễ tạo kết quả khó lặp ở ví nội địa. |
| AML, phishing, nội dung tiếng Việt được phép sử dụng | Đánh giá đặc trưng mạng, OCR, trích trường, nội dung đáng ngờ riêng rẽ | Giữ nhãn tách biệt. Cần tiếng Việt có dấu, không dấu, viết tắt, ảnh cắt mờ, tên gần giống, QR và ca hợp lệ dễ bị hiểu nhầm. |
| Đối tác tương lai | Tỷ lệ APP còn sót, chi phí thật, thời gian xác minh, hành vi chuyển lại | Hiện bị chặn. Ưu tiên bảng tổng hợp ẩn danh theo nhóm trước khi đề xuất xử lý từng bản ghi. Cần người duyệt quyền, mục đích, lưu giữ, thu hồi, nguồn gốc, phiên bản và giấy phép. |

**Thử một luật đơn trên số tổng hợp đã công bố.** Bảng kiểm định SynSEPA ghi tỷ lệ xuyên biên giới là 96,4% ở nhóm APP và 11,1% ở nhóm thường. Nếu chỉ đánh dấu giao dịch xuyên biên giới, lấy hai tỷ lệ làm tròn này nhân lần lượt với 7.112 và 1.832.448, ta được khoảng 6.856 đúng, 203.402 nhầm, 256 bỏ sót và 1.629.046 âm đúng. Recall 96,4% nhưng precision chỉ **3,26%**, F1 khoảng **6,31%**. Đây là phép suy từ thống kê công bố, chưa chạy lại trên từng dòng. Với chuyển nội địa thuần túy, cùng luật không đánh dấu được lệnh nào. Khi đánh giá B2–B5 cần báo kết quả khi bỏ các trường dễ tiết lộ kịch bản sinh dữ liệu.

Đây là rà soát có mục tiêu tới 16/12/2026. Đã tìm theo APP, cảnh báo, SIMO, đồ thị giao dịch, bằng chứng và trợ lý điều tra. Trình tìm bài cục bộ không hỗ trợ xuất JSON theo hướng dẫn, DBLP lỗi đọc phản hồi, OpenReview thiếu thư viện và Semantic Scholar từng giới hạn lượt gọi. Đã tra trực tiếp bài gốc, bảng kết quả và trang cơ quan hoặc đơn vị liên quan. Phạm vi không bao phủ mọi công bố. Không tải dữ liệu về huấn luyện, không có phép thử đối đầu trực tiếp với nhà cung cấp.

## 4. Một triệu lệnh sẽ tạo ra bao nhiêu cảnh báo?

**Giả định để thử sức chịu đựng của sản phẩm.** Cho một triệu ý định chuyển tiền sau khi loại yêu cầu thử lại, có nhãn đầy đủ, tỷ lệ tìm thấy lừa đảo thật (recall) 80%. Gọi số APP thật là F. Tỷ lệ báo nhầm FPR là tỷ lệ lệnh hợp lệ bị mô hình đánh dấu. Khi đó phát hiện đúng TP = 0,8 × F, bỏ sót FN = F − TP, báo nhầm FP = FPR × (1.000.000 − F), tỷ lệ đúng trong các cảnh báo (precision) = TP / (TP + FP). Số đếm bên dưới làm tròn sau khi tính.

| APP thật / triệu | FPR | TP | FN | FP xấp xỉ | Precision |
|---:|---:|---:|---:|---:|---:|
| 30 | 0,1% | 24 | 6 | 1.000 | 2,34% |
| 100 | 1% | 80 | 20 | 9.999 | 0,79% |
| 100 | 0,1% | 80 | 20 | 1.000 | 7,41% |
| 100 | 0,01% | 80 | 20 | 100 | 44,45% |
| 1.000 | 0,1% | 800 | 200 | 999 | 44,47% |
| 1.000 | 0,01% | 800 | 200 | 100 | 88,90% |

- Với 100 APP/triệu và FPR 0,1%, trong khoảng 1.080 cảnh báo có 80 đúng. Đánh dấu tất cả là hợp lệ cũng đạt accuracy 99,99% và bỏ sót toàn bộ 100 vụ. Accuracy tổng không giúp chọn sản phẩm.
- Nếu cần ít nhất một nửa cảnh báo đúng ở mức 100 APP/triệu và recall 80%, FP tối đa là 80. Suy ra FPR ≤ 80 / 999.900 ≈ **0,0080%**. Đó là yêu cầu toán học, chưa chắc có mô hình đạt. Không thể mặc định siết ngưỡng báo nhầm mà vẫn giữ nguyên recall như bảng.
- Phải báo cáo riêng số lần mô hình đánh dấu, số lần hiển thị cảnh báo, số ca chuyển duyệt, số lệnh giữ và từ chối sai. Mỗi bước có mẫu số và mức tổn hại riêng. Đừng chuyển toàn bộ cảnh báo thành HOLD.

### Nút thắt có thể là người trực

Giả sử tải liên tục đúng mức thử của spec là 200 yêu cầu/giây, mỗi yêu cầu ứng với một lệnh mới trong ví dụ này. Khi đó có 720.000 lệnh/giờ. Lấy hàng 100 APP/triệu và FPR 0,1%, hệ thống tạo khoảng **778 cảnh báo/giờ**. Nếu 10% cần duyệt, mỗi ca mất 6 phút và chỉ lên kế hoạch dùng 80% thời gian của người trực, năng lực hữu dụng là 8 ca/người/giờ. Cần ít nhất **10 người đồng thời** cho dòng vào trung bình. Với 4 người chỉ đủ 32 ca/giờ, tồn thêm khoảng 46 ca sau một giờ nếu không có ca rời hàng.

Đây là kiểm tra công suất trung bình, chưa đảm bảo chờ dưới 10 phút. Với 4 người, tỷ lệ chuyển duyệt tối đa theo công suất chỉ khoảng 4,1% cảnh báo. Cần phát lại theo từng phút, mô phỏng ca khó, đổi ca, nghỉ và đột biến theo chiến dịch. Đo p95 thời gian chờ, số quá hạn và hồ sơ cũ nhất theo mức khẩn. Nếu quá tải, chuyển sang tuyến được phê duyệt, thông báo thời hạn hoặc để lệnh hết hạn an toàn. Không tự duyệt để làm đẹp hàng đợi. Tải 200 yêu cầu/giây là tải thử, không dùng để suy doanh số tháng ở mục 6.

## 5. Thiết kế benchmark để quyết định

Đây là **đề xuất điền kế hoạch trước thí nghiệm**, chưa phải kết quả. Dùng [bảy giả thuyết](docs/research-hypotheses.md), [quy tắc benchmark](docs/benchmark-spec.md) và [SPEC §15–17, A6](SPEC.md). Đăng ký trước hai câu hỏi chính, các so sánh còn lại giải thích nguyên nhân hoặc kiểm tra an toàn.

**Câu hỏi phát hiện.** So với mô hình giao dịch tốt nhất đủ điều kiện, thêm bằng chứng hợp lệ có tăng recall APP trên *toàn bộ lệnh đủ điều kiện* ở cùng ngân sách báo nhầm và năng lực duyệt không? Giả thuyết bất lợi là tăng không quá 3 điểm %. Báo riêng trên người có bằng chứng nhưng không dùng nhóm này thay toàn bộ.

**Câu hỏi sản phẩm.** So với luồng có bước xác minh đơn giản, ngữ cảnh có giảm tỷ lệ thực hiện lệnh lừa đảo mà vẫn giữ tỷ lệ hoàn tất hợp lệ trong biên cho phép không? Khi có đủ quyền và điều kiện, chỉ số kinh doanh cuối cùng là **chênh lệch tổn thất APP đã xác minh sau thu hồi trên một triệu lệnh đủ điều kiện**, cùng cửa sổ quan sát, và lợi ích ròng theo bên chịu chi phí.

### 5.1 Đối chứng và thứ tự chạy

| Lớp đánh giá và ID | So sánh công bằng | Kết quả tối thiểu phải giao |
|---|---|---|
| L1 · E16, E18 | Đúng/sai người, ảnh cũ, tên gần giống, chứng cứ bị rút, nhãn muộn, nguồn mâu thuẫn. So với bỏ qua xác minh chỉ ở môi trường tách biệt. | Bảng ghép nhầm/tách nhầm, tỷ lệ bằng chứng gắn đúng và độ phủ trước hạn, sai trường quan trọng, độ trễ sửa sai, số quyết định cũ còn hiệu lực sai. |
| L2 · E01, E02, E03, E07, E08, E09 | B0 quy tắc + tín hiệu người nhận + xử lý thiếu dữ liệu, B1 hồi quy logistic, B2 LightGBM hành vi. Chạy trước và sau hiệu chỉnh xác suất. Tách người nhận mới và chiến dịch chưa thấy. | TP/FP/TN/FN, AP tính theo tổng precision có trọng số là mức tăng recall tại từng ngưỡng, recall tại FPR đã khóa, precision trong K ca duyệt, recall theo tiền, Brier và sai số hiệu chỉnh ECE theo nhóm. ROC-AUC là chỉ số phụ. |
| L2 · E04, E05, E10, E13, E14 | B3 thêm tổng hợp đồ thị theo thời gian, B3a thêm đặc trưng đồ thị cập nhật liên tục, B4 GraphSAGE, B4a lưu sẵn biểu diễn, B4b FraudGT có điều kiện. So cùng thông tin quá khứ và ngân sách tinh chỉnh. | Tách lợi ích do nhìn thấy thêm dữ liệu với lợi ích do thuật toán. Ghi chi phí cập nhật, bộ nhớ, độ cũ, p99, kết quả trên tài khoản mới, người nhận đông khách hợp lệ và khi đồ thị hỏng. |
| L3 · E06 | B5 so với mô hình giao dịch tốt nhất. M0 giao dịch, M1 văn bản, M2 OCR, M3 QR/đường dẫn, M4 kết hợp đã xác minh, M5 âm thanh khi đủ quyền. Bỏ lần lượt từng nguồn trên cùng lệnh. | Đo sai ký tự, đúng tuyệt đối tài khoản/số tiền, độ chính xác gắn lệnh, macro-F1 nội dung, tỷ lệ có mặt trước quyết định. Báo mức tăng trên toàn bộ lệnh đủ điều kiện và nhóm tương ứng. Không tự mở liên kết. |
| L4 · E11, E15 | AG0 người thật, AG1 truy vấn và mẫu cố định, AG2 tác tử đơn, AG3 tác tử đơn mạnh có truy xuất và kiểm chứng, AG4–6 chuyên gia song song/điều phối/phản chứng, AG7 chọn tuyến. Cùng hồ sơ, quyền, thời hạn, công cụ và chi phí. | Thời gian toàn ca, kết luận đúng, nguồn ủng hộ và phản chứng bị bỏ sót, cáo buộc sai, sửa bởi người duyệt, tỷ lệ thành công lần đầu và mọi lần lặp, chi phí/ca đúng. |
| L5 · E17, E18 | P0 chính sách hiện tại hoặc bản mô phỏng, P1 chỉ điểm số trong phát lại, P2 ngữ cảnh và bất định, P3 thêm năng lực duyệt. Cùng lệnh và hành vi giả định. | Số sai từng hành động WARN, STEP_UP, HOLD, DENY trên lệnh hợp lệ. Báo lệnh xấu đã ghi sổ, hết hạn, chuyển lại, bỏ dở, tồn đọng, số tiền và chênh lệch âm. |
| L6 · E19, E21 | Can thiệp khi timeout, phản hồi mất, sự kiện trễ, lỗi lưu trữ, phục hồi, nhiều yêu cầu đồng thời, tải hỗn hợp. | Phân phối độ trễ đầy đủ, số lỗi và thử lại, tính đúng sổ cái, đối soát, an toàn dữ liệu, tài nguyên và thời gian phục hồi. Xem mục 7. |
| L7 · E12, E20 | Ba nhánh A/B/C ở mục 1, gồm cả nhiệm vụ hợp lệ, tình huống giả mạo, khiếu nại và báo sự cố sau chuyển. | Hành động đúng, hoàn tất hợp lệ, thời gian, nhầm trạng thái tiền, tần suất chuyển lại và khả năng tự tìm hỗ trợ. Tách người thật với kịch bản tự động. |

### 5.2 Giữ cho kết quả đáng tin

1. **Khóa dữ liệu theo thời gian.** Đơn vị chính là một ý định duy nhất. Liên kết thử lại, tách số vụ, người gửi và lệnh. Chỉ dùng thông tin đã xảy ra **và đã biết** tại lúc chấm. Không để cạnh đồ thị tạo sau đó, báo cáo tương lai, trạng thái hủy và nhãn lọt vào đặc trưng. Mô phỏng ví đơn lẻ trước. So với tín hiệu mạng có phép ở nhánh riêng.
2. **Chia tập trước khi chạy.** Huấn luyện trên quá khứ, chọn cấu hình và ngưỡng ở giai đoạn tiếp theo, mở tập cuối mới hơn đúng một lần. Dành riêng nhóm chiến dịch, mẫu tin và gia đình kịch bản chưa thấy. Chặn bản sao gần giống, tách mã nội bộ mang nhãn. Mọi phép học, kể cả hiệu chỉnh, chỉ dùng dữ liệu được phép ở giai đoạn đó. Duy trì thử nghiệm thiếu nguồn, sai nguồn và dịch chuyển theo thời gian.
3. **Định nghĩa nhãn.** Tách APP, chiếm quyền tài khoản, chuyển nhầm, tranh chấp, rửa tiền và chưa rõ. Đề xuất kiểm tra độ chín ở 30/60/90 ngày trên dữ liệu phát triển, chốt một mốc chính với host trước khi mở tập cuối. Lấy mẫu kiểm tra độc lập cả nhánh được cho qua và bị chặn, ghi xác suất chọn để tính trọng số. Nhóm không có cơ hội được xác minh phải công bố là chưa suy rộng được. Không gán âm cho im lặng.
4. **Chấm mù và theo cặp.** Hai người độc lập chấm ca trọng yếu/mơ hồ, bất đồng đưa người thứ ba hoặc giữ chưa rõ. Báo tỷ lệ đồng thuận, kappa (spec gợi ý ≥0,70) và cơ cấu lớp. Mỗi cặp dùng cùng tập lệnh, phần cứng, tải, thời hạn, số lượt tinh chỉnh và quy tắc tính chi phí. Ít nhất 5 seed với phương pháp ngẫu nhiên. Không đếm 5 lần lặp cùng ca như 5 khách hàng.
5. **Khóa trước số đo.** Đề xuất FPR mục tiêu chính 0,1% trên tập chọn ngưỡng, thêm 0,01% và 1% để biết độ nhạy. Khi đối tác có ngân sách thấp hơn, chốt lại trước thử. Báo FPR thực hiện trên tập cuối, không chỉnh ngưỡng hậu kiểm. K lấy từ số ca xử lý được trong một ca trực. Tính khoảng tin cậy (KTC) theo cặp, lấy mẫu lại theo cụm chiến dịch/khách phù hợp, kiểm soát nhiều so sánh bằng thứ tự kiểm định cố định hoặc Holm.
6. **Giữ cả kết quả xấu.** Khóa [manifest](contracts/benchmark/manifest.schema.json), mã phiên bản, hàm băm dữ liệu và phân tập, thời hạn nhãn, máy, tải, giá và người duyệt độc lập. Theo [lược đồ kết quả](contracts/benchmark/results.schema.json), số hoàn tất + lỗi + một phần + hết giờ phải bằng số đủ điều kiện, các nhóm loại trừ nhau. Báo không xác định khi mẫu số bằng 0. Không tính lỗi kỹ thuật thành dự đoán âm. Báo độ phủ, kết quả đầu cuối sau phương án dự phòng và phân tích biên tốt/xấu cho nhãn thiếu.

### 5.3 Một triệu lệnh có đủ mẫu?

Các phép tính sau để **lập ngân sách mẫu**, chưa phải cam kết đủ lực thống kê. Giả định độc lập, chưa tính tương quan, thiếu nhãn và điều chỉnh nhiều phép thử.

| Câu hỏi | Tính nhanh | Ý nghĩa |
|---|---|---|
| Recall 80% có đủ chính xác? | Nếu có 100 ca dương, sai số chuẩn xấp xỉ √(0,8 × 0,2 / 100) = 4 điểm %. Nửa độ rộng KTC 95% xấp xỉ 7,84 điểm %. | Một triệu lệnh ở 100 APP/triệu không đủ để khẳng định mức tăng nhỏ chỉ bằng một tỷ lệ. Cần so sánh theo cặp. |
| Muốn chứng minh tăng **hơn 3 điểm %** khi dự kiến tăng 5 điểm %? | Ví dụ 10% ca dương được hai mô hình phân loại khác nhau. Phương sai chênh lệch ghép cặp xấp xỉ 0,10 − 0,05². Với KTC hai phía 95% và lực 80%, n ≈ (1,96 + 0,842)² × (0,10 − 0,05²) / (0,05 − 0,03)², làm tròn lên **1.914 ca dương**. | Ở 100 ca/triệu cần khoảng **19,14 triệu lệnh** có nhãn theo kỳ vọng. Nếu bất đồng 20%, cần khoảng 3.877 ca dương. Chốt cỡ mẫu bằng mô phỏng ghép cặp theo cụm trên tập phát triển. |
| Không thấy giữ nhầm lần nào thì biết gì? | Với 0 lỗi trên n lệnh hợp lệ độc lập, cận trên một phía 95% bằng 1 − 0,05^(1/n). Muốn cận này dưới 1/100.000 cần ít nhất **299.572 lệnh hợp lệ**. | Sáu kịch bản đúng không thể xác nhận độ an toàn ở quy mô lớn. Giữ riêng kiểm tra bất biến bắt buộc. |
| Cảnh báo làm tỷ lệ trả tiền giả giảm từ 20% còn 15%? | Hai nhóm độc lập, mức ý nghĩa hai phía 5%, lực 80%, công thức hai tỷ lệ cho khoảng **906 người/nhánh**. | Đây là giả định cho một so sánh hành vi mô phỏng. Tăng mẫu nếu thêm nhánh, rút lui hoặc phân tầng. |
| Muốn bảo vệ hoàn tất hợp lệ ở mức 95%, biên giảm tối đa 1 điểm %? | Hai nhánh kỳ vọng bằng nhau, một phía 5%, lực 80%. n ≈ 2 × (1,645 + 0,842)² × 0,95 × 0,05 / 0,01² ≈ **5.876 người/nhánh**. | Tiêu chí bảo vệ người dùng có thể quyết định chi phí nghiên cứu. Mẫu thăm dò 20–30 người chỉ phát hiện vướng mắc. |

Công thức hai tỷ lệ ở hàng thứ tư dùng bình phương của tổng 1,96 × √(2p̄(1−p̄)) và 0,842 × √(p₁(1−p₁)+p₂(1−p₂)), chia cho (p₁−p₂)², với p̄ là trung bình hai tỷ lệ. Các hệ số chuẩn đã được làm tròn trước khi tính. Mỗi người đóng góp một kết quả chính trong phép tính. Khi lặp nhiệm vụ phải tính lại theo người. Cỡ mẫu cho **tổn thất bằng tiền** cần phân phối giá trị và mức tập trung thiệt hại thật. Không thay bằng cỡ mẫu cho recall.

### 5.4 Quyết định chọn phiên bản

- **Mô hình.** Theo hướng §16.5, đăng ký trước một đường thắng. Đề xuất cận dưới KTC 95% cho mức tăng recall vượt 3 điểm % ở cùng ngân sách, hoặc chứng minh không kém hơn với biên 1 điểm % và giảm ít nhất 20% chi phí hay độ trễ đã chọn. Không lựa phương án thắng sau khi thấy tập cuối. Báo riêng nhóm có phản ứng xấu, hiệu chỉnh, độ phủ, giữ và từ chối nhầm.
- **Người dùng.** Phân nhóm ngẫu nhiên theo người, cân bằng thứ tự tình huống, dùng tiền mô phỏng và đồng ý có thể rút lại. Đề xuất yêu cầu ít lệnh giả hoàn tất hơn có KTC hỗ trợ và cận dưới một phía 95% của chênh lệch hoàn tất hợp lệ trên −1 điểm %. Kiểm tra cả ngày đầu và khi lặp lại. Biên này là đề xuất của bản rà soát, cần host duyệt.
- **Điều tra.** Đo từ mở hồ sơ tới lúc kết luận đã kiểm chứng, gồm đọc, đối chiếu, sửa và duyệt. Theo §16.4a, đặt mốc giảm ≥20% trung vị thời gian toàn ca và biên không kém hơn 2 điểm % về kết luận đúng, có KTC hỗ trợ. Mục tiêu ≥95% nhận định kiểm tra được có nguồn, không có nhận định nguy hiểm thiếu căn cứ hoặc lỗi quyền trong bộ thử. Thiếu điều tra viên thật thì ghi `PROXY_ONLY`. Nhiều tác tử vẫn là nhánh phải thử theo spec, chỉ chọn mặc định nếu thắng AG3.
- **Kết quả không rõ.** Thiếu lực thống kê ghi `INCONCLUSIVE`, thiếu quyền hoặc dữ liệu ghi `BLOCKED`. Cả hai đều không cho phép nâng phiên bản. Nếu ngữ cảnh không tăng giá trị, giữ kiểm tra tự nguyện ở mức tư vấn khi hữu ích, ngừng dùng nó cho điểm chuyển tiền. Nếu chỉ thay giao diện đã đủ, chọn B.

## 6. Ai hưởng lợi và ai trả tiền?

### 6.1 Đo đúng tác động

Ở bước phát lại theo [§16.4](SPEC.md#L921), dùng cùng quần thể, cùng thời hạn H và một lần đếm cho mỗi ý định APP đã xác minh. Với từng lệnh, lấy số tiền nhân với **chỉ báo đã ghi sổ ở đối chứng trừ chỉ báo đã ghi sổ ở ứng viên**. Cộng cả số âm. Ví dụ đối chứng để lọt 10 triệu, ứng viên ngăn được lệnh đó nhưng làm lọt thêm lệnh 6 triệu mà đối chứng đã dừng. Chênh lệch ghi sổ mô phỏng là 4 triệu. Nếu còn HOLD chưa phân giải, tách riêng và báo khoảng kết quả, không tính là ngăn thành công.

Trong thử nghiệm thật không quan sát được cả hai kết quả của cùng một người. Chỉ khi đã được phê duyệt mới cân nhắc thử ngẫu nhiên **phần bảo vệ bổ sung**, luôn giữ kiểm soát bắt buộc. Gán theo khách hoặc cụm để tránh nhiễm giữa nhánh. Phân tích theo nhánh đã gán, kể cả người không bấm xem. Tính chênh lệch tổn thất ròng bình quân trên mọi lệnh đủ điều kiện, chuẩn hóa trên một triệu lệnh và trên một triệu đồng chuyển. Báo riêng giá trị bị lừa, phần thu hồi, bồi hoàn và bên thực chịu cuối cùng. Bồi hoàn giữa tổ chức và khách không tự làm giảm tổng thiệt hại chung.

Theo dõi chuyển lại cho cùng người nhận, đổi người nhận và chuyển sang kênh khác trong giới hạn được phép. Nếu thiếu tầm nhìn ngoài ví, ghi phần không quan sát được và phân tích độ nhạy. Shadow chỉ cho biết hệ thống **sẽ đề xuất** gì. Tỷ lệ hủy sau cảnh báo đơn lẻ không cho biết bao nhiêu người sẽ mất tiền nếu không cảnh báo.

### 6.2 Ví dụ kinh tế trên một triệu lệnh mỗi tháng

**Toàn bộ số dưới đây là giả định để tìm điểm hòa vốn, tính bằng triệu đồng.** Không dùng tỷ lệ trách nhiệm của nước khác, giá đối tác hoặc ước tính doanh thu. Đây là bài tính riêng cho phần bổ sung ngữ cảnh. Tải, tỷ lệ APP và recall khác mục 4.

Gọi F là số APP thật trong một triệu lệnh, giả sử chính sách hiện tại phát hiện 50%. Trong số bị bỏ sót, c là phần có bằng chứng dùng được trước hạn, r là phần tiếp tục phát hiện được nhờ bằng chứng. Khi đó số phát hiện thêm D = F × 0,5 × c × r. Giả sử không làm mất ca đã phát hiện trước đó. Trong kiểm thử thật phải trừ cả số ca bị mất.

Gọi a là xác suất **dừng thêm do can thiệp** trên nhóm D, d là tỷ lệ chuyển lại thành công sau khi dừng, L là tổn thất ròng trung bình mỗi ca nếu chuyển, s là phần tổ chức phải gánh. Lợi ích chung V = D × a × (1 − d) × L. Lợi ích ròng bên mua = s × V + tiền công thực tiết kiệm − tổng chi phí tăng thêm. Tạm đặt tiết kiệm công bằng 0 và giữ chi phí cố định ở 13,6 triệu để tách ảnh hưởng của các giả định.

| Giả định đầu vào | Thấp | Cơ sở | Cao |
|---|---:|---:|---:|
| F · Lệnh APP thật | 100 | 500 | 1.000 |
| c · Độ phủ trong số bị bỏ sót | 5% | 10% | 20% |
| r · Tìm được khi có ngữ cảnh | 40% | 60% | 60% |
| a · Dừng thêm nhờ can thiệp | 25% | 50% | 60% |
| d · Chuyển lại sau khi dừng | 20% | 20% | 10% |
| L · Triệu đồng thiệt hại mỗi ca | 3 | 5 | 8 |
| s · Tỷ phần tổ chức gánh | 10% | 20% | 30% |

| Kịch bản | D · Phát hiện thêm | V · Giảm thiệt hại chung | Phần tổ chức tránh được | Ròng bên mua |
|---|---:|---:|---:|---:|
| Thấp | 1 | 0,60 | 0,06 | −13,54 |
| Cơ sở | 15 | 30,00 | 6,00 | −7,60 |
| Cao | 60 | 259,20 | 77,76 | +64,16 |

**Đọc hàng cơ sở.** Trong 500 ca, host tìm 250. Trong 250 ca sót, 25 ca có ngữ cảnh đúng lúc, mô hình tìm thêm 15 ca. Recall toàn bộ tăng từ 50% lên 53%. Sau thay đổi hành vi và chuyển lại, chỉ còn kỳ vọng 6 ca tránh tổn thất. Với 5 triệu đồng/ca, tổng là 30 triệu. Tổ chức tiết kiệm 6 triệu, khách hàng tránh phần còn lại là 24 triệu nếu phân bổ thiệt hại đúng như giả định. Không cộng thêm 30 triệu lần nữa. Mức tăng đúng 3 điểm % ở đây còn chưa chứng minh được cận dưới vượt 3 điểm % ở mục 5.

| Cấu phần tăng thêm, một tháng | Cách tính minh họa | Triệu đồng |
|---|---|---:|
| Xử lý, lưu trữ, truyền, mô hình và thử lại | 3 đồng/lệnh × 1.000.000 | 3,0 |
| Tích hợp phân bổ và bảo trì | 36 triệu / 12 tháng + 1 triệu/tháng | 4,0 |
| Duyệt bổ sung | 300 ca × 6 phút × 150.000 đồng/giờ / 60 | 4,5 |
| Hỗ trợ | 100 yêu cầu × 6 phút × 120.000 đồng/giờ / 60 | 1,2 |
| Ma sát hợp lệ chưa tính trong hỗ trợ | 90 lệnh mất × 10.000 đồng đóng góp ròng | 0,9 |
| **Tổng** | **13.600 đồng/1.000 lệnh** | **13,6** |

Chi phí trực tiếp duyệt là 15.000 đồng/ca. Nếu phân bổ cả 13,6 triệu cho 300 ca thì 45.333 đồng/ca. Nếu chỉ 240 ca được kết luận đúng theo người chấm độc lập, cùng tử số là 56.667 đồng/ca đúng. Đây là ba cách nhìn có mẫu số khác nhau, không cộng chúng. 300 ca duyệt gồm cả nghi vấn sai, không đồng nhất với 15 APP phát hiện thêm. Khi lập dự toán thật phải tính cả nhân sự trực, kiểm định, dự phòng, sự cố, kiểm toán, mua dữ liệu, phí nhà cung cấp và phần chi chưa phân bổ theo [bảng giá dự kiến](contracts/benchmark/cost.csv).

**Điều kiện đổi quyết định, giữ các biến khác như hàng cơ sở.**

- Nếu chưa có tiền công tiết kiệm, bên mua cần gánh **xấp xỉ 45,33%** thiệt hại để hòa vốn (13,6 / 30, làm tròn). Ở mức gánh 20%, chi phí tăng thêm tối đa là **6 đồng/lệnh**. Khi các chi phí ngoài phí bán đã vượt trần này, chưa có dư địa tính thêm phí phần mềm.
- Mỗi ca phát hiện thêm tạo 0,5 × 0,8 × 5 × 0,2 = 0,4 triệu đồng kỳ vọng cho bên mua. Cần **34 ca phát hiện thêm để hòa vốn**, tương ứng độ phủ bằng chứng 34 / (250 × 0,6) ≈ **22,67%** trong số còn sót. Nếu độ phủ chỉ 5%, kể cả tìm đúng mọi ca có bằng chứng cũng chỉ tăng tối đa 2,5 điểm % recall toàn bộ. Khi đó nên đổi cách thu thập hoặc hạ ưu tiên nhánh này, không chỉnh ngưỡng nghiệm thu sau thử.
- Giữ nguyên lợi ích 6 triệu, giảm một nửa chi phí xử lý tiết kiệm 1,5 triệu vẫn còn âm 6,1 triệu. Nếu số ca duyệt tăng gấp đôi, chi phí thêm 4,5 triệu và lỗ thành 12,1 triệu. Nếu bù toàn bộ khoảng thiếu 7,6 triệu bằng tiết kiệm nhân công ở 150.000 đồng/giờ, cần giải phóng khoảng **50,7 giờ/tháng** có giá trị sử dụng thực, ngoài phần công đã tính.
- Nếu một vài vụ lớn chi phối kết quả, báo tổng nguyên bản, kết quả bỏ từng vụ lớn để kiểm tra độ nhạy và KTC theo cụm. Đừng dùng một ca giá trị cao để cam kết doanh thu. Khi độ phủ tăng, chi phí xử lý và duyệt cũng có thể tăng. Cần thay bảng chi phí cố định bằng đường chi phí theo tải trước khi báo giá.

## 7. Từ PoC đến vận hành thật

### 7.1 Kiến trúc nào giúp giảm rủi ro triển khai?

Theo [sơ đồ kiến trúc](docs/architecture/README.md), [quyết định kỹ thuật](docs/adr/README.md) và [mô hình đe dọa](docs/threat-model.md), nên vận hành ba luồng có ngân sách riêng. Bảng dưới mô tả đích cần xây sau Gate A.

| Luồng | Việc được làm | Khi thiếu dữ liệu hoặc có lỗi |
|---|---|---|
| Trước ghi sổ | Host gửi yêu cầu theo phạm vi đã cấp. Risk đọc ảnh chụp dữ liệu có phiên bản, trả tư vấn và độ tin cậy. Core trong sandbox kiểm tra chính sách, quyền và các điều kiện còn hiệu lực rồi mới ghi sổ. | Không đợi OCR, truy vấn đồ thị sâu hoặc LLM. Chỉ dùng phương án dự phòng đã duyệt khi đủ căn cứ. Nếu không đủ, cho thử lại hoặc trả không khả dụng. Timeout không cấp quyền thanh toán. |
| Điều tra bất đồng bộ | Tạo hồ sơ, gom các ca liên quan có thể tách lại, hiển thị dòng thời gian, nguồn và phản chứng. Tác tử chỉ đề xuất. Người có thẩm quyền xem từng lệnh và quyết định trong phạm vi được cấp. | Một nguồn lỗi thì đánh dấu thiếu, không tự hoàn thành. Chuyên viên vẫn làm thủ công. Không chặn thanh toán hoặc kéo dài thời hạn chờ vì tác tử chậm. |
| Học và quản trị | Nhật ký quyết định bất biến, sự kiện, nhãn đã chín, tái đánh giá, đăng ký phiên bản, phê duyệt độc lập và theo dõi sau thay đổi. | Khi thu hồi mô hình hoặc nguồn, vô hiệu quyền ghi sổ từ các quyết định liên quan còn chờ và giữ nguyên lịch sử đã ghi sổ. Quay lại bản tương thích đã duyệt với phiên kích hoạt mới. Không dùng thông tin đã sửa như thể đã biết từ đầu. |

**Ranh giới tích hợp.** Chốt trong văn bản với từng host bên nào sở hữu lệnh và sổ cái, thời điểm quyết định cuối, cách tra lại trạng thái, cách xử lý phản hồi trùng và ai trực khi mất kết nối. Trong sandbox Core sở hữu sổ. Bên ngoài, host giữ quyền thanh toán và phải duyệt chính sách dự phòng. Một `ALLOW` của Sentinel chỉ là tư vấn. Từ chối vì lý do nghiệp vụ, thiếu bằng chứng và dịch vụ không khả dụng phải có trạng thái khác nhau.

**Hạn mức tác tử theo §15.4.** Cấu hình thử ban đầu cho tuyến xác định, một tác tử và nhiều tác tử lần lượt là 5/30/60 giây mỗi việc chưa tính chờ, 4/8/16 lượt công cụ, 0/4/8 lần gọi LLM và 0/12.000/24.000 token tổng. Không nhân ngân sách theo số tác tử. So sánh kiến trúc phải khóa thêm cấu hình cùng ngân sách. Không biết đơn giá hoặc chưa đặt trần phí thì tắt tuyến LLM. Đo cả thời gian chờ và mọi lần thử lại.

### 7.2 Các mốc kỹ thuật phải đo trên cùng bản chạy

Dưới đây là **mục tiêu sandbox** trích [SPEC §16.6–17](SPEC.md#L941) và [bản đồ 22 yêu cầu phi chức năng](docs/runbooks/slo-map.yaml). Chưa có số đo dịch vụ người dùng thật. p95 là mốc mà 95% quan sát không vượt quá, tương tự cho p99.

| Hạng mục | Mục tiêu hoặc phép thử | Dấu hiệu phải xử lý |
|---|---|---|
| NFR-01, 07, 11 | Risk HTTP gồm chờ, p95 ≤100 ms, p99 ≤250 ms, hạn cứng 250 ms. 200 yêu cầu/giây cùng 1.000 sự kiện/giây trong ≥15 phút sau làm nóng. Dữ liệu nền 1 triệu lệnh, 50.000 tài khoản. | 15 phút đúng tải cho 180.000 yêu cầu và 900.000 sự kiện. Nếu cả 180.000 đều hợp lệ, mức ≥99,9% cho phép tối đa 180 yêu cầu ngoài chuẩn. Không loại timeout khỏi mẫu số. 15 phút không bảo chứng SLA tháng. |
| NFR-09, 16 | Tạo và đánh giá p95 ≤400 ms, ghi sổ ≤300 ms, loại thời gian người dùng. Độ trễ sự kiện p95 ≤5 giây, sửa bản chiếu p95 ≤60 giây. | Đo toàn luồng bằng cùng mã truy vết, không cộng cơ học các p95. Thu hồi quan trọng đã biết phải có hiệu lực ngay lúc ghi sổ, không chờ bản chiếu cập nhật. |
| NFR-02, 03, 08, 19 | Kiểm tra đồng thời 32 yêu cầu trên cùng lệnh, hủy/duyệt/hết hạn cùng lúc, phát lại sau mất phản hồi, liên kết nhầm và khôi phục. | Không chấp nhận ghi trùng, sai quyền, lệch nợ/có, âm số dư, dùng bằng chứng bị rút hoặc sai lệch tài chính không giải thích được sau đối soát. Một lỗi đã đủ để dừng. |
| NFR-10, 21 | Sự cố tiến trình, phục hồi ≤60 giây và không mất ghi sổ đã cam kết khi DB bền vững khởi động lại. Mất toàn bộ kho mô phỏng, mất dữ liệu tối đa 15 phút, phục hồi ≤30 phút. Chỉ tiêu xóa trực tuyến đủ điều kiện ≤24 giờ. | Đo tới khi số dư, quyền và đối soát đúng. Áp nhật ký xóa trước khi cho đọc lại bản sao. [Quy tắc lưu giữ](contracts/privacy/retention.json) đặt 7 ngày cho bản sao sandbox. Không coi đã xóa trực tuyến là đã hết bản sao. |
| NFR-12, 18 | Mục tiêu ≥90% hoàn tất tác vụ có đồng ý. Kiểm tra bàn phím, trình đọc màn hình, giao diện không chỉ dùng màu. Mốc minh họa duyệt trong 10 phút, HOLD tối đa 30 phút, quyết định thường 120 giây. | Chưa đo với người dùng thì không tuyên bố đạt. Theo dõi hoàn tất lệnh tốt, thời gian phân vị cao, bỏ cuộc và khiếu nại theo nhóm. Thời hạn ví thật do đối tác quyết định trong phạm vi pháp luật. |
| NFR-04–06, 13–15, 17, 20, 22 | Theo dõi báo nhầm, xác suất, nguồn cho giải thích, quyền, giá, dữ liệu mới, lỗi tác tử, tương thích phiên bản và truy vết. | Lỗi nghiêm trọng về quyền, tiền hoặc dữ liệu chặn phát hành độc lập với số trung bình. Mỗi chỉ số có người chịu trách nhiệm, cảnh báo, ngưỡng và cách phục hồi. |

Muốn so tốc độ có ý nghĩa phải công bố CPU, số lõi, RAM, GPU nếu dùng, ổ đĩa, mạng, phiên bản phần mềm, dữ liệu, kích thước yêu cầu, số kết nối và giới hạn đồng thời. Chạy tách bộ nhớ đệm nguội, đã làm nóng, người nhận có nhiều liên kết, tải hỗn hợp xử lý ảnh và điều tra, lỗi từng phụ thuộc và phục hồi. Lưu p50/p95/p99, biểu đồ phân bố, lỗi, timeout, tài nguyên, thông lượng thực, số quyết định suy giảm và số thanh toán hoàn tất. Một phản hồi suy giảm đúng hạn có thể đạt chỉ số khả dụng nhưng vẫn là trải nghiệm kém. Đặt thêm cảnh báo cho tỷ lệ suy giảm để tránh hệ thống luôn chạy dự phòng mà bảng vận hành vẫn xanh.

### 7.3 Những sự cố phải diễn tập trước khi mở rộng

| Tình huống | Cách xử lý và chứng cứ phải giữ | Chủ trì |
|---|---|---|
| Mất phản hồi sau ghi sổ | Cùng khóa và nội dung trả lại kết quả sau khi kiểm tra quyền. Nếu chưa rõ, tra cứu theo tham chiếu, đối soát trước khi cho gửi tiếp. Đối chiếu đúng một bút toán cân bằng. | Core, tài chính |
| Bằng chứng bị rút sau khi đã duyệt | Thay đổi phiên bản lệnh, vô hiệu quyết định và giấy duyệt cũ trong cùng giao dịch. Giữ hạn HOLD gốc. Ghi danh sách hồ sơ và bản tổng hợp phải sửa. | Core, dữ liệu |
| Tín hiệu người nhận sai ở tài khoản bán hàng lớn | Tách liên kết sai, rà lại từng lệnh ảnh hưởng, dừng lan truyền nhãn, có kênh khiếu nại và phản hồi cho người bị ảnh hưởng. | Vận hành rủi ro |
| Risk chậm, đồ thị cũ, nguồn đối chiếu không có | Thử từng trường hợp thiếu nguồn, dùng phương án đã duyệt hoặc yêu cầu thử lại. Nếu cần lưu kết quả thử lại mà không lưu được, trả 503 và tra trạng thái. Không quy lỗi cho khách. | Risk, SRE |
| Số cảnh báo tăng đột biến sau đổi chính sách | So với phiên bản cũ trên cùng lưu lượng, tạm ngưng tăng tỷ lệ triển khai, quay về phiên bản đã duyệt. Tái đánh giá lệnh đang chờ, ghi ai quyết định và khi nào phục hồi. | Chủ chính sách, người phê duyệt độc lập |
| Chuyên viên đổi ca, tác tử mất quyền hoặc không phản hồi | Kiểm tra lại quyền trước khi đọc và công bố. Dừng công việc không còn quyền. Hiển thị phần thiếu, giữ đường thủ công và việc chuyển cấp. | Điều tra, hỗ trợ |
| Phục hồi từ bản sao cũ | Chặn phục vụ tới khi nhật ký thu hồi, yêu cầu xóa, đối soát số tiền, trạng thái chưa rõ và phân quyền đều khớp. Báo thời gian thực và bản ghi chưa phục hồi được. | SRE, dữ liệu, tài chính |

### 7.4 Điều kiện riêng khi triển khai tại Việt Nam

Đây là danh sách vấn đề để pháp chế và đơn vị triển khai xác nhận theo văn bản có hiệu lực tại ngày đưa vào sử dụng. Chưa có kết luận tuân thủ cho Sentinel. Điểm cần bổ sung cho [SPEC A7](SPEC.md#L1947) là phải xem **cả chức năng hỗ trợ ra quyết định**, dù host là nơi ghi sổ.

- **Dữ liệu cá nhân.** [Luật 91/2025/QH15](https://vanban.chinhphu.vn/?docid=214590&pageid=27160) và [Nghị định 356/2025/NĐ-CP](https://chinhphu.vn/?docid=216387&pageid=27160) có hiệu lực từ 01/01/2026. Lập bản đồ từng trường, mục đích, vai trò xử lý, căn cứ, thời hạn, quyền của chủ thể, chuyển dữ liệu ra nước ngoài và hồ sơ đánh giá cần thiết. Một người gửi ảnh hội thoại có thể làm lộ thông tin người thứ ba. Che phần không cần, tách mục đích hỗ trợ với huấn luyện, kiểm tra xóa cả ở kho tìm kiếm, bộ nhớ đệm và nhà cung cấp. Mặc định không gửi dữ liệu thô ra ngoài.
- **Phân loại AI.** Đối chiếu [Luật 134/2025/QH15](https://vanban.chinhphu.vn/?docid=216334&pageid=27160&typegroupid=3), [Nghị định 142/2026/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=218029&pageid=27160&typegroupid=4) và [Quyết định 33/2026/QĐ-TTg](https://vanban.chinhphu.vn/?docid=218658&pageid=27160). Lập phân loại riêng cho tư vấn, ra quyết định tự động và công cụ điều tra. Xem điều kiện cụ thể của danh mục và mức can thiệp của con người, không tự suy ra mọi công cụ chống gian lận đều cùng hạng.
- **AI ngành ngân hàng.** [Thông tư 53/2026/TT-NHNN](https://vanban.chinhphu.vn/?docid=219813&pageid=27160) có hiệu lực chung từ 15/11/2026. [Bản ký](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/53-nhnn.signed.pdf) và [bản tra cứu điều khoản](https://thuvienphapluat.vn/van-ban/Tien-te-Ngan-hang/Thong-tu-53-2026-TT-NHNN-quan-ly-rui-ro-ung-dung-he-thong-tri-tue-nhan-tao-trong-nganh-Ngan-hang-728160.aspx?anchor=dieu_2) cần được đọc theo vai trò thực tế. Điều 1 bao quát cả hỗ trợ quyết định trong nghiệp vụ phục vụ khách hàng, gồm trung gian thanh toán. Theo Điều 4–5 cần đối chiếu phân loại, điều kiện tự động hóa và khả năng can thiệp của người. Nếu thuộc nhóm ra quyết định, kiểm tra Điều 20 về tiếp nhận khiếu nại, người rà soát và cách thông báo lý do phù hợp cho chống lừa đảo. Điều 22 đặt yêu cầu hồ sơ, đánh giá mô hình, hiệu năng, an ninh, phê duyệt, điều kiện dừng và phục hồi.
- **Mốc áp dụng.** Điều 23–24 của Thông tư 53 có ngoại lệ. Điều 14 từ 01/01/2027, điểm b khoản 1 Điều 6 từ 01/09/2027, Điều 21 từ 01/09/2027 trừ trường hợp đơn vị có hệ thống rủi ro cao. Mốc chuyển tiếp 01/03/2027 liên quan hệ thống đã vận hành chính thức trước ngày thông tư có hiệu lực. Không mặc định dự án mới được hoãn. Tên gọi sandbox nội bộ không tự tạo tư cách thử nghiệm có kiểm soát theo pháp luật.
- **Thanh toán và dịch vụ trực tuyến.** Đối chiếu [Thông tư 50/2024/TT-NHNN](https://vanban.chinhphu.vn/?docid=211772&pageid=27160) cùng [sửa đổi 77/2025/TT-NHNN](https://vanban.chinhphu.vn/?docid=216580&pageid=27160), [Nghị định 52/2024/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=210262&orggroupid=2&pageid=27160) và [Nghị định sửa đổi 436/2026/NĐ-CP](https://vanban.chinhphu.vn/?classid=0&docid=220546&pageid=27160&typegroupid=4) có hiệu lực **01/03/2027**, còn ở tương lai tại ngày rà soát. Trước thí điểm, chốt quyền trì hoãn, từ chối, tra soát, trách nhiệm thiệt hại, giải thích và quy trình giải quyết tranh chấp theo từng dịch vụ. Không lấy chính sách bồi hoàn của Anh làm trách nhiệm tại Việt Nam.

## 8. Thứ tự đầu tư và điểm dừng

Giữ đủ phạm vi 15 gói của [kế hoạch triển khai](docs/plan/02-delivery.md). Thứ tự dưới đây ưu tiên trả lời câu hỏi có nên chi tiếp. Các mốc thương mại là đề xuất của bản rà soát, không thay đổi điều kiện nghiệm thu đã duyệt.

| Khi nào | Việc cần làm và người sở hữu | Bằng chứng để ra quyết định |
|---|---|---|
| Ngay sau A | Product và Fraud Lead kiểm tra nhu cầu. WP01 khép bất nhất mã. WP13 lập kế hoạch đo. | Một đối tác có người chịu ngân sách, mô tả được ca lọt qua, đồng ý nguyên tắc đo và có cách hợp pháp để cung cấp số tổng hợp. Nếu không có, giới hạn mục tiêu ở nghiên cứu sandbox. |
| Trước B | WP02–05 cùng WP08, 10–14 dựng một đường từ yêu cầu, luật cơ sở, hủy, duyệt, ghi sổ tới đối soát. | Chạy đồng thời, mất phản hồi và thu hồi ngay trước ghi sổ. Nếu sai quyền, sai số dư hoặc ghi trùng thì dừng nhánh ghi sổ. Chưa cần GNN để trả lời câu hỏi này. |
| Trước C | WP03–07 và WP13 chốt quyền, nguồn nhãn, mẫu thử, mô hình đối chứng, đồ thị, bằng chứng, hiệu chỉnh và chính sách P0–P3. | Báo cáo theo cặp trên cùng tập, có KTC, chi phí và kết quả âm. Nếu không đủ độ phủ hoặc mô hình không thắng phương án đơn giản, giữ phương án đơn giản. |
| Trước D | WP08–09, WP10 và nhóm kiểm định chạy ca điều tra thật trong sandbox, đối chiếu AG0–AG7. | Người chấm độc lập xem kết luận và nguồn. Nếu chỉ có đo tự động thì không bán cam kết tiết kiệm giờ công. |
| Trước E | WP11–15 kiểm tra quản trị thay đổi, phục hồi, đối soát, tải hỗn hợp, tiếp cận, bằng chứng xóa, khiếu nại, hồ sơ chi phí và vận hành trực. | Một bộ bằng chứng khớp phiên bản A–D, có người trực và diễn tập quay lui. E chỉ đóng phạm vi sandbox. |
| Sau E, có phê duyệt riêng | Đối tác, pháp chế, bảo vệ dữ liệu, an toàn, vận hành và chủ rủi ro duyệt mục đích, dữ liệu, hợp đồng, phương án dừng. | Chỉ sau khi có quyền mới chạy shadow trên dữ liệu đối tác. Chỉ can thiệp thật sau phê duyệt riêng tiếp theo. Nếu không có quyền thì giữ `BLOCKED_REAL_PILOT`. |

### 8.1 Gói xác minh nhu cầu đầu tiên

Đề xuất dành **10 ngày làm việc** để tìm bằng chứng kinh doanh, không hứa hoàn thành sản phẩm hoặc có nhãn đủ chín trong thời gian này. Một người phụ trách sản phẩm, một đại diện quản trị rủi ro và một kỹ sư tích hợp có thể chuẩn bị song song. Mốc thời gian là giới hạn chi phí khám phá, chưa phải ước lượng lịch phát triển.

- **Ngày 1–3.** Đề nghị 2 chủ ngân sách, 3 điều tra viên, 2 người hỗ trợ và 1 kỹ sư tích hợp tại các tổ chức mục tiêu mô tả ca gần nhất. Ai nhận khiếu nại, ai có quyền dừng, ai chịu tổn thất, bước nào mất nhiều phút nhất, và phương án nào họ có thể tự sửa trong ứng dụng? Đây là chỉ tiêu tiếp cận, chưa phỏng vấn ai.
- **Ngày 4–6.** Xin bảng tổng hợp được phép cho một kỳ đủ chín, ví dụ 90 ngày đã khép khiếu nại theo định nghĩa host. Cần số lệnh duy nhất, số người nhận mới, số đã cảnh báo, số hoàn tất, số APP xác minh, số bị bỏ sót, tiền mất và thu hồi, phần bên mua chịu, số ca duyệt và thời gian theo phân vị. Ghi rõ mẫu số, kỳ báo cáo và phần chưa rõ. Không xin ảnh chat gốc ở bước này.
- **Ngày 7–8.** Dựng lại 20 ca đã ẩn danh và được phép nếu có, nếu thiếu thì dùng tình huống tự tạo và ghi rõ giới hạn. So sánh hai luồng B và C ở mục 1. Xác định tín hiệu mới đến trước hay sau chuyển, có gắn được đúng lệnh không và ai có thể xác minh. Hai mươi ca chỉ để tìm điểm vướng.
- **Ngày 9–10.** Điền lại bảng mục 6 bằng khoảng số của đối tác. Nhờ chủ ngân sách xác nhận điều kiện ký thử, trần chi phí và chủ sở hữu dữ liệu. Ghi quyết định tài trợ bước kế tiếp hay dừng, kể cả khi ý kiến người dùng tích cực nhưng không có đường mua.

### 8.2 Những điều làm thay đổi hướng đi

| Nếu quan sát thấy | Quyết định |
|---|---|
| Host đã bắt phần lớn trường hợp và phần còn sót không có ngữ cảnh trước khi chuyển | Dừng đầu tư vào mô hình ngữ cảnh trực tuyến. Kiểm tra riêng nhu cầu thu thập lời kể sau sự cố. |
| B thắng A nhưng C không thắng B | Đề xuất tích hợp bước xác minh đơn giản. Không tính phí AI cho lợi ích do thay đổi giao diện. |
| Phát hiện thêm nhưng hoàn tất hợp lệ giảm, khiếu nại tăng hoặc thời gian duyệt vượt khả năng trực | Dừng mở rộng, xem lại nhóm được can thiệp và cách phân tuyến. Thử lại trên tập mới đã khóa. |
| Thiệt hại chung giảm nhưng bên mua vẫn âm | Đàm phán phạm vi chi phí khác nếu có giá trị đo được, hoặc chuyển trọng tâm sang tiết kiệm thời gian điều tra. Không gọi đó là ROI dương cho ví. |
| Giá trị ròng dương chỉ khi giả định có dữ liệu liên ngân hàng hoặc tỷ lệ chia sẻ rất cao | Chưa có căn cứ đầu tư cho cấu hình hiện tại. Xác thực quyền và độ phủ trước. |
| Có tín hiệu tăng thêm, chi phí dưới trần, không suy giảm bảo vệ người dùng, đủ quyền và có vận hành trực | Đề nghị thử có kiểm soát trên một luồng. Tăng tỷ lệ theo số ca và thời hạn nhãn đã chốt, không chỉ theo số ngày không gặp sự cố. |

**Khi được phép triển khai hạn chế**, giữ nguyên kiểm soát bắt buộc. Bắt đầu ở chế độ quan sát, sau đó chỉ thêm cảnh báo hoặc xác minh trước khi cân nhắc tác động mạnh hơn. Chỉ định người có quyền tắt phần bổ sung ngay khi có lỗi tiền, quyền, dữ liệu hoặc vượt ngưỡng vận hành đã duyệt. Sau khi tắt, kiểm tra lệnh đang chờ, thông báo cho hỗ trợ, đối soát và lưu nguyên nhân. Không tự chuyển các lệnh đang giữ. Chỉ mở lại sau kiểm chứng độc lập.

**Kết luận đầu tư.** Nếu mục tiêu là một hệ thống nghiên cứu chống lừa đảo có thể kiểm chứng từ đầu đến cuối, dự án đáng tiếp tục. Nếu mục tiêu là bán cho ví hoặc ngân hàng, điều quyết định là bao nhiêu vụ còn có thể thay đổi kết quả trước khi tiền đi và ai sẵn sàng trả cho sự thay đổi đó. Ưu tiên sửa vòng phản hồi, lấy mẫu số từ một đối tác và thử B so với C. Đến khi có những bằng chứng ấy, chưa thể đưa ra xác suất thành công đáng tin.

## Phụ lục · Cách kiểm tra lại tại máy

Các số đo hợp đồng ở mục 2 dùng commit `9da883d`, biên bản và ma trận cập nhật ở `293d683`. [Log rút gọn của lần chạy Gate A](evidence/A/9da883df80b92c68ca2b9f05aacfb99860aa1368/local-01/runner.txt) ghi 17 bài qua trong 69,50 giây, PostgreSQL qua kiểm tra tạo mới, nâng cấp và phục hồi. Lần chạy riêng bộ Python trong bản rà soát là 37,95 giây. Tốc độ chạy kiểm thử thay đổi theo tải máy, không dùng chênh lệch để tuyên bố tăng tốc.

Chạy từ gốc repo với môi trường Python theo [README](README.md). Các lệnh dưới chỉ đọc hợp đồng và chạy kiểm thử, không tái tạo chỉ mục trên đĩa.

```powershell
git rev-parse HEAD
Get-FileHash -Algorithm SHA256 -LiteralPath SPEC.md
Import-Csv docs/traceability.csv | Group-Object status | Select-Object Count,Name
Import-Csv docs/traceability.csv | Where-Object id -Match '^E[0-9]{2}$' | Group-Object status
.\.venv\Scripts\python.exe -X utf8 -m pytest -q tests/contract --tb=short
```

Chạy đoạn Python sau trong cùng môi trường. Ba cột lần lượt là mã có được trả ra, đọc lại và gửi kết quả hay không. Sau khi sửa hợp đồng, hai cột sau phải chấp nhận mọi mã hợp lệ ở cột đầu. Việc sửa cùng kiểm thử hồi quy thuộc gói triển khai tiếp theo.

```python
import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator as Validator

from alpha import host

for name, body in host.outputs().items():
    assert Path(name).read_bytes() == body.encode()
api = yaml.safe_load(Path("contracts/openapi/openapi.yaml").read_bytes())
schemas = api["components"]["schemas"]
sample = json.loads(Path("contracts/fixtures/host.json").read_bytes())
readback = api["paths"]["/integrations/assessments/{id}"]["get"]
path = next(p["schema"] for p in readback["parameters"] if p["in"] == "path")
for key in ("shadow_1", "a.b", "a:b"):
    decision, outcome = [
        Validator(schemas[k]).is_valid(dict(sample[k], assessment_id=key))
        for k in ("PartnerDecision", "Outcome")
    ]
    print(key, decision, Validator(path).is_valid(key), outcome)
```

Khi có kết quả E01–E21, mỗi hàng so sánh cần ghi rõ phiên bản, ngày chốt nhãn, số lệnh đủ điều kiện, tỷ lệ nhãn chưa rõ, đối chứng và ứng viên, chênh lệch có KTC, tác động lên nhóm yếu nhất, chi phí, đường dẫn bằng chứng và người duyệt. Giữ lại cả phương án thua. Đó là dữ liệu cần để cập nhật quyết định đầu tư ở đầu bài.
