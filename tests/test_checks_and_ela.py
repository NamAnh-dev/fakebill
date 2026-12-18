"""Test cho src/checks.py và src/ela.py."""

import io
from datetime import datetime, timedelta

import numpy as np
import pytest
from PIL import Image

from src.checks import Receipt, check_receipt, normalize_account
from src.ela import ela_heatmap, error_level_map, suspicious_cells
from src.vietqr import parse_vietqr
from tests.helpers import build_vietqr

NOW = datetime(2026, 12, 18, 20, 0)
MY_QR = parse_vietqr(build_vietqr("970436", "0123456789"))


def good_receipt(**changes) -> Receipt:
    """Một biên lai "nhất quán": mọi trường khớp nhau. Test sẽ sửa từng trường để tạo mâu thuẫn."""
    fields = {
        "amount_text": "1.250.000 VND",
        "amount_words": "Một triệu hai trăm năm mươi nghìn đồng",
        "receiver_account": "0123456789",
        "transaction_code": "FT26352123456",
        "time": NOW - timedelta(minutes=10),
    }
    fields.update(changes)
    return Receipt(**fields)


def tools(report) -> dict[str, int]:
    return {f.check: f.points for f in report.findings}


# --- Kịch bản kiểm tra -------------------------------------------------------

def test_consistent_receipt_is_not_flagged():
    report = check_receipt(good_receipt(), my_qr=MY_QR, expected_amount=1_250_000, now=NOW)
    assert not report.is_suspicious
    assert tools(report)["receiver"] == -1
    assert "app ngân hàng" in report.verdict      # không bao giờ nói "biên lai thật"


def test_digits_edited_but_words_not():
    # Kiểu sửa hay gặp nhất: sửa số to, quên dòng chữ
    report = check_receipt(good_receipt(amount_text="7.250.000 VND"), now=NOW)
    assert report.is_suspicious
    assert tools(report)["amount_words"] == 3


def test_money_sent_to_another_account():
    report = check_receipt(good_receipt(receiver_account="0123456788"), my_qr=MY_QR, now=NOW)
    assert report.is_suspicious
    assert tools(report)["receiver"] == 3


@pytest.mark.parametrize("masked", ["******6789", "XXXX6789", "0123 456 789"])
def test_masked_or_spaced_account_still_matches(masked):
    report = check_receipt(good_receipt(receiver_account=masked), my_qr=MY_QR, now=NOW)
    assert tools(report)["receiver"] == -1


def test_too_few_visible_digits_is_not_a_match():
    # Chỉ thấy "89": quá ít để khẳng định là tài khoản của bạn
    report = check_receipt(good_receipt(receiver_account="****89"), my_qr=MY_QR, now=NOW)
    assert tools(report)["receiver"] == 3


def test_amount_less_than_expected():
    report = check_receipt(good_receipt(), expected_amount=2_000_000, now=NOW)
    assert tools(report)["expected_amount"] == 3


def test_time_in_the_future_and_old_receipt():
    future = check_receipt(good_receipt(time=NOW + timedelta(hours=2)), now=NOW)
    old = check_receipt(good_receipt(time=NOW - timedelta(days=3)), now=NOW)
    assert tools(future)["time"] == 3
    assert tools(old)["time"] == 1


def test_missing_fields_are_mild_signals_only():
    report = check_receipt(Receipt(), now=NOW)     # biên lai trống: không đủ thông tin
    assert tools(report) == {"time": 1, "transaction_code": 1}
    assert not report.is_suspicious


def test_ela_finding_is_weak():
    report = check_receipt(good_receipt(), suspicious_cell_count=4, now=NOW)
    assert tools(report)["image_edits"] == 1
    assert not report.is_suspicious               # ELA một mình không đủ để kết luận


def test_normalize_account():
    assert normalize_account("0123 456-789") == "0123456789"
    assert normalize_account("****6789") == "6789"


# --- ELA ---------------------------------------------------------------------

def jpeg_roundtrip(image: Image.Image, quality: int) -> Image.Image:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    return Image.open(buffer).convert("RGB")


@pytest.fixture
def compressed_image():
    """Ảnh nền có hoạ tiết nhẹ, đã nén JPEG 3 lần (giống ảnh đi qua mạng xã hội)."""
    rng = np.random.default_rng(0)
    image = Image.fromarray(rng.normal(200, 8, (256, 256, 3)).clip(0, 255).astype("uint8"))
    for _ in range(3):
        image = jpeg_roundtrip(image, 75)
    return image


def test_ela_finds_pasted_region(compressed_image):
    rng = np.random.default_rng(1)
    patch = Image.fromarray(rng.normal(120, 40, (64, 64, 3)).clip(0, 255).astype("uint8"))
    edited = compressed_image.copy()
    edited.paste(patch, (160, 160))                # dán vào ô lưới hàng 5–6, cột 5–6
    edited = jpeg_roundtrip(edited, 92)

    cells = suspicious_cells(error_level_map(edited))
    assert set(cells) == {(5, 5), (5, 6), (6, 5), (6, 6)}


def test_ela_quiet_on_untouched_image(compressed_image):
    assert suspicious_cells(error_level_map(compressed_image)) == []


def test_ela_on_flat_image_does_not_crash():
    flat = Image.new("RGB", (64, 64), "white")
    assert suspicious_cells(error_level_map(flat)) == []
    assert ela_heatmap(error_level_map(flat)).size == (64, 64)


def test_ela_does_not_flag_plain_text_document():
    # Lỗi đã gặp: ảnh chữ đen trên nền trắng, CHƯA sửa gì, bị báo 27 ô bất thường,
    # vì các ô có chữ bị so với các ô nền trắng (gần 0).
    from PIL import ImageDraw

    from tests.fonts import load_font

    image = Image.new("RGB", (800, 400), "white")
    draw = ImageDraw.Draw(image)
    font = load_font(26)
    for i, line in enumerate(["So tien: 1.250.000 VND", "Ma giao dich: FT26352123456",
                              "Thoi gian: 20:15 18/12/2026"]):
        draw.text((20, 20 + i * 70), line, fill="black", font=font)
    for _ in range(2):
        image = jpeg_roundtrip(image, 75)

    assert suspicious_cells(error_level_map(image)) == []
