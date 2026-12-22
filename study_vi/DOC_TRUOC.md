# Hướng dẫn học FakeBill v2 (đọc trước khi mở code)

Thời lượng gợi ý: **1 tuần** (tuần 5 của `LO_TRINH_HOC.md`), mỗi buổi 60–90 phút.
Mở kèm 3 file số liệu thật trong `reports/`: `reconcile_eval.md`, `ocr_eval.md`, `image_hash_experiment.md`.

Mục tiêu khi học xong: không nhìn code, bạn giải thích được (1) vì sao project **đổi câu hỏi** từ "bill thật hay giả?"
sang "tiền đã về chưa?", (2) ký tự kiểm tra Luhn bắt lỗi gõ sai thế nào, (3) ba thói quen của hệ thống xử lý tiền
(idempotent, mặc định an toàn, người duyệt), (4) vì sao một thử nghiệm thất bại cũng là kết quả.

---

## 1. Project này trả lời câu hỏi gì?

Shop online nhỏ hay bị khách gửi **ảnh bill chuyển khoản giả** (giờ AI tạo được bill khớp hoàn toàn, ELA và metadata
mất tác dụng). Thay vì đoán ảnh thật hay giả, FakeBill v2 hỏi: **tiền của đơn này đã thật sự về tài khoản chưa?**

Cách làm: mỗi đơn có một **mã đơn có ký tự kiểm tra** + mã VietQR riêng chứa mã đó → khách chuyển khoản → **thông báo
biến động số dư** của ngân hàng (webhook hoặc tin nhắn dán vào) được ghép với đơn **theo mã** → đơn chỉ "giao được"
khi tiền thật, đúng mã, đủ tiền. Ca không chắc → **hàng chờ kiểm tra tay**. Phần soi bill (OCR, VietQR, ELA) giữ lại
làm **lớp phụ**.

| Kết quả mô phỏng 3 × 1.000 đơn (`reconcile_eval.md`) | seed 0 | seed 1 | seed 2 |
| --- | ---: | ---: | ---: |
| Giao nhầm khi **tin ảnh bill** | 26 | 33 | 35 |
| Giao nhầm khi **thấy đúng số tiền là giao** | 48 | 40 | 59 |
| Giao nhầm với **FakeBill v2** | **0** | **0** | **0** |
| Đơn trả đủ được tự xác nhận | 87,2% | 86,6% | 84,9% |

## 2. Role hướng tới và kỹ năng project chứng minh

| Role | Kỹ năng | Ở đâu |
| --- | --- | --- |
| **AI Engineer** | Đổi bài toán cho đúng; document AI (OCR → bóc trường) có đo trung thực | `reconcile.py`, `extract.py`, `evaluate_ocr.py` |
| **Data Scientist** | Thiết kế mô phỏng có ca khó, so với cách làm phổ biến, tách dev / test | `simulate_orders.py`, `evaluate_reconcile.py` |
| Backend / ML Engineer | API webhook có khoá, idempotent storage (SQLite), test | `app/api.py`, `ledger.py` |
| Mọi role | Thuật toán kiểm tra lỗi (Luhn mod N, CRC-16), xử lý tiếng Việt | `order_code.py`, `vietqr.py`, `vn_money.py` |

## 3. Kiến thức nền cần học (theo thứ tự)

1. **Luồng chuyển khoản ở Việt Nam:** VietQR (chuẩn EMVCo), nội dung chuyển khoản, thông báo biến động số dư.
2. **Thuật toán Luhn** (số thẻ ngân hàng) và bản mod N; **CRC** như "chữ ký" kiểm tra chuỗi bị sửa. (Wikipedia: "Luhn algorithm", "Luhn mod N")
3. **Cấu trúc TLV** (Tag–Length–Value).
4. **Regex** để đọc tin nhắn ngân hàng (đã học ở Scam Hunter).
5. **SQLite:** bảng, khoá chính (`PRIMARY KEY`), vì sao khoá chính làm thao tác **idempotent**.
6. **Webhook** là gì; vì sao phải xác thực (header API key; ngoài đời: chữ ký HMAC).
7. **FastAPI** cơ bản (route, Pydantic model, test bằng `TestClient`).
8. **OCR:** EasyOCR trả về mảnh chữ + vị trí; ghép dòng; bóc trường theo nhãn.
9. **ELA** (Error Level Analysis) và giới hạn của nó; **perceptual hash** (dHash).
10. **Mô phỏng (simulation)** để kiểm tra hệ thống khi chưa có dữ liệu thật; seed, dev / test.

