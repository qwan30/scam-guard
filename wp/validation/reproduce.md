# Chạy lại và đọc kết quả

Dùng Python 3.12 trong môi trường có các gói đã khóa, JDK 21, Maven, Chrome và Docker. Chạy ở thư mục gốc. Chỉ dùng PostgreSQL và Kafka tạm do các bộ thử tạo ra. Tách riêng thư mục kết quả mỗi lần. Lệnh Maven ngoại tuyến yêu cầu bộ nhớ đệm đã có phụ thuộc. Các bài chạy gốc dùng Windows, Python 3.12.10, PostgreSQL 16.13, Core chạy nội bộ và các danh tính tổng hợp.

## Kiểm chứng có thể lặp lại

```powershell
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONUTF8 = '1'
$env:JAVA_TOOL_OPTIONS = '-Xms32m -Xmx256m -XX:+UseSerialGC -XX:ActiveProcessorCount=4 -XX:TieredStopAtLevel=1'
python -Bu gate_a.py
if ($LASTEXITCODE) { throw 'Gate A' }
python -Bu -m pytest -q tests/contract services/protect pipeline research simulator --tb=short
if ($LASTEXITCODE) { throw 'Python' }
mvn -o -B -ntp -f tests/db/pom.xml org.apache.maven.plugins:maven-dependency-plugin:3.8.1:copy-dependencies
if ($LASTEXITCODE) { throw 'DB' }
mvn -o -B -ntp -f services/core/pom.xml package
if ($LASTEXITCODE) { throw 'Core' }
New-Item -ItemType Directory -Force build | Out-Null
foreach ($case in 'payee/run_payee','wallet/run_protect_payee','wallet/run_protect','wallet/run_grant_race','wallet/run','wallet/run_reconcile','wallet/run_k4','wallet/run_demo_checks','wallet/run_tags','cases/run_review','wallet/run_policy','wallet/run_capacity_probe','wallet/run_reports','wallet/run_protect_funds','wallet/run_balance_fences') {
    python -Bu "tests/$case.py"
    if ($LASTEXITCODE) { throw $case }
}
python -Bu -m pipeline.stream.support_check --payees
if ($LASTEXITCODE) { throw 'Payee events' }
python -Bu -m pipeline.stream.check
if ($LASTEXITCODE) { throw 'Relay' }
python -Bu -m pipeline.stream.core_check
if ($LASTEXITCODE) { throw 'Core events' }
```

Dùng checkout sạch cho Gate A. Bài thử tải ghi `build/create-probe.json`, thời gian phụ thuộc môi trường. Lần V52 dùng giới hạn 2 CPU. Các ca bổ sung dùng [hướng dẫn kiểm tra tiếng Việt](scenarios.md) và [bộ dữ liệu](data.md). Kiểm thử nâng cấp cũ dùng cấu trúc V27 đóng gói từ commit `b54e0f7` tại `build/pre-v28`, gồm services/core, contracts và tests/wallet/seed.sql.

## Dữ liệu và mô hình

Sau khi tạo và kiểm tra seed 52 theo [data.md](data.md), chỉ cung cấp thư mục development cho bước huấn luyện. Dùng bản `28a2115` để đối chiếu chính xác chương trình chấm điểm và bản đã sửa Java để chạy đối chiếu hai ngôn ngữ. Giữ nguyên bộ đề đã dùng, không mở lại nhãn. Chạy từ cùng thư mục gốc, thay đường dẫn đầu vào nếu cần.

