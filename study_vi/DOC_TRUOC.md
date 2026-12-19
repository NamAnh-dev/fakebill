# Đọc trước – FakeBill Check

**Phần mới (FakeBill v2, đối soát):** đọc mục 0 trước. Đọc theo thứ tự: `order_code.py` → `bank_notifications.py`
→ `reconcile.py` → `ledger.py` → `app/api.py` → `evaluate_reconcile.py`. Khoảng 45 phút.

**Phần cũ (soi bill):** `vn_money.py` → `vietqr.py` → `checks.py` → `ela.py` → `app/streamlit_app.py`. Khoảng 40 phút.

---

## 0. FakeBill v2: đối soát tiền thật

### 0.1. Đổi bài toán, không chỉ đổi model

Câu hỏi cũ: "bill này thật hay giả?". Câu hỏi mới: "tiền của đơn này đã về chưa?". Câu hỏi mới **trả lời chắc chắn
được** bằng bản ghi của ngân hàng, câu hỏi cũ thì không (bill AI tạo khớp hoàn toàn). Trong phỏng vấn, đây là
ví dụ của tư duy sản phẩm: trước khi làm model tốt hơn, hỏi xem có dữ liệu nào trả lời thẳng câu hỏi không.

### 0.2. Ký tự kiểm tra (Luhn mod N)

Đi từ phải sang trái, nhân đôi giá trị ký tự thứ 1, 3, 5...; nếu kết quả ≥ N thì cộng "hai chữ số" của nó trong hệ
cơ số N (`addend // n + addend % n`); ký tự kiểm tra làm tổng chia hết cho N. Vì sao bắt được mọi lỗi sai một ký
tự? Phép "nhân đôi rồi cộng chữ số" biến hai ký tự khác nhau thành hai giá trị khác nhau (khi N chẵn), nên đổi một
ký tự thì tổng đổi một lượng không chia hết cho N, và không thể vẫn chia hết. Test thử mọi vị trí × mọi ký tự. Đảo hai ký tự cạnh
nhau: một ký tự bị nhân đôi, ký tự kia không, nên tổng thường đổi (đo được 99,78%; vài cặp đặc biệt thì không).

### 0.3. Ba thói quen của hệ thống xử lý tiền

1. **Idempotent:** cùng một thông báo đến hai lần thì kết quả như một lần. Ở đây: mã giao dịch là `PRIMARY KEY`.
2. **Mặc định an toàn:** không chắc thì không làm gì nguy hiểm (không ghi tiền theo số tiền, API chưa có khoá thì
   từ chối hết).
3. **Người duyệt cho phần khó:** hàng chờ kiểm tra tay kèm gợi ý. Máy làm phần chắc chắn, người làm phần mơ hồ.

### 0.4. Đo khi chưa có dữ liệu thật

Không có dữ liệu thật thì mô phỏng, nhưng phải nói rõ mô phỏng đo được gì: nó kiểm tra code giữ đúng quy tắc trong
mọi ca khó và so các cách làm với nhau; nó **không** cho biết tỉ lệ ngoài đời. Seed 0 là bộ dev (đã nhìn khi sửa
cách xếp gợi ý), seed 1–2 là bộ test, giống train / validation / test.

### 0.5. Một thử nghiệm thất bại cũng là kết quả

`experiment_image_hash.py`: perceptual hash không phân biệt được hai bill khác nhau cùng mẫu với một bill bị nén
lại. Ghi lại thất bại (kèm số liệu) giúp người đọc tin các con số khác, và tránh người sau làm lại.

### 0.6. Bài tập

1. Đổi `MEMO_LIMIT` trong `simulate_orders.py` thành 15 rồi chạy lại đo. Tỉ lệ tự xác nhận đổi thế nào? Vì sao?
2. Viết test: khách chuyển 3 lần cho một đơn, lần cuối dư 1.000đ. Trạng thái đơn phải là gì?
3. Gọi API bằng `curl` hoặc `httpx` khi chạy uvicorn: thử gửi webhook không có khoá, xem mã lỗi trả về.

### 0.7. Câu hỏi phỏng vấn có thể gặp

- *Sao không train model phát hiện bill do AI tạo?* Model như vậy chạy đua với công cụ tạo ảnh và luôn có báo
  nhầm; bản ghi ngân hàng trả lời thẳng câu hỏi "tiền về chưa" mà không cần đoán.
- *Thông báo đến hai lần thì sao?* Mã giao dịch là khoá chính, lần hai bị bỏ qua; có test riêng cho việc này.
- *Ai cũng gửi được "tiền về" vào webhook à?* Không, cần khoá; ngoài đời nên dùng chữ ký của dịch vụ webhook.
- *Hàng chờ kiểm tra tay có làm chậm shop không?* Có, khoảng 13–15% đơn trong mô phỏng. Đó là cái giá để giao
  nhầm bằng 0; quét QR giúp giảm phần này vì khách không phải gõ mã.

---

## 1. Ý tưởng chính: tìm MÂU THUẪN, không đoán "thật / giả"

Không có model nào nhìn ảnh mà biết chắc biên lai thật hay giả. Nhưng biên lai bị sửa vội thường **tự mâu thuẫn**:
số tiền bằng số khác bằng chữ, chuyển tới tài khoản khác, thời gian ở tương lai... Mỗi mâu thuẫn là một bằng chứng có điểm.
Cùng kiểu thiết kế với "điều tra viên" của Scam Hunter.

