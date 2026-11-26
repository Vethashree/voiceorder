"""API tests: they use a separate test database, so your real data is never touched."""
import pytest
from fastapi.testclient import TestClient

from app import database as db


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_parse_and_create_order(client):
    parsed = client.post("/api/parse", json={"text": "murugan 2 kilo arisi 3 packet paal"}).json()
    assert parsed["shop"]["name"] == "Murugan Stores"

    rice_before = next(p for p in client.get("/api/products").json() if p["name"] == "Ponni Rice")["stock"]
    body = {
        "shop_id": parsed["shop"]["id"],
        "salesman_id": client.get("/api/salesmen").json()[0]["id"],
        "items": [{"product_id": i["product_id"], "qty": i["qty"]} for i in parsed["items"]],
        "raw_text": parsed["text"],
    }
    r = client.post("/api/orders", json=body)
    assert r.status_code == 201
    order = r.json()
    assert order["status"] == "new"
    # 2 kg rice @58 + 3 milk @24 = 188, GST: rice 5% = 5.80, milk 0%
    assert order["subtotal"] == 188
    assert order["gst"] == 5.8
    assert order["total"] == 193.8

    rice_after = next(p for p in client.get("/api/products").json() if p["name"] == "Ponni Rice")["stock"]
    assert rice_after == rice_before - 2


def test_insufficient_stock_saves_nothing(client):
    dal = next(p for p in client.get("/api/products").json() if p["name"] == "Toor Dal")
    r = client.post("/api/orders", json={"shop_id": 1, "salesman_id": 1,
                                         "items": [{"product_id": dal["id"], "qty": 9999}]})
    assert r.status_code == 400
    assert "left in stock" in r.json()["detail"]


def test_status_flow_and_cancel_restocks(client):
    oil = next(p for p in client.get("/api/products").json() if p["name"] == "Sunflower Oil")
    o = client.post("/api/orders", json={"shop_id": 1, "salesman_id": 1,
                                         "items": [{"product_id": oil["id"], "qty": 4}]}).json()
    assert client.patch(f"/api/orders/{o['id']}/status", json={"status": "delivered"}).status_code == 400
    assert client.patch(f"/api/orders/{o['id']}/status", json={"status": "cancelled"}).status_code == 200
    oil_after = next(p for p in client.get("/api/products").json() if p["name"] == "Sunflower Oil")
    assert oil_after["stock"] == oil["stock"]


def test_dashboard(client):
    d = client.get("/api/dashboard").json()
    assert len(d["daily"]) == 7
    assert any(s["name"] == "Selvam Kirana" for s in d["inactive_shops"])
    assert any(p["name"] == "Toor Dal" for p in d["low_stock"])


def test_pages_load(client):
    for path in ["/", "/salesman", "/office"]:
        assert client.get(path).status_code == 200


def test_save_shop_phone(client):
    r = client.patch("/api/shops/1/phone", json={"phone": "+91 98765 43210"})
    assert r.status_code == 200
    assert r.json()["phone"] == "9876543210"
    assert client.patch("/api/shops/1/phone", json={"phone": "1234567890"}).status_code == 400


def test_demo_shops_have_no_fake_numbers(client):
    assert all(not s["phone"] for s in client.get("/api/shops").json())