```powershell
$dev = 'D:/sg-v52-quality-private/replay/development'
$pin = '66801abe382a1543822bcc6d86de84a0bb0bf59f742a0eababeb21ce1bb04ecc'
$models = 'build/replay-models'
python -Bu -m pipeline.risk.development $dev $pin $models --seed 137
if ($LASTEXITCODE) { throw 'Fit' }
$mpin = (Get-FileHash "$models/manifest.json").Hash.ToLowerInvariant()
if ($mpin -ne (Get-FileHash wp/validation/models.json).Hash.ToLowerInvariant()) { throw 'Different model manifest' }
python -Bu tests/risk/parity.py $dev $models $mpin
if ($LASTEXITCODE) { throw 'Parity' }
python -Bu tests/risk/run_shadow.py $models $mpin
if ($LASTEXITCODE) { throw 'Shadow' }
python -Bu -m research.diagnostics $dev $pin --seed 137
if ($LASTEXITCODE) { throw 'Diagnostics' }
python -Bu -m research.value
if ($LASTEXITCODE) { throw 'Economics' }
```

Bộ giữ kín có một quy trình riêng. Đối với **nghiên cứu mới**, chốt lại giả thuyết, phép đo, seed và kế hoạch trước khi sinh đề. Người giữ đề độc lập làm theo [hướng dẫn](../../research/heldout/README.md). Họ chỉ chuyển tệp ca công khai và hai mã băm. Bên dự đoán dùng `python -m research.challenge --help` để đóng băng dự đoán, chuyển mã băm qua kênh độc lập. Người giữ đề so khớp mã nguồn, danh tính và độ tách biệt, rồi chạy `python -m research.assessment --help` để xem tham số. Lệnh chấm kiểm lại ba mô hình và điểm từng ca, giữ chỗ cho báo cáo và ghi sổ một lượt mở trước khi gọi bộ đáp án. Nếu lỗi sau khi mở, đánh dấu nghiên cứu không hợp lệ. Không phát hành khóa, đầu vào chi tiết hay nhãn. Dữ liệu công bố ở đây chỉ đủ để đối chiếu số tổng hợp. Không coi lần sinh mới là lặp lại đúng bộ đề này.

## Lỗi đã tái hiện và kết quả sau sửa

| Ca | Trước | Sau |
|---|---|---|
| Thiếu dòng của profile lớn | `Actual message: 'development manifest'` | `9 passed in 42.10s` gồm từ chối đúng vì thiếu dữ liệu |
| Phân loại OTP và cọc | `[ERROR] Tests run: 6, Failures: 2, Errors: 0, Skipped: 0` | `[INFO] Tests run: 6, Failures: 0, Errors: 0, Skipped: 0` và `PASS paired receipts, rejected missing and blank input, unchanged payments` |
| Điểm sát ngưỡng | `expected: <0.04742587317756678> but was: <0.04742587317756679>`, B2 0.001, `Mismatched elements: 1 / 767675 (0.00013%)` | `PASS B2 767675 rows, scores and both operating points`. Java dùng cùng công thức logistic với SciPy. Điểm và ngưỡng Python giữ nguyên. |
| Quan sát nền khi danh bạ thay đổi | HTTP 409 `REEVALUATION_REQUIRED` ở ca cũ kỳ vọng 200 | `PASS isolated B0/B1/B2 shadow scoring, exact window inputs, missing device, payee withdrawal, replay, tenant and posting isolation`. Kiểm thử mới chứng minh quyết định cũ không còn khớp, 0 ghi sổ trước khi có quyết định mới. |
| Kiểm tra lịch sử | `WRN leaks found: 2` | `INF no leaks found`. Hai commit chứa cùng một UUID giả tại dòng 100 của test_bad_export. Reviewer kiểm tra cả hai. Đã sinh ID khi chạy và ghi đúng hai dấu vân tay cũ trong [.gitleaksignore](../../.gitleaksignore). Các tệp và commit mới vẫn được quét. |

Có lần khởi động Core quá hạn 3 giây trước khi kiểm tra cặp tư vấn. Lần chạy sau qua TLS thành công. Lần thử nâng cấp đầu chưa có bản V27. Sau khi dựng đúng bản cũ và nâng cấp, kiểm tra quyền và sổ cái đều đạt. Có lần đối chiếu bị dừng tại bước kiểm tra mã băm đầu vào. Lần dùng mã băm trực tiếp từ manifest mới được tính. Các lỗi chuẩn bị này nằm ngoài lượt chấm bộ độc lập.
