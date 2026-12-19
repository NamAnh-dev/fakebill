"""API FakeBill (FastAPI): tạo đơn, nhận webhook "tiền về", xem đơn đã giao được chưa.

Chạy (từ thư mục fakebill), nhớ đặt mật khẩu API trước:
    $env:FAKEBILL_SECRET = "mot-chuoi-dai-ngau-nhien"
    python -m uvicorn app.api:build_default_app --factory
Xem tài liệu API tự sinh ở http://127.0.0.1:8000/docs

AN TOÀN: webhook "tiền về" chính là thứ kẻ gian muốn giả mạo. Nếu ai cũng gửi được
{"amount": 2000000, "content": "DH..."} vào đây thì đơn sẽ thành "đã nhận tiền" dù không có đồng nào.
Vì vậy MỌI yêu cầu phải kèm header X-Api-Key đúng mật khẩu; chưa đặt mật khẩu thì API từ chối hết.
"""

import os
import secrets
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from src.bank_notifications import from_webhook, parse_notification
from src.ledger import Ledger, OrderView, RecordResult
from src.vietqr import build_vietqr


class NewOrder(BaseModel):
    amount: int = Field(gt=0, description="Số tiền đơn hàng (đồng)")
    note: str = ""


class WebhookTransaction(BaseModel):
    id: str
    amount: int
    content: str
    time: datetime | None = None
    account: str | None = None


class NotificationText(BaseModel):
    text: str


def order_json(order: OrderView) -> dict:
    return {"code": order.code, "amount": order.amount, "paid": order.paid, "status": order.status,
            "can_ship": order.can_ship, "created_at": order.created_at, "note": order.note}


def result_json(result: RecordResult) -> dict:
    return {"kind": result.kind, "order_code": result.order_code, "reason": result.reason,
            "suggestions": result.suggestions}


def build_app(ledger: Ledger, secret: str | None, bank_bin: str | None = None,
              account: str | None = None) -> FastAPI:
    """Tạo app. Tách ra hàm riêng để test truyền vào sổ đơn tạm và mật khẩu riêng."""
    app = FastAPI(title="FakeBill API", description="Đối soát tiền về với đơn hàng")

    def require_key(x_api_key: str | None = Header(default=None)) -> None:
        if not secret:
            raise HTTPException(503, "Chưa đặt FAKEBILL_SECRET: API từ chối mọi yêu cầu cho an toàn")
        # compare_digest so sánh mất cùng thời gian dù sai ở ký tự nào, tránh bị dò mật khẩu theo thời gian
        if x_api_key is None or not secrets.compare_digest(x_api_key, secret):
            raise HTTPException(401, "Sai hoặc thiếu X-Api-Key")

    @app.post("/orders", dependencies=[Depends(require_key)])
    def create_order(body: NewOrder) -> dict:
        code = ledger.create_order(body.amount, body.note)
        qr = build_vietqr(bank_bin, account, body.amount, code) if bank_bin and account else None
        return {"code": code, "amount": body.amount, "transfer_content": code, "vietqr": qr}

    @app.get("/orders/{code}", dependencies=[Depends(require_key)])
    def get_order(code: str) -> dict:
        order = ledger.order(code)
        if order is None:
            raise HTTPException(404, f"Không có đơn {code}")
        return order_json(order)

    @app.post("/webhook/bank", dependencies=[Depends(require_key)])
    def bank_webhook(body: WebhookTransaction) -> dict:
        data = body.model_dump()
        data["time"] = body.time.isoformat() if body.time else None
        return result_json(ledger.record(from_webhook(data)))

    @app.post("/notifications/text", dependencies=[Depends(require_key)])
    def notification_text(body: NotificationText) -> dict:
        tx = parse_notification(body.text)
        if tx is None:
            raise HTTPException(422, "Không đọc được số tiền trong thông báo (không đoán)")
        return result_json(ledger.record(tx))

    @app.get("/manual-queue", dependencies=[Depends(require_key)])
    def manual_queue() -> list[dict]:
        return ledger.manual_queue()

    return app


def build_default_app() -> FastAPI:
    """App thật: sổ đơn ở data/fakebill.db (trong thư mục project), cấu hình qua biến môi trường."""
    default_db = Path(__file__).resolve().parents[1] / "data" / "fakebill.db"
    return build_app(
        Ledger(os.environ.get("FAKEBILL_DB", default_db)),
        secret=os.environ.get("FAKEBILL_SECRET"),
        bank_bin=os.environ.get("FAKEBILL_BANK_BIN"),
        account=os.environ.get("FAKEBILL_ACCOUNT"),
    )
