"""Run:  docker compose exec api pytest -q
Needs: admin/admin123 (scripts/create_admin.py), v2 migration applied, and a few customers/products loaded."""
import io, uuid
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app
from app.db import engine

client = TestClient(app)

def login(u, p):
    r = client.post("/auth/login", data={"username": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}

def make_user(role):
    admin = login("admin", "admin123")
    name = f"{role}_{uuid.uuid4().hex[:6]}"
    assert client.post("/auth/users", json={"username": name, "password": "pw123456", "role": role}, headers=admin).status_code == 201
    return login(name, "pw123456")

def db(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).first()

def pick():
    pid = db("SELECT product_id FROM product_stock WHERE on_hand-reserved>=5 AND product_id IN (SELECT product_id FROM products WHERE is_active=1) LIMIT 1")[0]
    cust = db("SELECT customer_id FROM customers WHERE is_active=1 LIMIT 1")[0]
    return pid, cust

def stock(pid):
    return tuple(db("SELECT on_hand, reserved FROM product_stock WHERE product_id=:p", p=pid))

def test_health_and_auth():
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/products").status_code == 401

def test_roles_enforced():
    sales = make_user("sales")
    assert client.post("/products", json={"product_name": "x", "price": 10, "cogs": 5}, headers=sales).status_code == 403
    assert client.get("/users", headers=sales).status_code == 403
    assert client.get("/data/tables", headers=sales).status_code == 403

def test_cannot_oversell_and_rolls_back():
    h = login("admin", "admin123"); pid, cust = pick(); before = stock(pid)
    r = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": before[0] + 1000}]})
    assert r.status_code == 409 and "INSUFFICIENT_STOCK" in r.text
    assert stock(pid) == before

def test_full_order_lifecycle_with_return():
    h = login("admin", "admin123"); pid, cust = pick(); b = stock(pid)
    o = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 2}]}).json()
    oid = o["order_id"]
    assert stock(pid) == (b[0], b[1] + 2)                                                # reserved
    assert client.patch(f"/orders/{oid}/status", headers=h, json={"status": "shipped"}).status_code == 409   # must be paid first
    assert client.post(f"/orders/{oid}/payments", headers=h, json={"payment_method": "card", "payment_value": o["total"]}).status_code == 201
    assert client.get(f"/orders/{oid}", headers=h).json()["order_status"] == "paid"
    assert client.post(f"/orders/{oid}/shipments", headers=h, json={"carrier": "GHN", "tracking_number": "T1", "shipping_fee": 3}).status_code == 201
    assert stock(pid) == (b[0] - 2, b[1])                                                # committed
    assert client.post(f"/shipments/{oid}/deliver", headers=h).status_code == 200
    r = client.post(f"/orders/{oid}/returns", headers=h, json={"product_id": pid, "quantity": 3, "reason": "size"})
    assert r.status_code == 409                                                          # more than ordered
    rid = client.post(f"/orders/{oid}/returns", headers=h, json={"product_id": pid, "quantity": 2, "reason": "size"}).json()["return_id"]
    assert client.post(f"/returns/{rid}/inspect", headers=h, json={"disposition": "restock"}).status_code == 200
    assert stock(pid) == b                                                               # restocked
    d = client.get(f"/orders/{oid}", headers=h).json()
    assert d["order_status"] == "returned" and [x["status"] for x in d["history"]][:2] == ["created", "paid"]
    assert client.post(f"/returns/{rid}/inspect", headers=h, json={"disposition": "restock"}).status_code == 409

def test_cancel_releases_reservation():
    h = login("admin", "admin123"); pid, cust = pick(); b = stock(pid)
    oid = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 1}]}).json()["order_id"]
    assert client.patch(f"/orders/{oid}/status", headers=h, json={"status": "cancelled"}).status_code == 200
    assert stock(pid) == b

def test_promotion_applied_server_side():
    h = login("admin", "admin123"); pid, cust = pick()
    promo = client.post("/promotions", headers=h, json={"promo_name": "t", "promo_type": "percentage", "discount_value": 10,
                        "start_date": "2020-01-01", "end_date": "2099-12-31"}).json()["promo_id"]
    o = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 2, "promo_id": promo}]}).json()
    price = db("SELECT price FROM products WHERE product_id=:p", p=pid)[0]
    assert abs(o["total"] - float(price) * 2 * 0.9) < 0.02
    client.patch(f"/orders/{o['order_id']}/status", headers=h, json={"status": "cancelled"})

