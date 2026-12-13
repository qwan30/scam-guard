# Sentinel AI — Product-First End-to-End Specification

> **Product:** Financial Scam Prevention & Investigation Platform  
> **Version:** 1.2 — Product-first revision of v1.1 | **Date:** 2026-12-13  
> **Status:** Proposed product and engineering specification; UI/visual design **NOT DECIDED**.  
> **Repository (retained):** `sentinel-fraud-intelligence` | **Language:** Vietnamese + English engineering terms.  
> **Environment:** Independent fintech sandbox, synthetic transactions, no actual MoMo data or integration.

**Nguyên tắc:** Mọi chức năng phải trả lời được: ai cần nó, họ đang gặp vấn đề gì, họ sẽ thực hiện hành động nào tốt hơn nhờ nó, và làm sao kiểm chứng giá trị đó. Công nghệ và UI phục vụ nghiệp vụ, không quyết định phạm vi sản phẩm.

Bản 1.2 giữ mục tiêu build end-to-end, không cắt xuống MVP. Phần chính là product contract; phụ lục kỹ thuật bảo toàn các hợp đồng triển khai cần thiết từ v1.1. Đã bỏ toàn bộ quyết định visual style, thư viện UI reference, màu sắc, kích thước layout và yêu cầu sao chép dashboard. Các quyết định mới về queue, grouping và truy vấn ở quy mô lớn là **đề xuất cần kiểm thử**, không phải UI đã duyệt. Các nguồn nghiên cứu giữ nguyên provenance từ v1.1, chưa được kiểm chứng lại trong lần sửa này. Không có số liệu hiệu quả sản phẩm đã đo.

## 0. Product definition — Dự án giải quyết bài toán gì?

### 0.1 Vấn đề trung tâm

Một người dùng ví điện tử nhận yêu cầu chuyển tiền từ một bên tự xưng đáng tin cậy. Họ đăng nhập đúng, tự nhập số tiền và tự xác nhận. Hệ thống xác thực thông thường có thể biết chính chủ đang giao dịch nhưng không nhất thiết biết người đó đang bị lừa. Đây là **Authorized Push Payment (APP) scam**. Nếu chỉ phát hiện sau khi ghi sổ, cơ hội can thiệp trước tổn thất đã qua.

Mặt khác, một đội chống gian lận phải kiểm tra nhiều giao dịch, báo cáo và mối liên hệ giữa tài khoản. Họ không thể đọc từng giao dịch, mở toàn bộ đồ thị mạng lưới hay chờ AI tự đưa ra kết luận. Họ cần biết vụ việc nào cần chú ý, tại sao, bằng chứng có đáng tin không, và hành động tiếp theo là gì. Các vấn đề này có thể xảy ra đồng thời: ngăn chặn một giao dịch trước khi chuyển tiền và điều tra dấu hiệu của nhiều vụ việc liên quan.

### 0.2 Product promise

**Giúp người dùng ra quyết định chuyển tiền an toàn hơn, và giúp đội chống gian lận tập trung vào những vụ việc đáng điều tra, với bằng chứng có thể kiểm tra và cơ chế can thiệp trước ghi sổ.**

> Detect suspicious intent → understand the evidence → intervene before payment → investigate related cases → learn from verified outcomes.

Sentinel không phải một dashboard phân tích số liệu đơn thuần, ứng dụng chatbot tư vấn chung, công cụ vẽ graph toàn bộ giao dịch, hay một ví điện tử hoàn chỉnh. Nó là lớp hỗ trợ quyết định chống lừa đảo kết nối người dùng cuối, hệ thống thanh toán và chuyên viên điều tra. Ví sandbox chỉ là môi trường thực thi để chứng minh quyết định có tác dụng lên trạng thái giao dịch thật trong mô phỏng.

### 0.3 Ba nhóm giá trị sản phẩm

| Nhóm giá trị | Người hưởng lợi | Điều phải chứng minh |
|---|---|---|
| Prevention | Người chuyển tiền | Nhận được cảnh báo đúng ngữ cảnh và hành động xác minh, có thể dừng lệnh chưa ghi sổ; giao dịch hợp lệ vẫn hoàn thành |
| Investigation at scale | Fraud Analyst / Reviewer | Từ lượng giao dịch lớn, tìm đúng vụ việc, hiểu các liên hệ, kiểm chứng nguồn, ra quyết định có audit |
| Risk operations | Fintech / Risk Engineer | Tích hợp risk gate nhất quán, kiểm soát false positives, review workload, latency và rollback; chứng minh hiệu quả so baseline |

### 0.4 Phạm vi vấn đề và giới hạn cam kết

- **APP scam là trọng tâm.** ATO (account takeover) và suspicious recipient là tín hiệu/nghiệp vụ hỗ trợ. AML là benchmark graph riêng, không đồng nhất với APP; merchant/card fraud không thuộc core. Tranh chấp dân sự không tự động là fraud.
- Sentinel không chứng minh danh tính tội phạm, không đảm bảo một giao dịch là an toàn, không tự động đóng tài khoản, không hứa hoàn tiền đã chuyển. Không có dữ liệu thật, không có quyền truy cập MoMo/SIMO hoặc ngân hàng. Không đọc lén SMS, thông báo, danh bạ, clipboard, cuộc gọi hoặc màn hình.
- Định vị là đề xuất độc lập dựa trên bối cảnh công khai trong v1.1, không khẳng định các fintech hiện chưa có chức năng tương tự. Các giả thuyết về nhu cầu và lợi ích phải được đánh giá, không phải kết quả khảo sát người dùng đã thực hiện.

## 1. Người dùng, công việc và tiêu chí thành công

| Persona | Tình huống / Job-to-be-done | Quyết định cần hỗ trợ | Kết quả mong muốn |
|---|---|---|---|
| Consumer — người chuyển tiền | Có yêu cầu thanh toán đáng ngờ, không biết nên tin ai | Có nên tiếp tục, dừng, xác minh qua đâu? | Hiểu lý do, hành động được, ít bị làm phiền khi giao dịch bình thường |
| Fraud Analyst — người vận hành chính | Queue nhiều alert và report, cần chọn vụ việc | Điều tra case nào trước, nguồn nào đáng tin, còn thiếu gì? | Ít tìm kiếm thủ công, ít trùng case, có evidence và timeline rõ |
| Senior Reviewer | Cần quyết định về một giao dịch đang giữ hoặc khiếu nại | Phê duyệt release/deny hay cần thêm xác minh? | Có căn cứ, phân quyền, audit, tránh quyết định tùy tiện |
| Risk Engineer / Risk Approver | Chính sách đang tạo quá nhiều cảnh báo hoặc bỏ sót | Điều chỉnh ngưỡng/policy/model nào, có regression không? | Đo trade-off theo cùng workload, có preview/approval/rollback |
| Integration Developer | Tích hợp luồng thanh toán với risk engine | Khi nào được commit, khi timeout xử lý thế nào? | API rõ ràng, idempotent, không bypass policy |
| ML Engineer / Lab Operator | Cần đánh giá mô hình và độ tin cậy | Tín hiệu mới có cải thiện kết quả không? | Thí nghiệm tái lập, không leakage, số liệu thật từ sandbox |

**Phân biệt:** Consumer là người hưởng lợi trực tiếp; Fraud Analyst và Reviewer là người vận hành sản phẩm nghiệp vụ; fintech/risk team là bên tích hợp và chịu trách nhiệm chính sách. Lab là công cụ kiểm chứng, không phải persona khách hàng cuối.

## 2. Bài toán → chức năng → giá trị → bằng chứng nghiệm thu

| ID | Bài toán / pain point | Product capability | Giá trị và cách kiểm chứng |
|---|---|---|---|
| BP-01 | Xác thực đúng vẫn có thể chuyển tiền vì bị lừa | Pre-payment risk gate kết hợp hành vi, người nhận và bằng chứng tự nguyện | So với rules-only/transaction-only, đo khả năng phát hiện trên cùng tập APP mô phỏng và cùng false-positive budget; no commit bypass |
| BP-02 | Người dùng không biết nội dung đáng ngờ có vấn đề ở đâu | Scam Check cho text, ảnh, QR/link; giải thích dựa vào evidence và hướng dẫn xác minh | Người dùng xác định được điều cần kiểm tra, có thể hủy hoặc tiếp tục đúng policy; không khẳng định SAFE |
| BP-03 | Cảnh báo chung chung gây mệt mỏi, làm phiền khách hợp lệ | Context-aware intervention ALLOW/WARN/STEP_UP/HOLD/DENY | So cảnh báo ngữ cảnh với generic warning; đo hiểu đúng, friction, completion của giao dịch hợp lệ |
| BP-04 | Nhiều giao dịch/alert vượt khả năng xem thủ công | Risk-driven triage, queue, group/correlate alerts, ưu tiên theo tác động và SLA | Đo số case/review budget, alert-to-case ratio, queue aging, độ chính xác khi grouping và vụ việc bỏ sót |
| BP-05 | Các vụ việc liên quan nhưng bằng chứng phân tán | Temporal relationship search, aggregate, bounded expansion, timeline | Analyst trả lời được ai liên quan, quan hệ qua nguồn nào, khi nào; truy vấn không cần tải toàn mạng; không suy tội từ liên hệ |
| BP-06 | Analyst mất thời gian thu thập và tóm tắt chứng cứ | Bounded AI Investigator đọc theo case, dẫn nguồn, phản chứng và unknowns | So manual vs AI-assisted trên cùng case pack, đo triage time, evidence completeness, citation support và disposition correctness |
| BP-07 | Báo cáo sai hoặc thông tin cũ có thể làm hại người nhận hợp lệ | Report verification, provenance, expiry, revocation, appeal, dual control | Report chưa xác minh không hard-deny; tag thu hồi/hết hạn không tác động tương lai; mọi quyết định nhạy cảm có người phê duyệt |
| BP-08 | Risk system gặp lỗi có thể chặn nhầm hoặc cho lọt giao dịch | Explicit degraded policy, exact-intent authorization, idempotent ledger | Fault tests không bypass, không ghi sổ lặp, không hiển thị thành công khi chưa xác nhận; người dùng có hướng xử lý rõ |
| BP-09 | Không biết hệ thống AI có đáng dùng hơn rule đơn giản không | Evaluation, replay, version governance, drift & rollback | Baseline/ablation đo trên forward-time split; chỉ promote khi cải thiện đủ hữu ích và không vượt budget; công bố cả kết quả âm |

**Quy tắc scope:** một yêu cầu mới chỉ vào core nếu liên kết được với BP-01–BP-09, có user action hoặc outcome rõ, và có acceptance test. Một framework, model, chart hoặc màn hình không tự nó là feature nghiệp vụ.

## 3. Phạm vi sản phẩm hoàn chỉnh

Bốn capability domains được giữ để nối end-to-end, không mặc định phải là bốn ứng dụng hoặc bốn dashboard riêng biệt.

| Domain | Core capabilities | Không mở rộng thành |
|---|---|---|
| Protect | Kiểm tra dấu hiệu lừa đảo, pre-transfer protection, cảnh báo và xác minh, hủy/hold/review, report/appeal, quyền dữ liệu | Super-app hoặc ví thật; giám sát nền; chẩn đoán mọi loại scam |
| Risk | Đánh giá giao dịch, policy action, feature freshness, authorization, recipient intelligence, version/rollback, API tích hợp | Hệ thống thanh toán thực, bộ công cụ AML đầy đủ, công cụ tự phong tỏa tài khoản |
| Investigate | Prioritized queue, case correlation, tìm kiếm liên hệ, timeline/evidence, AI-assisted triage, review/disposition, báo cáo có audit | Graph toàn mạng, SOC dashboard trang trí, agent tự ra quyết định |
| Lab | Simulator, temporal datasets, model evaluation, replay, reliability và reproducible evidence | Sản phẩm dashboard ML riêng hoặc lý do để thêm nhiều model/framework không cần thiết |

**In scope:** text/screenshot/QR/link tự nguyện; wallet sandbox; multi-tenant synthetic transactions; evidence-aware risk; case lifecycle; verified report/tag lifecycle; model/policy lifecycle; security/privacy; reliability; developer contracts; benchmark và end-to-end demo.

**Conditional advanced:** audio có consent và quyền hợp lệ; external reputation adapter có license; cross-PSP chỉ mô phỏng; GNN online chỉ khi thắng baseline; optional infrastructure scaling sau đo đạc. Không yêu cầu Kubernetes, nhiều microservice hay multi-agent để release. Graph analytics core vẫn có giá trị kể cả khi không deploy GNN.

**Out of scope:** real money, banking integration, SIMO/MoMo access, hoàn tiền thật, automatic account freeze, sinh trắc học/deepfake detector, background monitoring, private-message crawling, AML compliance engine, public suspect lists, auto-label từ AI hoặc report chưa xác minh, truy cập URL nghi ngờ trực tiếp. Không đưa feature thật vào repo nếu chưa có quyền dữ liệu và legal/privacy review.

## 4. Core workflows — Người dùng thực sự làm được gì?

Các ví dụ dùng số tiền và tình huống giả lập, không mô tả sự kiện thật. Mỗi workflow cần kết nối dữ liệu → quyết định → hành động → outcome, không chỉ trả risk score.

### WF-01. Người dùng kiểm tra yêu cầu chuyển tiền trước khi trả tiền (BP-01, BP-02, BP-03)

**Ví dụ:** Người dùng nhận yêu cầu chuyển 5.000.000 VND từ một người tự xưng là nhân viên hỗ trợ; họ thấy có dấu hiệu đáng ngờ.

1. User chủ động dán nội dung hoặc chia sẻ screenshot có consent. Không bắt buộc cung cấp evidence để chuyển tiền bình thường. Hệ thống tiếp nhận, kiểm tra file, redaction và xử lý bất đồng bộ.
2. Scam Check trả `SUSPICIOUS`, `UNCERTAIN` hoặc `NO_OBVIOUS_SIGNALS`, chỉ rõ nội dung nào hỗ trợ nhận định và điều còn chưa biết. Gợi ý xác minh thông qua kênh chính thức do người dùng tự tìm; không dùng đường dẫn đáng ngờ làm kênh xác minh.
3. User tạo transfer intent (người nhận, số tiền, tiền tệ) và có thể liên kết evidence đã sẵn sàng. Ledger chưa ghi sổ.
4. Risk gate đánh giá giao dịch với dữ liệu được phép có tại thời điểm quyết định. Policy đưa action và lý do phù hợp cho người dùng.
5. User hủy, xác minh độc lập, xác nhận cảnh báo, hoặc thực hiện step-up khi policy cho phép; nếu HOLD thì tạo case review. DENY từ chối intent hiện tại theo policy.
6. Chỉ commit sau quyết định và xác nhận đúng intent, còn hiệu lực; thay đổi số tiền/người nhận/evidence liên quan hoặc version yêu cầu reevaluate. Nếu hủy/expired, không có bút toán.

**Output người dùng:** lý do dễ hiểu, bước xử lý cụ thể, trạng thái giao dịch và biên nhận nếu posted. Không hiển thị exact risk threshold, raw graph hoặc internal score.

**Nghiệm thu:** người dùng hủy được lệnh chưa ghi sổ; evidence thiếu/chậm không gây chờ vô hạn; nếu evidence không đủ thì nói rõ uncertainty; không suy diễn đã cứu 5 triệu chỉ vì giao dịch bị hủy.

### WF-02. Chuyển tiền bình thường và xử lý tình huống mơ hồ (BP-01, BP-03, BP-08)

**Ví dụ:** Người dùng chuyển 5.000.000 VND cho chủ nhà mới, không upload evidence. Người nhận mới hoặc giá trị lớn đơn lẻ không chứng minh scam.

- Risk gate vẫn chạy với tín hiệu hiện có; nếu không cần can thiệp thì `ALLOW` và user xác nhận bình thường. Nếu một nguồn thiếu/stale, ghi nhận data quality và chạy fallback được phê duyệt; không đánh đồng missing với fraud hoặc safe.
- Nếu cần xác minh thêm, giải thích điều phải kiểm tra. Step-up xác minh danh tính không tự động chứng minh APP an toàn. Một cảnh báo không đồng nghĩa đã kết luận người nhận lừa đảo.
- Trường hợp hold sai, user có thể hủy hoặc yêu cầu review; hiển thị thời hạn/trạng thái. Release qua human review phải trở lại fresh risk evaluation, không tự động POSTED.
- Nếu retry sau mất phản hồi, trả đúng trạng thái/receipt đã lưu; không gửi tiền lần hai.

**Nghiệm thu:** một giao dịch hợp lệ hoàn thành, một cảnh báo được xử lý đúng, một lỗi được phục hồi; mọi nhánh đúng state machine. Tỷ lệ cản trở giao dịch hợp lệ là metric bắt buộc bên cạnh recall fraud.

### WF-03. Từ luồng giao dịch lớn đến danh sách vụ việc cần ưu tiên (BP-04)

