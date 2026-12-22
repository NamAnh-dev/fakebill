# FakeBill 🧾 – Bill đẹp chưa chắc tiền đã về

> Chiêu "chuyển khoản rồi nhé" kèm ảnh bill giả đang rất phổ biến với người bán online, chủ trọ, shipper;
> dịch vụ làm bill giả còn được rao bán công khai (VTV24 đã cảnh báo). Bill do AI tạo thì khớp hoàn toàn về
> chữ, soi ảnh không ra. Vì vậy FakeBill đối soát tiền thật: mỗi đơn có mã riêng, chỉ giao hàng khi
> ngân hàng báo tiền về đúng mã đơn và đủ tiền. Phần soi mâu thuẫn trên bill vẫn giữ, làm lớp phụ.

**In English:** FakeBill helps Vietnamese online sellers stop shipping against fake transfer receipts. Each order
gets a code with a Luhn check character and its own VietQR; incoming bank notifications (webhook or pasted SMS)
are matched to orders by that code, and an order is shippable only when real money with the right code covers
the amount. Anything uncertain goes to a manual review queue, never matched by amount alone. On 3 × 1,000
simulated orders with hard cases, it shipped 0 unpaid orders, versus 26–35 when trusting receipt images and
40–59 when matching by amount; 85–87% of paid orders were confirmed automatically. The receipt checker (OCR,
amount in digits vs words, VietQR, ELA) remains as a second layer. Python, FastAPI, Streamlit, 148 tests.

**Trạng thái:** bản 3 (FakeBill v2: thêm lớp đối soát), 148 test, `ruff` không
báo lỗi. Số liệu đối soát đến từ mô phỏng (tỉ lệ kiểu khách là giả định); chưa nối với ngân hàng thật và
chưa đo trên bill thật.

## Kết quả chính

### 1. Đối soát: không giao nhầm đơn nào trong mô phỏng

1.000 đơn mỗi lần chạy, giá trùng nhau nhiều (như shop thật), đủ ca khó: khách quên ghi mã, gõ sai mã, chuyển
thiếu, chuyển hai lần, ngân hàng chèn tiền tố hoặc cắt nội dung, thông báo gửi trùng, bill giả không chuyển tiền.
Seed 0 là bộ dev, seed 1 và 2 là bộ test.

| Cách làm | Giao nhầm (seed 0 / 1 / 2) |
| --- | ---: |
| Tin ảnh bill (xem số tiền trên bill, đủ là giao) | 26 / 33 / 35 |
| Thấy đúng số tiền về là giao (không đọc nội dung) | 48 / 40 / 59 |
| **FakeBill v2** | **0 / 0 / 0** |

- "Thấy đúng số tiền là giao" còn tệ hơn tin bill: hai đơn cùng 250.000đ thì tiền của khách A bị tính cho
  khách B, kể cả khi B gửi bill giả hoặc chuyển thiếu.
- FakeBill tự xác nhận 85–87% đơn đã trả đủ. Phần còn lại (quên ghi mã, gõ sai mã, nội dung bị cắt) vào
  hàng chờ kiểm tra tay: không bị giao nhầm, chỉ chậm hơn.
- Trong hàng chờ, gợi ý luôn chứa đúng đơn. Khi khách gõ sai hoặc đảo ký tự trong mã, gợi ý đầu tiên đúng 100%
  (cả 3 seed); khi khách quên ghi mã hoặc nội dung bị cắt, gợi ý đầu chỉ đúng khoảng 15–45% (nhiều đơn cùng giá),
  nên chủ shop vẫn phải xem.
- Thông báo gửi trùng: tiền bị cộng hai lần 0 đơn.

Chi tiết: [`reports/reconcile_eval.md`](reports/reconcile_eval.md). Mô phỏng kiểm tra code làm đúng quy tắc trong
mọi ca khó và so các cách làm; nó không cho biết tỉ lệ ngoài đời.

### 2. Vì sao chuyển từ "soi bill" sang "đối soát tiền"

Bản trước chỉ soi bill. Ba điều buộc phải đổi hướng:

1. **Bill do AI tạo khớp hoàn toàn về chữ.** Kiểm tra mâu thuẫn (số bằng số khác bằng chữ...) chỉ bắt được kiểu
   sửa vội.
2. ELA gần như không thấy gõ đè trên ảnh chữ nền trắng (đã đo ở bản trước), và mất tác dụng khi ảnh bị nén
   lại qua Zalo / Messenger.