## 4. Đọc code theo thứ tự

**Phần A – đối soát (lõi của v2):**

| # | File | Nhận → trả | Điều cần hiểu | Test bảo vệ |
| --- | --- | --- | --- | --- |
| 1 | `src/order_code.py` | → mã đơn `DH` + 5 ký tự + 1 ký tự kiểm tra | Luhn mod 32. `normalize_memo` (bỏ dấu, cách, viết hoa), `find_valid_codes` vs `find_code_candidates` (mã sai ký tự kiểm tra vẫn là "ứng viên" để gợi ý) | `test_every_single_character_typo_is_detected`, `test_most_adjacent_swaps_are_detected`, `test_find_code_in_noisy_bank_memo` |
| 2 | `src/bank_notifications.py` | tin nhắn / JSON webhook → `Transaction` | Đọc giờ, số tiền có dấu (vào / ra), nội dung. Không đọc được số tiền → `None`. Cùng tin nhắn → cùng id | `test_parse_sample_notifications`, `test_date_dashes_are_not_read_as_negative_amount`, `test_same_message_twice_gets_same_id`, `test_from_webhook_missing_field` |
| 3 | `src/reconcile.py` | giao dịch + các đơn → `Match` | **Quy tắc quan trọng nhất:** chỉ giao khi tiền thật + đúng mã + đủ tiền. **Không bao giờ** ghép theo số tiền. Không chắc → hàng chờ + gợi ý (`one_char_apart`, gần giờ tạo đơn) | `test_same_amount_never_auto_matches`, `test_typo_in_code_goes_to_manual_with_suggestion`, `test_paying_with_another_orders_code_does_not_pay_this_order`, `test_two_codes_in_one_transfer_needs_manual_split` |
| 4 | `src/ledger.py` | SQLite 3 bảng: `orders`, `transactions`, `receipt_codes` | Mã giao dịch là **khoá chính** → thông báo trùng không ghi hai lần. Mỗi hàm mở / đóng kết nối riêng (an toàn đa luồng). `receipt_codes` phát hiện một bill dùng cho nhiều đơn | `test_duplicate_notification_counts_once`, `test_partial_then_rest_in_two_transfers`, `test_same_receipt_code_on_two_orders_is_reported`, `test_data_survives_reopening` |
| 5 | `app/api.py` | API FastAPI: tạo đơn, webhook, dán tin nhắn, xem đơn | **Mặc định an toàn:** mọi yêu cầu cần `X-Api-Key`; chưa đặt mật khẩu thì từ chối hết. `build_app(ledger, secret)` để test truyền sổ tạm | `test_fake_webhook_without_key_is_rejected`, `test_api_refuses_everything_when_no_secret_is_set`, `test_webhook_sent_twice_is_counted_once` |
| 6 | `src/simulate_orders.py` | seed → đơn + hành vi khách (trả đủ, thiếu, quên mã, gõ sai, đảo ký tự, nội dung bị cắt, bill giả, thông báo trùng) | **Mọi tỉ lệ là giả định.** Mô phỏng kiểm tra quy tắc, không cho biết tỉ lệ ngoài đời | `test_behaviors_pay_what_they_should`, `test_fakebill_never_ships_unpaid_orders_in_simulation` |
| 7 | `src/evaluate_reconcile.py` | → `reports/reconcile_eval.md` | So 3 cách: tin ảnh bill / thấy đúng số tiền là giao / FakeBill v2. Seed 0 = dev, seed 1–2 = test | (chạy thật) |

**Phần B – soi bill (lớp phụ):**

