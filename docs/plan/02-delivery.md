# 02 · Lộ trình triển khai WP01–WP15

[Trang chính](README.md) · [Hợp đồng](01-contract-review.md) · [Ca nghiệm thu](03-journeys.md) · [Bằng chứng phát hành](04-validation-release.md)

## Cách điều phối

Đợt 0 đã có [bằng chứng A](../release-gates.md). Bắt đầu đợt 1 theo [quyết định trước WP02](06-pre-wp02.md). Dùng schema mã đánh giá ở [ADR-031](../adr/031-assessment-id.md) khi phát lại host và thử đường tích hợp WP14.

Chia công việc theo kết quả người dùng có thể quan sát. Các đường dẫn và lệnh dưới đây là đích cần xây theo A9. Mỗi WP có một chủ trì, có thể đóng góp sớm một phần cho cổng khác và chỉ đóng toàn bộ khi đủ đầu ra. Điều kiện “sau” nói về đầu vào cần dùng để nghiệm thu, không ngăn chuẩn bị thiết kế, dữ liệu thử và tiêu chí.

| Đợt | Đầu vào | Các nhóm có thể làm cùng lúc | Điểm bàn giao |
|---|---|---|---|
| 0 | Bộ nguồn đã kiểm tra | WP01 điều phối hợp đồng, fixture và kiểm thử âm. WP13 thiết kế phép đo, WP14 lập threat model. UX vẽ luồng theo tác vụ | A đạt trên một commit. Xác định máy benchmark, quyền model và người đánh giá khả dụng trước khi phân bổ chi phí |
| 1 | A | WP02 xây Core, WP03 dùng hợp đồng WP02 tạo tập dev, WP13 dựng runner, WP14 dựng CI và telemetry | Tạo intent đúng quyền, chưa thể ghi sổ khi chưa có quyết định. Cùng seed sinh cùng hash. Outbox thử nghiệm đọc lại được |
| 2 | WP02 và WP03 có đường dữ liệu dùng được | WP04 xác minh nguồn rồi WP05 khóa B0/B1/B2. WP08 làm hàng đợi xét duyệt riêng từng intent. WP11 và WP12 làm phần cấp phép lại, thu hồi và đối soát. WP10 nối giao diện xác nhận | Chạy Gate B trên các phần này. Chặn mở rộng luồng ghi sổ nếu vi phạm bất biến |
| 3 | WP04, bản cơ sở WP05 và API đồ thị đã thống nhất | WP06 và WP07 thử các mô hình. WP08 hoàn tất điều tra quy mô lớn. WP10 nối bằng chứng và hỗ trợ sự cố. WP13 chốt manifest cùng phiên bản policy WP11 dùng cho replay | Chạy C sau khi đủ mô hình, dữ liệu và P0–P3. Bàn giao case pack, nguồn được phép và lệnh sửa sai cho D |
| 4 | WP06/07/08 đã tích hợp | WP09 so sánh tác tử. WP10 hoàn tất hành trình khách hàng. WP11 nối quản trị, WP12 nối correction và phục hồi trên các giao diện đã chốt | Chạy D với luồng thủ công và AI thật. Đóng WP11 sau WP09/10, sau đó WP12. Chạy lại B/C/D khi đổi policy, model hoặc nguồn |
| 5 | WP05–12 đóng và có ứng viên tích hợp | WP13 hoàn tất L1–L7 trên ứng viên, WP14 đo tải và sự cố, WP15 điều phối demo, UX và host. Lấy bằng chứng sản phẩm từ bản thử trước khi ký đóng WP13 | Đóng WP13 rồi WP14 rồi WP15. E đối chiếu A–D và tất cả bằng chứng đúng phiên bản trước khi phát hành sandbox |

