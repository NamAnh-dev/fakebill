# Đọc trước – FakeBill Check

Đọc theo thứ tự: `vn_money.py` → `vietqr.py` → `checks.py` → `ela.py` → `app/streamlit_app.py`. Khoảng 40 phút.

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