| # | File | Nhận → trả | Điều cần hiểu | Test bảo vệ |
| --- | --- | --- | --- | --- |
| 8 | `src/vn_money.py` | "1.250.000 VND" / "Một triệu hai trăm năm mươi nghìn đồng" → số | Không chắc thì `None`, **không đoán**. `strip_accents` giữ nguyên độ dài chuỗi | `test_words_round_trip_on_random_amounts`, `test_words_return_none_instead_of_guessing`, `test_words_in_decomposed_unicode` |
| 9 | `src/vietqr.py` | chuỗi QR ↔ `VietQR` (ngân hàng, tài khoản, số tiền, nội dung) | TLV, CRC-16/CCITT-FALSE ở cuối; sửa một ký tự là CRC sai | `test_crc_matches_standard_check_value`, `test_edited_qr_fails_crc`, `test_read_qr_from_rendered_image` |
| 10 | `src/checks.py` | các trường của bill → `ReceiptReport` (bằng chứng có điểm) | Tìm **mâu thuẫn**: số khác chữ, tài khoản nhận khác QR của bạn, số tiền khác đơn, thời gian tương lai, thiếu mã. **Không bao giờ** kết luận "bill thật" | `test_digits_edited_but_words_not`, `test_money_sent_to_another_account`, `test_masked_or_spaced_account_still_matches`, `test_ela_finding_is_weak` |
| 11 | `src/ela.py` | ảnh → bản đồ sai khác, ô đáng ngờ | Lưu lại JPEG chất lượng 90 rồi trừ; so ô với **trung vị** các ô có nội dung. Chỉ có nghĩa với JPEG | `test_ela_finds_pasted_region`, `test_ela_does_not_flag_plain_text_document` |
| 12 | `src/ocr.py` | ảnh → `OcrBox` (chữ + vị trí) | EasyOCR, môi trường `.venv` riêng (xung đột OpenCV với Hand Magic). Chưa cài thì app vẫn chạy (gõ tay) | `test_real_ocr_on_rendered_text` |
| 13 | `src/extract.py` | `OcrBox` → các trường của bill | `group_rows` ghép mảnh cùng hàng; `label_view` sửa lỗi OCR hay gặp ở nhãn; tìm giá trị sau nhãn | `test_group_rows_merges_same_line_left_to_right`, `test_extract_with_ocr_errors_in_labels_and_time`, `test_amount_in_date_row_is_not_read_as_time` |
| 14 | `src/evaluate_ocr.py` | → `reports/ocr_eval.md` | Ảnh chữ **tổng hợp**; seed 0 = dev (xem lỗi, sửa code), seed 1 = test (chỉ báo cáo) | – |
| 15 | `src/experiment_image_hash.py` | → `reports/image_hash_experiment.md` | Thử dHash để bắt "bill gửi lại" → **thất bại**, ghi lại | – |
| 16 | `app/streamlit_app.py` | giao diện 2 tab | "Đối soát đơn hàng" (khuyên dùng) và "Soi ảnh bill". Ảnh chỉ xử lý trong bộ nhớ | `test_nice_receipt_but_no_money_says_do_not_ship`, `test_same_receipt_for_two_orders_is_flagged` |

## 5. Ý tưởng chính (phải nói được không cần nhìn)

### 5.1. Đổi bài toán, không chỉ đổi model

Câu hỏi cũ: "bill này thật hay giả?" — không trả lời chắc được (bill AI tạo khớp hoàn toàn). Câu hỏi mới: "tiền của
đơn này đã về chưa?" — **trả lời chắc chắn được** bằng bản ghi của ngân hàng. Đây là tư duy sản phẩm: trước khi làm
model tốt hơn, hỏi xem có dữ liệu nào trả lời thẳng câu hỏi không.

### 5.2. Ký tự kiểm tra (Luhn mod N)

Đi từ phải sang trái, nhân đôi giá trị ký tự thứ 1, 3, 5…; nếu kết quả ≥ N thì cộng "hai chữ số" của nó trong hệ cơ số
N (`addend // n + addend % n`); ký tự kiểm tra làm tổng chia hết cho N. Vì sao bắt được **mọi** lỗi sai một ký tự? Phép
"nhân đôi rồi cộng chữ số" biến hai ký tự khác nhau thành hai giá trị khác nhau (khi N chẵn), nên đổi một ký tự thì tổng
đổi một lượng không chia hết cho N. Test thử mọi vị trí × mọi ký tự. Đảo hai ký tự cạnh nhau: một ký tự bị nhân đôi,
ký tự kia không, nên tổng thường đổi (đo được 99,78%; vài cặp đặc biệt thì không).

Vì sao cần? Khách tự gõ mã; nếu mã gõ sai lại trùng **mã của đơn khác**, tiền bị ghi nhầm và shop giao nhầm.

### 5.3. Ba thói quen của hệ thống xử lý tiền

1. **Idempotent:** cùng một thông báo đến hai lần thì kết quả như một lần (mã giao dịch là `PRIMARY KEY`).
2. **Mặc định an toàn:** không chắc thì không làm gì nguy hiểm — không ghi tiền theo số tiền; API chưa có khoá thì từ chối hết.
3. **Người duyệt cho phần khó:** hàng chờ kiểm tra tay kèm gợi ý. Máy làm phần chắc chắn, người làm phần mơ hồ.

