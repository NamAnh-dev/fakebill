"""Test cho src/vn_money.py và src/vietqr.py."""

import numpy as np
import pytest
import qrcode

from src.vietqr import crc16_ccitt, parse_tlv, parse_vietqr, read_qr_from_image
from src.vn_money import parse_amount_digits, parse_amount_words
from tests.helpers import build_vietqr

# --- Số tiền bằng số -------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("+1.250.000 VND", 1_250_000),
    ("1,250,000 VND", 1_250_000),
    ("1,000,000.00 VND", 1_000_000),     # có phần lẻ ".00" kiểu một số app
    ("500000đ", 500_000),
    ("Số tiền: 50.000", 50_000),
    ("2.000.000.000", 2_000_000_000),
    ("không có số", None),
])
def test_parse_amount_digits(text, expected):
    assert parse_amount_digits(text) == expected


# --- Số tiền bằng chữ ------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("Năm trăm nghìn đồng", 500_000),
    ("Một triệu hai trăm năm mươi nghìn đồng", 1_250_000),
    ("Hai mươi mốt nghìn đồng", 21_000),            # "mốt" = 1 sau "mươi"
    ("Mười lăm nghìn đồng", 15_000),                # "lăm" = 5, "mười" = 10
    ("Bốn mươi tư nghìn đồng", 44_000),             # "tư" = 4
    ("Một trăm linh năm nghìn đồng", 105_000),      # "linh" = hàng chục là 0
    ("Ba mươi triệu đồng chẵn", 30_000_000),
    ("Một tỷ không trăm linh năm triệu", 1_005_000_000),
    ("MỘT TRIỆU ĐỒNG", 1_000_000),                  # chữ in hoa
    ("Một ngàn đồng", 1_000),                        # "ngàn" = "nghìn"
    ("xin chào", None),
])
def test_parse_amount_words(text, expected):
    assert parse_amount_words(text) == expected


def test_words_in_decomposed_unicode():
    import unicodedata
    assert parse_amount_words(unicodedata.normalize("NFD", "Năm trăm nghìn đồng")) == 500_000


# --- VietQR ----------------------------------------------------------------

def test_crc_matches_standard_check_value():
    # Giá trị kiểm tra chuẩn của CRC-16/CCITT-FALSE với chuỗi "123456789"
    assert crc16_ccitt("123456789") == "29B1"


def test_parse_tlv():
    assert parse_tlv("0002015303704") == {"00": "01", "53": "704"}
    with pytest.raises(ValueError):
        parse_tlv("0005ab")          # khai báo dài 5 nhưng chỉ có 2 ký tự


def test_parse_vietqr_reads_all_fields():
    qr = parse_vietqr(build_vietqr("970436", "0123456789", 150_000, "thanh toan don 123"))
    assert (qr.bank_bin, qr.account, qr.amount, qr.message) == ("970436", "0123456789", 150_000,
                                                                "thanh toan don 123")
    assert qr.crc_ok
    assert qr.bank_name == "Vietcombank"


def test_qr_without_amount():
    qr = parse_vietqr(build_vietqr("970422", "999888777"))
    assert qr.amount is None and qr.message is None
    assert qr.bank_name == "MB Bank"


def test_edited_qr_fails_crc():
    payload = build_vietqr("970436", "0123456789", 150_000)
    edited = payload.replace("0123456789", "0123456788")   # sửa 1 chữ số tài khoản
    assert parse_vietqr(edited).crc_ok is False


def test_non_vietqr_text_is_rejected():
    with pytest.raises(ValueError):
        parse_vietqr("https://example.com")


def test_read_qr_from_rendered_image():
    payload = build_vietqr("970436", "0123456789", 150_000)
    image = np.array(qrcode.make(payload).convert("L"))
    assert read_qr_from_image(image) == payload


def test_read_qr_from_blank_image():
    assert read_qr_from_image(np.full((200, 200), 255, dtype=np.uint8)) is None
