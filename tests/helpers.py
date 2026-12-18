"""Hàm phụ cho test: tạo chuỗi VietQR mẫu đúng chuẩn (giống mã QR nhận tiền mà ai cũng tự tạo được).

Chỉ tạo MÃ QR NHẬN TIỀN, không tạo ảnh biên lai.
"""

from src.vietqr import crc16_ccitt


def tlv(tag: str, value: str) -> str:
    return f"{tag}{len(value):02d}{value}"


def build_vietqr(bank_bin: str, account: str, amount: int | None = None, message: str | None = None) -> str:
    beneficiary = tlv("00", bank_bin) + tlv("01", account)
    receiver = tlv("00", "A000000727") + tlv("01", beneficiary) + tlv("02", "QRIBFTTA")
    payload = tlv("00", "01") + tlv("01", "12" if amount else "11") + tlv("38", receiver) + tlv("53", "704")
    if amount:
        payload += tlv("54", str(amount))
    payload += tlv("58", "VN")
    if message:
        payload += tlv("62", tlv("08", message))
    payload += "6304"
    return payload + crc16_ccitt(payload)
