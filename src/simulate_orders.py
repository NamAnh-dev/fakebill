"""Mô phỏng khách hàng trả tiền cho đơn, kèm các ca khó, để đo bộ đối soát.

MỌI tỉ lệ dưới đây là GIẢ ĐỊNH của mình (chưa có số liệu thật về việc khách hay quên ghi mã thế nào).
Mô phỏng dùng để kiểm tra code làm đúng quy tắc trong mọi ca khó, và để so với các cách làm phổ biến;
nó KHÔNG cho biết tỉ lệ ngoài đời.
"""

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.bank_notifications import Transaction
from src.order_code import ALPHABET

# Giá hay gặp ở shop online: nhiều đơn trùng số tiền, đúng là chỗ "ghép theo số tiền" dễ sai
COMMON_PRICES = [99_000, 150_000, 199_000, 250_000, 350_000, 499_000, 1_250_000]

# (kiểu khách, tỉ lệ giả định)
BEHAVIORS = [
    ("quét QR", 0.45),
    ("gõ tay mã (chữ thường, có cách)", 0.15),
    ("ngân hàng chèn tiền tố", 0.10),
    ("chuyển 2 lần", 0.05),
    ("chuyển thiếu", 0.04),
    ("chuyển dư", 0.02),
    ("quên ghi mã", 0.06),
    ("gõ sai 1 ký tự", 0.03),
    ("đảo 2 ký tự", 0.02),
    ("nội dung bị cắt", 0.02),
    ("thông báo gửi trùng", 0.03),
    ("bill giả, không chuyển", 0.03),
]
MEMO_LIMIT = 25   # giả định: ngân hàng cắt nội dung dài quá 25 ký tự


@dataclass
class Case:
    """Một đơn hàng và những gì thực sự xảy ra."""

    order_code: str
    amount: int
    behavior: str
    really_paid: int                          # số tiền khách THỰC SỰ chuyển cho đơn này
    notifications: list[Transaction] = field(default_factory=list)   # ngân hàng báo (có thể trùng)
    sent_receipt: bool = True                 # khách có gửi ảnh bill không

    @property
    def should_ship(self) -> bool:
        return self.really_paid >= self.amount


def pick_price(rng: random.Random) -> int:
    if rng.random() < 0.7:
        return rng.choice(COMMON_PRICES)
    return rng.randrange(50, 3000) * 1000


def pick_behavior(rng: random.Random) -> str:
    names, weights = zip(*BEHAVIORS, strict=True)
    return rng.choices(names, weights=weights)[0]


def typo(code: str, rng: random.Random) -> str:
    position = rng.randrange(2, len(code))
    wrong = rng.choice([ch for ch in ALPHABET if ch != code[position]])
    return code[:position] + wrong + code[position + 1:]


def swap(code: str, rng: random.Random) -> str:
    position = rng.randrange(2, len(code) - 1)
    return code[:position] + code[position + 1] + code[position] + code[position + 2:]


def payments_for(code: str, amount: int, behavior: str, rng: random.Random) -> list[tuple[int, str]]:
    """Các lần chuyển tiền thật (số tiền, nội dung) của khách theo từng kiểu."""
    if behavior == "quét QR":
        return [(amount, code)]
    if behavior == "gõ tay mã (chữ thường, có cách)":
        return [(amount, f"ck {code[:2]} {code[2:5]} {code[5:]}".lower())]
    if behavior == "ngân hàng chèn tiền tố":
        return [(amount, f"MBVCB.{rng.randrange(10**6, 10**7)}.{code}.CT")]
    if behavior == "chuyển 2 lần":
        first = rng.randrange(1, amount // 1000) * 1000
        return [(first, code), (amount - first, f"tra not {code}")]
    if behavior == "chuyển thiếu":
        return [(amount - rng.randrange(1, max(2, amount // 2000)) * 1000, code)]
    if behavior == "chuyển dư":
        return [(amount + rng.choice([1_000, 10_000, 50_000]), code)]
    if behavior == "quên ghi mã":
        return [(amount, rng.choice(["chuyen tien", "Nguyen Van A chuyen khoan", "mua hang"]))]
    if behavior == "gõ sai 1 ký tự":
        return [(amount, typo(code, rng))]
    if behavior == "đảo 2 ký tự":
        return [(amount, swap(code, rng))]
    if behavior == "nội dung bị cắt":
        return [(amount, f"Nguyen Thi Bich Ngoc thanh toan don hang {code}"[:MEMO_LIMIT])]
    if behavior == "thông báo gửi trùng":
        return [(amount, code)]
    if behavior == "bill giả, không chuyển":
        return []
    raise ValueError(f"Kiểu khách lạ: {behavior}")


def simulate_case(code: str, amount: int, rng: random.Random, start: datetime, index: int) -> Case:
    behavior = pick_behavior(rng)
    payments = payments_for(code, amount, behavior, rng)
    notifications = []
    for i, (paid, memo) in enumerate(payments):
        time = start + timedelta(minutes=rng.randrange(1, 120))
        notifications.append(Transaction(id=f"sim-{index}-{i}", amount=paid, memo=memo, time=time,
                                         source="webhook"))
    if behavior == "thông báo gửi trùng":
        first = notifications[0]
        notifications.append(Transaction(first.id, first.amount, first.memo,
                                         first.time + timedelta(seconds=30), source="webhook"))
    really_paid = sum(paid for paid, _ in payments)
    return Case(code, amount, behavior, really_paid, notifications)
