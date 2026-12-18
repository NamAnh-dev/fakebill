"""Đọc chữ trong ảnh bằng EasyOCR (hỗ trợ tiếng Việt có dấu).

EasyOCR cần bản OpenCV "headless" (không có cửa sổ), xung đột với project Hand Magic.
Vì vậy FakeBill dùng môi trường Python riêng (.venv), xem README. Nếu chưa cài EasyOCR,
app vẫn chạy được: người dùng tự gõ các trường.

Lần đầu chạy, EasyOCR tự tải model (khoảng 100 MB) về thư mục ~/.EasyOCR.
"""

from functools import lru_cache

import numpy as np
from PIL import Image

from src.extract import OcrBox


def ocr_available() -> bool:
    """Máy đã cài EasyOCR chưa?"""
    try:
        import easyocr  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def get_reader():
    """Nạp model OCR một lần (mất vài giây), các lần sau dùng lại."""
    import easyocr

    return easyocr.Reader(["vi"], gpu=False, verbose=False)


def read_boxes(image: Image.Image) -> list[OcrBox]:
    """Đọc mọi mảnh chữ trong ảnh, trả về danh sách OcrBox."""
    results = get_reader().readtext(np.array(image.convert("RGB")))
    boxes = []
    for corners, text, _confidence in results:
        xs = [point[0] for point in corners]
        ys = [point[1] for point in corners]
        boxes.append(OcrBox(text, min(xs), min(ys), max(xs), max(ys)))
    return boxes