**Ví dụ:** Trong benchmark có 1.000.000 attempted transfers trong 90 ngày giả lập. Analyst không thể xem một triệu dòng hay node.

1. Risk engine xử lý từng intent trong thời gian thực, lưu decision, reason, data freshness và version; event pipeline cập nhật aggregate lịch sử.
2. Chỉ alert/report/decision thỏa escalation policy mới vào triage. HOLD phải có case liên kết; quyết định DENY và warning được theo dõi/escalate theo policy. Tất cả intent có thể truy vết dù không có case.
3. Correlation service phát hiện các alert trùng hoặc có liên hệ đủ rõ theo tenant, khoảng thời gian và quan hệ được phép. Group có lý do, nguồn, khoảng thời gian, mức uncertainty, counts và amount aggregate rõ nghĩa. Dedup theo identity/version; không merge vụ việc chỉ do cùng một thuộc tính yếu.
4. Analyst xem queue với priority, SLA, affected intents, evidence readiness, status và assignee; lọc theo khoảng thời gian, action, case status, recipient hoặc campaign hypothesis. Từng group mở được thành các case/transaction gốc.
5. Analyst assign, inspect, split/merge có audit theo quyền, hoặc đánh dấu không đủ căn cứ. Case nhiều lệnh HOLD giữ resolution riêng cho từng intent. Không bulk release/deny chỉ vì cùng group.
6. Reviewer xử lý case ưu tiên, hệ thống update queue aging và outcome; nhóm chưa kiểm tra không bị mất vì capacity limit.

**Nghiệm thu:** trên fixture 1M attempted transfers, queue không truy vấn toàn bộ client-side; số alert/case/transaction có denominator và drilldown khớp. Không tạo duplicate case khi event replay; có test nhóm đúng, nhóm nhầm, tách nhóm, late event, unauthorized access. Đo review workload và missed-positive rate trên ground truth tách biệt.

### WF-04. Điều tra một vụ việc và liên hệ với các vụ khác (BP-05, BP-06, BP-07)

**Ví dụ:** Một giao dịch đang HOLD có evidence đáng ngờ, và người nhận có một số quan hệ giao dịch đã quan sát được trong lịch sử sandbox. Analyst cần xác minh liệu có liên quan tới báo cáo đã kiểm duyệt không.

1. Mở case và xác định intent, action, reason codes, timestamp, model/policy version, owner, SLA và tình trạng evidence.
2. Kiểm tra timeline theo thời gian thực tế và thời điểm dữ liệu sẵn sàng; phân biệt dữ kiện có trước quyết định với dữ liệu đến sau.
3. Truy vấn một entity/recipient hoặc nhóm liên hệ đã chọn; trả tổng hợp trước, chi tiết có phân trang. Mở các liên hệ liên quan case trong giới hạn thời gian/scope; graph là một biểu diễn tùy chọn, không cần để hoàn thành nghiệp vụ.
4. AI Investigator đọc nguồn được cấp quyền, trả bản tóm tắt, hypotheses, source references, counter-evidence, unknowns, next steps. Mọi kết luận cần được kiểm tra, AI chỉ đọc.
5. Analyst xác minh nguồn, phân loại `suspected`, `verified`, `dismissed` hoặc `inconclusive` theo taxonomy nghiệp vụ; đây là assessment, không đồng nhất với trạng thái workflow hoặc nhãn train. Yêu cầu reviewer phê duyệt action nhạy cảm.
6. Reviewer ghi lý do, approve/reject trong scope. Release trở về EVALUATING; user nhận trạng thái phù hợp. Nhãn chỉ được xuất khi đủ nguồn, có maturity, correction và provenance.

**Nghiệm thu:** Analyst tìm được transaction/evidence gốc từ summary; điều tra được bằng table/timeline nếu graph không có; không gộp inferred link thành observed fact; không truy cập case khác tenant; AI không tự xử lý tiền/đóng case. Reviewer có thể chọn inconclusive khi thiếu chứng cứ.

### WF-05. Báo cáo, khiếu nại và sửa thông tin sai (BP-07)

- Consumer báo cáo tương tác/giao dịch thuộc phạm vi của mình, có evidence tùy chọn; nhận receipt, tra trạng thái và gửi correction/appeal. Nếu giao dịch đã POSTED, case hỗ trợ ghi nhận/xác minh chứ không hứa đảo giao dịch hay hoàn tiền.
- Report vào RECEIVED → TRIAGED → VERIFIED / REJECTED / INCONCLUSIVE, có thể REVOKED. Analyst dedup, kiểm chứng nguồn và conflict; không tự biến report thành nhãn fraud.
- Risk tag ghi source, status, scope, confidence, issued_at, expires_at, reviewer. Tag hết hạn/thu hồi không còn hiệu lực cho quyết định mới. Lịch sử decision cũ vẫn truy vết được.
- Review/appeal có kết quả và audit phù hợp, không công bố danh tính người bị nghi ngờ.

### WF-06. Tổ chức đánh giá chất lượng chính sách và cải tiến hệ thống (BP-08, BP-09)

Risk Engineer xem kết quả theo cohort, model/policy version, alert volume, review capacity, false intervention, latency và maturity. Chạy replay trên dataset đã đóng băng; so rules-only, tabular, graph/evidence variants trong cùng test setup. Preview policy → approval tách vai trò → shadow/canary → active/rollback. Không tự promote GNN vì kiến trúc phức tạp hay tự retrain vì drift. Khi dependency lỗi, áp dụng degraded policy rõ ràng, không silent allow; re-evaluate trước commit. Lab lưu seed, manifest, checksums, metrics và limitations.

### 4.1 Policy actions — Ý nghĩa đối với người dùng

| Action | Ý nghĩa nghiệp vụ | User / operator next step | Kết quả tiền |
|---|---|---|---|
| ALLOW | Không cần can thiệp theo policy hiện tại | Xác nhận giao dịch bình thường | Chỉ posted sau commit hợp lệ |
| WARN | Có dấu hiệu cần xem xét | Kiểm tra độc lập, hủy hoặc xác nhận cảnh báo nếu được phép | Chưa chuyển tiền khi chỉ nhận cảnh báo |
| STEP_UP | Cần xác minh bổ sung | Hoàn tất yêu cầu, đánh giá lại nếu cần | Chưa posted khi chưa đủ điều kiện |
| HOLD | Tạm giữ intent để kiểm tra | Xem trạng thái, hủy hoặc chờ reviewer xử lý trong thời hạn | Không posted; không auto-release |
| DENY | Policy từ chối intent hiện tại | Giải thích chung, review/appeal nếu phù hợp | Không posted; không phong tỏa tài khoản ngoài sandbox |

## 5. Điều tra ở quy mô lớn — Không vẽ toàn bộ giao dịch thành graph

### 5.1 Mô hình truy cập thông tin (functional contract, không phải layout)

```mermaid
flowchart TD
    T[All attempted transfers and reports] --> R[Risk evaluation and escalation]
    R --> O[Recorded decisions and authorized search]
    R --> A[Actionable alerts and review cases]
    A --> C[Deduplicate and correlate with provenance]
    C --> Q[Prioritized case queue]
    Q --> I[Case detail and evidence timeline]
    I --> E[Scoped entity or relationship query]
    E --> D[Aggregate first, limited details on demand]
    I --> H[Human review and disposition]
    H --> L[Verified outcome and learning]
```

| Cấp truy cập | Dữ liệu cần có | Câu hỏi nghiệp vụ | Hành động |
|---|---|---|---|
| Population summary | Counts, distinct intent/recipient, amount aggregates, action distribution, backlog, freshness, filters | Vùng nào cần chú ý? | Lọc hoặc truy vấn tập vụ việc |
| Prioritized queue | Case/group, priority, SLA, affected items, reasons, evidence state, status/owner | Case nào cần làm trước? | Assign, mở case, lọc, xem backlog |
| Case investigation | Selected intent(s), chronological evidence, risk snapshot, reports, reviewed findings | Vì sao bị nghi ngờ? | Verify, xem nguồn, yêu cầu bổ sung, review |
| Relationship exploration | Selected entity, relationship types, time-window, counts, representative links, scoped neighbors | Có liên hệ gì với case khác? | Expand có giới hạn, filter, open related authorized case, kiểm tra provenance |
| Raw authorized records | Cursor-paginated events/transfers, timestamps, source IDs | Bằng chứng cụ thể là gì? | Inspect/extract theo quyền, trace lại nguồn |

Cấp truy cập là các khả năng truy vấn; chưa quyết định sẽ biểu diễn bằng table, graph, timeline, list, cards, search hay tổ hợp. Người dùng không phải mở toàn network để tìm một case.

### 5.2 Functional requirements cho high-volume investigation

- **Server-side query:** tenant/role/case scope enforced trước truy vấn; time range, relation type, anchor entity, status và cursor; deterministic order và snapshot/cutoff khi cần. Index và aggregation/cached read model sau profiling; không tải tất cả record về browser để lọc.
- **Group, not guilt:** group chỉ là giả thuyết điều tra. Verified relationship vs extracted/unverified relationship tách biệt; weak signals không tự merge case hay hard-deny. Giữ thành viên, reason, version và reversible split/merge audit. Group totals dedup theo unique intent ID; attempt amount khác posted amount, không gọi suspicious amount là loss.
- **Tóm tắt trước, mở rộng sau:** query relationship bắt đầu từ selected entity/case và cutoff; trả count, amount (nếu được phép), time range và loại quan hệ. Chi tiết paginated; 1–2 hop bounded với explicit expansion. Không mặc định render toàn bộ 50k accounts và 1M transfers. Các con số như page size 50, graph response 50 nodes/100 edges, timeout 2s là **giới hạn khởi điểm đề xuất**, cấu hình và benchmark trước khi chốt, không phải giới hạn nghiệp vụ hoặc UI cố định.
- **High-degree entity:** với entity có rất nhiều liên hệ, trả aggregate theo time/relation và subset theo truy vấn; phải báo `truncated/has_more`, filter context và cursor. Không ngầm coi dữ liệu chưa tải là không tồn tại. Không dùng global graph scan trong synchronous risk path.
- **Traceability:** tất cả aggregate/relationship phải truy ra được source ID và timestamp khi được cấp quyền. Query `as_of` dùng dữ liệu sẵn sàng tại cutoff; thông tin đến sau đánh dấu riêng. Kết quả không thể xác minh phải trả uncertainty; AI không cần nhận full graph vào prompt.
- **Actionability:** queue sort theo approved priority và SLA, không ưu tiên chỉ bằng fraud score. Giữ aging, escalation, case ownership và review capacity; không che mất case chỉ vì không nằm trong top N. Capacity management là ưu tiên công việc, không tự approve hoặc deny.
- **Graph outage:** ledger/risk vẫn dùng fallback được phê duyệt; analyst biết dữ liệu liên hệ tạm không khả dụng, vẫn truy được nguồn giao dịch/case đã lưu. Không trả graph rỗng giả như chắc chắn không có liên hệ.

### 5.3 Nghiệm thu quy mô và chống sai lệch

- Chạy seeded benchmark ~1M attempts/~50k accounts; stress profile 5M+ events nếu phần cứng cho phép. Tất cả là synthetic, không đại diện quy mô production. Phân biệt attempts, posted transactions, alert events, case groups, unique accounts.
- Tạo fixture high-degree recipient, duplicate events, liên hệ hợp lệ giữa người dùng bình thường, nhiều report cùng một intent, nhiều intent cùng group và late event. Test pagination, no duplicate counts, no unauthorized neighbors, no future leakage, split/merge integrity, audit.
- Đo query p50/p95/p99, result payload size, memory, aggregate freshness, queue delay và throughput trên workload công bố; đặt target p95 <= 2s cho scoped queue/relationship queries ở benchmark đề xuất, đo và điều chỉnh budget trước nghiệm thu. Trường hợp vượt budget phải trả partial/pending/retry rõ ràng, không unbounded query.
- Đánh giá grouping trên case pack có nhãn liên hệ riêng: precision/recall khi có ground truth phù hợp, false merge, missed links, case coverage và analyst correction rate. Ground truth không đưa vào runtime. So no-group baseline; grouping không có lợi thì giữ queue dedup đơn giản. Không đánh giá giá trị qua số node được vẽ.
- Kiểm tra analyst trả lời được: case nào ưu tiên, bằng chứng nào hỗ trợ, còn thiếu gì, liên hệ nào quan sát được, hành động nào có thẩm quyền. Nếu chỉ nhìn biểu đồ mà không xử lý được case, capability chưa đạt.

### 5.4 Bổ sung logical contracts cho investigation scale

Các contract dưới là extension đề xuất của schema/API trong Phụ lục A2–A3. Triển khai tối giản trong Core và derived read model hiện có, không thêm service riêng mặc định.

| Contract | Nội dung tối thiểu |
|---|---|
| `alert_records` | tenant, alert ID, source decision/report ID, escalation reason, event/available time, current status; unique source+rule identity/version; trace tới intent nếu có |
| `case_groups` | tenant, group ID, status, correlation reason/source, as_of, version, owner (optional), updated_at; không thay thế case/intent state |
| `case_group_members` | tenant, group ID, case/alert refs, linkage type, evidence refs, confidence/status, valid_from/to; unique active membership theo group/member; audited changes; item vẫn truy cập được ngoài group nếu được phép |
| `investigation_summary` | query scope, filters, as_of, distinct counts, amount semantics, freshness, derivation/version, source cursor; derived, rebuildable |
| `relationship_query_result` | anchor, cutoff, relation summary, source refs, authorized subset, has_more/truncated, next_cursor, data_quality; empty khác unavailable |

Proposed APIs (same `/api/v1`, RBAC/cursor/expected_version/idempotency áp dụng như A3): `GET /investigate/summary`, `GET /investigate/alerts`, `GET /investigate/groups`, `GET /investigate/groups/{id}`, `POST /investigate/groups/{id}/revisions` (authorized split/merge/member correction, audit, không mutate payment); `GET /cases/{id}/relationships` (anchor/time/relation filters, summary + bounded detail). Dùng `/cases/{id}/graph` hiện có nếu cần representation graph, với cùng permission/budget. Server derives tenant, case references và safe query parameters, không nhận arbitrary SQL/Cypher. Các projection đọc chỉ có quyền đọc và phải rebuild được; trạng thái case/group authoritative lưu Core.

## 6. Functional requirements và mức ưu tiên

P0 là nền tảng cần để hệ thống có tác dụng thật trong sandbox; P1 hoàn thiện giá trị nghiệp vụ core; P2 conditional extensions. **Full release = P0 + P1**, không phải MVP. P2 cần quyết định riêng dựa trên quyền dữ liệu, giá trị và benchmark. IDs FR-01–FR-30 giữ từ v1.1 để không mất traceability; FR-31–FR-36 bổ sung cho workflow quy mô lớn. Không có requirement nào ép visual direction.