## 2. Đọc số bằng chữ (`parse_amount_words`)

Đi từ trái sang phải với 3 biến: `digit` (chữ số vừa đọc), `group` (phần dưới 1.000), `total` (đã chốt).
Thử tự tay với "Hai trăm năm mươi nghìn":

| Từ | digit | group | total |
| --- | ---: | ---: | ---: |
| hai | 2 | 0 | 0 |
| trăm | 0 | 200 | 0 |
| năm | 5 | 200 | 0 |
| mươi | 0 | 250 | 0 |
| nghìn | 0 | 0 | 250.000 |

Chú ý "tỷ" khác "nghìn/triệu": tỷ nhân với **tất cả** phần đứng trước ("một nghìn tỷ").

## 3. VietQR và CRC

Chuỗi QR là các ô Tag–Length–Value. CRC ở cuối giống "chữ ký": tính lại từ phần đứng trước, nếu khác
nghĩa là chuỗi đã bị sửa. Test `test_crc_matches_standard_check_value` đối chiếu với giá trị chuẩn
của thuật toán (`"123456789"` → `29B1`). Đây là cách kiểm tra mình cài thuật toán đúng.

## 4. ELA

Lưu lại ảnh JPEG ở chất lượng 90 rồi lấy hiệu với ảnh gốc. Vùng đã bị nén nhiều lần thay đổi ít, vùng mới dán
thay đổi nhiều. `suspicious_cells` chia ảnh thành lưới 8×8 và so mỗi ô với **trung vị**, vì trung vị không bị
vài ô bị sửa kéo lệch. Trọng số ELA thấp (+1), vì phương pháp này hay báo nhầm.

## 5. Một lỗi đã gặp khi viết test giao diện

Test điền nhầm ô vì Streamlit xếp các ô **theo cột** (hết cột trái rồi mới tới cột phải), không theo thứ tự
trong code. Cách sửa: đặt `key` cho từng ô và tìm ô theo `key`. Bài học: test nên tìm phần tử theo **tên**,
không theo **vị trí**.

## 6. OCR: ba bài học

1. **Môi trường riêng (`.venv`).** EasyOCR cần OpenCV bản "headless", Hand Magic cần bản có cửa sổ.
   Cài chung một chỗ thì project này phá project kia. Mỗi project một `.venv` là thói quen chuẩn.
2. **Bộ dev và bộ test, giống train / validation / test.** Mình xem lỗi và sửa code trên ảnh seed 0,
   rồi báo cáo bằng ảnh seed 1 chưa từng nhìn. Bộ dev lên 58%, bộ test 68%: nếu chỉ đo trên bộ dev thì
   không biết con số có thật không.
3. **Không chắc thì nói "không đọc được", đừng đoán.** Trước khi sửa, từ OCR đọc hỏng bị bỏ qua nên ra
   một số tiền SAI, và app báo "biên lai bị sửa" với 33% ảnh hoàn toàn bình thường. Trong bài toán chống
   gian lận, nghi oan khách thật cũng là một lỗi nặng.

Đọc `group_rows` và `label_view` trong `src/extract.py`. Mẹo `strip_accents` giữ nguyên độ dài chuỗi:
nhờ vậy vị trí tìm được trên chuỗi không dấu dùng được luôn trên chuỗi gốc.

Một lỗi nữa tìm ra khi chạy thử app thật: ELA báo 27 ô bất thường trên ảnh chữ **chưa sửa gì**, vì ô có chữ
bị so với ô nền trắng. Test cũ dùng ảnh có hoạ tiết nên không bắt được. Bài học: dữ liệu test phải **giống
dữ liệu thật** (ở đây là ảnh nền trắng + chữ).

---

## 7. Bài tập nhỏ

1. Thêm công cụ `check_message`: so nội dung chuyển khoản trên biên lai với mã đơn hàng bạn yêu cầu.
2. Viết thêm 3 test cho `parse_amount_words` với số bạn tự nghĩ (ví dụ "chín mươi chín nghìn chín trăm").
3. Thử ELA trên một ảnh bạn tự chụp rồi tự sửa bằng Paint. Bản đồ có sáng đúng chỗ không? Lưu ảnh PNG thì sao?

## 8. Câu hỏi phỏng vấn có thể gặp

- *Sao không train model phân loại ảnh thật / giả?* Chưa có dữ liệu, và model như vậy khó giải thích.
  Kiểm tra mâu thuẫn thì giải thích được từng kết luận, và không cần dữ liệu để bắt đầu.
- *OCR của em chính xác bao nhiêu?* Trên ảnh chữ tổng hợp: 68% ảnh đúng cả 5 trường, số tiền đúng 93%,
  và quan trọng hơn là 0% báo nhầm. Em chưa đo trên biên lai thật nên không dám nói con số ngoài đời.
- *Hệ thống của em có thể bị qua mặt không?* Có. Sửa cả số lẫn chữ cho khớp thì qua được kiểm tra số tiền.
  Vì vậy app luôn nhắc mở app ngân hàng: kiểm tra biên lai chỉ giúp phát hiện sớm các trường hợp sửa vội.
