"""Từ các mảnh chữ OCR đọc được, ghép thành dòng rồi bóc ra các trường của biên lai.

Bước 1 – ghép dòng: OCR trả về từng mảnh chữ kèm vị trí. Mảnh "Bằng" và "chữ: Một triệu..." nằm
cùng một hàng thì phải ghép lại, theo thứ tự từ trái sang phải.

Bước 2 – bóc trường: tìm dòng có NHÃN quen thuộc ("Số tiền", "Mã giao dịch"...), lấy phần giá trị
đứng sau nhãn. Không có nhãn thì thử đoán theo hình dạng (ví dụ dòng có "VND").

Kết quả OCR luôn có thể sai, nên app cho người dùng xem và sửa lại trước khi kiểm tra.
"""

import re
import statistics
from dataclasses import dataclass
from datetime import datetime

from src.checks import Receipt
from src.vn_money import AMOUNT_PATTERN, parse_amount_words, strip_accents


@dataclass
class OcrBox:
    """Một mảnh chữ OCR đọc được và vị trí của nó (pixel)."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def y_center(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


# ---------------------------------------------------------------------------
# Bước 1: ghép mảnh chữ thành dòng
# ---------------------------------------------------------------------------

def group_rows(boxes: list[OcrBox]) -> list[str]:
    """Ghép các mảnh nằm cùng hàng thành một dòng, sắp xếp từ trên xuống, từ trái sang phải.

    Hai mảnh cùng hàng nếu tâm theo chiều dọc lệch nhau ít hơn nửa chiều cao chữ (lấy trung vị).
    """
    if not boxes:
        return []
    tolerance = statistics.median(box.height for box in boxes) / 2

    rows: list[list[OcrBox]] = []
    for box in sorted(boxes, key=lambda b: b.y_center):
        if rows and abs(box.y_center - rows[-1][0].y_center) < tolerance:
            rows[-1].append(box)
        else:
            rows.append([box])

    return [" ".join(b.text for b in sorted(row, key=lambda b: b.x0)) for row in rows]


# ---------------------------------------------------------------------------
# Bước 2: bóc từng trường
# ---------------------------------------------------------------------------

# Nhãn hay gặp trên biên lai của các app ngân hàng, viết KHÔNG DẤU, chữ thường.
# Không dấu vì OCR hay đọc sai dấu: "Số tiên", "Bẳng chữ", "Mã giao dich", "Tài khoán nhàn"...
LABELS = {
    "amount": r"so tien|amount",
    "amount_words": r"bang chu|in words",
    "account": r"tai khoan nhan|tk nhan|den tai khoan|tai khoan thu huong|so tai khoan|"
               r"to account|beneficiary",
    "code": r"ma giao dich|ma gd|ma tham chieu|so tham chieu|transaction|reference|ref no",
}
DATE_PATTERN = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})")
# Giờ: OCR hay đọc dấu ":" thành "." ("17.51"), nên chấp nhận cả hai, nhưng chỉ tìm trên dòng có ngày
TIME_PATTERN = re.compile(r"(?<![\d.,])(\d{1,2})[:.](\d{2})(?![\d.,])")

# Lỗi OCR hay gặp trong nhãn: "i" bị đọc thành "l", "1", "|" ("Mã glao dịch", "Thởl gian")
LABEL_CONFUSIONS = str.maketrans({"l": "i", "1": "i", "|": "i"})


def label_view(row: str) -> str:
    """Dạng để dò nhãn: bỏ dấu, chữ thường, sửa lỗi OCR hay gặp. Độ dài giữ nguyên như dòng gốc."""
    return strip_accents(row).lower().translate(LABEL_CONFUSIONS)


def value_after_label(rows: list[str], label_pattern: str) -> str | None:
    """Tìm dòng đầu tiên chứa nhãn, trả về phần chữ đứng SAU nhãn trên dòng GỐC (bỏ ":" ở đầu)."""
    for row in rows:
        match = re.search(label_pattern, label_view(row))
        if match:
            value = row[match.end():].strip(" :-")
            if value:
                return value
    return None


def find_amount(rows: list[str]) -> str:
    """Số tiền: ưu tiên dòng có nhãn "Số tiền"; không có thì lấy dòng có số kèm "VND" / "đ"."""
    value = value_after_label(rows, LABELS["amount"])
    if value and AMOUNT_PATTERN.search(value):
        return value
    for row in rows:
        if re.search(r"\d.*(vnd|vnđ|đ\b)", row, flags=re.IGNORECASE):
            return row
    return ""


def find_amount_words(rows: list[str]) -> str:
    """Số tiền bằng chữ: ưu tiên dòng có nhãn "Bằng chữ"; không có thì dòng đọc ra số và có chữ "đồng"."""
    value = value_after_label(rows, LABELS["amount_words"])
    if value:
        return value
    for row in rows:
        if "đồng" in row.lower() and parse_amount_words(row):
            return row
    return ""


def find_account(rows: list[str]) -> str:
    """Số tài khoản nhận: dãy số (có thể bị che bằng * hoặc X) đứng sau nhãn tài khoản."""
    value = value_after_label(rows, LABELS["account"])
    if not value:
        return ""
    match = re.search(r"[\dXx*][\dXx* ]{3,}\d", value)
    return match.group().strip() if match else ""


def find_code(rows: list[str]) -> str:
    """Mã giao dịch: chuỗi chữ + số dài ít nhất 6 ký tự, có ít nhất một chữ số, đứng sau nhãn."""
    value = value_after_label(rows, LABELS["code"])
    if not value:
        return ""
    for token in value.split():
        if len(token) >= 6 and token.isalnum() and any(ch.isdigit() for ch in token):
            return token
    return ""


def find_time(rows: list[str]) -> datetime | None:
    """Ngày (dd/mm/yyyy) và giờ (hh:mm, chấp nhận "hh.mm" do OCR đọc sai) trên dòng có ngày.

    Không thấy giờ thì trả về None, KHÔNG tự điền 00:00: giờ sai có thể làm app báo nhầm.
    """
    for row in rows:
        date = DATE_PATTERN.search(row)
        if date is None:
            continue
        row_without_date = row[:date.start()] + " " + row[date.end():]
        time = TIME_PATTERN.search(row_without_date)
        if time is None:
            return None
        day, month, year = (int(x) for x in date.groups())
        try:
            return datetime(year, month, day, int(time.group(1)), int(time.group(2)))
        except ValueError:    # ví dụ OCR đọc nhầm thành ngày 32/13 hay 25 giờ
            return None
    return None


def extract_receipt(boxes: list[OcrBox]) -> Receipt:
    """Ghép dòng rồi bóc mọi trường. Trường không tìm thấy để trống."""
    rows = group_rows(boxes)
    return Receipt(
        amount_text=find_amount(rows),
        amount_words=find_amount_words(rows),
        receiver_account=find_account(rows),
        transaction_code=find_code(rows),
        time=find_time(rows),
    )


def receipt_to_form(receipt: Receipt) -> dict:
    """Đổi kết quả bóc trường thành giá trị cho các ô nhập trong app (chỉ những trường tìm thấy).

    Tên khoá trùng với `key` của các ô trong app/streamlit_app.py.
    """
    form = {
        "amount_text": receipt.amount_text,
        "amount_words": receipt.amount_words,
        "receiver_account": receipt.receiver_account,
        "transaction_code": receipt.transaction_code,
    }
    form = {key: value for key, value in form.items() if value}
    if receipt.time is not None:
        form["receipt_date"] = receipt.time.date()
        form["receipt_time"] = receipt.time.time()
    return form