### 5.4. Đo khi chưa có dữ liệu thật

Mô phỏng kiểm tra code giữ đúng quy tắc trong **mọi ca khó** và so các cách làm với nhau; nó **không** cho biết tỉ lệ
ngoài đời. Seed 0 là bộ dev (đã nhìn khi sửa cách xếp gợi ý), seed 1–2 là bộ test, giống train / validation / test.

### 5.5. Tìm mâu thuẫn, không đoán "thật / giả" (lớp phụ)

Bill bị sửa vội thường **tự mâu thuẫn**: số tiền bằng số khác bằng chữ, chuyển tới tài khoản khác, thời gian ở tương
lai… Mỗi mâu thuẫn là một bằng chứng có điểm (+3 rõ ràng, +1 nhẹ, −1 khớp đúng), giống Scam Hunter. ELA chỉ +1 vì hay
báo nhầm. Có thể bị qua mặt (sửa cả số lẫn chữ cho khớp) → app luôn nhắc **mở app ngân hàng**.

Đọc số bằng chữ (`parse_amount_words`): đi trái → phải với `digit`, `group` (phần dưới 1.000), `total` (đã chốt).
Tự tay với "Hai trăm năm mươi nghìn":

| Từ | digit | group | total |
| --- | ---: | ---: | ---: |
| hai | 2 | 0 | 0 |
| trăm | 0 | 200 | 0 |
| năm | 5 | 200 | 0 |
| mươi | 0 | 250 | 0 |
| nghìn | 0 | 0 | 250.000 |

"Tỷ" khác "nghìn / triệu": tỷ nhân với **tất cả** phần đứng trước ("một nghìn tỷ").

VietQR: chuỗi là các ô Tag–Length–Value; CRC ở cuối tính lại từ phần trước, khác là chuỗi đã bị sửa.
`test_crc_matches_standard_check_value` đối chiếu giá trị chuẩn (`"123456789"` → `29B1`): cách kiểm tra mình cài thuật toán đúng.

### 5.6. OCR: ba bài học

1. **Môi trường riêng (`.venv`):** EasyOCR cần OpenCV "headless", Hand Magic cần bản có cửa sổ. Mỗi project một môi trường.
2. **Dev / test:** sửa code trên ảnh seed 0, báo cáo bằng seed 1 chưa từng nhìn (dev 58% → test 68% đúng cả 5 trường).
3. **Không chắc thì nói "không đọc được":** trước khi sửa, từ OCR đọc hỏng bị bỏ qua nên ra số tiền **sai**, app báo
   "bill bị sửa" với **33%** ảnh hoàn toàn bình thường. Sau khi sửa: **0%**. Nghi oan khách thật cũng là lỗi nặng.

Thêm: ELA từng báo 27 ô bất thường trên ảnh chữ **chưa sửa gì** (ô có chữ bị so với ô nền trắng). Test cũ dùng ảnh có
hoạ tiết nên không bắt được → dữ liệu test phải **giống dữ liệu thật**.

### 5.7. Một thử nghiệm thất bại cũng là kết quả

`experiment_image_hash.py`: dấu vân tay ảnh (dHash) để bắt "một bill gửi nhiều lần" **không dùng được** — bill khác
số tiền lệch ít bit hơn chính bill đó sau khi nén JPEG. Ghi lại thất bại kèm số liệu giúp người đọc tin các con số
khác; FakeBill so **mã giao dịch** đọc trên bill thay thế.

### 5.8. Một lỗi khi viết test giao diện

Test điền nhầm ô vì Streamlit xếp các ô **theo cột**, không theo thứ tự trong code. Sửa: đặt `key` cho từng ô và tìm theo
`key`. Bài học: test nên tìm phần tử theo **tên**, không theo **vị trí**.

## 6. Đọc số liệu: từng bảng nói gì?

**`reconcile_eval.md`:**
- Giao nhầm (bảng ở mục 1): tin ảnh bill 26–35 đơn / 1.000; theo số tiền 40–59; FakeBill **0** ở cả 3 seed.
- Theo kiểu khách (seed 0): "tin ảnh bill" giao nhầm cả 26 ca **bill giả không chuyển**; "theo số tiền" giao nhầm 26 ca
  **chuyển thiếu** + 22 ca bill giả (tiền của khách khác cùng số tiền bị ghép nhầm).