3. **Thử phát hiện "một bill gửi nhiều lần" bằng dấu vân tay ảnh (perceptual hash) và thất bại.** Bill khác số
   tiền lệch ít bit hơn chính bill đó sau khi nén JPEG:

   | dHash 16×16 (256 bit) | Số bit khác |
   | --- | ---: |
   | Cùng bill, nén JPEG 60 / 90 | 4 / 7 |
   | Cùng bill, cắt viền 5 px | 21 |
   | **Bill khác** số tiền | **3** |
   | **Bill khác** mã giao dịch + giờ | **5** |

   Không có ngưỡng nào vừa bắt được bill gửi lại vừa không báo nhầm bill thật. FakeBill chuyển sang so mã giao
   dịch đọc trên bill. Chi tiết: [`reports/image_hash_experiment.md`](reports/image_hash_experiment.md).

Kết luận: ảnh không còn là bằng chứng. Thứ duy nhất đáng tin là bản ghi của ngân hàng.

### 3. OCR đọc bill (lớp phụ)

Đo trên 60 ảnh chữ tổng hợp (4 font, cỡ chữ 16–30, thu nhỏ 60–100%, nén JPEG 35–90), bộ test (seed 1)
chưa từng dùng để sửa code: 68,3% ảnh đọc đúng cả 5 trường, 0% báo nhầm "số tiền không khớp" do OCR
đọc sai. Lần đo đầu trên bộ dev chỉ 5% và báo nhầm 33%; sửa bằng cách dò nhãn trên chữ không dấu và
không chắc thì nói "không đọc được" thay vì đoán. Chi tiết: [`reports/ocr_eval.md`](reports/ocr_eval.md).

| Trường (bộ test, 60 ảnh tổng hợp) | Đọc đúng | Định nghĩa "đúng" |
| --- | ---: | --- |
| Số tiền bằng số | 93,3% | đổi ra số nguyên, bằng đúng số tiền thật |
| Số tiền bằng chữ | 86,7% | đọc chữ ra số (bộ đọc số tiếng Việt), bằng đúng số tiền thật |
| Thời gian | 88,3% | khớp chính xác ngày giờ |
| Mã giao dịch | 86,7% | khớp từng ký tự |
| Tài khoản nhận | 81,7% | khớp sau khi bỏ dấu cách / dấu chấm |
| **Cả 5 trường** | **68,3%** | |

Chữ nhỏ dưới 16 điểm ảnh là chỗ OCR yếu nhất (chỉ 40,9% ảnh đúng cả 5 trường, chữ vừa / lớn 84,2%).
Các con số này đo trên **ảnh chữ tổng hợp** (font Windows, nền trắng), không phải ảnh chụp màn hình app ngân hàng
thật, nên không nói được tỉ lệ ngoài đời; dùng để so trước / sau khi sửa code.

## Cách hoạt động

### Lớp 1: đối soát (cốt lõi)

```
Tạo đơn ─► mã DH2PD5LP (ký tự cuối là ký tự kiểm tra) + VietQR có sẵn số tiền và mã đơn
                                   │ khách quét QR / gõ mã khi chuyển khoản
Ngân hàng báo tiền về ─► webhook (có X-Api-Key) hoặc dán tin nhắn số dư
                                   │
                          Tìm mã đơn hợp lệ trong nội dung (bỏ dấu, viết hoa, bỏ ký tự lạ)
                 ┌─────────────────┼──────────────────────────┐
           đúng 1 mã có thật   0 mã / mã sai / nhiều mã     tiền ra
                 │                 │                          │
           ghi tiền cho đơn    hàng chờ kiểm tra tay       bỏ qua
                 │             (+ gợi ý, KHÔNG tự ghi)
     tổng đã nhận ≥ số tiền đơn ─► "Giao hàng được"
```

- **Quy tắc duy nhất dẫn tới "giao hàng được":** tiền thật đã về, nội dung có đúng mã đơn, đủ tiền.
  Không bao giờ ghép chỉ theo số tiền.
- Mã đơn có ký tự kiểm tra (`src/order_code.py`): thuật toán Luhn mod 32, cùng họ với thuật toán của số thẻ
  ngân hàng. Gõ sai một ký tự bất kỳ đều bị phát hiện (test thử mọi vị trí × mọi ký tự); đảo hai ký tự cạnh
  nhau bị phát hiện 99,78% (19.385 lần thử). Mã sai không bị ghi nhầm sang đơn khác mà vào hàng chờ.
- **Không tin số tiền khách tự gõ (lỗi tìm ra 22/12):** khách chuyển 10.000đ mà ghi "+5,000,000" vào nội dung thì với mẫu
  tin "tăng 10,000" bản cũ đọc ra 5.000.000đ và cho giao hàng. Giờ chỉ đọc số tiền ở phần **trước** nội dung chuyển khoản.
