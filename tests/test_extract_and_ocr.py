"""Test cho src/extract.py, phần đọc chữ chịu lỗi OCR trong src/vn_money.py, và src/ocr.py."""

import random
from datetime import datetime

import pytest

from src.extract import OcrBox, extract_receipt, group_rows, receipt_to_form
from src.vn_money import amount_to_words, parse_amount_words, strip_accents

# --- Đọc chữ: hai chiều, và chịu lỗi OCR -------------------------------------

def test_words_round_trip_on_random_amounts():
    rng = random.Random(0)
    for _ in range(2000):
        amount = rng.randrange(0, 10**12)
        assert parse_amount_words(amount_to_words(amount)) == amount


@pytest.mark.parametrize("text, expected", [
    ("Bẳng chữ: Hai mươi lăm triệu hai trẳm năm mươi bảy nghìn đồng", 25_257_000),  # sai dấu
    ("Một trăm mười đồng", 110),        # "mười" sau "trăm" = 10
    ("Hai trăm hal mươi nghìn", 220_000),   # "hal" -> "hai" (OCR đọc i thành l)
])
def test_words_tolerate_simple_ocr_errors(text, expected):
    assert parse_amount_words(text) == expected


@pytest.mark.parametrize("text", [
    "Ba mưd] sáu triệu hai trăm",        # từ hỏng nằm GIỮA đoạn số
    "Sáu triệu sáu trãn sáu mươi",       # "trãn" không phải "trăm" chắc chắn
])
def test_words_return_none_instead_of_guessing(text):
    # Đoán sai một số còn tệ hơn là nói "không đọc được": sẽ làm app báo nhầm biên lai bị sửa
    assert parse_amount_words(text) is None


def test_strip_accents_keeps_length():
    text = "Bẳng chữ: Đồng ý"
    assert strip_accents(text) == "Bang chu: Dong y"
    assert len(strip_accents(text)) == len(text)


# --- Ghép mảnh chữ thành dòng --------------------------------------------------

def box(text, x, y, height=20):
    return OcrBox(text, x, y, x + 10 * len(text), y + height)


def test_group_rows_merges_same_line_left_to_right():
    boxes = [box("đồng", 500, 52), box("Bằng chữ: Một nghìn", 10, 50), box("Số tiền: 1.000 VND", 10, 10)]
    assert group_rows(boxes) == ["Số tiền: 1.000 VND", "Bằng chữ: Một nghìn đồng"]


def test_group_rows_empty():
    assert group_rows([]) == []


# --- Bóc trường từ dòng chữ (giống kết quả OCR thật, kể cả lỗi dấu) --------------

def boxes_from_lines(lines):
    return [box(line, 10, 10 + i * 40) for i, line in enumerate(lines)]


def test_extract_clean_lines():
    receipt = extract_receipt(boxes_from_lines([
        "Số tiền: 1.250.000 VND",
        "Bằng chữ: Một triệu hai trăm năm mươi nghìn đồng",
        "Tài khoản nhận: ****6789",
        "Mã giao dịch: FT26352123456",
        "Thời gian: 20:15 18/12/2026",
    ]))
    assert receipt.amount_text == "1.250.000 VND"
    assert parse_amount_words(receipt.amount_words) == 1_250_000
    assert receipt.receiver_account == "****6789"
    assert receipt.transaction_code == "FT26352123456"
    assert receipt.time == datetime(2026, 12, 18, 20, 15)


def test_extract_with_ocr_errors_in_labels_and_time():
    # Lỗi thật đã gặp khi đo: sai dấu ở nhãn, "i" thành "l", ":" thành "."
    receipt = extract_receipt(boxes_from_lines([
        "Sõ tien: 36.220.000 VND",
        "Tài khoán nhàn: 7840801609753",
        "Mã glao dỊch: FT51393328711",
        "Thởl gian: 17.51 11/12/2026",
    ]))
    assert receipt.amount_text == "36.220.000 VND"
    assert receipt.receiver_account == "7840801609753"
    assert receipt.transaction_code == "FT51393328711"
    assert receipt.time == datetime(2026, 12, 11, 17, 51)


def test_amount_in_date_row_is_not_read_as_time():
    receipt = extract_receipt(boxes_from_lines(["Số tiền 25.257.000 VND ngày 11/12/2026"]))
    assert receipt.time is None          # không có giờ: không tự điền 00:00


def test_receipt_to_form_only_includes_found_fields():
    receipt = extract_receipt(boxes_from_lines(["Số tiền: 50.000 VND", "Thời gian: 08:05 01/12/2026"]))
    form = receipt_to_form(receipt)
    assert form["amount_text"] == "50.000 VND"
    assert "receiver_account" not in form
    assert form["receipt_time"].hour == 8 and form["receipt_time"].minute == 5


# --- OCR thật (chỉ chạy trong môi trường .venv có EasyOCR) ----------------------

def test_real_ocr_on_rendered_text():
    pytest.importorskip("easyocr")
    from PIL import Image, ImageDraw

    from src.ocr import read_boxes
    from tests.fonts import load_font

    font = load_font(28)
    image = Image.new("RGB", (900, 200), "white")
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(["Số tiền: 1.250.000 VND", "Mã giao dịch: FT26352123456",
                              "Thời gian: 20:15 18/12/2026"]):
        draw.text((20, 20 + i * 58), line, fill="black", font=font)

    receipt = extract_receipt(read_boxes(image))
    assert receipt.amount_text == "1.250.000 VND"
    assert receipt.transaction_code == "FT26352123456"
    assert receipt.time == datetime(2026, 12, 18, 20, 15)