- Tự xác nhận 84,9–87,2% đơn đã trả đủ; còn lại 120–138 giao dịch vào hàng chờ. **Tiền bị cộng trùng: 0.**
- Lý do vào hàng chờ (seed 0): quên ghi mã 56, gõ sai 1 ký tự 28, nội dung bị cắt 20, đảo 2 ký tự 16.
- Gợi ý: luôn có đơn đúng trong danh sách (100%); gợi ý **đầu tiên** đúng 100% với gõ sai / đảo ký tự (nhờ Luhn +
  `one_char_apart`), nhưng chỉ 30–35% với quên mã / nội dung bị cắt (chỉ còn số tiền và thời gian để đoán).

**`ocr_eval.md`** (60 ảnh tổng hợp seed 1, 1,8 giây / ảnh CPU): số tiền đúng 93,3%, số tiền bằng chữ 86,7%, tài khoản
81,7%, mã giao dịch 86,7%, thời gian 88,3%; **đúng cả 5 trường 68,3%**; **báo nhầm 0%**. Chữ nhỏ (< 16 px) chỉ 40,9%
đúng cả 5 trường so với 84,2% chữ vừa / lớn → ảnh chụp mờ, thu nhỏ là điểm yếu.

**`image_hash_experiment.md`:** dHash 8×8: cùng bill nén JPEG 90 lệch **5 bit**, còn bill khác số tiền chỉ lệch **1 bit**
→ không ngưỡng nào vừa bắt bill gửi lại vừa không báo nhầm.

## 7. Chạy lại từ đầu

```powershell
cd D:\Kaggle\Project\fakebill
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-ocr.txt          # bản đầy đủ có EasyOCR (lần đầu tự tải ~100 MB model)
# (chỉ cần đối soát, không cần OCR: pip install -r requirements.txt)
python -m pytest -q                          # 148 test
python -m src.evaluate_reconcile             # mô phỏng 3 × 1.000 đơn, vài giây
python -m src.evaluate_ocr --seed 1          # bộ test OCR, khoảng 2 phút
python -m src.experiment_image_hash
python -m streamlit run app/streamlit_app.py
$env:FAKEBILL_SECRET = "mot-chuoi-dai-ngau-nhien"
python -m uvicorn app.api:build_default_app --factory     # API, mở http://127.0.0.1:8000/docs
```

## 8. Bài tập (dễ → khó)

1. Tính tay ký tự kiểm tra Luhn mod 10 cho số `7992739871` (ví dụ kinh điển trên Wikipedia), rồi tự viết hàm Python.
2. Viết thêm 3 test cho `parse_amount_words` (ví dụ "chín mươi chín nghìn chín trăm", "một tỷ không trăm linh năm triệu").
3. Đọc 5 tin nhắn biến động số dư thật của bạn (che số tài khoản), thử `parse_notification`. Mẫu nào đọc sai? Thêm test.
4. Viết test: khách chuyển 3 lần cho một đơn, lần cuối dư 1.000đ. Trạng thái đơn phải là gì?
5. **Phá có chủ đích:** trong `reconcile.match_transaction`, cho phép tự ghép khi số tiền trùng đúng một đơn. Chạy
   `pytest` và `python -m src.evaluate_reconcile`: test nào đỏ, số giao nhầm tăng bao nhiêu? (Hoàn tác bằng `git checkout`.)
6. Đổi `MEMO_LIMIT` trong `simulate_orders.py` thành 15, chạy lại đo. Tỉ lệ tự xác nhận đổi thế nào? Vì sao?
7. Chạy API bằng uvicorn, gửi webhook **không có khoá** bằng `httpx` / `curl`: mã lỗi trả về là gì? Gửi đúng khoá hai
   lần cùng một giao dịch: đơn có bị cộng tiền hai lần không?
8. Thêm công cụ `check_message` vào `checks.py`: so nội dung chuyển khoản trên bill với mã đơn bạn yêu cầu. Viết test trước.
9. Thử ELA trên một ảnh bạn tự chụp rồi tự sửa bằng Paint. Bản đồ có sáng đúng chỗ không? Lưu PNG thì sao?
10. (Khó) Thay xác thực API key bằng **chữ ký HMAC** của nội dung webhook (cách SePay / Casso làm). Viết test giả mạo chữ ký.

## 9. Câu hỏi phỏng vấn có thể gặp (kèm ý trả lời)

