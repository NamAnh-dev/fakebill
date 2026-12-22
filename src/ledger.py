"""Sổ đơn hàng lưu bằng SQLite: đơn, giao dịch tiền về, hàng chờ kiểm tra tay.

Mỗi hàm mở một kết nối riêng rồi đóng lại. Chậm hơn một chút nhưng đơn giản và an toàn khi app web
(Streamlit, FastAPI) gọi từ nhiều luồng khác nhau.

Bảng:
    orders         đơn hàng: mã, số tiền, thời điểm tạo, ghi chú
    transactions   giao dịch: mã giao dịch là KHOÁ CHÍNH, nên thông báo gửi trùng không bị ghi hai lần
    receipt_codes  mã giao dịch đọc được trên các bill khách gửi, để phát hiện một bill dùng cho nhiều đơn
"""

import random
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.bank_notifications import Transaction
from src.order_code import new_order_code
from src.reconcile import (
    DUPLICATE,
    MANUAL,
    MATCHED,
    Match,
    OpenOrder,
    can_ship,
    match_transaction,
    order_status,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    code        TEXT PRIMARY KEY,
    amount      INTEGER NOT NULL CHECK (amount > 0),
    created_at  TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS transactions (
    id          TEXT PRIMARY KEY,
    amount      INTEGER NOT NULL,
    memo        TEXT NOT NULL,
    time        TEXT,
    account     TEXT,
    source      TEXT NOT NULL,
    kind        TEXT NOT NULL,          -- matched / manual / ignored
    order_code  TEXT REFERENCES orders(code),
    reason      TEXT NOT NULL,
    received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS receipt_codes (
    transaction_code TEXT NOT NULL,     -- mã giao dịch đọc từ bill khách gửi (KHÔNG lưu ảnh)
    order_code       TEXT,
    seen_at          TEXT NOT NULL
);
"""


@dataclass
class OrderView:
    """Một đơn hàng kèm tình trạng tiền."""

    code: str
    amount: int
    paid: int
    created_at: str
    note: str

    @property
    def status(self) -> str:
        return order_status(self.amount, self.paid)

    @property
    def can_ship(self) -> bool:
        return can_ship(self.amount, self.paid)


@dataclass
class RecordResult:
    """Kết quả khi ghi một giao dịch vào sổ."""

    kind: str                  # matched / manual / ignored / duplicate
    order_code: str | None
    reason: str
    suggestions: list[str]


class Ledger:
    def __init__(self, path: str | Path = "data/fakebill.db"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as conn, conn:
            conn.executescript(SCHEMA)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    # --- Đơn hàng ---------------------------------------------------------

    def create_order(self, amount: int, note: str = "", rng: random.Random | None = None,
                     now: datetime | None = None) -> str:
        """Tạo đơn mới với một mã chưa dùng. Trả về mã đơn."""
        if amount <= 0:
            raise ValueError("Số tiền đơn hàng phải lớn hơn 0")
        rng = rng or random.Random()
        created_at = (now or datetime.now()).isoformat(timespec="seconds")
        with closing(self.connect()) as conn, conn:
            while True:
                code = new_order_code(rng)
                exists = conn.execute("SELECT 1 FROM orders WHERE code = ?", (code,)).fetchone()
                if not exists:
                    break
            conn.execute("INSERT INTO orders (code, amount, created_at, note) VALUES (?, ?, ?, ?)",
                         (code, amount, created_at, note))
        return code

    def orders(self) -> list[OrderView]:
        """Mọi đơn, mới nhất trước, kèm tổng tiền đã nhận."""
        query = """
            SELECT o.code, o.amount, o.created_at, o.note,
                   COALESCE(SUM(CASE WHEN t.kind = 'matched' THEN t.amount END), 0) AS paid
            FROM orders o LEFT JOIN transactions t ON t.order_code = o.code
            GROUP BY o.code ORDER BY o.created_at DESC, o.code
        """
        with closing(self.connect()) as conn:
            rows = conn.execute(query).fetchall()
        return [OrderView(r["code"], r["amount"], r["paid"], r["created_at"], r["note"]) for r in rows]

    def order(self, code: str) -> OrderView | None:
        return next((o for o in self.orders() if o.code == code), None)

    # --- Giao dịch --------------------------------------------------------

    def record(self, tx: Transaction, now: datetime | None = None) -> RecordResult:
        """Ghi một giao dịch: ghép với đơn (nếu chắc chắn) hoặc đưa vào hàng chờ kiểm tra tay."""
        with closing(self.connect()) as conn:
            if conn.execute("SELECT 1 FROM transactions WHERE id = ?", (tx.id,)).fetchone():
                return RecordResult(DUPLICATE, None, "Thông báo này đã được ghi trước đó, bỏ qua", [])

        all_orders = self.orders()
        amounts = {o.code: o.amount for o in all_orders}
        unpaid = [OpenOrder(o.code, o.amount, datetime.fromisoformat(o.created_at))
                  for o in all_orders if not o.can_ship]
        match: Match = match_transaction(tx, amounts, unpaid)
        if match.kind == MATCHED and self.seen_on_other_channel(tx, match.order_code):
            reason = (f"Đơn {match.order_code} đã nhận đúng số tiền này qua kênh khác: có thể là CÙNG một "
                      "khoản tiền được báo hai lần, xem sao kê trước khi gán")
            match = Match(MANUAL, None, reason, [match.order_code])

        received_at = (now or datetime.now()).isoformat(timespec="seconds")
        with closing(self.connect()) as conn, conn:
            conn.execute(
                "INSERT OR IGNORE INTO transactions "
                "(id, amount, memo, time, account, source, kind, order_code, reason, received_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (tx.id, tx.amount, tx.memo, tx.time.isoformat() if tx.time else None, tx.account, tx.source,
                 match.kind, match.order_code, match.reason, received_at),
            )
        return RecordResult(match.kind, match.order_code, match.reason, match.suggestions)

    def seen_on_other_channel(self, tx: Transaction, order_code: str) -> bool:
        """Đơn này đã được ghi đúng số tiền này từ KÊNH KHÁC (webhook / tin nhắn) chưa?

        Mã giao dịch của hai kênh khác nhau nên khoá chính không chặn được: khách trả một nửa, webhook và
        tin nhắn cùng báo, cộng lại thành "đủ tiền". Không chắc là trùng hay là hai lần trả, nên để người xem.
        """
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT 1 FROM transactions WHERE kind = ? AND order_code = ? AND amount = ? "
                               "AND source <> ?", (MATCHED, order_code, tx.amount, tx.source)).fetchone()
        return row is not None

    def manual_queue(self) -> list[dict]:
        """Giao dịch tiền vào chưa ghép được, chờ chủ shop kiểm tra tay."""
        with closing(self.connect()) as conn:
            rows = conn.execute("SELECT * FROM transactions WHERE kind = ? ORDER BY received_at",
                                (MANUAL,)).fetchall()
        return [dict(r) for r in rows]

    # --- Bill khách gửi ---------------------------------------------------

    def remember_receipt(self, transaction_code: str, order_code: str | None = None,
                         now: datetime | None = None) -> list[dict]:
        """Ghi nhớ mã giao dịch trên một bill. Trả về các lần mã này đã xuất hiện TRƯỚC đó (ở đơn khác).

        Vì sao không so ảnh? Đã thử dấu vân tay ảnh (perceptual hash): hai bill khác nhau cùng mẫu ngân hàng
        giống nhau tới mức không phân biệt được với một bill bị nén lại (xem README). Mã giao dịch thì mỗi
        giao dịch thật chỉ có một: cùng một mã xuất hiện ở hai đơn khác nhau là dấu hiệu bill bị dùng lại.
        """
        key = "".join(ch for ch in transaction_code if ch.isalnum()).upper()
        if not key:
            return []
        seen_at = (now or datetime.now()).isoformat(timespec="seconds")
        with closing(self.connect()) as conn, conn:
            rows = conn.execute("SELECT order_code, seen_at FROM receipt_codes WHERE transaction_code = ? "
                                "ORDER BY seen_at", (key,)).fetchall()
            conn.execute("INSERT INTO receipt_codes (transaction_code, order_code, seen_at) VALUES (?, ?, ?)",
                         (key, order_code, seen_at))
        # Kiểm tra lại cùng một bill cho cùng một đơn thì không tính là dùng lại
        same_order = order_code is not None
        return [dict(r) for r in rows if not (same_order and r["order_code"] == order_code)]

    def assign(self, tx_id: str, order_code: str) -> None:
        """Chủ shop xác nhận bằng tay: giao dịch trong hàng chờ thuộc về đơn nào."""
        with closing(self.connect()) as conn, conn:
            row = conn.execute("SELECT kind FROM transactions WHERE id = ?", (tx_id,)).fetchone()
            if row is None or row["kind"] != MANUAL:
                raise ValueError("Chỉ gán được giao dịch đang nằm trong hàng chờ kiểm tra tay")
            if not conn.execute("SELECT 1 FROM orders WHERE code = ?", (order_code,)).fetchone():
                raise ValueError(f"Không có đơn {order_code}")
            conn.execute("UPDATE transactions SET kind = ?, order_code = ?, reason = ? WHERE id = ?",
                         (MATCHED, order_code, "Chủ shop gán bằng tay", tx_id))