**Lập lịch với nguồn lực thực.** Trong đợt 0, Delivery Lead ghi người phụ trách và người thay thế từng WP, số ngày khả dụng, tài nguyên CPU/GPU, giờ xét duyệt và ngân sách chạy. Tách từng đầu việc thành thay đổi nhỏ có test và người duyệt. Dùng thời gian hoàn tất thực tế của một luồng đơn giản và một luồng có đua đồng thời ở đợt 1–2 để lập khoảng dự báo. Tách thời gian chờ duyệt, huấn luyện, kiểm tra phục hồi và chạy lại. Không cộng thời lượng các nhánh song song. Điều chỉnh dự báo khi đổi quyền dữ liệu, năng lực máy, chi phí hoặc kết quả cổng. Hiện chưa có dữ liệu để cam kết ngày giao.

## Kiến trúc đích và luồng dữ liệu

- `apps/web` dùng Next.js/TypeScript. Phiên người dùng qua OIDC và Spring Security. Bên gọi dịch vụ dùng danh tính riêng có phạm vi. Web chỉ đọc projection phù hợp, gửi command và hiển thị kết quả Core.
- `services/core` dùng Java 21, Spring Boot, Flyway và PostgreSQL. Core nắm quyền trên wallet, policy, review, case, report, consent, ledger và outbox. Mọi cập nhật đi qua domain command. Risk API và worker có credential riêng.
- `services/risk-api` dùng Python 3.11+, FastAPI, scikit-learn và LightGBM. Nhận dữ kiện được phép cùng version đã khóa, đọc Redis theo lô, trả đánh giá có xác thực. Core tự kiểm tra policy và ghi quyết định. Không chờ OCR, LLM, URL ngoài hay duyệt toàn đồ thị khi trả lời thanh toán.
- `services/intelligence-worker` xử lý bằng chứng và điều tra với tiến trình, hàng đợi, quyền và hạn mức tách biệt. `streaming/feature-builder` dùng Kafka Streams cho projection bất đồng bộ. Neo4j, Redis và chỉ mục tìm kiếm có thể xây lại. Object store giữ nội dung đã phân quyền. Parquet, DuckDB và MLflow phục vụ Lab.
- Điểm cắt khi lỗi là ba dịch vụ chính Core, Risk, worker. Các WP dùng cùng hợp đồng version hóa. Đo riêng tài nguyên streaming, web và kho dữ liệu trong Compose. Chỉ tách thêm dịch vụ nếu có bằng chứng cần cách ly hoặc mở rộng.

## Đợt 0–2 · Từ hợp đồng tới thanh toán an toàn

### WP01 · Product và Tech Lead — chốt phạm vi và Contract Alpha

**Đầu vào** gồm SPEC, DESIGN và ma trận truy vết. Làm A0–A6 trong [01](01-contract-review.md). Lập bảng actor → nhiệm vụ → dữ liệu được phép → hành động → biên nhận. So quy trình host giả lập hiện có với quy trình có Sentinel trên cùng traffic. Chuẩn bị hướng dẫn phỏng vấn Risk Lead, analyst và support về cảnh báo sai, nguồn được phép, thời hạn và chi phí xử lý. Ghi giả thuyết chưa xác thực nếu thiếu người tham gia.

**Bàn giao** gồm hồ sơ A có CI, ADR, hợp đồng host, kế hoạch discovery và baseline. QA độc lập đối chiếu index với nguồn trên bản dựng sạch. Cản trở điển hình là thiếu quyền chạy mô hình thật, nên WP09/13 kiểm tra sớm license, máy và chi phí bằng mẫu giả lập tách khỏi test cuối.

### WP02 · Core — sổ cái và danh tính thao tác

[Bản bàn giao Core](../../wp/WP02/exit.md) ghi phạm vi chạy thật, kết quả review và phần còn chờ tích hợp tại B.

Sau WP01, tạo hai tenant có UUID trùng, tài khoản được cấp tiền bằng bút toán mở sổ cân bằng, các vai trò A7.3 tách người và luồng thu hồi phiên. Xây theo thứ tự tạo intent → yêu cầu đánh giá → lưu quyết định → hoàn thành control → xác nhận → đọc biên nhận.