| ID | Product | Requirement | Priority | Acceptance test |
|---|---|---|---|---|
| FR-01 | Protect | Login, account ownership, role-based sessions | P0 | User A không đọc được dữ liệu B; revoke session hoạt động |
| FR-02 | Protect | Transfer intent + recipient + amount validation | P0 | Invalid amount/currency/recipient rejected; chưa ghi sổ |
| FR-03 | Risk | Pre-commit synchronous risk evaluation | P0 | Mọi commit phải có valid decision cho exact intent |
| FR-04 | Protect | Intervention flow ALLOW/WARN/STEP_UP/HOLD/DENY | P0 | Mỗi action có flow riêng; client không bypass |
| FR-05 | Protect | Transaction status, receipt, cancel/expire | P0 | Duplicate retry không nhân đôi bút toán |
| FR-06 | Protect | Text and screenshot scam check | P1 | Consent, async status, result references, redaction |
| FR-07 | Protect | QR/link extraction and local reputation lookup | P1 | Không follow link; unknown không bị coi an toàn |
| FR-08 | Protect | Report suspicious interaction/transaction | P1 | Receipt, status, rate-limit, dedup |
| FR-09 | Protect | Privacy controls + deletion request + appeal | P1 | Xóa raw evidence theo policy, audit tombstone, access revoke |
| FR-10 | Risk | Point-in-time features + freshness + missingness | P0 | Không đọc future/late-unavailable features |
| FR-11 | Risk | Rules + calibrated tabular ML + versioned fusion | P0 | Deterministic replay theo snapshot, explain codes |
| FR-12 | Risk | Temporal graph aggregates; embedding cache conditional on measured model benefit | P1 | Baseline comparison, stale/missing fallback |
| FR-13 | Risk | Evidence-aware fusion with uncertainty | P1 | No evidence vs benign evidence distinguished |
| FR-14 | Risk | Signed/bound decision authorization and idempotency | P0 | Replayed/expired/changed intent rejected |
| FR-15 | Risk | Policy registry, preview, approve, activate/rollback | P1 | Rule edits không được self-approve; version audit |
| FR-16 | Investigate | Queue and case lifecycle | P0 | Assign, dedup, escalation, concurrent edit conflict |
| FR-17 | Investigate | Case-scoped relationship analysis, optional graph representation, ACL and bounded expansion | P1 | No cross-tenant unauthorized data; as-of filters; paginated details and truncation explicit |
| FR-18 | Investigate | Evidence timeline + provenance | P1 | Source links resolve to authorized snapshots |
| FR-19 | Investigate | AI Investigator grounded brief | P1 | Unsupported claims rejected/marked; read-only tools |
| FR-20 | Investigate | Human review and release/deny disposition | P0 | RBAC, four-eyes, reason, audit; no agent writes |
| FR-21 | Investigate | Verified report tags, expiry, revocation | P1 | Unverified report never hard-blocks account |
| FR-22 | Lab | Seeded event/label generator, replay speed control | P0 | Same seed/config -> same event/label hashes |
| FR-23 | Lab | Offline train/calibrate/evaluate, model registry | P0 | Reproducible artifact, frozen test set |
| FR-24 | Lab | Graph training, temporal holdout, ablations | P1 | Report delta + uncertainty vs same baseline |
| FR-25 | Lab | Drift, performance, canary and rollback | P1 | Drift alert test and rollback drill |
| FR-26 | Lab | Fault injection and load test results | P1 | Failure matrix completed, no duplicate payment |
| FR-27 | Risk | B2B sandbox onboarding, API keys, tenant isolation | P1 | Cross-tenant key and resource access rejected |
| FR-28 | Risk | Threat intel provider adapters + provenance | P2 | Local fixture works, expired/revoked ignored |
| FR-29 | Protect | User-supplied short audio analysis | P2 | Consent, ASR uncertainty, no voice biometrics |
| FR-30 | Investigate | Export sanitized case report | P1 | Masked PII, approved evidence references, audit |
| FR-31 | Investigate | Server-side triage queue, filter, SLA and workload prioritization | P0 | Large-volume fixture; stable pagination, scoped results, aging and no lost eligible cases |
| FR-32 | Investigate | Correlated case/alert grouping with reason and source | P1 | Dedup, reversible group corrections, member drilldown, independent payment state |
| FR-33 | Investigate | Aggregate-first relationship query and limited details | P1 | High-degree fixture; bounds, cursor, as-of cutoff, freshness, truncation and ACL tests |
| FR-34 | Investigate | Evidence-first source navigation and timeline | P1 | Resolve each permitted source; separate observed/inferred/verified, unavailable vs empty |
| FR-35 | Risk / Lab | Product-outcome and workload evaluation | P1 | Same scenario/population and review budget; outcomes separated from scores; report false interventions and measured analyst effort |
| FR-36 | Protect / Investigate | Status transparency for hold, failure, report and appeal | P0 | User can cancel unposted held intent or request review where allowed; no auto-release; visible authoritative state and uncertainty |

## 7. Đo giá trị sản phẩm — Không chỉ đo độ chính xác mô hình

### 7.1 Product outcome metrics

| Metric | Cách đo / denominator | Điều cần tránh |
|---|---|---|
| Simulated prevented confirmed fraud value | Tổng giá trị unique confirmed-positive attempted intents không posted do intervention trong simulator, với attribution rule và paired baseline nếu có | Không tính mọi cancellation hoặc HOLD tạm thời là prevented loss; không suy ra số tiền cứu thật |
| Pre-payment detection recall at fixed FPR | Confirmed-positive attempts flagged / eligible confirmed positives, cùng fixed FPR và prevalence | Không chỉ báo accuracy; không dùng future label ở runtime |
| Legitimate completion & false intervention | Legitimate completed / eligible legitimate attempted; legitimate WARN/STEP_UP/HOLD/DENY counts và rates riêng | Không đồng nhất tất cả loại cảnh báo, báo abandoned/expired và thiếu label riêng |
| Warning comprehension/action | Task hiểu đúng lý do, biết xác minh độc lập, thực hiện cancel/verify/continue; thời gian và lỗi trong sandbox | Không suy hành vi thực từ script simulator; nếu chưa có người tham gia chỉ báo heuristic/test |
| Review workload & queue aging | Alerts, unique cases/groups, pending by priority/SLA, review actions/case; precision@review budget | Không giảm count bằng cách giấu case, không coi grouping tự động là kết luận |
| Investigation efficiency & quality | Median triage time, citation support, evidence completeness và disposition correctness trên cùng case set | Không lấy số token hoặc số agent làm giá trị, không bỏ qua unsupported claims |
| Relationship/correlation utility | False merge/missed link, coverage, analyst correction, time to locate evidence, measured query performance | Không tối ưu số node/edge render; relation không chứng minh guilt |
| Operational correctness | 0 observed unauthorized commits/duplicate/unbalanced postings trong release tests; timeout/fallback và audit completeness | 0 quan sát trong test không phải bảo đảm tuyệt đối |

**Primary product outcome đề xuất:** simulated prevented confirmed fraud value/recall tại cùng false-intervention và review budget. Companion guardrails bắt buộc: legitimate completion, investigation correctness, risk latency, no authorization bypass, privacy. Không tối ưu một chỉ số bằng cách cảnh báo/chặn mọi giao dịch.

### 7.2 Evaluation protocol

- So B0 rules → B1 logistic → B2 LightGBM → B3 + temporal graph aggregates → B4 GNN challenger → B5 evidence-aware fusion; sử dụng matched chronological datasets, separate tuning/calibration/frozen test, missing evidence and cold-start cohorts. Nếu model phức tạp không có lợi, giữ đơn giản và ghi nhận kết quả âm.
- So manual triage vs aided triage, dedup-only queue vs correlated queue, generic vs contextual warning (sandbox/human study nếu consent). Fixed case set, denominator, independent ground truth, same capacity, source support và false grouping. Không đặt target cải thiện trước khi hiểu baseline; pre-register minimum useful lift trước test.
- SLO kỹ thuật giữ từ v1.1 như mục tiêu thử nghiệm: risk API p95 <=100ms tại 200 req/s, hard deadline 250ms; event processing mục tiêu >=1,000 events/s sustained 15 phút; consumer create/evaluate p95 <=400ms excluding human action. Scope query target tại §5.3 là mới đề xuất. Báo workload/hardware và unmet target; không claim achieved.
- Report cả coverage, unknown/inconclusive, false positives, calibration, bias/missingness, throughput, resource costs, limitations. Số liệu AML, text classification và APP tách biệt. Chi tiết benchmark ở A5–A6.

## 8. UI/UX status — Chưa chốt visual design

**Decision:** visual direction, theme, màu, font, component library, graph library, số pane, dashboard layout, navigation/route structure, desktop/mobile bố cục cụ thể và branding đều chưa chốt. Không chọn mẫu Dribbble/Behance nào làm yêu cầu. Không tạo `DESIGN.md` theo giả định; thiết kế được quyết định sau khi review nghiệp vụ.

### 8.1 Chỉ chốt thông tin và hành động người dùng cần

| Task | Must have (functional content) | Allowed actions |
|---|---|---|
| Scam Check | Input, consent, evidence status, supported indicators, uncertainty | Submit, cancel, delete, check independently |
| Transfer decision | Masked recipient, amount, action/reason, expiry, authoritative status | Confirm/cancel/step-up/reevaluate/review theo policy |
| Report/appeal | Receipt, status, evidence ownership, correction | Submit, follow up, request review |
| Analyst triage | Scoped case/group list, priority, age/SLA, affected items, evidence, assignee | Search, filter, assign, open, authorized grouping correction |
| Investigation | Intent, timeline, relationship query, original sources, AI brief, unknowns, decision audit | Inspect, query, expand/filter, verify, request review, export sanitized report |
| Reviewer | Proposed disposition, supporting and contradicting evidence, approval scope | Approve/reject/request further evidence, record reason |
| Risk/Lab | Versioned policies/models, comparison metrics, freshness, workload, failure status | Replay, preview, approve/promote/rollback theo quyền; reproduce benchmark |

### 8.2 Non-negotiable interaction constraints

Hiểu được trạng thái và hành động tiếp theo; không phụ thuộc riêng màu sắc hoặc graph; có table/list/timeline alternative. Không hiển thị SAFE như đảm bảo, không tiết lộ exact thresholds hoặc dữ liệu người khác. Trạng thái pending/partial/stale/unavailable/expired/error rõ; success chỉ sau server xác nhận. Cảnh báo trung tính, không đổ lỗi; hướng dẫn xác minh độc lập, quyền hủy/review và hold expiry theo policy. Accessibility, keyboard support và responsive behavior cần được kiểm thử, nhưng không khóa layout. Synthetic data phải được nhận biết, metrics có timestamp/denominator/source. Không dùng branding MoMo giả.

**Khi bắt đầu DESIGN.md:** trước hết validate WF-01–WF-06 và information contracts, tạo wireframes dựa trên task (không phải dashboard trước), review thử với người dùng/analyst nếu có consent, sau đó mới chốt style. Việc chọn visual direction không chặn thiết kế domain, API, mô hình trạng thái và test. Khi không có người tham gia, báo rõ chưa có usability study.

## 9. Engineering strategy — Vì sao cần từng khối kỹ thuật?

| Nghiệp vụ cần đáp ứng | Default engineering decision | Chỉ mở rộng khi |
|---|---|---|
| Can thiệp trước khi tiền chuyển | Synchronous risk gate, Java core owns authorization; no LLM/OCR/full graph traversal in critical path | Đo latency/failure và đảm bảo invariant trước scaling |
| Ghi sổ đúng và audit | PostgreSQL double-entry sandbox, idempotency, atomic outbox, exact-intent authorization | Không biến thành ví thật hoặc thêm payment features không liên quan |
| Nhiều giao dịch và case | Kafka/event pipeline + Redis online features + scoped query/projections | Đo bottleneck rồi mới thêm Flink, distributed services hoặc partition phức tạp |
| Rủi ro có tính quan hệ | Temporal graph aggregate (B3), Neo4j projection, bounded case queries | GNN B4 challenger chỉ online nếu đạt quality/cost/latency gate |
| Ngữ cảnh scam ngoài transaction | Async text/OCR/QR + compact classifier, uncertainty | Audio/provider/LLM fallback chỉ có quyền và lợi ích đo được |
| Analyst tổng hợp chứng cứ | Single bounded read-only investigator, evidence references, verification | RAG tùy nguồn kiến thức, không cần multi-agent nếu chưa chứng minh ích lợi |
| Cải tiến đáng tin | Temporal split, calibration, reproducible evaluation, model/policy governance | Promote khi có lift, safety, acceptable review/friction budget; không auto-promote |

Giữ runtime Core + Risk API + Worker, Docker Compose và CPU baseline. Frontend implementation mặc định Next.js/TypeScript từ v1.1 là đề xuất stack, không quyết định visual UI. Phụ lục A1–A10 có architecture, DB/event/API contracts, model pipeline, security, reliability, testing và deployment. Khi xung đột với phần chính, các product/safety contract v1.2 và explicit UI undecided status có ưu tiên; schema/API extension §5.4 cần được tích hợp, không thay thế ledger authorization.

## 10. Build roadmap, demo và definition of done

### 10.1 Thứ tự build theo giá trị và dependency (không giới hạn 2–3 ngày, không MVP)

| Phase | Deliverable nghiệp vụ + kỹ thuật | Exit criteria |
|---|---|---|
| 01 Product/domain contracts | BP/WF/FR traceability, payment/case state machine, API/schema, privacy/threat model | Review scope/invariants, test contract; visual design vẫn mở |
| 02 Safe payment | Sandbox wallet, pre-commit gate rules, exact authorization, basic transfer actions | WF-02 posted hợp lệ, blocked/canceled không posting, no duplicate |
| 03 Event/triage foundation | Outbox, Kafka, seeded simulator, online/offline features, case queue/escalation/dedup | WF-03 queue hoạt động, deterministic data, parity/no leakage |
| 04 Evidence-aware prevention | Text/OCR/QR, consent, source spans, LightGBM baseline, calibration/fusion | WF-01 hoạt động, evidence missing/failure tested, compare baseline |
| 05 Investigation at scale | Temporal graph projection/aggregates, correlation groups, scoped relationship queries, timeline | WF-03/04 với large-volume benchmark, false merge and ACL tests; no full graph load |
| 06 Review and investigator | Verified report/tag/appeal, AI read-only brief, source checks, human review | WF-04/05, manual vs assisted, dual-control, release reevaluation |
| 07 Risk lifecycle | Replay, baseline ablation, GNN challenger research, policy/model approval, shadow/canary/rollback | WF-06, measured trade-offs, simplest eligible model ships |
| 08 Resilience and integration | Fault/load tests, audit, privacy deletion, scoped B2B API, CI/CD, docs, Compose | All mandatory flows + safety/reliability gates; disclosed measured gaps |
| 09 Conditional research | Audio, external adapter, cross-PSP sandbox, optional k8s | License/consent/value gates; record explicit enable/defer decisions |

Các FR và test suite A10 vẫn là implementation checklist. Design artifacts được tạo sau product workflow review, không ép chọn UI mẫu ở phase 01.

### 10.2 Demo kể câu chuyện nghiệp vụ, không tour dashboard

1. **Tình huống:** người dùng nghi ngờ một yêu cầu thanh toán. Kiểm tra nội dung tự nguyện, hiển thị bằng chứng và uncertainty, tạo intent và can thiệp trước ghi sổ.
2. **Không chặn bừa:** chứng minh giao dịch hợp lệ cũng có thể hoàn tất; case mơ hồ được xác minh/hủy đúng policy.
3. **Quy mô:** phát sinh giao dịch bằng simulator, từ tổng hợp đi vào queue ưu tiên; mở group/case, tìm được các member và nguồn liên quan mà không tải toàn mạng.
4. **Điều tra:** AI giúp tổng hợp có dẫn nguồn, analyst kiểm tra phản chứng, reviewer quyết định có audit; nếu release phải re-evaluate, không auto-post. Report sai có thể revoke.
5. **Bằng chứng hiệu quả:** báo cáo measured baseline vs candidates, false interventions, workload/triage time, quality/cost/latency trên đúng dataset. Kết quả âm vẫn có giá trị nếu minh bạch.
6. **Tin cậy:** mô phỏng timeout/retry, explicit fallback và recovery không double posting, show trace. Kết thúc bằng limitations và điều kiện cần cho pilot thật.

### 10.3 Release acceptance checklist

- [ ] BP-01–BP-09 có workflow, functional requirements và acceptance tests; FR P0/P1 được triển khai và kiểm thử, thiếu mục bắt buộc là release blocker (ghi rõ, không gọi hoàn chỉnh). P2 enable/defer có lý do.
- [ ] Consumer có thể kiểm tra nội dung, đọc lý do, thực hiện hành động tiếp theo; legitimate payment posted, suspicious cancel/hold không posted. Không bypass authorization, không duplicate/unbalanced entries trong tests.
- [ ] Analyst có queue, scope, priority/SLA, dedup, correlation with provenance, bounded relationships, raw source drilldown, human review và appeal; graph không bắt buộc để xử lý case. Large-volume fixture và high-degree tests có artifact.
- [ ] AI Investigator có case-scoped citations hoặc abstention, read-only tools, no unauthorized access, source checks và human approval. Report/AI alone không hard-deny, outcome labels được kiểm duyệt.
- [ ] Consent, privacy deletion, data freshness, expired/revoked tag và stale authorization; security, load, fault và E2E suite pass critical gates. Không real data/real money/production guarantee.
- [ ] Baselines, graph/evidence ablation, calibration, forward-time splits, missingness/cold-start, workload/correlation và manual-assisted metrics có measured report; không fake chart/metric, không gộp AML/APP. Chỉ promote model có bằng chứng và fallback.
- [ ] Risk, query và pipeline performance measured với workload/hardware; explicit degraded behavior; unmet targets có lý do và không bỏ qua critical safety gate.
- [ ] One-command CPU sandbox demo (không đòi external account); reproducible manifests, model/data cards, ADRs, API/event contracts, migrations, test report, runbooks, license/attribution.
- [ ] Functional interaction/accessibility và warning clarity được kiểm tra; `DESIGN.md` nếu có phản ánh lựa chọn visual thực sự được duyệt, không coi mẫu UI bên ngoài là acceptance. Không claim user study nếu chưa thực hiện.
- [ ] README/CV/portfolio mô tả problem, workflow, measured outcomes và limitations trước stack; không claim real-world prevented loss hay MoMo affiliation.

### 10.4 Các quyết định còn mở

- Visual design toàn bộ; naming/brand không đổi trong bản này ngoài mô tả product; chưa chốt hình thức hiển thị graph/table/timeline hoặc cấu trúc navigation.
- Case correlation rules, grouping thresholds, review capacity và query caps/SLO cụ thể: validate trên synthetic case pack; chưa có workflow study với analyst thật.
- Actual APP prevalence, data/model availability, minimum useful lift, calibration/operating point và hardware budget; không có dữ liệu thật để xác nhận hiệu quả. Chi tiết model selection và resource choices tiếp tục theo A4–A6.
- Audio/third-party reputation/authorized pilot/k8s: conditional, có thể không ship; không ảnh hưởng core release.