- **Cùng một khoản tiền báo qua hai kênh (lỗi tìm ra 22/12):** webhook và tin nhắn có mã khác nhau nên khoá chính không
  chặn được, khách trả một nửa bị cộng thành đủ. Giờ lần báo thứ hai từ kênh khác vào hàng chờ. Mô phỏng 3 × 1.000 đơn
  không thấy hai lỗi này vì nó chỉ sinh giao dịch kiểu webhook, bỏ qua bước đọc tin nhắn.
- **Thông báo gửi trùng không bị cộng hai lần:** mã giao dịch là khoá chính trong SQLite; tin nhắn không có mã
  thì lấy dấu vân tay của nội dung.
- **Webhook có khoá:** webhook "tiền về" chính là thứ kẻ gian muốn giả. Mọi yêu cầu phải có `X-Api-Key`; chưa
  đặt khoá thì API từ chối hết (`app/api.py`).

### Lớp 2: soi bill khách gửi

| Công cụ | Dấu hiệu | Điểm |
| --- | --- | ---: |
| Số tiền bằng số và bằng chữ | Không khớp: kiểu sửa hay gặp nhất | +3 |
| Tài khoản nhận | Không phải tài khoản của bạn (so với mã VietQR của bạn) | +3 |
| Số tiền phải trả | Bill ghi ít hơn số tiền khách nợ | +3 |
| Thời gian | Ở tương lai: +3. Cũ hơn 1 ngày: +1 | +1 / +3 |
| Mã giao dịch | Không có mã giao dịch | +1 |
| Dấu vết chỉnh ảnh (ELA) | Có vùng ảnh "sáng" bất thường (chỉ với JPEG) | +1 |
| Tài khoản nhận khớp | Đúng tài khoản của bạn (kể cả khi bị che "****6789") | −1 |

Tổng từ 3 trở lên là "Đáng ngờ". Thêm hai kiểm tra từ sổ đối soát: mã giao dịch đã xuất hiện ở đơn khác
(bill dùng lại), và nếu nhập mã đơn thì app nói thẳng đơn đó đã / chưa nhận tiền, dù bill trông thế nào.

## Chạy thử

App (Streamlit). Bản có OCR cài trong môi trường riêng, vì EasyOCR cần OpenCV bản "headless", sẽ làm hỏng
OpenCV có cửa sổ mà Hand Magic dùng nếu cài chung:

```powershell
cd fakebill
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-ocr.txt
.venv\Scripts\python -m streamlit run app/streamlit_app.py
```

Bản nhẹ không có OCR: `pip install -r requirements.txt` rồi `python -m streamlit run app/streamlit_app.py`.

Cách dùng: dán mã VietQR của bạn ở trên cùng, rồi

1. Tab Đối soát đơn hàng: tạo đơn (app hiện mã đơn + mã QR cho khách quét) → khi app ngân hàng báo tiền về,
   dán tin nhắn vào ô "Dán thông báo tiền về" → bảng đơn cho biết đơn nào giao được; giao dịch chưa ghép được nằm
   ở hàng chờ, chọn đơn rồi bấm "Gán cho đơn này".
2. Tab Soi ảnh bill: tải ảnh bill, bấm "Đọc tự động bằng OCR" (hoặc tự gõ), nhập mã đơn nếu có, bấm Kiểm tra.

Sổ đơn lưu ở `data/fakebill.db` (đổi bằng biến `FAKEBILL_DB`). Ảnh bill không được lưu, chỉ lưu mã giao dịch.

API (FastAPI), cho dịch vụ webhook gọi vào:

```powershell
$env:FAKEBILL_SECRET = "mot-chuoi-dai-ngau-nhien"
$env:FAKEBILL_BANK_BIN = "970436"; $env:FAKEBILL_ACCOUNT = "0123456789"   # để API trả về VietQR cho đơn
.venv\Scripts\python -m uvicorn app.api:build_default_app --factory
```

Tài liệu API tự sinh: http://127.0.0.1:8000/docs (`POST /orders`, `GET /orders/{code}`, `POST /webhook/bank`,
`POST /notifications/text`, `GET /manual-queue`).

**Đo lại:** `python -m src.evaluate_reconcile` (khoảng 1 phút), `python -m src.experiment_image_hash`,
`.venv\Scripts\python -m src.evaluate_ocr --seed 1`. Test: `python -m pytest -q`, `ruff check .`

## Cấu trúc

