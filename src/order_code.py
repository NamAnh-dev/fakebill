"""Mã đơn hàng có ký tự kiểm tra, để ghép tiền chuyển khoản với đúng đơn.

Ý tưởng: mỗi đơn có một mã ngắn, ví dụ "DH7K3MQ9". Khách ghi mã này vào nội dung chuyển khoản.
Khi ngân hàng báo "tiền về", ta tìm mã trong nội dung để biết tiền của đơn nào.

Vì sao cần ký tự kiểm tra (ký tự cuối)? Khách tự gõ mã nên có thể gõ sai một ký tự. Nếu mã gõ sai lại
trùng đúng mã của một đơn KHÁC, tiền sẽ bị ghi nhầm sang đơn đó và shop giao nhầm hàng. Ký tự kiểm tra
được tính từ các ký tự còn lại bằng thuật toán Luhn (cùng thuật toán dùng cho số thẻ ngân hàng), bản
"mod N" cho bảng chữ có 32 ký tự. Gõ sai MỘT ký tự bất kỳ thì ký tự kiểm tra không còn khớp, nên mã bị
coi là không hợp lệ và giao dịch được chuyển cho người kiểm tra tay, thay vì ghi nhầm.

Bảng chữ bỏ 0/O và 1/I vì dễ nhìn nhầm. Mã luôn viết HOA.
"""

import random
import re
import unicodedata

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 32 ký tự: không có 0, O, 1, I
PREFIX = "DH"                                   # "đơn hàng"
BODY_LENGTH = 5                                  # số ký tự ngẫu nhiên
CODE_LENGTH = len(PREFIX) + BODY_LENGTH + 1      # + 1 ký tự kiểm tra = 8 ký tự


def check_char(body: str) -> str:
    """Tính ký tự kiểm tra cho phần thân mã (thuật toán Luhn mod N, N = 32).

    Đi từ phải sang trái, nhân đôi giá trị của ký tự thứ 1, 3, 5... (tính từ phải), cộng dồn.
    Ký tự kiểm tra là ký tự làm tổng chia hết cho N.
    """
    n = len(ALPHABET)
    total = 0
    factor = 2
    for char in reversed(body):
        addend = factor * ALPHABET.index(char)
        total += addend // n + addend % n   # "cộng các chữ số" trong hệ cơ số N
        factor = 1 if factor == 2 else 2
    return ALPHABET[(n - total % n) % n]


def is_valid_code(code: str) -> bool:
    """Mã đúng dạng "DH" + 5 ký tự + 1 ký tự kiểm tra, và ký tự kiểm tra khớp."""
    if len(code) != CODE_LENGTH or not code.startswith(PREFIX):
        return False
    body = code[len(PREFIX):-1]
    if any(char not in ALPHABET for char in body + code[-1]):
        return False
    return check_char(body) == code[-1]


def new_order_code(rng: random.Random | None = None) -> str:
    """Tạo một mã đơn mới, ví dụ "DH7K3MQ9". Truyền rng để kết quả lặp lại được (dùng trong test)."""
    rng = rng or random.Random()
    body = "".join(rng.choice(ALPHABET) for _ in range(BODY_LENGTH))
    return PREFIX + body + check_char(body)


def normalize_memo(memo: str) -> str:
    """Chuẩn hoá nội dung chuyển khoản trước khi tìm mã.

    Ngân hàng hay sửa nội dung: bỏ dấu, viết hoa, chèn thêm tiền tố (ví dụ "MBVCB.1234.DH7K3MQ9.CT"),
    khách thì có thể gõ cách ("DH 7K3 MQ9") hoặc gạch ngang. Nên ta bỏ dấu, viết hoa và bỏ mọi ký tự
    không phải chữ / số.
    """
    plain = unicodedata.normalize("NFD", memo)
    plain = "".join(ch for ch in plain if unicodedata.category(ch) != "Mn")   # bỏ dấu thanh
    plain = plain.replace("đ", "d").replace("Đ", "D").upper()
    return re.sub(r"[^A-Z0-9]", "", plain)


def find_code_candidates(memo: str) -> list[str]:
    """Mọi chuỗi trông giống mã đơn trong nội dung ("DH" + 6 ký tự), kể cả chuỗi sai ký tự kiểm tra.

    Dùng để báo cho người kiểm tra tay biết khách có vẻ đã gõ mã nhưng gõ sai.
    """
    text = normalize_memo(memo)
    candidates = []
    start = text.find(PREFIX)
    while start != -1:
        piece = text[start:start + CODE_LENGTH]
        if len(piece) == CODE_LENGTH and piece not in candidates:
            candidates.append(piece)
        start = text.find(PREFIX, start + 1)
    return candidates


def find_valid_codes(memo: str) -> list[str]:
    """Các mã đơn HỢP LỆ (đúng ký tự kiểm tra) tìm thấy trong nội dung chuyển khoản."""
    return [code for code in find_code_candidates(memo) if is_valid_code(code)]
