"""Test giao diện Streamlit bằng AppTest (không cần trình duyệt)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.ledger import Ledger
from tests.helpers import build_vietqr

APP_FILE = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


@pytest.fixture(autouse=True)
def temp_ledger(tmp_path, monkeypatch):
    """Mỗi test một sổ đơn riêng, không đụng vào data/fakebill.db thật."""
    path = tmp_path / "app.db"
    monkeypatch.setenv("FAKEBILL_DB", str(path))
    return path


def run_app() -> AppTest:
    at = AppTest.from_file(APP_FILE, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def click(at: AppTest, label: str) -> None:
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def fill_receipt(at: AppTest, amount_text: str, amount_words: str, account: str,
                 transaction_code: str = "FT26352123456") -> None:
    # Tìm ô theo key, không theo thứ tự: Streamlit xếp ô theo cột nên thứ tự dễ gây nhầm
    at.text_input(key="amount_text").input(amount_text)
    at.text_input(key="amount_words").input(amount_words)
    at.text_input(key="receiver_account").input(account)
    at.text_input(key="transaction_code").input(transaction_code)


def create_order(at: AppTest, amount: int) -> str:
    at.number_input(key="order_amount").set_value(amount)
    click(at, "Tạo đơn")
    return at.session_state["last_order"]


def paste_notification(at: AppTest, text: str) -> None:
    at.text_area(key="notification_text").input(text)
    click(at, "Ghi nhận tiền về")


# --- Soi ảnh bill (tab 2) ---------------------------------------------------

def test_page_shows_warning_to_check_bank_app():
    at = run_app()
    assert any("app ngân hàng" in w.value for w in at.warning)


def test_edited_amount_is_flagged():
    at = run_app()
    fill_receipt(at, "7.250.000 VND", "Một triệu hai trăm năm mươi nghìn đồng", "0123456789")
    click(at, "Kiểm tra biên lai")
    assert any("Đáng ngờ" in e.value for e in at.error)


def test_my_qr_and_matching_receipt():
    at = run_app()
    at.text_input(key="my_qr_text").input(build_vietqr("970436", "0123456789")).run()
    assert any("0123456789" in s.value for s in at.success)

    fill_receipt(at, "1.250.000 VND", "Một triệu hai trăm năm mươi nghìn đồng", "****6789")
    click(at, "Kiểm tra biên lai")
    assert not any("Đáng ngờ" in e.value for e in at.error)
    assert any("khớp với tài khoản của bạn" in m.value for m in at.markdown)


def test_broken_qr_text_shows_error():
    at = run_app()
    at.text_input(key="my_qr_text").input("day khong phai ma QR").run()
    assert any("Không đọc được mã VietQR" in e.value for e in at.error)


# --- Đối soát đơn hàng (tab 1) ----------------------------------------------

def test_create_order_with_my_qr_shows_order_qr():
    at = run_app()
    at.text_input(key="my_qr_text").input(build_vietqr("970436", "0123456789")).run()
    code = create_order(at, 250_000)
    assert any(code in s.value for s in at.success)
    assert len(at.get("image")) == 1                    # ảnh mã QR của đơn


def test_payment_notification_makes_order_shippable(temp_ledger):
    at = run_app()
    code = create_order(at, 250_000)
    paste_notification(at, f"TK 0123456789 +250,000VND luc 19-12-2026 10:15:02. ND: {code} thanh toan")
    assert any("Đã ghi" in s.value and code in s.value for s in at.success)
    assert Ledger(temp_ledger).order(code).can_ship


def test_unreadable_notification_shows_error():
    at = run_app()
    paste_notification(at, "xin chao shop")
    assert any("Không đọc được số tiền" in e.value for e in at.error)


def test_manual_queue_assign(temp_ledger):
    at = run_app()
    code = create_order(at, 250_000)
    paste_notification(at, "TK 0123456789 +250,000VND luc 19-12-2026 10:15:02. ND: chuyen tien")
    assert any("Chưa ghép được" in w.value for w in at.warning)

    tx_id = Ledger(temp_ledger).manual_queue()[0]["id"]
    at.selectbox(key=f"pick_{tx_id}").select(Ledger(temp_ledger).order(code))
    at.button(key=f"assign_{tx_id}").click().run()
    assert not at.exception
    assert Ledger(temp_ledger).order(code).can_ship


def test_nice_receipt_but_no_money_says_do_not_ship():
    """Bill trông ổn nhưng tiền chưa về: app vẫn nói CHƯA giao hàng."""
    at = run_app()
    code = create_order(at, 1_250_000)
    fill_receipt(at, "1.250.000 VND", "Một triệu hai trăm năm mươi nghìn đồng", "0123456789")
    at.text_input(key="receipt_order").input(code)
    click(at, "Kiểm tra biên lai")
    assert any("CHƯA giao hàng" in e.value for e in at.error)


def test_same_receipt_for_two_orders_is_flagged():
    at = run_app()
    first, second = create_order(at, 250_000), create_order(at, 250_000)
    for order_code in (first, second):
        fill_receipt(at, "250.000 VND", "Hai trăm năm mươi nghìn đồng", "0123456789", "FT26353112233")
        at.text_input(key="receipt_order").input(order_code)
        click(at, "Kiểm tra biên lai")
    assert any("bill có thể bị dùng lại" in e.value for e in at.error)
