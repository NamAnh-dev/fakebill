"""Lấy font để vẽ chữ trong test, chạy được cả trên Windows (máy bạn) lẫn Linux (máy CI của GitHub)."""

from PIL import ImageFont

CANDIDATES = ["arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def load_font(size: int):
    """Thử lần lượt các font hay có sẵn; không có font nào thì dùng font mặc định của Pillow."""
    for name in CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)
