"""Test cho src/reconcile.py và src/ledger.py: ghép tiền về với đúng đơn."""

import random
from datetime import datetime

import pytest

from src.bank_notifications import Transaction, from_webhook
from src.ledger import Ledger
from src.order_code import ALPHABET, check_char
from src.reconcile import (
    DUPLICATE,
    IGNORED,
    MANUAL,
    MATCHED,
    OVERPAID,
    PAID,
    PARTIAL,
    UNPAID,
    one_char_apart,
    order_status,
)


@pytest.fixture
def ledger(tmp_path):
    return Ledger(tmp_path / "test.db")


def tx(tx_id: str, amount: int, memo: str) -> Transaction:
    return Transaction(id=tx_id, amount=amount, memo=memo)


# --- Trạng thái đơn ----------------------------------------------------------

@pytest.mark.parametrize("paid, status", [(0, UNPAID), (100, PARTIAL), (250, PAID), (300, OVERPAID)])
def test_order_status(paid, status):
    assert order_status(250, paid) == status


def test_one_char_apart():
    assert one_char_apart("DHABCDE7", "DHABCDF7")        # sai 1 ký tự
    assert one_char_apart("DHABCDE7", "DHBACDE7")        # đảo 2 ký tự cạnh nhau
    assert not one_char_apart("DHABCDE7", "DHABCDE7")    # giống hệt
    assert not one_char_apart("DHABCDE7", "DHXYCDE7")    # sai 2 ký tự


# --- Ghép giao dịch ----------------------------------------------------------

def test_exact_payment_with_code_can_ship(ledger):
    code = ledger.create_order(250_000, rng=random.Random(0))
    result = ledger.record(tx("t1", 250_000, f"MBVCB.123.{code}.CT"))
    assert result.kind == MATCHED and result.order_code == code
    order = ledger.order(code)
    assert order.status == PAID and order.can_ship


def test_partial_then_rest_in_two_transfers(ledger):
    code = ledger.create_order(500_000, rng=random.Random(1))
    ledger.record(tx("t1", 200_000, code))
    assert ledger.order(code).status == PARTIAL and not ledger.order(code).can_ship
    ledger.record(tx("t2", 300_000, f"tra not {code}"))
    assert ledger.order(code).status == PAID and ledger.order(code).can_ship


def test_duplicate_notification_counts_once(ledger):
    code = ledger.create_order(250_000, rng=random.Random(2))
    ledger.record(tx("same-id", 250_000, code))
    second = ledger.record(tx("same-id", 250_000, code))
    assert second.kind == DUPLICATE
    assert ledger.order(code).paid == 250_000


def test_no_code_goes_to_manual_queue_with_same_amount_suggestion(ledger):
    rng = random.Random(3)
    code_a = ledger.create_order(250_000, rng=rng)
    ledger.create_order(990_000, rng=rng)
    result = ledger.record(tx("t1", 250_000, "chuyen tien mua ao"))
    assert result.kind == MANUAL and result.order_code is None
    assert result.suggestions == [code_a]                       # chỉ GỢI Ý, không tự ghi
    assert ledger.order(code_a).status == UNPAID
    assert [row["id"] for row in ledger.manual_queue()] == ["t1"]


def test_same_amount_suggestions_put_nearest_order_first(ledger):
    """Nhiều đơn cùng số tiền: đơn tạo gần lúc tiền về nhất được gợi ý đầu tiên."""
    rng = random.Random(13)
    old = ledger.create_order(250_000, rng=rng, now=datetime(2026, 12, 19, 8, 0))
    recent = ledger.create_order(250_000, rng=rng, now=datetime(2026, 12, 19, 10, 0))
    payment = Transaction(id="t1", amount=250_000, memo="ck", time=datetime(2026, 12, 19, 10, 5))
    assert ledger.record(payment).suggestions == [recent, old]


def test_same_amount_never_auto_matches(ledger):
    """Hai đơn cùng số tiền, giao dịch không có mã: KHÔNG được ghi cho đơn nào."""
    rng = random.Random(4)
    codes = [ledger.create_order(250_000, rng=rng) for _ in range(2)]
    result = ledger.record(tx("t1", 250_000, "ck"))
    assert result.kind == MANUAL and sorted(result.suggestions) == sorted(codes)
    assert all(not ledger.order(c).can_ship for c in codes)


def test_typo_in_code_goes_to_manual_with_suggestion(ledger):
    code = ledger.create_order(250_000, rng=random.Random(5))
    wrong = next(ch for ch in ALPHABET if ch != code[3])
    typo = code[:3] + wrong + code[4:]
    result = ledger.record(tx("t1", 250_000, f"ck {typo}"))
    assert result.kind == MANUAL and "gõ nhầm" in result.reason
    assert result.suggestions == [code]
    assert not ledger.order(code).can_ship