**Kết luận product:** Sentinel thành công khi một người dùng có thể tránh quyết định chuyển tiền thiếu thông tin, analyst tìm và xử lý được vụ việc liên quan trên dữ liệu lớn, và fintech chứng minh được cơ chế can thiệp có kiểm soát. Không phải khi dashboard đẹp, graph lớn hay số lượng model nhiều.

---

# Engineering Appendix — Implementation contracts

Các phần sau giữ chi tiết triển khai từ SPEC v1.1 để build end-to-end, không phải danh sách mục tiêu độc lập của sản phẩm. Thực thi theo các workflow và release gates ở phần chính. Mọi target/benchmark là đề xuất sandbox; chưa có kết quả đã đo. Những phần có biểu diễn UI chỉ là functional capability; UI chưa chốt.

## A1. System architecture

### A1.1 Context and containers

```mermaid
flowchart TB
  U[Consumer Protect] --> G[API Gateway / Auth]
  A[Analyst Investigate] --> G
  B[Fintech Sandbox Client] --> G
  L[Lab Operator] --> G
  G --> C[Java Core: Wallet, Cases, Reports, Policy]
  C --> R[Python Risk API]
  R --> F[(Redis Online Features)]
  R --> MR[In-memory Versioned Models]
  C --> DB[(PostgreSQL + Outbox)]
  G --> E[Evidence Intake]
  E --> O[(Object Storage / Quarantine)]
  DB --> K[(Kafka)]
  E --> K
  K --> S[Event Processor / Feature Builder]
  S --> F
  S --> P[(Parquet Offline Store)]
  S --> N[(Neo4j Graph Projection)]
  K --> W[OCR / NLP Workers]
  W --> DB
  W --> F
  P --> T[Offline Training + Calibration]
  N --> T
  T --> M[MLflow Registry / Artifact Storage]
  M --> MR
  T --> F
  C --> I[Read-only Investigator]
  I --> DB
  I --> N
  I --> Q[Curated Knowledge Retrieval]
  D[Seeded Simulator] --> C
  D --> K
  C --> OBS[OpenTelemetry / Prometheus / Grafana]
  R --> OBS
  S --> OBS
```

### A1.2 Deployable boundaries and ownership

| Component | Tech | Owns | Must not do |
|---|---|---|---|
| Web apps | Next.js/TypeScript | Task-oriented consumer, analyst, lab, admin interactions; visual design TBD | Direct DB writes, expose raw model score |
| Gateway/auth | Spring Security + OIDC provider (Keycloak optional) | Sessions, scopes, rate-limit, request validation | Trust tenant_id from body |
| Core | Java 21/Spring Boot, modules | Wallet/ledger, risk gate orchestration, case/report, policy, outbox | Direct LLM call in transaction commit |
| Risk API | Python/FastAPI, LightGBM/ONNX or native model | Feature lookup, score, calibration, fusion, reason codes | Ledger write, case disposition |
| Stream | Kafka Streams initially; Flink alternative after measured need | Dedup, rolling features, graph projection events | Treat all delivery as exactly once across stores |
| Evidence | Python workers + storage | OCR/QR/NLP, redaction, evidence jobs | Execute URLs/commands, persist secrets |
| Graph | Neo4j, PyTorch Geometric offline | Derived temporal graph, embedding refresh | Be payment authority or synchronous graph dependency |
| Training | Python, Parquet, MLflow | Feature dataset, training, calibration, artifact registry | Use test labels for tuning, promote unapproved model |
| Investigator | Python constrained tools | Read-only case briefing, grounded retrieval | SQL arbitrary execution, write labels or block accounts |
| Simulator | Seeded Python event generator, Java sandbox APIs | Fixtures, replay, failure scenarios | Emit real identifiers, expose label oracle to risk runtime |

Start with 3 primary runtime services (core, risk, worker), not 15 microservices. Evidence and investigator workers may share container image with separate process/config and credentials. Add services only when independent scaling/isolation is measured. Kafka/Redis/Neo4j/MLflow infrastructure can run via Compose profiles. PostgreSQL remains business source of truth; Kafka and graph are derived/asynchronous. Use UTC timestamps, VND integer minor units, never floating-point for money.

### A1.3 Critical path timing budget (targets, not achieved)

| Component | Budget estimate |
|---|---:|
| API/auth/context validation | 15 ms |
| Redis batch read + freshness checks | 25 ms |
| Tabular model + cached graph/evidence fusion | 20 ms |
| Policy evaluation + signed response | 15 ms |
| Network/serialization/headroom | 25 ms |
| Target end-to-end risk API p95 | <= 100 ms under documented test load |
| Hard deadline | 250 ms |

Budgets are engineering allocations, not statistical sum of independent p95s. Measure actual end-to-end latency including queueing and transport. No live LLM, external URL reputation request, OCR, or full graph traversal in this path. Persist decision before commit; core API latency (DB/ledger included) measured separately.

### A1.4 Synchronous decision flow

```mermaid
sequenceDiagram
  participant U as Consumer
  participant W as Wallet Core
  participant R as Risk API
  participant F as Online Feature Store
  participant D as PostgreSQL Ledger
  U->>W: POST transfer intent (idempotency key)
  W->>R: Evaluate immutable intent
  R->>F: Fetch as-of features + freshness
  F-->>R: Values, timestamps, missing flags
  R-->>W: Risk result + policy action + snapshot/version
  W->>D: Store decision and intent state
  W-->>U: Required intervention + decision reference
  U->>W: Confirm / step-up / cancel
  W->>W: Validate intent hash, expiry, latest relevant state, approval
  alt Allowed and confirmed
    W->>D: Atomic double-entry posting + outbox
    D-->>W: Unique posting ID
    W-->>U: Receipt
  else Held / denied / stale
    W-->>U: Review, retry evaluation, or cancel
  end
```

### A1.5 State machines and correctness

**Transfer intent:** CREATED -> EVALUATING -> ALLOW_READY / WARN_PENDING / STEP_UP_PENDING / HELD / DENIED; ALLOW_READY/WARN_PENDING/STEP_UP_PENDING/HELD can become AUTHORIZED only after required checks. AUTHORIZED -> POSTED via DB transaction. CANCELLED and EXPIRED terminal from unposted states; POSTED terminal except separate compensating refund transaction. Review release returns to EVALUATING, not directly POSTED. On decision stale/changed intent, reevaluate. Never reopen terminal intent; use new ID.

**Case:** OPEN -> ASSIGNED -> INVESTIGATING -> REVIEW_PENDING -> RESOLVED / DISMISSED / INCONCLUSIVE; REOPENED through approved new evidence and new revision. Reviewer cannot approve own sensitive action. Optimistic version field for concurrent transitions.

**Evidence:** INITIATED -> UPLOADED -> QUARANTINED -> PROCESSING -> READY / REJECTED / FAILED; DELETED after retention or valid deletion request. Async retry capped with dead-letter; READY result is not proof of fraud.

**Model:** TRAINED -> EVALUATED -> REGISTERED -> SHADOW -> CANARY -> ACTIVE -> RETIRED / ROLLED_BACK. Active model and policy version stored per decision. Activation atomic; rollback previous known good version and invalidate incompatible cached decisions.

**Invariant checklist:**

- Every ledger posting has equal debits and credits per currency, checked in a single DB transaction. Account balance never negative unless explicitly configured credit account (not in scope).
- Unique posting per transfer ID. Ledger append-only; correction via reversal. Lock accounts in deterministic order; serialization/optimistic retries bounded.
- Authorization binds tenant/user/intent_id, recipient, amount, currency, evidence revision, decision/policy version, expiry and nonce. Changes require new decision.
- Confirm endpoint never trusts action/score from client; fetch persisted decision and verify server-side. Within commit transaction lock intent, validate state, authorization and relevant review version. Core owns authorization; Risk API returns signed/authenticated decision response, not a user-write token.
- Outbox event and posting committed atomically. Consumers dedup by event ID; Redis/Neo4j projection at-least-once with idempotent updates. No global exactly-once claim.
- On timeout/uncertainty use explicit degraded policy; no silent bypass. No hold forever: show expiry and allow cancellation; no automatic release to payment without fresh evaluation.

## A2. Data model and event contracts

### A2.1 Relational schema (logical, migrations required)

All tenant-scoped tables include `tenant_id`, `created_at`, `updated_at` where appropriate; keys/FKs use tenant scope. IDs UUIDv7 or equivalent. PII isolated and encrypted; search keys tenant-scoped HMAC, not unsalted hashes. Unique constraints and row-level security/service ACL enforced server-side.

| Table | Key fields / invariants |
|---|---|
| tenants | id, slug UNIQUE, status, config_version |
| users | id, tenant_id, external_subject, status; UNIQUE(tenant_id, external_subject) |
| role_grants | user_id, tenant_id, role, scope, granted_at, revoked_at |
| accounts | id, owner_id, pseudonymous_ref, currency, balance_minor, version, status; nonnegative wallet balance |
| recipients | id, owner_id, destination_ref, display_alias, verified_at; owner scoped |
| transfer_intents | id, payer_account_id, recipient_ref, amount_minor, currency, intent_hash, evidence_revision, state, version, expires_at; amount > 0 |
| ledger_postings | id, transfer_id UNIQUE per tenant, posting_type, reversal_of, posted_at |
| ledger_entries | id, posting_id, account_id, direction, amount_minor, currency; sum debit = sum credit per posting |
| idempotency_keys | tenant_id, principal_id, route, key, request_hash, response_ref, expires_at; UNIQUE composite |
| risk_decisions | id, intent_id, action, internal_score, calibrated_probability nullable, uncertainty, feature_snapshot_id, model_version, policy_version, evaluated_at, expires_at, superseded_by |
| feature_snapshots | id, schema_version, as_of, values JSONB/immutable artifact ref, availability timestamps, missing flags, hash |
| decision_reasons | decision_id, reason_code, evidence_ref, source, visibility, contribution nullable |
| interventions | id, decision_id, action, state, nonce_hash, due_at, completed_at, outcome, actor |
| evidence_items | id, owner_id, consent_id, media_type, object_key, sha256, scan_state, retention_until, state |
| evidence_results | id, evidence_id, revision, sanitized_text_ref, extracted_entities, classifier_version, confidence, spans, availability_at |
| intent_evidence | intent_id, evidence_id, linked_by, linked_at, revision |
| consents | id, principal_id, purpose, policy_version, granted_at, withdrawn_at |
| reports | id, reporter_id, transaction_id nullable, recipient_ref nullable, report_type, status, case_id, dedup_key |
| risk_tags | id, entity_ref, source_type, source_ref, status, confidence, scope, issued_at, expires_at, revoked_at, reviewer_id |
| cases | id, decision_id nullable, report_id nullable, correlation_key, priority, status, assignee, version, SLA_due_at |
| case_evidence | case_id, evidence_ref, source_type, source_version, added_by, visibility |
| case_actions | id, case_id, action, reason, actor, reviewer, requested_at, approved_at, revision |
| investigation_runs | id, case_id, model_version, prompt_version, tool_log_ref, structured_output_ref, verifier_status, created_at |
| labels | id, entity_type, entity_id, taxonomy, label, source, confidence, event_time, known_at, maturity_at, reviewer, supersedes |
| model_versions | id, task, version, artifact_uri, sha256, dataset_version, metrics_ref, stage, approved_by |
| policy_versions | id, version, rules_json, hash, activation_at, state, approved_by |
| threat_feeds | id, provider, terms_ref, sync_at, expiry, status, scope |
| audit_log | id, actor, action, resource, before_hash, after_hash, trace_id, at, previous_hash optional |
| outbox | id/event_id, aggregate_type, aggregate_id, aggregate_version, payload, created_at, published_at |
| processed_events | consumer_name, event_id, processed_at; UNIQUE(consumer_name,event_id) |

Indexes: (tenant_id, payer_account_id, created_at DESC), (tenant_id, state, expires_at), cases(tenant_id,status,priority,SLA_due_at), risk_decisions(intent_id,evaluated_at DESC), tags(entity_ref,status,expires_at), labels(entity_id,known_at), outbox(published_at,created_at). Partition high-volume event/snapshot tables by time only after profiling. RLS tests must cover connection pooling tenant-context reset.

### A2.2 Temporal graph schema

Derived graph, rebuildable from canonical events. Avoid raw personal data in graph nodes. Case/alert grouping and bounded-query extension contracts are defined in §5.4; integrate their migrations and indexes into Core.

| Node | Properties |
|---|---|
| Account | tenant scoped ID, synthetic network ID if permitted, created_at, state |
| User | pseudonymous ID, account linkage |
| Device | opt-in/sandbox device token, first/last seen |
| Merchant | sandbox merchant ID, category |
| Transaction | intent/posted ID, amount bucket, occurred_at, available_at, state |
| Evidence | sanitized ID, source, available_at, confidence |
| Report | status, verified_at, expires_at |
| RiskTag | category, source, confidence, validity window |

Edges: `OWNS`, `USES_DEVICE`, `INITIATED`, `SENT_TO`, `PAID_MERCHANT`, `REFERENCES`, `REPORTED`, `HAS_TAG`. Each has source_event_id, occurred_at, available_at, valid_from/valid_to, version. Edges from user-provided extraction are **unverified candidates**, not identity equivalence; verified entity linking requires deterministic match or human review. Use constrained 1–2 hop analyst query with caps, auth filtering and as-of semantics. Shared-device relationships or proximity alone do not establish guilt. Cross-tenant prototype: only synthetic network IDs or explicitly authorized, coarse aggregated signals; no raw cross-tenant node explorer.

### A2.3 Kafka topic plan

| Topic | Key | Consumers |
|---|---|---|
| `payments.intent.v1` | payer_account_id | history, audit, simulator metrics |
| `payments.posted.v1` | payer_account_id | rolling features, graph projection, ledger analytics |
| `payments.status.v1` | intent_id | timeline, notification |
| `risk.decision.v1` | intent_id | cases, monitoring, offline log |
| `evidence.submitted.v1` | evidence_id | evidence worker |
| `evidence.ready.v1` | evidence_id | evidence feature builder |
| `reports.status.v1` | report_id | trust moderation, graph |
| `cases.status.v1` | case_id | analyst metrics, label workflow |
| `labels.verified.v1` | entity_id | offline label store |
| `risk.tag.changed.v1` | entity_ref | feature invalidation, graph |
| `models.activated.v1` | task | inference deployment monitor |
| `*.dlq.v1` | original key | operator review, safe replay |

Use Avro/JSON Schema (pick one, JSON Schema initial) with compatibility tests. Partition ordering only per key; receiving-account aggregate stream rekeys by receiver. Do not assume ordering across partitions. Event-time windows, watermark for late arrivals (initial configurable 2 min), availability timestamps for decision replay; late data affects future decisions and offline backfill, not retroactive authorization. Use source offsets/checkpoints + idempotent writes; DLQ retains error type and redacted payload refs. Replay under separate namespace to avoid duplicate side effects.

```json
{
  "event_id": "evt_demo_001",
  "schema_version": 1,
  "event_type": "payments.posted.v1",
  "tenant_id": "tenant_sandbox",
  "aggregate_id": "tx_demo_001",
  "aggregate_version": 4,
  "occurred_at": "2026-12-01T08:00:00Z",
  "available_at": "2026-12-01T08:00:00.150Z",
  "trace_id": "trace_demo_001",
  "payload": {
    "payer_ref": "acct_demo_a",
    "recipient_ref": "acct_demo_b",
    "amount_minor": 250000,
    "currency": "VND",
    "posting_id": "post_demo_001"
  }
}
```

## A3. API contract

Base path `/api/v1`. Add scale-investigation endpoints from §5.4; API paths are not UI routes. Auth: OIDC access token for user/analyst; client credentials + scoped key/mTLS optional for B2B; signed internal service identity. `X-Request-ID`, traceparent; `Idempotency-Key` required for mutating payment/report/approval APIs. Tenant derived from authenticated principal. Use cursor pagination and `If-Match` or `expected_version` for concurrent case/policy modifications. OpenAPI 3.1 contract generated and committed.

