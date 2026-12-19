"""Test cho src/order_code.py: mã đơn có ký tự kiểm tra."""

import random

import pytest

from src.order_code import (
    ALPHABET,
    CODE_LENGTH,
    check_char,
    find_code_candidates,
    find_valid_codes,
    is_valid_code,
    new_order_code,
    normalize_memo,
)
from src.vietqr import build_vietqr, parse_vietqr


def test_new_codes_are_valid_and_well_formed():
    rng = random.Random(0)
    for _ in range(500):
        code = new_order_code(rng)
        assert len(code) == CODE_LENGTH and code.startswith("DH")
        assert is_valid_code(code)


def test_every_single_character_typo_is_detected():
    """Điểm mạnh của Luhn mod N: sai MỘT ký tự bất kỳ (ở thân hoặc ký tự kiểm tra) đều bị phát hiện."""
    rng = random.Random(1)
    for _ in range(200):
        code = new_order_code(rng)
        for position in range(2, CODE_LENGTH):            # bỏ qua tiền tố "DH"
            for char in ALPHABET:
                if char == code[position]:
                    continue
                typo = code[:position] + char + code[position + 1:]
                assert not is_valid_code(typo), (code, typo)


def test_most_adjacent_swaps_are_detected():
    """Đảo hai ký tự cạnh nhau: Luhn bắt được phần lớn (không phải tất cả). Ghi lại tỉ lệ để biết giới hạn."""
    rng = random.Random(2)
    swaps = detected = 0
    for _ in range(2000):
        code = new_order_code(rng)
        position = rng.randrange(2, CODE_LENGTH - 1)
        if code[position] == code[position + 1]:
            continue
        swapped = code[:position] + code[position + 1] + code[position] + code[position + 2:]
        swaps += 1
        detected += not is_valid_code(swapped)
    assert detected / swaps > 0.9


@pytest.mark.parametrize("code", ["", "DH7K3MQ", "XX7K3MQ9A", "DH0K3MQ9", "dh7k3mq9"])
def test_malformed_codes_are_invalid(code):
    # Sai độ dài, sai tiền tố, có ký tự ngoài bảng chữ (số 0), chữ thường (phải chuẩn hoá trước)
    assert not is_valid_code(code)


def test_normalize_memo_removes_accents_spaces_and_case():
    assert normalize_memo("Thanh toán đơn dh 7k3-mq9") == "THANHTOANDONDH7K3MQ9"


def test_find_code_in_noisy_bank_memo():
    code = new_order_code(random.Random(3))
    spaced = f"{code[:2]} {code[2:5]} {code[5:]}".lower()
    memos = [
        f"MBVCB.3312345.{code}.CT tu 0987xxx",       # tiền tố ngân hàng tự chèn
        f"chuyen tien {spaced} nhe shop",             # khách gõ cách, chữ thường
        f"Thanh toán đơn {code}",                     # có dấu
    ]
    for memo in memos:
        assert find_valid_codes(memo) == [code], memo


def test_typo_code_is_a_candidate_but_not_valid():
    code = new_order_code(random.Random(4))
    wrong_char = next(c for c in ALPHABET if c != code[4])
    typo = code[:4] + wrong_char + code[5:]
    assert find_code_candidates(f"ck {typo}") == [typo]
    assert find_valid_codes(f"ck {typo}") == []


def test_memo_without_code():
    assert find_valid_codes("chuyen tien mua ao") == []
    assert find_code_candidates("chuyen tien mua ao") == []


def test_check_char_is_in_alphabet():
    assert check_char("7K3MQ") in ALPHABET


def test_order_qr_carries_amount_and_code():
    code = new_order_code(random.Random(5))
    qr = parse_vietqr(build_vietqr("970436", "0123456789", 250_000, code))
    assert qr.amount == 250_000 and qr.message == code and qr.crc_ok
