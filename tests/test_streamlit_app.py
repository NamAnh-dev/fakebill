"""Test giao diện Streamlit bằng AppTest (không cần trình duyệt)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from tests.helpers import build_vietqr

APP_FILE = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def run_app() -> AppTest:
    at = AppTest.from_file(APP_FILE, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def fill_receipt(at: AppTest, amount_text: str, amount_words: str, account: str) -> None:
    # Tìm ô theo key, không theo thứ tự: Streamlit xếp ô theo cột nên thứ tự dễ gây nhầm
    at.text_input(key="amount_text").input(amount_text)
    at.text_input(key="amount_words").input(amount_words)
    at.text_input(key="receiver_account").input(account)
    at.text_input(key="transaction_code").input("FT26352123456")


def click_check(at: AppTest) -> None:
    next(b for b in at.button if b.label == "Kiểm tra biên lai").click().run()
    assert not at.exception


def test_page_shows_warning_to_check_bank_app():
    at = run_app()
    assert any("app ngân hàng" in w.value for w in at.warning)


def test_edited_amount_is_flagged():
    at = run_app()
    fill_receipt(at, "7.250.000 VND", "Một triệu hai trăm năm mươi nghìn đồng", "0123456789")
    click_check(at)
    assert any("Đáng ngờ" in e.value for e in at.error)


def test_my_qr_and_matching_receipt():
    at = run_app()
    at.text_input(key="my_qr_text").input(build_vietqr("970436", "0123456789")).run()
    assert any("0123456789" in s.value for s in at.success)

    fill_receipt(at, "1.250.000 VND", "Một triệu hai trăm năm mươi nghìn đồng", "****6789")
    click_check(at)
    assert not any("Đáng ngờ" in e.value for e in at.error)
    assert any("khớp với tài khoản của bạn" in m.value for m in at.markdown)


def test_broken_qr_text_shows_error():
    at = run_app()
    at.text_input(key="my_qr_text").input("day khong phai ma QR").run()
    assert any("Không đọc được mã VietQR" in e.value for e in at.error)
