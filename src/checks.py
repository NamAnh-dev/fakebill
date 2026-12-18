"""Kiểm tra một biên lai chuyển khoản: các thông tin trên biên lai có mâu thuẫn với nhau không?

Đầu vào là các TRƯỜNG đã đọc từ biên lai (người dùng nhập / sửa trong app; sau này có thể do OCR đọc).
Mỗi công cụ kiểm tra trả về một bằng chứng có điểm, giống Scam Hunter:
    +3  mâu thuẫn rõ ràng (số tiền bằng số khác bằng chữ, chuyển tới tài khoản khác...)
    +1  điều bất thường nhẹ (thiếu mã giao dịch...)
    -1  điều khớp đúng (tài khoản nhận đúng là của bạn)

Kết luận KHÔNG BAO GIỜ là "biên lai thật". Biên lai chỉ là một tấm ảnh, ai cũng sửa được.
Cách chắc chắn duy nhất: mở app ngân hàng của BẠN, xem tiền đã vào tài khoản chưa.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.vietqr import VietQR
from src.vn_money import parse_amount_digits, parse_amount_words

SUSPICIOUS_POINTS = 3
ALWAYS_ADVICE = ("Biên lai chỉ là một tấm ảnh, ai cũng sửa được. Hãy mở app ngân hàng của bạn "
                 "và xem tiền đã thực sự vào tài khoản chưa, trước khi giao hàng.")


@dataclass
class Receipt:
    """Các trường đọc được từ một biên lai. Trường nào không có thì để None hoặc chuỗi rỗng."""

    amount_text: str = ""          # ví dụ "1.250.000 VND"
    amount_words: str = ""         # ví dụ "Một triệu hai trăm năm mươi nghìn đồng"
    receiver_account: str = ""     # số tài khoản người nhận ghi trên biên lai (có thể bị che "****6789")
    transaction_code: str = ""     # mã giao dịch / mã tham chiếu
    time: datetime | None = None   # thời gian giao dịch ghi trên biên lai


@dataclass
class Finding:
    check: str
    message: str
    points: int


@dataclass
class ReceiptReport:
    findings: list[Finding] = field(default_factory=list)

    @property
    def total_points(self) -> int:
        return sum(f.points for f in self.findings)

    @property
    def verdict(self) -> str:
        if self.total_points >= SUSPICIOUS_POINTS:
            return "Đáng ngờ: rất có thể biên lai đã bị sửa"
        return "Chưa thấy mâu thuẫn trên biên lai (vẫn phải kiểm tra trong app ngân hàng)"

    @property
    def is_suspicious(self) -> bool:
        return self.total_points >= SUSPICIOUS_POINTS


# ---------------------------------------------------------------------------
# Các công cụ kiểm tra
# ---------------------------------------------------------------------------

def check_amount_words(receipt: Receipt) -> Finding | None:
    """Số tiền bằng số và bằng chữ có khớp nhau không?"""
    digits = parse_amount_digits(receipt.amount_text) if receipt.amount_text else None
    words = parse_amount_words(receipt.amount_words) if receipt.amount_words else None
    if digits is None or words is None:
        return None
    if digits != words:
        return Finding("amount_words", f"Số tiền bằng số ({digits:,}) KHÁC bằng chữ ({words:,})", 3)
    return Finding("amount_words", f"Số tiền bằng số và bằng chữ khớp nhau ({digits:,})", 0)


def normalize_account(account: str) -> str:
    """Bỏ dấu cách, dấu chấm, gạch ngang: "0123 456 789" -> "0123456789"."""
    return "".join(ch for ch in account if ch.isalnum()).upper()


def check_receiver(receipt: Receipt, my_qr: VietQR | None) -> Finding | None:
    """Tài khoản nhận trên biên lai có đúng là tài khoản của bạn (lấy từ mã VietQR của bạn) không?"""
    if my_qr is None or not receipt.receiver_account:
        return None
    on_receipt = normalize_account(receipt.receiver_account)
    mine = normalize_account(my_qr.account)

    # Một số app che bớt số tài khoản, ví dụ "******6789": khi đó chỉ so các số còn thấy được
    visible = on_receipt.lstrip("*X")
    if visible and mine.endswith(visible) and len(visible) >= 4:
        return Finding("receiver", f"Tài khoản nhận khớp với tài khoản của bạn ({my_qr.bank_name})", -1)
    return Finding("receiver", f"Tài khoản nhận trên biên lai ({receipt.receiver_account}) KHÔNG phải "
                               f"tài khoản của bạn ({my_qr.account}, {my_qr.bank_name})", 3)


def check_expected_amount(receipt: Receipt, expected_amount: int | None) -> Finding | None:
    """Số tiền trên biên lai có bằng số tiền khách phải trả không?"""
    digits = parse_amount_digits(receipt.amount_text) if receipt.amount_text else None
    if expected_amount is None or digits is None:
        return None
    if digits < expected_amount:
        return Finding("expected_amount",
                       f"Biên lai ghi {digits:,}đ, ÍT hơn số tiền phải trả ({expected_amount:,}đ)", 3)
    return None


def check_time(receipt: Receipt, now: datetime) -> Finding | None:
    """Thời gian trên biên lai có hợp lý không?"""
    if receipt.time is None:
        return Finding("time", "Không có thời gian giao dịch trên biên lai", 1)
    if receipt.time > now + timedelta(minutes=5):   # cho phép lệch đồng hồ vài phút
        return Finding("time", f"Thời gian trên biên lai ({receipt.time:%H:%M %d/%m/%Y}) ở TƯƠNG LAI", 3)
    if now - receipt.time > timedelta(days=1):
        return Finding("time", f"Biên lai từ hơn 1 ngày trước ({receipt.time:%d/%m/%Y}): có thể là "
                               "biên lai cũ được gửi lại", 1)
    return None


def check_transaction_code(receipt: Receipt) -> Finding | None:
    """Biên lai thật luôn có mã giao dịch / mã tham chiếu."""
    if not receipt.transaction_code.strip():
        return Finding("transaction_code", "Không có mã giao dịch / mã tham chiếu", 1)
    return None


def check_image_edits(suspicious_cell_count: int | None) -> Finding | None:
    """Kết quả ELA (soi dấu vết chỉnh ảnh). Trọng số thấp vì ELA hay báo nhầm và chỉ có nghĩa với JPEG."""
    if suspicious_cell_count:
        return Finding("image_edits", f"ELA thấy {suspicious_cell_count} vùng ảnh có dấu hiệu được chỉnh "
                                      "sửa sau (chỉ là gợi ý, cần người nhìn lại)", 1)
    return None


def check_receipt(receipt: Receipt, my_qr: VietQR | None = None, expected_amount: int | None = None,
                  suspicious_cell_count: int | None = None, now: datetime | None = None) -> ReceiptReport:
    """Chạy mọi công cụ kiểm tra, gom các bằng chứng tìm được."""
    now = now or datetime.now()
    findings = [
        check_amount_words(receipt),
        check_receiver(receipt, my_qr),
        check_expected_amount(receipt, expected_amount),
        check_time(receipt, now),
        check_transaction_code(receipt),
        check_image_edits(suspicious_cell_count),
    ]
    return ReceiptReport([f for f in findings if f is not None])
