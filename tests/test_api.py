"""Test cho app/api.py (FastAPI), chạy bằng TestClient, không cần mở server."""

import pytest
from fastapi.testclient import TestClient

from app.api import build_app
from src.ledger import Ledger
from src.vietqr import parse_vietqr

SECRET = "mat-khau-test"
HEADERS = {"X-Api-Key": SECRET}


@pytest.fixture
def client(tmp_path):
    app = build_app(Ledger(tmp_path / "api.db"), secret=SECRET, bank_bin="970436", account="0123456789")
    return TestClient(app)


def create_order(client: TestClient, amount: int = 250_000) -> str:
    response = client.post("/orders", json={"amount": amount}, headers=HEADERS)
    assert response.status_code == 200
    return response.json()["code"]


def test_create_order_returns_qr_with_amount_and_code(client):
    response = client.post("/orders", json={"amount": 250_000, "note": "ao thun"}, headers=HEADERS)
    body = response.json()
    qr = parse_vietqr(body["vietqr"])
    assert (qr.account, qr.amount, qr.message) == ("0123456789", 250_000, body["code"])


def test_webhook_payment_makes_order_shippable(client):
    code = create_order(client)
    assert client.get(f"/orders/{code}", headers=HEADERS).json()["can_ship"] is False

    payment = {"id": "bank-1", "amount": 250_000, "content": f"MBVCB.1.{code}.CT",
               "time": "2026-12-19T10:15:00"}
    result = client.post("/webhook/bank", json=payment, headers=HEADERS).json()
    assert result["kind"] == "matched" and result["order_code"] == code

    order = client.get(f"/orders/{code}", headers=HEADERS).json()
    assert order["can_ship"] is True and order["status"] == "Đã nhận đủ"


def test_webhook_sent_twice_is_counted_once(client):
    code = create_order(client)
    payment = {"id": "bank-1", "amount": 250_000, "content": code}
    client.post("/webhook/bank", json=payment, headers=HEADERS)
    second = client.post("/webhook/bank", json=payment, headers=HEADERS).json()
    assert second["kind"] == "duplicate"
    assert client.get(f"/orders/{code}", headers=HEADERS).json()["paid"] == 250_000


def test_fake_webhook_without_key_is_rejected(client):
    """Kẻ gian tự gửi "tiền về" vào webhook: bị từ chối, đơn vẫn chưa giao được."""
    code = create_order(client)
    fake = {"id": "fake-1", "amount": 250_000, "content": code}
    assert client.post("/webhook/bank", json=fake).status_code == 401
    assert client.post("/webhook/bank", json=fake, headers={"X-Api-Key": "doan-bua"}).status_code == 401
    assert client.get(f"/orders/{code}", headers=HEADERS).json()["can_ship"] is False


def test_api_refuses_everything_when_no_secret_is_set(tmp_path):
    client = TestClient(build_app(Ledger(tmp_path / "x.db"), secret=None))
    assert client.post("/orders", json={"amount": 1000}, headers=HEADERS).status_code == 503


def test_pasted_notification_text(client):
    code = create_order(client)
    text = f"TK 0123456789 +250,000VND luc 19-12-2026 10:15:02. SD 5,000,000VND. ND: {code} thanh toan"
    response = client.post("/notifications/text", json={"text": text}, headers=HEADERS)
    assert response.json()["kind"] == "matched"
    unreadable = client.post("/notifications/text", json={"text": "xin chao"}, headers=HEADERS)
    assert unreadable.status_code == 422


def test_payment_without_code_goes_to_manual_queue(client):
    create_order(client)
    client.post("/webhook/bank", json={"id": "b1", "amount": 250_000, "content": "ck"}, headers=HEADERS)
    queue = client.get("/manual-queue", headers=HEADERS).json()
    assert [row["id"] for row in queue] == ["webhook-b1"]


def test_unknown_order_and_bad_amount(client):
    assert client.get("/orders/DHXXXXXX", headers=HEADERS).status_code == 404
    assert client.post("/orders", json={"amount": 0}, headers=HEADERS).status_code == 422
