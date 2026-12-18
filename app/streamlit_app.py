"""Giao diện FakeBill (Streamlit, 100% Python): kiểm tra biên lai chuyển khoản khách gửi.

Chạy (từ thư mục fakebill):
    streamlit run app/streamlit_app.py

Ảnh chỉ được xử lý trong bộ nhớ, không lưu lại ở đâu.
"""

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import streamlit as st
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.checks import ALWAYS_ADVICE, Receipt, check_receipt  # noqa: E402
from src.ela import ela_heatmap, error_level_map, suspicious_cells  # noqa: E402
from src.extract import extract_receipt, receipt_to_form  # noqa: E402
from src.ocr import ocr_available, read_boxes  # noqa: E402
from src.vietqr import VietQR, parse_vietqr, read_qr_from_image  # noqa: E402

# ---------------------------------------------------------------------------
# Bước 1: mã QR nhận tiền của bạn
# ---------------------------------------------------------------------------

def my_qr_section() -> VietQR | None:
    st.subheader("1. Mã QR nhận tiền của bạn")
    st.caption("Tải ảnh mã VietQR của chính bạn (hoặc dán chuỗi QR). Dùng để kiểm tra khách có chuyển "
               "đúng vào tài khoản của bạn không.")
    image_file = st.file_uploader("Ảnh mã QR của bạn", type=["png", "jpg", "jpeg"], key="my_qr_image")
    payload = st.text_input("…hoặc dán chuỗi QR", key="my_qr_text")

    if image_file is not None:
        gray = np.array(Image.open(image_file).convert("L"))
        payload = read_qr_from_image(gray) or ""
        if not payload:
            st.warning("Không đọc được mã QR trong ảnh. Thử ảnh rõ hơn, hoặc dán chuỗi QR.")

    if not payload:
        return None
    try:
        qr = parse_vietqr(payload)
    except ValueError as error:
        st.error(f"Không đọc được mã VietQR: {error}")
        return None

    if not qr.crc_ok:
        st.error("Mã QR có CRC sai: chuỗi đã bị sửa hoặc đọc lỗi. Đừng dùng mã này.")
    st.success(f"Tài khoản của bạn: **{qr.account}** – {qr.bank_name}")
    return qr


# ---------------------------------------------------------------------------
# Bước 2: biên lai khách gửi
# ---------------------------------------------------------------------------

def receipt_image_section() -> int | None:
    """Hiện ảnh biên lai và bản đồ ELA. Trả về số vùng đáng ngờ (None nếu không phân tích được)."""
    st.subheader("2. Ảnh biên lai khách gửi")
    image_file = st.file_uploader("Ảnh biên lai", type=["png", "jpg", "jpeg"], key="receipt_image")
    if image_file is None:
        return None

    image = Image.open(image_file)
    left, right = st.columns(2)
    left.image(image, caption="Biên lai", width="stretch")

    if image.format != "JPEG":
        right.info("Ảnh không phải JPEG (thường là ảnh chụp màn hình PNG): soi dấu vết chỉnh ảnh (ELA) "
                   "không có ý nghĩa với loại ảnh này.")
        return None

    error_map = error_level_map(image)
    cells = suspicious_cells(error_map)
    right.image(ela_heatmap(error_map), caption=f"Bản đồ ELA: {len(cells)} vùng sáng bất thường",
                width="stretch")
    right.caption("Vùng sáng = sai khác nhiều khi nén lại, có thể là chỗ được dán / gõ đè. "
                  "Chữ sắc nét tự nhiên cũng sáng hơn nền, nên chỉ coi đây là gợi ý.")
    return len(cells)


def run_ocr() -> None:
    """Chạy khi bấm nút OCR: đọc ảnh biên lai, điền sẵn các ô. Chạy TRƯỚC khi vẽ lại các ô nhập."""
    image = Image.open(st.session_state["receipt_image"])
    form = receipt_to_form(extract_receipt(read_boxes(image)))
    st.session_state.update(form)
    found = len([k for k in form if k != "receipt_date"])   # ngày + giờ tính là 1 trường
    st.session_state["ocr_message"] = (
        f"OCR đã điền {found}/5 trường. OCR có thể đọc sai: hãy so từng ô với ảnh trước khi kiểm tra.")


def receipt_fields_section() -> tuple[Receipt, int | None]:
    st.subheader("3. Thông tin trên biên lai")
    if not ocr_available():
        st.caption("Gõ lại các dòng trên biên lai. (Muốn tự đọc bằng OCR: cài EasyOCR, xem README.)")
    elif st.session_state.get("receipt_image") is None:
        st.caption("Tải ảnh biên lai ở bước 2 để đọc tự động bằng OCR, hoặc gõ tay.")
    else:
        st.button("Đọc tự động bằng OCR", on_click=run_ocr)
    if "ocr_message" in st.session_state:
        st.info(st.session_state["ocr_message"])

    left, right = st.columns(2)
    amount_text = left.text_input("Số tiền (bằng số)", placeholder="1.250.000 VND", key="amount_text")
    amount_words = right.text_input("Số tiền (bằng chữ)", key="amount_words",
                                    placeholder="Một triệu hai trăm năm mươi nghìn đồng")
    receiver_account = left.text_input("Tài khoản người nhận", placeholder="0123456789 hoặc ****6789",
                                       key="receiver_account")
    transaction_code = right.text_input("Mã giao dịch", placeholder="FT24123456789", key="transaction_code")
    # Giá trị mặc định đặt qua session_state (không truyền value=), vì nút OCR cũng ghi vào các ô này:
    # Streamlit báo lỗi nếu một ô vừa có value= vừa bị ghi qua session_state.
    st.session_state.setdefault("receipt_date", datetime.now().date())
    st.session_state.setdefault("receipt_time", datetime.now().time().replace(second=0, microsecond=0))
    date = left.date_input("Ngày giao dịch", format="DD/MM/YYYY", key="receipt_date")
    time = right.time_input("Giờ giao dịch", key="receipt_time")
    expected = st.number_input("Số tiền khách phải trả bạn (để so sánh, có thể bỏ trống)",
                               min_value=0, step=1000, value=0)

    receipt = Receipt(
        amount_text=amount_text,
        amount_words=amount_words,
        receiver_account=receiver_account,
        transaction_code=transaction_code,
        time=datetime.combine(date, time),
    )
    return receipt, (int(expected) or None)


# ---------------------------------------------------------------------------
# Trang chính
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(page_title="FakeBill Check", page_icon="🧾", layout="centered")
    st.title("🧾 FakeBill Check")
    st.caption("Soi biên lai chuyển khoản khách gửi: các thông tin trên đó có mâu thuẫn với nhau không?")
    st.warning(ALWAYS_ADVICE, icon="⚠️")

    my_qr = my_qr_section()
    cell_count = receipt_image_section()
    receipt, expected = receipt_fields_section()

    if st.button("Kiểm tra biên lai", type="primary"):
        report = check_receipt(receipt, my_qr=my_qr, expected_amount=expected,
                               suspicious_cell_count=cell_count)
        if report.is_suspicious:
            st.error(f"**{report.verdict}** (tổng điểm {report.total_points})", icon="🚨")
        else:
            st.info(f"**{report.verdict}** (tổng điểm {report.total_points})", icon="🔎")
        for finding in report.findings:
            sign = "🔴 +" if finding.points > 0 else ("🟢 " if finding.points < 0 else "⚪ ")
            st.markdown(f"{sign}{finding.points} &nbsp; {finding.message}")
        st.caption(ALWAYS_ADVICE)


main()
