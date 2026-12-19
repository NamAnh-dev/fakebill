"""Đối soát: ghép một giao dịch tiền vào với đúng đơn hàng, và quyết định đơn đã giao được chưa.

QUY TẮC QUAN TRỌNG NHẤT (cả file chỉ để giữ quy tắc này):
    Đơn chỉ "giao được" khi TIỀN THẬT đã về (theo thông báo của ngân hàng), nội dung chuyển khoản có
    ĐÚNG MÃ của đơn đó, và tổng tiền đã nhận >= số tiền của đơn.

Không bao giờ tự ghi tiền cho một đơn chỉ vì "số tiền trùng khớp". Hai đơn cùng 250.000đ là chuyện bình
thường; ghép theo số tiền thì tiền của khách A có thể bị tính cho khách B. Khi không chắc, giao dịch
được đưa vào hàng chờ để chủ shop kiểm tra tay, kèm gợi ý (chỉ là gợi ý, không tự ghi).
"""

from dataclasses import dataclass, field

from src.bank_notifications import Transaction
from src.order_code import ALPHABET, find_code_candidates, find_valid_codes

# Kết quả ghép một giao dịch
MATCHED = "matched"      # đã ghi tiền cho một đơn
MANUAL = "manual"        # chủ shop phải kiểm tra tay
IGNORED = "ignored"      # không liên quan (tiền ra)
DUPLICATE = "duplicate"  # thông báo bị gửi trùng, đã bỏ qua

# Trạng thái đơn
UNPAID = "Chưa thấy tiền"
PARTIAL = "Thiếu tiền"
PAID = "Đã nhận đủ"
OVERPAID = "Nhận dư"


@dataclass
class Match:
    kind: str                       # MATCHED / MANUAL / IGNORED
    order_code: str | None          # đơn được ghi tiền (chỉ khi kind == MATCHED)
    reason: str                     # giải thích cho chủ shop
    suggestions: list[str] = field(default_factory=list)   # gợi ý cho người kiểm tra tay


def order_status(amount: int, paid: int) -> str:
    """Trạng thái đơn theo tổng tiền đã nhận."""
    if paid <= 0:
        return UNPAID
    if paid < amount:
        return PARTIAL
    if paid == amount:
        return PAID
    return OVERPAID


def can_ship(amount: int, paid: int) -> bool:
    """Giao hàng được khi đã nhận đủ (hoặc dư) tiền."""
    return paid >= amount


def one_char_apart(a: str, b: str) -> bool:
    """Hai mã khác nhau đúng 1 ký tự, hoặc đảo 2 ký tự cạnh nhau (các lỗi gõ hay gặp)."""
    if len(a) != len(b) or a == b:
        return False
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    if len(diff) == 1:
        return True
    return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]


def suggest_orders(tx: Transaction, candidates: list[str], unpaid: dict[str, int]) -> list[str]:
    """Gợi ý đơn có thể là của giao dịch này: mã gần giống mã khách gõ, hoặc cùng số tiền."""
    similar = [code for code in unpaid for cand in candidates if one_char_apart(code, cand)]
    same_amount = [code for code, amount in unpaid.items() if amount == tx.amount]
    suggestions = []
    for code in similar + same_amount:
        if code not in suggestions:
            suggestions.append(code)
    return suggestions


def match_transaction(tx: Transaction, orders: dict[str, int], unpaid: dict[str, int]) -> Match:
    """Ghép một giao dịch với đơn hàng.

    orders: mọi đơn của shop {mã: số tiền}; unpaid: các đơn chưa nhận đủ tiền (dùng để gợi ý).
    """
    if not tx.is_incoming:
        return Match(IGNORED, None, "Tiền ra khỏi tài khoản, không phải tiền khách trả")

    codes = [code for code in find_valid_codes(tx.memo) if code in orders]
    if len(codes) == 1:
        return Match(MATCHED, codes[0], f"Nội dung có mã đơn {codes[0]}")
    if len(codes) > 1:
        return Match(MANUAL, None, f"Nội dung có nhiều mã đơn ({', '.join(codes)}): cần chia tiền bằng tay",
                     suggestions=codes)

    candidates = [c for c in find_code_candidates(tx.memo) if all(ch in ALPHABET for ch in c[2:])]
    if candidates:
        reason = (f"Nội dung có mã {', '.join(candidates)} nhưng mã sai hoặc không có đơn nào như vậy "
                  "(có thể khách gõ nhầm)")
    else:
        reason = "Nội dung chuyển khoản không có mã đơn"
    return Match(MANUAL, None, reason, suggestions=suggest_orders(tx, candidates, unpaid))
