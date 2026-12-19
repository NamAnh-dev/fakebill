"""Test cho mô phỏng đơn hàng và bản đo đối soát (chạy bản nhỏ cho nhanh)."""

import random
from datetime import datetime

import pytest

from src.evaluate_reconcile import evaluate
from src.simulate_orders import BEHAVIORS, payments_for, simulate_case


@pytest.mark.parametrize("behavior, should_ship", [
    ("quét QR", True), ("chuyển 2 lần", True), ("chuyển dư", True), ("quên ghi mã", True),
    ("gõ sai 1 ký tự", True), ("chuyển thiếu", False), ("bill giả, không chuyển", False),
])
def test_behaviors_pay_what_they_should(behavior, should_ship):
    rng = random.Random(0)
    paid = sum(amount for amount, _ in payments_for("DHABCDEF", 250_000, behavior, rng))
    assert (paid >= 250_000) == should_ship


def test_every_behavior_is_known():
    rng = random.Random(1)
    for behavior, _ in BEHAVIORS:
        payments_for("DHABCDEF", 250_000, behavior, rng)     # không báo lỗi "kiểu khách lạ"


def test_duplicate_notification_case_repeats_same_id():
    rng = random.Random(2)
    for index in range(300):
        case = simulate_case("DHABCDEF", 250_000, rng, datetime(2026, 12, 19, 8), index)
        if case.behavior == "thông báo gửi trùng":
            assert case.notifications[0].id == case.notifications[1].id
            assert case.really_paid == 250_000         # chỉ chuyển MỘT lần
            return
    pytest.fail("Không gặp ca thông báo trùng trong 300 đơn")


def test_fakebill_never_ships_unpaid_orders_in_simulation():
    """Quy tắc quan trọng nhất, kiểm tra trên đủ mọi kiểu khách."""
    result = evaluate(seed=5, n_orders=200)
    assert result["fakebill"]["wrong_ship"] == 0
    assert result["fakebill_raw"]["over_counted"] == 0
    # Cách "thấy đúng số tiền là giao" thì có giao nhầm, đây là lý do làm FakeBill v2
    assert result["amount"]["wrong_ship"] > 0
