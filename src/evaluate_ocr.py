"""Đo OCR + bóc trường trên ảnh chữ TỔNG HỢP (chưa có biên lai thật).

Chạy (trong môi trường .venv có EasyOCR, từ thư mục fakebill):
    .venv\\Scripts\\python -m src.evaluate_ocr --seed 0   # bộ "dev": dùng để xem lỗi và sửa code
    .venv\\Scripts\\python -m src.evaluate_ocr --seed 1   # bộ "test": chỉ dùng để báo cáo

Giống train / validation / test: nếu vừa xem lỗi vừa báo cáo trên cùng một bộ ảnh,
con số sẽ đẹp hơn thực tế. Vì vậy sửa code dựa trên seed 0, báo cáo bằng seed 1.

Mỗi ảnh là vài dòng chữ đen trên nền trắng, dạng "Nhãn: giá trị", với font, cỡ chữ, độ thu nhỏ và
độ nén JPEG ngẫu nhiên. Ảnh KHÔNG bắt chước giao diện ngân hàng nào: mục đích chỉ là đo OCR đọc
đúng số tiền, chữ có dấu, số tài khoản, mã giao dịch đến đâu.

Biết trước đáp án của từng ảnh, nên đo được: mỗi trường bóc ra đúng bao nhiêu %.
"""

import argparse
import io
import random
import time
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.checks import check_amount_words, normalize_account
from src.extract import extract_receipt
from src.ocr import read_boxes
from src.vn_money import amount_to_words, parse_amount_digits, parse_amount_words

REPORT_PATH = Path(__file__).resolve().parents[1] / "reports" / "ocr_eval.md"
FONTS = ["arial.ttf", "segoeui.ttf", "times.ttf", "tahoma.ttf"]
N_IMAGES = 60


def make_sample(rng: random.Random) -> tuple[Image.Image, dict, dict]:
    """Tạo một ảnh chữ ngẫu nhiên. Trả về (ảnh, đáp án, các tham số đã dùng)."""
    amount = rng.randrange(10, 50_000) * 1000
    truth = {
        "amount": amount,
        "account": "".join(rng.choice("0123456789") for _ in range(rng.choice([9, 10, 12, 13]))),
        "code": "FT" + "".join(rng.choice("0123456789") for _ in range(11)),
        "time": datetime(2026, 12, 1, 0, 0) + timedelta(minutes=rng.randrange(0, 60 * 24 * 17)),
    }
    if rng.random() < 0.3:                       # 30% ảnh che bớt số tài khoản
        truth["account"] = "****" + truth["account"][-4:]

    params = {"font": rng.choice(FONTS), "size": rng.randrange(16, 31),
              "scale": rng.uniform(0.6, 1.0), "jpeg": rng.randrange(35, 91),
              "two_columns": rng.random() < 0.5}
    lines = [
        ("Số tiền", f"{amount:,} VND".replace(",", ".")),
        ("Bằng chữ", amount_to_words(amount)),
        ("Tài khoản nhận", truth["account"]),
        ("Mã giao dịch", truth["code"]),
        ("Thời gian", truth["time"].strftime("%H:%M %d/%m/%Y")),
    ]
    return render(lines, params), truth, params


def render(lines: list[tuple[str, str]], params: dict) -> Image.Image:
    """Vẽ các dòng "Nhãn: giá trị". two_columns=True: nhãn bên trái, giá trị dồn sang cột phải."""
    font = ImageFont.truetype(params["font"], params["size"])   # Pillow tự tìm trong thư mục font của máy
    line_height = int(params["size"] * 2)
    image = Image.new("RGB", (1100, line_height * len(lines) + 40), "white")
    draw = ImageDraw.Draw(image)
    for i, (label, value) in enumerate(lines):
        y = 20 + i * line_height
        if params["two_columns"]:
            draw.text((20, y), label, fill="black", font=font)
            draw.text((330, y), value, fill="black", font=font)
        else:
            draw.text((20, y), f"{label}: {value}", fill="black", font=font)

    width, height = image.size
    image = image.resize((int(width * params["scale"]), int(height * params["scale"])))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=params["jpeg"])
    buffer.seek(0)
    return Image.open(buffer)


def score(receipt, truth: dict) -> dict:
    """Từng trường bóc ra có đúng không (True/False)."""
    return {
        "amount": parse_amount_digits(receipt.amount_text or "") == truth["amount"],
        "amount_words": parse_amount_words(receipt.amount_words or "") == truth["amount"],
        "account": normalize_account(receipt.receiver_account) == normalize_account(truth["account"]),
        "code": receipt.transaction_code == truth["code"],
        "time": receipt.time == truth["time"],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1, help="0 = bộ dev để sửa lỗi, 1 = bộ test để báo cáo")
    seed = parser.parse_args().seed

    rng = random.Random(seed)
    rows, seconds = [], []
    for i in range(N_IMAGES):
        image, truth, params = make_sample(rng)
        start = time.perf_counter()
        receipt = extract_receipt(read_boxes(image))
        seconds.append(time.perf_counter() - start)

        result = score(receipt, truth)
        # Biên lai tổng hợp luôn nhất quán. Nếu công cụ vẫn báo "số và chữ khác nhau" thì đó là
        # BÁO NHẦM do OCR đọc sai: loại lỗi nguy hiểm nhất (nghi oan khách hàng thật).
        finding = check_amount_words(receipt)
        result["false_alarm"] = finding is not None and finding.points > 0
        rows.append({**result, **params})
        print(f"{i + 1:2d}/{N_IMAGES} {sum(result[f] for f in score(receipt, truth))}/5 trường đúng")

    write_report(rows, seconds, seed)


def write_report(rows: list[dict], seconds: list[float], seed: int) -> None:
    import pandas as pd

    df = pd.DataFrame(rows)
    fields = ["amount", "amount_words", "account", "code", "time"]
    df["all_correct"] = df[fields].all(axis=1)
    by_field = (df[fields + ["all_correct", "false_alarm"]].mean() * 100).round(1)
    by_font = (df.groupby("font")["all_correct"].mean() * 100).round(1)
    small = df["size"] * df["scale"] < 16
    by_size = (df.groupby(small.map({True: "chữ nhỏ (< 16 px)", False: "chữ vừa/lớn"}))["all_correct"]
               .mean() * 100).round(1)

    role = "test, chưa từng dùng để sửa code" if seed == 1 else "dev, đã dùng để sửa lỗi"
    lines = [
        "# Đo OCR + bóc trường (ảnh chữ tổng hợp)",
        "",
        "File này do `python -m src.evaluate_ocr` tự sinh ra. Đừng sửa tay.",
        "",
        f"Bộ ảnh seed = {seed} ({role}). "
        f"{len(df)} ảnh, thời gian trung bình {sum(seconds) / len(seconds):.1f} giây / ảnh (CPU).",
        "",
        "## % trường bóc ra đúng",
        "",
        by_field.to_frame("%").to_markdown(),
        "",
        "`false_alarm` = % ảnh nhất quán nhưng bị báo \"số tiền bằng số khác bằng chữ\" vì OCR đọc sai.",
        "",
        "## % ảnh đúng cả 5 trường, theo font",
        "",
        by_font.to_frame("%").to_markdown(),
        "",
        "## % ảnh đúng cả 5 trường, theo cỡ chữ sau khi thu nhỏ",
        "",
        by_size.to_frame("%").to_markdown(),
        "",
    ]
    REPORT_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(by_field.to_string())
    print(f"Đã ghi báo cáo vào {REPORT_PATH}")


if __name__ == "__main__":
    main()
