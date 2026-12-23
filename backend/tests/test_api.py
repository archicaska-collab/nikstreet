import importlib
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("NIKSTREET_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("NIKSTREET_UPLOADS", str(tmp_path / "up"))
    import app.db, app.security, app.routes_public, app.routes_admin, app.main
    for m in (app.db, app.security, app.routes_public, app.routes_admin, app.main):
        importlib.reload(m)
    with TestClient(app.main.app) as c:
        yield c


def order(items, **kw):
    base = {"name": "Анна", "phone": "+7 911 111 11 11", "email": "a@b.ru", "delivery": "cdek",
            "address": "Москва, ул. Тверская, 1", "payment": "card", "consent": True, "items": items}
    return {**base, **kw}


def test_catalog_filters(client):
    assert client.get("/api/products").json()["total"] == 10
    assert client.get("/api/products", params={"category": "Обувь"}).json()["total"] == 2
    assert client.get("/api/products", params={"q": "джинсы"}).json()["total"] == 2
    assert client.get("/api/products", params={"sale": True}).json()["total"] == 3
    r = client.get("/api/products", params={"size": ["XL"]}).json()
    assert r["total"] == 0  # XL есть только с нулевым остатком


def test_order_flow_and_stock(client):
    p = client.get("/api/products/3").json()
    before = next(s["stock"] for s in p["sizes"] if s["size"] == "M")
    r = client.post("/api/orders", json=order([{"product_id": 3, "size": "M", "qty": 2}], promo="nik10"))
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["subtotal"] == 9800 and d["discount"] == 980 and d["delivery_cost"] == 0  # новинка: доставка бесплатно
    after = next(s["stock"] for s in client.get("/api/products/3").json()["sizes"] if s["size"] == "M")
    assert after == before - 2


def test_order_validation(client):
    assert client.post("/api/orders", json=order([{"product_id": 3, "size": "M", "qty": 999}])).status_code == 422
    assert client.post("/api/orders", json=order([{"product_id": 3, "size": "XL", "qty": 1}])).status_code == 409
    assert client.post("/api/orders", json=order([{"product_id": 3, "size": "M", "qty": 1}], consent=False)).status_code == 422
    bad = order([{"product_id": 6, "size": "M", "qty": 1}], delivery="post", address="")
    assert client.post("/api/orders", json=bad).status_code == 422


def test_admin_requires_login(client):
    assert client.get("/api/admin/orders").status_code == 401
    assert client.post("/api/admin/login", json={"login": "admin", "password": "x"}).status_code == 401
    tok = client.post("/api/admin/login", json={"login": "admin", "password": "admin123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    new = {"name": "Тестовая куртка", "category": "Одежда", "subcategory": "Куртки", "price": 9900,
           "sizes": [{"size": "M", "stock": 3}]}
    pid = client.post("/api/admin/products", json=new, headers=h).json()["id"]
    assert client.get(f"/api/products/{pid}").json()["name"] == "Тестовая куртка"
    client.post("/api/orders", json=order([{"product_id": pid, "size": "M", "qty": 1}]))
    oid = client.get("/api/admin/orders", headers=h).json()[0]["id"]
    assert client.patch(f"/api/admin/orders/{oid}/status", json={"status": "cancelled"}, headers=h).status_code == 200
    assert next(s["stock"] for s in client.get(f"/api/products/{pid}").json()["sizes"]) == 3  # склад вернулся
    assert client.delete(f"/api/admin/products/{pid}", headers=h).json()["hidden"] is True


def test_site_images(client):
    assert client.get("/api/site-images").json() == {}
    assert client.put("/api/admin/site-images/hero", json={"url": "/uploads/a.jpg"}).status_code == 401
    tok = client.post("/api/admin/login", json={"login": "admin", "password": "admin123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert client.put("/api/admin/site-images/hero", json={"url": "/uploads/a.jpg"}, headers=h).status_code == 200
    assert client.put("/api/admin/site-images/hero", json={"url": "http://evil/x.jpg"}, headers=h).status_code == 422
    assert client.put("/api/admin/site-images/bad key", json={"url": "/uploads/a.jpg"}, headers=h).status_code == 404
    assert client.get("/api/site-images").json() == {"hero": "/uploads/a.jpg"}
    client.delete("/api/admin/site-images/hero", headers=h)
    assert client.get("/api/site-images").json() == {}


def test_looks_admin(client):
    assert client.post("/api/admin/looks", json={"title": "Тест"}).status_code == 401
    tok = client.post("/api/admin/login", json={"login": "admin", "password": "admin123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    new = client.post("/api/admin/looks", json={"title": "Новый образ", "description": "d", "product_ids": [6, 3, 3, 1, 5]}, headers=h)
    assert new.status_code == 201 and new.json()["product_ids"] == [6, 3, 1, 5]
    lid = new.json()["id"]
    pub = next(l for l in client.get("/api/looks").json() if l["id"] == lid)
    assert [p["id"] for p in pub["products"]] == [6, 3, 1, 5]  # больше трёх товаров, порядок сохранён
    assert client.put(f"/api/admin/looks/{lid}", json={"title": "Нов", "product_ids": [999]}, headers=h).status_code == 422
    assert client.put(f"/api/admin/looks/{lid}", json={"title": "Переименован", "product_ids": [1]}, headers=h).json()["title"] == "Переименован"
    assert client.delete(f"/api/admin/looks/{lid}", headers=h).status_code == 200
    assert all(l["id"] != lid for l in client.get("/api/looks").json())
