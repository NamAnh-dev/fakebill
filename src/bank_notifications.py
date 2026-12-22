"""Đọc thông báo biến động số dư ("tiền về") thành một giao dịch có cấu trúc.

Đây là nguồn sự thật của FakeBill v2: bill khách gửi chỉ là một tấm ảnh, còn thông báo biến động số dư
là bản ghi của NGÂN HÀNG cho thấy tiền đã thực sự vào tài khoản của bạn.

Hai đường vào:
1. Webhook: một dịch vụ trung gian (ví dụ SePay, Casso) theo dõi tài khoản và gửi giao dịch dạng JSON.
   Schema trong `from_webhook` là schema TỰ ĐẶT cho bản demo; tích hợp thật phải đọc tài liệu của dịch vụ.
2. Tin nhắn / thông báo trên điện thoại: chủ shop dán vào app. Mỗi ngân hàng một kiểu viết; các mẫu trong
   test là mẫu TỰ SOẠN theo dạng hay gặp, chưa đối chiếu với thông báo thật của từng ngân hàng.

Nguyên tắc giống phần OCR: không chắc thì trả về None ("không đọc được"), KHÔNG đoán số tiền.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from src.vn_money import parse_amount_digits, strip_accents


@dataclass
class Transaction:
    """Một giao dịch trên tài khoản của shop."""

    id: str                         # mã duy nhất: dùng để bỏ qua thông báo bị gửi trùng
    amount: int                     # > 0: tiền vào, < 0: tiền ra
    memo: str                       # nội dung chuyển khoản
    time: datetime | None = None
    account: str | None = None      # số tài khoản nhận (của shop)
    source: str = "sms"             # "sms" hoặc "webhook"

    @property
    def is_incoming(self) -> bool:
        return self.amount > 0


VIETNAM_TIME = timezone(timedelta(hours=7))

# Số tiền có dấu + / - đứng trước. Dấu không được đứng sau chữ số, để không đọc nhầm ngày "19-12-2026"
# thành "-12".
SIGNED_AMOUNT = re.compile(r"(?<![\w.,])([+-])\s?(\d{1,3}(?:[.,]\d{3})+|\d+)")
# Số tiền đứng sau chữ "tăng" / "giảm" (thông báo viết bằng lời, không có dấu +/-)
WORDED_AMOUNT = re.compile(r"\b(tang|giam)\s*:?\s*(\d{1,3}(?:[.,]\d{3})+|\d+)")
# Ngày giờ: "19-12-2026 10:15:02", "19/12/26 10:15" hoặc giờ đứng trước: "10:15 19/12/2026"
DATE_THEN_TIME = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?")
TIME_THEN_DATE = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s+(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})")
# Chữ đánh dấu phần nội dung chuyển khoản (tìm trên chuỗi đã bỏ dấu, viết thường)
MEMO_MARKERS = re.compile(r"(noi dung giao dich|noi dung|\bnd|\bref|\bmo ta)\s*[:.]?\s*")
ACCOUNT = re.compile(r"(?:\btk|tai khoan)\s*:?\s*(?:[a-z]{2,6}\s+)?(\d{6,19})")


def make_datetime(day: str, month: str, year: str, hour: str, minute: str, second: str | None) -> datetime:
    full_year = int(year) + 2000 if len(year) == 2 else int(year)
    return datetime(full_year, int(month), int(day), int(hour), int(minute), int(second or 0))


def read_time(text: str) -> datetime | None:
    """Lấy ngày giờ đầu tiên trong thông báo. Ngày không hợp lệ (ví dụ 31/02) thì trả về None."""
    try:
        match = DATE_THEN_TIME.search(text)
        if match:
            day, month, year, hour, minute, second = match.groups()
            return make_datetime(day, month, year, hour, minute, second)
        match = TIME_THEN_DATE.search(text)
        if match:
            hour, minute, second, day, month, year = match.groups()
            return make_datetime(day, month, year, hour, minute, second)
    except ValueError:
        return None
    return None


def read_amount(text: str, plain: str) -> int | None:
    """Số tiền có dấu: dương là tiền vào, âm là tiền ra. Không thấy thì None.

    Chỉ đọc phần TRƯỚC nội dung chuyển khoản. Nội dung do KHÁCH gõ, nên không được tin: khách chuyển 10.000đ
    mà ghi "+5,000,000" vào nội dung thì số tiền vẫn phải là 10.000đ.
    """
    memo = MEMO_MARKERS.search(plain)
    if memo:
        text, plain = text[:memo.start()], plain[:memo.start()]
    signed = SIGNED_AMOUNT.search(text)
    worded = WORDED_AMOUNT.search(plain)
    if signed and worded:
        return None   # hai cách viết số tiền trong cùng một tin: không biết tin số nào, không đoán
    if signed:
        sign, number = signed.groups()
        value = parse_amount_digits(number)
        return value if sign == "+" else -value
    if worded:
        word, number = worded.groups()
        value = parse_amount_digits(number)
        return value if word == "tang" else -value
    return None


def read_memo(text: str, plain: str) -> str:
    """Phần nội dung chuyển khoản: từ chữ đánh dấu ("ND:", "Nội dung:", "Ref") tới hết câu / dấu "|".

    Tìm chữ đánh dấu trên chuỗi đã bỏ dấu `plain` (cùng độ dài với `text`), rồi cắt trên chuỗi gốc.
    """
    match = MEMO_MARKERS.search(plain)
    if match is None:
        return ""
    rest = text[match.end():]
    return rest.split("|")[0].strip()


def parse_notification(text: str) -> Transaction | None:
    """Đọc một thông báo biến động số dư. Không đọc được số tiền thì trả về None.

    Ví dụ:
        >>> tx = parse_notification("TK 0123456789 +1,250,000VND luc 19-12-2026 10:15. ND: DH7K3MQ9")
        >>> tx.amount, tx.memo
        (1250000, 'DH7K3MQ9')
    """
    text = " ".join(text.split())          # gộp xuống dòng, dấu cách thừa
    plain = strip_accents(text).lower()    # cùng độ dài với text
    amount = read_amount(text, plain)
    if amount is None or amount == 0:
        return None
    account = ACCOUNT.search(plain)
    # Thông báo không có mã giao dịch: tự tạo mã từ nội dung, để cùng một tin dán hai lần thì trùng mã
    digest = hashlib.sha1(plain.encode("utf-8")).hexdigest()[:16]
    return Transaction(
        id=f"sms-{digest}",
        amount=amount,
        memo=read_memo(text, plain),
        time=read_time(text),
        account=account.group(1) if account else None,
        source="sms",
    )


def to_vietnam_time(time: datetime) -> datetime:
    """Đổi giờ có múi giờ ("...+07:00", "...Z") về giờ Việt Nam không ghi múi giờ, cùng kiểu với giờ tạo đơn.

    Python không cho trừ hai mốc giờ khi chỉ một bên có múi giờ (TypeError), nên phải đưa về một kiểu.
    """
    if time.tzinfo is None:
        return time
    return time.astimezone(VIETNAM_TIME).replace(tzinfo=None)


def from_webhook(data: dict) -> Transaction:
    """Chuyển JSON từ webhook (schema tự đặt) thành Transaction. Thiếu trường bắt buộc thì ValueError.

    Schema: {"id": "...", "amount": 1250000, "content": "DH7K3MQ9", "time": "2026-12-19T10:15:00",
             "account": "0123456789"}; "amount" âm là tiền ra.
    """
    missing = [key for key in ("id", "amount", "content") if key not in data]
    if missing:
        raise ValueError(f"Webhook thiếu trường: {', '.join(missing)}")
    time = data.get("time")
    return Transaction(
        id=f"webhook-{data['id']}",
        amount=int(data["amount"]),
        memo=str(data["content"]),
        time=to_vietnam_time(datetime.fromisoformat(time)) if time else None,
        account=data.get("account"),
        source="webhook",
    )
