"""Giao diện FakeBill (Streamlit, 100% Python).

Hai tab:
1. Đối soát đơn hàng (khuyên dùng): tạo đơn có mã + mã QR riêng, dán thông báo "tiền về", xem đơn nào
   đã giao được. Đây là cách chắc chắn: nhìn tiền thật, không nhìn ảnh.
2. Soi ảnh bill: tìm mâu thuẫn trên bill khách gửi (OCR, số tiền bằng số / bằng chữ, VietQR, ELA).

Chạy (từ thư mục fakebill):
    streamlit run app/streamlit_app.py

Ảnh chỉ được xử lý trong bộ nhớ, không lưu lại. Sổ đơn lưu ở data/fakebill.db (đổi bằng biến FAKEBILL_DB).
"""

import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import qrcode
import streamlit as st
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.bank_notifications import parse_notification  # noqa: E402
from src.checks import ALWAYS_ADVICE, Receipt, check_receipt  # noqa: E402
from src.ela import ela_heatmap, error_level_map, suspicious_cells  # noqa: E402
from src.extract import extract_receipt, receipt_to_form  # noqa: E402
from src.ledger import Ledger  # noqa: E402
from src.ocr import ocr_available, read_boxes  # noqa: E402
from src.reconcile import DUPLICATE, MANUAL, MATCHED  # noqa: E402
from src.vietqr import VietQR, build_vietqr, parse_vietqr, read_qr_from_image  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parents[1]


def get_ledger() -> Ledger:
    """Sổ đơn nằm trong thư mục data/ của project, dù chạy app từ thư mục nào."""
    return Ledger(os.environ.get("FAKEBILL_DB", PROJECT_DIR / "data" / "fakebill.db"))


def money(amount: int) -> str:
    return f"{amount:,}đ".replace(",", ".")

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
# Tab 1: đối soát đơn hàng
# ---------------------------------------------------------------------------

def new_order_section(ledger: Ledger, my_qr: VietQR | None) -> None:
    st.subheader("Tạo đơn mới")
    left, right = st.columns(2)
    amount = left.number_input("Số tiền đơn hàng", min_value=0, step=1000, value=0, key="order_amount")
    note = right.text_input("Ghi chú (tên khách, món hàng...)", key="order_note")
    if st.button("Tạo đơn"):
        if amount <= 0:
            st.error("Nhập số tiền đơn hàng lớn hơn 0")
        else:
            st.session_state["last_order"] = ledger.create_order(int(amount), note)

    code = st.session_state.get("last_order")
    order = ledger.order(code) if code else None
    if order is None:
        return
    st.success(f"Đơn **{order.code}**: {money(order.amount)}. Nhờ khách ghi đúng nội dung chuyển khoản: "
               f"**{order.code}**")
    if my_qr is None:
        st.info("Tải mã QR nhận tiền của bạn ở trên để app tạo sẵn mã QR cho đơn này "
                "(khách quét là có sẵn số tiền và mã đơn, không phải gõ tay).")
        return
    payload = build_vietqr(my_qr.bank_bin, my_qr.account, order.amount, order.code)
    st.image(qrcode.make(payload).get_image(), caption=f"Mã QR cho đơn {order.code}", width=220)


def notification_section(ledger: Ledger) -> None:
    st.subheader("Dán thông báo tiền về")
    st.caption("Dán tin nhắn / thông báo biến động số dư từ app ngân hàng của BẠN "
               "(không phải bill khách gửi).")
    example = "TK 0123456789 +250,000VND luc 19-12-2026 10:15. SD 5,000,000VND. ND: DH..."
    text = st.text_area("Thông báo biến động số dư", key="notification_text", height=90, placeholder=example)
    if not st.button("Ghi nhận tiền về"):
        return
    tx = parse_notification(text)
    if tx is None:
        st.error("Không đọc được số tiền trong thông báo. App không đoán: hãy kiểm tra lại nội dung dán vào.")
        return
    result = ledger.record(tx)
    if result.kind == MATCHED:
        st.success(f"Đã ghi {money(tx.amount)} cho đơn **{result.order_code}** ({result.reason}).")
    elif result.kind == MANUAL:
        hint = f" Gợi ý: {', '.join(result.suggestions[:3])}." if result.suggestions else ""
        st.warning(f"Chưa ghép được {money(tx.amount)}: {result.reason}. Xem mục hàng chờ bên dưới.{hint}")
    elif result.kind == DUPLICATE:
        st.info(result.reason)
    else:
        st.info(f"Bỏ qua: {result.reason}")


