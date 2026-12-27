# Giá trị tăng thêm và giới hạn vận hành

**PROXY_ONLY · Chưa đủ căn cứ mở rộng.** [Đặc tả §16–17](../../SPEC.md) và [kế hoạch §4–5](../../docs/plan/06-pre-wp02.md) là nguồn giả định. Chạy `python -m research.value` từ gốc để đối chiếu [kết quả](value.json), kiểm bằng `python -m pytest -q research/test_value.py`. Chương trình dừng nếu mẫu sổ đã thay đổi hoặc có dữ liệu cần đối soát.

**measured** — [Sổ chi phí](../../contracts/benchmark/cost.csv) có tiêu đề và 0 dòng dữ liệu. Chi thực, chi lỗi, phần chưa phân bổ và tỷ lệ hoàn tất của người thật đều chưa biết (null). Không suy tỷ lệ APP, tác động cảnh báo hay tiền tiết kiệm từ mẫu phân loại cân bằng.

## Một triệu ý định đủ điều kiện mỗi tháng

**guess** — So với quy tắc hiện hành bỏ sót 50% APP, giả định phát hiện thêm D = số APP × 0,5 × độ phủ kịp thời × recall trong phần có ngữ cảnh. Nhân D với xác suất dừng tăng thêm, tỷ lệ không chuyển lại và mất mát mỗi ca sau thu hồi để ra V. Bên mua chỉ hưởng s × V theo phần tổn thất họ chịu. Không cộng bồi hoàn lần nữa.

**inferred** — Tiền tính bằng triệu đồng. Các hàng giữ cùng ngân sách để tách tác động của giả định lợi ích.

| Kịch bản | APP / phủ / recall | Dừng / chuyển lại / mất mỗi ca / s | D | V | Bên mua | Ròng |
|---|---|---|---:|---:|---:|---:|
| Thấp | 100 / 5% / 40% | 25% / 20% / 3 / 10% | 1 | 0,60 | 0,06 | −13,54 |
| Cơ sở | 500 / 10% / 60% | 50% / 20% / 5 / 20% | 15 | 30 | 6 | −7,60 |
| Cao | 1.000 / 20% / 60% | 60% / 10% / 8 / 30% | 60 | 259,20 | 77,76 | +64,16 |

Giả định chi 13,6 gồm xử lý 3 (tự chia 2,7 cho lần thành công và 0,3 cho lần lỗi, kể cả thử lại), tích hợp và bảo trì 4, duyệt 300 × 15.000 đồng, hỗ trợ 100 × 12.000 đồng và mất đóng góp 90 lệnh hợp lệ × 10.000 đồng. Nếu đúng 240/300 ca, tổng chi là 13.600 đồng/1.000 ý định, 45.333 đồng/ca duyệt và 56.667 đồng/ca đúng. Giữ lợi ích cơ sở, giảm nửa hoặc gấp đôi giá xử lý cho ròng −6,1 hoặc −10,6. Duyệt 150 hoặc 600 ca cho −5,35 hoặc −12,1. Cần đo lại chất lượng khi đổi tải.

Hòa vốn cơ sở cần s ≥45,33% hoặc độ phủ ≥22,67% khi chi giữ nguyên, hoặc giải phóng thêm 50,67 giờ thực sự thay thế được với 150.000 đồng/giờ. Trần tổng chi 6 đồng/ý định. Trừ chi phí bên mua còn giữ lại để ra trần phí dịch vụ. Chưa biết chi bán hàng và phục vụ, chưa định giá.

Khi đo, đối soát từng lần gọi kể cả lỗi, thử lại và hết giờ với hóa đơn và nhật ký. Ghi ngày giá, tiền tệ, cấu hình, CPU/GPU, RAM, token, lưu trữ, luồng, mạng, giờ người làm và người duyệt, chi dùng chung chưa phân bổ. Chỉ đánh dấu failed_cost_included khi đủ. Thiếu giá giữ null, giá xác nhận miễn phí ghi 0, mẫu số 0 trả null. Đếm ý định duy nhất ở mẫu số, mọi lần chạy ở tử số. Đối chiếu cùng kỳ, cùng tải, không cộng lại khoản đã gộp. Replay cùng cửa sổ phải trừ cả giá trị lọt thêm, tách HOLD chưa rõ và báo biên. Chỉ kết luận về tiền thực sau khi theo dõi thu hồi và chuyển lại.

## Năng lực duyệt độc lập với kịch bản tháng

**guess** — Mỗi yêu cầu là ý định mới, 100 APP/triệu, recall 80%, FPR 0,1%, chuyển duyệt 10% cảnh báo, 80% thời gian hữu dụng.

| Yêu cầu/giây | Phút/ca | Ca đến/giờ | Người tối thiểu trung bình | Tồn tăng/giờ với 4 người |
|---:|---:|---:|---:|---:|
| 100 | 6 | 38,88 | 5 | 6,88 |
| 200 | 6 | 77,75 | 10 | 45,75 |
| 400 | 6 | 155,51 | 20 | 123,51 |
| 200 | 12 | 77,75 | 20 | 61,75 |

**inferred** — Ở 200 yêu cầu/giây và 6 phút/ca, bốn người xử lý 32/777,53 cảnh báo mỗi giờ, trần khoảng 4,12%. Chưa chứng minh thời gian chờ. Phát lại theo phút cả đợt tăng tải và đổi ca, đo p95 chờ, ca già nhất và quá hạn theo ưu tiên. Nếu quá tải, dừng mở rộng và áp dụng phương án đã duyệt hoặc hết hạn an toàn. Không tự duyệt.

## Hoàn tất hợp lệ và kiểm chứng với người thật

**guess** — Với 10.000 ý định hợp lệ mỗi nhánh và đối chứng hoàn tất 9.500, ứng viên hoàn tất 9.490, 9.400 hoặc 9.300 tương ứng −0,1, −1 và −2 điểm %. Hai trường hợp cuối chạm hoặc vượt biên bất lợi. Trường hợp đầu vẫn cần cận dưới một phía 95% lớn hơn −1 điểm %. Đây là thử số học riêng, chưa có người tham gia.

Trước nghiên cứu được duyệt, khóa cửa sổ, nhóm và tiêu chí. Xin đồng ý và cho phép rút lui. Phân ngẫu nhiên theo người, giữ bảo vệ bắt buộc, so cảnh báo chung với cảnh báo theo ngữ cảnh trên tác vụ giả lập. Đếm hoàn tất trong hạn trên toàn bộ nhóm hợp lệ được gán, gồm cả người không mở cảnh báo. Tách bỏ nhầm, hết hạn, lỗi, kết quả thiếu và báo biên cho thiếu dữ liệu. Đo hiểu đúng, hành động tiếp theo, mỏi khi lặp, hỗ trợ, bàn phím và trình đọc màn hình. ALLOW thường không thêm bước. Mục tiêu thành công tác vụ ≥90%. Tính lại mốc 5.876 người có kết quả mỗi nhánh cho lực 80% theo cụm, rút lui và nhiều phép so sánh. Báo nhóm xấu nhất.

Điều tra viên xử lý cùng bộ ca theo thứ tự cân bằng. Đo toàn thời gian đọc, sửa, xác minh, duyệt và chi phí mỗi kết luận đúng. Hai người chấm độc lập, người thứ ba xử lý bất đồng hoặc giữ chưa rõ. Yêu cầu khoảng tin cậy ghép cặp hỗ trợ giảm trung vị thời gian ≥20%, độ đúng không giảm quá 2 điểm % và không có lỗi an toàn nghiêm trọng. Chưa đạt bằng chứng thì giữ đối chứng.