1. Dùng VND số nguyên có kiểm tra tràn, kiểm tra chủ sở hữu, số dương, tiền tệ và đích. Phân biệt `intent_version`, `state_version` và `client_reference` bền vững. Đổi số tiền hoặc người nhận tạo intent mới.
2. Mọi mutation có idempotency key theo tenant, principal, loại thao tác và tài nguyên. Fingerprint bao gồm nội dung chuẩn hóa và phiên bản dự kiến. Cùng reference, cùng yêu cầu khôi phục cùng intent. Tách claim tạo intent và gọi Risk ra ngoài khóa. Khi kết quả về, so lease, revision và epoch trước khi lưu.
3. Khóa theo A1.5a từ claim → tenant fence → epoch có thứ tự → case/review/grant → intent → account/snapshot → authorization/nonce/control → hàng phụ và outbox. Phát hiện thêm dependency thì rollback và lập lại kế hoạch khóa. Không gọi mạng trong khóa.
4. Khi confirm, xác minh lại server time, số dư, quyền, hash, control, grant, epoch và nonce. Tiêu thụ quyền một lần, ghi POSTED, entries cân bằng, snapshot, sequence, outbox và kết quả idempotency trong một transaction. Không để trạng thái AUTHORIZED có thể tồn tại riêng. Đối chiếu từ entries gốc theo từng tiền tệ.

**Bàn giao** gồm migration, transition tests, API và truy vết receipt. Gate B chạy 32 lệnh tạo giống nhau rồi 32 confirm giống nhau, tranh chấp số dư, crash hai bên commit và retry sau mất phản hồi. Một giao dịch hợp lệ chỉ tạo một posting và một receipt. Tạo event đúng một lần trong outbox cho mỗi tài khoản bị tác động, chấp nhận broker giao lặp.

### WP03 · Data Engineering — dữ liệu tái lập và luồng sự kiện

Bắt đầu từ hợp đồng WP01/02. Tạo `simulator/sentinel-pay-sim` và kịch bản A5.3 với ID giả, benign anomaly, dữ liệu trễ, trùng, người nhận bậc cao và dispute. Tách oracle và seed khỏi runtime. Bản dev khoảng 20.000 giao dịch, 1.000 tài khoản.

- Batch kiểm quyền và checksum, kiểm schema, quan hệ, thời gian, số tiền, phiên bản, trùng lặp. Cách ly lỗi nghiêm trọng có owner. Chỉ xuất manifest sau khi toàn batch hợp lệ. Lưu lineage từ nguồn đến model.
- Stream xử lý outbox theo tenant và key. Dedup theo source, event và consumer. `account.ledger.changed.v1` dùng sequence liên tiếp, đợi bù gap rồi mới dùng. Tránh cộng cả attempted, posted và account event cho cùng một số tiền. Replay có namespace và quyền riêng, không gửi thông báo thật hay tạo posting.
- So phân vùng online và offline với `event_time < decision_time` và `available_at <= decision_time`, trừ trường request đã biết. Kiểm số đếm và tiền chính xác, đặt sai số số thực trước. Nhãn phải đủ tuổi và tách trạng thái unknown, revoked. Tách dữ liệu đào tạo, calibration, đánh giá và dữ liệu nghiên cứu có consent.

**Bàn giao** dataset manifest, data card, log DQ, test parity, replay, lịch sử lineage và held-out pack độc lập cho C. Cùng seed/config phải ra cùng hash dù thay tốc độ phát. Thử gián đoạn batch, sự kiện đến muộn, khóa ngoại sai, crash relay và khôi phục checkpoint.

### WP04 · Data Steward và Core — xác minh danh tính, bằng chứng