def test_code_of_unknown_order_is_not_matched(ledger):
    valid_but_unknown = "DHABCDE" + check_char("ABCDE")    # mã đúng dạng nhưng shop không có đơn này
    ledger.create_order(250_000, rng=random.Random(6))
    result = ledger.record(tx("t1", 250_000, valid_but_unknown))
    assert result.kind == MANUAL


def test_two_codes_in_one_transfer_needs_manual_split(ledger):
    rng = random.Random(7)
    a, b = ledger.create_order(100_000, rng=rng), ledger.create_order(150_000, rng=rng)
    result = ledger.record(tx("t1", 250_000, f"{a} {b}"))
    assert result.kind == MANUAL and set(result.suggestions) == {a, b}


def test_outgoing_money_is_ignored(ledger):
    code = ledger.create_order(250_000, rng=random.Random(8))
    result = ledger.record(tx("t1", -250_000, code))
    assert result.kind == IGNORED and ledger.order(code).paid == 0
    assert ledger.manual_queue() == []


def test_paying_with_another_orders_code_does_not_pay_this_order(ledger):
    """Kẻ gian trả tiền cho đơn rẻ A rồi nói là đã trả đơn đắt B: B vẫn chưa giao được."""
    rng = random.Random(9)
    cheap, expensive = ledger.create_order(10_000, rng=rng), ledger.create_order(2_000_000, rng=rng)
    ledger.record(tx("t1", 10_000, cheap))
    assert ledger.order(cheap).can_ship and not ledger.order(expensive).can_ship


def test_manual_assign(ledger):
    code = ledger.create_order(250_000, rng=random.Random(10))
    ledger.record(tx("t1", 250_000, "khong ghi ma"))
    ledger.assign("t1", code)
    assert ledger.order(code).can_ship and ledger.manual_queue() == []
    with pytest.raises(ValueError):
        ledger.assign("t1", code)          # đã gán rồi, không gán lần hai


def test_assign_to_missing_order_fails(ledger):
    ledger.record(tx("t1", 250_000, "khong ghi ma"))
    with pytest.raises(ValueError, match="Không có đơn"):
        ledger.assign("t1", "DHXXXXXX")


def test_order_codes_are_unique_and_amount_must_be_positive(ledger):
    rng = random.Random(11)
    codes = {ledger.create_order(1_000, rng=rng) for _ in range(200)}
    assert len(codes) == 200
    with pytest.raises(ValueError):
        ledger.create_order(0)


def test_same_receipt_code_on_two_orders_is_reported(ledger):
    assert ledger.remember_receipt("FT26353112233", "DHAAAAAA") == []
    # Kiểm tra lại cùng bill cho cùng đơn: không phải dùng lại
    assert ledger.remember_receipt("FT26353112233", "DHAAAAAA") == []
    # Cùng mã giao dịch (viết khác: chữ thường, có cách) xuất hiện ở đơn khác: báo
    previous = ledger.remember_receipt("ft 2635 3112233", "DHBBBBBB")
    assert [row["order_code"] for row in previous] == ["DHAAAAAA", "DHAAAAAA"]


def test_empty_receipt_code_is_ignored(ledger):
    assert ledger.remember_receipt("  ", "DHAAAAAA") == []


def test_data_survives_reopening(tmp_path):
    path = tmp_path / "shop.db"
    code = Ledger(path).create_order(250_000, rng=random.Random(12))
    Ledger(path).record(tx("t1", 250_000, code))
    assert Ledger(path).order(code).can_ship


# --- Các lỗi tìm thấy khi rà soát 22/12/2026 (giữ test để lỗi không quay lại) ---

def test_same_payment_from_webhook_and_sms_is_not_added_twice(ledger):
    """Khách trả một nửa, webhook và tin nhắn cùng báo. Trước khi sửa: cộng thành đủ tiền -> giao nhầm."""
    code = ledger.create_order(500_000, rng=random.Random(5))
    ledger.record(Transaction("webhook-1", 250_000, code, source="webhook"))
    result = ledger.record(Transaction("sms-abc", 250_000, code, source="sms"))
    assert result.kind == MANUAL and result.suggestions == [code]
    assert ledger.order(code).paid == 250_000 and not ledger.order(code).can_ship


def test_two_equal_payments_on_the_same_channel_are_both_counted(ledger):
    code = ledger.create_order(500_000, rng=random.Random(6))
    ledger.record(Transaction("webhook-1", 250_000, code, source="webhook"))
    assert ledger.record(Transaction("webhook-2", 250_000, code, source="webhook")).kind == MATCHED
    assert ledger.order(code).can_ship


def test_webhook_with_timezone_does_not_crash_the_suggestions(ledger):
    code = ledger.create_order(300_000, rng=random.Random(7))
    tx_with_zone = from_webhook({"id": 9, "amount": 300_000, "content": "quen ghi ma",
                                 "time": "2026-12-22T10:15:00+07:00"})
    result = ledger.record(tx_with_zone)
    assert result.kind == MANUAL and result.suggestions == [code]
