"""Đọc mã VietQR (chuẩn EMVCo mà các ngân hàng Việt Nam dùng cho QR chuyển khoản).

Dùng để làm gì trong FakeBill? Người bán tải lên mã VietQR của CHÍNH MÌNH một lần. Khi khách gửi biên lai,
ta so ngân hàng và số tài khoản nhận trên biên lai với mã QR đó: chuyển nhầm (hoặc "giả vờ" chuyển)
sang tài khoản khác là bị phát hiện ngay.

Cấu trúc chuỗi QR: một dãy các ô TLV = Tag (2 số) + Length (2 số) + Value.
    Ví dụ "5303704" = tag 53 (loại tiền), dài 03, giá trị "704" (VND).
Các tag dùng ở đây:
    38  thông tin người nhận, bên trong lại là TLV:
          00 = mã định danh Napas, 01 = (00 = mã BIN ngân hàng, 01 = số tài khoản), 02 = loại dịch vụ
    54  số tiền (có thể không có)
    62  thông tin thêm, bên trong: 08 = nội dung chuyển khoản
    63  CRC: 4 ký tự kiểm tra, tính trên toàn bộ phần đứng trước nó (gồm cả "6304")
"""

from dataclasses import dataclass

import cv2
import numpy as np

# Mã BIN (6 số) của một số ngân hàng phổ biến theo Napas. Tự soạn: cần đối chiếu lại với danh sách chính thức.
BANK_BINS = {
    "970436": "Vietcombank",
    "970415": "VietinBank",
    "970418": "BIDV",
    "970405": "Agribank",
    "970422": "MB Bank",
    "970407": "Techcombank",
    "970416": "ACB",
    "970432": "VPBank",
    "970423": "TPBank",
    "970403": "Sacombank",
}


@dataclass
class VietQR:
    bank_bin: str
    account: str
    amount: int | None
    message: str | None
    crc_ok: bool

    @property
    def bank_name(self) -> str:
        return BANK_BINS.get(self.bank_bin, f"Ngân hàng chưa rõ (BIN {self.bank_bin})")


def parse_tlv(payload: str) -> dict[str, str]:
    """Tách chuỗi thành các ô {tag: value}. Báo lỗi ValueError nếu chuỗi bị cắt cụt."""
    fields, i = {}, 0
    while i < len(payload):
        if i + 4 > len(payload):
            raise ValueError("Chuỗi QR bị cắt cụt (thiếu tag hoặc độ dài)")
        tag, length = payload[i:i + 2], payload[i + 2:i + 4]
        if not length.isdigit():
            raise ValueError(f"Độ dài không hợp lệ ở vị trí {i}: {length!r}")
        start, end = i + 4, i + 4 + int(length)
        if end > len(payload):
            raise ValueError(f"Ô {tag} khai báo dài {length} nhưng chuỗi không đủ")
        fields[tag] = payload[start:end]
        i = end
    return fields


def crc16_ccitt(data: str) -> str:
    """CRC-16/CCITT-FALSE (đa thức 0x1021, giá trị đầu 0xFFFF), trả về 4 ký tự hex viết hoa.

    CRC giống "chữ ký" của chuỗi: sửa dù chỉ 1 ký tự (ví dụ số tài khoản) thì CRC tính lại sẽ khác.
    """
    crc = 0xFFFF
    for byte in data.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}"


def tlv(tag: str, value: str) -> str:
    """Ghép một ô Tag–Length–Value, ví dụ tlv("53", "704") -> "5303704"."""
    return f"{tag}{len(value):02d}{value}"


def build_vietqr(bank_bin: str, account: str, amount: int | None = None, message: str | None = None) -> str:
    """Tạo chuỗi VietQR NHẬN TIỀN (mã QR thanh toán mà ai cũng tự tạo được trong app ngân hàng).

    Dùng để mỗi đơn hàng có một mã QR riêng: điền sẵn số tiền và nội dung là mã đơn, khách quét là
    chuyển đúng, không phải gõ tay. Đây là mã YÊU CẦU thanh toán, không phải biên lai.
    """
    beneficiary = tlv("00", bank_bin) + tlv("01", account)
    receiver = tlv("00", "A000000727") + tlv("01", beneficiary) + tlv("02", "QRIBFTTA")
    # "11" = mã dùng nhiều lần (không có số tiền), "12" = mã dùng một lần (có số tiền)
    payload = tlv("00", "01") + tlv("01", "12" if amount else "11") + tlv("38", receiver) + tlv("53", "704")
    if amount:
        payload += tlv("54", str(amount))
    payload += tlv("58", "VN")
    if message:
        payload += tlv("62", tlv("08", message))
    payload += "6304"
    return payload + crc16_ccitt(payload)


def parse_vietqr(payload: str) -> VietQR:
    """Đọc chuỗi VietQR. Báo ValueError nếu không phải mã chuyển khoản VietQR."""
    payload = payload.strip()
    fields = parse_tlv(payload)
    if "38" not in fields or "63" not in fields:
        raise ValueError("Không phải mã VietQR chuyển khoản (thiếu thông tin người nhận hoặc CRC)")

    receiver = parse_tlv(fields["38"])
    beneficiary = parse_tlv(receiver.get("01", ""))
    extra = parse_tlv(fields["62"]) if "62" in fields else {}

    # CRC được tính trên toàn bộ chuỗi trừ 4 ký tự CRC ở cuối
    crc_ok = crc16_ccitt(payload[:-4]) == payload[-4:].upper()

    amount = fields.get("54")
    return VietQR(
        bank_bin=beneficiary.get("00", ""),
        account=beneficiary.get("01", ""),
        amount=int(float(amount)) if amount else None,
        message=extra.get("08"),
        crc_ok=crc_ok,
    )


def read_qr_from_image(image: np.ndarray) -> str | None:
    """Tìm và đọc mã QR trong ảnh (mảng numpy kiểu OpenCV). Không thấy thì trả về None."""
    text, _points, _ = cv2.QRCodeDetector().detectAndDecode(image)
    return text or None