Sau WP02/03, khóa định danh theo tenant, tổ chức, khóa tài khoản giữ số 0 đầu và ownership epoch. Kiểm tra danh bạ mô phỏng trả MATCH, CLOSE_MATCH, NO_MATCH, UNAVAILABLE. Thử tên tiếng Việt trùng, đổi chủ và khác tổ chức. Tên gần giống chỉ là ứng viên xem xét.

Liên kết evidence theo mục đích, đích, phiên bản, số tiền/đơn vị nếu có và thời gian. Thực thi chín trạng thái §13.1. Lưu nguồn, vùng ảnh, phiên bản OCR, quyền, thời điểm biết, chất lượng và hiệu lực. Chỉ VERIFIED_BINDING hợp lệ được tham gia quyết định ở phạm vi tương ứng. Khi đổi liên kết hoặc thu hồi, tăng epoch nguyên tử và khóa kết quả cũ.

**Bàn giao** hợp đồng payee, bộ đối chiếu đúng/sai, đồ thị phụ thuộc có phân trang và log E16. Thử OCR sai một số, bằng chứng của lệnh khác, mất quyền lúc đánh giá. Không tự sửa đích, không cấp quyền theo nguồn lỗi. Đo false merge, false split, coverage và abstention trên mẫu độc lập.

### WP05 · Risk Engineering — đánh giá ngay trước ghi sổ

Sau WP02/03/04, xây B0, B1 rồi B2 và calibration. Lưu snapshot, task, score type, coverage, missingness, uncertainty, reason và version. Core đối chiếu advisory với policy đã duyệt. Khi xung đột giữa các action hợp lệ, áp dụng DENY > HOLD > STEP_UP > WARN > ALLOW. Tách lỗi đầu vào khỏi kết luận fraud. Điểm cao, report chưa kiểm chứng hoặc dữ liệu thiếu không đủ cho DENY.

**Bàn giao** bộ quyết định dùng lại khi replay và nhánh timeout K4. Chạy B với phiên bản được phép trong sandbox. Chạy C để so chất lượng và hiệu chuẩn. Quá hạn 250 ms hoặc không xác minh được authority phải đi theo hợp đồng lỗi, không bỏ qua đánh giá. Phiên bản thử nghiệm không tự thành champion.

## Đợt 3–4 · Điều tra và hỗ trợ người dùng

### WP06 · Applied ML — xử lý nội dung tự nguyện

Dùng WP03/04 và interface WP05. Tách mục đích kiểm tra và nghiên cứu. Cấp URL tải lên ngắn hạn, kiểm loại/kích thước, quét trong vùng cách ly, bỏ metadata nhạy cảm, che thông tin, OCR tiếng Việt và lấy đoạn có dẫn nguồn. So bộ phân loại văn bản đơn giản với mô hình ngôn ngữ gọn. QR/link chỉ giải mã và so fixture cục bộ. Không truy cập địa chỉ nhận từ ảnh.

**Bàn giao** job có trạng thái, phiên bản và hủy được, bằng chứng có thể kiểm tra lại, M0–M4 và đầu vào B5. Ảnh mờ trả bất định. Nếu job trễ, cho phép đường thanh toán không phụ thuộc upload. Khi rút consent, worker cũ không được công bố. Không tự gắn vào lệnh đã kết thúc.

### WP07 · Graph và ML — đặc trưng theo thời gian

Sau WP03/05, định nghĩa API aggregate trước để WP08 nối sớm. Dựng projection có nguồn, thời gian hiệu lực và cutoff. Chỉ nối bản ghi được phép. Triển khai B3, B3a trước B4 và B4a. Ghi chi phí refresh, thiếu embedding, cache cũ, độ trễ và sai số so B2. Huấn luyện trên lịch sử, kiểm tra riêng người nhận mới và hub hợp lệ.

**Bàn giao** endpoint có giới hạn, snapshot tái tạo được, kết quả E04/05/10/13 và nhánh CPU khi không có đồ thị. Thử mất Neo4j, tạo lại từ event, đối chiếu checksum và nguồn. Dù GNN không được chọn, giữ khả năng tìm quan hệ và báo cáo đo.

