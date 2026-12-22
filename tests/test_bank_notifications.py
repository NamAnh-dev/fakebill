"""Test cho src/bank_notifications.py.

Các thông báo dưới đây là mẫu TỰ SOẠN theo dạng hay gặp, không chép từ ngân hàng cụ thể nào.
"""

from datetime import datetime

import pytest

from src.bank_notifications import from_webhook, parse_notification

# (thông báo, số tiền, nội dung, thời gian, số tài khoản)
SAMPLES = [
    ("TK 0123456789 +1,250,000VND luc 19-12-2026 10:15:02. SD 5,000,000VND. ND: DH7K3MQ9 thanh toan",
     1_250_000, "DH7K3MQ9 thanh toan", datetime(2026, 12, 19, 10, 15, 2), "0123456789"),
    ("So du TK VCB 0123456789 +250,000 VND luc 19-12-2026 08:01:00. So du 3,000,000 VND. "
     "Ref MBVCB.3312345.DH7K3MQ9.CT",
     250_000, "MBVCB.3312345.DH7K3MQ9.CT", datetime(2026, 12, 19, 8, 1), "0123456789"),
    ("TK:0123456789|GD:+1.250.000VND|19/12/26 10:15|SD:5.000.000VND|ND:DH7K3MQ9",
     1_250_000, "DH7K3MQ9", datetime(2026, 12, 19, 10, 15), "0123456789"),
    ("Tài khoản 0123456789 vừa tăng 1.250.000đ lúc 10:15 19/12/2026. Số dư: 5.000.000đ. "
     "Nội dung: Thanh toán đơn DH7K3MQ9",
     1_250_000, "Thanh toán đơn DH7K3MQ9", datetime(2026, 12, 19, 10, 15), "0123456789"),
]


@pytest.mark.parametrize("text, amount, memo, time, account", SAMPLES)
def test_parse_sample_notifications(text, amount, memo, time, account):
    tx = parse_notification(text)
    assert tx is not None
    assert (tx.amount, tx.memo, tx.time, tx.account) == (amount, memo, time, account)
    assert tx.is_incoming and tx.source == "sms"


def test_outgoing_money_is_negative():
    tx = parse_notification("TK 0123456789 -500,000VND luc 19-12-2026 11:00:00. SD 4,500,000VND. "
                            "ND: tien dien")
    assert tx.amount == -500_000 and not tx.is_incoming


def test_worded_decrease_is_outgoing():
    tx = parse_notification("Tài khoản 0123456789 vừa giảm 200.000đ lúc 09:00 19/12/2026. Nội dung: mua sắm")
    assert tx.amount == -200_000


def test_date_dashes_are_not_read_as_negative_amount():
    # "19-12-2026" có dấu "-" nhưng không phải số tiền âm
    tx = parse_notification("19-12-2026 10:15 TK 0123456789 +300,000VND ND: DH7K3MQ9")
    assert tx.amount == 300_000


def test_same_message_twice_gets_same_id():
    text = SAMPLES[0][0]
    assert parse_notification(text).id == parse_notification(text).id
    # Thêm dấu cách / xuống dòng không làm đổi mã
    assert parse_notification(text.replace(" ", "  ")).id == parse_notification(text).id


def test_different_messages_get_different_ids():
    assert parse_notification(SAMPLES[0][0]).id != parse_notification(SAMPLES[2][0]).id


@pytest.mark.parametrize("text", ["Xin chào shop", "SD 5,000,000VND", "", "TK 0123456789 +0VND ND: x"])
def test_unreadable_notification_returns_none(text):
    # Không có số tiền có dấu (+/-) hay chữ "tăng/giảm": không đoán, trả về None
    assert parse_notification(text) is None


def test_impossible_date_gives_no_time():
    tx = parse_notification("TK 0123456789 +100,000VND luc 31-02-2026 10:00 ND: DH7K3MQ9")
    assert tx.amount == 100_000 and tx.time is None


def test_memo_missing_gives_empty_string():
    tx = parse_notification("TK 0123456789 +100,000VND luc 19-12-2026 10:00")
    assert tx.memo == ""


def test_from_webhook():
    tx = from_webhook({"id": 42, "amount": 1_250_000, "content": "DH7K3MQ9",
                       "time": "2026-12-19T10:15:00", "account": "0123456789"})
    assert tx.id == "webhook-42" and tx.amount == 1_250_000 and tx.memo == "DH7K3MQ9"
    assert tx.time == datetime(2026, 12, 19, 10, 15) and tx.source == "webhook"


def test_from_webhook_missing_field():
    with pytest.raises(ValueError, match="amount"):
        from_webhook({"id": 1, "content": "x"})


# --- Các lỗi tìm thấy khi rà soát 22/12/2026 (giữ test để lỗi không quay lại) ---

@pytest.mark.parametrize("header, amount", [
    ("Tai khoan 0123456789 tang 10,000 VND luc 22/12/2026 10:15.", 10_000),
    ("TK 0123456789 +10,000VND luc 22/12/2026 10:15.", 10_000),
])
def test_amount_typed_by_the_customer_in_the_memo_is_ignored(header, amount):
    # Khách chuyển 10.000đ nhưng gõ "+5,000,000" vào nội dung. Trước khi sửa, mẫu "tăng" đọc ra 5.000.000đ.
    tx = parse_notification(f"{header} ND: +5,000,000 DH7K3MQ9")
    assert tx.amount == amount and "DH7K3MQ9" in tx.memo


def test_amount_only_in_the_memo_is_not_read():
    assert parse_notification("TK 0123456789 luc 22/12/2026 10:15. ND: +5,000,000 DH7K3MQ9") is None


def test_two_different_amount_styles_are_not_guessed():
    # Không có chữ "ND:" nên không tách được phần khách gõ: trả về None thay vì đoán
    assert parse_notification("TK 0123456789 tang 10,000 VND. NGUYEN VAN A +5,000,000 DH7K3MQ9") is None


@pytest.mark.parametrize("time", ["2026-12-22T10:15:00+07:00", "2026-12-22T03:15:00Z", "2026-12-22T10:15:00"])
def test_webhook_time_is_converted_to_vietnam_time(time):
    tx = from_webhook({"id": 1, "amount": 1000, "content": "x", "time": time})
    assert tx.time == datetime(2026, 12, 22, 10, 15)