- **Sao không train model phát hiện bill do AI tạo?** Model như vậy chạy đua với công cụ tạo ảnh và luôn báo nhầm; bản ghi
  ngân hàng trả lời thẳng "tiền về chưa" mà không cần đoán.
- **Thông báo đến hai lần thì sao?** Mã giao dịch là khoá chính, lần hai bị bỏ qua; có test riêng.
- **Hai đơn cùng 250.000đ thì sao?** Không bao giờ ghép theo số tiền; giao dịch vào hàng chờ, gợi ý đơn gần giờ nhất.
  Mô phỏng cho thấy ghép theo số tiền giao nhầm 40–59 đơn / 1.000.
- **Ai cũng gửi được "tiền về" vào webhook à?** Không, cần khoá; chưa đặt khoá thì API từ chối hết; ngoài đời nên dùng chữ ký HMAC.
- **Hàng chờ có làm chậm shop không?** Có, khoảng 13–15% đơn trong mô phỏng — cái giá để giao nhầm bằng 0; mã QR chứa sẵn
  mã đơn giúp giảm phần này vì khách không phải gõ.
- **Con số 0 giao nhầm có ý nghĩa gì nếu là mô phỏng?** Nó chứng minh code giữ đúng quy tắc trong mọi ca khó em nghĩ ra,
  không phải tỉ lệ ngoài đời; tỉ lệ kiểu khách là giả định.
- **OCR của em chính xác bao nhiêu?** Ảnh chữ tổng hợp: 68% đúng cả 5 trường, số tiền 93%, **0% báo nhầm**. Chưa đo trên bill thật.
- **Hệ thống có bị qua mặt không?** Phần soi bill thì có (sửa cả số lẫn chữ). Phần đối soát thì chỉ khi kẻ gian giả được
  thông báo của ngân hàng — vì vậy webhook phải xác thực.
- **Luhn mod N là gì, vì sao chọn?** Thuật toán của số thẻ ngân hàng; bắt 100% lỗi sai một ký tự, ~99,8% đảo hai ký tự cạnh nhau.

## 10. Giới hạn (nói thẳng khi phỏng vấn)

- Đối soát mới đo trên **mô phỏng**; tỉ lệ kiểu khách là giả định; chưa nối ngân hàng / dịch vụ webhook thật.
- Schema webhook là **tự đặt** cho demo; tích hợp thật phải theo tài liệu của SePay / Casso.
- Mẫu tin nhắn ngân hàng trong test là mẫu tự viết theo định dạng phổ biến, chưa phủ mọi ngân hàng.
- OCR mới đo trên **ảnh chữ tổng hợp**, chưa có bill thật; chữ nhỏ còn yếu.
- Phần soi bill chỉ bắt được bill sửa vội; không bao giờ được dùng nó để kết luận "bill thật".

## 11. Dòng CV mẫu (tiếng Anh)

> **FakeBill v2 – payment reconciliation against fake transfer receipts** (Python, SQLite, FastAPI, EasyOCR, Streamlit)
> - Built order codes with a Luhn mod-32 check character and per-order VietQR; bank notifications (API-key webhook or
>   pasted SMS) are matched by code with idempotent storage, and an order ships only when real money with the right code
>   covers the amount; uncertain cases go to a review queue, never matched by amount alone.
> - On 3 × 1,000 simulated orders with hard cases, shipped 0 unpaid orders vs 26–35 when trusting receipt images and
>   40–59 when matching by amount; 85–87% auto-confirmed.
> - Kept a receipt checker as a second layer (Vietnamese OCR, number-words parser, VietQR CRC-16); error analysis raised
>   full-receipt extraction on held-out synthetic images from 5% to 68% and cut false alarms from 33% to 0%. 148 tests.

## 12. Tự kiểm tra trước khi sang Hand Magic

- ☐ Giải thích được vì sao đổi câu hỏi, bằng một ví dụ hai đơn cùng số tiền.
- ☐ Tính tay được một ký tự kiểm tra Luhn và nói vì sao nó bắt mọi lỗi sai một ký tự.
- ☐ Kể được 3 thói quen của hệ thống xử lý tiền và chỗ trong code của từng cái.
- ☐ Đọc được cả 3 file report; giải thích vì sao gợi ý đầu tiên đúng 100% với gõ sai nhưng chỉ ~30% với quên mã.
- ☐ Làm xong bài tập 1, 4, 5, 7; trả lời trôi 7/9 câu ở mục 9.
- ☐ Nói pitch 30 giây bằng tiếng Anh.