| File | Làm gì |
| --- | --- |
| `src/order_code.py` | Mã đơn có ký tự kiểm tra (Luhn mod 32), tìm mã trong nội dung chuyển khoản |
| `src/bank_notifications.py` | Đọc thông báo biến động số dư (tin nhắn, webhook) thành giao dịch |
| `src/reconcile.py` | Quy tắc đối soát: ghép giao dịch với đơn, trạng thái đơn, gợi ý cho hàng chờ |
| `src/ledger.py` | Sổ đơn SQLite: đơn, giao dịch, hàng chờ, mã giao dịch trên bill |
| `src/simulate_orders.py` | Mô phỏng 12 kiểu khách (tỉ lệ giả định) |
| `src/evaluate_reconcile.py` | So FakeBill v2 với "tin bill" và "ghép theo số tiền" trên 3 × 1.000 đơn |
| `src/experiment_image_hash.py` | Thử nghiệm perceptual hash (kết quả: không dùng được) |
| `src/vn_money.py` | Đọc số tiền bằng số và bằng chữ tiếng Việt |
| `src/vietqr.py` | Đọc và tạo chuỗi VietQR (TLV, CRC), đọc mã QR từ ảnh |
| `src/checks.py` | 6 công cụ soi bill, mỗi công cụ trả về một bằng chứng có điểm |
| `src/ela.py` | Bản đồ ELA và tìm ô ảnh "sáng" bất thường |
| `src/ocr.py`, `src/extract.py` | Gọi EasyOCR; ghép mảnh chữ thành dòng, tìm nhãn chịu lỗi dấu, bóc 5 trường |
| `src/evaluate_ocr.py` | Đo OCR trên ảnh chữ tổng hợp, bộ dev (seed 0) và test (seed 1) |
| `app/streamlit_app.py` | Giao diện 2 tab: đối soát đơn hàng, soi ảnh bill |
| `app/api.py` | API FastAPI có khoá: tạo đơn, webhook tiền về, hàng chờ |
| `tests/` | 148 test: mọi lỗi gõ mã, mẫu thông báo, ca khó đối soát, API (cả webhook giả), AppTest giao diện |

## Nguyên tắc an toàn

- Project chỉ phát hiện, không có công cụ tạo bill. Code chỉ tạo mã QR nhận tiền (ai cũng tự tạo được
  trong app ngân hàng) và ảnh tổng hợp không bắt chước app ngân hàng nào.
- Webhook và mọi API đều cần khoá; chưa đặt khoá thì từ chối hết.
- Không lưu ảnh bill; sổ đơn chỉ lưu mã đơn, số tiền, nội dung chuyển khoản, mã giao dịch. `data/` không đưa
  lên GitHub.
- Kết luận về bill luôn kèm lời nhắc kiểm tra tiền trong app ngân hàng.

## Giới hạn đã biết

- Số liệu đối soát là mô phỏng, tỉ lệ kiểu khách do mình giả định. Ngoài đời chưa biết bao nhiêu khách
  quên ghi mã, nên chưa biết hàng chờ dài cỡ nào.
- **Chưa nối với ngân hàng thật.** Schema webhook là tự đặt; dịch vụ thật (ví dụ SePay, Casso) có định dạng và
  cách ký riêng, phải đọc tài liệu khi tích hợp. Khoá `X-Api-Key` đơn giản hơn chữ ký số của các dịch vụ thật.
- Mẫu tin nhắn số dư là tự soạn theo dạng hay gặp, chưa đối chiếu với tin thật của từng ngân hàng.
- Khách ghi nhầm mã của một đơn khác đang có (ví dụ dán mã đơn cũ) thì tiền bị ghi cho đơn đó; ký tự kiểm tra
  không bắt được vì mã đó hợp lệ.
- Nội dung chuyển khoản dài bị ngân hàng cắt có thể làm mất mã (mô phỏng giả định cắt ở 25 ký tự; ngân hàng
  thật mỗi nơi một khác). Quét QR tránh được phần lớn vì nội dung chỉ gồm mã đơn.
- Lớp soi bill: OCR mới đo trên ảnh chữ tổng hợp; kẻ gian cẩn thận sửa cả số lẫn chữ vẫn qua được; ELA không có
  ý nghĩa với ảnh PNG; danh sách mã BIN ngân hàng là tự soạn, cần đối chiếu với Napas.
- SQLite một file, một shop; chưa có đăng nhập cho app Streamlit (chỉ nên chạy trên máy mình).

## Bước tiếp theo

1. Xin bạn bè (có đồng ý, che thông tin) 30–50 tin nhắn biến động số dư thật của nhiều ngân hàng để kiểm tra
   phần đọc thông báo, và 30–50 ảnh bill thật để đo OCR.
2. Thử tích hợp một dịch vụ webhook thật ở chế độ thử nghiệm, thay khoá đơn giản bằng chữ ký của dịch vụ.
3. Dùng FakeBill làm công cụ cho project "Nhân viên AI cho shop online": agent gọi `GET /orders/{code}` trước
   khi hứa giao hàng.

## Giấy phép

Code dùng giấy phép [MIT](LICENSE). Dữ liệu và model bên thứ ba giữ giấy phép riêng của nguồn gốc.
