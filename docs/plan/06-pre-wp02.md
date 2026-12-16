# 06 · Quyết định đầu tư và thứ tự triển khai trước WP02

**16/12/2026 · Tiếp tục đủ WP01–15 trong sandbox.** Việc đầu tiên sau rà soát là xây đường giao dịch an toàn WP02 trên hợp đồng đã sửa. Song song, WP03 và WP13 chuẩn bị cách bác bỏ giả thuyết sản phẩm, WP14 kiểm tra tích hợp. Chưa có bằng chứng để mua dữ liệu, cam kết doanh thu, dùng tiền thật hay mặc định chọn AI.

[Đặc tả hiện hành](../../SPEC.md#review-1) · [Lộ trình](02-delivery.md) · [Thử nghiệm và phát hành](04-validation-release.md) · [Nguồn kiểm chứng](07-sources.md) · [Nhật ký xác minh](08-verification.md)

Báo cáo đầu vào `review-spec-16-12-2026.md` tại gốc máy làm việc, SHA-256 `34737327bffaa298953525c421e78a2df6f8e037fc1effab341ee3ad63dc5cf3`. Số dòng dưới đây theo bản đó. Giữ tệp gốc ngoài lịch sử Git. Các đề xuất định lượng chỉ là đầu vào lập kế hoạch. Không điền thay cho chủ thí nghiệm hay người phê duyệt.

## 1. Phân loại phát hiện

| Dòng | Quyết định, căn cứ và ảnh hưởng |
|---|---|
| 1–21, 37–45 | **Giữ** B2B2C, phòng ngừa, điều tra và kiểm định theo §0–4, §11. **Bổ sung** ba người giữ ngân sách và ba đối chứng ở mục 2. **Loại** suy luận đã có thị trường hoặc giá bán chỉ từ nhu cầu xã hội. |
| 23–35 | **Sửa** phân khúc thử thành nhóm phân tích xác định trước can thiệp. Không chỉ đo người tự gửi ảnh. Dùng ví dụ đổi tài khoản cho WP04/05/10 và E12/E20, không giới hạn các hành trình WF-01–10. |
| 47–71, 368–407 | **Giữ** PASS của [Gate A](../release-gates.md) đúng bản dựng. Sáu cặp khớp chỉ chứng minh shadow không đổi kết quả mô phỏng. **Loại** diễn giải hủy là ngăn được lừa đảo, thời gian pytest là độ trễ sản phẩm hoặc 17 bài qua là đủ sẵn sàng. Xem mục 08 để tái lập. |
| 73–83 | **Sửa ngay** một bất nhất tái hiện được. [ADR-031](../adr/031-assessment-id.md) nối phản hồi, GET và Outcome mà không nới ID khác. Giữ ADR-024–030, K1–K7 và kiểm chứng quyền cũ. WP14 còn phải thử router. |
| 85–87 | **Giữ** hợp đồng sáu trường và Outcome đóng. **Bổ sung** kiểm chứng ngữ cảnh và nhãn độc lập ở mục 3. Không tự thêm trường nội dung hoặc mở quyền truy cập. |
| 89–148 | **Giữ** các đối chứng và bài học về độ phủ, **sửa** đơn vị và mức chứng cứ, **loại** ngoại suy hiệu quả, quyền dữ liệu và tuyên bố mới nhất. [Mục 07](07-sources.md) xử lý từng nguồn, gồm các kết quả trái chiều. |
| 150–171 | **Giữ** phép tính tỷ lệ hiếm, **sửa** diễn giải năng lực trực. Dùng để thử tải hàng đợi, không dùng làm định biên vận hành. |
| 173–222 | **Giữ** L1–L7 và E01–E21. **Bổ sung** quy tắc lấy mẫu và cỡ mẫu. **Sửa** ngưỡng đề xuất thành phương án khóa trước theo §16.4a–5 và ADR-018–021/030. Không đổi Gate C thành điều kiện AI phải thắng. |
| 224–278 | **Giữ** chênh lệch có dấu của §16.4 và số học minh họa. **Bổ sung** lợi ích tăng thêm, phân bổ chi phí, thước đo theo phân nhóm ban đầu và trần giá. **Loại** hạch toán hai lần hoặc coi tỷ lệ tổ chức gánh là mặc định. |
| 280–319 | **Giữ** ba luồng, ngân sách, 22 NFR và bảy diễn tập theo §15–17, ADR-020/022/025–029. **Bổ sung** ai dừng, điều kiện phục hồi và bằng chứng còn thiếu. |
| 321–329 | **Bổ sung** hồ sơ pháp lý theo dịch vụ, kể cả AI hỗ trợ. **Loại** giả định chỉ host chịu trách nhiệm, mọi AI có cùng mức rủi ro hoặc sandbox tự được miễn. Xem [mục 07](07-sources.md). |
| 331–366 | **Sửa** thứ tự theo §18.2. Tách mốc dừng chi thương mại khỏi nghĩa vụ hoàn thiện sandbox. Không chuyển toàn bộ WP10–14 thành tiền đề B, không thử dữ liệu thật trong A–E. |

## 2. Giá trị tăng thêm cần chứng minh

**Phòng ngừa trước chuyển** do chủ luồng thanh toán và Fraud Lead đánh giá. Giả thuyết là có người trả bị lừa dù đúng tên và xác thực hợp lệ. Trước phân nhóm, khóa định nghĩa người nhận mới, tín hiệu tên, cảnh báo mạnh và việc nghi ngờ tự khai nếu đã biết độc lập. Báo cả toàn bộ quần thể đủ điều kiện, nhóm còn lọt qua quy tắc host đã khóa và nhóm chưa có thông tin. Không lọc theo cảnh báo, nhấp nút hoặc bằng chứng chỉ xuất hiện sau phân nhóm.

| Nhánh | Trải nghiệm trên cùng tập nhiệm vụ | Câu hỏi |
|---|---|---|
| A | Luồng hiện hành hoặc mô phỏng ghi rõ, giữ mọi kiểm soát bắt buộc, tín hiệu người nhận, hạn mức và lựa chọn chờ đang có | Host đã xử lý được gì? |
| B | A cộng quy tắc đơn giản, bước gọi xác minh qua số đã lưu từ trước, lối hủy rõ và cách tiếp tục đúng quyền | B−A đo cả gói giao diện và quy tắc. Nếu host đã có, ghi nhận trùng lặp. |
| C | Cùng hành động và bố cục như B, chỉ thêm kiểm chứng ngữ cảnh tự nguyện và lý do có nguồn. Thiếu bằng chứng quay về B | C−B đo phần tăng thêm của cả chức năng ngữ cảnh. Tách riêng chất lượng mô hình ở E06. |

Ca đặt cọc 1.500.000 đồng có tin đổi tài khoản và thúc trả gấp. Kiểm cả đổi thật, đổi giả và trường hợp thiếu dữ kiện. So thời điểm, nguồn, số tiền, người nhận và phiên bản. Ảnh cũ hoặc lệch đích chỉ hỗ trợ tư vấn. Gắn khớp không bảo đảm người gửi trung thực. Không đọc nền. Gỡ bằng chứng làm mất hiệu lực quyết định và grant cũ theo K2. Xác nhận đã đọc cảnh báo tách khỏi xác nhận trả tiền theo K5. HOLD chỉ giữ lệnh, hiển thị tiền đã đi chưa, người xử lý, hạn gốc và quyền hủy. Duyệt cần đánh giá lại, đủ số dư, quyền và xác nhận mới. Hết hạn không tự ghi sổ. Sau chuyển có biên nhận, báo sự cố, tra soát, phản chứng, khiếu nại và sửa sai, không hứa thu hồi.

**Điều tra và sửa sai** do quản lý vận hành so với tra cứu có cấu trúc, timeline, mẫu báo cáo và phân công thủ công. Đếm thời gian đến kết luận đúng, ca bị che, sửa lại và tuổi hàng đợi. **Phòng kiểm định chính sách** do Model Risk so với replay và báo cáo hiện có, đo thời gian tái lập, lỗi phát hiện trước phát hành và chi phí một lần đánh giá. Chỉ tính nhu cầu mua khi có quy trình và khoản chi bị thay thế. Không cộng ba lợi ích nếu cùng tiết kiệm một giờ lao động.

## 3. Nguồn dữ liệu, quyền và nhãn

1. **WP03/13** tạo hai bộ độc lập theo [04 §1](04-validation-release.md), giữ seed, tác giả, phiên bản, phạm vi quan sát, oracle và tập cuối tách khỏi đội tối ưu. SentinelPaySim là nguồn APP tổng hợp. FCA và SynSEPA là ứng viên kiểm thử ngoài miền sau kiểm quyền và phiên bản. AML, ATO, phishing, OCR và dữ liệu tiếng Việt chỉ đo tác vụ tương ứng. Kiểm có dấu, không dấu, viết tắt, ảnh cắt mờ, QR sai và nguồn xung đột. Ghi data card, license mã, dữ liệu, trọng số, quyền huấn luyện và xóa riêng. Thiếu quyền thì chặn nguồn. Không giả định SIMO, liên ngân hàng hay viễn thông khả dụng.
2. **WP04/05/14** chỉ nhận `host_intent_ref, payer_ref, recipient_ref, amount_minor, currency, as_of` theo [fixture](../../contracts/fixtures/host.json). Host giả lập hiện chỉ chứng minh đường giao dịch. H-CTX cần phép nối phía máy chủ đã phê duyệt theo tenant, host/client, tham chiếu, phiên bản và hash ý định, mục đích, nguồn, epoch, thời điểm biết và hạn. Kiểm thu hồi cả lúc đọc và ngay trước sử dụng. Thử sai tenant, sửa lệnh, quá hạn, xung đột và gỡ giữa chừng. Chưa chứng minh được thì chặn kết luận H-CTX qua host, giữ đường không ngữ cảnh và thử riêng trong sandbox. Chỉ mở rộng API qua ADR có phiên bản và kiểm tra tương thích.
3. **WP03/08/12** nối mỗi ý định duy nhất với lần thử, quyết định, phản hồi, bút toán, vụ việc, tổn thất, thu hồi và lịch sử đính chính. Tách người gửi, số vụ và số lệnh. Báo tỷ lệ nối thành công, trùng, thiếu và nhãn chưa chín theo từng action, gồm cả retry. `POSTED, DECLINED, CANCELLED, UNKNOWN` phản ánh quan sát của host. Không giá trị nào tự xác định lừa đảo. Lưu nguồn, người xác minh, thời điểm xảy ra, biết, chín, phiên bản và lý do sửa. Tách APP, chiếm quyền, chuyển nhầm, tranh chấp, AML và chưa rõ. Không dùng im lặng làm âm tính. Sửa nhãn phải truy vết tập dữ liệu, mô hình và báo cáo bị ảnh hưởng, phát hành bản sửa có liên kết.
4. **WP13** so độ chín 30/60/90 ngày trên dev, khóa H theo mục tiêu trước test. Lấy mẫu độc lập cả lệnh qua, chặn và không gửi bằng chứng, lưu xác suất chọn dương theo tầng. Dùng trọng số nghịch đảo xác suất khi phù hợp, báo cỡ mẫu hiệu dụng, mất theo dõi và biên tốt/xấu. Tầng xác suất bằng 0 không cho phép suy rộng. Hai người chấm mù ca trọng yếu hoặc mơ hồ, người thứ ba xử lý bất đồng hoặc giữ chưa rõ. Báo tỷ lệ đồng thuận, cơ cấu lớp và κ, mốc tham khảo 0,70. Không ép đồng thuận để đạt mốc.
5. **WP03/07** chặn cả thời điểm phát sinh lẫn thời điểm biết sau cutoff, gồm cạnh đồ thị, quyết định hủy, báo cáo tương lai, mã và nhãn ẩn. Khóa train quá khứ, calibration và validation riêng, test tương lai mở một lần. Giữ riêng chiến dịch, hộ, mẫu gần trùng, họ kịch bản, ca lạnh. Thử mất nguồn, sai nguồn và dịch chuyển thời gian. Nếu rò rỉ, vô hiệu phép thử, dựng lại split và dùng tập cuối độc lập mới.

## 4. Giao thức kiểm chứng cần khóa trước C, D và E

[04 §1–2](04-validation-release.md) giữ toàn bộ lớp và thí nghiệm. Bảng dưới chỉ rõ cách dùng bổ sung cho [bảy giả thuyết](../research-hypotheses.md). Evaluation Lead nộp kế hoạch riêng cho từng so sánh, khóa 27 trường [study plan](../../contracts/benchmark/study-plan.yaml), hash manifest, bộ ca, rubric, tải, phần cứng, giá, ngân sách tinh chỉnh, giả định hành vi, người duyệt độc lập và quy tắc dừng trước khi xem test. Chưa có mẫu, đối tác hay người chấm thì không tạo biên bản khóa giả.

| Lớp | Phép thử và quyết định |
|---|---|
| L1 · E16, E18 | H-TRUST kiểm liên kết, trùng tên, sai nguồn, thu hồi, sửa sai, nhãn chọn lọc. Chỉ bỏ xác minh trong mô phỏng cô lập. Báo gắn nhầm, độ phủ, phạm vi lan truyền và quyết định cũ còn dùng được. |
| L2 · E01–05, E07–10, E13–14 | B0 quy tắc có tín hiệu người nhận và thiếu dữ liệu, B1 logistic, B2 LightGBM, B3 tổng hợp thời gian, B3a streaming, B4 GraphSAGE và B4a cache. B4b có điều kiện theo quyền và tái lập. H-GRAPH và H-EFF tách lợi ích đồ thị khỏi cập nhật, bộ nhớ và độ trễ. So trước và sau hiệu chỉnh. |
| L3 · E06 | H-CTX so B5 với M0 chọn theo §16.3 trên validation. Thử M1 text, M2 OCR, M3 QR/link, M4 kết hợp, M5 âm thanh khi có quyền. Bỏ từng nguồn và làm sai có kiểm soát. Báo chất lượng trích trường, độ phủ đúng hạn và recall APP trên toàn quần thể. Báo riêng nhóm có bằng chứng. |
| L4 · E11, E15 | H-MAS so AG0–7 theo §15 và 04, gồm AG3 đơn mạnh có truy xuất, phản chứng và cùng verifier. Khóa cùng ngân sách để so kiến trúc, chạy thêm đường chất lượng theo chi phí. Đo toàn ca từ mở đến kết luận đã kiểm tra, gồm đọc, sửa và duyệt. |
| L5 · E17, E18 | H-OPS so P0–P3 và nhóm ca với hàng đợi chỉ khử trùng. Giữ cùng quần thể, hành vi và năng lực trực. Báo bỏ sót, ma sát từng action, tuổi ca, khiếu nại và số ca bị che. |
| L6 · E19, E21 | WP12/14 đo đối soát, timeout, phục hồi và tải kết hợp trên bản tích hợp. Bất biến quyền và tiền có hiệu lực kể cả khi mô hình tốt hơn. |
| L7 · E12, E20 | H-UX và H-OPS giữ đối chứng cảnh báo chung theo E12 ngoài A/B/C nếu A không tương đương. Thử hiểu đúng, hủy, hoàn tất, mỏi do lặp, hỗ trợ sau chuyển, tiếp cận và nhiệm vụ analyst. |

Mỗi hàng so sánh E01–E21 theo dòng 408 phải ghi phiên bản, ngày chốt nhãn, số đủ điều kiện, tỷ lệ chưa rõ, cặp đối chứng và ứng viên, chênh lệch kèm khoảng tin cậy, nhóm bị ảnh hưởng xấu nhất, chi phí, liên kết bằng chứng và người duyệt.

**Đề xuất khóa trước, chưa phải ngưỡng được duyệt**

- Chọn trên validation một đối chứng mạnh nhất đủ điều kiện và một tiêu chí chính. H-CTX ưu tiên recall APP ghép cặp, FPR mục tiêu 0,1% với trần K ca theo ca trực. Báo độ nhạy ở 0,01% và 1%. Nếu ngân sách thấp hơn thì khóa lại trước test. Báo FPR thực, precision@K, AP, Brier/ECE, coverage, p95 và tác hại theo nhóm. Không chỉnh ngưỡng sau test hoặc tuyên bố cùng ngân sách khi vi phạm trần.
- Chọn trước đường thắng theo §16.5. Riêng H-CTX phải chứng minh tăng recall APP ở cùng ngân sách theo §11.2. Giảm chi phí hay độ trễ không đủ để đưa tín hiệu vào mô hình kết hợp. Nếu thiếu bằng chứng tăng recall, chỉ giữ Scam Check tự nguyện để tư vấn khi hữu ích. Phương án chặt cho lift là cận dưới khoảng tin cậy 95% hai phía vượt +3 điểm %. Với so sánh cho phép chọn theo hiệu quả, yêu cầu cận dưới 95% một phía trên −1 điểm % và chứng cứ giảm ≥20% một chỉ tiêu đã chọn trước, p95 hoặc tổng chi phí. Không đổi đường sau khi thấy kết quả. Chặn nâng phiên bản nếu vi phạm an toàn, ma sát, độ phủ, hiệu chỉnh hay SLO. Giữ ứng viên đơn giản đủ điều kiện nếu không chứng minh được lợi ích.
- H-UX phân nhóm ngẫu nhiên theo người, cân bằng thứ tự nhiệm vụ và dùng tiền mô phỏng với quyền rút lui. Ưu tiên C−B, đo B−A riêng. Đề xuất cận trên 95% hai phía của chênh tỷ lệ trả tiền giả dưới 0 và cận dưới một phía 95% của chênh hoàn tất hợp lệ trên −1 điểm %. Kiểm ngày đầu và khi lặp. Host cần xác nhận biên. H-MAS đề xuất giảm ≥20% trung vị thời gian với biên không thua kém 2 điểm % về kết luận đúng, có khoảng tin cậy hỗ trợ, ≥95% nhận định kiểm tra được có nguồn và không có lỗi quyền hoặc kết luận nguy hiểm thiếu căn cứ. Thiếu người thật ghi `PROXY_ONLY`, không suy năng suất. Chỉ mặc định đa tác tử khi vượt AG3 và đạt điều kiện an toàn.
- Chạy ≥5 seed cho phương pháp ngẫu nhiên, không nhân số người theo số seed. Bootstrap theo cụm phù hợp, giữ cặp theo ý định trong replay và giữ phân nhóm theo người ở thử nghiệm. Chốt thứ tự kiểm định hoặc Holm. Số hoàn tất, một phần, lỗi và timeout loại trừ nhau, tổng bằng đủ điều kiện. Báo cả fallback và độ phủ, không gán lỗi thành dự đoán âm. Mẫu số 0 ghi không xác định. Đưa cả ứng viên thua vào hồ sơ. Thiếu lực ghi `INCONCLUSIVE`, thiếu quyền hoặc môi trường ghi `BLOCKED`.

### Dự toán mẫu và hàng đợi

Chạy `python research/experiments/check_review.py` từ gốc. [Mã tính lại](../../research/experiments/check_review.py) dùng hệ số chuẩn làm tròn trong báo cáo. Các tính toán giả định độc lập, chưa hiệu chỉnh cụm, nhiều phép thử và thiếu nhãn.

| Đích | Kết quả tính lại | Hệ quả cho WP13 |
|---|---|---|
| 100 APP dương, recall 80% | Nửa độ rộng xấp xỉ 95% là 1,96 × √(0,8 × 0,2 / 100) = 7,84 điểm % | Một triệu attempts dùng tạo tải không bảo đảm một triệu ý định độc lập trong test. |
| Chênh dự kiến 5 điểm %, cần vượt 3 điểm %, lực 80% | Với tỷ lệ bất đồng q, n ≈ (1,96 + 0,842)² × (q − 0,05²) / 0,02². q 10% cần 1.914 dương, q 20% cần 3.877 | 100 APP/triệu cho kỳ vọng 19,14 triệu ý định có nhãn ở trường hợp đầu. Mô phỏng lại theo cụm, tỷ lệ mất nhãn, trọng số và sai số trên dev rồi mới chốt. |
| Không thấy lỗi giữ nhầm | Cận trên một phía 95% bằng 1 − 0,05^(1/n). Dưới 1/100.000 cần ít nhất 299.572 lệnh hợp lệ | Không thay kiểm thử bất biến bằng tỷ lệ ước lượng. |
| Hai nhóm, lực 80% | 20% xuống 15%, hai phía 5% cần khoảng 906 người/nhánh. Hoàn tất hợp lệ 95%, biên 1 điểm %, một phía 5% cần 5.876/nhánh | Đây là số người có kết quả cho từng tiêu chí. Tính lại phân bổ nhiệm vụ, rút lui và nhiều nhánh. Mẫu tổn thất tiền cần phân phối riêng. |

Với recall 80%, 100 APP/triệu và FPR 0,1%, kỳ vọng 80 đúng và 999,9 nhầm, precision 7,41%. Để đạt 50% cần FPR ≤80/999.900 ≈ 0,0080% nếu vẫn giữ recall. Sáu hàng gốc tái lập với precision lần lượt 2,34 / 0,79 / 7,41 / 44,45 / 44,47 / 88,90%. Không chọn theo accuracy. Đếm riêng đánh dấu, hiển thị, duyệt, HOLD và DENY sai.

Nếu 200 RPS đều là ý định mới, 10% cảnh báo sang duyệt, 6 phút/ca và 80% thời gian hữu dụng, 777,53 cảnh báo/giờ cần 10 người cho tải trung bình. Bốn người xử lý 32 ca/giờ, tồn tăng 45,75 ca/giờ, trần chuyển duyệt khoảng 4,12%. Đây không phải cam kết chờ. WP08/13 phát lại theo phút, ca khó, nghỉ, đổi ca và burst. Đo p95 chờ, quá hạn và ca già nhất từng mức ưu tiên. Khi quá tải chỉ dùng phương án đã duyệt hoặc hết hạn an toàn, không tự duyệt.

## 5. Hiệu quả kinh doanh và chi phí

**Replay** theo §16.4 trên cùng H và mỗi ý định APP đã xác minh. Cộng số tiền nhân với chỉ báo đã ghi sổ ở đối chứng trừ chỉ báo ở ứng viên. Giữ giá trị âm, tách tránh được và phát sinh thêm, báo biên cho kết quả chưa rõ. Đây là thay đổi giá trị ghi sổ mô phỏng. Ví dụ, chặn thêm 10 triệu nhưng để lọt thêm 6 triệu cho chênh lệch +4 triệu. Tách hủy, hết hạn, bỏ sót và HOLD chưa rõ. Không tính lệnh còn chờ là đã ngăn được. Để đo tổn thất thực, trừ thu hồi, theo dõi chuyển lại cùng người, đổi người và đổi kênh nếu có quyền. Báo phần không quan sát và độ nhạy. Bồi hoàn giữa người trả và tổ chức thay đổi phân bổ thiệt hại, tránh cộng hai lần.

**Nếu có nghiên cứu thật được duyệt riêng**, chỉ phân bổ phần bảo vệ bổ sung. Đo theo nhóm gán ban đầu kể cả người không dùng tính năng. Khóa đơn vị, cửa sổ, giá trị dự định trước tiếp xúc, xử lý lệnh lặp và nhiễu giữa nhóm. Báo thiệt hại ròng theo người được gán, trên triệu ý định đủ điều kiện xác định trước can thiệp và trên một triệu đồng giá trị dự định tương ứng. Không chia cho số đã chuyển sau can thiệp. Dùng khoảng tin cậy theo cụm, báo cả tổng và độ nhạy bỏ từng ca lớn.

**Minh họa mỗi triệu ý định/tháng, triệu đồng.** F là số APP, host bỏ sót 50%, c là tỷ lệ có ngữ cảnh đúng hạn trong phần sót, r là tỷ lệ phát hiện thêm khi có ngữ cảnh. D = F × 0,5 × c × r. Với a là xác suất dừng tăng thêm, d là tỷ lệ chuyển lại, L là thiệt hại ròng mỗi ca và s là tỷ phần tổ chức chịu, V = D × a × (1 − d) × L. Ròng bên mua = s × V + tiết kiệm đã kiểm chứng − chi phí tăng thêm. Đây là mô hình minh họa, chưa tính lỗi mới của ứng viên. Khi quyết định đầu tư dùng chênh lệch hai chiều đã đo.

| Kịch bản | F / c / r | a / d / L / s | D | V | s × V | Ròng nếu chi 13,6 |
|---|---|---|---:|---:|---:|---:|
| Thấp | 100 / 5% / 40% | 25% / 20% / 3 / 10% | 1 | 0,60 | 0,06 | −13,54 |
| Cơ sở | 500 / 10% / 60% | 50% / 20% / 5 / 20% | 15 | 30,00 | 6,00 | −7,60 |
| Cao | 1.000 / 20% / 60% | 60% / 10% / 8 / 30% | 60 | 259,20 | 77,76 | +64,16 |

- 13,6 gồm xử lý và retry 3, tích hợp và bảo trì 4, duyệt 300 ca 4,5, hỗ trợ 100 yêu cầu 1,2 và mất đóng góp 90 lệnh hợp lệ 0,9. Tương ứng 13.600 đồng/1.000 ý định, 15.000 trực tiếp/ca duyệt, 45.333 toàn phần/ca và 56.667/ca đúng nếu đúng 240 ca. Ghi mọi chi phí lỗi. Tách giả định tháng khỏi tải liên tục mục 4.
- Cơ sở tăng từ 50 lên 53% recall, kỳ vọng 6 ca tránh mất tiền, vẫn âm. Giữ biến khác cần s ≈45,33%, hoặc 34 phát hiện thêm với c ≈22,67%, hoặc tiết kiệm thực 50,7 giờ ở 150.000 đồng/giờ. Nếu c chỉ 5%, dù r bằng 100% chỉ có 12,5 phát hiện kỳ vọng. Giảm nửa chi xử lý vẫn âm 6,1. Gấp đôi duyệt âm 12,1. Tăng độ phủ phải tính lại chi phí.
- Trần **tổng** chi phí cơ sở là 6 đồng/ý định. Trần phí mua bằng lợi ích bên mua cộng tiết kiệm thực trừ chi khác còn phải chịu, loại chi phí được phí bán thay thế. Phía bán phải trừ hạ tầng, triển khai, hỗ trợ, bảo mật, tuân thủ và chi phí phục vụ theo tải để có biên đóng góp. Chưa biết giá, thời hạn hợp đồng, phân bổ trách nhiệm và chi phí thu hút khách. Chưa thể kết luận hoàn vốn hoặc định giá.

## 6. Trình tự thực hiện và khoảng cách tới vận hành thật

| Thứ tự theo [02](02-delivery.md) và §18.2 | Đầu ra để đi tiếp |
|---|---|
| 1 · WP02 sau A, song song WP03/13/14 | Dùng hợp đồng đã sửa. Core thử hai tenant trùng UUID, mở sổ cân bằng, tạo intent đúng quyền, chống lặp và tra cứu sau mất phản hồi. Chưa có quyết định hợp lệ thì không ghi sổ. WP03 sinh dev tái lập, WP13 chuẩn bị split và tính lực, WP14 tách telemetry, CI và thử tương thích host. |
| 2 · B | WP02/04/05/11/12 làm lát cắt tài chính cùng fixture WP03 và review WP08. WP10 có thể nối sớm. Chạy đủ ALLOW, WARN, STEP_UP, HOLD, DENY và retry, đua quyền, thu hồi, số dư và đối soát. Lỗi bất biến chặn mở rộng. |
| 3 · C và D | Chuẩn bị song song sau A theo đầu vào. C dùng WP03/05/06/07/11/13 cho B, M, P và nhãn. D dùng WP08/09 với WP06/07/11/12 cho điều tra thủ công và tác tử. Hoàn tất WP10 và chạy lại phần bị ảnh hưởng khi đổi chính sách, mô hình hay nguồn. |
| 4 · E | Đóng WP05–12, sau đó WP13 đủ L1–L7, WP14 và WP15 theo thứ tự. Đủ A–D, toàn bộ WP, WF-01–10, demo CPU, UX, host giả lập, truy vết, diễn tập và hồ sơ đúng bản dựng. |
| 5 · Sau E, chặn mặc định | Quyết định Pilot Candidate riêng. Đủ hồ sơ pháp lý, quyền dữ liệu, bảo mật và đánh giá rủi ro mô hình độc lập, đối tác, trách nhiệm, ngân sách, bằng chứng người dùng và vận hành. Chỉ khi có phép mới shadow không tác động, sau đó duyệt riêng thử phần bảo vệ bổ sung, mở dần và đánh giá trước từng lần tăng. Không tự động chuyển sang production. |

**Khoảng cách kỹ thuật.** Tách đường quyết định đồng bộ, điều tra bất đồng bộ và học/quản trị theo [kiến trúc](../architecture/README.md). Host sở hữu quyết định và sổ thật. Core sandbox là nơi duy nhất thực thi tiền mô phỏng. Không chờ LLM/OCR trên đường ghi sổ. Ràng buộc trách nhiệm, timeout, replay, tra trạng thái, khiếu nại và đối soát bằng thỏa thuận. Giữ ngân sách toàn run 5/30/60 giây và trần công cụ, token, retry, verifier theo 04 §2. Thiếu giá hoặc trần thì tắt đường LLM.

**Khoảng cách vận hành.** Theo [22 NFR](../runbooks/slo-map.yaml), công bố cấu hình, tải, cache nguội/ấm, thời gian và histogram gồm lỗi. Đo đồng thời 200 RPS, 1.000 sự kiện/giây ≥15 phút sau làm nóng trên nền 1 triệu attempts và 50.000 tài khoản. Risk HTTP p95/p99 ≤100/250 ms, hạn 250 ms. Tạo và đánh giá p95 ≤400 ms, ghi sổ ≤300 ms. Kiểm lag, sửa projection, SLI và trải nghiệm theo §17. Thử 32 yêu cầu đồng thời, RTO tiến trình ≤60 giây với RPO 0 khi DB bền vững, mất kho mô phỏng RPO ≤15 phút và RTO ≤30 phút. Kiểm xóa online đủ điều kiện ≤24 giờ tách khỏi hết hạn backup. Kiểm bàn phím, trình đọc màn hình, tác vụ ≥90% với người đồng ý. Mốc 10 phút duyệt, HOLD 30 phút và quyết định thường 120 giây là cấu hình minh họa. Tất cả còn cần đo.

**Diễn tập bắt buộc trước mở rộng**

| Sự cố | Chủ trì và điều kiện phục hồi |
|---|---|
| Mất phản hồi sau ghi sổ | Core tra theo tham chiếu, kiểm quyền, replay đúng biên nhận và chứng minh đúng một giao dịch cân bằng. |
| Gỡ bằng chứng sau duyệt | Core/Data vô hiệu nguyên tử quyết định và grant, giữ hạn cũ, liệt kê bản chiếu cần sửa. |
| Gắn sai tài khoản bán hàng lớn | Fraud Ops tách liên kết, dừng lan nhãn, rà từng lệnh, chứng minh thông báo và khiếu nại. |
| Risk chậm, đồ thị cũ hoặc thiếu nguồn | Risk/SRE thử từng lỗi, dùng fallback được duyệt hoặc retry. Không lưu được trả 503 và tra cứu. |
| Cảnh báo tăng đột biến | Chủ policy dừng canary, so cùng tải, khôi phục digest đã duyệt theo K3, đánh giá lại lệnh chờ. |
| Đổi ca, tác tử mất quyền hoặc timeout | Investigation kiểm lại quyền lúc đọc và công bố, dừng tác vụ mất quyền, chỉ rõ phần thiếu và tiếp quản thủ công. |
| Khôi phục bản sao cũ | SRE/Data/Finance chặn phục vụ tới khi phát lại thu hồi và xóa, kiểm quyền, đối soát và xử lý trạng thái chưa rõ. Ghi thời gian và dữ liệu thiếu. |

Khi vi phạm quyền, tiền, dữ liệu hoặc ngưỡng thiệt hại đã khóa, chủ trực dừng phần bổ sung, quay về luồng host đã duyệt, giữ kiểm soát bắt buộc, bảo toàn log tối thiểu và đối soát. Chỉ tiếp tục sau khắc phục, chạy lại phạm vi ảnh hưởng và phê duyệt độc lập. Trước production cần SLA, nhân sự trực, runbook, thử phục hồi thực tế và xác nhận [hồ sơ Việt Nam](07-sources.md) tại ngày phát hành.

### Nhánh xác minh thương mại tùy điều kiện

Product và Fraud Lead có thể chuẩn bị song song đợt 10 ngày. Ngày 1–3 đề xuất 2 chủ ngân sách, 3 điều tra viên, 2 hỗ trợ và 1 kỹ sư tích hợp. Ngày 4–6 xin số tổng hợp được phép cho kỳ đủ chín, ví dụ 90 ngày, gồm ý định, người nhận mới, APP còn sót, độ phủ, thiệt hại, thu hồi, chi phí và thời gian. Ngày 7–8 dùng 20 ca tự tạo hoặc bản dựng lại đã được phép để phát hiện ma sát B/C. Ngày 9–10 thay giả định bằng khoảng số và xác nhận trần chi, chủ dữ liệu và tiêu chí mua. Không nhận dữ liệu cá nhân hay bản ghi giao dịch thật trong sandbox. Chưa liên hệ đối tác hoặc xác nhận nhu cầu.

Nếu thiếu người giữ ngân sách, quyền hoặc ca lọt có ngữ cảnh đúng lúc, dừng chi thương mại cho nhánh trực tuyến và kiểm tra nhu cầu điều tra riêng. Nếu B thắng A nhưng C không vượt B, ưu tiên B và giữ kết quả âm của C. Nếu quá tải, hại giao dịch hợp lệ, lợi ích chỉ dương khi giả định quyền liên ngân hàng chưa có hoặc bên mua vẫn âm, không mở rộng. Chỉ đề xuất thử có kiểm soát khi còn giá trị tăng thêm sau chi phí, đủ bảo vệ người dùng và mọi điều kiện ngoài sandbox đã đóng. Các mốc này không bỏ challenger, hành trình hay cổng nào.
