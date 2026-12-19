"""Thử nghiệm: dùng dấu vân tay ảnh (perceptual hash) để phát hiện "một bill gửi nhiều lần" được không?

Ý tưởng ban đầu: lưu dấu vân tay của mỗi ảnh bill, ảnh mới giống ảnh cũ thì báo "bill dùng lại".
Muốn vậy, khoảng cách giữa CÙNG một bill (bị nén lại, đổi cỡ, cắt viền) phải NHỎ HƠN RÕ khoảng cách giữa
hai bill KHÁC nhau. Bill của cùng một ngân hàng có cùng bố cục, chỉ khác vài con số, nên đây là phép thử khó.

Chạy: python -m src.experiment_image_hash  -> ghi reports/image_hash_experiment.md
Kết luận (xem báo cáo): hai khoảng chồng lên nhau, nên KHÔNG dùng cách này; FakeBill so mã giao dịch thay thế.
"""

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = ["arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def load_font(size: int):
    for name in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_bill(amount: str, transaction_code: str, time: str) -> Image.Image:
    """Ảnh tổng hợp cùng một bố cục (không bắt chước app ngân hàng nào), chỉ đổi các con số."""
    image = Image.new("RGB", (400, 600), "white")
    draw = ImageDraw.Draw(image)
    small, big = load_font(22), load_font(34)
    draw.rectangle([0, 0, 400, 80], fill=(0, 120, 80))
    draw.text((20, 25), "CHUYEN KHOAN THANH CONG", font=small, fill="white")
    draw.text((40, 120), f"{amount} VND", font=big, fill="black")
    rows = [("Tai khoan nhan", "0123456789"), ("Ma giao dich", transaction_code), ("Thoi gian", time),
            ("Noi dung", "thanh toan don")]
    for i, (label, value) in enumerate(rows):
        draw.text((20, 220 + i * 60), label, font=small, fill="gray")
        draw.text((200, 220 + i * 60), value, font=small, fill="black")
    return image


def dhash(image: Image.Image, size: int = 16) -> np.ndarray:
    """Difference hash: thu nhỏ ảnh xám, so mỗi điểm với điểm bên phải. Trả về mảng bit."""
    gray = np.asarray(image.convert("L").resize((size + 1, size), Image.LANCZOS), dtype=float)
    return (gray[:, 1:] > gray[:, :-1]).flatten()


def copies_of(image: Image.Image) -> dict[str, Image.Image]:
    """Cùng một bill sau các biến đổi hay gặp khi gửi qua mạng xã hội."""
    copies = {}
    for quality in (30, 60, 90):
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=quality)
        copies[f"nén JPEG {quality}"] = Image.open(io.BytesIO(buffer.getvalue()))
    copies["thu nhỏ 75%"] = image.resize((300, 450))
    copies["phóng to 180%"] = image.resize((720, 1080))
    width, height = image.size
    copies["cắt viền 5px"] = image.crop((5, 5, width - 5, height - 5))
    return copies


def run(size: int = 16) -> tuple[dict[str, int], dict[str, int]]:
    """Trả về (khoảng cách tới các bản sao của cùng bill, khoảng cách tới các bill khác)."""
    original = render_bill("1.250.000", "FT26353112233", "10:15 19/12/2026")
    others = {
        "khác mã giao dịch + giờ": render_bill("1.250.000", "FT26353998877", "10:16 19/12/2026"),
        "khác số tiền": render_bill("2.250.000", "FT26353112233", "10:15 19/12/2026"),
        "khác tất cả": render_bill("350.000", "FT26353445566", "11:02 19/12/2026"),
    }
    base = dhash(original, size)
    same = {name: int((dhash(img, size) != base).sum()) for name, img in copies_of(original).items()}
    different = {name: int((dhash(img, size) != base).sum()) for name, img in others.items()}
    return same, different


def main() -> None:
    lines = ["# Thử nghiệm: phát hiện bill gửi lại bằng dấu vân tay ảnh", "",
             "Ảnh tổng hợp cùng bố cục, chỉ khác vài con số.",
             "Số liệu là số bit khác nhau của difference hash.", ""]
    for size in (8, 16, 32):
        same, different = run(size)
        lines += [f"## dHash {size}x{size} ({size * size} bit)", ""]
        lines += ["| So với | Số bit khác |", "| --- | ---: |"]
        lines += [f"| Cùng bill, {name} | {d} |" for name, d in same.items()]
        lines += [f"| Bill khác, {name} | {d} |" for name, d in different.items()]
        lines.append("")
    lines += ["## Kết luận", "",
              "Ở cả 3 cỡ, bill KHÁC số tiền lệch ít bit hơn chính bill đó sau khi nén JPEG. Ở cỡ 16 và 32,",
              "bản cắt viền 5px của cùng bill còn lệch nhiều hơn các bill khác chỉ đổi vài con số.",
              "Không có ngưỡng nào vừa bắt được bill gửi lại vừa không báo nhầm bill thật.",
              "FakeBill vì vậy so **mã giao dịch** đọc trên bill (mỗi giao dịch thật chỉ có một mã).", "",
              "Giới hạn: ảnh tổng hợp, 1 bố cục, font của máy chạy (số bit đổi theo font).", ""]
    path = Path("reports/image_hash_experiment.md")
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Đã ghi {path}")


if __name__ == "__main__":
    main()