| Method | Endpoint | Scope / result |
|---|---|---|
| GET | /me | current user/profile and scopes |
| GET | /wallet/accounts | own sandbox accounts |
| GET | /wallet/transactions | own history, cursor |
| POST | /transfers | create/evaluate intent; no funds movement |
| GET | /transfers/{id} | state and allowed next actions |
| POST | /transfers/{id}/confirm | confirm exact intent/decision; commit if allowed |
| POST | /transfers/{id}/step-up | simulated challenge response, scoped |
| POST | /transfers/{id}/cancel | cancel unposted intent |
| POST | /transfers/{id}/reevaluate | fresh decision, no posting |
| POST | /evidence/uploads | signed upload URL, consent, TTL |
| POST | /evidence/{id}/complete | verify upload, queue analysis |
| GET | /evidence/{id} | owner job status + safe output |
| DELETE | /evidence/{id} | deletion/retention workflow |
| POST | /scam-checks | text/evidence IDs, returns async job |
| GET | /scam-checks/{id} | safe result and advice |
| POST | /reports | create report and receipt |
| GET | /reports/{id} | own report status |
| POST | /appeals | request human review |
| POST | /risk/evaluate | scoped internal/B2B service; internal reason codes |
| GET | /risk/decisions/{id} | authorized integration/analyst only |
| GET | /cases | analyst scoped queue |
| GET | /cases/{id} | timeline and case detail |
| POST | /cases/{id}/assign | authorized assignment |
| POST | /cases/{id}/investigations | async bounded AI investigation |
| GET | /cases/{id}/investigations/{runId} | verified brief + citations |
| POST | /cases/{id}/dispositions | request reviewer approval |
| POST | /cases/{id}/approvals | reviewer approval; idempotent |
| GET | /cases/{id}/graph | bounded authorized subgraph, as_of |
| POST | /cases/{id}/exports | sanitized report job |
| GET | /admin/policies | active/draft versions |
| POST | /admin/policies | create draft |
| POST | /admin/policies/{id}/preview | replay on validation data |
| POST | /admin/policies/{id}/activate | approved version only |
| GET | /admin/models | metrics and version metadata |
| POST | /admin/models/{id}/promote | approved promotion |
| POST | /lab/scenarios/runs | seeded synthetic run |
| GET | /lab/scenarios/runs/{id} | progress + metrics |
| POST | /lab/benchmarks | evaluate immutable benchmark config |
| GET | /lab/benchmarks/{id} | results and artifact hashes |

### A3.1 Transfer API example (synthetic)

```http
POST /api/v1/transfers
Authorization: Bearer <sandbox_token>
Idempotency-Key: demo-intent-001
Content-Type: application/json
```

```json
{
  "payer_account_id": "acct_demo_a",
  "recipient_id": "recipient_demo_b",
  "amount_minor": 1500000,
  "currency": "VND",
  "evidence_ids": ["ev_demo_1"],
  "client_reference": "demo_transfer_1"
}
```

```json
{
  "transfer_id": "tr_demo_1",
  "state": "WARN_PENDING",
  "decision_id": "dec_demo_1",
  "action": "WARN",
  "user_notice": {
    "title": "Kiem tra lai truoc khi chuyen tien",
    "message_key": "VERIFY_RECIPIENT_INDEPENDENTLY",
    "recommended_next_steps": ["CANCEL", "VERIFY_INDEPENDENTLY"]
  },
  "expires_at": "2026-12-01T08:05:00Z",
  "allowed_actions": ["CONFIRM_WARNING", "CANCEL", "REEVALUATE"]
}
```

Consumer response không chứa model score, threshold, raw graph, SHAP hoặc exact rules. Internal response lưu score, model/policy version, snapshot hash, reason codes, uncertainty, data quality. `POST /confirm` body chỉ cần persisted decision_id, challenge/ack reference nếu cần; backend tự quyết định. If already posted and same idempotent request, return same receipt. Same key with different payload: 409. Expired/stale decision: 409 `REEVALUATION_REQUIRED`. Insufficient funds: 422. Invalid token: 401; permission: 403 or scoped 404; rate limit 429; dependency timeout 503 with retry guidance; async accepted 202. Error format `{code,message,request_id,retryable}` with no PII. Do not reveal account existence through response differences.

## A4. AI system — modeling, inference, evaluation design

### A4.1 Task formulation & label ontology

Train separable tasks, then fuse calibrated signals. `app_scam_transaction` (attempt/outcome), `unauthorized_transaction`, `recipient_risk` (account-level), `scam_content` (document-level), `aml_suspicious` (separate research task). Labels: CONFIRMED_POSITIVE, CONFIRMED_NEGATIVE, INCONCLUSIVE, UNLABELED, REVOKED. Separate `attempted`, `posted`, `prevented_in_simulator`, `reported`, `verified`, `loss_confirmed`. Cancellation is not fraud ground truth. Missing report is not proof negative. Store `known_at` and `maturity_at`; do not train on unreviewed reports or self-generated AI labels. Simulated ground truth only in offline evaluator/training labels, never features, runtime event payloads, logs shown to analyst, or filenames.

### A4.2 Feature contract

Each feature record includes feature_name, entity key, event_time, available_at, generated_at, feature_schema_version, freshness, source and missingness. Offline join condition: source `event_time < decision_time` and `available_at <= decision_time`, except current request fields explicitly known at decision. No future graph nodes/labels; exclude outcome features and leakage proxies. Snapshot on decision for replay. Redis batch reads; online TTL and stale flags; parity tests with offline pipeline.

| Feature family | Illustrative defensive signals | Availability |
|---|---|---|
| Current transfer | amount bucket, currency, recipient relationship, channel, session context | request-time |
| Behavioral | rolling frequency/amount summaries, recent recipient novelty, historical deviation | stream-derived |
| Account/device | pseudonymous device novelty and authenticated session changes | auth/stream; no invasive fingerprinting |
| Recipient | verified tag summary, provenance age, historical relationship indicators | stream/cached verified data |
| Graph | temporal degree/aggregate neighbor signals, component summaries, learned embedding | historical snapshot, cached |
| Evidence | classifier output, extracted risk category, evidence readiness, authorized link match, uncertainty | async |
| Data quality | missing/stale flags, coverage, timestamp/version age | request-time |

Use candidate feature inventory above; detailed detection thresholds/production evasion-sensitive rules remain internal configs. Protect exact model explanations with analyst-only permissions. No feature encodes nationality, religion, health or inferred sensitive attributes. Shared device and new account are weak signals, not automatic proof.

### A4.3 Baseline model and graph modeling

1. **B0 Rules-only:** versioned policy with trusted source signals and data quality. Benchmark independently.
2. **B1 Logistic regression:** simple tabular baseline with calibrated output.
3. **B2 LightGBM:** training with weighted loss, monotonic constraints only if justified and validated; tune validation PR-AUC/recall at fixed FPR. Preserve raw logits and calibration model.
4. **B3 LightGBM + temporal graph aggregate features:** test whether graph information adds value without deep learning complexity.
5. **B4 GraphSAGE:** temporal neighborhood sampler on historical graph; inductive embedding for new nodes. Encode heterogeneous relation types explicitly (relation features or separate aggregation); compare with simple GNN baseline. Embedding snapshot includes cutoff/version; train only on allowed edges. Freeze embeddings for evaluation window or simulate rolling refresh without future data.
6. **B5 Evidence-aware fusion:** add text classifier outputs and missingness to B3/B4. Evaluate on evidence-available cohort and all attempted transfers, report selection bias. If graph or evidence does not improve validation/test performance at acceptable cost, keep simpler model; publish negative result.

**Graph inference strategy inspired by BRIGHT [R11]:** periodic offline embeddings, incremental cheap features in Kafka, online read latest valid embedding; score current intent using its known endpoint data only. No full GNN propagation in critical path. For cold-start node, fallback tabular + graph availability flag. Compare cache refresh cadence vs quality/freshness/cost. BRIGHT is design inspiration, not a claim of exact reproduction.

**Model promotion rule (GADBench [R20]):** B3 là baseline bắt buộc, B4 là challenger nghiên cứu. Chỉ đưa B4 vào risk gate nếu vượt tiêu chí chất lượng/độ trễ/chi phí tại §A6.4. Có thể ship B3 + evidence model nếu GNN không đạt. Relationship exploration và temporal analytics vẫn hoạt động dù không dùng GNN online; không chốt visual graph. Việc triển khai, đánh giá và ghi nhận kết quả của B4 vẫn là một deliverable của research track.

### A4.4 Multimodal evidence pipeline

```mermaid
flowchart LR
  A[User consent + text/image/QR/audio] --> B[Quarantine / type / size / hash]
  B --> C[OCR / QR decode / ASR]
  C --> D[PII and secret redaction]
  D --> E[Language normalization + entity extraction]
  E --> F[Small classifier + offline reputation fixtures]
  F --> G[Typed evidence summary + spans + confidence]
  G --> H[Evidence store + ready event]
  H --> I[Risk fusion if linked and current]
  H --> J[Analyst tools]
```

- Inputs: plain text max 20k characters; PNG/JPEG max 10 MB; audio optional WAV/MP3 max 2 minutes/15 MB. Reject executable/archive/active HTML. Strip metadata, decode in restricted sandbox, quarantine and enforce resource limits. File signatures, malware scan where available, signed URL expiry, tenant prefix. No auto-opening URL or QR targets. No executable attachments or arbitrary web scraping.
- Vietnamese NLP: preserve diacritics; normalize spacing/Unicode; use text and character n-gram logistic baseline, then fine-tune PhoBERT/XLM-R or a suitable compact multilingual model after checking licenses/weights. Train on content labels, measure macro-F1, per-category precision/recall, abstention and span coverage. Keep Vietnamese code-mixing/noisy OCR evaluation. No generation of deployable scam content.
- OCR: local PaddleOCR or Tesseract with Vietnamese language data; compare on synthetic/consented redacted screenshots. Return bounding boxes and confidence; poor OCR -> UNCERTAIN, no fabricated spans.
- QR/URL: decode only, normalize host safely, local reputation fixture with freshness; optional Google Safe Browsing v5 for noncommercial demo only after checking provider terms/attribution and privacy; commercial use would require suitable service [R17]. No network calls on arbitrary user-provided hosts. Unknown reputation != safe.
- Audio: optional ASR of user-provided recording with lawful consent; local model where possible, confidence and redaction. No voice identity/deepfake detector claim. Do not record calls or access background microphone. Disable module if consent or license not available.
- LLM structured extraction fallback only for uncertain sanitized inputs and within async worker budget; validate JSON Schema, citations/spans and allowed entity types. Treat all text from inputs as untrusted data, never instructions. No raw secrets/identifiers to third-party LLM. Failure returns uncertainty, not confident verdict.
- `EvidenceResult`: `{evidence_id, revision, content_risk_probability|null, risk_categories[], spans[], extracted_entity_refs[], confidence, ocr_quality, provider_versions, available_at, expires_at, consent_scope}`. Evidence confidence and risk probability are distinct. Entity reference from QR/text must be matched with consent and authorized scope before linking transfer.

### A4.5 Risk fusion and calibration

Do not manually average incomparable probabilities or count correlated graph features twice. Fit late-fusion meta-model (logistic regression first) on **out-of-fold, forward-time** base scores with missing indicators; separate calibration set for Platt/temperature or isotonic (depending on sample count); test once on frozen future window. If insufficient APP labels to calibrate unified score, label as heuristic score and do not claim probability. Store per-task confidence, risk probability/score type, freshness, explanation reasons. Select threshold on validation based on cost/false positive budget and capacity; publish versioned tradeoff curves internally. Never expose exact scores or rules to consumer UI.

Pseudo-logic:

```text
validate current intent and principal scope
load current historical feature snapshot; check freshness and missingness
run tabular predictor (if model healthy)
read valid graph/evidence features, else set explicit missing flags
compute fused risk estimate + uncertainty + reason references
apply approved deterministic policy using risk estimate, source trust,
  freshness, user confirmation requirements and operational health
persist immutable decision (or defined degraded response)
return action and appropriate audience-specific explanation
```

### A4.6 Policy engine & intervention semantics

| Action | Meaning | Required controls |
|---|---|---|
| ALLOW | No policy intervention required for this sandbox intent | Normal explicit transfer confirmation; not guarantee safe |
| WARN | Meaningful risk indicators | Context-specific warning, user may cancel or verify independently; acknowledgment bound to intent |
| STEP_UP | Additional identity or contextual check required | Simulated challenge; identity success alone does not clear APP risk; reevaluate as needed |
| HOLD | Temporarily pause before posting | Create review case, expiry, cancel option, no auto-release without fresh review |
| DENY | Policy refuses current sandbox intent | Reason category, human review/appeal when appropriate; no external account freeze |

Policy separates `risk_estimation` from `action`. Strong verified tag may justify hold under approved sandbox policy; report count/unverified tag/LLM text alone must not hard-deny. Policy versions contain typed predicates, reason templates, expiry, priority, approval metadata, validation metrics. Conflict resolution explicit (restrictive action within scoped approved rules; distinguish operational unknown from fraud). New rules tested in shadow; analyst cannot edit/activate policy; risk engineer cannot self-approve. No automatic permanent blacklisting.

### A4.7 AI Investigator (bounded agent)

Purpose: reduce analyst search time, not replace decision maker. Single orchestrated workflow: collect evidence -> hypotheses -> retrieve missing sources -> structured brief -> verify -> human review. 4–8 tool calls maximum configurable, 30 s job deadline target; async. Use smaller classifier/routing for routine retrieval; LLM only for ambiguous summaries. Agent has no write/approval/ledger/network tools. Credentials read-only and case-scoped; all output treated as untrusted.

| Tool | Typed inputs | Output / constraint |
|---|---|---|
| get_case | case_id | authorized case snapshot |
| get_transaction_timeline | case_id, transaction_id | bounded events, provenance |
| get_decision_evidence | case_id, decision_id | frozen features/reasons, analyst visibility |
| get_graph_neighborhood | case_id, entity_id, as_of, relation_filter | bounded allowed graph, no arbitrary Cypher |
| get_verified_reports | case_id, entity_id | verified/report statuses, masked fields |
| retrieve_knowledge | case_id, query, limit | curated docs, source versions, tenant ACL |

Output JSON schema:

```json
{
  "case_id": "case_demo_01",
  "summary": "Evidence suggests a potential scam; verification is pending.",
  "hypotheses": [
    {
      "category": "POTENTIAL_APP_SCAM",
      "confidence_band": "MEDIUM",
      "supporting_evidence_ids": ["ev_demo_1", "decision_demo_1"],
      "counter_evidence_ids": [],
      "unknowns": ["Recipient relationship not independently verified"]
    }
  ],
  "recommended_next_steps": ["REQUEST_HUMAN_REVIEW"],
  "limitations": ["Synthetic case; evidence incomplete"]
}
```

Verifier checks each cited ID belongs to case and authorized scope, source timestamp/version, span/field consistency, action allowlist, unsupported numeric/entity claims. Reject or mark unsupported assertions; display partial verified brief or abstain. Verifier does not magically guarantee semantic truth: sample human audits and measure citation support. Retrieval source ACL enforced before search, not post-filter. Curated knowledge index with source URL/date/revision (Postgres FTS + pgvector optional); public educational documents only, no confidential report indexing across users. No agent memory across cases unless explicitly approved case-scoped storage. Do not turn raw malicious input into instructions. Test prompt injection with benign inert canaries, never execute them.

## A5. Data strategy, simulation & research reproducibility

### A5.1 Data inventory

| Dataset/source | Use | Limits / conditions |
|---|---|---|
| IBM AML-Data [R12–R13] | Graph/AML comparative benchmark | Synthetic AML labels, not APP; data CDLA-Sharing-1.0 vs repo Apache-2.0; comply attribution/redistribution |
| IBM AMLSim [R18] | Optional simulator/reference for transaction networks | Older dependencies; use isolated import/export, avoid coupling runtime |
| DGraph [R14] | Optional financial graph anomaly node classification | Social/contact edges not payment transfers; verify availability/license, not APP ground truth |
| Vietnamese SMS dataset repo [R19] | Candidate text scam classification data | Self-described data provenance; verify license, consent, duplication, redaction, release/access; if unclear, do not use |
| MoMo public safety articles [R2–R4] | Curated education taxonomy and advice | Not raw fraud training records; paraphrase or link, respect rights |
| Google Safe Browsing [R17] | Optional URL reputation noncommercial integration | Terms, freshness, attribution and privacy; do not treat absence as safety |
| SentinelPaySim (own) | APP transfer/evidence/graph cross-modal benchmark | Synthetic labels, distribution assumptions explicit; no real-world performance claims |

No claim these datasets are joined records of the same users. Do not join real dataset identity/graph with synthetic wallet as if real. Store separate benchmark domains and label tasks; report metrics independently.

### A5.2 SentinelPaySim design

Seeded generator with configurable households, accounts, merchants, recurring obligations, ordinary transfers and spending, changing user activity, seasonal patterns, new-account onboarding, benign edge cases, confirmed simulated suspicious outcomes. Synthetic evidence uses redacted/inert text templates about warning signs, not realistic deployable phishing templates or live links. Domain `example.invalid`; account/device IDs clearly fake. Generate consent flags and realistic missing evidence patterns independent of fraud label; both benign and risky scenarios may have evidence. Keep scenario manifest and label oracle in restricted offline output. No generator scenario IDs, future outcome, label-derived filenames, or random seed available to model runtime.

**Datasets to produce:**