def test_partial_po_receipt():
    h = login("admin", "admin123"); pid = pick()[0]
    sup = db("SELECT supplier_id FROM supplier_contracts WHERE status='active' AND CURDATE() BETWEEN start_date AND end_date LIMIT 1")[0]
    b = stock(pid)
    po = client.post("/purchase-orders", headers=h, json={"supplier_id": sup, "items": [{"product_id": pid, "qty_ordered": 10, "unit_cost": 5}]}).json()["po_id"]
    assert client.post(f"/purchase-orders/{po}/receive", headers=h, json={"lines": [{"product_id": pid, "quantity": 1}]}).status_code == 409  # not placed
    client.post(f"/purchase-orders/{po}/place", headers=h)
    assert client.post(f"/purchase-orders/{po}/receive", headers=h, json={"lines": [{"product_id": pid, "quantity": 4}]}).json()["status"] == "partially_received"
    assert client.post(f"/purchase-orders/{po}/receive", headers=h, json={"lines": [{"product_id": pid, "quantity": 7}]}).status_code == 409
    assert client.post(f"/purchase-orders/{po}/receive", headers=h, json={"lines": [{"product_id": pid, "quantity": 6}]}).json()["status"] == "received"
    assert stock(pid)[0] == b[0] + 10

def test_receive_all_uses_stored_procedure():
    h = login("admin", "admin123"); pid = pick()[0]
    sup = db("SELECT supplier_id FROM supplier_contracts WHERE status='active' AND CURDATE() BETWEEN start_date AND end_date LIMIT 1")[0]
    b = stock(pid)
    po = client.post("/purchase-orders", headers=h, json={"supplier_id": sup, "items": [{"product_id": pid, "qty_ordered": 5, "unit_cost": 5}]}).json()["po_id"]
    client.post(f"/purchase-orders/{po}/place", headers=h)
    assert client.post(f"/purchase-orders/{po}/receive-all", headers=h).status_code == 200
    assert stock(pid)[0] == b[0] + 5
    assert client.post(f"/purchase-orders/{po}/receive-all", headers=h).status_code == 409

def test_price_change_is_audited_by_trigger():
    h = login("admin", "admin123"); pid = pick()[0]
    old = client.get(f"/products/{pid}", headers=h).json()["price"]
    assert client.patch(f"/products/{pid}", headers=h, json={"price": old + 1}).status_code == 200
    a = client.get("/audit?action=UPDATE_PRICE&limit=1", headers=h).json()["rows"]
    assert a and a[0]["record_id"] == str(pid)
    client.patch(f"/products/{pid}", headers=h, json={"price": old})

def test_supplier_csv_import_upsert():
    h = login("admin", "admin123")
    sid = 9000 + int(uuid.uuid4().int % 900)
    f = lambda name: {"file": ("s.csv", io.BytesIO(f"supplier_id,name,phone,email,address,is_active\n{sid},{name},0901,a@x.example,Hanoi,1\n".encode()), "text/csv")}
    r = client.post("/imports/suppliers?mode=insert_only", headers=h, files=f("A")).json(); assert r["inserted"] == 1
    r = client.post("/imports/suppliers?mode=insert_only", headers=h, files=f("A")).json(); assert r["rejected"] == 1
    r = client.post("/imports/suppliers?mode=upsert", headers=h, files=f("B")).json(); assert r["updated"] == 1

def test_data_explorer():
    h = login("admin", "admin123")
    names = [t["name"] for t in client.get("/data/tables", headers=h).json()]
    assert "products" in names and "v_low_stock" in names
    u = client.get("/data/users", headers=h).json()
    assert "password_hash" not in u["columns"] and u["total"] >= 1
    assert client.get("/data/products/csv?limit=5", headers=h).text.startswith("product_id")
    assert client.get("/data/users;drop", headers=h).status_code == 404
