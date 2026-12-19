"""Hàm phụ cho test.

`build_vietqr` giờ nằm trong src/vietqr.py (app dùng để tạo mã QR cho từng đơn). Giữ tên ở đây để các
test cũ không phải sửa. Chỉ tạo MÃ QR NHẬN TIỀN, không tạo ảnh biên lai.
"""

from src.vietqr import build_vietqr, tlv

__all__ = ["build_vietqr", "tlv"]