def orders_table(ledger: Ledger) -> None:
    st.subheader("Đơn hàng")
    orders = ledger.orders()
    if not orders:
        st.caption("Chưa có đơn nào.")
        return
    st.dataframe([{"Mã đơn": o.code, "Số tiền": money(o.amount), "Đã nhận": money(o.paid),
                   "Trạng thái": o.status, "Giao hàng được?": "✅ Được" if o.can_ship else "⛔ Chưa",
                   "Ghi chú": o.note} for o in orders], hide_index=True)


def manual_queue_section(ledger: Ledger) -> None:
    queue = ledger.manual_queue()
    st.subheader(f"Hàng chờ kiểm tra tay ({len(queue)})")
    if not queue:
        st.caption("Không có giao dịch nào chờ kiểm tra.")
        return
    unpaid = [o for o in ledger.orders() if not o.can_ship]
    for row in queue:
        with st.container(border=True):
            st.markdown(f"**{money(row['amount'])}**, nội dung: `{row['memo'] or '(trống)'}`")
            st.caption(row["reason"])
            if not unpaid:
                st.caption("Không còn đơn nào chưa nhận đủ tiền.")
                continue
            # Đơn cùng số tiền đứng đầu danh sách
            options = sorted(unpaid, key=lambda o: o.amount != row["amount"])
            choice = st.selectbox("Giao dịch này của đơn nào?", options, key=f"pick_{row['id']}",
                                  format_func=lambda o: f"{o.code}: {money(o.amount)} {o.note}".strip())
            if st.button("Gán cho đơn này", key=f"assign_{row['id']}"):
                ledger.assign(row["id"], choice.code)
                st.rerun()


def orders_tab(ledger: Ledger, my_qr: VietQR | None) -> None:
    st.caption("Cách chắc chắn: chỉ giao hàng khi TIỀN THẬT đã về tài khoản của bạn, đúng mã đơn, đủ tiền. "
               "Bill khách gửi chỉ là một tấm ảnh.")
    new_order_section(ledger, my_qr)
    notification_section(ledger)
    orders_table(ledger)
    manual_queue_section(ledger)


# ---------------------------------------------------------------------------
# Tab 2: soi ảnh bill
# ---------------------------------------------------------------------------

def show_ledger_status(ledger: Ledger, receipt: Receipt) -> None:
    """Đối chiếu bill với sổ đối soát: bill dùng lại? đơn này tiền đã về chưa?"""
    order_code = st.session_state.get("receipt_order", "").strip().upper() or None
    if receipt.transaction_code.strip():
        for row in ledger.remember_receipt(receipt.transaction_code, order_code):
            where = f"đơn {row['order_code']}" if row["order_code"] else "một lần kiểm tra trước"
            st.error(f"Mã giao dịch này đã xuất hiện trên bill của {where} lúc {row['seen_at']}: "
                     "bill có thể bị dùng lại.", icon="♻️")
    if order_code is None:
        return
    order = ledger.order(order_code)
    if order is None:
        st.warning(f"Không có đơn {order_code} trong sổ đối soát.")
    elif order.can_ship:
        st.success(f"Theo sổ đối soát, đơn {order.code} đã nhận {money(order.paid)}: giao hàng được.")
    else:
        st.error(f"Theo sổ đối soát, đơn {order.code} mới nhận {money(order.paid)} / {money(order.amount)}: "
                 "CHƯA giao hàng, dù bill trông thế nào.", icon="⛔")


def receipt_tab(ledger: Ledger, my_qr: VietQR | None) -> None:
    cell_count = receipt_image_section()
    receipt, expected = receipt_fields_section()
    st.text_input("Bill này cho đơn nào? (mã đơn, có thể bỏ trống)", key="receipt_order")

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
        show_ledger_status(ledger, receipt)
        st.caption(ALWAYS_ADVICE)


# ---------------------------------------------------------------------------
# Trang chính
# ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(page_title="FakeBill Check", page_icon="🧾", layout="centered")
    st.title("🧾 FakeBill Check")
    st.caption("Bill đẹp chưa chắc tiền đã về: đối soát tiền thật với đơn hàng, và soi mâu thuẫn trên bill.")
    st.warning(ALWAYS_ADVICE, icon="⚠️")

    ledger = get_ledger()
    my_qr = my_qr_section()
    orders, receipts = st.tabs(["💰 Đối soát đơn hàng (khuyên dùng)", "🧾 Soi ảnh bill"])
    with orders:
        orders_tab(ledger, my_qr)
    with receipts:
        receipt_tab(ledger, my_qr)


main()