- Dev: ~20k transfers, ~1k accounts; fast test, deterministic fixtures.
- Benchmark: ~1M attempted transfers, ~50k accounts, 90-day simulated history; sweep prevalence and missingness; no claim representative of Vietnam.
- Scale profile: configurable 5M+ events for pipeline stress; only if hardware permits. Preserve event mix and test distributions.
- Evidence pack: target 2k+ redacted/synthetic texts and screenshots across benign, suspicious, unclear classes; enough samples for test confidence intervals; optional audio only if valid rights.
- Case benchmark: target 100+ adjudicated synthetic cases with ground truth evidence IDs; at least 30 ambiguous/inconclusive examples; analyst answer key not in retrieval index.

### A5.3 Scenario suite (defensive, sandbox only)

Add high-degree entity, duplicate alerts, group correction and pagination fixtures from §5.3 to the following v1.1 scenarios.

| Scenario | Expected behavior under approved test policy |
|---|---|
| Normal recurring transfer | Allow after normal confirmation |
| Legitimate first-time recipient | No automatic fraud claim; evaluate context |
| Legitimate unusually large expense | Evaluate, avoid disproportionate intervention |
| User shares suspicious impersonation evidence | Scam Check warning/uncertainty with supporting spans |
| Reported but unverified receiver | Review signal only, no hard denial from report alone |
| Verified sandbox risk tag | Appropriate warning/hold under policy |
| Evidence not ready | Evaluate available signals; no hang |
| New recipient with missing graph embedding | Tabular fallback, explicit data quality |
| Suspicious account cluster in simulated network | Graph signal, analyst evidence; no guilt by association |
| ATO-like new session indicators | Step-up or review under policy |
| Benign shared device | Weak signal, no automatic hard denial |
| Benign invoice dispute | Civil dispute / inconclusive label, not fraud |
| User cancels after warning | Cancel without ledger posting; no confirmed fraud label automatically |
| Report retraction | Revoke tag, future evaluation ignores revoked signal |
| Analyst-approved release | Fresh risk evaluation, then normal commit |
| Late historical event | Correct future features, preserve past decision snapshot |
| Duplicate payment request | Same intent/receipt, single ledger posting |
| Stale decision or changed amount | Reevaluate; reject stale authorization |
| Malformed/hostile evidence | Quarantine/uncertain; no tool side effects |
| Model server unavailable | Explicit degraded policy; no silent allow |

### A5.4 Leakage prevention and train/test splits

Use forward time split example 60% train / 20% validation+calibration (split internally into tuning and calibration) / 20% final test with enough mature labels. Also group by household/campaign/template families where relevant; holdout novel scenario family and unseen account cohort; report cohort differences. Avoid overlap of nearly identical text screenshots across splits. Feature scaling and graph training fit only on historical train data. Graph evaluation builds snapshot as of each time; no full future graph embeddings. Delayed labels use `known_at` not just event time. Freeze final test manifests and hash; no hyperparameter tuning after seeing test. Repeat 3+ seeds and bootstrap confidence intervals grouped by user/campaign as appropriate. Report per-dataset prevalence and class definitions; never compare AP across different prevalence without context.

### A5.5 Dataset/model documentation

`data_card.md`: source, license, collection/consent, redaction, generation seed/config, split, label semantics, missingness, known limitations, deletion policy. `model_card.md`: intended use, not intended use, artifact hash, feature schema, train versions, metrics with CI, calibration, subgroup/error analysis, latency, fallback, approval. Dataset registry manifest holds checksum and acquisition script; no raw personal data in git. Experiment commands pinned via lockfiles and container digest. Public repository uses only redistributable/synthetic fixtures.

## A6. Evaluation, benchmarks and acceptance thresholds

Product outcome and large-volume investigation metrics in §5 and §7 supplement the following technical benchmarks. All numbers below are **proposed engineering targets for sandbox**. They are not achieved results, not external claims, and must be reported with workload/hardware/split. Where threshold depends on available labels, baseline and measurement determine final gate; do not tune on test to meet it.

### A6.1 Metrics

| Area | Metric | Proposed release/experiment gate |
|---|---|---|
| Ranking | Average Precision / PR-AUC (define computation), ROC-AUC secondary | Report B0–B5 on identical splits; compare relative delta + CI; no arbitrary high accuracy claim |
| Detection | Recall at fixed FPR (e.g. 1% and 0.1% on sandbox validation), precision at review budget | Report with prevalence and confusion matrix; select operating point on validation |
| Calibration | Brier score, reliability plot, ECE with bin specification | Compare before/after calibration; no probability claim when calibration unsupported |
| Graph | AP/recall delta vs B2, cold-start and held-out family | Promote graph only if quality/cost tradeoff justified; publish negative results |
| Evidence | Macro-F1, class recall, OCR CER, span precision, abstention | Evaluate separate noisy/missing and paired cohort; no regression in benign cases beyond agreed budget |
| Business | Simulated prevented confirmed fraud value; false intervention rate; warning cancel/verify | Report on simulator only; no inferred real prevented loss |
| Analyst | Median triage time, evidence citation support, disposition correctness | Compare manual vs assisted on fixed case pack, blind review where feasible; target >=95% verifiable citation support, zero unauthorized tool side effects |
| Risk latency | p50/p95/p99 including HTTP + queue | p95 <=100 ms, p99 <=250 ms at 200 req/s sustained on disclosed local hardware; adjust explicitly if hardware cannot meet |
| Event throughput | events/s and lag | Target >=1,000 events/s 15-min stress; lag/freshness p95 <=5 s under stated load, separate backfill test |
| Consumer API | p95 create/evaluate transfer | Target <=400 ms excluding human interaction; commit target <=300 ms on local setup |
| Ledger | Duplicate postings, unbalanced entries | 0 observed across concurrency, replay, crash and property tests |
| Security | Cross-tenant leaks, unauthorized commits, raw secrets in logs | 0 observed in test suite; not proof universal security |
| Recovery | Crash/restart replay, stale decision handling | No silent authorization bypass; target 60 s recovery of simulated service with no lost committed posting |
| Drift | feature shift, missingness, delayed performance | Alert on injected drift; require review, not auto-retrain/promote |

At prevalence 0.1%, even a 99% specificity model can create many false positives. Example synthetic math: 100k transactions, 100 positives, 80% recall, 1% FPR => 80 TP and ~999 FP, precision ~7.4%. This is why accuracy and recall alone are insufficient. Report alert volume relative to capacity and compare value-weighted outcomes.

### A6.2 Offline test matrix

| Run | Input | Comparison |
|---|---|---|
| E01 | Rules | baseline operational burden |
| E02 | Logistic regression | simple trainable baseline |
| E03 | LightGBM | tabular ML |
| E04 | E03 + temporal graph aggregates | graph feature lift |
| E05 | E04 + GNN embeddings | added GNN value and inference overhead |
| E06 | E04/E05 + evidence | multimodal lift, availability cohort |
| E07 | full fusion calibrated vs uncalibrated | Brier/ECE and decision tradeoffs |
| E08 | missing graph/evidence + cold-start | resilience and selection bias |
| E09 | held-out time/campaign/templates | generalization |
| E10 | cached embedding vs online bounded graph baseline | latency/quality/cost |
| E11 | investigator manual vs bounded agent | case accuracy, time, supported evidence |
| E12 | generic vs contextual warning simulation | intervention burden/utility; no real-user causal claims |

Metrics scripts read prediction artifacts with immutable IDs and labels separate. Save `metrics.json`, `confusion_matrix.csv`, `threshold_curve.csv`, `reliability.png`, `pr_curve.png`, latency raw histograms, `benchmark_manifest.json`. Keep per-run model/config hashes and resource info. Avoid choosing graph/LLM only because they look advanced.

### A6.3 Operational policy optimization

Define validation objective `expected_cost = C_FN*FN + C_FP*FP + C_review*review_count + C_friction*stepups` (costs synthetic and scenario-dependent, sensitivity analysis required). Add capacity constraint max cases/day and fairness/error review across allowed non-sensitive cohorts (new/returning, device novelty, missingness, amount bucket). Hold and deny require more conservative evidence/approval. Avoid publishing live thresholds to user-facing UI. Shadow tests use proposed actions without enforcing; compare event distributions and human review burden. Real-world deployment would require governance, actual cost estimates, randomized/ethical evaluation and compliance approval.

### A6.4 Research-to-experiment contract (retained from v1.1)

| Experiment | Paper lineage | Câu hỏi / setup | Artifact & promotion evidence |
|---|---|---|---|
| E03–E04 | LightGBM [R21], Hertha [R9], GADBench [R20] | Tabular-only vs point-in-time graph aggregates, cùng tập giao dịch, split và review budget | AP, recall@FPR, time-based bootstrap CI, cold-start/campaign results |
| E05 | GraphSAGE [R24], PC-GNN [R25] | B3 vs B3+GNN; weighted vs balanced sampler; sampler chỉ nhìn training graph | Performance delta, resource use, variance per seed; giữ B3 nếu B4 không có lift đủ đáng kể |
| E10 | BRIGHT [R11], HT-GNN [R27] | Offline cached embedding vs bounded online graph lookup/inference; giống workload và hardware | End-to-end p50/p95/p99, cache staleness, miss rate, throughput, memory, quality impact |
| E06 | PhoBERT [R28], PhishIntention [R29] | So text n-gram, transformer, OCR + text, optional visual cues; paired-evidence and missing-evidence cohorts | Macro-F1 per class, OCR CER, supported spans, coverage, false alerts, latency; riêng content classification và APP outcome |
| E07 | Guo et al. [R22], Saito & Rehmsmeier [R23] | Uncalibrated vs Platt/isotonic or temperature for neural logits; calibration set riêng; test không chỉnh threshold | Brier, ECE, reliability plot, AP và recall/precision at chosen operating point |
| E09 | Hertha [R9], drift paper [R26] | Rolling time windows, held-out synthetic campaign/template, account cold-start, graph missingness | Per-window AP/recall, drift/freshness alerts; unknown labels không coi negative |
| E12 | USENIX warning research [R30–R31] | Generic warning vs contextual warning with explicit verification action; consented sandbox tasks if available | Comprehension, verification/cancel choice, false-interruption/friction, completion time; no real prevented-loss inference |

Protocol: freeze dataset manifests before test; train/validation/calibration/test chronological, enforce label availability time and tenant isolation; compare matched seed/config budget (at least 5 seeds where stochastic, deterministic runs documented), report paired uncertainty using time/campaign-aware bootstrap if feasible. No test-set hyperparameter selection. Publish counts, prevalence, exact AP computation, threshold choice, review capacity, version and hardware. For evidence model, report coverage and selection bias. For simulator, report separately by scenario; public AML and SMS tasks separate from APP. If confidence intervals are wide, report inconclusive rather than win.

**Proposed promotion gate** (not a published research result): pre-register minimum useful lift and tolerance with validation data before final test, e.g. +3 percentage points recall at same FPR for candidate, or comparable detection with >=20% p95 latency reduction, without unacceptable regression in protected evaluation cohorts, calibration, review burden or system SLO. These example values are engineering hypotheses; revise in ADR with reason *before* test. Require no leakage, invariant/security gates, reproducibility and fallback; if no candidate meets them, ship the strongest simpler model and record negative result. Not necessary to achieve all targets to honestly publish research, but production-like path must pass safety gates.

**Reference reproduction vs adaptation:** first run a small public graph benchmark using GADBench (record task and code version), then run E03–E10 on the Sentinel temporal sandbox. Do not compare a static graph node AP directly to APP transaction AP. Reproduce a comparable public configuration only if licensed data, hardware and code support it; otherwise mark adapted, not replicated. CPU demo must remain usable without GPU or paid LLM.

## A7. Security, privacy & governance

### A7.1 Threat model

| Threat | Controls | Tests |
|---|---|---|
| Cross-tenant IDOR | Derived tenant scope, row-level/service ACL, composite FK, scoped object URLs, query-time graph/RAG ACL | Swap tenant/resource IDs across all routes and async jobs |
| Unauthorized payment / state bypass | Server state machine, signed/bound short-lived authorization, role separation, row lock, policy recheck, no client trust | Stale/replay/changed amount/invalid approval/concurrent commit |
| Session compromise | OIDC, short-lived tokens, rotation, revoke, step-up sandbox, secure cookies, CSRF protection | Expired token, session revoke, challenge reuse, CSRF |
| Fake or coordinated reports | Rate limiting, dedup, source trust, verification and revocation, appeal | Duplicate report never causes automatic hard deny |
| Malicious evidence file | Allowlist MIME + magic bytes, size/time limits, quarantine, sandbox decoding, no active HTML, no URL fetch | Benign malformed fixtures, oversized file, inert embedded canary |
| SSRF / unsafe URL | Parse only; fixed approved provider egress, no arbitrary fetch/redirect, deny private/metadata networks | Mock private/invalid host requests rejected |
| Prompt injection | Evidence treated as data, bounded read-only tools, ACL before retrieval, output schema/verification, no arbitrary code | Inert prompt injection canaries; no tool or policy mutation |
| Model/feature poisoning | Verified labels only, provenance, immutable datasets, approvals, outlier checks, audit, train-serving parity | Revoked labels excluded, hash mismatch rejected |
| Replay/outbox duplication | Request hash/idempotency, unique event/posting IDs, monotonic aggregate revisions, dedup | Retry after commit-before-response and consumer restart |
| Sensitive data leakage | Redaction, encryption, scoped HMAC, masked graph, log filtering, provider opt-in, deletion policy | Scan logs/artifacts, unauthorized access and deletion workflow |
| Supply chain / secret leak | Pinned lockfiles/digests, SBOM, dependency/container scanning, secret scanning, CI PR reviews | Build rejects committed secret and critical unapproved finding |
| Denial of service | Per-tenant quotas, concurrency caps, queues, deadlines, circuit breakers, workload limits | Burst and sustained load, evidence queue saturation |

### A7.2 Privacy baseline

- Privacy by design: minimum needed fields; use sandbox pseudonyms, integer amount, opt-in context; no sensitive trait inference. Do not require content upload for all transfers. Consent explicit per purpose; distinguish processing for immediate check from optional research/learning.
- Data retention defaults for demo (configurable policy assumptions, not statutory durations): raw evidence 7 days; sanitized case evidence 30 days unless authorized investigation retention; decision metadata/audit 90 days; synthetic fixtures until reset. Enforce scheduled deletion, object storage versions and backups lifecycle. For user deletion, remove eligible raw/derived data, invalidate cache and index, preserve minimal audit tombstone if necessary, handle exceptions explicitly. Keep no real personal identifiers in public repo.
- Encrypt in transit; encryption at rest for storage; envelope encryption/key rotation for sensitive values. Hash/HMAC where appropriate; do not treat hashes as anonymization. No raw evidence in Kafka event payload, traces, logs, metrics labels or prompts to external provider without explicit permissible consent. Use object references and scoped service access.
- App sandbox only. Any real pilot requires written privacy impact assessment, legal review of applicable Vietnamese personal data/payment requirements, data residency/retention decisions, incident response and data-subject rights, vendor DPA/security assessment and financial compliance ownership. This spec does not assert regulatory compliance or eligibility for real data access.

### A7.3 Human governance

RBAC: CONSUMER (own), ANALYST (assigned/scoped cases), REVIEWER (approval and appeal), RISK_ENGINEER (draft policy/model), RISK_APPROVER (separate approval), ADMIN (tenant/configuration, no arbitrary financial writes), LAB_OPERATOR (synthetic namespace only), SERVICE_IDENTITY (minimal scopes). Separate roles where possible; seed distinct demo users. Evidence source badges: UNVERIFIED, VERIFIED, REVOKED, MODEL_INFERENCE. All overrides require reason and traceable actor. Emergency kill switch disables model/agent use and activates degraded policy; it does not disable payment authorization. Audit append-only at application level; optional hash-chain/checkpoints detect tampering, not claim blockchain/absolute immutability.

## A8. Reliability, observability & operations

### A8.1 Failure handling matrix

| Failure | Expected behavior | Recovery |
|---|---|---|
| Risk model timeout | Return explicit DEGRADED decision; approved rules/data freshness determine review or temporary retry. Never silently allow because dependency failed. | Circuit breaker, last-known-good model, fresh evaluation before commit |
| Redis stale/unavailable | Mark missing; fallback validated minimal snapshot/rules if allowed, otherwise hold/retry. No expensive unbounded DB query. | Rebuild from stream, freshness check |
| Kafka outage | Core commit/outbox atomic if authorization still valid and policy allows; stop or degrade if risk data stale. | Publish backlog, idempotent processing, monitor lag |
| PostgreSQL unavailable | No successful payment or case write response; return retryable error. | Restore and retry idempotently, verify ledger |
| Graph store down | Cached valid features or missing flag; relationship query temporarily unavailable, with case/timeline fallback. | Replay projection, compare counts/checksums |
| Evidence/LLM worker down | Job pending/retry/failed with clear status; risk API independent. | Backoff, retry cap, DLQ, no false safe output |
| Model activation incompatible | Reject checksum/schema mismatch; continue last-known-good artifact. | Restore previous model, record rollout incident |
| Consumer retry after lost response | Return same persisted transfer/receipt. | Request hash and unique posting constraint |
| Late or duplicate events | Dedup/revision check; update future state only. | Controlled replay, no payment side effect |
| Reviewer races with cancel/expiry | Transactional state validation; losing operation gets conflict. | Refresh state; never reopen terminal intent |
| Provider rate limit | Queue or local fallback; no unlimited retries. | Quota/circuit breaker, user-visible uncertainty |

