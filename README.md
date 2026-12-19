# FakeBill Check 🧾 – soi biên lai chuyển khoản khách gửi

> Chiêu lừa "chuyển khoản rồi nhé" kèm ảnh biên lai đã sửa đang rất phổ biến với người bán online,
> chủ trọ, shipper. FakeBill kiểm tra các thông tin trên biên lai có **mâu thuẫn với nhau** không.
> Kết luận không bao giờ là "biên lai thật": cách chắc chắn duy nhất là mở app ngân hàng của bạn.

**In English:** FakeBill checks Vietnamese bank-transfer receipts for internal inconsistencies: amount in digits vs in words, receiver account vs your own VietQR code, time, transaction ID, plus Error Level Analysis for edited JPEGs. EasyOCR fills in the fields; on 60 synthetic test images 68.3% have all 5 fields correct and 0% get a false "amount mismatch" alert. Not yet evaluated on real receipts. The result is only a warning: always confirm in your banking app. Python, 61 tests.

**Trạng thái:** bản thứ hai, có **OCR đọc tự động** (EasyOCR, tiếng Việt), viết hoàn toàn bằng Python,
61 test, `ruff` không báo lỗi. Đã đo OCR trên ảnh chữ tổng hợp; **chưa đo trên ảnh biên lai thật**,
vì chưa có bộ dữ liệu public nào. Xem mục "Thu dữ liệu".

## Kết quả chính: OCR đọc tự động

Bấm **"Đọc tự động bằng OCR"**: app đọc ảnh, ghép các mảnh chữ thành dòng, tìm nhãn ("Số tiền", "Mã giao dịch"...)
rồi điền sẵn các ô. Người dùng **so lại với ảnh và sửa** trước khi bấm Kiểm tra.

Đo trên **60 ảnh chữ tổng hợp** (4 font, cỡ chữ 16–30, thu nhỏ 60–100%, nén JPEG 35–90). Ảnh chỉ là các dòng
"Nhãn: giá trị" trên nền trắng, không bắt chước giao diện ngân hàng nào. Kết quả trên bộ **test** (seed 1),
bộ ảnh chưa từng dùng để sửa code:

| Trường | Đọc đúng |
| --- | ---: |
| Số tiền (bằng số) | 93,3% |
| Số tiền (bằng chữ) | 86,7% |
| Tài khoản nhận | 81,7% |
| Mã giao dịch | 86,7% |
| Thời gian | 88,3% |
| **Đúng cả 5 trường** | **68,3%** |
| **Báo nhầm "số tiền không khớp" do OCR đọc sai** | **0%** |

Chữ nhỏ (dưới 16 px sau khi thu nhỏ) chỉ đúng cả 5 trường 41%, so với 84% với chữ vừa và lớn.
Chi tiết: [`reports/ocr_eval.md`](reports/ocr_eval.md).

### Đi từ 5% lên 68%: phân tích lỗi trên bộ "dev"

Lần đo đầu trên bộ dev (seed 0): **5%** ảnh đúng cả 5 trường, **33% ảnh bị báo nhầm** "số tiền không khớp".
Đọc từng ảnh sai thì thấy OCR đọc sai dấu tiếng Việt, và code chưa chịu được điều đó:

| Lỗi | Ví dụ OCR đọc | Cách sửa |
| --- | --- | --- |
| Nhãn sai dấu | "Số tiên", "Bẳng chữ", "Mã glao dịch", "Thởl gian" | Dò nhãn trên chữ **không dấu**, sửa "l/1" thành "i" |
| Giờ dùng dấu chấm | "17.51" | Chấp nhận "." chỉ trên dòng có ngày |
| Chữ số tiền hỏng | "trẳm", "hal", "trlệu", "mưd]" | So khớp không dấu; từ lạ nằm **giữa** đoạn số → trả về "không đọc được" |