### WP08 · Investigation và UX — hàng đợi, hồ sơ và xét duyệt

Sau WP02/03/04/05, dùng hợp đồng WP07. Ưu tiên đường xét duyệt theo intent cho B, sau đó nối summary → alert → group → case → source. Chống trùng theo nguồn và rule, dùng `case_intents` và `case_reports` làm liên kết có thẩm quyền. Mỗi intent chỉ có một quyền review HOLD đang hoạt động. Tách/gộp nhóm có revision, lý do và khả năng hoàn tác.

Xếp hàng thanh toán khẩn/sự cố, điều tra thường và correction/appeal theo hạn, tuổi, tác động và năng lực reviewer. Giữ lịch sử phân công, handover, escalation và xung đột ETag. Xuất hồ sơ đã che dữ liệu, kiểm tra lại quyền khi tạo lẫn tải.

**Bàn giao** UI và API cho WF-03/04, tập đánh giá grouping so với chỉ dedup, phép đo capacity và drilldown ở 1 triệu attempts. Không giấu case quá hạn, không xử lý hàng loạt để giảm backlog. Đối chiếu từng thành viên sau sửa nhóm và sau replay.

### WP09 · AI và Security — điều tra có phản chứng

Sau WP06/07/08, chạy truy vấn có template, sau đó single-agent mạnh AG3 rồi mới chạy multi-agent. Dùng LangGraph hoặc DAG có kiểu được duyệt. Khóa case revision, scope, cutoff, nguồn, phiên bản tool/prompt/model và ngân sách. Điều phối riêng timeline, quan hệ, bằng chứng, phản chứng độc lập và tư vấn policy khi cần. Tất cả nội dung nhận được là dữ liệu không đáng tin cậy cho việc ra lệnh.

Gateway kiểm quyền và quota trước mỗi lần đọc. Verifier độc lập kiểm tra giá trị, nguồn, thời điểm, nội dung hỗ trợ và phản chứng. Chỉ công bố phần đã kiểm chứng. Hủy lan tới worker, checkpoint lưu tối thiểu, kiểm tra lại quyền trước resume và publish. Ghi stale khi nguồn thay đổi. Worker không ghi state nghiệp vụ.

**Bàn giao** route thủ công, deterministic, single, multi, auto và báo cáo D. Thử nguồn biến mất, thay phân công, nội dung có chỉ dẫn giả vô hại, hết ngân sách, restart và kết quả đến muộn. Analyst luôn có đường xử lý độc lập. Thiếu lượt chạy mô hình thật chặn D.

### WP10 · Protect và Support — khách hàng trước và sau giao dịch

Dùng WP02/04/05/06/08. Xây flow mặc định không upload, Scam Check chủ động, xác nhận từng action, đọc trạng thái sau mất kết nối, receipt, hủy, yêu cầu xem lại và xóa. Báo cáo có giới hạn tần suất, chống trùng, kiểm chứng và tag có hạn. Tách incident, appeal, report, case và nhãn. Yêu cầu bổ sung có lý do, hạn và quyền từ chối. Thông báo qua outbox theo tài nguyên, revision và kênh, retry có trần.

**Bàn giao** WF-01/02/05/07/08 chạy trên trình duyệt từ đầu tới cuối. Kiểm tra giao dịch đã ghi sổ, bị chặn nhầm, thông báo trùng, khách quay lại sau offline và khiếu nại thành công chỉ cho phép tạo intent mới.

### WP11 · Risk Governance — kiểm soát thay đổi và ngoại lệ

Phần cần sớm cho B là grant giới hạn lý do và cho C là bản policy dùng để replay. Đóng sau WP05/08/09/10. Analyst đề xuất, reviewer khác người phê duyệt. Tạo grant dùng tối đa một lần và chuyển sang đánh giá lại trong cùng giao dịch. Chỉ miễn đúng reason đã xử lý. Lý do mới có thể HOLD lại. Kiểm soát bắt buộc vẫn giữ. Không tự post hoặc chuyển thẳng từ HELD sang trạng thái được cấp phép.

