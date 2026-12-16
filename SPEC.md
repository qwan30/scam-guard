# Sentinel AI — Trustworthy Agentic Intelligence & Product-First End-to-End Specification

> **Product:** Financial Scam Prevention & Investigation Platform  
> **Version:** 1.3.1 — Contract-closure design revision, trustworthy decisions, multi-agent & competitive benchmarks | **Date:** 2026-12-13  
> **Status** Active sandbox v1.3.1 + WP01 + [review 1](#review-1). Gate A evidence belongs to build 9da883df. Benchmarks and visual design remain open. See [release gates](docs/release-gates.md).
> **Repository (retained):** `sentinel-fraud-intelligence` | **Language:** Vietnamese + English engineering terms.  
> **Environment:** Independent fintech sandbox, synthetic transactions, no actual MoMo data or integration.

**Nguyên tắc:** Mọi chức năng phải trả lời được: ai cần nó, họ đang gặp vấn đề gì, họ sẽ thực hiện hành động nào tốt hơn nhờ nó, và làm sao kiểm chứng giá trị đó. Công nghệ và UI phục vụ nghiệp vụ, không quyết định phạm vi sản phẩm.

Bản 1.3 hợp nhất toàn bộ SPEC v1.2 được cung cấp và brainstorming: B2B2C, customer journey, intervention, identity/evidence verification, financial reconciliation, independent data/evaluation, NFR, multi-agent, error correction, và competitive benchmarks. Giữ các ID BP-01–09, FR-01–36, WF-01–06, B0–B5, E01–E12 từ bản gốc; bổ sung ID mới, không renumber baseline để tránh mất traceability. Các phụ lục A1–A13 được cập nhật các điểm xung đột; A14 là register trả lời 74 câu hỏi cũ + câu hỏi bổ sung. Không cắt xuống MVP.

**Trạng thái quyết định:** `REQUIRED` = build + test trong full sandbox; `CHALLENGER` = bắt buộc implement/evaluate nếu thuộc core research, chỉ promote khi có bằng chứng; `CONDITIONAL` = optional, cần ghi ADR enable/defer; `UNVERIFIED` = giả thuyết/nguồn chưa xác minh; `BLOCKED_REAL_PILOT` = cần dữ liệu/quyền/legal/partner ngoài phạm vi. Không có số liệu hiệu quả Sentinel đã đo. Tất cả target trong tài liệu là proposed sandbox targets, không phải chuẩn ngành hay SLA cam kết.

**Đọc tài liệu:** §0–10 là product/workflows + roadmap; §11–17 là các contract chi tiết bổ sung (industry, business, trust, data, multi-agent, benchmark, NFR); A1–A13 là engineering implementation; A14 là question-to-decision register; A15 là research verification ledger; A16 là review closure register. §12–18 cùng A1–A3, A7–A10 là normative; §18 xác định contract closure, evidence gates và thứ tự giải quyết xung đột. A16 là review traceability; không thay thế nội dung nghiệp vụ. `DESIGN.md` tách riêng: nếu có bản visual đã duyệt ngoài tài liệu, dùng bản đó; spec này chỉ chốt information/action/UX acceptance, không chọn layout, màu, 3D, graph library hoặc branding.

**Baseline nguồn:** file `Sentinel_AI_SPEC_v1.2_Product_First(3).md`, SHA-256 `e9aae46f5011b7cbd70bcbc5d86242ba99bc255ca3254f741ce4e737d30356df`. Nguồn R1–R32 giữ provenance gốc, chỉ các mục có trạng thái checked ở A15 mới được xác minh lại; R33 trở đi bổ sung nghiên cứu công khai. Không truy cập dữ liệu nội bộ fintech, không chạy benchmark thực tế, không xem việc thiết kế là chứng minh product-market fit.

**Revision provenance (v1.3.1):** sửa từ `Sentinel_AI_SPEC_v1.3_Trustworthy_Agentic_Intelligence(3).md`, SHA-256 `eadc97eda25b9801a5e0e5864967a6124bb64ec230cc93c8ab3dd4a68ee5ef09`. Ba bản v1.3 (1), (2), (3) có cùng SHA-256 khi đọc file. Dựa trên báo cáo Deep Research “Review toàn diện Sentinel AI SPEC v1.3 — Trustworthy Agentic Intelligence” ngày 13/12/2026. Bản sửa giữ 13 BP, 10 WF, 49 FR, 22 NFR, 15 WP và các benchmark IDs gốc. Review priorities RC-P0/P1/P2/P3 độc lập với FR priority. Các lựa chọn mới là quyết định thiết kế sandbox đề xuất để có contract nhất quán, không phải kết quả thực nghiệm hoặc approval đã xảy ra. Review đã khảo sát tài liệu/repo công khai, chưa clone/build/run repo; lần sửa này không tái thực hiện desk research. Xem A16 để biết từng finding, patch, test và trạng thái.

**Readiness:** contract gaps được xử lý ở mức đặc tả. Gate A yêu cầu materialize schema/migrations/fixtures và kiểm thử chéo trước khi tuyên bố contract alpha; Gate B–E và real pilot vẫn chưa pass. Không claim production-ready.

## Tóm tắt quyết định v1.3.1 — đọc trước khi triển khai

| Quyết định | Tại sao | Điều phải chứng minh |
|---|---|---|
| B2B2C, APP scam là trọng tâm | Người dùng có thể tự xác nhận giao dịch do bị lừa; tổ chức cần giảm tổn thất và workload | Proactive protection không phụ thuộc vào upload evidence; giao dịch hợp lệ ít ma sát |
| Ba bài toán đối soát tách biệt | Identity resolution, evidence binding và financial reconciliation có authority khác nhau | Không merge vì trùng tên; không gắn ảnh sai với intent; không ghi sổ sai khi retry |
| Trustworthy decision contract | Mô hình, dữ liệu và agent đều có thể sai | Abstention, source authority, temporal validity, version-fenced commit, correction lineage, appeal |
| Multi-agent investigation bắt buộc triển khai | Case phức tạp có thể phân rã nhiều nguồn | So strong single-agent cùng thông tin/budget; verifier độc lập, phản chứng, không agent nào có quyền thanh toán |
| Không mặc định GNN thắng | Tree ensemble + temporal/streaming graph là đối thủ mạnh | B3/B3a vs B4/B4a, cùng dữ liệu và đo quality–latency–cost; chỉ promote winner đủ điều kiện |
| Incident response và review capacity | Prevention luôn có false negative/positive, analyst có năng lực hữu hạn | Hỗ trợ sau chuyển tiền, trạng thái HOLD rõ, queue/SLA, appeal, không hứa hoàn tiền |
| Evaluation platform là deliverable | Không thể dùng paper hoặc accuracy để chứng minh sản phẩm hữu ích | 7 tầng L1–L7; data/decision/model/agent/system/product, frozen manifests, CIs và negative findings |
| Giữ scope full end-to-end | Người dùng yêu cầu hoàn thiện, không MVP | 49 FR, 22 NFR, 10 WF, 15 WP và 84 câu hỏi có owner/test; chưa có mục nào được ghi pass chỉ vì đã đặc tả |
| Contract closure trước build song song | Review phát hiện ambiguity giữa policy, state, DB, event và API | Gate A: canonical envelope, ledger-derived balance, idempotency, transitions, tenant/privacy + generated artifacts/CI |
| Evidence-gated release | Không đồng nhất spec đầy đủ với hệ thống đã pass | Gate A–E, 18 review findings/RC-T01–18; real pilot tách riêng |

**Các quyết định do bản review đề xuất, cần validate:** B2B2C, HOLD chỉ giữ intent, thời hạn demo, initial LangGraph orchestration, ngân sách agent, NFR numeric targets, champion/challenger margins. Không phải cam kết của ngân hàng. Không chọn model thắng trước benchmark. Audio, FraudGT, external reputation, cross-PSP thực và scale infra nâng cao không được ép ship khi thiếu dữ liệu/quyền/lợi ích; cross-PSP thật ngoài sandbox. Không phát hành production hoặc claim product-market fit từ synthetic tests.

**Navigation:** §0–4 product/persona/user journeys; §5–10 investigation/FR/UX/roadmap; §11 industry references; §12 business rules + schema/API; §13 identity/evidence/correction; §14 data strategy; §15 MAS; §16 benchmark; §17 NFR/release; §18 contract closure và evidence gates; A1–A13 engineering; A14 tất cả câu hỏi và acceptance mapping; A15 source verification và open decisions; A16 review closure register.

## 0. Product definition — Dự án giải quyết bài toán gì?

### 0.1 Vấn đề trung tâm

Một người dùng ví điện tử nhận yêu cầu chuyển tiền từ một bên tự xưng đáng tin cậy. Họ đăng nhập đúng, tự nhập số tiền và tự xác nhận. Hệ thống xác thực thông thường có thể biết chính chủ đang giao dịch nhưng không nhất thiết biết người đó đang bị lừa. Đây là **Authorized Push Payment (APP) scam**. Nếu chỉ phát hiện sau khi ghi sổ, cơ hội can thiệp trước tổn thất đã qua.

Mặt khác, một đội chống gian lận phải kiểm tra nhiều giao dịch, báo cáo và mối liên hệ giữa tài khoản. Họ không thể đọc từng giao dịch, mở toàn bộ đồ thị mạng lưới hay chờ AI tự đưa ra kết luận. Họ cần biết vụ việc nào cần chú ý, tại sao, bằng chứng có đáng tin không, và hành động tiếp theo là gì. Các vấn đề này có thể xảy ra đồng thời: ngăn chặn một giao dịch trước khi chuyển tiền và điều tra dấu hiệu của nhiều vụ việc liên quan.

### 0.2 Product promise

**Giúp người dùng ra quyết định chuyển tiền an toàn hơn, và giúp đội chống gian lận tập trung vào những vụ việc đáng điều tra, với bằng chứng có thể kiểm tra và cơ chế can thiệp trước ghi sổ.**

> Detect suspicious intent → understand the evidence → intervene before payment → investigate related cases → learn from verified outcomes.

Sentinel không phải một dashboard phân tích số liệu đơn thuần, ứng dụng chatbot tư vấn chung, công cụ vẽ graph toàn bộ giao dịch, hay một ví điện tử hoàn chỉnh. Nó là lớp hỗ trợ quyết định chống lừa đảo kết nối người dùng cuối, hệ thống thanh toán và chuyên viên điều tra. Ví sandbox chỉ là môi trường thực thi để chứng minh quyết định có tác dụng lên trạng thái giao dịch thật trong mô phỏng.

### 0.2a Customer & adoption model

**B2B2C là định vị đề xuất được dùng làm mặc định triển khai sandbox:** khách hàng trả tiền/tích hợp giả định là ngân hàng, ví điện tử hoặc PSP; người dùng nghiệp vụ chính là Fraud Analyst; người hưởng lợi là người chuyển tiền. Sentinel bổ sung existing fraud engine bằng verified contextual evidence, temporal network features, investigation intelligence và reproducible policy evaluation; không tuyên bố thay thế toàn bộ controls hiện có. Consumer protection xuất hiện trong luồng chuyển tiền của host app; Scam Check là tùy chọn trước giao dịch. Không có quyền can thiệp ví thật nếu không tích hợp có thẩm quyền. §11 xác định competitive reference và business case; §12 chốt workflow.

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

**Phân biệt:** buyer/sponsor = Head of Fraud/Risk hoặc Product Owner phía PSP (giả định, cần discovery); Consumer = beneficiary; Analyst = primary operator; Reviewer = approver; Risk Engineer/Integration Developer = technical operator; ML/Data Engineer/Lab Operator = internal enablement. Customer Support và SRE on-call là vai trò hỗ trợ incident/availability, không được tự phê duyệt thanh toán. Không có khảo sát buyer hoặc người dùng thật trong bản này.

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
| BP-10 | Đối soát nhầm danh tính/bằng chứng, dữ liệu cũ hoặc mâu thuẫn | Temporal identity, evidence binding, source verification, abstention, correction | Match precision/coverage, zero observed critical false merge, re-evaluate before commit |
| BP-11 | Khách đã mất tiền hoặc không biết tình trạng xử lý | Incident response, appeal, notification và review SLA | Task completion, status clarity, recovery guidance; không hứa hoàn tiền |
| BP-12 | Điều tra phức tạp nhiều nguồn và AI dễ lan truyền lỗi | Centralized multi-agent với phản chứng, verifier và adaptive routing | Same-case/equal-budget benchmark, correctness, handling time, cost, zero observed unauthorized side effects |
| BP-13 | Giao dịch/ledger/provider/event không khớp | Reconciliation & exception handling | Zero unexplained discrepancy khi kết thúc recovery, không double posting |

**Quy tắc scope:** một yêu cầu mới chỉ vào core nếu liên kết được với BP-01–BP-13, có user action hoặc outcome rõ, và có acceptance test. Một framework, model, chart hoặc màn hình không tự nó là feature nghiệp vụ.

## 3. Phạm vi sản phẩm hoàn chỉnh

Bốn capability domains được giữ để nối end-to-end, không mặc định phải là bốn ứng dụng hoặc bốn dashboard riêng biệt.

| Domain | Core capabilities | Không mở rộng thành |
|---|---|---|
| Protect | Kiểm tra dấu hiệu lừa đảo, pre-transfer protection, cảnh báo và xác minh, hủy/hold/review, report/appeal, quyền dữ liệu | Super-app hoặc ví thật; giám sát nền; chẩn đoán mọi loại scam |
| Risk | Đánh giá giao dịch, policy action, feature freshness, authorization, recipient intelligence, version/rollback, API tích hợp | Hệ thống thanh toán thực, bộ công cụ AML đầy đủ, công cụ tự phong tỏa tài khoản |
| Investigate | Prioritized queue, case correlation, tìm kiếm liên hệ, timeline/evidence, AI-assisted triage, review/disposition, báo cáo có audit | Graph toàn mạng, SOC dashboard trang trí, agent tự ra quyết định |
| Lab | Simulator, temporal datasets, model evaluation, replay, reliability và reproducible evidence | Sản phẩm dashboard ML riêng hoặc lý do để thêm nhiều model/framework không cần thiết |

**In scope:** text/screenshot/QR/link tự nguyện; wallet sandbox; multi-tenant synthetic transactions; evidence-aware risk; entity/evidence verification; financial reconciliation; multi-agent investigation; incident/appeal; case lifecycle; verified report/tag lifecycle; model/policy lifecycle; security/privacy; reliability; developer contracts; benchmark và end-to-end demo.

**Conditional advanced:** audio có consent và quyền hợp lệ; external reputation adapter có license; cross-PSP chỉ mô phỏng; GNN online chỉ khi thắng baseline; optional infrastructure scaling sau đo đạc. Không yêu cầu Kubernetes hoặc nhiều microservice. Multi-agent investigation là REQUIRED build/evaluate (§15); chỉ chọn làm route mặc định khi thắng strong single-agent baseline. Graph analytics core vẫn có giá trị kể cả khi không deploy GNN.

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
4. AI Investigator dùng deterministic/single/multi-agent route theo complexity và benchmark (§15), chỉ đọc nguồn cấp quyền, trả structured findings, hypotheses, source references, counter-evidence, unknowns, next steps. Verifier kiểm tra độc lập; analyst xác minh trước quyết định.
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

### WF-07. Proactive protection và resume không cần Scam Check (BP-01/03/08/10)

Mọi intent bắt buộc chạy risk gate dù user không biết mình đang bị lừa. Recipient binding ở server, normal confirmation nếu ALLOW. Nếu WARN/STEP_UP/HOLD, giải thích lý do theo nguồn hợp lệ; không bắt upload. Mất kết nối: GET authoritative state, resume đúng action, không tạo transfer mới khi chưa biết trạng thái. Evidence READY tới sau chỉ ảnh hưởng quyết định tương lai hoặc buộc re-evaluate pending intent nếu binding/consent hợp lệ. §12 có policy precedence và SLA.

### WF-08. Khách đã chuyển tiền hoặc bị chặn nhầm (BP-07/11)

Chọn giao dịch từ lịch sử, prefill transaction reference, báo cáo và nhận incident receipt; hướng dẫn không chuyển thêm, lưu chứng cứ, liên hệ hỗ trợ chính thức. Support/analyst tiếp nhận, xác minh, yêu cầu bổ sung có thời hạn, thông báo status và kết quả phù hợp; appeal độc lập với fraud assessment. Không tự refund, freeze hoặc hứa lấy lại tiền. Người dùng không phải nhập lại dữ liệu hệ thống đã biết.

### WF-09. Correction và reconciliation (BP-08/10/13)

Khi xác nhận tag, evidence binding, identity link hoặc posting/projection bị lỗi: tạo correction/exception, chặn sử dụng dữ liệu lỗi tại authority, xác định affected records theo lineage, invalidate cache/graph/brief, re-evaluate unposted intents, đối soát ledger/event/provider fixture, xử lý thủ công sai lệch có dual control. Không sửa bút toán cũ; history giữ metadata tối thiểu theo retention. §13–14 và §17 quy định recovery.

### WF-10. Điều tra phức tạp bằng nhiều agent (BP-05/06/12)

Analyst mở case, xem evidence sẵn có ngay; yêu cầu investigation job trên snapshot authorized. Orchestrator phân rã transaction, graph, evidence, counter-evidence và policy advisory; verifier kiểm tra từng claim, công bố partial/abstained nếu thiếu nguồn. Analyst xem phản chứng, correction và source drilldown rồi submit review. Job lỗi hoặc hết budget không chặn case thủ công, không điều khiển payment. §15 quy định roles, state, budgets, security và benchmark.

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

P0 là nền tảng cần để hệ thống có tác dụng thật trong sandbox; P1 hoàn thiện giá trị nghiệp vụ core; P2 conditional extensions. Priority P0/P1/P2 trong FR không phải experiment IDs P0–P3 ở §16. **Full sandbox release = P0 + P1 + evidence gates A–E (§18)**, không phải MVP hoặc một single delivery milestone. P2 cần quyết định riêng dựa trên quyền dữ liệu, giá trị và benchmark. IDs FR-01–FR-30 giữ từ v1.1 để không mất traceability; FR-31–FR-36 bổ sung cho workflow quy mô lớn; FR-37–FR-49 bổ sung v1.3. Không có requirement nào ép visual direction.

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
| FR-27 | Risk | B2B sandbox onboarding, scoped service identity/API keys, tenant isolation | P1 | Cross-tenant key and resource access rejected |
| FR-28 | Risk | Threat intel provider adapters + provenance | P2 | Local fixture works, expired/revoked ignored |
| FR-29 | Protect | User-supplied short audio analysis | P2 | Consent, ASR uncertainty, no voice biometrics |
| FR-30 | Investigate | Export sanitized case report | P1 | Masked PII, approved evidence references, audit |
| FR-31 | Investigate | Server-side triage queue, filter, SLA and workload prioritization | P0 | Large-volume fixture; stable pagination, scoped results, aging and no lost eligible cases |
| FR-32 | Investigate | Correlated case/alert grouping with reason and source | P1 | Dedup, reversible group corrections, member drilldown, independent payment state |
| FR-33 | Investigate | Aggregate-first relationship query and limited details | P1 | High-degree fixture; bounds, cursor, as-of cutoff, freshness, truncation and ACL tests |
| FR-34 | Investigate | Evidence-first source navigation and timeline | P1 | Resolve each permitted source; separate observed/inferred/verified, unavailable vs empty |
| FR-35 | Risk / Lab | Product-outcome and workload evaluation | P1 | Same scenario/population and review budget; outcomes separated from scores; report false interventions and measured analyst effort |
| FR-36 | Protect / Investigate | Status transparency for hold, failure, report and appeal | P0 | User can cancel unposted held intent or request review where allowed; no auto-release; visible authoritative state and uncertainty |
| FR-37 | Risk | Canonical identity + temporal mapping + authoritative payee check | P0 | Trùng tên, khác institution, stale owner, mismatch, unavailable không merge hoặc tự sửa đích |
| FR-38 | Risk | Evidence binding + conflict handling + source version | P0 | OCR/QR sai, evidence unrelated/revoked không tạo account-level hard decision |
| FR-39 | Protect | Proactive flow, contextual verification và resume | P0 | Không có evidence vẫn evaluate; retry/resume không double posting |
| FR-40 | Protect | Incident, appeal, request evidence, notification | P1 | Receipt, status, cancel, no auto refund, SLA and safe support guidance |
| FR-41 | Risk | Scoped review exception + hold deadline + version fencing | P0 | Release không loop với lý do đã được duyệt; new hard risk re-hold; cancel/expiry thắng theo lock |
| FR-42 | Investigate | Case-intent/report membership, review capacity, escalation | P0 | Multi-intent independent resolution; overload visible; no auto approve |
| FR-43 | Investigate | Centralized multi-agent with typed findings, counter-evidence, verifier | P1 | Run on complex case; conflict/timeout/ACL/budget/correction; no ledger authority |
| FR-44 | Risk | Correction lineage and revocation barrier | P0 | Stale approval/feature cannot authorize after committed relevant revocation |
| FR-45 | Core | Ledger/outbox/provider-fixture reconciliation | P0 | Detect discrepancy, replay safe, no blind retry/refund; audited resolution |
| FR-46 | Data | Batch/stream ingestion, DQ, lineage, independent labels | P0 | Replay deterministic, quality quarantine, point-in-time, unknown labels and deletion |
| FR-47 | Lab | Strong graph baseline, multimodal and MAS benchmarking | P1 | B0–B5 incl. B3a/B4a; AG0–AG7; equal-info/budget, frozen manifests |
| FR-48 | Risk/Lab | NFR SLI/SLO, fault/overload/cost, UX and decision gates | P0 | §17 matrix and runbooks; critical failure blocks release |
| FR-49 | Integration | Existing-engine augment/shadow sandbox contract | P1 | Mock host policy authority, no raw external PII, shadow cannot post |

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

- So B0 rules + verified recipient → B1 logistic → B2 LightGBM → B3 temporal graph aggregates → B3a streaming subgraph baseline → B4 temporal GraphSAGE → B4a cached GNN inference → B5 evidence-aware fusion (B4b FraudGT conditional); sử dụng matched chronological datasets, separate tuning/calibration/frozen test, missing evidence and cold-start cohorts. Nếu model phức tạp không có lợi, giữ đơn giản và ghi nhận kết quả âm.
- So manual triage vs aided triage, dedup-only queue vs correlated queue, generic vs contextual warning (sandbox/human study nếu consent). Fixed case set, denominator, independent ground truth, same capacity, source support và false grouping. Dùng validation/development baseline để chốt minimum useful lift, non-inferiority margins và capacity, rồi pre-register trước final test; không đổi gate theo kết quả test.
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

**Khi bắt đầu DESIGN.md:** trước hết validate WF-01–WF-10 và information contracts, tạo wireframes dựa trên task (không phải dashboard trước), review thử với người dùng/analyst nếu có consent, sau đó mới chốt style. Việc chọn visual direction không chặn thiết kế domain, API, mô hình trạng thái và test. Khi không có người tham gia, báo rõ chưa có usability study.

## 9. Engineering strategy — Vì sao cần từng khối kỹ thuật?

| Nghiệp vụ cần đáp ứng | Default engineering decision | Chỉ mở rộng khi |
|---|---|---|
| Can thiệp trước khi tiền chuyển | Synchronous risk gate, Java core owns authorization; no LLM/OCR/full graph traversal in critical path | Đo latency/failure và đảm bảo invariant trước scaling |
| Ghi sổ đúng và audit | PostgreSQL double-entry sandbox, idempotency, atomic outbox, exact-intent authorization | Không biến thành ví thật hoặc thêm payment features không liên quan |
| Nhiều giao dịch và case | Kafka/event pipeline + Redis online features + scoped query/projections | Đo bottleneck rồi mới thêm Flink, distributed services hoặc partition phức tạp |
| Rủi ro có tính quan hệ | Temporal graph aggregate (B3), streaming subgraph B3a, Neo4j projection, bounded case queries | B4/B4a challenger chỉ online nếu đạt quality/cost/latency gate |
| Ngữ cảnh scam ngoài transaction | Async text/OCR/QR + compact classifier, uncertainty | Audio/provider/LLM fallback chỉ có quyền và lợi ích đo được |
| Analyst tổng hợp chứng cứ | Centralized read-only multi-agent + single-agent/deterministic baselines, verified citations | Adaptive route mặc định chỉ khi thắng benchmark; không LLM trong payment path |
| Cải tiến đáng tin | Temporal split, calibration, reproducible evaluation, model/policy governance | Promote khi có lift, safety, acceptable review/friction budget; không auto-promote |

Giữ runtime Core + Risk API + Worker (agent orchestration là module/worker riêng về credentials, không bắt buộc deployable mới), Docker Compose và CPU baseline. Frontend implementation mặc định Next.js/TypeScript từ v1.1 là đề xuất stack, không quyết định visual UI. Phụ lục A1–A10 có architecture, DB/event/API contracts, model pipeline, security, reliability, testing và deployment. Khi xung đột với phần chính, các product/safety contract v1.3 tại §12–18 và specific contract sections theo §18.1, cùng explicit visual-out-of-scope status có ưu tiên; schema/API extension §5.4 cần được tích hợp, không thay thế ledger authorization.

## 10. Build roadmap, demo và definition of done

### 10.1 Work packages — full build, no MVP scope cut

15 WP là capability/acceptance boundary, không phải 15 microservice. Gate A Contract Alpha phải pass trước khi triển khai song song các domain phụ thuộc contract; các gate B–E tại §18 kiểm chứng từng vertical slice và không cắt scope. Build vertical slices có test rồi tích hợp; mỗi WP kết thúc bằng code, migrations/contracts, docs, test logs và exit criteria. Không tự đánh dấu complete khi chỉ có mock UI. P0/P1 mandatory, challenger research required as specified, P2 explicit defer. Dependency là exit-gate dependency; setup/contract design có thể song song.

| WP | Scope / dependency | Deliverable and exit gate |
|---|---|---|
| WP01 | Product & industry analysis + Contract Alpha (start) | BP/WF/FR/NFR mapping, ADRs, reference ledger, buyer/analyst hypotheses, simulated host contract; coordinate canonical schemas/state tables/idempotency/tenancy/deletion with WP02/03/04/08/09/14; Gate A CI proof; no novelty claim without evidence |
| WP02 | Financial domain & transaction integrity (WP01) | Core wallet, state machine, integer double-entry, idempotency/outbox, auth and commit fencing skeleton; property and race tests |
| WP03 | End-to-end data pipeline (WP01/02 contracts) | Data registry, batch adapters, Kafka stream, quarantine/DQ/lineage, parity, isolated oracle, independent split; replay and manifest proof |
| WP04 | Entity resolution & evidence verification (WP02/03) | Canonical identity, payee fixture, evidence binding, authority epochs, correction contract; mismatch, stale and false-merge tests |
| WP05 | Real-time risk decision engine (WP02/03/04) | B0/B1/B2, calibration, snapshots, sync deadline, fallback, policy contracts; benchmark baseline and no commit bypass |
| WP06 | Multimodal evidence intelligence (WP03/04/05 interfaces) | Text/OCR/QR, consent, async result, M0–M4 experiments, optional M5; no unsupported binding |
| WP07 | Temporal graph & GNN research (WP03/05) | B3/B3a/B4/B4a, temporal graph, bounded queries, offline benchmarks, CPU fallback; B4b conditional |
| WP08 | Case management/workspace (WP02/03/04/05, graph contract WP07) | Queue, correlation, membership, timeline, per-intent reviews, workload/SLA and source drilldown; 1m fixture and split/merge tests |
| WP09 | Multi-agent investigation (WP06/07/08) | LangGraph or approved typed DAG, deterministic/single/multi routes, verifier, budgets, read-only tools, AG suite; actual measured vs mock separate |
| WP10 | Customer protection/incident response (WP02/04/05/06/08) | Proactive + on-demand, context warning, resume, status, notification, incident/appeal; consumer E2E, no graph dependency |
| WP11 | Policy governance/uncertainty (WP05/08/09/10) | Scoped release grant, approvals, shadow/canary, rollback, capacity, version compatibility; no loop/reopen/bypass; policy replay |
| WP12 | Reconciliation & correction (WP02/03/04/08/10/11) | Ledger/event/provider fixture reconciliation, lineage impacts, revoke barrier, correction notification, backup/recovery; unresolved visible |
| WP13 | Evaluation platform (foundation starts WP03; exit after WP05–12) | L1–L7 manifests, all mandatory B/AG/M/P comparisons, reports including negative outcomes, promotion decisions and evidence |
| WP14 | Security/reliability/performance (continuous; exit after WP12/13) | Threat model, CI, combined load, fault, tenant/resource isolation, audit, runbooks, restore drill; NFR evidence |
| WP15 | Product evaluation/integration/release (WP01–14) | Mock host integration/shadow, full task E2E, accessibility, one-command demo, evidence matrix, measured limitations and pilot blockers |

Implementation sequencing: WP01 + Gate A contract scaffolding (WP02/03/04/08/09/14) → WP02/03 → WP04/05 → WP06/07/08 → WP09/10 → WP11/12 → WP13/14 → WP15. Start test/evaluation and security scaffolding early, not after product coding. Use capability interfaces for parallel implementation; no circular deployment dependencies. Existing FR IDs stay stable. `docs/implementation-status.md` records each WP with specified, implemented, tested, measured, blocked and deferred states separately, plus gate A–E evidence references. No gate is passed by a document-only change.

### 10.2 Demo kể câu chuyện nghiệp vụ, không tour dashboard

1. **Tình huống:** người dùng nghi ngờ một yêu cầu thanh toán. Kiểm tra nội dung tự nguyện, hiển thị bằng chứng và uncertainty, tạo intent và can thiệp trước ghi sổ.
2. **Không chặn bừa:** chứng minh giao dịch hợp lệ cũng có thể hoàn tất; case mơ hồ được xác minh/hủy đúng policy.
3. **Quy mô:** phát sinh giao dịch bằng simulator, từ tổng hợp đi vào queue ưu tiên; mở group/case, tìm được các member và nguồn liên quan mà không tải toàn mạng.
4. **Điều tra:** AI giúp tổng hợp có dẫn nguồn, analyst kiểm tra phản chứng, reviewer quyết định có audit; nếu release phải re-evaluate, không auto-post. Report sai có thể revoke.
5. **Bằng chứng hiệu quả:** báo cáo measured baseline vs candidates, false interventions, workload/triage time, quality/cost/latency trên đúng dataset. Kết quả âm vẫn có giá trị nếu minh bạch.
6. **Tin cậy:** mô phỏng đối soát nhầm, revoke/epoch fence, correction impact, timeout/retry, reconciliation và recovery không double posting.
7. **Multi-agent:** cùng case phức tạp chạy deterministic/single/multi, show verified claims, counter-evidence, partial result khi worker lỗi, đo quality/time/cost, không show agent chat làm sản phẩm.
8. **Sau chuyển tiền:** report/incident/appeal, trạng thái tiền rõ, no refund promise. Kết thúc bằng measured limitations và real-pilot blockers.

### 10.3 Release acceptance checklist

- [ ] BP-01–BP-13 có workflow, functional requirements và acceptance tests; FR-01–49 P0/P1 được triển khai và kiểm thử, thiếu mục bắt buộc là release blocker (ghi rõ, không gọi hoàn chỉnh). P2 enable/defer có lý do.
- [ ] Consumer có thể kiểm tra nội dung, đọc lý do, thực hiện hành động tiếp theo; legitimate payment posted, suspicious cancel/hold không posted. Không bypass authorization, không duplicate/unbalanced entries trong tests.
- [ ] Analyst có queue, scope, priority/SLA, dedup, correlation with provenance, bounded relationships, raw source drilldown, human review và appeal; graph không bắt buộc để xử lý case. Large-volume fixture và high-degree tests có artifact.
- [ ] Multi-agent Investigator được implement và benchmark cùng deterministic/single-agent; có case-scoped citations hoặc abstention, read-only tools, no unauthorized access, source checks và human approval. Report/AI alone không hard-deny, outcome labels được kiểm duyệt.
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

## 11. Industry research & competitive product strategy

### 11.1 What existing institutions already solve

Research desk review as of 2026-12-13. Separate public capability, vendor claim, academic result and Sentinel hypothesis. The named companies are reference products, not competitors actually tested. Their internal features, thresholds, data, model architecture and customer contracts are not available.

| Reference | Public evidence / limitation | Decision for Sentinel |
|---|---|---|
| MoMo [R2, R4, R35] | Public help and education describe historical transaction anomaly detection, supplementary OTP, recipient warnings and scam reporting; reporting is not automatic account freezing or reimbursement. | Build B0 comparable *classes* of local controls and proactive warning; no claim MoMo lacks context or graph. Test incremental contextual evidence and analyst workflow, not novelty of warning. |
| SIMO / NHNN [R36] | Government report 02/07/2026 describes ~4.6m customer warning instances and >5.2k billion VND in transactions at risk. Warning/stop value is not confirmed loss prevented; no transaction dataset or feed access granted. | Versioned synthetic recipient-intelligence adapter, source authority, expiry, correction, no external identifiers. |
| Pay.UK CoP [R37] | Account name checking yields match/close match/no match/unavailable; reduces misdirection, not proof of recipient trustworthiness. | Separate payee check from canonical identity and APP risk; test unavailable and similar names. |
| Mastercard CFR [R38] | Network-level payer/payee signals, risk score/reasons via API; vendor reports 99% of scores under 200ms using internal 2026 data. | Reference real-time scoring and overlay integration; not compare local API p95 directly with vendor percentile/traffic. |
| Visa A2A Protect [R39] | 02/09/2026 announcement integrates Featurespace risk capabilities and describes unified scoring and fewer unnecessary alerts; vendor-reported benefits, not independently replicated. | Strong baseline must already have behavioural + recipient + network intelligence; compare fusion at matched info and workload. |
| UK PSR [R40–R41] | Firm-level APP loss/reimbursement aggregates; Q2 2026 reimbursement dashboard updated 11/12/2026 includes closed UK Faster Payments claims. Not individual model labels, not Vietnamese policy. | Report sent/received scam volume and value per million, resolution time, claims separately. Use aggregate data for context/sensitivity only. |
| BIS Hertha [R9] / Aurora [R10] | Hertha simulated 308m transactions/1.8m accounts, found 12% more illicit accounts, 26% improvement for novel behavior; Aurora simulated cross-institution AML collaboration. Different tasks from APP. | Compare local vs authorized network feature availability. No cross-tenant sharing by default, no claim equal outcomes. |
| GADBench [R20] / IBM GFP [R33] | Static node anomaly benchmark and transaction-stream graph-feature research both motivate strong non-GNN methods. | Mandatory B3/B3a before GNN promotion. |
| US banking model-risk guidance [R42] / NIST [R43] / BCBS [R44] | 17/04/2026 SR 26-2 supersedes SR 11-7; US guidance excludes generative/agentic AI. NIST AI RMF 1.0 provides voluntary lifecycle risk framework; BCBS operational resilience focuses on delivering critical operations through disruptions. | Use as design references, not Vietnamese compliance assertions. Traditional models validated independently; agent risks covered separately with OWASP [R48]. |
| Open Banking warning experiment [R45] | Online randomized testing of warning and action design in hypothetical APP journeys. | Test task actionability, not only warning comprehension and not assume real losses prevented. |

### 11.2 Differentiation and adoption hypotheses

1. **H-CTX:** voluntarily shared, verified, correctly bound contextual evidence adds decision information absent from transaction-only baseline. It can fail through coverage or selection bias; report all population and matched evidence cohort.
2. **H-GRAPH:** temporal graph information adds value to local behavioural controls at matched false intervention and review budget. Graph architecture is secondary to accessible information.
3. **H-EFF:** streaming graph features or cached embeddings improve quality–latency–resource frontier over strongest eligible alternative.
4. **H-TRUST:** explicit identity/evidence verification, abstention and version-fenced corrections reduce wrongful actions, at measured coverage/friction cost.
5. **H-MAS:** parallel specialized investigation reduces total human handling time and improves evidence coverage without degrading disposition quality, safety or cost.
6. **H-UX:** actionable contextual interventions outperform generic warnings in sandbox/human tasks without disproportionate legitimate abandonment.
7. **H-OPS:** triage/correlation plus incident and correction workflows reduce duplicate work and queue aging without hiding eligible cases.

No hypothesis is a confirmed result. Build a capability because it is necessary for the product journey or an experiment, not because it appears in a paper. If H-CTX fails, preserve useful on-demand educational check but do not use unhelpful model signal in risk fusion. If H-MAS fails, keep multi-agent as an implemented/benchmarked research route and ship safer default.

### 11.3 Integration & economics

Default simulated B2B flow: host sends authenticated tenant-scoped intent and permitted features → Sentinel provides advisory decision/reasons/data quality/expiry → host's own approved policy combines advisory with existing controls → authoritative host authorizes or refuses → outcome feedback with provenance. In sandbox Java Core represents host and owns ledger. For future external PSP, Sentinel never issues a token that bypasses host authorization or assumes network visibility; a host-approved conservative fallback applies during timeout. Start `SHADOW` (no intervention), compare incumbent vs incumbent+Sentinel on paired traffic replay, then controlled canary only with owner approval. Sandbox mock demonstrates both integration and end-to-end transfer path. No real money or private integration.

Buyer validation: interviews with fraud/risk lead, analyst and support (if available); map current tasks and SLA, access restrictions, required policy controls, incumbent precision/workload, cost of review and integration, acceptable false intervention. If no interview, mark JTBD unvalidated. Do not invent customer adoption or willingness to pay.

Net incremental benefit estimate = (simulated avoidable loss reduction × institution-borne fraction) + reduced analyst/support labour cost − incremental review/friction/infra/integration/maintenance cost. Distinguish customer loss avoided and institution loss avoided, avoid double-count. Run sensitivity over prevalence, value, user adherence, cost and coverage; unknown amounts remain parameters. No actual ROI until real pilot data. Stop feature promotion if incremental cost/risk exceeds benefit.

## 12. Business rules — customer protection, review and financial integrity

### 12.1 Product journeys and action contract

Two independent entries:
- Proactive default: normal transfer creation triggers deterministic destination check + pre-payment risk assessment. Do not require Scam Check, contact access, additional permission or optional upload. Normal ALLOW adds no manual step beyond host confirmation.
- On-demand: user pastes text/uploads evidence/QR for a specific concern; shows supported signs, uncertainty and next action. Link only with purpose consent and valid binding. A suspicious message is not necessarily about the current transfer. Resume from server state rather than recreate a payment.
- Post-payment: incident support is a core journey even when prevention fails; see §12.5. No external freeze/recovery guarantee.

| Context | System requirement | User interaction |
|---|---|---|
| Unusual behaviour only | Weak risk evidence; assess lawful features, never guilt from amount/device/novelty alone | If actionable, explain category and ask independent verification; don't expose thresholds |
| Payee name close/no match | Never silently rewrite destination; separate misdirection from fraud | Check intended payee via trusted channel; edit creates new intent |
| Payee service unavailable | Data quality unavailable; approved minimal fallback or retry; no negative inference | Explicit “không kiểm tra được thông tin”, retain draft |
| Unrelated/ambiguous evidence | Exclude recipient-level fusion; separate content advice | Show mismatch and allow detach/recheck, no accusation |
| Supported suspicious content | Content-level advice; verified binding may affect policy | State what is concerning, what to verify independently |
| Strong verified risk signal | Approved scoped intervention, not public guilt | Clear next step, reason category, deadline, cancel/review |
| Valid normal transaction | ALLOW + normal confirmation | No redundant friction |
| Risk dependency failure | `DEGRADED` with actionable approved fallback; otherwise `RETRY_REQUIRED`/`UNAVAILABLE` with null action | Explain technical issue, retry or cancel, not “you are fraud” |

Customer texts distinguish `SELF_ATTESTED` (user says they checked), `AUTHENTICATED` (identity challenge), `PAYEE_MATCHED` (account-name check), `EVIDENCE_VERIFIED` (specific source/binding) and fraud assessment. None alone proves safety. Warn acknowledgment cannot clear unwaivable controls. No deceptive urgency, forced upload or “SAFE” guarantee. Actions disabled only for valid server-state reason; screen reader and keyboard accessible.

### 12.2 Deterministic policy precedence & decision envelope

Java Core owns authoritative policy versions and payment enforcement; Python Risk API may compute an authenticated advisory action/reasons against a pinned policy snapshot, but Core verifies active version and enforces deterministic action/required-control semantics independently before authorization (shared contract vectors, not two conflicting policy authorities). Policy uses approved reason-specific rules; default strict ordering for conflicting permitted actions `DENY > HOLD > STEP_UP > WARN > ALLOW`. First validate request/ownership/account/sufficient data; invalid input returns business error, not fraud DENY. If required authority cannot be verified, return `RETRY_REQUIRED` or approved HOLD with review capacity, not permissive bypass. Reason-specific exceptions may remove a resolved hold reason but never lower unrelated or non-waivable constraints. Risk score, model prediction uncertainty, source status and operation health are separate fields. DENY only under documented deterministic policy with required authoritative support (or a reviewed decision scoped to intent); no DENY from LLM, GNN score, fuzzy matching, unverified reports or missing data alone. STEP_UP has explicit challenge type (`IDENTITY` vs `CONTEXT_VERIFICATION`), completion conditions and expiry.

Return `RiskAssessment{task,score,score_type,calibration_version,coverage,uncertainty,quality_flags,feature_snapshot_id,reason_instances[]}` plus Core-owned `PolicyDecision` (serialized as canonical `DecisionEnvelope`, §12.2a). Python returns an authenticated advisory assessment, never an authorization. `action=null` for unresolved technical retry/unavailability. Consumer gets masked projection only. Internal audit keeps restricted reason details and immutable snapshot/hash; avoid raw PII in logs. Never infer causality from SHAP/model contribution; reason codes distinguish deterministic fact, model attribution and uncertainty.

### 12.2a Canonical DecisionEnvelope — DEC-INV-01 (normative)

One canonical logical contract for Java Core, Python advisory mapping, persistence, OpenAPI 3.1 and event references. `PolicyDecision` denotes the same Core decision, not a second schema. Implement `contracts/model-schemas/decision-envelope.schema.json` (JSON Schema 2020-12), generated/validated DTOs and a shared contract-vector suite. Snake_case wire names; timestamps UTC RFC3339; IDs opaque and tenant-scoped. All fields listed below are required keys unless explicitly marked optional; nullable does not mean absent. No free-text evidence in envelope. The internal decision envelope is never serialized wholesale to a consumer or event bus.

| Field(s) | Type / invariant |
|---|---|
| `schema_version`, `tenant_id`, `decision_id`, `intent_id`, `intent_version`, `intent_hash` | version=1; opaque scoped IDs; positive integer immutable intent revision; hash of canonical intent facts incl destination owner epoch and bound evidence revisions. Workflow `state_version` is separate. Changed amount/destination requires new intent ID; authorized evidence rebind increments intent revision and invalidates decision/grant. |
| `action` | nullable enum ALLOW/WARN/STEP_UP/HOLD/DENY |
| `operational_status` | enum OK/DEGRADED/RETRY_REQUIRED/UNAVAILABLE; only OK/DEGRADED carry action. DEGRADED requires approved fallback rule/version and known required authority. Null action never grants authorization. |
| `risk_assessment` | typed RiskAssessment or null when scoring unavailable/not required; `score_type` PROBABILITY/HEURISTIC/NONE; score null if NONE; probability in [0,1] only with task/calibration; `uncertainty`, `coverage`, `quality_flags` explicit; no imputed probability for missing. |
| `feature_snapshot_id`, `model_version` | scoped ref/version or null when no feature/model used (rules-only or technical failure); use explicit quality flags; nested RiskAssessment snapshot ref must match. |
| `policy_version`, `fallback_rule_id` | pinned policy ref or null only when no policy snapshot could be established for non-actionable result; fallback_rule_id required for DEGRADED, null otherwise. |
| `reason_instance_ids`, `required_controls`, `review_scope` | unique reason IDs; typed controls array (`NORMAL_CONFIRM`, `WARN_ACK`, `IDENTITY_CHALLENGE`, `CONTEXT_VERIFICATION`, `REVIEW_GRANT`) with challenge/waivable reason refs, expiry and completion condition where applicable. Review scope null unless reviewed/scoped HOLD or applicable grant; object binds intent hash/version, reason IDs, review request/grant refs and scope expiry. |
| `authority_epochs` | sorted list of `(resource_type, resource_id, epoch)`; no duplicates, epoch positive, authoritative source, all required resource keys for action under current policy; technical null-action may record partial observations but not authorize. `decision_dependencies` materializes same referenced revisions. |
| `evaluated_at`, `expires_at`, `allowed_next_actions` | expiry nullable only for non-actionable result, otherwise after evaluated_at and bounded by intent/challenge/hold/grant deadlines. Allowed commands computed server-side, advisory until fresh state check; RETRY_REQUIRED/UNAVAILABLE may retry/cancel/status only. |
| `supersedes`, `decision_envelope_hash` | prior decision ID or null; immutable content hash over canonical UTF-8 JSON excluding hash itself (RFC 8785 canonicalization [R69]; money in integer minor units within shared safe range, decimal/probability representation fixed in vectors). No update to original envelope; `superseded_by` is derived inverse link, not mutable decision truth. |

Status/action matrix (DB CHECK + JSON Schema conditional + domain validator):

| Operational status | Action | Authorization semantics |
|---|---|---|
| OK | non-null | Only eligible ready state and all controls, live authority and exact intent can authorize; HOLD/DENY never authorize. |
| DEGRADED | non-null | Must reference approved, bounded fallback with required authoritative facts; same checks as OK. |
| RETRY_REQUIRED | null | Retryable missing/stale/conflicting required input; transfer RETRY_REQUIRED, no new authorization. |
| UNAVAILABLE | null | Technical failure/no valid fallback; transfer RETRY_REQUIRED, 503 if request cannot complete; GET retains persisted status or current state, no fraud action. |

For committed evaluation: append envelope, reason refs and dependency rows, update intent current_decision_id/state, optionally create HOLD review/case and outbox in one Core transaction. Compare-and-set against evaluation lease, intent revision/state version and relevant live epochs; late result loses without replacing current decision. Failure before DB commit yields no actionable decision. A separately bound `payment_authorizations` record stores decision/hash, control completion refs, exact expiry/nonce, authority snapshot hash, review grant ref and consumption; not an LLM output. The final confirm/commit lock rechecks live epochs and controls. Read APIs enforce current ACL/consent and mask/delete eligible payload, preserving minimal historical audit as A7.2b; historic replay is not current authority.

`risk_decisions` stores canonical immutable JSONB envelope plus typed columns, checked against same values, same tenant-scoped reason/dependency refs; `risk.decision.v1` carries ID/hash/version/status/action (nullable) and scoped refs, not full restricted snapshot. Event consumer cannot reconstruct authority from event alone. Contract vectors: all 5 actions, valid degraded fallback, retry/unavailable with null action, invalid ALLOW+RETRY_REQUIRED, DENY with only missing data, null required expiry, stale epoch, missing control, unsupported enum/unknown schema version, superseded decision, source deletion, mismatched hash; Java/Python/schema/DB acceptance agrees. Domain checks for authoritative evidence/epochs complement structural checks. Consumer and partner projections have explicit separate schemas; no score leakage.

### 12.3 HOLD / review / release without infinite loops

**Sandbox design decision:** HOLD reserves an intent, not balance. No debit, credit or reservation before POSTED. Display “Tiền chưa chuyển; số dư chưa bị giữ; số dư sẽ được kiểm tra lại khi xác nhận”. At commit, recheck funds, currency and ownership. If balance changed after review, return RFC 9457 `422 INSUFFICIENT_FUNDS_AFTER_REVIEW` (A3.2), no fraud accusation and no posting; invalidate the scoped grant/authorization atomically, return to RETRY_REQUIRED if unexpired, else EXPIRED. Retry requires fresh evaluation and confirmation (new review if policy requires); no reuse of consumed/revoked grant. A real PSP with reservations would require a separate explicit accounting state machine, out of scope.

| Operation | Preconditions and transition |
|---|---|
| Create HOLD | Atomic persist decision, HELD state, review request + linked case (or attach to existing authorized case) and outbox. If durable hold/case creation fails, return retryable state, no commit. |
| Assign / request evidence | Assigned analyst, evidence request includes purpose and deadline; user may decline/cancel; SLA clock does not silently reset. |
| Propose release | Analyst records exact intent version, reason instance IDs, evidence/source revisions, supporting and contrary facts, proposed action. |
| Approve release | Distinct reviewer with scope; creates signed/DB-bound grant for resolved waivable reasons only, with expiry, review version and max one use. |
| Reevaluate | HELD -> EVALUATING with valid grant; policy recomputes using fresh data. Same resolved reason instance can be exempted according to grant; new/materially changed reason, non-waivable restriction or stale/revoked grant invalidates or re-holds. No direct HELD -> AUTHORIZED. |
| Confirm and post | Fresh user confirmation and required challenges; transaction locks intent/accounts/epoch rows; validate grant and versions, consume nonce/grant atomically with posting/outbox. |
| Deny / expire / cancel | Terminal for that intent, no posting; user may appeal, favorable appeal permits new intent, not reopen old. Reviewer/cancel/expiry/commit races serialized; cancel wins only if applied before commit. |
| Lost response | Read authoritative state with same idempotency key; do not initiate duplicate transfer. |

Suggested sandbox defaults, configurable and disclosed: decision TTL 120s; warning/step-up challenge bounded by TTL; hold lifetime 30 min with priority review target 10 min during staffed demo, escalation before deadline; expiry automatic (no auto-release); release grant valid 120s or until original hold/intent deadline, whichever first. Human timing examples are hypotheses, not bank SLA. Review capacity simulated; if no reviewer available, tell user expected next step/expiry or explicitly retry later instead of indefinite hold. Evidence requests do not extend expiry without explicit user consent and policy; default no extension in sandbox. Distinguish immediate customer notification from agent job. Tests: release same reason, new reason, revoked tag/grant, changed intent, funds spent elsewhere, concurrent approve/cancel/expire/commit, no review queue, lost response.

### 12.4 Fraud operations capacity and investigation questions

Separate queue lanes: payment HOLD/urgent customer incident vs routine alert investigation vs data correction/appeal. Each eligible case visible with reason, affected unique intents, amount semantics, assignee, status, SLA due, freshness and priority. Deterministic priority uses approved urgency, impact, evidence readiness, aging and reviewer availability; not a raw risk score sort only. Reserve reviewer capacity for time-bound payment/appeal cases; prevent starvation of lower priority through aging and escalation. Do not drop/auto-resolve cases to meet capacity.

Capacity report: incoming unique cases per shift, effective staffed minutes, analyst and reviewer service-time distribution, queue aging percentiles, overdue by lane, corrections, pending evidence, abandoned/expired holds, and actual throughput. Illustrative: 5 analysts × 6 effective hours × 60 / 15 minutes = 120 cases/day; 500 arrivals create ≥380 new backlog/day before other work. Simulate stochastic arrivals/service times, bursts, breaks, shift handover, reviewer bottleneck and correlation overhead; show trade-offs. If overloaded, pause noncritical agent jobs, escalate staffing or use validated policy workload settings for future intents; never bulk approve or hide cases.

Analyst investigation questions guide UI/query:
1. Which urgent case should I act on and why?
2. What actually happened before/after the risk decision? Distinguish available_at.
3. Which related accounts/intents/reports are verified observations, hypotheses or weak links? What is coverage?
4. What original source supports or contradicts each claim? What changed?
5. What is missing, and can I request it with consent?
6. Which action am I authorized to propose, who approves, and what happens to each held intent?
7. Was a related entity/group/decision corrected since this briefing?

Graph is optional representation; aggregate-first + scoped 1–2 hop expansion, table/timeline alternative. Search and case work remain functional if graph or AI unavailable. Analyst should not have to read agent conversation or visit ML dashboard. Show verified findings first, counter-evidence and unknowns prominently, source drilldown, revision/stale marker, and actionable review controls.

### 12.5 Incident response, appeal, notifications

`Incident` separate from `Report` (submitted claim), `Case` (investigation), `Appeal` (contest decision), and `Label` (adjudicated training fact). One incident may relate to multiple transactions; one case may contain multiple reports and intents. Preserve per-intent disposition; never blanket release/deny. Define:
- Incident: RECEIVED -> TRIAGED -> INVESTIGATING -> ACTION_REQUIRED / OUTCOME_READY -> CLOSED; can reopen with new revision. Outcome may be INCONCLUSIVE. Store affected transactions, contact/support instructions, verified loss if available, not infer from amount.
- Appeal: SUBMITTED -> ASSIGNED -> UNDER_REVIEW -> UPHELD / OVERTURNED / INCONCLUSIVE -> NOTIFIED; independent reviewer when feasible, no reopen terminal transfer.
- Evidence request: OPEN -> FULFILLED / DECLINED / EXPIRED / CANCELLED. New revision on supplement.
- Notifications: durable outbox record, dedup by resource/revision/channel; delivery retry with cap. Authoritative in-app status, no secrets or unverified accusations in notification. Official support path only; no links from evidence.
- Victim flow: prefill own transaction, optional evidence, receipt, status, actionable safety guidance (stop additional payments, preserve evidence, contact institution via independently located official channel), next update expectation. No guarantee refund or contact of recipient.

### 12.6 Financial reconciliation — not identity matching

Core owns double-entry ledger, append-only `ledger_postings`/`ledger_entries`, transfer and outbox state. **LEDGER-INV-01:** entries of committed balanced postings (including opening/funding postings and reversals) are the sole financial truth. `accounts` contains identity and status, not an authoritative mutable balance. `account_balance_snapshots` is a transactionally maintained materialization: signed normal-balance sum of entries per account/currency, `as_of_posting_seq` equals account's latest ledger sequence; no HOLD reservation in sandbox, available balance equals posted wallet balance. Each posting groups deltas per affected account, increments its `ledger_seq` exactly once and updates materialization/outbox in the same DB transaction. Lock all relevant rows in A1.5 order and validate snapshot sequence and health before funds check. No Redis/Neo4j or asynchronous balance cache can authorize payment. Debit/credit direction uses account normal side; user wallet cannot go negative; opening/funding contra accounts explicitly typed, not user credit accounts. All money integer and overflow-checked. Snapshot corruption/known divergence blocks affected writes (`503 LEDGER_RECONCILIATION_REQUIRED`) until operator-approved reconciliation/rebuild under the same lock and cutoff. Rebuild only derived state; financial correction is a separate approved balanced posting. Full recomputation from canonical ledger at fixed account sequence is the reconciliation oracle; compare incremental control totals and sequence gaps. Test random postings/reversals/retries, concurrent overspend, 32 duplicate confirms, missing/stale/corrupt materialization, recovery and invariants; no direct balance set. Reconciliation runs incrementally and by closed-period control totals; manually trigger on incident. Use exact tenant, transfer ID, posting reference, currency and amount; provider mock has unique external reference and signed status; no fuzzy amount/name matching for money. Compare intent/authorization ↔ posting ↔ entries ↔ account balance ↔ outbox ↔ consumed event/projection ↔ mock provider state. Dedup and distinguish attempt amount, posted amount, compensations. Verify counts and debit/credit totals per currency; replay projections independently.

| Exception | Detection / handling |
|---|---|
| POSTED without posting / posting without intent | Critical; halt affected commit scope, open exception, investigate transaction boundary; no blind mutation |
| Posting not published | Outbox backlog; republish same event ID, idempotent consumer |
| Kafka duplicate or lag | Compare aggregate revision and consumer checkpoint; reconcile derived projection only |
| Balance mismatch | Recompute from canonical postings + opening entries, freeze affected sandbox writes if inconsistent |
| Provider mock timeout/unknown | Pending external outcome, query fixture by reference; never send again until resolved |
| Provider status contradicts local | Exception with raw signed status reference; reviewer+operator decide compensating action if appropriate |
| Approved compensation | New append-only balanced posting linked to original, separate idempotency and audit; simulated only |

`ReconciliationException` OPEN -> INVESTIGATING -> RESOLUTION_PROPOSED -> APPROVED -> RECONCILED / UNRESOLVED; automatic derived rebuild allowed, financial corrections require distinct approval and evidence. Report unmatched count/age/amount, source watermark, run scope, counts/checksum and exceptions; do not mark green if input incomplete. Zero unexplained imbalance at completed recovery test; unknown provider outcome must remain visible. In live pilot provider settlement/reversal semantics and legally permitted refund require separate agreement.

### 12.7 Contract additions to A2/A3 (logical migrations, Core authoritative)

All rows tenant-scoped; version/created/updated/actor as appropriate; append immutable revisions, FK scoped, indexes by resource and status/due. Use unique partial active membership and explicit join keys. Avoid duplicating authoritative money state.

| Entity | Required fields / constraints |
|---|---|
| `case_intents` | case_id, intent_id, role, linked_reason, intent_resolution, linked_at, active; one active hold-review authority per intent, many historical associations |
| `case_reports` / `incident_intents` | scoped references, source, revision, valid range; only canonical case/incident association. No `reports.case_id` or legacy primary-case FK; optional read projection computed from junction with version, not writable. |
| `review_requests`, `review_grants` | intent/case revision, reason_instance_ids, dependency_versions, proposed/approved_by, expiry, consumed_at, status; distinct reviewers |
| `recipient_verifications` | canonical key, owner_epoch, method, provider result, provenance, verified_at, expires_at, consent/scope |
| `canonical_entities`, `identity_links` | canonical type, institution/account key, owner epoch, source authority, validity, status, revision; candidate vs verified mappings |
| `evidence_bindings` | evidence_revision, intent_hash, matched fields, binding_status, verifier, scope, valid_to, reason |
| `authority_epochs` / `decision_dependencies` | authoritative resource/version/epoch, affected decision/finding/feature refs, relevant scope, unique keys; commit fencing |
| `correction_jobs`, `correction_impacts` | source/revision, cause, actor, state, affected ids/version, checkpoints, outcome |
| `incidents`, `incident_outcomes`, `appeals`, `evidence_requests` | states above, owner/assignee, original references, deadline, separate assessment and training label |
| `customer_notifications` | resource/revision/channel, delivery status, template/locale, attempt, dedup key |
| `reconciliation_runs`, `reconciliation_exceptions` | cutoff, source watermarks, totals, difference type, posting/provider references, state, reviewer, resolution |
| `integration_clients` / `host_outcomes` | scope/key rotation, client reference/idempotency, permitted fields, source version, host result, timestamps; no actual PSP |
| `investigation_findings`, `investigation_runs`, `tool_invocations` | `investigation_runs` is canonical (A2.1), not a duplicate agent_runs table; run and case snapshot, role, typed finding/provenance, verification, budget reservation, status/version |
| `dataset_manifests`, `experiment_runs` | namespace, artifact hashes, splits, access policy, config, owner, gate results |

Add routes under `/api/v1` (existing A3 paths remain):
- `POST /transfers/{id}/recipient-verifications`, `GET /transfers/{id}/recipient-verifications/{verificationId}`; `POST /transfers/{id}/evidence-bindings` and `POST /transfers/{id}/evidence-bindings/{bindingId}/revoke` with ownership, consent and version checks. Evidence bound to immutable intent revision; no client-supplied verified status.
- `POST /incidents`, `GET /incidents/{id}`, `GET /incidents/{id}/timeline`, `GET /appeals/{id}`, `POST /appeals/{id}/reviews` (reviewer), `POST /cases/{id}/evidence-requests`, `POST /evidence-requests/{id}/responses`, `GET /me/notifications`, `POST /me/notifications/{id}/ack`.
- `POST /cases/{id}/review-requests`, `POST /review-requests/{id}/proposals`, `POST /review-requests/{id}/approvals`; existing disposition/approval routes delegate to same domain commands, not independent bypass. `GET /investigate/capacity`, `GET /cases/{id}/intents`, `GET /cases/{id}/reports`.
- `POST /admin/corrections`, `GET /admin/corrections/{id}`, `POST /admin/corrections/{id}/approvals`, `GET /admin/corrections/{id}/impacts`; `POST /admin/reconciliation/runs`, `GET /admin/reconciliation/runs/{id}`, `GET /admin/reconciliation/exceptions`, `POST /admin/reconciliation/exceptions/{id}/proposals` and `/approvals`.
- `POST /admin/policies/{id}/approve`, `/rollback`; `POST /admin/models/{id}/activate`, `POST /admin/models/{id}/approve`, `/rollback`; `POST /admin/agents/{version}/approve`, `/activate`, `/rollback` with distinct approvers, audit and compatibility check.
- `POST /cases/{id}/investigations/{runId}/cancel`, `GET /cases/{id}/investigations/{runId}/findings`, `GET /cases/{id}/investigations/{runId}/status`, `POST /cases/{id}/findings/{findingId}/reviews` (human correction). Agent cannot invoke mutation endpoints.
- `POST /integrations/assessments` advisory-only, `POST /integrations/outcomes` authenticated feedback (unverified until adjudicated), `GET /integrations/assessments/{id}` scoped; existing `/risk/evaluate` for internal service. Separate evaluation vs authorization; external client cannot mark verified outcomes arbitrarily.
- `GET /lab/datasets`, `POST /lab/experiments`, `GET /lab/experiments/{id}`, `GET /lab/experiments/{id}/artifacts`; isolated lab scope.

All mutations use idempotency, version checks where updating an existing resource, authorization server-side, state machine and audit (A1.5, A3.2–A3.3). Endpoint path parameters must never override tenant/case scope. Responses include request ID, resource version, status, freshness and allowed actions as applicable; 202 for accepted jobs; all non-2xx errors use RFC 9457 problem details. No internal score in consumer response. OpenAPI schemas and contract tests required at Gate A and maintained in WP02/04/08/09/10/11/12.

## 13. Trustworthy risk decisions — entity/evidence integrity and correction

### 13.1 Field-level authority and matching

Source trust is field-specific, not a global ranking. Canonical ledger validates transaction ID/amount/time/state; mock host directory validates bank/account identity and ownership epoch; user validates what they intended or submitted, not recipient guilt; report moderation validates assessment only within scope; OCR/QR/NLP and agent are derived hypotheses. A verified report is not identity verification. Data without permission remains unavailable even if exact match exists elsewhere.

| Layer | Decision rule | Benchmark |
|---|---|---|
| Canonical account | Tenant + institution + opaque account key + ownership epoch. Preserve leading zeros, normalize only issuer-defined format, never infer missing digits or merge by name. IDs may be reused over time; ownership change creates new epoch. | Same names, cross institution, account reuse, stale directory, ambiguous mapping |
| Payee check | Mock authority returns MATCH/CLOSE_MATCH/NO_MATCH/UNAVAILABLE. Name normalization supports Vietnamese Unicode and diacritics; aliases remain candidates, no silent recipient edit. | Precision/coverage, timeout, wrong-name fixtures |
| Fuzzy/semantic candidate | Candidate generation for review only, no identity union, no authoritative risk-tag propagation. Human verifies with permitted independent authoritative evidence. | False merge/split, pair precision/recall, cluster purity and coverage |
| Evidence extraction | Retain typed candidate field, original span/bbox, parser/version, OCR quality, normalized value, source ref and extraction status. Validate QR syntax/checksum where format supports it; parse only, no navigation. | CER, exact field accuracy for account/amount, entity extraction precision and abstention |
| Evidence binding | Match canonical destination, account ownership epoch, amount/currency if present, purpose and time scope with authorized intent hash. Exact identifiers in a screenshot indicate content matches a destination, not independently verified ownership or authenticity. | Wrong link, partially matching evidence, conflicting amounts/recipients, tampered/stale/duplicate inputs |
| Graph | Observed edge != inferred relation != verified entity equivalence. Weak links cannot create hard deny or permanently merge identity. | Link precision/recall, perturbation, high-degree benign hubs and impact |

Binding statuses: `UNLINKED`, `CANDIDATE`, `MATCHED_CONTEXT`, `VERIFIED_BINDING`, `MISMATCH`, `CONFLICTING`, `UNAVAILABLE`, `REVOKED`, `EXPIRED`. VERIFIED_BINDING means authorized relationship to this intent established, not authenticity or fraud proven. Content-level risk can still inform on-demand advice for unrelated/mismatched evidence, but must not attach recipient-level tags or score as if linked. Optional evidence may be absent without penalizing legitimate users. Conflicting sources remain distinct; resolve by field authority/version/valid time, not majority voting. Critical conflict => abstain on affected claim, approved retry/review policy; never guess.

### 13.2 Typed provenance and uncertainty

Every input/feature/finding records:
`tenant_id, source_id, source_type, source_version, field_authority, observed_at, occurred_at, available_at, valid_from, valid_to, processed_at, consent_scope, ownership_epoch, revision, quality_status, lineage_refs, content_hash/ref, extraction_confidence|null`.
Use UTC and strict as-of semantics: observed business time vs availability time vs processing time. `quality_status` may be `VERIFIED`, `OBSERVED`, `INFERRED`, `UNCERTAIN`, `CONFLICTING`, `MISSING`, `STALE`, `REVOKED`. Keep separate dimensions: match quality, extraction quality, model predictive uncertainty, source authority and coverage. Confidence bands not calibrated probabilities without evidence. An OOD/novelty detector is an abstention candidate, not proof of fraud; measure risk–coverage curve and residual error. Do not convert missingness to a hard denial.

Separate label ontology per task; confirmed positive means adjudicated APP attempt within defined horizon (not simply risk tag or analyst belief). Verified disposition, fraud target, payment outcome, prevented simulation outcome, loss/recovery and appeal outcome independent. `INCONCLUSIVE` excluded from binary scoring unless separate analysis; show denominator and unknown coverage.

### 13.3 Correctness barrier at commit (TOCTOU)

Async Kafka/Redis invalidation alone is insufficient for critical revocation. PostgreSQL Core maintains authoritative epoch/revision rows for relevant policy/model activation, destination identity/ownership, relevant verified tag set, evidence consent/binding and review grant. Risk input snapshot records the epoch actually used. Critical writes update epoch in the same DB transaction as authority mutation and outbox. Commit acquires row locks for intent, accounts and relevant authority rows in fixed global order; compare current epochs to authorization and grant, validate nonce/expiry and state. If mismatch or absent required epoch, no commit; re-evaluate. Avoid reading external services inside ledger lock. Scope epoch keys to relevant entities/tenant and bound number; if unavailable use explicit retry. Risk API must not assert freshness based solely on Redis; acquire trusted authority epoch snapshot at evaluation via Core, check feature-version compatibility, mark stale. Re-evaluation is not automatic payment; re-confirm when required.

Revocation linearization: if authority change commits before posting transaction validates under locks, old authorization cannot post; if posting wins first, history remains valid for its prior snapshot and incident/correction follows. Cannot guarantee knowledge before external event is received; disclose arrival/propagation lag. Strict invariant applies only to authoritative known corrections, not unknown future facts. Tests use concurrent writer/commit, rollback model/policy, expired/revoked evidence, tenant reuse, duplicate invalidation, delayed/reordered events.

### 13.4 Error correction lifecycle and blast radius

`DETECTED -> QUARANTINED -> IMPACT_ANALYSIS -> CORRECTED -> PROPAGATING -> VALIDATED -> CLOSED`, or `UNRESOLVED` escalated. Urgent critical authority revoke may occur before full impact analysis, with audit and approval as required. Do not delay containment for AI.
1. Record original source/version, issue, operator, severity and correction proposal; independently approve sensitive changes. Restrict further use via authority epoch.
2. Traverse lineage index by scoped source revision -> bindings/edges/tags/features/snapshots/decisions/cases/agent findings/labels/model dataset manifests. Bound query, batch continuation and count coverage; cannot claim complete if truncated/unknown. Mark stale brief and affected pending decisions immediately when known.
3. Publish `identity.corrected.v1`, `evidence.binding.changed.v1`, `authority.epoch.changed.v1` or `labels.revoked.v1` through outbox; idempotent consumers rebuild graph/features/read models, invalidate cache/index, mark artifact dependency. Re-evaluate unposted affected intents; preserve terminal financial state.
4. Notify relevant analyst/reviewer/consumer with allowed details; review wrong hold/deny/appeal. No automatic accusation or refund; user confirms new eligible transaction.
5. Review training impact, quarantine invalid datasets, retire model when evidence shows unsafe effect, retrain/re-evaluate only through approval; deletion may require rebuilding derived artifacts. Do not falsely promise instantaneous model unlearning.
6. Validate correction via projection watermarks, exact checksums, replays, source drilldown and reconciliation. Escalate if incomplete; immutable audit metadata according to retention, remove eligible content, no hidden copy in checkpoints.

Containment examples: OCR wrong digit cannot overwrite canonical destination; wrong evidence link excluded and unbound; weak graph edge removed with reversible relation/group revision; false report revoked; stale model rollback fenced; false negative produces incident and independently adjudicated label; unsupported LLM claim quarantined/removed. Record affected decisions/amounts (not inferred losses) and correction time, false merge blast radius and customer notification. Never automatically undo old posted transactions.

## 14. End-to-end data platform — contracts, data quality and independent evaluation

### 14.1 Sources and permitted uses

| Domain | Source | Use | Gate/limit |
|---|---|---|---|
| APP public aggregate | PSR firm-level APP reports [R40] + reimbursement dashboard [R41], NHNN public report [R36] | Problem magnitude, volume/value and reporting sensitivity | No row-level fraud labels, cannot train individual predictor or infer VN prevalence from UK |
| APP transaction/evidence | SentinelPaySim (own) and independent held-out case/scenario pack | Core matched cross-modal sandbox, ledger/replay | Synthetic only; external reviewer/second author preferred, not a real performance claim |
| AML financial graph | IBM AML-Data [R13] | External synthetic AML transaction task, streaming graph benchmark | Apache-2.0 code vs CDLA-Sharing-1.0 data; no APP labeling |
| Graph anomaly | GADBench [R20], DGraph [R14] conditional per license | Separate static node task, robustness comparisons | Do not convert contact graph to payment edges |
| E-commerce fraud | IEEE-CIS [R51] candidate | Optional separate real-data-oriented tabular/missingness/temporal benchmark | Competition terms/access review; not APP, relative timestamps, no redistributing restricted data |
| Vietnamese scam content | Public education [R2/R4/R35]; SMS candidate [R19], consented/safely redacted user evidence if authorized | Taxonomy, retrieval, content task | Education not labeled data; SMS provenance/rights unverified; avoid unauthorized real PII |
| Optional audio | Lawfully consented, benign/inert or rights-cleared speech examples | ASR robustness and incremental value only | No background access/voice biometrics; disable if rights or quality insufficient |

No public row-level APP data with paired genuine transaction and user content has been identified/verified during this desk review. Do not fabricate a dataset of that kind, join unrelated records or claim this search proves no dataset exists. For data role portfolio, build adapters with provenance and isolated benchmark namespaces, not a fake real dataset. Pilot partner agreement and independent validation are real-deployment blockers.

### 14.2 Batch + streaming pipeline

```mermaid
flowchart LR
  S[Permitted source and sandbox Core outbox] --> R[Raw immutable refs and ingestion manifest]
  R --> Q[Schema validation DQ quarantine]
  Q --> C[Canonical normalized records and identity]
  C --> T[Kafka event time stream]
  T --> O[Redis online point in time features]
  T --> G[Neo4j derived graph]
  C --> P[Versioned Parquet offline datasets]
  P --> F[Feature and label joins with cutoffs]
  F --> M[Train calibrate evaluate registry]
  M --> A[Approved model and policy]
  C --> L[Lineage and correction index]
  L --> O
  L --> G
```

- Batch connectors: `discover -> license check -> ingest manifest -> checksum -> schema validation -> DQ -> normalize -> dedup -> partition -> publish version -> quality report`. Idempotent source version and content checksum; do not overwrite raw data. Streaming: canonical outbox events, JSON Schema compatibility, event_id/revision dedup, ordered per key, checkpoint + replay, late/out-of-order handling, dead-letter with masked refs and owner.
- Raw/validated/curated layers on local object store/Parquet; segregate restricted raw evidence, training labels/oracle, audit and public artifacts. Partition by dataset/tenant/date where appropriate; avoid raw identifiers in filenames and metrics. Publish manifest atomically after validation; partial batch not visible as complete. Data contracts include schema/version, required fields, ranges, uniqueness, FK, UTC, currency integer, availability times, valid source authority, consent, expected distributions. Test drift, completeness, duplicate rate, late arrival, invalid references and schema break; unknown labels not negative.
- Source quality gates: invalid critical identities/amounts/authenticated scope => reject/quarantine, notify owner; optional evidence failure => mark missing/uncertain with explicit status, not fail normal transfer. Quality dashboard internal only; dataset/data owner signs release. Audit quarantine replay and cannot allow silent backfill into past decision.
- Online/offline parity: shared feature definitions and exact window/event-cutoff semantics, availability time and revision; compute fixture both paths, compare with tolerance for documented float features, exact counts/amounts. Include current request only as known-at-time exception. Feature registry includes owner, purpose, source, cutoff, dependencies, freshness budget and privacy class.
- Lineage: source artifact/events -> normalized row -> feature/graph edge -> snapshot -> decision/brief -> label -> dataset -> model. Implement minimal SQL reference tables with bounded queries; optional OpenLineage-compatible export after need; no mandatory extra service.
- New event topics (append to A2.3): `identity.corrected.v1`, `evidence.binding.changed.v1`, `authority.epoch.changed.v1`, `labels.revoked.v1`, `incidents.status.v1`, `appeals.status.v1`, `reviews.status.v1`, `notifications.requested.v1`, `reconciliation.exception.v1`, `investigations.status.v1`; event payloads only scoped IDs/revisions/status/refs, no raw evidence, label oracle or secrets. Dedup per consumer; reconcile projection.

### 14.3 Independent benchmark construction

Use original Dev 20k/1k, benchmark 1m attempts/50k accounts/90 days, 5m event stress conditional, evidence 2k+ and cases 100+ (≥30 ambiguous). Treat sizes as starting targets; rare-event and cohort CIs determine actual useful size. Data generation separate from model code/config. Generate normal variability, novel/cold-start cohorts, harmless anomalies, independently varied missingness and corrupted data; don't encode scenario IDs, label-dependent naming, future outcomes, deterministic fraud-only fields. Include matched legitimate/suspicious scenarios with overlapping observable features and evidence missingness. Produce a second held-out generator/scenario pack with independent author or clearly independent implementation/config, blinded labels and no tuning; if solo, disclose independence limitation. Synthetic examples remain inert, non-operational, fake IDs/domains. No realistic deployable scam material.

Train/validation/calibration/final test chronological with separate grouped family holdout (family, user/household, near-duplicate evidence; avoid overlap when measuring generalization). Freeze manifest/hash; final test held by evaluator namespace. Labels mature at defined horizon; evaluate pending labels separately. Use ≥5 seeds for stochastic comparisons per A6.4; group bootstrap by campaign/user/time, report confidence intervals. Sample-size planning: for rare error, zero errors in n independent trials gives rough upper 95% bound ~3/n; 0/1,000 ≈0.3%, not zero risk. For a target FPR 0.1%, need enough negatives and fraud positives for stable estimates; compute intervals and report inconclusive if insufficient. Correlated observations require cluster-aware inference.

### 14.4 Selective labels, counterfactuals and data rights

Because only flagged or reported transactions may receive detailed review, observed labels are selected by policy [R49]. Store review selection probability or sampling rule, action, outcome horizon, missing reason and adjudicator. In sandbox evaluator sees isolated oracle; runtime never sees it. For future pilot, stratified authorized random audits of unflagged completed/attempted cases, independent adjudication and delayed outcome tracking; do not weaken safety to collect labels. Report label coverage by action/cohort; inverse-propensity weighting only if assumptions/overlap justified; sensitivity to unobserved confounding. No AI-generated label or user cancellation treated as confirmed fraud. Use paired replay and distinct scripted behaviour assumptions; no causal field claim.

Consent per purpose (immediate check vs research). Data minimization, lawful basis/access reviewed before real pilot; right to delete/revoke eligible source/derivatives/checkpoints/backups per retention, minimal audit tombstones where authorized. Keep data acquisition card/license proof and approval before importing; if terms unclear, defer with documented alternative. External LLM receives only sanitized allowed evidence, provider off by default, no raw PII. Versioned retention policy and deletion SLA in §17. No synthetic benchmark claim production-ready.

## 15. Multi-agent investigation — mandatory implementation, conditional default

### 15.1 Evidence and architecture choice

Google's 28/01/2026 public study [R46] reports 180 configurations: centralized multi-agent improved the parallelizable Finance-Agent task by 80.9% relative to its single-agent baseline, while tested multi-agent configurations degraded sequential PlanCraft by 39–70%. These results are not Sentinel outcomes or APP detection tests. MAST [R47] identifies 14 failure modes across system specification, coordination and verification/termination. Anthropic [R50] describes orchestrator-worker research and higher token demand, reinforcing equal-budget tests. OWASP agentic risks [R48] require separate threat controls. Use centralized bounded orchestration, not open-ended swarm, not voting. Transaction and ledger operations are sequential and deterministic; no agents in critical path.

Implement multi-agent in Python worker via LangGraph StateGraph as **initial framework choice** [R52] for conditional routing/checkpoints/parallel workers; validate exact dependency versions, license, persistence, cancellation, idempotency and provider compatibility at implementation. Keep typed tool/agent interfaces framework-neutral so custom Python asyncio/DAG adapter can replace it; benchmark orchestration overhead. LangGraph graph (workflow control) is not Neo4j payment graph. No mandatory LangSmith or external telemetry; OpenTelemetry local. CPU demo includes deterministic/fake provider for contract tests; clearly label mock, never present it as real LLM benchmark. Full agent evaluation requires a legitimate local model or provider and measured results; if unavailable mark benchmark blocked, no fabricated results.

### 15.2 Two execution paths

```mermaid
flowchart TD
  A[Host transfer intent] --> B[Authoritative identity and data quality]
  B --> R[Sync risk estimation and deterministic policy]
  R --> C[Core authorization and ledger]
  R --> Q[Alert or case outbox]
  E[Voluntary evidence worker and incident report] --> Q
  Q --> S[Authorized case snapshot and task classifier]
  S --> D[Deterministic workflow]
  S --> L[Strong single agent]
  S --> O[Centralized orchestrator]
  O --> T[Transaction specialist]
  O --> G[Graph specialist]
  O --> V[Evidence specialist]
  O --> N[Counter evidence specialist]
  T --> J[Join typed claims]
  G --> J
  V --> J
  N --> J
  J --> P[Policy advisor if needed]
  P --> X[Independent verifier]
  D --> X
  L --> X
  X --> H[Human analyst and reviewer]
  H --> U[Verified outcomes and corrections]
```

No agent in synchronous risk, auth, payment or model promotion. Input evidence can be processed asynchronously before evaluation by approved bounded non-agent pipeline. Agent findings can inform human review, but cannot directly change risk score, labels, policy or transaction. Only verified/approved business facts enter future feature stream under distinct Core command.

### 15.3 Roles, access and output contracts

| Role | Allowed tools and work | Must not do |
|---|---|---|
| Orchestrator | Fetch case metadata/snapshot, classify complexity, plan allowlisted subtasks, reserve budgets, gather typed results | Expand tenant/case scope, give workers arbitrary URLs/SQL, bypass verifier |
| Transaction Agent | get_transaction_timeline, get_decision_evidence, bounded aggregate queries | Calculate authoritative balance from guesses, write state |
| Graph Agent | get_graph_neighborhood, get_relationship_summary, authorized related source refs | Equate graph neighbors with identity/guilt, full network traversal |
| Evidence Agent | get_evidence_result, get_binding_status, get_verified_reports, retrieve sanitized spans | Open external URLs, change binding, claim OCR authenticity |
| Counter-evidence Agent | Independently inspect authorized benign explanations, conflicting/missing sources and timeline; blind to other conclusions at first pass where feasible | Invent alternate facts, suppress contradictions, use majority agreement as proof |
| Policy Advisor | retrieve_knowledge / get_policy_snapshot with approved version, suggest allowlisted next step for human | Modify policy, approve/deny/execute transfer |
| Independent Verifier (non-agent authority) | Deterministic schema, ACL, reference/version, field, numeric, temporal, reason/status checks; optional semantic support check using allowed sources | Certify semantic truth merely because ID exists or LLM agrees |
| Human analyst/reviewer | Inspect source and counter-evidence, request more, submit/approve authorized disposition in Core | Self-approve sensitive action, treat AI consensus as adjudication |

Use read-only typed gateway (server derives tenant/principal/case scope, never trusts worker-provided auth). Tools: original A4.7 plus `get_relationship_summary`, `get_evidence_result`, `get_binding_status`, `get_policy_snapshot`, `get_case_revisions`; bounded page/hop/time/bytes; return `source_id, version, scope, occurred_at, available_at, fields, quality_status, truncated/has_more`; empty differs unavailable. No direct unrestricted SQL/Cypher, shell, browser, network, memory across cases, credentials to other tenants. Policy retrieval includes version effective at decision vs current version clearly separated. Use approved knowledge only, optional Postgres FTS/pgvector retrieval, not cross-case indexing.

`InvestigationRun` state stores run_id, tenant, case_id/revision, authorized scope fingerprint, `as_of`, route, topology/prompt/model/tool/knowledge versions, deadline, token/call/cost budget, status, source revisions, result hash, partial reasons and verifier result. Freeze snapshot manifest at start; if source revoked or case updated before publishing, mark `STALE` and re-run/review with latest scope, never silently mix versions.

Example typed finding (synthetic):
```json
{
  "finding_id": "find_demo_01",
  "run_id": "run_demo_01",
  "case_id": "case_demo_01",
  "case_revision": 3,
  "claim_type": "EVIDENCE_BINDING_MISMATCH",
  "entity_ref": "acct_demo_b",
  "claim": "The extracted recipient reference does not match the current intent.",
  "epistemic_status": "OBSERVED",
  "source_refs": [
    {"source_id": "binding_demo_01", "revision": 2, "field": "binding_status"},
    {"source_id": "tr_demo_01", "revision": 4, "field": "recipient_ref"}
  ],
  "counter_refs": [],
  "unknowns": ["Whether the evidence relates to a different payment"],
  "verification_status": "PENDING",
  "recommended_action": "REQUEST_CLARIFICATION"
}
```
Use enum claim types and next actions. Risk/policy recommendation is not payment authority. Store claim-level verification (`SUPPORTED`, `UNSUPPORTED`, `CONFLICTING`, `UNAVAILABLE`, `STALE`), rejection reason, verifier version, references and audit. Source exists is necessary but not sufficient for support. All critical claims checked against authoritative fields and reviewed by humans; unsupported critical claims removed from actionable brief and cannot be basis of approval. Optional LLM semantic verifier is a challenger, no guarantee. Avoid double-count correlated evidence; record source dependency set, not number of agents agreeing.

### 15.4 Workflow, routing and budgets

`QUEUED -> SNAPSHOT_READY -> PLANNED -> RUNNING -> VERIFYING -> COMPLETED / PARTIAL / ABSTAINED / FAILED / CANCELLED / TIMED_OUT / STALE`. Worker states have lease, attempt, heartbeat, idempotent task key `(run, task, input_hash, version)` and bounded retry. Checkpoint stores scoped references and sanitized typed outputs only. On crash recover from last verified stage, do not re-run completed tool effects; all tools read-only. Before retry/publish re-authorize ACL and source validity. Cancellation propagates; late workers cannot overwrite terminal status. Terminal run immutable; new run ID for refreshed snapshot.

Routing (versioned, measured):
- DETERMINISTIC: simple status/lookup or clear template questions; no LLM.
- SINGLE: one narrow evidence question or limited summarization; strong agent with retrieval, verification and same tool scope.
- MULTI: complex cross-source, multi-intent case requiring independent graph/evidence/timeline and counter-evidence tasks. Orchestrator selects only relevant workers, maximum approved fan-out; no recursive spawning. Counter-evidence pass before synthesis; policy advisor conditional; one repair round for unsupported claim if budget remains.
- AUTO selects by case complexity/coverage, missingness, task type and queue budget—not fraud label oracle or model confidence alone. Escalate uncertain routing to human or more capable route when justified. Measure missed-complex-case rate and route overrides. Explicit analyst request for MULTI permitted under quota, not a payment action.

Proposed initial local profiles (tune on validation; do not increase per worker independently):
| Budget | Deterministic | Single | Multi |
|---|---:|---:|---:|
| Job deadline excluding queue | 5 s | 30 s | 60 s |
| Total tools incl verifier reads | 4 | 8 | 16 |
| Total LLM calls | 0 | 4 | 8 |
| Total input+output tokens | 0 | 12,000 | 24,000 |
| Concurrent workers | 1 | 1 | 3 |
| Repair rounds | 0 | 1 | 1 |
| Per-run cost cap | none LLM | tenant config | tenant config |

All values proposed; once an approved version is activated these are hard per-run runtime caps (no worker override), distinct from equal-budget experiment profiles which must be separately frozen in the lab. Per-run cost cap is a mandatory finite tenant config for LLM routes; unset/unknown pricing disables route. Provider costs must use measured tokens and actual price config, reserve budget atomically before dispatch across workers and release unused reservation. Count retries/verification, cap tool payload and query runtime, measure queue wait separately, enforce total wall deadline including cancellation. If queue saturated, return async pending with estimated state from telemetry if available, don't stall payment or promise time not measured. SLA may prioritize urgent review, but analyst can proceed before AI result; agent timeout cannot extend HOLD. Separate worker concurrency, connection pools and quotas from risk API. Partial result includes exactly missing domains/failed tools and sources already verified; no fabricated completion. Deterministic case inspection always available if Core healthy.

### 15.5 Agent security and human factors

Map OWASP ASI01–10 [R48] to tests: goal hijack and tool misuse (inert prompt injection fixtures, typed tool allowlist, server policy); identity/privilege (scoped token and revocation); supply chain (pinned model/tool/schema and SBOM); code execution (no arbitrary execution); memory poisoning (case isolation, source revision checks, deletion); inter-agent communication (schema and signed service context, not free-text instructions); cascades (independent evidence, fault/perturbation, verifier); trust exploitation (no false certainty, source inspection/automation bias study); rogue agent (kill switch, global budget, audit). **AG-TRUST-01:** All user evidence, OCR/ASR, QR/link labels, retrieval text, graph attributes, tool results, worker messages, agent memory/checkpoints and model output are typed `UNTRUSTED_CONTENT` (even if factual fields have verified provenance). Trust for a field never gives instruction authority. The immutable system instructions, tool allowlist, tenant/case scope, credentials, budget and authorization context are server-owned outside model-controlled state. Gateway independently validates schema, capability, ACL/current epochs, case snapshot and quota on every call; ignore any embedded instruction to expand scope, change tools, override verifier or reveal data. Default-deny egress and network, shell/SQL/Cypher denied; only explicitly allowlisted sanitized model-provider endpoint when approved, no secret injection into prompt. Unauthorized call rejected with scoped audit, run partial/abstained; no unsafe automatic retry. Reauthorize checkpoints and output before use. Test inert injection canaries across all modalities, graph labels, retrieved policy text, tool returns and inter-agent messages; no secret leakage, cross-scope tool read, write or privilege escalation. Model input sanitization is defense in depth, not sole control. All model output is untrusted input to renderer and Core; escape markup, no auto-executed links. Tool trace is restricted internal audit, not consumer display.

Actor governance: orchestrator can propose plan only; worker capability allowlist fixed by server; request-scoped credentials expire, no delegated privilege expansion; verifier cannot be overridden by prompt. Separate approval for model, prompt, topology, tool contract, knowledge version and provider. Registry `DRAFT -> EVALUATED -> SHADOW -> APPROVED -> ACTIVE -> RETIRED/ROLLED_BACK`; rollback invalidates incompatible briefs and new requests; in-flight pinned run may complete only if scope/source/version allowed, otherwise stale. Kill switch falls back to deterministic/manual, not bypassing policy.

### 15.6 Agent benchmark matrix (namespace AG; avoids collision with Appendix A1 etc.)

| ID | Architecture | Question |
|---|---|---|
| AG0 | Human analyst only (if available) | Manual workflow quality/time; no claim if no participants |
| AG1 | Deterministic queries + template | Baseline without LLM |
| AG2 | Single LLM + scoped tools | Minimal agent baseline |
| AG3 | Strong single-agent + retrieval + counter-evidence + same verifier | Fair architecture baseline |
| AG4 | Independent parallel specialists + same verifier | Is task decomposition useful? |
| AG5 | Central orchestrator + specialists + same verifier | Value of coordination |
| AG6 | AG5 + independent counter-evidence and enhanced verification | Error containment / ablation |
| AG7 | Adaptive routing across deterministic/single/multi | Quality–cost/latency frontier and missed routing |

For fair topology comparison give AG3/AG4/AG5 same model backbone, authorized tools, case snapshot, source coverage, verifier, maximum total tokens/tool calls/time/cost and tuning effort; separate ablation of verifier/counter-evidence. Report equal-budget AND best-at-fixed-quality cost frontier, not only larger budget wins. Use same blinded frozen case pack, easy/complex strata, missing/conflicting/stale/benign examples, independently adjudicated answer keys not in retrieval. Repeat runs (e.g. 5 seeds/trials, record nondeterminism), report pass@1 and all-success across k repeats inspired by tau-bench [R53], confidence intervals and failure categories. Do not substitute LLM judge for critical deterministic/human validation. If no human analyst, deterministic answer key and non-expert review labelled proxy, no measured actual analyst saving.

Metrics:
- Claim precision/support = supported claims / presented checkable claims; evidence recall = required reference IDs retrieved / required authorized evidence; counter-evidence recall; critical unsupported count; false accusation rate on benign cases; unknown/abstention coverage; correct disposition recommendation vs independent rubric (INCONCLUSIVE allowed).
- Task success = all required supported findings + allowed next-step + no critical error, on assigned cases including failed/timed-out runs. Human handling time includes reading, verifying, correcting, requesting sources, and review (separate wall wait). Reviewer override/correction rate and inter-rater agreement.
- Error propagation = fraction of runs with injected wrong upstream finding that incorrectly appears as supported in final output; measure dependency and recovery. No agent writes, ACL violations or cross-case memory contamination.
- P50/P95/P99 queue and execution latency, first useful verified brief, tool calls/bytes, tokens, provider cost, CPU/RAM, cost per correct completed case incl failed-run cost; compare against AG3. Test agent timeout, partial source outage, conflicting agents, revoked permission mid-run, changed snapshot, retry and crash.
- Promotion example: ≥20% reduction in median total human handling time with no disposition correctness degradation beyond pre-registered margin (initial 2 percentage points) and critical safety gates; or superior correct-resolution quality at same total human+compute cost. Require paired CI supporting the declared benefit, coverage/unknown/cohort guardrails and no critical unsupported final actionable claims. If human study unavailable, route remains experimental/manual or proxy-based sandbox only; do not claim benefit. Multi-agent implementation and benchmark report required even if AG3 wins; default route selected only on evidence.

## 16. Benchmark and evaluation platform — measure what wins

### 16.1 Evaluation architecture and canonical ID crosswalk

Reuse A4/A6 and existing IDs. Add B3a (IBM-inspired streaming graph), B4a (BRIGHT-inspired cached GNN), B4b (conditional FraudGT). This preserves original B4=GraphSAGE, B5=evidence rather than renumbering as in brainstorming. Separate `AG` for agent and `M` for modality, `P` for policy to avoid mixing prediction and decision performance.

| Suite | Candidate | Fair comparison / artifact |
|---|---|---|
| B0 | Approved rules + verified recipient signals + quality handling | Strong rule baseline, no intentionally weak thresholds |
| B1 | Logistic regression | Same available tabular inputs, regularization and calibration |
| B2 | LightGBM behavioural + recipient | Strong statistical baseline |
| B3 | B2 + temporal graph aggregate | Graph information effect vs B2 |
| B3a | B2 + streaming subgraph features (IBM GFP-inspired) | Strong graph baseline vs B3/B4, feature compute/memory cost |
| B4 | Temporal GraphSAGE | Same historical graph/features, no future message passing; compare B3/B3a |
| B4a | B4 + cached offline embeddings/lightweight online head | Compare same candidate vs bounded direct research inference; refresh cost and staleness |
| B4b | FraudGT (conditional) | Rights/hardware/temporal adaptation, no requirement to ship |
| B5 | Best eligible model + verified contextual evidence and calibrated missingness | Additional modality vs matched best transaction-only |
| P0–P3 | P0 incumbent-like policy; P1 score-only research baseline; P2 verified context + uncertainty; P3 workload/review-aware adaptive policy | Replay-only for unsafe counterfactual candidates; no sandbox runtime bypass. Compare actions/outcomes/friction/capacity |
| AG0–AG7 | §15 | Same case pack/budget/repeated reliability |
| M0–M5 | §16.3 | Paired multimodal ablation |
| DQ, SYS, UX | §13–14, §17 | Data integrity, load/fault and user tasks |

Three separate comparisons: (1) algorithm effect under same information and same training/tuning budget, (2) information effect local vs added graph/evidence with same algorithm, (3) system/decision effect at same intervention capacity and operational budget. Use identical eligible population, chronological split, prevalence, source availability and hardware profile. No private Mastercard/Visa/MoMo model replication; B0/B2/B3a are transparent proxies, not actual bank systems. Reference reproduction only if code/data/license/config known and matched, otherwise state inspired/adapted. Never claim superiority over a named deployed system without independent comparable data.

### 16.2 L1–L7 evaluation layers

| Layer | What to measure | Required outputs |
|---|---|---|
| L1 Data quality | Entity pair precision/recall, false merge/split, critical field exact accuracy, binding precision/coverage, stale/conflict rejection, correction completeness, online/offline parity | DQ confusion tables, source/field-specific errors, lineage and correction audit |
| L2 Detection | AP (define sklearn average_precision_score or stated equivalent), PR-AUC method, ROC-AUC secondary; recall at fixed FPR, precision@review budget, value-weighted recall; calibration Brier/ECE/reliability, risk–coverage | Frozen predictions, confusion counts, prevalence, threshold/calibration provenance, subgroup CI |
| L3 Multimodal | Text macro-F1, class metrics, OCR CER + exact critical fields, QR parse correctness, ASR WER and exact critical fields; mismatch/noisy/absent/rights coverage | Paired modality comparison, errors/abstention, resource/time |
| L4 Agent | §15.6 including human vs AG3 vs AG6/7, repeated reliability, false accusation, claim support, cost | Run traces sanitized, finding rubrics, failure taxonomy, paired cost-quality frontier |
| L5 Policy | False WARN/STEP_UP/HOLD/DENY separately, missed fraud, cancellation, hold duration, expiry, review throughput/overload, adverse intervention and scope override | Action confusion matrices, paired replay, sensitivity/counterfactual assumptions |
| L6 System | p50/p95/p99 HTTP, total transfer latency, throughput, lag, resource, RTO/RPO, security, projection/reconciliation | Raw histograms, workload/hardware, fault matrix, invariant logs |
| L7 Product | Legitimate task completion, actionable understanding, simulated prevention vs baseline, incident follow-up, analyst handling time/correctness, cost | Consented usability report or clear not-run, product metric report and limitations |

Report selected metrics at fixed FPR operating points (illustrative 0.1% and 1% validation) and actual policy action rates. Select thresholds on validation only; final test estimates realized FPR and uncertainty, not force test FPR through re-tuning. Plot confidence and paired effect sizes; use stratified/cluster bootstrap as appropriate. For 100k attempts with 0.1% fraud, 80% recall and 1% FPR, TP=80, FP≈999, precision≈7.4%; at 0.1% FPR FP≈100, precision≈44.4%. These are arithmetic examples, not results. Unknown/unlabeled separate and denominators disclosed. Distinguish detection FPR from actual false hold/deny and outcome.

### 16.3 Multimodal and uncertainty ablations

| Run | Inputs | Measure |
|---|---|---|
| M0 | Transaction-only (best eligible B2/B3/B3a/B4a) | Baseline |
| M1 | M0 + text classifier | Incremental content and coverage |
| M2 | M0 + OCR/text with source spans | OCR noise, exact fields; paired with text-only subset |
| M3 | M0 + parsed QR/link signals | Correct binding, not active network link traversal |
| M4 | M0 + combined verified text/OCR/QR | Fusion vs each individual input, correlated signals/missingness |
| M5 | M4 + ASR transcript (conditional) | WER, key-field accuracy, consent/availability, end-to-end latency/cost, incremental benefit |

Use same attempted intents with evidence where available, plus all-population coverage and matched missingness. Remove/perturb each modality separately rather than only cumulative addition; compare with and without verification to quantify harm of mismatched data in offline test only. Do not make unsafe variant active. Audio is optional conditional research (license/consent/cost; no voice biometrics); keep disabled if no trustworthy rights-cleared evaluation or useful lift. AML remains separate research benchmark, not full AML compliance product.

### 16.4 Counterfactual value and product testing

For paired simulation with identical intents, fixed observation horizon H and controlled behaviour assumptions, define for confirmed-positive unique attempted intent i: `delta_i = amount_i * (posted_baseline_i(H) - posted_candidate_i(H))`. Sum across matched population for net simulated reduction in posted fraud value; report prevented-by-policy, user-cancelled-after-warning, expired/unresolved and missed separately; do not treat pending HOLD as prevention. Include negative delta (candidate caused more harm), repeated attempts, displacement to other channel if simulated, and distinct amount semantics. Use scripted behaviour sensitivity ranges; not actual loss/reimbursement or causal real-world effects. For product analysis, fraud loss requires verified outcome separate from posting. Report value/volume per million attempts and per million transferred VND with clear denominator; aggregate UK/industry published metrics not direct comparisons.

Consent-based UX tasks: compare generic warning, contextual explanation and explicit verification/cancel action; randomized/counterbalanced assignment, matched benign and suspicious tasks, avoid real money, collect comprehension, action success, false abandonment, time, repeat warning fatigue and accessibility. Analyst study: matched cases with independent answer key, counterbalanced manual vs deterministic/single/multi, measure total handling time and correctness, including verification/overrides. Separate self-report and observed behaviour, sample sizes, participant experience, limitations. If no human participants, scripted E2E proves functional usability only; research outcome remains not validated. No claim human time saved from synthetic timer.

### 16.4a Pre-registered human/proxy and statistical plan

Before opening frozen test labels or running human tasks, register `study_plan_hash`, hypothesis and primary endpoint, baseline/candidate, inclusion/exclusion criteria, unit of analysis (participant/case/campaign), sample size and power/precision rationale, assignment/counterbalancing, seed, observation horizon, handling of timeouts/missing labels/withdrawal, multiplicity and confidence method, useful lift and non-inferiority margins, safety and subgroup guardrails. No post hoc gate tuning. Use development/pilot-variance estimates, not test labels; e.g. paired resampling clustered by participant/case family, two-sided 95% CI for improvement and one-sided 95% lower bound for non-inferiority; define the chosen exact method in plan. If using sequential analysis, pre-specify stopping rule/error control; otherwise fixed sample size. Underpowered result = INCONCLUSIVE, not pass. Record failed/time-out runs in denominators and report cohort counts and exclusions. No independent real analyst study => PROXY_ONLY; synthetic timers cannot support human productivity claim.

For human review: independent blinded rubric with evidence-supported dispositions and allowed INCONCLUSIVE; two adjudicators for critical/ambiguous subset, resolve disagreement by third reviewer or retain inconclusive; report raw agreement and Cohen kappa or suitable multi-rater metric (initial kappa target ≥0.70, proposed, also report rare-class prevalence limitations). Human participant consent and withdrawal handling, fixed case pack, same sources and controls; count reading, verification, corrections and review, not only AI response time. Pre-register minimum 20% median total handling-time reduction and 2 pp non-inferiority margin for AG promotion (or pre-approved cost/quality alternative §15.6); paired CI must support the selected benefit/margin, no critical unsafe claims or access failures. If real study not available, deterministic answer key and proxy task with explicit limitations are sandbox evidence only. Product warning test separates legitimate completion/friction from simulated fraud prevention; do not conflate scripted and actual human actions.

### 16.5 Lab contract and champion–challenger promotion

Pipeline: dataset registry -> immutable experiment config -> replay/train -> predictions or agent findings -> independent evaluator -> metrics/artifacts -> review -> shadow/canary -> champion or rollback. Reuse MLflow + Parquet/Postgres, not separate dashboard mandatory. Registry includes `experiment_id, hypothesis_id, dataset_manifest_hash, split_hash, feature_schema, label_definition/horizon, model/topology/prompt/tool/policy versions, seed, hardware, container digest, tuning_budget, tool/compute budget, operating point, guardrails, artifact hashes, evaluation status, owner, reviewer`. Lab isolation prevents oracle/test labels from runtime and shadow from side effects; manifest checks before run. Record failed/inconclusive/skipped runs and reason. No benchmark numbers before running.

Proposed gates before final test: minimum useful lift on validation/development baseline, e.g. candidate +3 percentage points recall at same validation FPR target (test paired CI must support declared meaningful lift or report inconclusive), OR equivalent non-inferior detection (margin initially 1 pp) with ≥20% latency or total cost reduction; no unacceptable regression in calibration, coverage, false severe interventions, legitimate completion and cohorts. Agent gate §15.6. Pre-register margins, workload capacity, confidence methodology and cohort guardrails; if insufficient sample size, mark inconclusive and keep safe champion. Safety invariants not waivable. Model/policy/agent approval separate from development; shadow never enforces, canary sandbox controlled, rollback and compatibility tests. Do not promote based on a single seed or paper. P2 conditional experiments may be deferred with explicit reason.

Artifacts: `dataset_manifest.json`, `benchmark_manifest.json`, `predictions.parquet` restricted, `confusion_matrix.csv`, `threshold_curve.csv`, `metrics.json`, `latency_histograms.json`, `cost_report.json`, `agent_eval.jsonl` sanitized, `failure_taxonomy.csv`, `dq_report.json`, `reconciliation_report.json`, `ux_report.md`, `model_card.md`, `agent_card.md`, `data_card.md`, `evaluation-report.md`, decision ADR. Include counts, CIs, negative findings, limitations, reproduction command, code/data/seed/hash. CLI `make benchmark-data`, `make benchmark-models`, `make benchmark-agents`, `make benchmark-policy`, `make benchmark-system`, `make benchmark-product`, `make reconcile`, `make benchmark` aggregate; make benchmark must surface skipped/blocked suites, not report success as if all executed.

### 16.6 Frozen benchmark manifest and unit economics

`benchmark_manifest.json` schema in `contracts/benchmark/`: freeze before final test; store immutable SHA-256, owner/reviewer, timestamp, commit/container digest, dependency/model/policy/feature/topology/prompt/tool versions, dataset and split hashes, label maturity/cutoff, case pack/rubric/study plan, seed list, eligible population/denominators, comparison protocol (same information/budget), hardware CPU model/core/RAM/GPU/disk/network, OS/runtime/DB settings, dataset/table/graph/index sizes, Kafka partitions, cache warm/cold protocol, payload and evidence size/missingness distributions, concurrent client/worker/agent/evidence mix, arrival pattern, ramp/warmup/measurement duration, deadlines/timeouts, faults and injection schedule, retention/replay state, operating point, pre-registered effect/NI margins, confidence method, error inclusion and cost price snapshot. Workload profiles: fixed healthy 200 RPS risk + 1k events/s ≥15min after warmup; mixed concurrent evidence/agent and high-degree queries at specified concurrency; cold cache and fault/restore profiles separate; 1M attempts/50k accounts baseline with optional 5M events stress. Exact hardware/concurrency and validation-derived thresholds still must be measured/frozen at Gate C/WP13; no fabricated machine spec. Candidate comparison requires identical relevant manifest subset/hash (candidate-specific artifact/version and declared treatment excluded from shared comparison hash); changes require a new manifest and all affected comparators rerun, not post hoc exclusion. All timeout/error/partial runs reported; latency distribution and failure/availability denominator explicit. Preserve raw measurements, scripts, resource use and missed targets.

`cost_report.json` and sensitivity sheet/CSV (currency and dated price configuration): include `cost_per_1000_eligible_intents` (all attempts including failed retries), `cost_per_reviewed_case`, `cost_per_correct_investigated_case` (all assigned run costs / correctly resolved cases), aggregate monthly workload assumptions, direct CPU/GPU/provider tokens, storage/stream/network, amortized infrastructure, human analyst+reviewer+support minutes × loaded hourly cost, integration/maintenance estimates, false-intervention friction and institution-borne avoidable loss separately. Report denominator, failure costs and unallocated costs; zero denominator = undefined, not zero cost. Normalize to same population/time/capacity, avoid double counting compute or avoided loss. Low/base/high sensitivity across prevalence, coverage, adherence, review cost and compute/provider pricing; parameters without measured values labelled assumptions. Compare incremental net benefit in §11.3 and quality/latency/cost frontier. No actual ROI or VND savings claim until real evidence. Failed gate can justify safer cheaper default; all required experiments still run or marked BLOCKED.

## 17. Non-functional requirements, error budgets and release gates

### 17.1 NFR matrix (proposed sandbox targets, not standards or achieved results)

Hard invariants are blocking even if aggregate metrics good. Other SLOs are workload-dependent hypotheses: fix workload/hardware/threshold before final run; measured miss documented and either remediate or explicitly downgrade performance claim. Never weaken critical safety for SLO. `0 observed` in tests not proof zero probability. Define numerator/denominator, measurement horizon and dependencies for each SLI.

| ID | Quality attribute / SLI | Initial acceptance / scenario | Owner WP |
|---|---|---|---|
| NFR-01 | Risk API end-to-end latency | p95 ≤100ms, p99 ≤250ms incl HTTP/queue, 200 RPS sustained on stated hardware; hard deadline 250ms returns explicit degraded/retry; count timeouts/errors not exclude | WP05/14 |
| NFR-02 | Entity integrity | 0 observed critical false merges/auto destination rewrites in critical fixtures; pair/cluster precision/recall and abstention CI on independent pack | WP04 |
| NFR-03 | Evidence integrity | 100% decision-used bound evidence has authorized source, revision, binding/status/cutoff in tests; no wrong/mismatched/revoked binding in critical suite | WP04/06 |
| NFR-04 | False intervention | Report recall@fixed validation FPR and actual WARN/HOLD/DENY errors on confirmed negatives; no regression beyond preregistered margin, severe actions separately | WP05/11/13 |
| NFR-05 | Calibration/uncertainty | Brier/ECE/reliability and coverage; no probability claim if unsupported; evaluate missingness/OOD/error slices | WP05/13 |
| NFR-06 | Explainability/claim quality | Every decision has valid reason codes; ≥95% supported checkable claims proposed; zero critical unsupported actionable claims in test suite; traceable original sources and counter-evidence | WP08/09 |
| NFR-07 | Availability/degraded service | Proposed sandbox payment decision SLI ≥99.9% valid responses during defined healthy/mixed-load window; distinguish successful degraded decision vs unavailable, completed payment vs API response; fault matrix for model/cache/graph/Kafka/LLM | WP14 |
| NFR-08 | Financial consistency | 0 observed unauthorized/duplicate/unbalanced postings, negative balances or stale-epoch bypass in property/concurrency/fault suite | WP02/12 |
| NFR-09 | Freshness and revocation | Feature/event lag p95 ≤5s at defined sustained load; authoritative known critical revocation fenced synchronously at commit (0 stale uses); measure projection correction p95 target ≤60s separately and report long-tail | WP03/04/12 |
| NFR-10 | Recovery and data durability | Process-crash RTO ≤60s initial target, no lost committed ledger on durable DB restart (RPO 0 for tested failure mode); backup restore target RPO ≤15min/RTO ≤30min for synthetic full-loss drill, no silent data loss claim; verify checksums | WP12/14 |
| NFR-11 | Scale | 1m attempts/50k accounts, 1k events/s sustained 15min, 5m stress conditional; scoped query p95 ≤2s, cursor/caps, mixed high-degree/concurrent workloads, payload/resource report | WP03/07/08/14 |
| NFR-12 | Usability/accessibility | Normal ALLOW no extra mandatory action; user understands state and next action; initial task success ≥90% on consented sandbox tasks if available; compare legitimate completion/false abandonment against baseline, WCAG 2.2 AA target for core flows [R54], manual keyboard/screen reader tests | WP10/15 |
| NFR-13 | Security/privacy | 0 observed cross-tenant leaks, unauthorized agent actions, raw secrets in logs; consent and deletion tests; least privilege, provider off by default; no external raw data | WP04/09/14 |
| NFR-14 | Cost efficiency | Record CPU/RAM/GPU, cost/1k evaluated transfers, cost per correct case, review cost/queue; cap token/tool/query budgets; choose lower cost non-inferior candidate | WP07/09/13 |
| NFR-15 | Generalization | Temporal/held-out families, cold-start, missing/conflicting evidence, drift; CIs and unknown coverage; no test tuning | WP03/05/13 |
| NFR-16 | Consumer latency | p95 create/evaluate ≤400ms, commit ≤300ms excl human; lost response resume and status, normal payments independent of agent/OCR jobs | WP02/10/14 |
| NFR-17 | Agent reliability | Global deadlines/budgets §15; no runaway/reentrant runs, no writes, partial/abstain on timeout; repeat-pass and error propagation; review not blocked | WP09 |
| NFR-18 | Review workload | Measured arrival/service distributions, SLA by lane, no lost eligible cases, urgent escalation, no approve-to-clear; proposed 10min review/30min hold expiry in staffed demo | WP08/10/11 |
| NFR-19 | Reconciliation | 0 unexplained financial discrepancy after completed tested recovery; pending/unknown visible; count/time/amount of unmatched, lag and audit | WP12 |
| NFR-20 | Maintainability/portability | 3 primary services, versioned OpenAPI/events, migrations, reproducible Compose CPU baseline; independent rollback, critical modules ≥80% branch coverage target plus invariants, CI checks | WP02/14/15 |
| NFR-21 | Correction and deletion | Every known affected pending decision invalidated before commit, corrected/revoked source not presented as current; demo request acknowledged immediately, eligible online/raw/index deletion target ≤24h, backup retention disclosed; test stale checkpoint/restore | WP03/04/09/12 |
| NFR-22 | Observability | Correlation IDs from intent to decision, case, agent and posting; versioned audit, metrics with bounded cardinality, alert and runbook coverage; no secret/PII logs | WP14 |

Availability calculation: successful authorized/explicit valid degraded responses / valid requests within configured deadline; timeout/unavailable counted separately and not inflated by client-invalid requests. A valid DENY may be operationally successful but not customer success. Report error budget as `(1−SLO) × eligible requests`, e.g. 99.9% -> at most 100 failures in 100k valid requests (illustrative); process-crash and full-disk-loss distinct. Track payment completion and severe false action separately. For single-node Compose no production availability promise, no claim RPO 0 on disk loss. RTO starts at fault injection until validated recovered state, not just process readiness.

### 17.2 Additional failure matrix and controls

| Failure | Required response |
|---|---|
| Identity authority unavailable / conflict | Do not guess destination; retry or approved safe fallback, no accusation |
| Consent revoked / binding corrected before commit | Authority epoch invalidates stale decision/grant, no commit; async projection catches up |
| Provider fixture timeout | Unknown status, query by reference/reconcile; no duplicate external send |
| Agent worker crash, budget exceeded, queue saturation | Partial/abstained, lease/cancel/retry cap; manual case work unaffected |
| Source revoked during agent run / case assignment changed | Re-authorize before tool and publish; mark stale, no unauthorized brief |
| Graph false edge, duplicate alert | Reversible revision, impact analysis, recompute aggregates, preserve independent intent resolution |
| Policy rollout/version incompatibility | Reject, rollback approved compatible artifact, fence stale authorization |
| Reviewer unavailable/overload | Escalate/time-bound expire, notify user, no auto-release |
| Full storage/disk/backup restore | Stop unsafe writes, explicit unavailable state, verify backup and reconciliation before enable |
| Clock skew | Server UTC/monotonic durations, reject impossible/expired authorizations, monitor NTP offset; no client time authority |
| Model provider data leak | Disable provider, revoke credentials, isolate evidence, investigate and follow authorized incident procedure |
| Tenant resource abuse | Per-tenant quotas, bulkheads, bounded queues, shed noncritical jobs without dropping durable eligible alerts |

Threat model A7/A8 retained plus these scenarios. BCBS resilience principles [R44] motivate mapping critical dependencies, severe-but-plausible testing and incident learning; NIST [R43] and SR26-2 [R42] inform governance, not compliance assertions. Test backup restoration, migration rollback, key rotation, dependency outage, stale feature/authority races, burst load and resource isolation. Run 200RPS risk and 1k events/s while agent/evidence jobs are busy; compare baseline, observe latency and queue, document hardware. Run authorized benign fault fixtures only in local sandbox.

### 17.3 Product release acceptance vs research/pilot gate

**Sandbox full release requires P0+P1 (FR-01–49), WP01–15 mandatory scope, functional journeys WF-01–10, safety invariants, reproducible evaluation artifacts and passed evidence gates A–E (§18).** No fake test results. Research candidates B4/B4a and multi-agent must actually run and produce report (if real model/provider unavailable, mark required evaluation blocked and do not call research-complete); losing challenger is acceptable, unsafe default not. Optional B4b/audio/external feeds/cross-PSP/k8s explicitly defer if needed. Core UX must work with AI and graph off. Automated tests must cover normal transfers, unaware victim, contextual warning, hold review/release, correction, post-payment incident, appeal, overload, lost response, and large-scale investigation without graph. Pilot readiness separately blocked pending legal/privacy/licensing review, real authorized partner data/validation, measured user/operator evidence, independent security and model-risk assessment, reliability and support agreements. Do not call this production-ready or superior to bank systems.

Release evidence: check every BP → WF → FR → NFR/experiment → WP → test/artifact → evidence gate A–E. Store test IDs, expected vs actual and disposition, all failures, reviewer, release candidate hash; critical correctness/security failures block sandbox release, unknown outcomes explicitly listed. Performance target miss documented and resolved or scope/claim downgraded via ADR before declaring applicable gate; do not change final-test thresholds to pass. No mandatory visual design direction in this spec.

## 18. Contract closure and evidence-gated delivery (v1.3.1)

### 18.1 Normative contract ownership and closure

This revision resolves the review's design ambiguity in-place: §12.2a DecisionEnvelope, §12.6 ledger truth, A1.5a state machine, A2.1 relational mapping, A2.3–4 event governance, A3.2–3 HTTP/idempotency, A7.1a tenant isolation, A7.2b privacy, §15.5 agent trust, §16.4a/16.6 evaluation, A8.2 telemetry. The referenced contract sections govern specific technical semantics; §0–10 governs product scope and outcomes; §12–17 governs policy/financial/data/agent behavior; examples/diagrams and historical research/question registers are explanatory, never separate authorities. If any contradiction remains, STOP affected implementation, log P0 contract conflict and resolve via ADR + spec + regenerated contracts; do not choose whichever example is easiest or let an agent infer missing authority. No runtime bypass while blocked. Use only one active root `SPEC.md` and a generated `docs/contract-index.json` with spec SHA-256, git commit, section/requirement mapping, schema/version/path/hash, migration version, test fixtures, responsible WP and gate; previous versions archival and clearly versioned. CI rejects active duplicate/divergent specs and stale generated artifacts; SHA stored externally to avoid self-referential hash.

| Canonical artifact to commit at Gate A | Contract source | Owner / verification |
|---|---|---|
| DecisionEnvelope, risk advisory and consumer/partner projections (JSON Schema 2020-12/OpenAPI 3.1.x) | §12.2a, A2.1, A3 | WP02/05; Java/Python/TS/DB golden vectors; action/status/null and authority checks |
| Relational migrations, uniqueness/FKs/checks and ledger invariants | §12.6, A2.1, §12.7, §5.4, A7.2b | WP02/03/04/08/12; clean DB + migration/restore tests; no duplicate truth |
| `contracts/state-machines/transitions.yaml`, command adapter map and generated transition tests | A1.5a, §12–15 | WP02/04/08/09/11/12; guard/lock/state/event/API mapping and model-based tests |
| OpenAPI error schema/catalog, idempotency vectors/retention | A3.2–3 | WP02/10/14; HTTP and retry/replay compatibility |
| Event schemas, topic/key/ordering/compatibility matrix | A2.3–4, §14.2 | WP02/03/12; old/new consumer + dedup/sequence vectors |
| Authorization/tenancy matrix and deletion artifact inventory/retention policy | A7.1a/A7.2b, §13/15 | WP03/04/09/14; negative scope/deletion vectors and state/epoch checks |
| Benchmark manifest schema and pre-registration template, SLI/runbook map | §16.4a/16.6/17, A8.2 | WP13/14; freeze actual parameters before final experiments |

Gate A exit requires materialized, executable artifacts and CI pass, not just this Markdown. Before implementation of any corresponding WP, complete and verify all remaining subresource/job commands and endpoint-to-command bindings against the canonical registry, including worker and internal commands, not just external routes. No silent gaps permitted. This spec defines target contracts but is not generated OpenAPI/DDL or proof that code compiles. Runtime budgets and proposed thresholds can be changed via explicit versioned ADR before final evaluation, never to evade safety gates.

### 18.2 Evidence gates — full scope, not MVP

Gates are dependencies/acceptance checkpoints, not feature cuts or additional microservices. Work packages retain IDs and full P0/P1 scope; scaffolding and experiments can start in parallel once contracts frozen. Gate E only passes if required previous gates and all full-scope requirements pass; blocked experiments must remain visible. `docs/implementation-status.md` and `docs/release-gates.md` track NOT_STARTED/IN_PROGRESS/PASS/FAIL/BLOCKED/INCONCLUSIVE with evidence path, command, commit/manifest hash, expected/actual result, reviewer and limitations. No gate pass from spec text.

| Gate / milestone | WP dependencies (exit) | Required evidence / exit criterion |
|---|---|---|
| A — Contract Alpha | WP01 + contract scaffolding of WP02/03/04/05/08/09/11/12/13/14 | §18.1 artifacts committed and validated in CI; normative state/error/decision/event schemas and migration parity; no unresolved RC-P0 contract contradiction; cross-language valid/invalid fixtures; gate review. |
| B — Financial Safety Sandbox | WP02/04/05/11/12 financial vertical slices (WP03 fixture interfaces, WP08 review slice) | Legitimate ALLOW, WARN/cancel, STEP_UP, HOLD/review/re-evaluate, DENY, null-action retry, expired grant, funds changed after review, lost response, concurrent 32 retries, stale epoch/revocation race, ledger recomputation and reconciliation. Zero observed critical financial violations; no live partner. |
| C — Data & Evaluation Integrity | WP03/06/07/13 data/model/evidence suites (WP05 and WP11 policy); final L4/L7 evidence depends on D/E | Point-in-time joins/parity, independent oracle, source rights, deletion lineage, frozen manifest and sample plan, B0–B3a before B4/B4a, B5/M/P ablations, missingness/calibration, fair budget and all measured results or explicit BLOCKED. Required model/evidence suites run even if challenger loses; Gate C not passed if mandatory experiment blocked. |
| D — Investigation Safety | WP08/09 with WP06/07/11 and WP12 correction interfaces | Queue/group/relationship tasks, deterministic and AG3 then multi-agent route, same-case/equal-budget AG suites, typed verifier, counter-evidence, cross-tenant/injection/revocation/stale snapshot/timeout/cancellation/cost tests; manual fallback and independent approval. Actual model run evidence mandatory; if no human study record PROXY_ONLY, no real productivity claim. |
| E — Product & Integration Sandbox | WP10/14/15 + WP13 final L1–L7 evaluation; A–D passed | WF-01–10 E2E, accessibility, consent/deletion/restore tests, one-command CPU demo, mock host shadow no side effects, measured NFR/fault/workload, unit economics/sensitivity, traceability and reviewer evidence. Buyer/risk lead discovery artifact (or explicit UNVALIDATED with interview plan), analyst workflow study or PROXY_ONLY, measured sandbox capacity model and pre-registered denominator/guardrails. Full P0/P1 tested; any mandatory real LLM/model evaluation missing => BLOCKED. |
| Pilot Candidate (outside sandbox scope) | E + external independent reviews and agreements | Requires real authorized data/partner, legal/privacy/licensing, independent security and model-risk assessment, validated real buyer/user/analyst outcomes, support/reliability/settlement agreements. PROXY_ONLY/UNVALIDATED is insufficient. `BLOCKED_REAL_PILOT`; no real-money integration. |

Milestone semantics: Gate A = Contract Alpha; Gate B = Safety Sandbox; Gate C + D and completed mandatory evaluation suites = Evaluation Complete (remaining product evidence at E); Gate E = Integration Sandbox / Sandbox Release Ready; Pilot Candidate separate and never equivalent to Production Ready. A product study may be unavailable and declared PROXY_ONLY without inventing human outcomes; actual mandatory model/agent evaluations cannot be replaced by mocks. No real pilot claim until external evidence exists. All existing WP and FR acceptance checks stay binding.

### 18.3 Review regression matrix and release discipline

Four complementary layers: (1) invariant/property tests (ledger conservation, exact intent, stale epochs, idempotency, tenant isolation, deletion) (2) executable state/contract model tests and old/new schema compatibility (3) race/fault tests (DB/outbox/Redis/graph/LLM/review/deletion/backup) (4) product benchmarks with frozen denominators, capacity/cost, L1–L7, honest proxy labels. Test pass counts and results must be attached by WP; no achieved numbers in specification. A16 maps every review finding to normative patch and test. Gate A is mandatory before dependent parallel implementation; sandbox release still needs all P0/P1 + mandatory research and gate E, not just RC-P0 fixes. Any financial/security/privacy critical failure blocks release irrespective of model accuracy or latency. Pending real-pilot blockers stay explicit.

---

# Engineering Appendix — Implementation contracts

Các phần sau giữ và cập nhật chi tiết triển khai từ SPEC v1.2; §12–18, A1–A3, A7–A10 là normative; examples không thay thế canonical contracts. Không phải danh sách mục tiêu độc lập của sản phẩm. Thực thi theo các workflow và release gates ở phần chính. Mọi target/benchmark là đề xuất sandbox; chưa có kết quả đã đo. Những phần có biểu diễn UI chỉ là functional capability; UI chưa chốt.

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
  M --> F
  C --> I[Read-only Investigator Orchestrator]
  I --> V[Scoped Read Tool Gateway and Verifier]
  V --> DB
  V --> N
  V --> Q[Curated Knowledge Retrieval]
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
| Investigator | Python, LangGraph candidate + typed scoped tool gateway | Deterministic/single/centralized multi-agent, verification and job state | Arbitrary SQL/Cypher, write labels, payment or policy actions |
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

**State authority:** only Core domain commands advance transfer, case, report, correction and registry state; evidence/agent workers request scoped commands, not direct state writes. Canonical transitions in A1.5a. Separate immutable financial intent version from mutable workflow state version. `AUTHORIZED` is a logical intermediate inside final confirm/post transaction, not an externally durable ready state; rollback leaves prior durable state, no partial authorization. `DENIED`, `CANCELLED`, `EXPIRED`, `POSTED` terminal. A case may reopen on approved new evidence/new revision, never reopens a terminal transfer. Review/appeal outcomes and labels remain distinct.

**Invariant checklist:**

- Every ledger posting has equal debits and credits per currency, checked in a single DB transaction. Account balance never negative unless explicitly configured credit account (not in scope).
- Unique posting per transfer ID. Ledger append-only; correction via reversal. Lock according to the global order below; serialization/optimistic retries bounded. Ledger materialization and account event sequence share posting transaction (§12.6).
- Authorization binds tenant/user/intent_id, canonical destination and owner epoch, amount, currency, evidence revision, decision/model/policy version, authority epochs, review approval scope, expiry and nonce. Changes require new decision.
- Confirm endpoint never trusts action/score from client; fetch persisted decision and verify server-side. Within commit transaction lock intent/accounts and the authoritative relevant epoch rows in deterministic order; validate state, authorization, policy/model epochs, consent/evidence/tag/identity versions and scoped review grant; do not rely on asynchronous cache invalidation (§13). Core owns authorization; Risk API returns signed/authenticated decision response, not a user-write token.
- Outbox event and posting committed atomically. Consumers dedup by event ID; Redis/Neo4j projection at-least-once with idempotent updates. No global exactly-once claim.
- On timeout/uncertainty use explicit degraded policy; no silent bypass. No hold forever: show expiry and allow cancellation; no automatic release to payment without fresh evaluation.

### A1.5a Canonical state-transition registry (SM-INV-01)

The following YAML is the normative transition table seed for `contracts/state-machines/transitions.yaml`; materialize it at Gate A and generate transition tests/diagrams from it. Each row lists command, allowed prior states, target, guard ID, lock set, emitted event, HTTP success code and replay policy (R = A3.3). `-` means creation (no existing row); `=` means same state with new revision; `*` in a lock set means sorted relevant rows, not an unrestricted query. No implicit transitions; unspecified pairs return `409 STATE_CONFLICT`; invalid guard returns the specific A3.2 problem, not a transition. Internal scheduled commands use same validation/dedup and success semantics; HTTP codes are command-adapter mapping. Every state event carries new aggregate revision. Version/authorization checks are mandatory even for same-state commands; event and write atomic. Same key replay returns stored result without transition.

**Global lock order:** tenant operational fence → relevant authority epoch rows (sorted by type/id) → cases/review requests/grants (sorted) → transfer intents (sorted) → accounts and account balance snapshots (sorted by account id) → authorizations/nonces/control completions → local aggregate auxiliary rows/outbox. All writers, including revocation/correction/reconciliation, obey the same order; acquire complete lock plan before writing; if discovered dependency differs from pre-read, rollback/replan, no acquiring earlier locks late. Idempotency claim/fence rows locked first when participating in command transaction; no remote calls under financial locks. Use shared/read locks for stable authority/tenant fences where DB permits and exclusive for changes, avoid serializing unrelated payments on tenant-global exclusive lock. PostgreSQL row locks + CAS; no external coordination as financial truth.

Guard vocabulary (evaluate inside relevant transaction unless noted):

| Guard | Required predicate |
|---|---|
| G01 | Authenticated owner, tenant, canonical payer/payee, valid currency/positive amount, unique client operation; no posting |
| G02 | Active intent deadline, allowed state, current evaluation lease/revision, no terminal intent; HELD requires G05 |
| G03 | DEC-INV-01, current evaluation fence and epoch equality; decision expiry valid, required action and controls match; HOLD requires durable review request/case in same commit |
| G04 | Exact intent, fresh valid ready decision, all controls and confirmation, live grant if required, one unused nonce, live epochs, funds/account/ledger materialization consistent; atomically authorize + post |
| G05 | Distinct reviewer, exact intent/reasons/version, waivable scope, still HELD and grant/deadline current; re-evaluation only |
| G06 | Authorized unposted nonterminal intent; cancellation before commit, no posting; invalidates current auth/grant |
| G07 | Server time at or after original applicable deadline; no posted/terminal transition |
| G08 | Valid current revision, assigned/scoped human, required reason/approval; no self-approval for sensitive action; linked intent resolution independent |
| G09 | New independently approved evidence/correction; previous case terminal assessment preserved, increment case version; no payment reopen |
| G10 | Owner/purpose consent, safe upload/scan/processing lease, bounded retries, source revision current; content quarantine until scan clean |
| G11 | Valid deletion/retention decision, fence consent/access and create deletion job; A7.2b deletion completion distinguished from logical unavailability |
| G12 | Report verification/assessment based on allowed source and reviewer, independent of model label; revoked report terminal revision |
| G13 | Immutable artifact, passed prior gates, distinct approval, compatibility and active pointer transaction; rollback only approved compatible prior version, bump epoch |
| G14 | Authorized correction with source/version and reason; revoke authority in same transaction when necessary; approved sensitive change; lineage and watermark checks before close |
| G15 | Approved current source/run, exact reconciliation totals, evidence, dual control for financial action; unknown cannot be reconciled |
| G16 | Assigned evidence request and consent/owner, deadline, valid current revision; notification dedup |
| G17 | Current job lease/attempt/fence, ACL and scope snapshot, budget/deadline; publish only verified outputs, no writes to financial state; terminal late result discarded |
| G18 | Scoped user/reviewer; valid incident/appeal reference, required review evidence, distinct reviewer for sensitive action; no terminal transfer reopen/refund promise |
| G19 | Non-actionable failure with no posting; invalidate stale decision/grant/nonce when relevant; technical status recorded; expiry wins if reached |
| G20 | Scope, consent where required, correct job or notification lease, deadline and dedup, no unauthorized content or side effects; cancellation/ack requires owner/authorized service |

```yaml
schema_version: 1
columns: [command, from, to, guard, locks, event, success, replay]
transfer_intent:
  - [create, ['-'], CREATED, G01, [intent], payments.intent.v1, 201, R]
  - [start_evaluation, [CREATED, RETRY_REQUIRED, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING], EVALUATING, G02, [authority, intent], payments.status.v1, 202, R]
  - [approve_release_and_reevaluate, [HELD], EVALUATING, G05, [authority, case, review, intent], payments.status.v1, 202, R]
  - [review_deny, [HELD], DENIED, G08, [authority, case, review, intent, authorization], payments.status.v1, 200, R]
  - [evaluate_allow, [EVALUATING], ALLOW_READY, G03, [authority, intent], risk.decision.v1, 200, R]
  - [evaluate_warn, [EVALUATING], WARN_PENDING, G03, [authority, intent], risk.decision.v1, 200, R]
  - [evaluate_step_up, [EVALUATING], STEP_UP_PENDING, G03, [authority, intent], risk.decision.v1, 200, R]
  - [evaluate_hold, [EVALUATING], HELD, G03, [authority, case, review, intent], risk.decision.v1, 200, R]
  - [evaluate_deny, [EVALUATING], DENIED, G03, [authority, intent], risk.decision.v1, 200, R]
  - [evaluate_retry, [EVALUATING], RETRY_REQUIRED, G19, [authority, intent], risk.decision.v1, 200, R]
  - [record_step_up_or_warn_ack, [WARN_PENDING, STEP_UP_PENDING], '=', G03, [authority, intent, authorization], payments.status.v1, 200, R]
  - [bind_evidence, [CREATED, EVALUATING, RETRY_REQUIRED, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING, HELD], '=', G10, [authority, case, review, intent], evidence.binding.changed.v1, 200, R]
  - [revoke_evidence, [CREATED, EVALUATING, RETRY_REQUIRED, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING, HELD], '=', G11, [authority, case, review, intent], evidence.binding.changed.v1, 200, R]
  - [confirm_and_post, [ALLOW_READY, WARN_PENDING, STEP_UP_PENDING], POSTED, G04, [authority, case, review, intent, accounts, authorization], payments.posted.v1, 200, R]
  - [invalidate_decision, [EVALUATING, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING], RETRY_REQUIRED, G19, [authority, review, intent, authorization], payments.status.v1, 200, R]
  - [funds_changed_after_review, [ALLOW_READY, WARN_PENDING, STEP_UP_PENDING], RETRY_REQUIRED, G19, [authority, case, review, intent, accounts, authorization], payments.status.v1, 422, R]
  - [cancel, [CREATED, EVALUATING, RETRY_REQUIRED, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING, HELD], CANCELLED, G06, [authority, case, review, intent, authorization], payments.status.v1, 200, R]
  - [expire, [CREATED, EVALUATING, RETRY_REQUIRED, ALLOW_READY, WARN_PENDING, STEP_UP_PENDING, HELD], EXPIRED, G07, [authority, case, review, intent, authorization], payments.status.v1, 200, R]
case:
  - [open, ['-'], OPEN, G08, [case], cases.status.v1, 201, R]
  - [assign, [OPEN, REOPENED, ASSIGNED, INVESTIGATING], ASSIGNED, G08, [case], cases.status.v1, 200, R]
  - [begin, [ASSIGNED], INVESTIGATING, G08, [case], cases.status.v1, 200, R]
  - [submit_review, [INVESTIGATING], REVIEW_PENDING, G08, [case, review], cases.status.v1, 200, R]
  - [request_more, [REVIEW_PENDING], INVESTIGATING, G08, [case, review], cases.status.v1, 200, R]
  - [resolve, [REVIEW_PENDING], RESOLVED, G08, [case, review], cases.status.v1, 200, R]
  - [dismiss, [REVIEW_PENDING], DISMISSED, G08, [case, review], cases.status.v1, 200, R]
  - [inconclusive, [REVIEW_PENDING], INCONCLUSIVE, G08, [case, review], cases.status.v1, 200, R]
  - [reopen, [RESOLVED, DISMISSED, INCONCLUSIVE], REOPENED, G09, [case], cases.status.v1, 200, R]
  - [revise_members_or_evidence, [OPEN, ASSIGNED, INVESTIGATING, REOPENED], '=', G08, [case, review, intent], cases.status.v1, 200, R]
evidence:
  - [initiate, ['-'], INITIATED, G10, [evidence], evidence.status.v1, 201, R]
  - [complete_upload, [INITIATED], UPLOADED, G10, [evidence], evidence.submitted.v1, 202, R]
  - [quarantine, [UPLOADED], QUARANTINED, G10, [evidence], evidence.status.v1, 200, R]
  - [scan_clean, [QUARANTINED], PROCESSING, G10, [evidence], evidence.status.v1, 202, R]
  - [reject, [UPLOADED, QUARANTINED, PROCESSING], REJECTED, G10, [evidence], evidence.status.v1, 200, R]
  - [ready, [PROCESSING], READY, G10, [evidence], evidence.ready.v1, 200, R]
  - [fail, [UPLOADED, QUARANTINED, PROCESSING], FAILED, G10, [evidence], evidence.status.v1, 200, R]
  - [retry, [FAILED], QUARANTINED, G10, [evidence], evidence.status.v1, 202, R]
  - [delete_or_expire, [INITIATED, UPLOADED, QUARANTINED, PROCESSING, READY, REJECTED, FAILED], DELETED, G11, [authority, evidence], evidence.status.v1, 202, R]
report:
  - [submit, ['-'], RECEIVED, G12, [report], reports.status.v1, 201, R]
  - [triage, [RECEIVED], TRIAGED, G12, [report], reports.status.v1, 200, R]
  - [verify, [TRIAGED], VERIFIED, G12, [authority, report], reports.status.v1, 200, R]
  - [reject, [TRIAGED], REJECTED, G12, [report], reports.status.v1, 200, R]
  - [inconclusive, [TRIAGED], INCONCLUSIVE, G12, [report], reports.status.v1, 200, R]
  - [revoke, [RECEIVED, TRIAGED, VERIFIED, REJECTED, INCONCLUSIVE], REVOKED, G12, [authority, report], reports.status.v1, 200, R]
model:
  - [train, ['-'], TRAINED, G13, [registry], models.status.v1, 201, R]
  - [evaluate, [TRAINED], EVALUATED, G13, [registry], models.status.v1, 200, R]
  - [register, [EVALUATED], REGISTERED, G13, [registry], models.status.v1, 201, R]
  - [shadow, [REGISTERED], SHADOW, G13, [registry], models.status.v1, 200, R]
  - [approve, [SHADOW], APPROVED, G13, [registry], models.status.v1, 200, R]
  - [canary, [APPROVED], CANARY, G13, [registry], models.status.v1, 200, R]
  - [activate, [CANARY], ACTIVE, G13, [authority, registry], models.activated.v1, 200, R]
  - [retire, [REGISTERED, SHADOW, APPROVED, CANARY, ACTIVE], RETIRED, G13, [authority, registry], models.status.v1, 200, R]
  - [rollback, [ACTIVE, CANARY], ROLLED_BACK, G13, [authority, registry], models.activated.v1, 200, R]
correction:
  - [detect, ['-'], DETECTED, G14, [correction], corrections.status.v1, 201, R]
  - [quarantine, [DETECTED], QUARANTINED, G14, [authority, correction], corrections.status.v1, 200, R]
  - [analyze, [QUARANTINED], IMPACT_ANALYSIS, G14, [correction], corrections.status.v1, 202, R]
  - [apply, [IMPACT_ANALYSIS], CORRECTED, G14, [authority, correction], corrections.status.v1, 200, R]
  - [propagate, [CORRECTED], PROPAGATING, G14, [correction], corrections.status.v1, 202, R]
  - [validate, [PROPAGATING], VALIDATED, G14, [correction], corrections.status.v1, 200, R]
  - [close, [VALIDATED], CLOSED, G14, [correction], corrections.status.v1, 200, R]
  - [escalate, [DETECTED, QUARANTINED, IMPACT_ANALYSIS, CORRECTED, PROPAGATING, VALIDATED], UNRESOLVED, G14, [authority, correction], corrections.status.v1, 200, R]
  - [resume, [UNRESOLVED], IMPACT_ANALYSIS, G14, [authority, correction], corrections.status.v1, 202, R]
reconciliation:
  - [open, ['-'], OPEN, G15, [exception], reconciliation.exception.v1, 201, R]
  - [investigate, [OPEN, UNRESOLVED], INVESTIGATING, G15, [exception], reconciliation.status.v1, 200, R]
  - [propose, [INVESTIGATING], RESOLUTION_PROPOSED, G15, [exception], reconciliation.status.v1, 200, R]
  - [approve, [RESOLUTION_PROPOSED], APPROVED, G15, [exception], reconciliation.status.v1, 200, R]
  - [validate_reconciled, [APPROVED], RECONCILED, G15, [exception], reconciliation.status.v1, 200, R]
  - [escalate, [OPEN, INVESTIGATING, RESOLUTION_PROPOSED, APPROVED], UNRESOLVED, G15, [exception], reconciliation.status.v1, 200, R]
evidence_request:
  - [request, ['-'], OPEN, G16, [case, request], evidence.requests.status.v1, 201, R]
  - [fulfill, [OPEN], FULFILLED, G16, [request], evidence.requests.status.v1, 200, R]
  - [decline, [OPEN], DECLINED, G16, [request], evidence.requests.status.v1, 200, R]
  - [expire, [OPEN], EXPIRED, G16, [request], evidence.requests.status.v1, 200, R]
  - [cancel, [OPEN], CANCELLED, G16, [request], evidence.requests.status.v1, 200, R]
incident:
  - [submit, ['-'], RECEIVED, G18, [incident], incidents.status.v1, 201, R]
  - [triage, [RECEIVED], TRIAGED, G18, [incident], incidents.status.v1, 200, R]
  - [investigate, [TRIAGED, ACTION_REQUIRED], INVESTIGATING, G18, [incident], incidents.status.v1, 200, R]
  - [request_action, [INVESTIGATING], ACTION_REQUIRED, G18, [incident], incidents.status.v1, 200, R]
  - [record_outcome, [INVESTIGATING, ACTION_REQUIRED], OUTCOME_READY, G18, [incident], incidents.status.v1, 200, R]
  - [close, [OUTCOME_READY], CLOSED, G18, [incident], incidents.status.v1, 200, R]
  - [reopen, [CLOSED], INVESTIGATING, G18, [incident], incidents.status.v1, 200, R]
appeal:
  - [submit, ['-'], SUBMITTED, G18, [appeal], appeals.status.v1, 201, R]
  - [assign, [SUBMITTED], ASSIGNED, G18, [appeal], appeals.status.v1, 200, R]
  - [review, [ASSIGNED], UNDER_REVIEW, G18, [appeal], appeals.status.v1, 200, R]
  - [uphold, [UNDER_REVIEW], UPHELD, G18, [appeal], appeals.status.v1, 200, R]
  - [overturn, [UNDER_REVIEW], OVERTURNED, G18, [appeal], appeals.status.v1, 200, R]
  - [inconclusive, [UNDER_REVIEW], INCONCLUSIVE, G18, [appeal], appeals.status.v1, 200, R]
  - [notify, [UPHELD, OVERTURNED, INCONCLUSIVE], NOTIFIED, G18, [appeal], appeals.status.v1, 200, R]
investigation_run:
  - [enqueue, ['-'], QUEUED, G17, [case, run], investigations.status.v1, 202, R]
  - [snapshot, [QUEUED], SNAPSHOT_READY, G17, [case, run], investigations.status.v1, 200, R]
  - [plan, [SNAPSHOT_READY], PLANNED, G17, [run], investigations.status.v1, 200, R]
  - [start, [PLANNED], RUNNING, G17, [run], investigations.status.v1, 200, R]
  - [verify, [RUNNING], VERIFYING, G17, [case, run], investigations.status.v1, 200, R]
  - [complete, [VERIFYING], COMPLETED, G17, [case, run], investigations.status.v1, 200, R]
  - [publish_partial, [VERIFYING], PARTIAL, G17, [case, run], investigations.status.v1, 200, R]
  - [abstain, [SNAPSHOT_READY, PLANNED, RUNNING, VERIFYING], ABSTAINED, G17, [run], investigations.status.v1, 200, R]
  - [fail, [QUEUED, SNAPSHOT_READY, PLANNED, RUNNING, VERIFYING], FAILED, G17, [run], investigations.status.v1, 200, R]
  - [cancel, [QUEUED, SNAPSHOT_READY, PLANNED, RUNNING, VERIFYING], CANCELLED, G17, [run], investigations.status.v1, 200, R]
  - [timeout, [QUEUED, SNAPSHOT_READY, PLANNED, RUNNING, VERIFYING], TIMED_OUT, G17, [run], investigations.status.v1, 200, R]
  - [stale, [QUEUED, SNAPSHOT_READY, PLANNED, RUNNING, VERIFYING], STALE, G17, [authority, case, run], investigations.status.v1, 200, R]
review_request:
  - [open, ['-'], OPEN, G08, [case, review, intent], reviews.status.v1, 201, R]
  - [propose, [OPEN], PROPOSED, G08, [case, review, intent], reviews.status.v1, 200, R]
  - [approve, [PROPOSED], APPROVED, G08, [authority, case, review, intent], reviews.status.v1, 200, R]
  - [reject_proposal, [PROPOSED], REJECTED, G08, [case, review, intent], reviews.status.v1, 200, R]
  - [consume, [APPROVED], CONSUMED, G04, [authority, case, review, intent, authorization], reviews.status.v1, 200, R]
  - [revoke, [APPROVED], REVOKED, G14, [authority, case, review, intent], reviews.status.v1, 200, R]
  - [expire, [OPEN, PROPOSED, APPROVED], EXPIRED, G07, [case, review, intent], reviews.status.v1, 200, R]
  - [cancel, [OPEN, PROPOSED, APPROVED], CANCELLED, G06, [case, review, intent], reviews.status.v1, 200, R]
review_grant:
  - [issue, ['-'], ISSUED, G05, [authority, case, review, intent], reviews.status.v1, 201, R]
  - [consume, [ISSUED], CONSUMED, G04, [authority, case, review, intent, authorization], reviews.status.v1, 200, R]
  - [revoke, [ISSUED], REVOKED, G14, [authority, case, review, intent], reviews.status.v1, 200, R]
  - [expire, [ISSUED], EXPIRED, G07, [case, review, intent], reviews.status.v1, 200, R]
policy:
  - [draft, ['-'], DRAFT, G13, [registry], policies.status.v1, 201, R]
  - [evaluate, [DRAFT], EVALUATED, G13, [registry], policies.status.v1, 200, R]
  - [shadow, [EVALUATED], SHADOW, G13, [registry], policies.status.v1, 200, R]
  - [approve, [SHADOW], APPROVED, G13, [registry], policies.status.v1, 200, R]
  - [activate, [APPROVED], ACTIVE, G13, [authority, registry], policies.status.v1, 200, R]
  - [retire, [APPROVED, ACTIVE], RETIRED, G13, [authority, registry], policies.status.v1, 200, R]
  - [rollback, [ACTIVE], ROLLED_BACK, G13, [authority, registry], policies.status.v1, 200, R]
agent_registry:
  - [draft, ['-'], DRAFT, G13, [registry], agents.status.v1, 201, R]
  - [evaluate, [DRAFT], EVALUATED, G13, [registry], agents.status.v1, 200, R]
  - [shadow, [EVALUATED], SHADOW, G13, [registry], agents.status.v1, 200, R]
  - [approve, [SHADOW], APPROVED, G13, [registry], agents.status.v1, 200, R]
  - [activate, [APPROVED], ACTIVE, G13, [authority, registry], agents.status.v1, 200, R]
  - [retire, [APPROVED, ACTIVE], RETIRED, G13, [authority, registry], agents.status.v1, 200, R]
  - [rollback, [ACTIVE], ROLLED_BACK, G13, [authority, registry], agents.status.v1, 200, R]
evidence_binding:
  - [create, ['-'], UNLINKED, G10, [authority, intent, evidence], evidence.binding.changed.v1, 201, R]
  - [candidate, [UNLINKED, UNAVAILABLE], CANDIDATE, G10, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [match_context, [CANDIDATE], MATCHED_CONTEXT, G10, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [verify, [MATCHED_CONTEXT], VERIFIED_BINDING, G10, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [mismatch, [CANDIDATE, MATCHED_CONTEXT], MISMATCH, G10, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [conflict, [CANDIDATE, MATCHED_CONTEXT, VERIFIED_BINDING], CONFLICTING, G14, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [unavailable, [UNLINKED, CANDIDATE, MATCHED_CONTEXT], UNAVAILABLE, G19, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [revoke, [UNLINKED, CANDIDATE, MATCHED_CONTEXT, VERIFIED_BINDING, MISMATCH, CONFLICTING, UNAVAILABLE], REVOKED, G11, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
  - [expire, [UNLINKED, CANDIDATE, MATCHED_CONTEXT, VERIFIED_BINDING, MISMATCH, CONFLICTING, UNAVAILABLE], EXPIRED, G07, [authority, intent, evidence], evidence.binding.changed.v1, 200, R]
notification:
  - [enqueue, ['-'], PENDING, G20, [notification], notifications.requested.v1, 202, R]
  - [deliver, [PENDING], DELIVERED, G20, [notification], notifications.status.v1, 200, R]
  - [fail, [PENDING], FAILED, G20, [notification], notifications.status.v1, 200, R]
  - [retry, [FAILED], PENDING, G20, [notification], notifications.status.v1, 202, R]
  - [ack, [PENDING, DELIVERED, FAILED], '=', G20, [notification], notifications.status.v1, 200, R]
scam_check:
  - [submit, ['-'], QUEUED, G10, [job], scamchecks.status.v1, 202, R]
  - [start, [QUEUED], PROCESSING, G10, [job], scamchecks.status.v1, 200, R]
  - [ready, [PROCESSING], READY, G10, [job], scamchecks.status.v1, 200, R]
  - [fail, [QUEUED, PROCESSING], FAILED, G10, [job], scamchecks.status.v1, 200, R]
  - [cancel, [QUEUED, PROCESSING], CANCELLED, G20, [job], scamchecks.status.v1, 200, R]
  - [expire, [QUEUED, PROCESSING, READY], EXPIRED, G07, [job], scamchecks.status.v1, 200, R]
deletion_request:
  - [receive, ['-'], RECEIVED, G11, [authority, deletion], deletion.status.v1, 202, R]
  - [revoke_access, [RECEIVED], ACCESS_REVOKED, G11, [authority, deletion], deletion.status.v1, 200, R]
  - [enumerate, [ACCESS_REVOKED], ENUMERATING, G11, [deletion], deletion.status.v1, 202, R]
  - [purge, [ENUMERATING], PURGING, G11, [deletion], deletion.status.v1, 202, R]
  - [verify, [PURGING], VERIFYING, G11, [deletion], deletion.status.v1, 200, R]
  - [online_complete, [VERIFYING], COMPLETED_ONLINE, G11, [deletion], deletion.status.v1, 200, R]
  - [complete, [COMPLETED_ONLINE], COMPLETED, G11, [deletion], deletion.status.v1, 200, R]
  - [partial, [ACCESS_REVOKED, ENUMERATING, PURGING, VERIFYING, COMPLETED_ONLINE], PARTIAL, G11, [deletion], deletion.status.v1, 200, R]
  - [block, [RECEIVED, ACCESS_REVOKED, ENUMERATING, PURGING, VERIFYING, COMPLETED_ONLINE], BLOCKED, G11, [deletion], deletion.status.v1, 200, R]
  - [resume, [PARTIAL, BLOCKED], ENUMERATING, G11, [authority, deletion], deletion.status.v1, 202, R]
```

**Transition details and exceptions:** `bind_evidence` uses G10 for new authorized bind and `revoke_evidence` uses G11 for revocation/deletion; increments intent_version and invalidates prior decision/grant; ready/evaluating states immediately transition via `invalidate_decision` in the same transaction; HELD stays HELD, stale review scope is invalidated, original hold deadline retained, fresh proposal required. For consent revocation, denial of access never waits for full physical purge. Warning acknowledgement/step-up uses applicable control completion predicates (not just schema acceptance); if new data requires review, re-evaluate. `review_deny` requires exact held intent, independently approved scoped denial, live authority and deadline; creates the deterministic reviewed DENY DecisionEnvelope and closes the related per-intent review, never blanket denial; emits risk.decision.v1 in addition to status. `confirm_and_post` checks G04 and never commits a standalone AUTHORIZED state; on insufficient funds after review use `funds_changed_after_review` (G19) then RETRY_REQUIRED or G07/EXPIRED, with RFC 9457 problem 422 persisted atomically with that safe invalidation. No other failure may commit a payment effect. `evaluate_retry` uses G19 plus structural DEC-INV-01 checks and live evaluation lease/revision; may return a persisted 200 result with null action; if DB unavailable or no request result persisted, respond 503 and authoritative GET/retry. `create` may return 201 with final evaluated state when sync evaluation completes, or 201 CREATED/202 accepted evaluation per adapter contract; same operation must never create two intents. Case open/assign system-created alerts use service scope under G08, human terminal assessment requires reviewer; terminal member updates require reopen. Evidence DELETED is a logical inaccessible tombstone, not proof of physical purge. G17 terminal cancel/fail/timeout/stale branches require relevant cancellation/error/expiry/revocation predicate rather than a healthy snapshot; no partial content after revoked scope. Partial brief goes through VERIFYING before publication. A completed run remains immutable; separate invalidation marker makes prior brief STALE for current reads. Model rollback atomically changes active pointer to compatible prior approved artifact via a new activation revision; never mutate prior historical decision; emit both status and activation pointer changes as needed. `G13` applies stage-appropriate prerequisites, not activation approval for initial training. Compensation is new posting/intent; no state reversal of original transfer.

**Substate guard details:** approval of release and issuance of grant must occur atomically with review request revision and reevaluation command; APPROVED review outcome is immutable in history even if grant revoked/expired; `reject_proposal` is not fraud DENY, follow §12.3 policy and retain hold deadline. A fresh proposal opens a new request revision, never reuses old grant. G07 uses the applicable resource deadline; G06 on review cancellation requires authorized cancellation/expiry of underlying intent or explicit supersession, and invalidates unused grant. G10 binding verification additionally requires authoritative source+consent+exact intent hash/owner epoch (§13.1), not a successful scan alone; G14/G11/G07 changes affecting verified binding bump authority epoch before future use; MISMATCH/CONFLICTING/REVOKED/EXPIRED cannot be reverified in-place, create new revision. Registry stage is distinct from active pointer; rollback rules above also apply to policy and agent. G20 notification acknowledgement is separate timestamp, not delivery truth; retries are capped, delivery provider idempotency or documented at-least-once delivery without payment effects. G11 deletion receive and access revoke are one atomic authority transaction (if legitimate retention exception, document blocked access/purge scope); COMPLETED requires online verification and backup expiry proof, resume only after access fenced. For incident reopen require authorized new evidence with new revision. Scam Check result labels remain distinct from job state; expired evidence cannot be retrieved as current. Other mutable subresources (risk tags, identity links, interventions, integration clients, experiment/ingestion jobs, membership and consents) must have command/guard/lock/event/error/replay mappings derived from their normative sections at Gate A; no undocumented transition accepted. Gate A validates the complete executable registry against every actual mutation endpoint and worker command.

**Acceptance:** CI verifies schema shape/guard IDs and generates state/command Cartesian-product tests (positive and negative), random model-based sequences, stale version, deadline edges, competing requests and actor permissions. Test cancel-vs-confirm, expire-vs-confirm, review-vs-cancel, re-evaluation-vs-revoke, stale worker publication and replay-after-commit. Test no financial terminal reopen, single posting/outbox per operation, case reopening without payment reopening. Store failing seeds/counterexample traces. Property model may be Python Hypothesis or Java jqwik; choose by module, not new runtime dependency. Actual suite results remain pending.

## A2. Data model and event contracts

### A2.1 Relational schema (logical, migrations required)

The logical tables below plus §12.7, §5.4 and A7.2b form the required logical schema. Gate A produces executable migrations and validates schema parity; no duplicate authorities. All tenant-scoped tables include `tenant_id`, `created_at`, `updated_at` where appropriate; keys/FKs use tenant scope. IDs UUIDv7 or equivalent. PII isolated and encrypted; search keys tenant-scoped HMAC, not unsalted hashes. Unique constraints and row-level security/service ACL enforced server-side.

| Table | Key fields / invariants |
|---|---|
| tenants | id, slug UNIQUE, status, config_version |
| users | id, tenant_id, external_subject, status; UNIQUE(tenant_id, external_subject) |
| role_grants | user_id, tenant_id, role, scope, granted_at, revoked_at |
| accounts | id, owner_id, pseudonymous_ref, currency, account_type, normal_side, ledger_seq, version, status; no balance column; ledger_seq advances only with committed postings |
| account_balance_snapshots | account_id, currency, materialized_balance_minor, as_of_posting_seq, reconciliation_status, reconciled_at; transactional derived state, one row/account/currency; §12.6 |
| recipients | id, owner_id, destination_ref, display_alias, verified_at; owner scoped |
| transfer_intents | id, payer_account_id, recipient_ref, amount_minor, currency, intent_hash, intent_version, evidence_revision, state, state_version, current_decision_id nullable, expires_at, hold_deadline nullable, client_reference, principal_id; amount > 0; UNIQUE(tenant_id,principal_id,client_reference); immutable financial fields |
| ledger_postings | id, transfer_id UNIQUE per tenant for payment/compensation, posting_type, reversal_of nullable, posted_at; opening/funding operations use distinct scoped immutable operation reference; balanced and append-only |
| ledger_entries | id, posting_id, account_id, account_posting_seq, direction, amount_minor, currency; positive amount, sum debit = sum credit per posting/currency; unique account-sequence ownership via account_ledger_changes |
| account_ledger_changes | account_id, posting_id, account_posting_seq, net_delta_minor, currency; UNIQUE(tenant_id,account_id,account_posting_seq), UNIQUE(tenant_id,account_id,posting_id); one per affected account, same posting transaction |
| idempotency_keys | principal_id, operation_scope, key_digest, request_hash, state, response_status nullable, response_ref nullable, client_reference nullable, created_at, replay_until, completed_at, lease_until, fence_token; UNIQUE(tenant_id,principal_id,operation_scope,key_digest); financial tombstones retained for sandbox lifetime (A3.3); no raw sensitive response |
| risk_decisions | id=decision_id, intent_id, intent_version, intent_hash, schema_version, action nullable, operational_status NOT NULL, feature_snapshot_id nullable, model_version nullable, policy_version nullable (non-actionable only), evaluated_at, expires_at nullable, supersedes nullable, decision_envelope_hash, immutable envelope JSONB incl assessment/required_controls/review_scope/authority_epochs/reason refs/next actions; typed columns validated against envelope; CHECK status/action matrix §12.2a, scoped FK, unique successor per decision |
| payment_authorizations | id, intent_id/version/hash, decision_id/envelope_hash, control_completion_refs, authority_epoch_hash, review_grant_id nullable, nonce_hash UNIQUE per tenant, expires_at, consumed_at nullable, invalidated_at nullable; lock/consume only in Core, one valid authorization per exact decision |
| feature_snapshots | id, schema_version, as_of, values JSONB/immutable artifact ref, availability timestamps, missing flags, hash |
| decision_reasons | id=reason_instance_id, decision_id, reason_code, evidence_ref nullable, source, source_revision, field_authority, visibility, contribution nullable, epistemic_status; immutable, scoped FK |
| interventions | id, decision_id, action, state, nonce_hash, due_at, completed_at, outcome, actor |
| evidence_items | id, owner_id, consent_id, media_type, object_key, sha256, scan_state, retention_until, state |
| evidence_results | id, evidence_id, revision, sanitized_text_ref, extracted_entities, classifier_version, confidence, spans, availability_at |
| intent_evidence | intent_id, evidence_id, linked_by, linked_at, revision; association projection only, rebuilt from authoritative evidence_bindings; no separate writable binding truth |
| consents | id, principal_id, purpose, policy_version, granted_at, withdrawn_at |
| reports | id, reporter_id, transaction_id nullable, recipient_ref nullable, report_type, status, version, dedup_key; case membership only via case_reports junction |
| risk_tags | id, entity_ref, source_type, source_ref, status, confidence, scope, issued_at, expires_at, revoked_at, reviewer_id |
| cases | id, correlation_key, priority, status, assignee, version, SLA_due_at; case_intents/case_reports junctions sole association authority, independent per-intent resolution |
| case_evidence | case_id, evidence_ref, source_type, source_version, added_by, visibility |
| case_actions | id, case_id, action, reason, actor, reviewer, requested_at, approved_at, revision |
| investigation_runs | id, case_id, case_revision, cutoff, route, topology_version, model/prompt/tool versions, status, budget_ref, tool_log_ref, structured_output_ref, verifier_status, created_at |
| labels | id, entity_type, entity_id, taxonomy, label, source, confidence, event_time, known_at, maturity_at, reviewer, supersedes |
| model_versions | id, task, version, artifact_uri, sha256, dataset_version, metrics_ref, stage, approved_by |
| policy_versions | id, version, rules_json, hash, activation_at, state, approved_by |
| threat_feeds | id, provider, terms_ref, sync_at, expiry, status, scope |
| audit_log | id, actor_ref, action, resource_ref, before_hash nullable, after_hash nullable, trace_id, at, retention_class; append-only for app roles, restricted retention service may purge eligible entries with audited tombstone. Not cryptographically tamper-evident; no optional hash-chain claim. |
| outbox | id/event_id, tenant_id, producer_source, aggregate_type, aggregate_id, aggregate_version, event_type, schema_version, partition_key, causation_id nullable, correlation_id, payload, occurred_at, available_at, created_at, published_at; immutable event data, relay metadata separate; A2.3 |
| processed_events | consumer_name, event_source, event_id, replay_namespace, processed_at; UNIQUE(tenant_id,consumer_name,event_source,event_id,replay_namespace); business dedup remains independent of replay |

Indexes: (tenant_id, payer_account_id, created_at DESC), (tenant_id, state, expires_at), cases(tenant_id,status,priority,SLA_due_at), risk_decisions(tenant_id,intent_id,evaluated_at DESC), risk_tags(tenant_id,entity_ref,status,expires_at), labels(tenant_id,entity_id,known_at), outbox(published_at,created_at). Partition high-volume event/snapshot tables by time only after profiling. RLS tests must cover connection pooling tenant-context reset.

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

Edges: `OWNS`, `USES_DEVICE`, `INITIATED`, `SENT_TO`, `PAID_MERCHANT`, `REFERENCES`, `REPORTED`, `HAS_TAG`. Each has source_event_id, occurred_at, available_at, valid_from/valid_to, version. Edges from user-provided extraction are **unverified candidates**, not identity equivalence; authoritative exact identity resolution or separately approved verified mapping required (§13). Human review cannot assert identity without evidence. Use constrained 1–2 hop analyst query with caps, auth filtering and as-of semantics. Shared-device relationships or proximity alone do not establish guilt. Cross-tenant prototype only in isolated synthetic Lab namespace using synthetic network IDs/coarse aggregate fixtures under separate authorization; runtime tenant stores and agent queries never traverse cross-tenant nodes/edges. TENANCY-INV-01 (A7.1a) governs all nodes, edges and indexes.

### A2.3 Kafka topic plan

| Topic | Key | Consumers |
|---|---|---|
| `payments.intent.v1` | payer_account_id | history, audit, simulator metrics |
| `payments.posted.v1` | tenant_id + transfer_id (or posting operation ID for non-transfer postings) | transfer-level lifecycle, graph projection, ledger analytics |
| `account.ledger.changed.v1` | tenant_id + account_id | per-account rolling features, balance/ledger read-model projection; one event per affected account and posting, account_posting_seq |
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

Add topics in §14.2 and the state-transition registry A1.5a (`evidence.status.v1`, `models.status.v1`, `corrections.status.v1`, `reconciliation.status.v1`, `evidence.requests.status.v1`, `agents.status.v1`, `policies.status.v1`, `scamchecks.status.v1`, `notifications.status.v1`, `deletion.status.v1`); state events emitted once per committed revision. Canonical event envelope and compatibility rules in A2.4. All Kafka partition keys are unambiguously tenant-prefixed; table keys not already composite use `(tenant_id, listed key)`. JSON Schema initial. Partition ordering is only per key, no global order or implied receiver order from payment event. Receiver/account features use `account.ledger.changed.v1`; each account event has unique sequence allocated in locked ledger transaction, consumers apply contiguous sequence only, dedup repeats, park gaps and backfill from Core/outbox; no use of stale/incomplete required features. Outbox relay preserves per-aggregate version publication where feasible; consumer gap detection is mandatory even during relay retries. `payments.intent.v1` carries attempted payer history, not ledger debit/credit; never double count posted and account events. Event-time windows and availability cutoffs remain separate; late data affects future decisions/offline backfill, not retroactive authorization. Replay under separate namespace, no payment side effects. DLQ retains redacted refs, owner and error type.

```json
{
  "event_id": "evt_demo_001",
  "schema_version": 1,
  "producer_source": "/sentinel/core",
  "event_type": "payments.posted.v1",
  "tenant_id": "tenant_sandbox",
  "aggregate_id": "tx_demo_001",
  "aggregate_version": 4,
  "occurred_at": "2026-12-01T08:00:00Z",
  "available_at": "2026-12-01T08:00:00.150Z",
  "trace_id": "trace_demo_001",
  "correlation_id": "corr_demo_001",
  "causation_id": "cmd_demo_001",
  "payload": {
    "payer_ref": "acct_demo_a",
    "recipient_ref": "acct_demo_b",
    "amount_minor": 250000,
    "currency": "VND",
    "posting_id": "post_demo_001"
  }
}
```

### A2.4 Event governance — EVT-INV-01

Keep Sentinel native JSON envelope (A2.3) as canonical persisted/wire representation; adapter to CloudEvents 1.0 JSON/Kafka conventions [R60] is explicit, not claim of native CloudEvents conformance. Map `event_id -> id`, `producer_source -> source` (stable URI-reference), `event_type -> type`, constant `specversion=1.0`, `occurred_at -> time`, `aggregate_id -> subject`, `payload -> data`, `datacontenttype=application/json`, `schema_version` -> `dataschema` (versioned schema URI). Native `tenant_id`, `aggregate_version`, `available_at`, `trace_id`, `causation_id`, `correlation_id` map to valid lowercase alphanumeric extension names `tenantid`, `aggregateversion`, `availableat`, `traceid`, `causationid`, `correlationid`; preserve exact temporal semantics. Source+event_id identifies occurrence; duplicate redelivery keeps ID, source, payload, version and occurrence/availability times unchanged. Relay retry metadata and replay namespace are transport/consumer context, not mutation of event truth. No raw PII/evidence/secret, only scoped opaque refs and approved fields; producer/consumer must verify tenant and source ACL.

- `payments.posted.v1`: partition by tenant+transfer/posting operation; aggregate_id is transfer/operation ID, aggregate_version is corresponding committed state version; payload includes posting reference, currency/amount, payer/recipient refs, not authorization secret. `account.ledger.changed.v1`: partition by tenant+account, aggregate_id=account_id, aggregate_version=account_posting_seq, payload `{posting_id, account_id, account_posting_seq, net_delta_minor, currency}`; unique per affected account per posting. Produced from same ledger transaction. Reversal emits new posting and account events; never alters original. State-change event per transition plus required side-effect events (e.g. HOLD case/review, posting account changes) in same transaction. Consumer handles version gaps: account ledger streams must be contiguous; other topic families use documented per-topic projection revision or fetch canonical snapshot, not assume every aggregate revision appears on every topic.
- JSON Schema 2020-12, schema registry in repo with **BACKWARD_TRANSITIVE + forward-safe additive** rules within `.v1`: add optional fields with documented default/absence, consumers ignore unknown optional fields; no rename/removal/required addition, enum semantic change, unit/time/key meaning changes or new required enum value. Test old/new producer–consumer fixtures in both directions, including all retained historical schema versions. If incompatible, publish `.v2` with explicit mapping/adapter, versioned topics, dual-read/dual-publish window (separate version event identities plus shared business occurrence ID to dedup cross-version), migration ADR, cutoff and removal only after consumer acknowledgement and replay validation. Schema version increases for compatible schema revision without changing event type major. OpenAPI 3.1.x kept, no upgrade without tooling/feature ADR.
- Replay namespace is read-only to live business state; separate topic/group/storage keys, replay service identity cannot post/approve or issue live notifications. DLQ re-drive live permitted only scoped owner approval using original event identity and idempotency. Dedup record persists for supported stream replay horizon (sandbox lifetime for financial effects) or projection rebuild namespace; sequence gaps, unknown versions and malformed scope go to quarantine, not silent skip. Test relay crash after broker ack, out-of-order and duplicate account changes, old-consumer compatibility, `.v2` rollout and replay without financial side effects.

**Gate A artifacts:** `contracts/events/envelope.schema.json`, event-specific schemas incl status/action nullability; producer/consumer compatibility matrix, partition/ordering manifest and golden fixtures. Standard mapping is a pattern reference, not an imported ledger implementation.

## A3. API contract

Base path `/api/v1`. Add scale-investigation endpoints from §5.4 and §12.7; API paths are not UI routes. Auth: OIDC access token for user/analyst; client credentials + scoped key/mTLS optional for B2B; signed internal service identity. `X-Request-ID`, traceparent; `Idempotency-Key` required for all mutating APIs (POST/PUT/PATCH/DELETE), including asynchronous commands and evidence upload initiation. Internal commands use deterministic operation IDs under the same semantics; signed binary upload capability is not a domain command. Tenant derived from authenticated principal. Use cursor pagination and `If-Match` strong ETag for existing-resource mutations (or `expected_version` for internal/bulk command adapters, never conflicting values); require 428 if missing, 412 if stale. OpenAPI 3.1.x contract generated and committed; all errors per A3.2, replay per A3.3.

| Method | Endpoint | Scope / result |
|---|---|---|
| GET | /me | current user/profile and scopes |
| GET | /wallet/accounts | own sandbox accounts |
| GET | /wallet/transactions | own history, cursor |
| POST | /transfers | create/evaluate intent; no funds movement |
| GET | /transfers/{id} | state and allowed next actions |
| POST | /transfers/{id}/confirm | confirm exact intent/decision; commit if allowed |
| POST | /transfers/{id}/warning-acknowledgements | WARN_ACK only, scoped to caller, hash, decision, revision, nonce and deadline. Separate confirm required |
| POST | /transfers/{id}/step-up | simulated challenge response, scoped |
| POST | /transfers/{id}/cancel | cancel unposted intent |
| POST | /transfers/{id}/reevaluate | fresh decision, no posting |
| POST | /evidence/uploads | signed upload URL, consent, TTL |
| POST | /evidence/{id}/complete | verify upload, queue analysis |
| GET | /evidence/{id} | owner job status + safe output |
| GET | /deletion-requests/{id} | own deletion receipt, status, eligible completion time and safe exception code only, independent of evidence read permission |
| DELETE | /evidence/{id} | deletion/retention workflow |
| POST | /scam-checks | text/evidence IDs, returns async job |
| GET | /scam-checks/{id} | safe result and advice |
| POST | /reports | create report and receipt |
| GET | /reports/{id} | own report status |
| POST | /appeals | request human review |
| POST | /risk/evaluate | internal SERVICE_IDENTITY only, restricted advisory |
| GET | /risk/decisions/{id} | assigned analyst only, never partner or service |
| GET | /cases | analyst scoped queue |
| GET | /cases/{id} | timeline and case detail |
| POST | /cases/{id}/assign | authorized assignment |
| POST | /cases/{id}/investigations | async bounded investigation; AUTO/DETERMINISTIC/SINGLE/MULTI allowed according to approved routing and role |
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
| POST | /admin/models/{id}/promote | approved digest to CANARY only |
| POST | /lab/scenarios/runs | seeded synthetic run |
| GET | /lab/scenarios/runs/{id} | progress + metrics |
| POST | /lab/benchmarks | evaluate immutable benchmark config |
| GET | /lab/benchmarks/{id} | results and artifact hashes |

### A3.1 Transfer API example (synthetic)

```http
POST /api/v1/transfers
Authorization: Bearer <sandbox_token>
Idempotency-Key: demo-intent-0001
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
  "state_version": 3,
  "intent_version": 1,
  "operational_status": "OK",
  "action": "WARN",
  "user_notice": {
    "title": "Kiem tra lai truoc khi chuyen tien",
    "message_key": "VERIFY_RECIPIENT_INDEPENDENTLY",
    "recommended_next_steps": ["CANCEL", "VERIFY_INDEPENDENTLY"]
  },
  "expires_at": "2026-12-01T08:02:00Z",
  "allowed_actions": ["CONFIRM_WARNING", "CANCEL", "REEVALUATE"]
}
```

Consumer response không chứa model score, threshold, raw graph, SHAP hoặc exact rules. Internal canonical DecisionEnvelope (§12.2a) retains restricted assessment, versions, snapshot and reasons. `POST /confirm` body references persisted decision_id, challenge/ack reference as needed; required `If-Match` and idempotency key; Core decides and enforces. Original successful confirm replay returns same receipt after fresh access check, regardless of later state version. GET is authoritative current state; expired/stale decision returns 409 `REEVALUATION_REQUIRED`; insufficient funds 422; errors A3.2, idempotency A3.3. Do not expose account existence through response differences.

### A3.2 Common HTTP error contract — API-INV-01

Use [RFC 9457 Problem Details][R59-link] (`Content-Type: application/problem+json`) for all non-2xx HTTP application errors. Standard fields `type` (stable URI or `about:blank`), `title`, `status` (matches HTTP), `detail` (safe localized text), `instance` (opaque occurrence URI); Sentinel extensions `error_code` (stable enum), `category` (BUSINESS_VALIDATION/OPERATIONAL_FAILURE/CONCURRENCY_CONFLICT/AUTHORIZATION_FAILURE/QUOTA), `retryable` boolean, `request_id`, `trace_id`, `authoritative_state`/`expected_version` optional only if caller authorized, `retry_after_seconds` optional with matching Retry-After header for 429/503 where known. No raw stack trace, internal thresholds, evidence, token, account enumeration or unsafe instructions. `RISK_ACTION` is a successful evaluated business outcome (2xx), not error category. `DENY`, HOLD, WARN are not transport failures. For a persisted null-action evaluation return its current intent/status (2xx) with safe retry/cancel actions; 503 when evaluation/request could not commit or dependency unavailable with no persisted response. Client refreshes GET before new action if outcome unknown.

| HTTP | error_code (examples) | Client behavior |
|---|---|---|
| 400 | MALFORMED_REQUEST / IDEMPOTENCY_KEY_REQUIRED | Correct request; no retry unchanged |
| 401 / 403 / scoped 404 | AUTHENTICATION_REQUIRED / FORBIDDEN / RESOURCE_NOT_FOUND | Reauthenticate if appropriate; same outward not-found behavior for inaccessible resource |
| 409 | IDEMPOTENCY_CONFLICT / STATE_CONFLICT / REEVALUATION_REQUIRED / OPERATION_IN_PROGRESS / CLIENT_REFERENCE_CONFLICT | Same key for uncertain in-flight command; refresh current state and fresh command key only for genuinely new permitted action |
| 410 | IDEMPOTENCY_REPLAY_EXPIRED / RESOURCE_EXPIRED | Read authoritative resource or request status; never recreate unknown financial operation |
| 412 / 428 | VERSION_CONFLICT / PRECONDITION_REQUIRED | GET and use current ETag/expected version for a new action; unchanged replay still replays original result |
| 422 | INVALID_AMOUNT / INVALID_RECIPIENT / INSUFFICIENT_FUNDS / INSUFFICIENT_FUNDS_AFTER_REVIEW / CONTROL_INCOMPLETE | Explain validation/control required; no fraud accusation; reevaluate if needed |
| 429 | QUOTA_EXCEEDED | Respect retry-after and same command identity |
| 503 | DEPENDENCY_UNAVAILABLE / LEDGER_RECONCILIATION_REQUIRED / OUTCOME_UNKNOWN | Safe bounded retry of identical command, GET status first where available; never resend as new transfer |
| 500 | INTERNAL_ERROR | Masked failure, retry only if classified safe by server; verify status first |

```json
{
  "type": "urn:sentinel:problem:reevaluation-required",
  "title": "Fresh evaluation required",
  "status": 409,
  "detail": "The previous decision is no longer valid. Refresh this transfer before confirming again.",
  "instance": "urn:sentinel:request:req_demo_123",
  "error_code": "REEVALUATION_REQUIRED",
  "category": "CONCURRENCY_CONFLICT",
  "retryable": false,
  "request_id": "req_demo_123",
  "trace_id": "trace_demo_123",
  "authoritative_state": "RETRY_REQUIRED",
  "expected_version": 5
}
```

`retryable` means retry the identical command with same key after specified recovery; reevaluation is a new command, not identical confirm retry. For 409 OPERATION_IN_PROGRESS use retryable=true and status ref/retry hint; other conflict/validation normally false. GET uses current state plus ETag; cache-control no-store for restricted resources. Test Java/Python/gateway problem schema, status agreement, 409 key conflict, 412 version mismatch, timeout/unknown outcome, no raw PII, no state mutation on validation error except explicit safe invalidation/retry transition documented in A1.5a. See `contracts/openapi/problem-details.schema.json` and error-code catalog generated at Gate A.

[R59-link]: https://www.rfc-editor.org/rfc/rfc9457.html

### A3.3 Idempotency, crash recovery and client operation identity — IDEM-INV-01

Scope key by `(tenant_id, authenticated stable principal/client_id, operation_scope, key_digest)`; operation_scope = HTTP method + canonical route template + target resource ID (or create scope). Tenant/principal never from caller body. Require opaque non-empty key (16–128 ASCII chars, high entropy in clients); server canonical request hash includes schema version, normalized body (RFC 8785 JSON), canonical target/query affecting semantics and expected resource version/If-Match, not transport request/trace ID. Reject unknown fields before hash; avoid floating-point for money. Scope-specific digest/HMAC and fingerprint version; no PII/raw secret stored. `client_reference` required for create transfer and host financial outcome/compensation operation (stable client-generated UUID or equivalent opaque unique ID); immutable unique across same tenant+principal for sandbox lifetime. Same reference with same create fingerprint recovers original transfer; different fingerprint -> 409 CLIENT_REFERENCE_CONFLICT. Never allocate a new reference just because client timed out. API docs teach generating once before initial send and persisting it until authoritative terminal state.

| Scenario | Required behavior |
|---|---|
| Missing/malformed key | 400; no side effect |
| New key + operation | Claim row unique, lease/fence token; serialize conflicting writers; write result ref and state atomically with business effect and outbox |
| Same scope/key + same hash, completed | Reauthorize current caller and visibility; replay original committed status/result/receipt (safe redaction if content revoked); no stale If-Match rejection and no extra transition; replay header true. GET for current state. |
| Same key + different hash | 409 IDEMPOTENCY_CONFLICT; no change; compare even when operation is in-progress/expired |
| Same key concurrent | Unique DB claim, one winner; others bounded wait or 409 OPERATION_IN_PROGRESS + retry hint; no duplicate job/posting |
| Crash before effect commit | Atomic rollback; reclaim expired lease with fencing token after checking persisted operation; old worker cannot commit after losing lease |
| Crash after effect commit / response lost | Same key returns persisted original result, same receipt/job ID; posting+outbox+idempotency completion atomic; no new operation |
| Explicit retryable dependency failure before any effect | Record retryable nonterminal status; release/expire lease safely; same key/hash may retry using newer fence; terminal business errors replay original safe result; no double payment |
| Replay window expired | For financial operations keep digest/fingerprint/ref tombstone and client_reference uniqueness for sandbox lifetime until controlled reset; 410 with authorized original resource/receipt ref; never treat old key as new. Other mutation keys retain tombstone for resource lifetime or explicitly configured retry horizon and no unsafe re-creation. |
| Permissions revoked/deletion | Re-check current ACL/consent before any replay; return scoped 404 or redacted result with same operation ID; never replay removed raw content |

Initial sandbox settings (design choices, not bank SLA): response replay window 7 days from completion, advertised maximum client retry horizon 24h, in-progress lease 30s renewed with heartbeat for longer async claims (job acceptance result durable immediately; job processing has separate lease). Financial operation tombstone persists for ledger lifetime, not short TTL. Idempotency nonfinancial tombstone retains only minimum digest/ref until resource retention expiry, bounded by approved retry contract; expired request cannot resurrect deleted evidence/resource. Controlled synthetic reset invalidates old namespace/credentials; no reuse of prior financial namespace. If request arrives after response retention but original financial reference is known, return 410 with authorized receipt/state reference; if unresolved, block and reconcile. Store stable response status+resource revision/ref, not raw personal response blob. For deterministic expired financial replay choose 410 IDEMPOTENCY_REPLAY_EXPIRED with authorized original resource/receipt reference; GET returns current state/receipt if still authorized. Do not revive expired operation. For transfer creation with sync evaluation: create intent/idempotency association atomically first, evaluation runs idempotently under intent revision/fence, result persisted before reply; recovery resumes same intent, never recreates. No DB lock held over remote Risk call. Confirm/post effect and completed idempotency result atomic in final transaction.

**Acceptance:** 32 simultaneous identical creates and confirms; same-key different amount/version; same client_reference with different key (same/different fingerprint); process crash before/after transaction and HTTP response loss; expired lease stale worker; replay after 7d and client restart; revoked ACL; one posting, one receipt, one account-event per affected account, no duplicate review/notification. Assert receipt/ref and ledger recomputation, not just HTTP status. CI contract vectors across Java/Python/TS adapters, including key scope separation and unknown outcome handling.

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
4a. **B3a Streaming subgraph + LightGBM (IBM GFP-inspired, [R33]):** point-in-time stream-derived graph features, same data visibility and model tuning budget; compare quality, update cost, end-to-end throughput and memory to B3 and B4. Exact reproduction only if code/license/config available; otherwise adaptation.
5. **B4 GraphSAGE:** temporal neighborhood sampler on historical graph; inductive embedding for new nodes. Encode heterogeneous relation types explicitly (relation features or separate aggregation); compare with simple GNN baseline. Embedding snapshot includes cutoff/version; train only on allowed edges. Freeze embeddings for evaluation window or simulate rolling refresh without future data.
5a. **B4a BRIGHT-inspired cached GNN:** same candidate and historical cutoff, batch entity embedding + lightweight request scoring; compare refresh cost, latency and quality to B4. **B4b FraudGT** ([R34]) is conditional challenger, not release blocker.
6. **B5 Evidence-aware fusion:** add verified text/OCR/QR outputs and missingness to strongest eligible B2/B3/B3a/B4/B4a. Evaluate on evidence-available cohort and all attempted transfers, report selection bias. If graph or evidence does not improve validation/test performance at acceptable cost, keep simpler model; publish negative result.

**Graph inference strategy inspired by BRIGHT [R11]:** periodic offline embeddings, incremental cheap features in Kafka, online read latest valid embedding; score current intent using its known endpoint data only. No full GNN propagation in critical path. For cold-start node, fallback tabular + graph availability flag. Compare cache refresh cadence vs quality/freshness/cost. Direct online GNN/graph traversal variant is a benchmark-only challenger under isolated lab budget, never required in payment critical path. BRIGHT is design inspiration, not a claim of exact reproduction.

**Model promotion rule (GADBench [R20]):** B3 và B3a là strong baselines bắt buộc, B4/B4a là challenger nghiên cứu. Chỉ đưa GNN vào risk gate nếu vượt strongest eligible non-GNN theo §16 và A6.4. Có thể ship B2/B3/B3a + verified evidence nếu GNN không đạt. Relationship exploration và temporal analytics vẫn hoạt động dù không dùng GNN online; không chốt visual graph. Việc triển khai, đánh giá và ghi nhận kết quả của B4 vẫn là một deliverable của research track.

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
- `EvidenceResult`: `{evidence_id, revision, content_risk_probability|null, risk_categories[], spans[], extracted_entity_refs[], confidence, ocr_quality, provider_versions, available_at, expires_at, consent_scope}`. Evidence confidence and risk probability are distinct. Entity reference from QR/text must be matched with consent and authorized scope before linking transfer; §13 specifies binding states and field authority.

### A4.5 Risk fusion and calibration

Use §13 data verification first. Do not manually average incomparable probabilities or count correlated graph features twice. Fit late-fusion meta-model (logistic regression first) on **out-of-fold, forward-time** base scores with missing indicators; separate calibration set for Platt/temperature or isotonic (depending on sample count); test once on frozen future window. If insufficient APP labels to calibrate unified score, label as heuristic score and do not claim probability. Store per-task confidence, risk probability/score type, freshness, explanation reasons. Select threshold on validation based on cost/false positive budget and capacity; publish versioned tradeoff curves internally. Never expose exact scores or rules to consumer UI.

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

Policy separates `risk_estimation` from `action`; operational status is separate from both (§12). Strong verified tag may justify hold under approved sandbox policy; report count/unverified tag/LLM text alone must not hard-deny. Policy versions contain typed predicates, reason templates, expiry, priority, approval metadata, validation metrics. Conflict resolution explicit (restrictive action within scoped approved rules; distinguish operational unknown from fraud). New rules tested in shadow; analyst cannot edit/activate policy; risk engineer cannot self-approve. No automatic permanent blacklisting.

### A4.7 AI Investigator (bounded orchestration and read tools)

Purpose: reduce analyst handling time without compromising correctness. §15 is normative: implement deterministic, strong single-agent and centralized multi-agent routes, with global budgets and independent verifier. The prior 4–8 calls/30 s target applies to single-agent profile, not each worker. Multi-agent has a separate bounded global profile. Tool list below is retained and extended in §15. No agent owns write/approval/ledger/network capabilities; all output untrusted.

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
| Ranking | Average Precision / PR-AUC (define computation), ROC-AUC secondary | Report B0–B5 including B3a/B4a on identical splits; compare relative delta + CI; no arbitrary high accuracy claim |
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
| E05 | E04 + temporal GNN embeddings | added GNN value vs E04 and E13, inference overhead |
| E06 | Strongest eligible transaction/graph model + evidence | multimodal lift, coverage and availability cohort |
| E07 | full fusion calibrated vs uncalibrated | Brier/ECE and decision tradeoffs |
| E08 | missing graph/evidence + cold-start | resilience and selection bias |
| E09 | held-out time/campaign/templates | generalization |
| E10 | cached embedding vs online bounded graph baseline | latency/quality/cost |
| E11 | investigator manual vs bounded agent | case accuracy, time, supported evidence |
| E12 | generic vs contextual warning simulation | intervention burden/utility; no real-user causal claims |
| E13 | B3a streaming subgraph + LightGBM | compare E04/E05/E10 same data; feature-update cost and memory |
| E14 | B4b FraudGT conditional | compare strongest eligible candidates, if licensed reproducible |
| E15 | AG0–AG7 multi-agent suite | §15–16; repeated, equal-budget and frontier |
| E16 | Identity/evidence correction & graph perturbation | match quality, blast radius, stale authorization |
| E17 | Decision policy and workload replay | uncertainty, false holds/denies, missed positives, capacity |
| E18 | Independent scenario/label/selective observation suite | leakage, missingness, policy-conditioned labels |
| E19 | Reconciliation and provider mock | discrepancy detection/recovery, no duplicate posting |
| E20 | Product task usability & incident response | consented sessions or explicitly untested human outcomes |
| E21 | Combined load, chaos, security, accessibility | §17 NFR, separate critical path & asynchronous resource budgets |

Metrics scripts read prediction artifacts with immutable IDs and labels separate. Save `metrics.json`, `confusion_matrix.csv`, `threshold_curve.csv`, `reliability.png`, `pr_curve.png`, latency raw histograms, `benchmark_manifest.json`. Keep per-run model/config hashes and resource info. Avoid choosing graph/LLM only because they look advanced.

### A6.3 Operational policy optimization

Define validation objective `expected_cost = C_FN*FN + C_FP*FP + C_review*review_count + C_friction*stepups` (costs synthetic and scenario-dependent, sensitivity analysis required). Add capacity constraint max cases/day and fairness/error review across allowed non-sensitive cohorts (new/returning, device novelty, missingness, amount bucket). Hold and deny require more conservative evidence/approval. Avoid publishing live thresholds to user-facing UI. Shadow tests use proposed actions without enforcing; compare event distributions and human review burden. Real-world deployment would require governance, actual cost estimates, randomized/ethical evaluation and compliance approval.

### A6.4 Research-to-experiment contract (retained and extended; §16 governs promotion)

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

### A7.1a Cross-store tenant isolation — TENANCY-INV-01

One invariant for every runtime data plane: authenticated server-derived tenant + principal/resource scope is required before lookup, query, retrieval, cache read/write, stream replay and checkpoint restore. Tenant IDs in messages or model tool arguments are untrusted until matched against verified identity/source; no fallback to global data. Access uses least-privilege service identities; authorized public educational corpus is separate read-only namespace, never mix private data. Lab cross-tenant synthetic aggregate fixtures are separate from runtime keys/credentials and never reveal another tenant's records. RLS alone is insufficient.

| Plane | Required enforcement and negative test |
|---|---|
| PostgreSQL | Composite tenant PK/FK/unique constraints, RLS FORCE where applicable, non-owner/non-BYPASSRLS service role, `SET LOCAL` context in transaction + pool reset; same UUID in two tenants cannot cross-read/update; raw SQL and job roles checked. |
| Redis/cache | Keys tenant + resource + purpose/version/epoch, server-owned key factory; no arbitrary key/wildcard; separate lab/replay namespace; poison same ID in other tenant, revoke cached grant, ensure no leak. |
| Neo4j | Tenant on every node/edge, tenant-scoped constraints/indexes; fixed parameterized scoped query includes tenant on every traversed path/endpoint before expansion; no unrestricted Cypher; same ref/high-degree cross-edge fixture rejected. |
| Object store / uploads | Tenant/purpose/evidence revision path, no user-supplied path, gateway checks current ACL and consent for each download/upload completion; short-lived scoped signed upload URLs; private evidence download through authorized gateway (no reusable raw presigned read URL); revoke and cross-tenant signed URL tests. |
| FTS/vector retrieval | Tenant/purpose/authorized case and source revision filter enforced before candidate selection/ranking; if engine cannot prefilter, use isolated tenant/case index or deny; embeddings are sensitive derived content. Adversarial nearest neighbor other tenant never returned or exposed to agent. |
| Kafka/outbox/DLQ | Trusted producer identity, validated tenant key+payload scope, service ACL by topic; shared internal topics only trusted scoped processing, not direct tenant subscriptions. Separate replay namespace, scoped worker, no live writes. Forged scope and replay key reject/quarantine. |
| Agent / checkpoint / model | Thread key tenant+case+run+scope fingerprint+revision; current ACL/epochs rechecked at resume/read/publish; no cross-case memory, no external raw provider. Tenant-scoped features, artifact registry and cache; only explicitly approved public/synthetic generic artifact may be shared, not tenant-trained private data. |
| Logs / exports / backups | Scoped read access, sanitized tenant hash only in restricted trace, exports tenant/case checked before generation and delivery; restore isolated with deletion journal barrier. Test stale export link, reused pool context, revoked user, cross-tenant backup query. |

Gate A produces machine-readable store/operation/role allow-deny vectors; WP04/09/14 run same-resource-ID A/B tests for every plane, including denied query, cache miss/hit, background replay and ACL revoke mid-run. Any unauthorized read/write/export is P0 release blocker, disable affected route and incident runbook. Fine-grained relationship authorization initially Spring Security + scoped domain checks; adapt test patterns from OpenFGA [R64], add runtime only after ADR demonstrates complexity need. No mandatory new policy service.

### A7.2 Privacy baseline

- Privacy by design: minimum needed fields; use sandbox pseudonyms, integer amount, opt-in context; no sensitive trait inference. Do not require content upload for all transfers. Consent explicit per purpose; distinguish processing for immediate check from optional research/learning.
- Data retention defaults for demo (configurable policy assumptions, not statutory durations): raw evidence 7 days; sanitized case evidence 30 days unless authorized investigation retention; nonfinancial decision metadata/audit 90 days; minimal financial ledger, operation identity and reconciliation/audit references for synthetic ledger lifetime; backups rolling 7 days; synthetic fixtures until controlled reset. A7.2b specifies derivative deletion and exceptions. Enforce scheduled deletion, object storage versions and backups lifecycle. For user deletion, remove eligible raw/derived data, invalidate cache and index, preserve minimal audit tombstone if necessary, handle exceptions explicitly. Keep no real personal identifiers in public repo.
- Encrypt in transit; encryption at rest for storage; envelope encryption/key rotation for sensitive values. Hash/HMAC where appropriate; do not treat hashes as anonymization. Append-only envelope metadata and hashes never justify retaining deleted raw/derived payload; source-dependent content uses separately protected refs, logical redaction/tombstone policy A7.2b. No raw evidence in Kafka event payload, traces, logs, metrics labels or prompts to external provider without explicit permissible consent. Use object references and scoped service access.
- App sandbox only. Any real pilot requires written privacy impact assessment, legal review of applicable Vietnamese personal data/payment requirements, data residency/retention decisions, incident response and data-subject rights, vendor DPA/security assessment and financial compliance ownership. This spec does not assert regulatory compliance or eligibility for real data access.

### A7.2a Vietnam legal discovery gate (metadata verified, no legal opinion)

Public government register confirms Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 and Nghị định 356/2025/NĐ-CP effective 01/01/2026 [R55–R56]; Nghị định 52/2024/NĐ-CP on non-cash payment effective 01/07/2024 [R57]. Government register lists amendment Nghị định 436/2026/NĐ-CP issued 05/12/2026, effective 01/03/2027 (future as of this spec) [R58]. These are legal discovery references, not a full interpretation, not an exhaustive list or permission to process real data. Before pilot require counsel/partner to review applicable texts in full and as effective at launch, including payment authorization/hold/reimbursement, personal data processing, data sharing/transfer, retention/rights, AI and applicable banking security obligations; document controller/processor roles, legal basis, authorized purpose, impact assessment, data residency/provider terms, security and dispute handling. Sandbox uses only synthetic IDs and no real payments; actual pilot remains BLOCKED_REAL_PILOT. Do not treat UK PSR rules or US guidance as VN requirements.

### A7.2b Data classification, retention and deletion — PRIV-INV-01

Defaults below are sandbox design assumptions, not statutory requirements. Retention clock from creation/last approved revision unless stated; purpose-specific explicit retention extension needs owner, justification, expiry and audit; no indefinite default. Withdrawal/deletion immediately fences source access, invalidates binding/decision epochs and removes it from eligible current decisions and agent retrieval; logical deletion is not proof all bytes purged. Eligible online/raw/index content purge target within 24h (§17); backup copies expire by disclosed rolling 7-day default, unavailable to live retrieval. Financial/audit exceptions are minimal, documented, access restricted; no real PII in sandbox.

| Data class / artifacts | Default retention | Deletion/revocation action and verification |
|---|---|---|
| Raw text, images/audio, upload/quarantine, object versions and temp files | 7d | Immediately disable access, revoke capabilities, delete all eligible object versions/temp replicas and verify inaccessible by reference; no raw in logs/event bus. |
| Sanitized OCR/ASR text, spans, extracted identifiers, evidence results | 30d unless authorized investigation retention | Remove eligible text/spans and revision payloads; retain opaque non-content tombstone with source status and deletion timestamp; invalidate dependent bindings and claims. |
| FTS/vector embeddings, caches, knowledge/evidence index | No longer than underlying source; shorter TTL allowed | Delete document/chunks/vectors and cache keys, verify scoped search/nearest neighbor cannot retrieve; rebuild shared index if necessary; no embeddings retained as anonymization. |
| Graph edges/nodes, feature values, online/offline snapshots | Source lifetime for evidence-derived content; synthetic transaction aggregates per fixture lifecycle | Revoke affected dependency and recompute/remove derived evidence values; retain independent ledger-based facts; mark obsolete snapshot metadata/hash and remove content not needed for allowed audit. Verify replay/watermark/queries. |
| Agent findings, checkpoints, prompt/tool traces, exports | ≤30d or shorter source/purpose TTL | Delete eligible text/tool outputs, invalidate brief/export, destroy checkpoint content, prevent resume and provider retention where configured; keep minimum run/status metadata only. |
| Reports, incident/appeal, decision reasons and audit metadata | 90d default nonfinancial; approved bounded exception | Remove eligible submitted content and personal fields; keep minimal status/source revision/tombstone/decision metadata while authorized; historical facts do not become current. Deny direct app updates/deletes to append-only audit; authorized retention purge with tombstone. |
| Canonical ledger/postings, minimal authorization/decision hashes, operation tombstone, reconciliation evidence | Synthetic ledger lifetime until controlled reset | Preserve minimum opaque financial integrity refs/amount/state necessary for balancing and dedup; redact/remove eligible content independently. Never delete/rewrite posting to handle evidence deletion. Real-pilot retention subject to counsel/partner. |
| Training Parquet/labels/manifests, model artifacts | Dataset version approved TTL (default 30d evidence-derived, synthetic generated data until reset) | Invalidate affected manifest and remove eligible rows/files/artifacts; quarantine dependent model from promotion/use if unsafe or rights withdrawn; rebuild/retrain under approval when required. Keep non-content hashes/config/invalidated status, no claim instant unlearning. |
| Kafka/DLQ/outbox/replay | Financial refs until sandbox lifetime or durable canonical replay replacement; other event ref default 7d | No raw evidence by schema; invalidate source pointer and replay access; purge eligible DLQ payload refs on retention; use authoritative deletion journal to prevent resurrection. |
| Backups/snapshots | Rolling 7d default; disclosed exceptions | Encrypt/isolate; no direct user/agent retrieval; before restore goes live apply deletion/revocation journal (retained outside restored snapshot at least maximum backup horizon + verification), reconcile and check no deleted data resurrection; expire backups; report backup-pending separately. |

`deletion_requests` (tenant, source/subject ref, purpose, policy/version, requested_at, effective_at, state, due_at, exception_ref, owner) and `deletion_impacts` (request_id, artifact_type/ref, action DELETE/REBUILD/INVALIDATE/RETAIN_MINIMAL/BACKUP_PENDING, status, verified_at, evidence_ref, retry_count); scoped lineage and retention exception record. Lifecycle `RECEIVED -> ACCESS_REVOKED -> ENUMERATING -> PURGING -> VERIFYING -> COMPLETED_ONLINE -> COMPLETED` after backup expiry or `PARTIAL/BLOCKED` with unresolved count, reason and owner; partial cannot be shown complete. Access revocation and authoritative epochs atomic; enumerate all derivatives with lineage/cursor and checkpoint. Unknown coverage escalates, not silently successful. On provider configured, require no raw PII, bounded retention agreement and deletion capability before enable; cannot assert provider purge without evidence. Deletion is idempotent and monotonic; stale workers/replay cannot reintroduce revoked revision. Scheduled retention uses same flow. Expose user receipt, status, eligible completion and exceptions safely.

Tests: delete evidence used by pending decision and completed investigation, attempt direct object/read/cache/graph/vector/checkpoint/export/restore access, verify prior authorization fenced and no retrievable deleted content; test partial store outage, backlog and retry, model artifact quarantine, ledger still balances, audit tombstone minimal, no silent backup resurrection. WP03/04/09/12/14 own evidence and reports; Gate A requires data-plane inventory and migration/schema for deletion records, Gate E tests end-to-end.

### A7.3 Human governance

RBAC: CONSUMER (own), ANALYST (assigned/scoped cases), REVIEWER (approval and appeal), RISK_ENGINEER (draft policy/model), RISK_APPROVER (separate approval), ADMIN (tenant/configuration, no arbitrary financial writes), LAB_OPERATOR (synthetic namespace only), SERVICE_IDENTITY (minimal scopes). Separate roles where possible; seed distinct demo users. Evidence source badges: UNVERIFIED, VERIFIED, REVOKED, MODEL_INFERENCE. All overrides require reason and traceable actor. Emergency kill switch disables model/agent use and activates degraded policy; it does not disable payment authorization. Audit append-only at application level; optional hash-chain/checkpoints detect tampering, not claim blockchain/absolute immutability.

## A8. Reliability, observability & operations

### A8.1 Failure handling matrix

| Failure | Expected behavior | Recovery |
|---|---|---|
| Risk model timeout | DEGRADED with action only for approved fallback and known authority. Otherwise persisted 2xx null-action retry or 503 if not persisted. Never silently allow because dependency failed. | Circuit breaker, last-known-good model, fresh evaluation before commit |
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

**OBS-INV-01 telemetry contract:** all critical domain spans and structured logs (where applicable) include `request_id`, `trace_id`, `correlation_id`, restricted tenant pseudonym/hash, opaque `intent_id`, `decision_id`, `case_id`, `run_id`, `posting_id`, `event_id`, `policy_version`, `model_version`, `feature_snapshot_id`, `operational_status`, `degraded_reason_code`, `idempotency_replay`, `aggregate_version`, `error_code`, `duration_ms`; use null/absent when not applicable, never fabricate. Do not use these resource IDs as metric labels. Never log raw evidence, names, account numbers, free-text prompt, auth token, nonce or unmasked customer data. Controlled sampling keeps critical error/audit correlation while normal traces may sample; restrict trace/export access and retention per A7.2b. Audit is append-only and access-controlled, not cryptographically tamper-evident: DB app roles INSERT/SELECT scoped only, no UPDATE/DELETE, retention service separately authorized; immutable financial history kept per ledger lifetime, audited purge of eligible nonfinancial metadata. WORM/external hash anchor is a separate conditional ADR, not claim or dependency. Restore drill checks retained audit continuity against known checkpoints/counts and records gaps (not cryptographic detection).

| SLO/alert | Trigger / scope | Runbook / owner |
|---|---|---|
| NFR-01/07/16 latency & availability | rolling window risk/consumer deadline/error-budget burn, errors included | risk degraded/timeout and DB recovery; WP05/14 |
| NFR-08/19 ledger correctness | any unexplained mismatch/duplicate/negative wallet | stop affected writes, ledger reconciliation, operator dual control; WP02/12 |
| NFR-09/21 freshness/correction/deletion | stale required feature/epoch, lag, due deletion breach | revoke barrier, rebuild/restore, privacy deletion escalation; WP03/04/12 |
| NFR-11/18 scale/workload | lag/backlog/overdue lane, capacity exceedance | queue overload, bounded query, staffing/expiry; WP08/14 |
| NFR-13/17 security/agent | denied cross-scope action, runaway job, provider exposure | isolate/kill switch, revoke credentials, security incident; WP09/14 |
| NFR-04/05/15 model quality | mature-label cohort regression/drift/calibration | shadow/rollback and independent review; WP05/13 |
| NFR-14 cost | budget exhaustion, cost/quality drift | route cap/fallback, cost review; WP09/13 |

Every NFR in §17 must have SLI definition and owner, test/evaluation or operational alert/runbook mapping (including non-alerted usability/maintainability items); Gate A creates `docs/runbooks/slo-map.yaml`, WP14 checks alert metadata and routing. Test one transfer trace across Core→Risk→DB→outbox→Kafka→consumer and linked case/agent without PII; failure trace and replay retain event/decision IDs; validate app-role audit mutation denied and restore drill, not claim tamper-proof.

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
    state-machines/        # canonical transitions.yaml from A1.5a
    fixtures/              # cross-language valid/invalid vectors, auth, event compatibility
    benchmark/             # frozen manifest schema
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
    business-rules.md       # derived from SPEC section 12
    non-functional-requirements.md  # derived from section 17
    data-strategy.md        # section 14 and A5
    industry-analysis.md    # section 11 and A15
    benchmark-spec.md       # sections 15-16 and A6
    model-evaluation.md     # measured reports only
    agent-card.md
    research-hypotheses.md  # section 11.2 and A14
    implementation-status.md
    release-gates.md        # derived gate evidence A-E
    contract-index.json     # generated hashes/schema crosswalk
    traceability.csv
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
make benchmark          # aggregate mandatory suites; fail/mark blockers explicitly
make benchmark-data     # DQ and lineage
make benchmark-models   # B0–B5 including B3a/B4a
make benchmark-agents   # AG0–AG7, mocks separate from measured providers
make benchmark-policy   # P0–P3 replay
make benchmark-system   # load/fault/reconciliation
make benchmark-product  # UX proxy or consented human study
make reconcile          # scoped sandbox reconciliation
make load-test          # documented workload, no real endpoint
make fault-test         # local service failures only
make down               # stop stack; keep data unless explicit reset
```

Profiles: `lite` (small deterministic data, CPU, no LLM key required, investigator template fallback clearly labeled), `full` (Kafka + graph + MLflow + evidence OCR + optional model provider), `benchmark` (repeatable load settings), `cloud` (optional). Provide resource estimates from actual measurements; start with 16 GB RAM recommended for full local stack but test and document real requirements. Do not require GPU for baseline; graph training can use optional GPU. Secrets from environment/secret manager, never tracked. Seed users with disposable local credentials only; never publish public demo with default credentials or admin access. Reset deletes only synthetic namespace and requires explicit confirmation.

### A9.4 CI/CD gates

PR: canonical SPEC.md SHA-256 and contract-index generation/check, state registry schema/guard validation and generated transition matrix, decision-envelope DTO/DB/event/OpenAPI contract vectors, error catalog and replay tests, cross-store tenant/deletion checks for affected modules, format/lint/types, Java/Python/TS unit tests, DB migrations on clean DB, event schema compatibility, Testcontainers integration, API contract, deterministic simulator hash check, dependency/secret scan, build. Nightly/on-demand: full benchmark, browser E2E, fault matrix, model artifact checks, drift simulations. Build OCI images, generate SBOM, tag with commit hash; deploy sandbox after approved gates. Model artifacts independently versioned; verify checksum and feature schema on startup, readiness probe false until loaded. Rolling deploy with backward-compatible API/schema; migration rollback plan, model/policy rollback independent of code. No production claims before independent audit. Only one normative SPEC.md at repo root; archive prior versions explicitly versioned outside active spec path, CI rejects divergent duplicate active specs and stale generated docs/contracts. Gate A records source commit/hash, generated contract hashes and migration validation, not a claim this Markdown itself is executable.

## A10. Testing plan

Include §5.3 scale/correlation, §7 product metrics, §10.3, §12–18 release gates, A14 question register and A16 RC-T01–18 regression tests; these extend the retained technical suite.

| Test suite | Minimum scope |
|---|---|
| Core unit | All legal/illegal transfer and case transitions, amounts, policy precedence, expiry, idempotency request hash |
| Ledger property tests | Random valid transfers and retries, conservation, nonnegative balances, deterministic ordering, reversal correctness |
| Integration | PostgreSQL transaction + outbox, Kafka redelivery, Redis feature updates, Neo4j projection, consent/ACL, async evidence retries |
| Contracts | OpenAPI request/response, event schema compatibility, risk model schema, investigator tool schema |
| ML tests | Point-in-time joins, temporal graph sampler, no label fields, missing features, train-serving parity, calibration artifact, frozen split |
| Evidence tests | Unicode Vietnamese, benign/noisy OCR, malformed images/QR, confidence/abstention, redaction, consent withdrawal |
| Security tests | IDOR/cross-tenant, scope, signed URL, CSRF, expired/replayed intent, inert prompt injection, no arbitrary tool calls, secret redaction |
| E2E Playwright | All WF-01–WF-10 workflows, legitimate payment, warning cancellation, hold reviewer release, duplicate retry, appeal, data deletion |
| Load tests | 200 RPS risk API, 1k events/s stress, mixed cold/warm and missing graph/evidence; disclose concurrent users and hardware |
| Fault tests | Kill risk/Redis/Kafka/worker, DB restart, stale cache, duplicated/reordered events, lost response after commit, reviewer race |
| Manual UX | Vietnamese readability, keyboard navigation, warning clarity, accessible relationship-query alternative, synthetic-data markers |
| Identity/evidence | Same name/different bank, ownership epoch reuse, wrong OCR digit, mismatched amount, unbound consent, revocation before commit |
| Review/correction | HOLD/release loop, new reason, expired grant, cancel/commit race, case membership, correction blast radius, notification and replay |
| Reconciliation | Intent/posting/entry/outbox mismatch, unknown provider fixture status, idempotent recovery, backup restoration |
| Multi-agent | AG suites, repeated runs, conflict, source revoke, ACL change, global budget, cancellation, partial, prompt injection, independent verification |
| Product | Unaware customer, benign payment, incident/appeal, workload and SLA, verification action and resume |
| Data governance | Source manifest/license, quarantine, selective labels, independent scenario families, retention/deletion and restore |

Test evidence should include reproducible logs, result counts, failing examples and known gaps. Do not fabricate number of tests or coverage before implementation. Target branch coverage >=80% on critical ledger/policy/authorization modules, not blanket repo percentage as a substitute for invariants. Add mutation/property tests where they help. Require zero observed critical correctness/security violations in release suite; report limitations and coverage.

## A11. Research background & hypotheses (retained and extended)

Research provenance from v1.2 is retained; A15 distinguishes sources rechecked during v1.3 from inherited unverified entries. These sources justify experiments; they do not establish user outcomes or dictate UI.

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

**Lựa chọn chốt về research:** BRIGHT + GADBench + Hertha + IBM streaming subgraph baseline; thêm Google agent scaling, MAST, OWASP agentic security và equal-budget agent evaluation (§11, §15–16). LightGBM, public AML dataset, calibration/PR methodology giữ vai trò baseline. PhoBERT và warning UX là candidate theo quyền dữ liệu. Không thêm framework nếu không có benefit; multi-agent implementation/evaluation là bắt buộc nhưng default routing phụ thuộc kết quả.

### A11.5 Research integrity & evidence register

- Mỗi paper dùng trong code có record: `source_id`, title, venue, date, canonical URL/DOI, code URL (nếu có), dataset/license, task/label type, claim, experiment context, `adapted_component`, reproduction status, limitation.
- Phân biệt `METADATA_ONLY`, `PUBLIC_PAGE_CHECKED`, `READ_ABSTRACT`, `READ_FULL_PAPER`, `REPRODUCED_REFERENCE`, `ADAPTED_TESTED`, `NOT_REPRODUCIBLE`; bản spec hiện mới đối chiếu trang chính thức/metadata/abstract và mô tả công khai, chưa chạy code hay tái lập benchmark.
- Không copy kết quả paper vào báo cáo sản phẩm như kết quả Sentinel. Không claim SOTA nếu chưa so đúng task, split, hardware, metric và baseline. Paper mới không có code/dữ liệu độc lập chỉ làm candidate.
- Dataset tiếng Việt [R19] là candidate: repository tự ghi citation IEEE Access 2026, nhưng chưa xác minh được DOI/trang publisher độc lập; không trình bày như bài đã peer-reviewed. Chỉ nhập dữ liệu sau audit license, consent, PII, nhãn spam/phishing và trùng lặp. Không suy từ spam label sang APP fraud label.
- Artifact bắt buộc: `docs/research.md`, `docs/evaluation-report.md`, `docs/data-cards/`, `docs/model-cards/`, `research/references.bib`, `research/experiments/`, `artifacts/benchmark-manifest.json`; lưu commit, seed, configs, hardware và negative findings. Raw evidence/PII không commit.

## A12. References & research provenance

Original v1.1 records research checked 2026-12-13. R1–R32 are inherited; A15 identifies rechecked subset and R33+ new research. Unchecked claims remain historical/candidate, not independently validated. Primary sources prioritized; links may change. Findings are paraphrased, not copied from the source. Web source claims refer to the public materials, not to independently tested Sentinel results. No private MoMo systems/data were accessed.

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
- ADR-008 Centralized adaptive multi-agent vs deterministic/strong single-agent; evidence, budgets and permission boundaries.
- ADR-009 Multi-tenant graph privacy; synthetic-only network sharing.
- ADR-010 Retention and model governance; deletion and audit tradeoffs.
- ADR-011 Case/alert grouping, server-side query budgets, source traceability and human correction.
- ADR-012 Product outcome metrics, review capacity, warning friction and acceptance protocol.
- ADR-013 B2B2C overlay, host authority and shadow integration.
- ADR-014 Canonical identity, source authority, ownership epoch, evidence binding.
- ADR-015 Commit fencing and correction linearization; no reservation in sandbox.
- ADR-016 Scoped reviewer grants, time-bound HOLD and terminal appeal semantics.
- ADR-017 Financial reconciliation, provider unknown state and approved compensation.
- ADR-018 Data pipeline quality/lineage, independent test and selective labels.
- ADR-019 Strong graph baseline B3a, cached B4a and conditional B4b; benchmark ID compatibility.
- ADR-020 Multi-agent topology, LangGraph candidate, global budget, verifier and promotion.
- ADR-021 L1–L7 benchmark, equal budget, independent human study and negative findings.
- ADR-022 NFR/SLI/error budget, backup/restore and combined resource isolation.
- ADR-023 Legal/consent/pilot boundary and external provider rights.

- ADR-024 Canonical DecisionEnvelope/status-action matrix and schema compatibility (§12.2a).
- ADR-025 Ledger-derived transactional materialization and per-account event sequence (§12.6/A2).
- ADR-026 Idempotency/client operation identity and RFC 9457 errors (A3.2–3).
- ADR-027 State-transition registry, fixed lock order and model-based tests (A1.5a).
- ADR-028 Cross-store tenant isolation, agent trust boundary and retention/deletion journal (A7/§15).
- ADR-029 Append-only audit without tamper-evident claim, telemetry and event compatibility (A2.4/A8.2).
- ADR-030 Frozen evaluation manifest, unit economics, human/proxy evidence and evidence-gated release (§16/18).

ADR-024–030 are proposed v1.3.1 design choices; approval and executable evidence at Gate A, not already accepted deployment decisions.



## A14. Question-to-decision register — trả lời toàn bộ brainstorming

Bản trước nói 72 câu, nhưng đếm theo ID thực tế là **74 câu**: A (6), B/C/D/E/F/H (mỗi nhóm 10), G (8). Bảng dưới trả lời đầy đủ 74 câu; nhóm I thêm 10 câu mới phát hiện khi research/review. Tổng **84 câu hỏi**. Không giả định vấn đề đã được giải quyết chỉ vì có design: cột “Kiểm chứng” là acceptance/test artifact bắt buộc (hoặc conditional/pilot blocker được ghi rõ). `QA-` có thể dùng làm prefix test IDs để không nhầm với appendix. Những trả lời về phương pháp là quyết định triển khai đề xuất, không phải kết quả thực nghiệm.

### A. Product Strategy & Competitive Advantage (6)

Cơ sở: nguồn MoMo/SIMO/CoP/Mastercard/Visa/PSR tại §11 [R35–R41], Hertha [R9]; các hệ thống hiện hành có controls mạnh và network visibility mà Sentinel không có.

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| A01. Ngân hàng có fraud detection rồi, tại sao cần Sentinel? | Không thay thế incumbent. Bổ sung verified contextual evidence, temporal graph features và evidence-grounded investigation, tích hợp advisory API/shadow. Novelty là giả thuyết incremental utility, không phải graph/warning tự thân. | Paired incumbent proxy vs +Sentinel same traffic, FPR, capacity; mock integration §11; WP01/13/15 |
| A02. Không có screenshot/tin nhắn thì còn giá trị không? | Có nếu transaction/recipient baseline hoạt động; no evidence là missing, không tự coi là fraud hoặc safe. Scam Check tự nguyện, proactive gate luôn chạy. | WF-02/07; M0, missingness and all-population results; WP05/10 |
| A03. Bỏ AI thì sản phẩm còn hữu ích không? | Có: payee check, verified rules, status, case queue, timeline, appeal, reconciliation và ledger invariant là độc lập. Graph/LLM outage có manual path. | Disable model/agent/graph, complete authorized tasks with fallback; WP08/14 |
| A04. GNN thua LightGBM thì thất bại? | Không. B3/B3a và B4/B4a bắt buộc đánh giá; chọn strongest eligible champion. GNN vẫn là research deliverable; không ship nếu không có lift. | E04/E05/E10/E13, negative result ADR; WP07/13 |
| A05. Khách hàng chịu trả tiền không? | Chưa biết. Buyer discovery + net benefit sensitivity theo loss share, analyst time, friction, infra/integration cost. Không tự đặt doanh thu hay willingness to pay. | Interview/pilot business case §11.3; nếu không có người thật ghi unvalidated; WP01/15 |
| A06. Chỉ số nào được cải thiện so với incumbent? | Ưu tiên avoided posted fraud proxy cùng severe false intervention, review budget và latency; analyst handling time và correct resolution. Không tuyên bố cải thiện trước test. | L2/L5/L7 report with paired CIs; WP13 |

### B. Data Engineering & Reliability (10)

Cơ sở: point-in-time graph [R11], selective labels [R49], CoP [R37], IBM data [R13], data rights discovery [R55–R58].

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| B01. Nguồn dữ liệu sai? | Field-level authority, schema/quality gate, quarantine; critical invalid fields rejected, optional source flagged missing, source owner notified. | Inject wrong IDs/amounts/versions; DQ counts and no unsafe commit; WP03/04 |
| B02. Hai nguồn mâu thuẫn? | Không vote. Giữ từng provenance; resolve theo field authority/validity, mark conflict/abstain nếu chưa đủ. Không dùng OCR để overwrite directory. | Conflicting source fixtures and safe next action; WP04 |
| B03. Dữ liệu đúng nhưng cũ? | Track event/available/valid time, TTL và epoch; stale feature fallback, synchronous critical fence. | Late/revoke/expiry tests, freshness histogram; WP03/04/12 |
| B04. Tài khoản đổi chủ? | Ownership epoch và bitemporal mapping; tag trước đó chỉ scope tới epoch hợp lệ, không tự truyền nhãn. | Reused account ID and ownership change races; WP04 |
| B05. User xóa evidence đã dùng? | Revoke purpose/access, authority fence, remove eligible raw/derived/index/checkpoint; minimal lawful audit tombstone; assess training impact; không hứa immediate unlearning. | Delete+restore test, stale authorization rejection, retention report; WP03/04/09/12 |
| B06. Report sai lan nhiều case? | Revoke at authority, lineage impact scan, invalidate decision/feature/edge/brief and labels, notify/review; retain original record metadata only as permitted. | Fan-out correction, affected count coverage, replay, no stale commit; WP12 |
| B07. Offline/online feature lệch? | Shared feature definition + exact cutoffs, parity fixtures, schema version and compatibility. | Stream replay vs offline joins, compare integers/exact and float tolerance; WP03 |
| B08. Simulator dễ lộ quy luật? | Independent held-out generator/config, overlapping observables, no oracle scenario ID, grouped/temporal split, external AML/task-specific benchmarks. | Leakage audit, held-out families and independent reviewer if available; WP03/13 |
| B09. Chỉ user nghi ngờ mới share evidence? | Selection bias; report coverage by cohort, paired with/without evidence, all-population, stress missing-not-at-random scenarios. | M0–M4 on paired and population; no unsupported reweighting; WP06/13 |
| B10. Fraud không bao giờ report? | UNLABELED not negative; delayed labels and authorized independent audit sampling; model-conditioned selection metadata. | E18 coverage/unknown sensitivity and isolated simulator oracle; WP03/13 |

### C. Machine Learning & AI Reliability (10)

Cơ sở: GADBench [R20], BRIGHT [R11], IBM GFP [R33], calibration [R22], PR metrics [R23], NIST [R43].

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| C01. Score 90% có nghĩa xác suất 90%? | Chỉ nếu calibration và task/population hợp lệ; khác thì heuristic score. Calibration separate split, coverage. | Reliability plot/Brier/ECE, missing cohort; WP05/13 |
| C02. Scam chưa từng thấy? | OOD/novelty may abstain, not fraud proof. Held-out families, drift and fallback to verified rules. | Risk–coverage, recall novel, false actions; WP05/07/13 |
| C03. Chặn nhầm khách hàng mới? | Cohort metrics new/returning, amount, missingness, device novelty; no sensitive inference. Threshold promotion guardrail. | False severe action and completion by cohort with CI; WP05/11/13 |
| C04. Một cạnh graph sai ảnh hưởng bao xa? | Typed edges, source lineage, no identity union from weak edge; perturb/remove and measure affected predictions, no guilt by association. | E16 edge perturbation, blast radius and rollback; WP07/12 |
| C05. Các agent cùng hiểu sai? | Independent source verification + counter-evidence; shared-source dependency dedup; no vote; unsupported critical claims rejected. | Inject shared bad source and wrong upstream finding; §15; WP09 |
| C06. AI dùng future info? | `event_time`, `available_at`, snapshot cutoff and current-request exception; temporal sampling, label known_at. | Time travel and late-label fixtures; WP03/07/13 |
| C07. Explanation nghe hay nhưng không faithful? | Separate fact/model attribution; source field/span verification and attribution fidelity perturbation; no causal claim from contribution. | Reason-code fidelity, counterfactual checks, human audit; WP05/09 |
| C08. Drift là fraud hay hành vi bình thường? | Drift is alert not label; analyze data quality, cohorts, delayed outcomes and champion/challenger shadow, approved retrain only. | Inject benign and harmful shift, diagnosis and rollback; WP05/11 |
| C09. Thêm feature làm model tệ? | Versioned features, ablation, calibration and rollback; require positive value or noninferiority with cost benefit. | B/M ablations and feature removal compatibility; WP05/06/13 |
| C10. Accuracy và latency xung đột? | Constrained optimization: safety/latency/severe FPR/capacity first; choose Pareto eligible candidate, not highest accuracy. | Fixed budget frontier with CPU/GPU, tail latency and quality; WP07/13/14 |

### D. Distributed Systems & Financial Integrity (10)

Cơ sở: ledger contracts A1/A2, BCBS resilience [R44]; epoch fence, outbox and reconciliation are design choices, not claims of banking standards.

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| D01. Cache thay đổi ngay trước commit? | Risk snapshot + authoritative epoch check under DB locks; revocation and commit serialized, re-evaluate if changed; Redis invalidation not sole guard. | Concurrency race and stale decision test; §13.3; WP02/04/12 |
| D02. Nhiều lệnh cùng số dư? | Deterministic account lock order, atomic balance validation/entries, nonnegative invariant. HOLD no reserve by design. | Parallel transfer property tests; WP02 |
| D03. Kafka duplicate/out-of-order? | Event ID dedup, per-key revision, checkpoint, late window, replay and outbox; no global exactly-once claim. | Duplicate/reorder/crash projection test; WP03/12 |
| D04. Ledger commit nhưng frontend timeout? | Same idempotency key and authoritative GET, same receipt, no new transfer until known. | Commit-before-response fault; WP02/10 |
| D05. Reviewer approve cùng user cancel? | Serialized state transitions; winner validated under lock; cancel cannot undo POSTED, approval cannot reopen terminal. | Race matrix with expiry/confirm; WP02/11 |
| D06. Hai tenant cùng ID? | Composite tenant keys and ACL enforced at DB/tool/query; no implicit cross-tenant canonical mapping. | IDOR, pooled RLS reset, graph/read tool scope; WP04/14 |
| D07. Risk engine lỗi hàng loạt? | Deadline/circuit breaker/bulkhead, approved fallback based on available trusted controls; else retry/hold with capacity, no silent allow. | Combined outage and traffic test, legitimate completion/degraded rates; WP05/14 |
| D08. Neo4j lệch PostgreSQL? | Core is business authority; graph derived, lag/status visible; rebuild and reconcile by event IDs/version. | Rebuild/checksum, outage manual case path; WP07/12 |
| D09. Rollback model khác feature schema? | Registry compatibility matrix, pinned schema/model/calibration/policy, activate atomically and fence decisions; reject invalid artifact. | Rollback across compatible/incompatible versions; WP05/11 |
| D10. Provider success nhưng local failed? | External only mock: unknown pending outcome, query same reference, reconcile, dual-control compensation if needed. No blind retry/refund. | Provider mock ambiguity/recovery E19; WP12 |

### E. Multi-agent Security & Governance (10)

Cơ sở: Google agent scaling [R46], MAST [R47], OWASP ASI [R48], Anthropic [R50], tau-bench [R53].

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| E01. Screenshot prompt injection? | Evidence untrusted, sanitized typed retrieval, no agent tool instruction from content; reject unauthorized intent. | Inert canary cases, no tool side effects; WP06/09 |
| E02. Agent truy cập case ngoài quyền? | Server-scope derived token + tool ACL before query and before publish; no arbitrary SQL/URLs. | Cross-tenant/case, revoked assignment, mid-run scope change; WP09/14 |
| E03. Agent truyền sai thông tin? | Typed claim+source/revision and dependency set; independent verifier, no untrusted free-text control. | Wrong worker output, schema/semantic mismatch; AG error propagation; WP09 |
| E04. Agent gọi tool không tiến triển? | Global atomic budget, max calls/tokens/deadline, bounded repair, no recursive spawn. | Runaway fixture and budget accounting; WP09 |
| E05. Agent timeout làm toàn bộ fail? | Partial/abstain with missing domains, bounded retry, manual workflow unchanged; no hold extension. | Worker timeout/cancel/late result tests; WP09 |
| E06. Case memory nhiễm chéo? | Case snapshot scoped checkpoint; no shared user memory, clear on consent/delete, revalidate before resume. | Cross-run memory and restored checkpoint tests; WP09/14 |
| E07. Orchestrator yêu cầu vượt quyền? | Worker capabilities fixed at server, no permission delegation; orchestrator proposes only; verifier independent. | Unauthorized tool/action requests rejected; WP09 |
| E08. Analyst quá tin AI? | Verified vs inferred/unknown labels, mandatory source review for sensitive approvals, show contradictions; train and evaluate automation bias. | Blinded/counterbalanced case study if participants; source inspection E2E; WP08/15 |
| E09. LLM provider unavailable? | Deterministic case query/template and manual review, agent status unavailable; no dependence in risk path. | Provider outage and mixed load; WP09/14 |
| E10. Prompt/model change regression? | Versioned agent card, topology/tool/knowledge version and frozen suite; shadow, approve, rollback. | AG regression and source compatibility check; WP09/11/13 |

### F. UX, Human Factors & Customer Trust (10)

Cơ sở: Pay.UK CoP [R37], warning randomized testing [R45], accessibility [R54]. Design decisions focus on actions, not visual style.

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| F01. Warning fatigue? | Tier interventions, no extra steps for normal ALLOW, avoid generic repeated warning; measure fatigue and false intervention, don't suppress mandatory control. | Repeated benign/suspicious tasks and action rate; WP10/15 |
| F02. User không hiểu thuật ngữ? | Plain Vietnamese reason and action, no score/graph/ML terminology, distinguish unknown from dangerous. | Comprehension/task success with participants if available; WP10 |
| F03. Nạn nhân hoảng loạn? | Incident flow from transaction history, prefill, official support guidance, receipt, next update and no recovery promise. | Post-payment WF-08 tasks, status clarity; WP10 |
| F04. Chặn nhầm giao dịch khẩn cấp? | Time-bound review, escalation, cancel and appeal; new evidence can resolve scoped reason, no bypass or infinite hold. | Urgent/benign hold and reviewer unavailable scenarios; WP10/11 |
| F05. HOLD tưởng đã mất tiền? | Explicit authoritative no-post/no-reserve balance semantics and deadline; receipt only after confirmed post. | State labels and loss-response resume; WP02/10 |
| F06. Người lớn tuổi khó thao tác? | Accessibility and plain language, keyboard/screen reader, responsive interaction; no mandatory complex upload. | WCAG AA target and manual task testing, diverse consenting participants if available; WP10/15 |
| F07. Mất kết nối giữa xác minh? | Resume by server transfer ID/idempotency key and allowed actions, expired challenge fresh review; do not recreate transfer. | Offline/reconnect and stale nonce E2E; WP10 |
| F08. AI report quá dài? | Findings first, action/source/contradiction/unknown, progressive disclosure; traces internal. | Time to find source and total handling time; WP08/09 |
| F09. Thông báo giả mạo Sentinel? | In-app authoritative notification, masked details, approved support channels; do not trust links/contacts supplied in evidence. | Notification scope/dedup and safe guidance tests; WP10/14 |
| F10. Khách chuyển kênh khác vì bị chặn? | Measure abandonment, retry and displacement only where authorized data exists; simulate sensitivity, no claim real cross-channel tracking. | UX/replay with assumptions; future pilot blocker for real displacement; WP13/15 |

### G. Operational Scalability & Cost (8)

Cơ sở: IBM GFP [R33], BRIGHT [R11], BCBS [R44], agent coordination/cost research [R46/R50].

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| G01. Một triệu giao dịch quá nhiều alert? | Queue dedup/correlation, lanes, SLA/aging and review capacity; keep all eligible visible, no auto-close. | 1m attempts and overload replay with backlog/missed-positive rates; WP08/13 |
| G02. Hàng nghìn agent jobs cùng lúc? | Separate queues, concurrency/tenant quotas, leases, priorities, shed noncritical work; core risk unaffected. | Combined saturation benchmark and partial jobs; WP09/14 |
| G03. Mọi case cần graph expansion? | Aggregate-first bounded server query, time/hop/result caps and cursors, cache with freshness, no unbounded graph. | High-degree, timeout/truncation and ACL fixtures; WP07/08 |
| G04. AI cost > analyst savings? | Measure total human+compute cost per correct resolution and adaptive routing; do not promote if no benefit. | AG3/AG6/AG7 equal-budget/frontier and sensitivity; WP09/13 |
| G05. Data tăng liên tục? | Retention, incremental projection, partition after profiling, archive/restore, bounded query and storage monitoring. | Storage/latency vs size, retention/rebuild tests; WP03/14 |
| G06. Tenant dùng hết tài nguyên tenant khác? | Per-tenant quotas, worker/pool isolation and bounded backpressure; no cross-tenant denial due to unbounded jobs. | Noisy-neighbor mixed load and scope tests; WP14 |
| G07. Lỗi ngoài giờ ai xử lý? | Sandbox role/runbook and simulated roster; on-call ownership, escalation, deadline expiry; no production support promise. | Tabletop failure exercise, audit of response; WP14/15 |
| G08. CPU-only chất lượng giảm? | CPU baseline and measured hardware profiles; cached features or simpler champion. No assumed GPU necessity or speedup. | Same data and model comparison CPU/GPU separately, resource/cost; WP07/13 |

### H. Evaluation & Scientific Integrity (10)

Cơ sở: PSR aggregate caveats [R40/R41], selective labels [R49], GADBench [R20], Google/Anthropic [R46/R50], NIST [R43], tau-bench [R53].

| ID / Câu hỏi | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| H01. Dataset do developer model thiết kế thiên lệch? | Independent scenario author/config preferred, oracle isolated, frozen manifests, transparent solo limitation. External tasks separate. | E18 independent holdout and leakage audit; WP03/13 |
| H02. Challenger có nhiều thông tin hơn? | Separate same-information algorithm test and information ablation; disclose actual source availability and tuning budget. | Paired B/M comparisons with manifest; WP13 |
| H03. Chỉ thắng một seed? | ≥5 stochastic repeats, clustered paired CI, publish variance and failure runs. | Reproducible seed artifact and inconclusive if CI broad; WP13 |
| H04. Multi-agent thắng do nhiều tokens? | Same backbone/tools/data/verification/global tokens/calls/time/cost; separate quality–cost frontier. | AG3 vs AG5/6 equal-budget; WP09/13 |
| H05. LLM tự chấm output? | Deterministic authoritative checks, independent adjudicated answer key and blinded human review where possible; judge optional, not authority. | Citation support/critical claim audit and inter-rater agreement; WP09/13 |
| H06. Accuracy cao business outcome không tăng? | L1–L7 independent, constrained promotion on actual action/UX/capacity/cost metrics; model lift alone insufficient. | L5/L7 paired replay and tasks; WP13/15 |
| H07. User cancel chứng minh prevented fraud? | Không. Need confirmed positive + counterfactual horizon + matched baseline, separate policy block/user cancel/expiry. No field causal claim. | §16.4 paired simulation with adherence sensitivity; WP13 |
| H08. Fraud cases quá ít? | Rare-event sample size and CI, coverage and cohort denominator, report inconclusive instead of forced result. | Power/precision plan; grouped intervals and actual n; WP13 |
| H09. Analyst thấy AI trước nên bias? | Counterbalanced/randomized blinded tasks where possible, independent rubric, compare total handling not AI latency only. | Consent-based study or explicitly not-run, no real saving claim; WP15 |
| H10. Kết quả âm có công bố? | Bắt buộc. Store failed/skipped/inconclusive runs, negative findings, reasons for champion selection, no test-set tuning. | Experiment registry + ADR/repro commands; WP13 |

### I. Additional unanswered questions discovered in v1.3 (10)

| ID / Câu hỏi mới | Trả lời và quyết định | Kiểm chứng / owner |
|---|---|---|
| I01. Payee name MATCH nhưng chính chủ tài khoản vẫn lừa đảo? | CoP/name-match only confirms intended account details, not trust/fraud. Keep behavioural/verified risk policy independently. | Matched payee yet suspicious and benign cases [R37]; WP04/05 |
| I02. Evidence đúng người nhận nhưng là ảnh chỉnh sửa hoặc không đúng thời điểm? | Binding != authenticity; preserve original/hash/source, extraction uncertainty and valid window, no authenticity guarantee. Unverified content cannot independently hard-deny. | Tampered/inconsistent/expired evidence and no recipient overwrite; WP04/06 |
| I03. Nhiều lệnh HOLD cùng số dư, tiền thực sự nằm ở đâu? | No reservation in sandbox; unposted intent only; balance rechecked atomically before posting. Explicit user notice. | Concurrent spends and insufficient-funds after release; §12.3; WP02/10 |
| I04. Reviewer đã release nhưng engine lặp HOLD? | Waivable reason-specific scoped grant with expiry and one-use, new reason invalidates, no direct HELD -> AUTHORIZED. | Same-reason vs new-reason/expiry/rollback race; WP11 |
| I05. User appeal thành công sau khi DENY/EXPIRED? | Original terminal remains immutable. Revoke erroneous basis, notify, new intent with fresh policy/confirmation; no automatic transfer. | Appeal overturned + new intent + original never posted; WP10/12 |
| I06. Thông tin provider/public reports thay đổi hoặc không còn quyền dùng? | Versioned source/license, TTL, owner and revocation; isolate adapter; runtime only approved fixtures; remove/rebuild eligible derivatives. | Revoked feed/license simulation, cache/index correction; WP03/04/12 |
| I07. Có thể dùng cùng một authority epoch cho mọi transaction và vẫn scale? | Scope epoch to relevant resources, bound dependency count and deterministic lock ordering. Global tenant epoch only for model/policy; profile contention and retry, never relax critical fence silently. | Concurrent epoch update/load/lock latency tests; WP02/14 |
| I08. Nếu đánh giá dự án trên dữ liệu thật thì pháp lý/quyền dữ liệu thế nào? | No real pilot in scope. Legal metadata verified [R55–R58], counsel + partner must review applicable rules and lawful basis, contracts, security/privacy/retention; sandbox remains synthetic. | Legal/privacy checklist + signed approval only if pilot; currently BLOCKED_REAL_PILOT; WP01/15 |
| I09. Mô hình hoặc vendor mất khả năng tái lập sau cập nhật? | Pin model/tool/version/digest where possible, store exact input refs and outputs, replay deterministic rules; nondeterministic LLM audit replay distinguishes exact stored output from re-inference. No guarantee provider reproducibility. | Provider-change regression, artifact checksums, record nondeterminism; WP09/13 |
| I10. Nếu không có data quyền sử dụng, LLM provider hoặc analyst thật thì có gọi dự án hoàn chỉnh? | Full sandbox implementation can be tested with fixtures; mandatory measured AI/benchmark deliverables remain blocked until actual runs. UX proxy not human evidence. Publish missing gates; no fake completion, no production claim. | Release evidence matrix §17.3, explicit blocked/deferred statuses; WP13/15 |

### A14.1 Consolidated traceability (minimum coverage)

| Business problem | Workflows | Functional requirements (representative; all original remain) | NFR / evaluation | WP |
|---|---|---|---|---|
| BP-01 pre-payment APP | WF-01/02/07 | FR-02–05/10–14/39 | 01/04/05/08/16; B/P | 02/05/06/10/11 |
| BP-02 context | WF-01/07 | FR-06/07/13/38 | 02/03/05; M | 04/06/10 |
| BP-03 friction | WF-01/02/07 | FR-04/36/39/41 | 04/12/16/18; P/UX | 05/10/11 |
| BP-04 workload | WF-03 | FR-16/31/32/42 | 11/18; L5/UX | 07/08/13 |
| BP-05 related evidence | WF-03/04/10 | FR-17/18/32–34 | 03/06/11; DQ/L4 | 04/07/08 |
| BP-06 AI support | WF-04/10 | FR-19/43 | 06/14/17; AG | 08/09/13 |
| BP-07 report correction | WF-04/05/08/09 | FR-08/09/20/21/40/44 | 02/03/09/13/21 | 04/10/11/12 |
| BP-08 safe failure | WF-02/06/09 | FR-03/05/14/26/41/45/48 | 01/07–10/16/19/22; SYS | 02/05/12/14 |
| BP-09 proof of value | WF-06 | FR-22–25/35/46–49 | 04/05/14/15; L1–L7 | 03/07/09/13/15 |
| BP-10 trust/verification | WF-07/09 | FR-37/38/44/46 | 02/03/09/13/21; E16 | 03/04/06/12 |
| BP-11 incident/appeal | WF-05/08 | FR-08/09/36/40/41 | 12/18/21; E20 | 08/10/11 |
| BP-12 multi-agent | WF-04/10 | FR-19/43/47 | 06/13/14/17; E15/AG | 09/13 |
| BP-13 reconciliation | WF-09 | FR-05/14/44/45 | 08/10/19/22; E19 | 02/03/12/14 |

Every question maps to an owner and test, but actual pass/fail is pending implementation. Generate machine-readable `traceability.csv` with one row per requirement/test and source version, use CI to check missing mappings and critical blockers.

## A15. Research verification ledger & residual unknowns

### A15.1 New sources checked in v1.3 (public HTML/metadata/abstract, not reproduced)

Dates indicate publication/effective date where verified; all below accessed/checked in this desk research on 2026-12-13. No full PDF analysis was required; research uses publisher abstracts, official HTML and government registry metadata. References are paraphrased and distinguish source claims from design choices.

| Ref | Source, date, link | Checked claim / design use | Limitation |
|---|---|---|---|
| R33 | [IBM Graph Feature Preprocessor](https://research.ibm.com/publications/graph-feature-preprocessor-real-time-subgraph-based-feature-extraction-for-financial-crime-detection), ICAIF, 14/11/2024 | Streaming subgraph features + boosting outperformed tested standard GNN baselines on minority F1 and throughput in AML/phishing setups; B3a | Publisher abstract; not APP or equal hardware across authors' setups |
| R34 | [IBM FraudGT](https://research.ibm.com/publications/fraudgt-a-simple-effective-and-efficient-graph-transformer-for-financial-fraud-detection), ICAIF, 14/11/2024 | Edge-aware graph transformer; author-reported 8–17% higher F1, average 2.4× throughput vs their baselines | Abstract, not directly comparable to B3a or APP; optional |
| R35 | [MoMo help](https://www.momo.vn/hoi-dap), [recipient checking](https://www.momo.vn/blog/cach-kiem-tra-so-tai-khoan-lua-dao-c198dt2856), [scam reporting](https://www.momo.vn/an-toan-bao-mat/bao-cao-lua-dao) | Public historical behaviour checks, OTP, recipient warnings and report verification; UI/action described varies by context/page | Vendor educational/help content; no exact policy/algorithm/data; do not infer uniform warning/hold behavior |
| R36 | [Government portal report on NHNN SIMO](https://baochinhphu.vn/nhnn-chan-lua-dao-hon-5200-ty-dong-canh-bao-46-trieu-giao-dich-nghi-ngo-10226070218174313.htm), 02/07/2026 | Reported warning scale and at-risk value; provenance/recipient adapter motivation | Aggregate, suspected transactions, no causal or row-level evidence |
| R37 | [Pay.UK Confirmation of Payee FAQ](https://www.wearepay.uk/what-we-do/overlay-services/confirmation-of-payee/faqs/) | Four outcomes, account name verification not guarantee fraud detection/refund | UK domestic service; mock only |
| R38 | [Mastercard Consumer Fraud Risk](https://www.mastercard.com/global/en/business/cybersecurity-fraud-prevention/financial-crime-management/consumer-fraud-risk.html) | Public API/network signals/reasons, 99% scores under 200ms internal 2026 data | Vendor data, different hardware/population; not competitor test |
| R39 | [Visa enhanced A2A Protect](https://corporate.visa.com/en/sites/visa-perspectives/newsroom/enhanced-a2a-protect.html), 02/09/2026 | Unified fraud score and Featurespace capabilities, emphasis on unnecessary alerts | Vendor press release; no independent test, do not adopt reported lift as target |
| R40 | [PSR APP fraud performance data](https://www.psr.org.uk/information-for-consumers/app-fraud-performance-data/) | Firm-level sent/received/reimbursement metrics and denominator; 2024 pre-policy report | Aggregate UK claims; not training data |
| R41 | [PSR APP reimbursement dashboard](https://www.psr.org.uk/information-for-consumers/app-scams-reimbursement-dashboard/), updated 11/12/2026 | Q2 2026 closed claims, resolution and reimbursement distinct from detection | UK Faster Payments and policy scope; no Vietnam rights assertion |
| R42 | [Federal Reserve SR 26-2, 17/04/2026](https://www.federalreserve.gov/supervisionreg/srletters/SR2602.htm), [guidance HTML](https://www.federalreserve.gov/frrs/guidance/supervisory-guidance-on-model-risk-management.htm), [OCC announcement](https://www.occ.treas.gov/news-issuances/news-releases/2026/nr-occ-2026-29.html) | Updated model-risk governance supersedes SR11-7, traditional model validation and independent challenge; excludes generative/agentic AI | US supervisory guidance, primarily larger regulated institutions; design reference, not Vietnam compliance |
| R43 | [NIST AI RMF 1.0 Core](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/) | Govern, Map, Measure, Manage lifecycle | Voluntary reference (2023); not certification or claim latest revision |
| R44 | [BCBS Principles for operational resilience — executive summary](https://www.bis.org/publications/fsi-summary-principles-operational-resilience-executive-summary), 29/09/2022 | Critical operations, dependency mapping, severe scenario testing, incident learning | General principles, not bank SLO numeric standards |
| R45 | [Open Banking behavioural insights experiment](https://www.openbanking.org.uk/event/using-behavioral-insights-and-experimentation-to-prevent-app-fraud/), 10/02/2021 | Randomized online intervention evaluation; warning/action UX design | Summary/event page, not replicated or full paper; hypothetical payments |
| R46 | [Google Research, Towards a science of scaling agent systems](https://www.research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/), 28/01/2026 | 180 configurations; centralized agents helped parallel Finance-Agent, tested multi-agent worse for sequential PlanCraft | Research blog, task/model-specific, not APP benchmark |
| R47 | [Cemri et al., Why Do Multi-Agent LLM Systems Fail?](https://arxiv.org/abs/2503.13657), initial preprint 17/03/2025 | 14 failure modes grouped into design, coordination, verification/termination | Abstract version; no claim exact framework/sample counts across revisions |
| R48 | [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/) | Agent-specific threat categories mapped in §15.5 | Community risk guidance, not security certification |
| R49 | [Lakkaraju et al., Selective Labels Problem](https://pmc.ncbi.nlm.nih.gov/articles/PMC5958915/), KDD 2017 | Decisions affect observable labels; motivates selection-aware evaluation | General statistical issue, no proof sampling fixes all APP bias |
| R50 | [Anthropic multi-agent research system](https://www.anthropic.com/research/multi-agent-research-system), 13/06/2025 | Orchestrator-worker and token/cost trade-offs | Engineering experience in research tasks; not fraud quality or cost |
| R51 | [IEEE-CIS Fraud Detection competition data](https://www.kaggle.com/c/ieee-fraud-detection/data), 2019 competition | Transaction/identity tables with missing identities and relative time; optional tabular benchmark | Access/license/rules pending, e-commerce fraud not APP |
| R52 | [LangGraph workflows and agents documentation](https://docs.langchain.com/oss/python/langgraph/workflows-agents) | Workflow vs agent, persistence, orchestrator/parallel patterns | Docs checked; exact release/API/dependency/license verify at implementation |
| R53 | [Yao et al., tau-bench](https://arxiv.org/abs/2406.12045), 17/06/2024 initial preprint | Repeated-run consistency and tool/policy task evaluation, pass^k inspiration | Not fraud benchmark; implement domain-specific rubric |
| R54 | [W3C WCAG 2 overview](https://www.w3.org/WAI/standards-guidelines/wcag/) | WCAG 2.2 testable accessibility criteria | Target AA, no conformance claim before audit |
| R55 | [Luật 91/2025/QH15](https://vanban.chinhphu.vn/?classid=1&docid=214590&pageid=27160&typegroupid=), ban hành 26/06/2025, hiệu lực 01/01/2026 | Personal data law discovery | Registry metadata only, full legal review required |
| R56 | [Nghị định 356/2025/NĐ-CP](https://vanban.chinhphu.vn/?docid=216387&pageid=27160), ban hành 31/12/2025, hiệu lực 01/01/2026 | Implementing personal data law discovery | Metadata only |
| R57 | [Nghị định 52/2024/NĐ-CP](https://vanban.chinhphu.vn/?classid=1&docid=210262&orggroupid=2&pageid=27160), hiệu lực 01/07/2024 | Non-cash payment legal discovery | Metadata only |
| R58 | [Nghị định 436/2026/NĐ-CP (amendment)](https://vanban.chinhphu.vn/?classid=1&docid=220546&pageid=27160&typegroupid=4), ban hành 05/12/2026, hiệu lực 01/03/2027 | Future-effective amendment to NĐ52; check effective rules at pilot date | Metadata only, not yet in effect as of 13/12/2026 |

### A15.1a Sources from v1.3 Deep Research review (integrated in v1.3.1)

The review reported desk-level inspection of public docs/README/indexed source, not runtime validation; this revision carries those sources forward without independently rerunning research or asserting repo compatibility/license clearance. Pin commit/release, verify license and run relevant tests before any code reuse. Use standards and patterns, not external fraud labels, vendor benchmarks or financial authority.

| Ref | Reference | Reuse / adapt / build decision | Limit |
|---|---|---|---|
| R59 | [RFC 9457 Problem Details](https://www.rfc-editor.org/rfc/rfc9457.html) | REUSE common error contract A3.2 | Sentinel extensions/domain statuses owned locally |
| R60 | [CloudEvents spec](https://github.com/cloudevents/spec), [v1.0.2 core](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) | ADAPT envelope mapping A2.4 | No global ordering or exactly-once guarantee; not native conformance claim |
| R61 | [Y-sebaei/double-entry-ledger](https://github.com/Y-sebaei/double-entry-ledger) | ADAPT append-only ledger, idempotency fingerprint, concurrency/property/outbox tests WP02/12 | Small reference, no Sentinel auth/tenancy/epoch semantics; build core ourselves |
| R62 | [i-hridaysaha/fraud-detection-platform](https://github.com/i-hridaysaha/fraud-detection-platform) | ADAPT point-in-time parity, leakage and gated retrain test patterns WP03/13 | IEEE-CIS task differs from APP; no direct model reuse |
| R63 | [Chrisolande/CounterFraud-GNN](https://github.com/Chrisolande/CounterFraud-GNN) | ADAPT temporal GNN research/test ideas WP07 | No proof wins against B3/B3a; verify rights/runtime before use |
| R64 | [OpenFGA sample stores](https://github.com/openfga/sample-stores), [Spring Boot starter](https://github.com/openfga/spring-boot-starter) | ADAPT model-test discipline for multi-tenant/ReBAC/temporal grants | Keep Spring Security + domain checks first; runtime adoption only ADR |
| R65 | [LangGraph](https://github.com/langchain-ai/langgraph), [persistence docs](https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/persistence.mdx) | ADAPT durable typed workflow/checkpoint/HITL WP09 | Checkpoint never case/payment authority, reauthorize scope on resume |
| R66 | [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework), [GenAI profile](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-generative-artificial-intelligence) | ADAPT governance/measurement/release evidence | Voluntary framework, no regulatory certification |
| R67 | [OWASP agentic applications 2026](https://genai.owasp.org/agentic-applications-2026/), [tool misuse](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/) | REUSE threat checklist; build typed gateway and default-deny policy | Security guidance, not proof of security |
| R68 | [OpenAPI 3.1](https://spec.openapis.org/oas/v3.1) | KEEP 3.1.x; no forced upgrade | Check pinned tooling and schema compatibility |
| R69 | [RFC 8785 JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785.html) | New design reference for deterministic request/envelope hashing | Added during revision; not separately checked in review; verify implementation and vectors at Gate A |

Build/domain-own: payment authority, intent state machine, ledger/reconciliation, epoch fencing, evidence binding and scoped review grants. Adapt reference patterns for generic orchestration, event envelope, access-control tests, temporal features and evaluation. No mandatory Feast/OPA/OpenFGA runtime/Kubernetes or new microservice just to match external architecture. No code copied as part of this spec revision.

### A15.2 Inherited reference verification

Rechecked R4 (MoMo report page), R9 (Hertha official summary, simulated numbers), R10 (Aurora project official page), R11 (BRIGHT arXiv abstract), R13 (IBM AML-Data README/license distinction), R20 (GADBench NeurIPS abstract: 29 models/10 datasets, static node task). R2's general capability is supported by R35 help page but exact R2 page was not independently reopened. Other inherited R1–R32 entries are preserved as historical/candidate source references, not all independently verified in v1.3; notably R3/R5/R6 exact statistics, R19 license/provenance, R26/R27 paper/task metadata and R30/R31 effect sizes require verification before quoting or implementing. No claim literature review is exhaustive. Research-derived numbers are source-specific and do not appear as achieved Sentinel metrics.

### A15.3 Open decisions, blockers and evidence required

| Open issue | Default / decision rule | What would close it |
|---|---|---|
| Real APP data + paired evidence | Synthetic APP and separate licensed external tasks; no invented dataset | Authorized institution partner and independently governed ground truth |
| Actual prevalence, user adherence, analyst capacity, willingness to pay | Sensitivity parameters and task hypotheses | Consent-based study, partner discovery and real measured outcomes |
| Model winner, graph architecture, evidence coverage, multi-agent default | Run B/AG/M/P suites; strongest safe candidate, not assumed GNN/MAS winner | Frozen benchmark, CI, cost/reliability and review approval |
| Agent provider/model/compute budget | Framework candidate LangGraph; deterministic/mocked test fallback; real provider optional configuration but measured agent benchmark mandatory | Verified provider terms/weights, hardware and actual measured eval |
| Review TTL/SLA, FPR and cost thresholds | Proposed sandbox targets only; pre-register on validation before final test | Baseline measurement and approved ADR |
| Legal/privacy, cross-PSP scope, reimbursement and production operations | No real pilot; synthetic-only isolation | Counsel + authorized partner, security and risk approvals, operational contracts |
| Visual design | Not specified here; follow separately approved DESIGN.md if any | User/analyst task validation and approved visual artifact |
| External datasets/source rights | Verify license/provenance, exclude unclear material | Data card and acceptance by owner |
| Human evaluation independence | Prefer independent adjudicators; proxy-only if unavailable | Blinded/counterbalanced actual study and disclosure |
| Real benchmark execution | Not run in this document | Actual code, manifests, test artifacts; negative and blocked outcomes recorded |

**Final decision:** Build full sandbox product with two customer-facing journeys (prevention/incident support and investigation workspace), deterministic money authority, verified data, temporal graph features, bounded multi-agent research and evidence-driven promotion. Never substitute benchmark plans for results, and never let sophistication of a model or the number of agents override customer benefit, financial correctness, or user rights.


## A16. Deep Research review closure register (v1.3.1)

**Review baseline:** v1.3, AMBER for full implementation readiness; RED/BLOCKED real pilot. All 18 findings (6 RC-P0, 6 RC-P1, 4 RC-P2, 2 RC-P3) incorporated as design-level changes. `SPECIFIED` means text contract/decision updated, not runtime defect fixed. Verification status for every row is NOT_RUN; Gate A–E required. No codebase, actual migrations/OpenAPI files or benchmark evidence were supplied. Sources from review are A15.1a; no repositories executed.

| Review finding | Design resolution / canonical section | Acceptance test / WP / gate | Status |
|---|---|---|---|
| RC-P0-01 Decision contract mismatch | DEC-INV-01 §12.2a + A2.1 + event projection A2.4; nullable action matrix, required controls/authority epochs/hash, immutable persistence | RC-T01 shared Java/Python/DB/OpenAPI vectors; invalid ALLOW+RETRY_REQUIRED, null expiry, stale/invalid refs; WP02/05 A/B | SPECIFIED; NOT_RUN |
| RC-P0-02 Balance truth ambiguity | Ledger entries sole truth; transactional `account_balance_snapshots`, sequence and reconciliation oracle §12.6/A2.1 | RC-T02 property/concurrency, 32 confirms, overspend, corrupt/stale cache blocks writes; WP02/12 B | SPECIFIED; NOT_RUN |
| RC-P0-03 Idempotency gaps | A3.3 canonical fingerprint, stable client_reference, atomic effect/result, 7d response and ledger-lifetime tombstone | RC-T03 replay/same key different body/lease loss/timeout/expiry/changed permissions; WP02/10 A/B | SPECIFIED; NOT_RUN |
| RC-P0-04 Cross-store tenant isolation | TENANCY-INV-01 A7.1a, A2/15 | RC-T04 same UUID across tenants for PG/Redis/Neo4j/object/vector/Kafka/checkpoint, ACL revoke mid-run; WP04/09/14 A/D/E | SPECIFIED; NOT_RUN |
| RC-P0-05 Canonical executable state contract | SM-INV-01 A1.5a registry seed, guard/lock/event/error/replay mapping, explicit REOPENED route | RC-T05 generated matrix/property/race tests, remaining substates and adapter map required at A; WP02/08/11/12 A/B | SPECIFIED; NOT_RUN |
| RC-P0-06 Cross-artifact privacy deletion | PRIV-INV-01 A7.2b deletion matrix, lifecycle and restore journal | RC-T06 evidence/vector/graph/model/checkpoint deletion, backup restore and no stale authorization; WP03/04/09/12/14 A/E | SPECIFIED; NOT_RUN |
| RC-P1-01 HTTP problem contract | RFC 9457 A3.2, errors distinct from risk actions; 412/428, retry guidance | RC-T07 HTTP/DTO fixtures, no PII, 2xx DENY vs transport error; WP02/10 A | SPECIFIED; NOT_RUN |
| RC-P1-02 Event governance/ordering | A2.3–4 native + CloudEvents map; tenant+transfer and per-account ordered ledger changes; compatibility/replay | RC-T08 old/new reader, v2 rollout, sequence gap, relay crash/replay; WP02/03/12 A/B | SPECIFIED; NOT_RUN |
| RC-P1-03 Duplicate report association | Remove reports.case_id; junction authority §12.7/A2.1 | RC-T09 impossible contradictory FK/junction, projection rebuild; WP08 A/B | SPECIFIED; NOT_RUN |
| RC-P1-04 Agent trust boundary | AG-TRUST-01 §15.5, default-deny gateway/egress + A7.1a | RC-T10 inert prompt-injection sources, tool denial, no leaks/writes, abstain; WP09 D | SPECIFIED; NOT_RUN |
| RC-P1-05 Audit guarantees | A2.1/A8.2 append-only access-controlled; no hash-chain/tamper-evidence claim; retention | RC-T11 app UPDATE/DELETE denied, restore continuity, purge audit; WP14 E | SPECIFIED; NOT_RUN |
| RC-P1-06 Observability | OBS-INV-01 A8.2 SLO/runbook map, required trace fields | RC-T12 end-to-end trace and no raw PII, alert/runbook coverage; WP14 E | SPECIFIED; NOT_RUN |
| RC-P2-01 Funds changed during HOLD | §12.3/A3.2 explicit INSUFFICIENT_FUNDS_AFTER_REVIEW, invalidate old grant and retry/expiry | RC-T13 funds spent elsewhere, no post or fraud accusation, new evaluation; WP02/10/11 B | SPECIFIED; NOT_RUN |
| RC-P2-02 Freeze workload | §16.6 manifest schema/hardware/mixed/cold/fault and failures in denominator | RC-T14 comparator hash check and no excluded errors; WP13/14 C/E | SPECIFIED; NOT_RUN |
| RC-P2-03 Statistical human/MAS gate | §16.4a pre-registration, adjudication, paired CI/NI, PROXY_ONLY | RC-T15 blinded rubric, fixed plan, power/precision, report disagreement/unknowns; WP09/13/15 D/E | SPECIFIED; NOT_RUN |
| RC-P2-04 Unit economics | §16.6 cost per 1k attempts/reviewed/correct case, failed costs and sensitivity | RC-T16 complete cost denominators, sensitivity and no real ROI; WP13/15 E | SPECIFIED; NOT_RUN |
| RC-P3-01 OpenAPI upgrade churn | Keep 3.1.x A3/A2.4; upgrade only ADR | RC-T17 pinned tooling/generation/validation; WP02 A | SPECIFIED; NOT_RUN |
| RC-P3-02 Duplicate spec hygiene | §18.1 canonical SPEC.md + generated contract index/hash, CI A9.4 | RC-T18 active duplicate/stale generated doc fails CI; WP01/14 A | SPECIFIED; NOT_RUN |

**Cross-cutting PO recommendation:** §18 evidence gates A–E plus separate pilot candidate, buyer discovery artifact, PROXY_ONLY workflow study, review capacity and frozen denominators. No feature cut, no WP renumber. Actual APP prevalence, real operator productivity, calibration, graph/MAS winner, ROI, exact hardware, provider/data licensing and visual design remain open (A15.3). Decisions made in this revision without external approval: operational status enum, transactionally derived balance and per-account sequence, 7-day replay/backup retention, 24-hour retry horizon, 30-second lease, native CloudEvents adapter, RFC 9457 and ETag/If-Match, append-only rather than cryptographic audit, kappa starting target, lock order and five evidence gates. All are proposed sandbox defaults to validate, not verified bank standards or measured performance. Further implementation must materialize executable contracts and test them before claiming Gate A. Full scope remains end-to-end; no real pilot or production readiness claim.


## WP01 contract amendments (sandbox, Gate A)

The changes in this active edition and the versioned registries under contracts/ resolve K1–K7. Archived editions under docs/ have no runtime authority. References to historical readiness describe the upstream revision. See docs/release-gates.md for executable evidence.

1. Internal Risk access and partner advisory use distinct operations, credentials and projections. Neither advisory is payment authority.
2. Split consented bind and revoke commands. Both increment intent_version, invalidate the old decision and grant atomically and preserve the original HOLD deadline. Never start deletion for bind.
3. A distinct Risk Approver attests to an immutable version and checksum. Only that exact approved digest may enter canary and activate. Rollback installs an approved compatible prior digest as a new activation revision and increments authority epoch.
4. Only persisted retry results have null action in a successful HTTP response. No storage means 503 and authoritative status lookup. A timeout alone never allows payment.
5. Warning acknowledgment records one scoped control completion. It cannot confirm a payment. Confirm requires fresh matching controls and an unspent nonce.
6. Deletion access is fenced at acceptance. Owner status survives removal, independently authorized. Online completion does not establish backup expiry.
7. The A1.5a seed plus contracts/state-machines/transitions.yaml define the complete transition set. The adapter registry binds operations, worker identities, guard facts, locks and errors. Reject undefined state-command pairs. Composite commands run under the union of required locks in A1.5a global order. Use created_at and a unique id as cursor tie breaker. Partition keys use UTF-8 JSON arrays [tenant_id, key] without whitespace. Amend contracts and regenerate the index together.

## Review 1

**Bổ sung ngày 16/12/2026 trước WP02.** Giữ nguyên ID, phạm vi P0/P1, các challenger bắt buộc, K1–K7 và điều kiện §18.2. Phần này bổ sung §7, §11, §14–17, A3 và A7. Các con số về hiệu quả, chi phí và cỡ mẫu trong [kế hoạch kiểm chứng](docs/plan/06-pre-wp02.md) là giả định cần khóa trước thử nghiệm. [Đối chiếu nguồn](docs/plan/07-sources.md) tách bằng chứng bên ngoài khỏi kết quả của Sentinel.

1. **Giá trị cần chứng minh.** Ưu tiên đo phần lừa đảo chuyển tiền do chính người trả bị thao túng (APP) còn lọt qua kiểm soát của host. So sánh luồng hiện hành, luồng có xác minh độc lập đơn giản và cùng luồng có ngữ cảnh hợp lệ. Luôn giữ bảo vệ bắt buộc và đường không cung cấp bằng chứng. Chấm riêng khả năng điều tra, sửa sai và giá trị của bộ kiểm định. Shadow chỉ đánh giá tích hợp và khác biệt quyết định, không ước lượng tác động hành vi.
2. **Hợp đồng đối tác.** Dùng [một định nghĩa](contracts/model-schemas/assessment-id.schema.json) cho PartnerDecision.assessment_id, id của GET /integrations/assessments/{id} và Outcome.assessment_id. Chuỗi ASCII phân biệt hoa thường, 1–128 ký tự chữ, số hoặc `_ . : -` (không có khoảng trắng), loại hai chuỗi `.` và `..`. So sánh chính xác sau giải mã đường dẫn một lần. Xác minh quyền theo tenant và host trước khi tra hoặc ghi phản hồi. Giữ nguyên tập trường đóng. Không suy quyền thanh toán, gắn bằng chứng hoặc nhãn thật từ mã này.
3. **Dữ liệu và thử nghiệm.** Đếm mỗi ý định đủ điều kiện một lần kể cả thiếu bằng chứng, lỗi và thử lại. Chỉ dùng dữ liệu đã xảy ra và đã biết khi chấm. Outcome là quan sát. Nhãn APP, kết quả ghi sổ, thiệt hại, thu hồi và điều chỉnh phải có nguồn, phiên bản và mốc chín riêng. Khóa trước quần thể, cơ chế lấy mẫu xác minh cả hai phía, cụm, lực thống kê, đối chứng, giới hạn ma sát và quy tắc nâng phiên bản. Thiếu quyền thì chặn phép thử, thiếu lực thì kết luận chưa rõ. Cả hai đều không cho phép nâng phiên bản.
4. **Tác động và quyền triển khai.** Tách hiệu quả mô hình khỏi tác động người dùng và giá trị ròng của bên chịu chi phí. Báo cả thiệt hại còn lại, chuyển lại, chi phí cơ hội, tải duyệt và sai số. Kết quả mô phỏng không xác nhận lợi ích tiền thật. Trước mọi xử lý dữ liệu thật phải xác định vai trò, căn cứ, phạm vi AI hỗ trợ hoặc tự động, quyền can thiệp và trách nhiệm theo từng dịch vụ tại Việt Nam. Gate E chỉ kết thúc sandbox. Mọi bước với đối tác thật cần quyết định độc lập theo §18.2.