Điểm quan trọng nhất là dòng cuối. Trước đây từ lạ bị **lặng lẽ bỏ qua**, nên đọc ra một số **sai**,
và app nghi oan khách hàng thật. Giờ không chắc thì nói "không đọc được", tỉ lệ báo nhầm về 0%.
Sau khi sửa, bộ dev đạt 58%; bộ test (chưa từng nhìn) đạt 68%.

### Ba phần kỹ thuật đáng chú ý

1. **Đọc số tiền bằng chữ tiếng Việt** (`src/vn_money.py`): xử lý "mốt", "lăm", "tư", "linh/lẻ", "ngàn/nghìn",
   "tỷ", chữ hoa, Unicode dạng tổ hợp. Ví dụ *"Một tỷ không trăm linh năm triệu"* → 1.005.000.000.
2. **Đọc mã VietQR** (`src/vietqr.py`): tách các ô TLV theo chuẩn EMVCo, kiểm tra **CRC-16/CCITT-FALSE**
   (đã đối chiếu với giá trị kiểm tra chuẩn `29B1`), lấy mã BIN ngân hàng và số tài khoản. Sửa dù chỉ 1 chữ số
   trong mã QR thì CRC sai ngay.
3. **ELA – soi dấu vết chỉnh ảnh** (`src/ela.py`): lưu lại ảnh JPEG rồi so sánh, vùng mới dán / gõ đè sẽ
   "sáng" hơn. Trên ảnh có hoạ tiết, ELA tìm đúng 4 ô lưới chứa vùng được dán. **Nhưng** trên ảnh chữ nền
   trắng (giống biên lai), ELA gần như **không phát hiện** được kiểu gõ đè số tiền. Vì vậy ELA chỉ được +1 điểm,
   và kiểm tra mâu thuẫn mới là phần chính.

## Cách hoạt động: kiểm tra những gì

| Công cụ | Dấu hiệu | Điểm |
| --- | --- | ---: |
| Số tiền bằng số và bằng chữ | Không khớp: kiểu sửa hay gặp nhất (sửa số to, quên dòng chữ) | +3 |
| Tài khoản nhận | Không phải tài khoản của bạn (so với mã VietQR của bạn) | +3 |
| Số tiền phải trả | Biên lai ghi ít hơn số tiền khách nợ | +3 |
| Thời gian | Ở tương lai: +3. Cũ hơn 1 ngày (có thể gửi lại biên lai cũ): +1 | +1 / +3 |
| Mã giao dịch | Không có mã giao dịch / mã tham chiếu | +1 |
| Dấu vết chỉnh ảnh (ELA) | Có vùng ảnh "sáng" bất thường (chỉ với ảnh JPEG) | +1 |
| Tài khoản nhận khớp | Đúng tài khoản của bạn (kể cả khi bị che "****6789") | −1 |

Tổng điểm từ 3 trở lên → **"Đáng ngờ"**. Thấp hơn → **"Chưa thấy mâu thuẫn"**, kèm lời nhắc kiểm tra trong app ngân hàng.

## Chạy thử

**Bản có OCR** (khuyên dùng). Cài trong môi trường Python riêng, vì EasyOCR cần OpenCV bản "headless",
sẽ làm hỏng OpenCV có cửa sổ mà Hand Magic dùng nếu cài chung:

```powershell
cd fakebill
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-ocr.txt
.venv\Scripts\python -m streamlit run app/streamlit_app.py
```

Lần đầu bấm OCR, EasyOCR tự tải model (khoảng 100 MB) về `~/.EasyOCR`. Mỗi ảnh mất khoảng 2 giây trên CPU.

**Bản không có OCR** (nhẹ, tự gõ các ô): `pip install -r requirements.txt` rồi `python -m streamlit run app/streamlit_app.py`.

Cách dùng app:

1. Tải ảnh mã VietQR **của bạn** (hoặc dán chuỗi QR).
2. Tải ảnh biên lai khách gửi: app hiện bản đồ ELA nếu ảnh là JPEG.
3. Bấm **"Đọc tự động bằng OCR"** (hoặc tự gõ các dòng trên biên lai), so lại với ảnh, rồi bấm **Kiểm tra**.

Ảnh chỉ được xử lý trong bộ nhớ, không lưu lại.

Đo lại OCR: `.venv\Scripts\python -m src.evaluate_ocr --seed 1`.

## Cấu trúc

| File | Làm gì |
| --- | --- |
| `src/vn_money.py` | Đọc số tiền bằng số và bằng chữ tiếng Việt |
| `src/vietqr.py` | Đọc chuỗi VietQR (TLV, CRC, BIN ngân hàng), đọc mã QR từ ảnh bằng OpenCV |
| `src/ela.py` | Bản đồ ELA và tìm ô ảnh "sáng" bất thường |
| `src/checks.py` | 6 công cụ kiểm tra, mỗi công cụ trả về một bằng chứng có điểm |
| `src/ocr.py` | Gọi EasyOCR, trả về các mảnh chữ kèm vị trí |
| `src/extract.py` | Ghép mảnh chữ thành dòng, tìm nhãn (chịu lỗi dấu), bóc 5 trường |
| `src/evaluate_ocr.py` | Đo OCR + bóc trường trên ảnh chữ tổng hợp, bộ dev (seed 0) và bộ test (seed 1) |
| `app/streamlit_app.py` | Giao diện 3 bước |
| `tests/` | 61 test: ví dụ tính tay, chuỗi QR chuẩn, ảnh tổng hợp cho ELA, lỗi OCR thật đã gặp, AppTest cho giao diện |

## Nguyên tắc an toàn

- Project chỉ **phát hiện**, không có công cụ tạo biên lai. Test chỉ tạo **mã QR nhận tiền** (ai cũng tự tạo
  được trong app ngân hàng) và ảnh tổng hợp không phải biên lai.
- Ảnh biên lai thật (nếu thu thập) nằm trong `data/`, không đưa lên GitHub.

## Giới hạn đã biết

- **OCR mới được đo trên ảnh chữ tổng hợp.** Biên lai thật có logo, màu nền, nhiều cột, có thể kém hơn nhiều.
- **Chưa đo trên biên lai thật:** mọi kiểm tra mới được thử trên ví dụ tự tạo.
- Nhãn trên biên lai mỗi ngân hàng một kiểu; danh sách nhãn trong `src/extract.py` mới có các nhãn phổ biến.
- Kẻ lừa đảo cẩn thận (sửa cả số lẫn chữ, chuyển đúng tài khoản nhưng sửa số tiền) có thể qua được các
  kiểm tra về tính nhất quán.
- ELA không có ý nghĩa với ảnh chụp màn hình PNG, dễ bị xoá dấu vết khi ảnh bị nén lại qua Zalo / Messenger,
  và gần như không phát hiện được kiểu gõ đè trên ảnh chữ nền trắng.
- Danh sách mã BIN ngân hàng là tự soạn, cần đối chiếu với danh sách chính thức của Napas.

## Bước tiếp theo: thu dữ liệu thật

1. Xin 30–50 ảnh biên lai thật từ bạn bè (có sự đồng ý), che tên, số tài khoản, số điện thoại trước khi lưu.
2. Ghi lại các trường đúng của từng biên lai (làm "đáp án" cho OCR).
3. Với một phần ảnh, tự sửa số tiền bằng công cụ chỉnh ảnh thông thường để làm **bộ test riêng**
   (không công bố, không viết công cụ tự động làm việc này), rồi đo: tỉ lệ phát hiện, tỉ lệ báo nhầm.

## Giấy phép

Code dùng giấy phép [MIT](LICENSE). Dữ liệu và model bên thứ ba giữ giấy phép riêng của nguồn gốc.