**Bàn giao** giao diện preview, sổ phê duyệt có version và quy trình kích hoạt, thu hồi riêng policy, model, topology, prompt và tool. Kiểm tra P0–P3, đổi version khi confirm, ngăn tự duyệt và thử quay lại version tương thích. Tách thử nghiệm shadow không tác động khỏi canary sandbox được duyệt.

### WP12 · Core và Operations — đối soát, xử lý sai và phục hồi

Dựng đường đối soát tối thiểu cần cho B và interface correction cho D. Đóng sau WP02/03/04/08/10/11. Theo cutoff, so intent và authorization với posting, entries, snapshot, outbox, consumer và host giả. Mất event thì phát lại cùng ID. Provider không rõ kết quả phải tra theo reference. Chênh lệch số dư chặn ghi liên quan tới khi đối chiếu và tái tạo có phê duyệt. Bù trừ tài chính là bút toán cân bằng mới, có hai bên kiểm soát.

Khoanh vùng nguồn sai, thu hồi quyền, duyệt lineage theo lô tới quyết định, case, brief, label, tập huấn luyện và model. Đánh dấu stale, đánh giá lại lệnh chưa kết thúc, cô lập artifact bị ảnh hưởng, thông báo và xác nhận bằng watermark cùng checksum.

**Bàn giao** E16/E19, báo cáo sai lệch theo số lượng, tuổi và giá trị, nhật ký correction, thử restore và rút consent. Không đóng khi còn thiếu phạm vi ảnh hưởng. Không sửa bút toán cũ.

## Đợt 5 · Hoàn tất

### WP13 · Evaluation Lead — phép đo độc lập

Bắt đầu cùng WP03, giữ riêng đáp án và tập cuối. Tự động hóa từ kiểm manifest đến bảng dự đoán, nhận định, khoảng tin cậy, chi phí và ADR. Đóng sau WP05–12 khi có đủ L1–L7, cả lỗi, kết quả âm và thí nghiệm không kết luận được. Kiểm tra bằng cách chạy lại từ hash trên môi trường sạch. [04](04-validation-release.md) quy định các phép so sánh.

### WP14 · Security và SRE — khả năng vận hành

Làm liên tục từ A, đóng sau WP12/13. Chạy ma trận quyền, threat model, kiểm tra dữ liệu nhạy cảm, tải kết hợp, restore, rollback và diễn tập sự cố. Kiểm chứng cảnh báo tới đúng người, có runbook và dấu vết xuyên dịch vụ. Cần đủ kết quả hoặc cách xử lý được phê duyệt cho từng NFR. Vi phạm an toàn chặn phát hành.

### WP15 · Product, Integration và QA — bàn giao sandbox

Chuẩn bị tích hợp sớm, đóng sau WP01–14. Onboard client giả, xoay/thu hồi khóa, giới hạn trường và tenant, so cùng lệnh có/không có advisory. Host giữ quyền, shadow không can thiệp. Nhận outcome có nguồn, chờ kiểm chứng. Chạy hành trình và demo từ môi trường mới, đối chiếu manifest và quyết định E. Bàn giao hướng dẫn cài đặt, kết quả đo, giới hạn, license, demo-script, runbook, hỗ trợ và backlog pilot.

**Điều kiện đóng chung** cho mỗi WP gồm thay đổi chạy được, migration và đường phục hồi khi có thay đổi dữ liệu, hợp đồng và tài liệu cập nhật, kết quả ca âm/dương trên bề mặt thật, so sánh trước/sau, người duyệt độc lập và liên kết bằng chứng. Khi test lỗi, giữ input tối thiểu tái hiện, sửa nguyên nhân, chạy lại ca lỗi và các đường phụ thuộc trước khi xin duyệt.
