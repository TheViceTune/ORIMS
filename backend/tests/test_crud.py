"""Run:  docker compose exec api pytest -q tests/test_crud.py
Create + Update (PUT and PATCH) for the four key entities. Needs the same data as test_api.py."""
import uuid
from tests.test_api import client, login, make_user, db, pick, stock


def _tag():
    return uuid.uuid4().hex[:6]


def test_product_create_and_put_including_stock():
    h = login("admin", "admin123"); name = f"crud-{_tag()}"
    pid = client.post("/products", headers=h, json={"product_name": name, "price": 20, "cogs": 10, "initial_stock": 5}).json()["product_id"]
    v = client.get(f"/products/{pid}", headers=h).json()["version"]

    # details + price + stock in one PUT
    r = client.put(f"/products/{pid}", headers=h, json={"product_name": name + "-x", "price": 25, "on_hand": 12, "version": v})
    assert r.status_code == 200, r.text
    got = client.get(f"/products/{pid}", headers=h).json()
    assert got["product_name"] == name + "-x" and float(got["price"]) == 25 and got["on_hand"] == 12
    assert stock(pid) == (12, 0)
    assert db("SELECT qty_change FROM inventory_movements WHERE product_id=:p AND movement_type='adjustment' ORDER BY movement_id DESC LIMIT 1", p=pid)[0] == 7

    assert client.put(f"/products/{pid}", headers=h, json={"color": "late", "version": v}).status_code == 409      # stale version
    assert client.put(f"/products/{pid}", headers=h, json={"on_hand": -1}).status_code == 422                       # invalid value
    assert client.put(f"/products/{pid}", headers=h, json={"price": 5}).status_code == 422                          # price below cost
    assert client.put("/products/999999999", headers=h, json={"color": "x"}).status_code == 404

    # stock cannot be set below what open orders have reserved
    cust = db("SELECT customer_id FROM customers WHERE is_active=1 LIMIT 1")[0]
    oid = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 3}]}).json()["order_id"]
    assert client.put(f"/products/{pid}", headers=h, json={"on_hand": 2}).status_code == 409
    client.patch(f"/orders/{oid}/status", headers=h, json={"status": "cancelled"})

    assert client.put(f"/products/{pid}", headers=make_user("sales"), json={"color": "x"}).status_code == 403      # managers only
    client.put(f"/products/{pid}", headers=h, json={"is_active": 0})                                                # tidy up


def test_customer_create_and_put():
    h = login("admin", "admin123"); sales = make_user("sales")
    zip_ok = db("SELECT zip FROM geography LIMIT 1")[0]
    cid = client.post("/customers", headers=sales, json={"full_name": f"Crud {_tag()}", "zip": zip_ok}).json()["customer_id"]
    v = client.get(f"/customers/{cid}", headers=h).json()["version"]

    assert client.put(f"/customers/{cid}", headers=sales, json={"phone": "0900000000", "email": "a@b.example", "version": v}).status_code == 200
    got = client.get(f"/customers/{cid}", headers=h).json()
    assert got["phone"] == "0900000000" and got["version"] == v + 1

    assert client.put(f"/customers/{cid}", headers=sales, json={"phone": "1", "version": v}).status_code == 409    # stale
    assert client.put(f"/customers/{cid}", headers=sales, json={"zip": -1}).status_code == 422                     # unknown ZIP
    assert client.put(f"/customers/{cid}", headers=sales, json={"full_name": ""}).status_code == 422               # blank name
    assert client.put(f"/customers/{cid}", headers=sales, json={}).status_code == 422                               # nothing to update
    assert client.put("/customers/999999999", headers=sales, json={"phone": "1"}).status_code == 404
    assert client.put(f"/customers/{cid}", headers=make_user("warehouse"), json={"phone": "1"}).status_code == 403
    client.put(f"/customers/{cid}", headers=h, json={"is_active": 0})


def test_supplier_create_and_put():
    h = login("admin", "admin123")
    sid = client.post("/suppliers", headers=h, json={"supplier_name": f"Crud {_tag()}", "lead_time_days": 5}).json()["supplier_id"]
    assert client.put(f"/suppliers/{sid}", headers=h, json={"address": "Hanoi", "lead_time_days": 9}).status_code == 200
    row = next(s for s in client.get("/suppliers", headers=h).json() if s["supplier_id"] == sid)
    assert row["address"] == "Hanoi" and row["lead_time_days"] == 9
    assert client.put(f"/suppliers/{sid}", headers=h, json={"address": "x", "version": row["version"] - 1}).status_code == 409
    assert client.put("/suppliers/999999999", headers=h, json={"address": "x"}).status_code == 404
    assert client.put(f"/suppliers/{sid}", headers=make_user("sales"), json={"address": "x"}).status_code == 403
    client.put(f"/suppliers/{sid}", headers=h, json={"is_active": 0})


def test_order_create_and_put():
    h = login("admin", "admin123"); pid, cust = pick(); b = stock(pid)
    o = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 1}]}).json()
    oid = o["order_id"]

    # details can be edited while the order is created or paid
    assert client.put(f"/orders/{oid}", headers=h, json={"device_type": "mobile", "payment_method": "cash"}).status_code == 200
    d = client.get(f"/orders/{oid}", headers=h).json()
    assert d["device_type"] == "mobile" and d["payment_method"] == "cash"
    assert client.put(f"/orders/{oid}", headers=h, json={"zip": -1}).status_code == 422
    assert client.put(f"/orders/{oid}", headers=h, json={}).status_code == 422

    # status can be changed through the same endpoint, and follows the same rules
    assert client.put(f"/orders/{oid}", headers=h, json={"status": "delivered"}).status_code == 409                  # not allowed from 'created'
    r = client.put(f"/orders/{oid}", headers=h, json={"status": "paid", "order_source": "phone"})
    assert r.status_code == 200 and r.json()["order_status"] == "paid"
    assert client.get(f"/orders/{oid}", headers=h).json()["order_source"] == "phone"

    # warehouse may move the status but not edit sales details
    wh = make_user("warehouse")
    assert client.put(f"/orders/{oid}", headers=wh, json={"device_type": "web"}).status_code == 403

    assert client.put(f"/orders/{oid}", headers=h, json={"status": "cancelled"}).json()["order_status"] == "cancelled"
    assert client.put(f"/orders/{oid}", headers=h, json={"device_type": "web"}).status_code == 409                   # no edits after cancel
    assert client.put("/orders/999999999", headers=h, json={"status": "paid"}).status_code == 404
    assert stock(pid) == b                                                                                           # reservation released