### A8.2 Metrics, logs, traces and alerts

Prometheus counters/histograms: `risk_requests_total{action,model_version,status}`, `risk_latency_seconds`, `risk_degraded_total`, `feature_age_seconds`, `feature_missing_total`, `event_consumer_lag`, `evidence_job_duration_seconds`, `investigation_tool_calls`, `case_queue_age_seconds`, `ledger_invariant_violations_total`, `idempotent_replay_total`, `model_prediction_distribution`, `verified_label_delay_seconds`. Avoid account/user IDs as metric labels. OpenTelemetry trace propagation from consumer request through risk API/DB/outbox/worker; link async traces by event ID. Structured JSON logs with request/trace IDs, sanitized fields, access policies and retention.

Alert examples: p95 risk latency over target for 5 min; degraded decision rate above baseline; stale feature p95 above configured target; ledger invariant violation >0 immediate; backlog and DLQ growing; evidence failures; model calibration/performance drift when mature labels arrive; suspicious increase in policy override frequency. Alerts include service, window, model/policy version, dashboard and runbook link. Alert thresholds are configurable operational targets; tune using load tests.

### A8.3 Runbooks

- Risk timeout: inspect traces/model health/Redis freshness, activate degraded policy, validate no unauthorized commits, rollback bad artifact, re-evaluate stale intents.
- Event lag: inspect partition consumer health, check outbox backlog, scale worker if safe, replay idempotently, verify snapshot freshness.
- Ledger incident: stop sandbox commits, preserve audit, run invariant and reconciliation check, use compensating entries only after approval.
- Model drift: check input schema, missingness, delayed labels, compare shadow model, review error slices, approve retrain or rollback. No automatic promotion solely on drift alarm.
- Privacy incident: revoke scopes/keys, isolate affected component, preserve minimal audit, assess scope, delete/rotate as appropriate and document corrective action. Real deployments need formal incident reporting.

## A9. Engineering stack, repository structure & deployment

### A9.1 Technology selections

| Layer | Default | Alternatives / decision rule |
|---|---|---|
| Frontend | Next.js + TypeScript (styling/component choices TBD) | Responsive web implementation proposed; native app only if sharing flow demonstrably needs it; visual design TBD |
| Core | Java 21 + Spring Boot + Spring Security + Flyway | Modular monolith; split services only after bottleneck/isolation evidence |
| AI | Python 3.11+ + FastAPI + scikit-learn + LightGBM | PyTorch/PyG offline; ONNX serving only if supported and faster in benchmark |
| Streaming | Kafka + Kafka Streams | Flink for measured complex event-time/state need, not both by default |
| Stores | PostgreSQL, Redis, Neo4j, MinIO-compatible object store | Parquet/DuckDB offline; pgvector optional for curated RAG, no extra vector DB by default |
| ML lifecycle | MLflow, immutable artifacts and manifests | Feast optional if custom feature parity becomes unmaintainable |
| OCR/NLP | PaddleOCR/Tesseract; compact Vietnamese/multilingual model | LLM async fallback, local model/provider adapter |
| Infra | Docker Compose, reverse proxy, GitHub Actions | K8s/Terraform/AWS optional deployment profile, no unnecessary cluster cost |
| Tests | JUnit, Testcontainers, pytest, Playwright, k6 | Property-based testing for ledger/features and adversarial benign fixtures |
| Observability | OTel + Prometheus + Grafana | Logs via structured JSON; Loki optional |

Pin compatible versions in `pom.xml`/Gradle wrapper, `uv.lock` or equivalent, `pnpm-lock.yaml`, Compose image digests. Exact versions must be verified at implementation time; this spec does not claim latest dependency versions or production compatibility.

### A9.2 Repository structure

```text
sentinel-fraud-intelligence/
  README.md
  SPEC.md
  DESIGN.md                 # add only after visual design is approved
  LICENSE
  .env.example
  compose.yaml
  Makefile
  apps/
    web/                    # protect, investigate, risk, lab capabilities; routes TBD
  services/
    core/                   # auth, wallet, policy, cases, reports, outbox
    risk-api/               # online features, predictors, fusion, decision schema
    intelligence-worker/    # evidence, async investigator, projection tasks
  streaming/
    feature-builder/        # event schemas, aggregate updates, graph projection
  ml/
    datasets/               # adapters, manifests, data cards (no raw PII)
    features/               # point-in-time feature definitions and parity tests
    training/               # baseline, graph, evidence, fusion, calibration
    evaluation/             # metrics, ablations, benchmark runner
    registry/               # model card templates, promotion checks
  simulator/
    sentinel-pay-sim/       # seeded worlds, safe fixtures, replay
    scenarios/              # manifest/config and offline ground truth separated
  contracts/
    openapi/
    events/
    model-schemas/
  infra/
    compose/
    observability/
    k8s/                    # optional profile
    terraform/              # optional profile
  tests/
    integration/
    contract/
    e2e/
    security/
    load/
    fault-injection/
  docs/
    research.md
    architecture/
    adr/
    threat-model.md
    runbooks/
    data-cards/
    model-cards/
    evaluation-report.md
    demo-script.md
  .github/workflows/
```

### A9.3 Developer experience (required CLI targets)

These are interfaces to implement, not currently existing commands:

```bash
cp .env.example .env
make bootstrap          # validate dependencies, init local sandbox secrets
make up                 # launch core + risk + worker + required stores
make migrate            # DB schema migrations
make seed               # deterministic demo users/fixtures
make train-baseline     # small CPU demo training, no external data required
make demo               # seeded end-to-end business journeys and outcome evidence
make test               # unit + integration + contract
make test-e2e           # browser workflows
make benchmark          # immutable config, metrics artifact
make load-test          # documented workload, no real endpoint
make fault-test         # local service failures only
make down               # stop stack; keep data unless explicit reset
```

Profiles: `lite` (small deterministic data, CPU, no LLM key required, investigator template fallback clearly labeled), `full` (Kafka + graph + MLflow + evidence OCR + optional model provider), `benchmark` (repeatable load settings), `cloud` (optional). Provide resource estimates from actual measurements; start with 16 GB RAM recommended for full local stack but test and document real requirements. Do not require GPU for baseline; graph training can use optional GPU. Secrets from environment/secret manager, never tracked. Seed users with disposable local credentials only; never publish public demo with default credentials or admin access. Reset deletes only synthetic namespace and requires explicit confirmation.

### A9.4 CI/CD gates

PR: format/lint/types, Java/Python/TS unit tests, DB migrations on clean DB, event schema compatibility, Testcontainers integration, API contract, deterministic simulator hash check, dependency/secret scan, build. Nightly/on-demand: full benchmark, browser E2E, fault matrix, model artifact checks, drift simulations. Build OCI images, generate SBOM, tag with commit hash; deploy sandbox after approved gates. Model artifacts independently versioned; verify checksum and feature schema on startup, readiness probe false until loaded. Rolling deploy with backward-compatible API/schema; migration rollback plan, model/policy rollback independent of code. No production claims before independent audit.

## A10. Testing plan

Include §5.3 scale/correlation, §7 product metrics and §10.3 release gates; these extend the retained technical suite.

| Test suite | Minimum scope |
|---|---|
| Core unit | All legal/illegal transfer and case transitions, amounts, policy precedence, expiry, idempotency request hash |
| Ledger property tests | Random valid transfers and retries, conservation, nonnegative balances, deterministic ordering, reversal correctness |
| Integration | PostgreSQL transaction + outbox, Kafka redelivery, Redis feature updates, Neo4j projection, consent/ACL, async evidence retries |
| Contracts | OpenAPI request/response, event schema compatibility, risk model schema, investigator tool schema |
| ML tests | Point-in-time joins, temporal graph sampler, no label fields, missing features, train-serving parity, calibration artifact, frozen split |
| Evidence tests | Unicode Vietnamese, benign/noisy OCR, malformed images/QR, confidence/abstention, redaction, consent withdrawal |
| Security tests | IDOR/cross-tenant, scope, signed URL, CSRF, expired/replayed intent, inert prompt injection, no arbitrary tool calls, secret redaction |
| E2E Playwright | All WF-01–WF-06 workflows, legitimate payment, warning cancellation, hold reviewer release, duplicate retry, appeal, data deletion |
| Load tests | 200 RPS risk API, 1k events/s stress, mixed cold/warm and missing graph/evidence; disclose concurrent users and hardware |
| Fault tests | Kill risk/Redis/Kafka/worker, DB restart, stale cache, duplicated/reordered events, lost response after commit, reviewer race |
| Manual UX | Vietnamese readability, keyboard navigation, warning clarity, accessible relationship-query alternative, synthetic-data markers |

Test evidence should include reproducible logs, result counts, failing examples and known gaps. Do not fabricate number of tests or coverage before implementation. Target branch coverage >=80% on critical ledger/policy/authorization modules, not blanket repo percentage as a substitute for invariants. Add mutation/property tests where they help. Require zero observed critical correctness/security violations in release suite; report limitations and coverage.

## A11. Research background & hypotheses (retained from v1.1)

Research provenance preserved from the supplied specification, not newly researched or verified in v1.2. These sources justify experiments; they do not establish user outcomes or dictate UI.

### A11.1 Bằng chứng thị trường và research-to-design

| Nguồn | Phát hiện đã công bố | Design implication |
|---|---|---|
| MoMo TechDay 2026 [R1] | Chủ đề AI Assistant, Cybersecurity, Anti-Fraud; AI thay đổi công việc của đội fintech và trải nghiệm người dùng. | Một sản phẩm thống nhất consumer protection + fraud analyst assistant + cybersecurity. |
| MoMo [R2–R4] | Công bố theo dõi bất thường, cảnh báo người nhận, can thiệp trước chuyển tiền, xác thực bổ sung và tiếp nhận báo cáo lừa đảo. | Cảnh báo tài khoản đơn thuần không phải novelty. Xây evidence fusion, decision replay và investigation workflow. |
| MoMo [R3] | Công bố hơn 10.000 người được cảnh báo/ngày và 99,5% người thấy cảnh báo dừng kiểm tra trước khi quyết định. | Đo hành vi sau cảnh báo; số dừng kiểm tra không bằng số fraud đã ngăn. Đây là số tự công bố, không phải benchmark độc lập. |
| SIMO, thông tin SBV qua VietnamNet/VOV [R5–R6] | Cuối tháng 7/2026: khoảng 4,9 triệu cảnh báo, 1,6 triệu giao dịch dừng; dữ liệu tháng 3/2026 cũng cho thấy quy mô cảnh báo lớn. | Thiết kế adapter threat intelligence có provenance, TTL, revocation; không giả định quyền truy cập SIMO. |
| PSR/FCA [R7–R8] | APP scam khác unauthorized fraud: nạn nhân bị lừa tự gửi tiền. | OTP đúng không chứng minh giao dịch an toàn. Lưu outcome/claim riêng và tránh chỉ tối ưu ATO. |
| BIS Project Hertha (05/06/2025) [R9] | Trên dữ liệu mô phỏng 1,8 triệu tài khoản và 308 triệu giao dịch, payment-network analytics hỗ trợ tìm thêm 12% illicit accounts; cải thiện 26% khi nhận diện hành vi mới. | Graph intelligence là bổ sung cho thông tin cục bộ; đánh giá cold-start/novel-pattern holdout. Không lấy kết quả BIS làm cam kết của Sentinel. |
| BIS Project Aurora [R10] | Thử nghiệm collaborative analytics cho AML cho thấy tiềm năng tăng phát hiện mạng lưới và giảm false positives. | Nghiên cứu network-level signals có tối thiểu hóa dữ liệu; demo multi-PSP chỉ dùng các tenant sandbox. |
| BRIGHT (2022) [R11] | Tách offline entity embeddings và realtime prediction, xử lý temporal leakage; paper báo cáo giảm P99 latency hơn 75% trong setup của tác giả. | Tách graph training/refresh khỏi synchronous risk gate; benchmark trực tiếp trên cùng hạ tầng với baseline. |
| IBM, NeurIPS 2023 [R12–R13] | Synthetic AML benchmark có ground truth và dữ liệu công khai. | Dùng để benchmark graph/AML, không dùng làm bằng chứng APP performance. |
| DGraph, NeurIPS 2022 [R14] | Financial graph anomaly benchmark khoảng 3M nodes, 4M dynamic edges; nhãn cấp node, graph social/contact. | Optional research track node classification; không giả định cạnh là chuyển tiền. |
| OWASP GenAI Top 10 2026 [R15–R16] | Prompt injection và excessive agency có thể làm agent thực hiện hành động ngoài ý định. | Treat evidence as untrusted; bounded tools read-only, strict schema, human approval. |

### A11.2 Distinguish the problem

| Type | Definition | Sentinel support |
|---|---|---|
| APP scam | Người dùng bị lừa tự xác nhận chuyển tiền | Primary: kết hợp evidence, recipient, transaction context |
| ATO | Người khác chiếm quyền rồi thực hiện giao dịch trái phép | Secondary: session/device anomaly + step-up authentication |
| Suspicious recipient | Người nhận có tín hiệu nghi vấn, chưa chắc đã gian lận | Secondary: cảnh báo dựa trên nguồn, confidence và thời hạn |
| AML | Phát hiện dòng tiền có dấu hiệu rửa tiền | Research dataset/graph task phụ; không tự động kết luận phạm tội |
| Merchant/card fraud | Giao dịch thương mại, chargeback hoặc thẻ gian lận | Ngoài core scope, có thể làm adapter sau |
| Civil dispute | Tranh chấp dịch vụ/hàng hóa | Không tự động gắn nhãn fraud, phải phân loại riêng |

### A11.3 Research gap / hypothesis

- H1: Evidence được người dùng chia sẻ (ảnh/tin nhắn/QR) cải thiện phát hiện APP so với transaction-only model trên cùng test population.
- H2: Graph context (chỉ dùng lịch sử có sẵn tại thời điểm quyết định) cải thiện recall hoặc precision trong nhóm receiver cold-start/novel behavior.
- H3: Cached temporal graph embeddings có thể đạt latency budget tốt hơn online graph traversal với mức chất lượng chấp nhận được.
- H4: Bounded evidence-first investigator giúp giảm thời gian triage so với điều tra thủ công, không tăng unsupported claims.
- H5: Risk-tiered intervention cải thiện tỷ lệ dừng giao dịch giả lập có hại ở cùng friction budget so với một cảnh báo chung.

Novelty là **giả thuyết kỹ thuật cần được kiểm chứng**, không khẳng định đây là giải pháp đầu tiên hoặc tốt hơn MoMo production. Đặc biệt H5 chỉ đánh giá bằng mô phỏng hoặc usability study có đồng ý; không suy ra hành vi thật từ simulator.

### A11.4 Research reading list — nguồn học thuật và mức độ áp dụng

Đây là research-driven engineering project, không yêu cầu tự xuất bản paper. Nguồn được phân loại: **Core** = bắt buộc nghiên cứu/triển khai ý tưởng và kiểm chứng; **Candidate** = thử nếu có dữ liệu/tài nguyên phù hợp; **Context** = cơ sở nghiệp vụ hoặc phương pháp, không phải thuật toán bắt buộc. Hội nghị/tạp chí uy tín không thay thế kiểm tra tính phù hợp của task, data split và khả năng tái lập. Các số liệu dưới đây thuộc riêng thiết lập của tác giả.

| Priority | Công trình / link | Venue & year | Kết quả / đóng góp và giới hạn | Quyết định cho Sentinel |
|---|---|---|---|---|
| Core | [BRIGHT: Graph Neural Networks in Real-Time Fraud Detection](https://arxiv.org/abs/2205.13084) [R11] | ACM CIKM 2022 ([proceedings](https://www.sigweb.hosting.acm.org/toc/cikm22.html)) | Tách graph embeddings batch và online score; báo cáo P99 giảm hơn 75% trong thiết lập của tác giả. Không phải APP scam benchmark. | Dùng temporal snapshot, cached embeddings, lightweight head; so với online bounded traversal và B3. |
| Core | [GADBench](https://papers.neurips.cc/paper_files/paper/2023/hash/5eaafd67434a4cfb1cf829722c65f184-Abstract-Datasets_and_Benchmarks.html) [R20] | NeurIPS 2023, Datasets & Benchmarks | So sánh 29 mô hình trên 10 dataset; tree ensemble + neighborhood aggregation có thể vượt GNN chuyên biệt. Task static anomalous node detection khác transaction scoring. | B3 là đối thủ mạnh bắt buộc; không mặc định GNN thắng. Dùng [code](https://github.com/squareRoot3/GADBench) làm reference, kiểm tra license và compatibility. |
| Core | [Project Hertha](https://www.bis.org/publications/project-hertha-identifying-financial-crime-patterns-real-time-retail-payment-systems) [R9] | BIS Innovation Hub × Bank of England, 2025 (institutional report, không phải conference paper) | Network analytics hỗ trợ phát hiện thêm 12% illicit accounts và cải thiện 26% với hành vi chưa thấy trong mô phỏng của họ. | So local vs network signals, hold-out campaign và cold-start; giới hạn tenant và data sharing. |
| Core | [Realistic Synthetic Financial Transactions for Anti-Money Laundering Models](https://proceedings.neurips.cc/paper_files/paper/2023/hash/5f38404edff6f3f642d6fa5892479c42-Abstract-Datasets_and_Benchmarks.html) [R12–R13] | NeurIPS 2023, Datasets & Benchmarks | Simulator và AML ground truth giúp so sánh mô hình. AML khác APP; không lấy nhãn AML làm APP. | Dùng [IBM AML-Data](https://github.com/IBM/AML-Data) như external AML task; xây SentinelPaySim cho APP có paired evidence. |
| Core | [LightGBM](https://proceedings.neurips.cc/paper/2017/hash/6449f44a102fde848669bdd9eb6b76fa-Abstract.html) [R21] | NeurIPS 2017 (NIPS 2017) | GBDT hiệu quả về huấn luyện; kết quả paper không phải latency fraud của Sentinel. | B2/B3 baseline; đo training time, CPU inference, AP và fixed-FPR recall. |
| Core | [On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html) [R22] | ICML 2017 | Temperature scaling hiệu quả trên các neural classifier được nghiên cứu; không mặc định tối ưu cho tabular. | Fit calibrator trên calibration split riêng; so Platt/isotonic và temperature scaling cho neural logits. |
| Core | [Precision–Recall vs ROC on Imbalanced Datasets](https://doi.org/10.1371/journal.pone.0118432) [R23] | PLOS ONE, 2015 | PR plot giúp đánh giá binary classifier với class imbalance; precision phụ thuộc prevalence. | AP/PR curve, fixed-FPR recall, precision@review budget và prevalence. |
| Candidate | [GraphSAGE: Inductive Representation Learning on Large Graphs](https://proceedings.neurips.cc/paper_files/paper/2017/hash/5dd9db5e033da9c6fb5ba83c7a7ebea9-Abstract.html) [R24] | NeurIPS 2017 | Học hàm aggregate có khả năng xử lý node chưa thấy; bản gốc không đảm bảo causal temporal graph. | B4: tự áp dụng time-aware sampler; cold-start benchmark. |
| Candidate | [PC-GNN: Pick and Choose](https://doi.org/10.1145/3442381.3449989) [R25] | ACM The Web Conference 2021 | Sampling cho supervised graph learning với nhãn lệch; không dùng nhãn tương lai trong sampler. | So weighted loss với balanced mini-batch trong training, test giữ nguyên prevalence. |
| Candidate | [GNN Robustness to Data Drift](https://ieeexplore.ieee.org/document/11172673/) [R26] | IEEE Access, 2025 | Trên IEEE-CIS, các GNN suy giảm qua thời gian; GraphSAGE ổn định hơn trong thiết lập nghiên cứu. | Rolling temporal windows, drift report, champion/challenger; không tự động retrain/promote. |
| Candidate | [Graph Neural Networks for Real-Time Transaction Fraud Detection in Payment Networks](https://ieeexplore.ieee.org/document/11604901/) [R27] | IEEE SmartNets, July 2026 | Abstract mô tả heterogeneous temporal graph và two-stage inference; tác giả báo cáo 43 ms P95 và recall 65.8% ở FPR 0.1% trên dữ liệu anonymized của nghiên cứu. Chưa tái lập hoặc xác minh data/code availability. | Tham khảo thiết kế hiện đại; không chọn làm baseline bắt buộc hoặc lấy số liệu làm SLO achieved. |
| Core | [PhoBERT](https://aclanthology.org/2020.findings-emnlp.92/) [R28] | Findings of EMNLP 2020 | Vietnamese pretrained LM; paper đánh giá NLP tasks, không xác nhận fraud classifier. | So character/word n-gram logistic với PhoBERT fine-tune và compact multilingual model; kiểm tra license của weights. |
| Candidate | [PhishIntention](https://www.usenix.org/conference/usenixsecurity22/presentation/liu-ruofan) [R29] | USENIX Security 2022 | Kết hợp visual brand/credential-taking intent giúp giảm false alerts trong phishing webpage study. | Chỉ mượn ý tưởng visual + semantic evidence và explanation; xử lý screenshot đã consent, không mở URL nghi vấn trực tiếp hoặc tương tác website sống. |
| Core (UX research) | [URL Inspection Tasks](https://www.usenix.org/conference/usenixsecurity25/presentation/lain) [R30] | USENIX Security 2025 | User study n=2,673: nhiệm vụ hướng chú ý vào URL giúp giảm phishing thành công so với baseline. Đây là email phishing, không phải payment field trial. | Cảnh báo chỉ rõ nội dung cần kiểm tra, hướng dẫn xác minh độc lập; đánh giá usability trên sandbox. |
| Context | [Alice in Warningland](https://www.usenix.org/conference/usenixsecurity13/technical-sessions/presentation/akhawe) [R31] | USENIX Security 2013 | Nghiên cứu trên hơn 25 triệu lượt hiển thị browser warning cho thấy hành vi khác nhau theo thiết kế cảnh báo. | Không dùng generic red banner hoặc forced friction mọi giao dịch; đo comprehension, warning fatigue. |
| Context | [Graph neural networks for financial fraud detection: a review](https://doi.org/10.1007/s11704-024-40474-y) [R32] | Frontiers of Computer Science, online Dec 2024 | Review trên hơn 100 nghiên cứu; hữu ích để hiểu taxonomy và gap, không thay thế benchmark riêng. | Tài liệu related work, không thêm tất cả kiến trúc. |

**Lựa chọn chốt:** BRIGHT (architecture) + GADBench (model selection) + Hertha (network-level business hypothesis). LightGBM/IBM dataset/calibration/PR methodology là nền tảng bắt buộc để kiểm chứng. PhoBERT và USENIX papers phục vụ evidence pipeline và warning UX. Không cần thêm multi-agent framework, GNN phức tạp hoặc paper mới nếu không giải quyết vấn đề rõ ràng.

### A11.5 Research integrity & evidence register

- Mỗi paper dùng trong code có record: `source_id`, title, venue, date, canonical URL/DOI, code URL (nếu có), dataset/license, task/label type, claim, experiment context, `adapted_component`, reproduction status, limitation.
- Phân biệt `READ_ABSTRACT`, `READ_FULL_PAPER`, `REPRODUCED_REFERENCE`, `ADAPTED_TESTED`, `NOT_REPRODUCIBLE`; bản spec hiện mới đối chiếu metadata/abstract và mô tả công khai, chưa chạy code hay tái lập benchmark.
- Không copy kết quả paper vào báo cáo sản phẩm như kết quả Sentinel. Không claim SOTA nếu chưa so đúng task, split, hardware, metric và baseline. Paper mới không có code/dữ liệu độc lập chỉ làm candidate.
- Dataset tiếng Việt [R19] là candidate: repository tự ghi citation IEEE Access 2026, nhưng chưa xác minh được DOI/trang publisher độc lập; không trình bày như bài đã peer-reviewed. Chỉ nhập dữ liệu sau audit license, consent, PII, nhãn spam/phishing và trùng lặp. Không suy từ spam label sang APP fraud label.
- Artifact bắt buộc: `docs/research.md`, `docs/evaluation-report.md`, `docs/data-cards/`, `docs/model-cards/`, `research/references.bib`, `research/experiments/`, `artifacts/benchmark-manifest.json`; lưu commit, seed, configs, hardware và negative findings. Raw evidence/PII không commit.

## A12. References & research provenance

Original v1.1 records research checked 2026-12-13. This revision retains its references without independent re-verification. Primary sources prioritized; links may change. Findings are paraphrased, not copied from the source. Web source claims refer to the public materials, not to independently tested Sentinel results. No private MoMo systems/data were accessed.

- **[R1] MoMo TechDay 2026 — Exam / official contest topic.** https://techday.momo.vn/topic.html — thematic alignment. Page uses JavaScript in normal browser; search index exposed topic text.
- **[R2] MoMo — Hỗ trợ xử lý lừa đảo và lấy cắp tài khoản.** https://www.momo.vn/hoi-dap/momo-ho-tro-xu-ly-lua-dao-va-lay-cap-tai-khoan-nhu-the-nao — AI monitoring and intervention.
- **[R3] MoMo — Kiểm trước tin sau, public security communication (2026).** https://www.momo.vn/tin-tuc/thong-cao-bao-chi/momo-cung-chinh-phu-xay-dung-phan-xa-kiem-truoc-8964 — public self-reported warning/behavior statistics and protection features; not independent effectiveness study.
- **[R4] MoMo — Báo cáo lừa đảo.** https://www.momo.vn/an-toan-bao-mat/bao-cao-lua-dao — reporting and verification product reference.
- **[R5] VietnamNet — Vietnam bank alerts stop 1.6 million suspected scam transactions (Aug 2026 reporting).** https://vietnamnet.vn/en/vietnam-bank-alerts-stop-1-6-million-suspected-scam-transactions-2545014.html — SIMO reported warnings/cancellations through July 2026; cancellation is not confirmed fraud.
- **[R6] VOV — State Bank blocks nearly VND4 trillion in suspected fraudulent transactions (02 Apr 2026).** https://english.vov.vn/en/economy/state-bank-blocks-nearly-vnd4-trillion-in-suspected-fraudulent-transactions-post1280658.vov — SIMO context. Secondary report of SBV figures.
- **[R7] UK Payment Systems Regulator — APP fraud reimbursement protections.** https://www.psr.org.uk/information-for-consumers/app-fraud-reimbursement-protections/ — definition and consumer protection context; UK rules not assumed applicable in Vietnam.
- **[R8] UK FCA — Fraudulent payments.** https://www.fca.org.uk/consumers/fraudulent-payments — distinctions in payment fraud; jurisdiction-specific.
- **[R9] BIS Innovation Hub / Bank of England — Project Hertha: identifying financial crime patterns in real-time retail payment systems (05 Jun 2025).** https://www.bis.org/publications/project-hertha-identifying-financial-crime-patterns-real-time-retail-payment-systems — synthetic network analytics results.
- **[R10] BIS Innovation Hub — Project Aurora.** https://www.bis.org/project/aurora — collaborative AML analytics and privacy challenges; simulated findings.
- **[R11] Lu et al. — BRIGHT: Graph Neural Networks in Real-Time Fraud Detection (ACM CIKM 2022).** https://arxiv.org/abs/2205.13084 ; https://www.sigweb.hosting.acm.org/toc/cikm22.html — temporal graph design, batch/realtime inference; paper-specific latency results.
- **[R12] Altman et al. — Realistic Synthetic Financial Transactions for Anti-Money Laundering Models, NeurIPS 2023.** https://research.ibm.com/publications/realistic-synthetic-financial-transactions-for-anti-money-laundering-models ; https://arxiv.org/abs/2306.16424 — synthetic data and graph evaluation.
- **[R13] IBM AML-Data.** https://github.com/IBM/AML-Data — dataset access, AML labels, separate data license CDLA-Sharing-1.0.
- **[R14] Huang et al. — DGraph: A Large-Scale Financial Dataset for Graph Anomaly Detection, NeurIPS 2022 Datasets and Benchmarks.** https://proceedings.nips.cc/paper_files/paper/2022/hash/8f1918f71972789db39ec0d85bb31110-Abstract-Datasets_and_Benchmarks.html — financial social graph anomaly benchmark; node labels.
- **[R15] OWASP GenAI Security Project — LLM01:2026 Prompt Injection.** https://genai.owasp.org/llm2026/llm012026-prompt-injection/ — untrusted input and architectural trust boundaries.
- **[R16] OWASP GenAI Security Project — LLM03:2026 Excessive Agency.** https://genai.owasp.org/llm2026/llm032026-excessive-agency/ — limited tools, permissions and autonomy.
- **[R17] Google Safe Browsing v5 documentation / terms.** https://developers.google.com/safe-browsing/reference ; https://developers.google.com/safe-browsing/terms — noncommercial restrictions, privacy, attribution and freshness; check latest terms before integration.
- **[R18] IBM AMLSim.** https://github.com/IBM/AMLSim — synthetic banking transaction simulation reference, optional adapter.
- **[R19] Vietnamese Quality-Assured SMS Scam Dataset repository (candidate, self-described provenance).** https://github.com/trannguyenthaituan251209/vietnamese_sms_dataset — verify consent/license and content independently before use; not a peer-reviewed validation claim.

- **[R20] Tang et al. — GADBench: Revisiting and Benchmarking Supervised Graph Anomaly Detection. NeurIPS 2023 Datasets and Benchmarks.** https://papers.neurips.cc/paper_files/paper/2023/hash/5eaafd67434a4cfb1cf829722c65f184-Abstract-Datasets_and_Benchmarks.html ; https://github.com/squareRoot3/GADBench — strong simple graph baselines, static graph task.
- **[R21] Ke et al. — LightGBM: A Highly Efficient Gradient Boosting Decision Tree. NeurIPS 2017.** https://proceedings.neurips.cc/paper/2017/hash/6449f44a102fde848669bdd9eb6b76fa-Abstract.html — efficient tabular baseline.
- **[R22] Guo et al. — On Calibration of Modern Neural Networks. ICML 2017.** https://proceedings.mlr.press/v70/guo17a.html — calibration, neural logits.
- **[R23] Saito & Rehmsmeier — The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets. PLOS ONE 2015.** https://doi.org/10.1371/journal.pone.0118432 — metric selection.
- **[R24] Hamilton et al. — Inductive Representation Learning on Large Graphs. NeurIPS 2017.** https://proceedings.neurips.cc/paper_files/paper/2017/hash/5dd9db5e033da9c6fb5ba83c7a7ebea9-Abstract.html — GraphSAGE, inductive candidate.
- **[R25] Liu et al. — Pick and Choose: A GNN-based Imbalanced Learning Approach for Fraud Detection. WWW 2021.** https://doi.org/10.1145/3442381.3449989 — PC-GNN sampling.
- **[R26] Investigating the Robustness of Graph Neural Networks to Data Drift: A Case Study on Financial Transaction Data. IEEE Access 2025.** https://doi.org/10.1109/ACCESS.2025.3611817 ; https://ieeexplore.ieee.org/document/11172673/ — temporal drift evaluation.
- **[R27] Graph Neural Networks for Real-Time Transaction Fraud Detection in Payment Networks. IEEE SmartNets 2026.** https://ieeexplore.ieee.org/document/11604901/ — recent two-stage candidate, abstract-level evidence; no independent replication.
- **[R28] Nguyen & Nguyen — PhoBERT: Pre-trained language models for Vietnamese. Findings of EMNLP 2020.** https://aclanthology.org/2020.findings-emnlp.92/ ; https://github.com/VinAIResearch/PhoBERT — candidate Vietnamese LM, not fraud-specific benchmark.
- **[R29] Liu et al. — Inferring Phishing Intention via Webpage Appearance and Dynamics: A Deep Vision Based Approach. USENIX Security 2022.** https://www.usenix.org/conference/usenixsecurity22/presentation/liu-ruofan — multimodal phishing evidence concepts.
- **[R30] Lain et al. — URL Inspection Tasks: Helping Users Detect Phishing Links in Emails. USENIX Security 2025.** https://www.usenix.org/conference/usenixsecurity25/presentation/lain — contextual attention and verification task design.
- **[R31] Akhawe & Felt — Alice in Warningland: A Large-Scale Field Study of Browser Security Warning Effectiveness. USENIX Security 2013.** https://www.usenix.org/conference/usenixsecurity13/technical-sessions/presentation/akhawe — warning UX and behavior.
- **[R32] Graph neural networks for financial fraud detection: a review. Frontiers of Computer Science, online 2024.** https://doi.org/10.1007/s11704-024-40474-y — related work taxonomy.

## A13. Critical design ADRs

- ADR-001 APP focus vs generic fraud; taxonomy and ground truth.
- ADR-002 Sync risk gate vs async intelligence; timeout/fallback.
- ADR-003 Modular monolith vs microservices; boundaries and ownership.
- ADR-004 Ledger/idempotency/outbox; delivery semantics.
- ADR-005 Point-in-time features and temporal graph; leakage constraints.
- ADR-006 Model baseline/fusion/calibration; promotion criteria.
- ADR-007 Evidence consent/redaction; no surveillance or arbitrary URL fetch.
- ADR-008 Single bounded investigator vs multi-agent; evidence and permission boundaries.
- ADR-009 Multi-tenant graph privacy; synthetic-only network sharing.
- ADR-010 Retention and model governance; deletion and audit tradeoffs.
- ADR-011 Case/alert grouping, server-side query budgets, source traceability and human correction.
- ADR-012 Product outcome metrics, review capacity, warning friction and acceptance protocol.

