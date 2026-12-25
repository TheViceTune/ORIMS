"""Edit a record in one place -> every screen that shows it must follow.
And the opposite: prices on EXISTING orders must never change."""
from tests.helpers import *


def test_customer_rename_shows_everywhere():
    h = admin(); cid = new_customer(h); o = new_order(h, cid, new_product(h))
    name = f"Renamed {tag()}"
    ok(client.patch(f"/customers/{cid}", headers=h, json={"full_name": name, "phone": "0911", "email": "n@example.com"}))

    detail = ok(client.get(f"/orders/{o['order_id']}", headers=h))
    assert (detail["full_name"], detail["phone"], detail["email"]) == (name, "0911", "n@example.com")
    assert ok(client.get("/orders", headers=h, params={"customer_id": cid}))["rows"][0]["full_name"] == name
    recent = ok(client.get("/reports/dashboard", headers=h))["recent_orders"]
    assert next(r for r in recent if r["order_id"] == o["order_id"])["full_name"] == name
    assert name in [r["full_name"] for r in ok(client.get("/reports/top-customers?limit=100", headers=h))]


def test_product_rename_shows_on_order_inventory_and_supplier():
    h = admin(); pid = new_product(h); o = new_order(h, new_customer(h), pid)
    name = f"Renamed {tag()}"
    ok(client.patch(f"/products/{pid}", headers=h, json={"product_name": name}))

    assert ok(client.get(f"/orders/{o['order_id']}", headers=h))["items"][0]["product_name"] == name
    assert ok(client.get("/inventory", headers=h, params={"q": name}))["total"] == 1
    ok(client.post("/suppliers/1/products", headers=h, json={"product_id": pid, "unit_cost": 1}), 201)
    mapped = ok(client.get("/suppliers/1/products", headers=h))
    assert next(r for r in mapped if r["product_id"] == pid)["product_name"] == name


def test_price_change_does_not_rewrite_old_orders():
    h = admin(); pid = new_product(h, price=100); cust = new_customer(h)
    old = new_order(h, cust, pid, 2)
    ok(client.patch(f"/products/{pid}", headers=h, json={"price": 150}))
    assert float(ok(client.get(f"/orders/{old['order_id']}", headers=h))["total"]) == 200
    assert float(new_order(h, cust, pid, 2)["total"]) == 300


def test_supplier_rename_shows_on_products_and_purchase_orders():
    h = admin(); pid = new_product(h)
    sid = ok(client.post("/suppliers", headers=h, json={"supplier_name": f"S-{tag()}"}), 201)["supplier_id"]
    ok(client.post(f"/suppliers/{sid}/contracts", headers=h, json={"start_date": "2020-01-01", "end_date": "2099-01-01"}), 201)
    ok(client.post(f"/suppliers/{sid}/products", headers=h, json={"product_id": pid, "unit_cost": 1, "is_preferred": 1}), 201)
    po = ok(client.post("/purchase-orders", headers=h,
                        json={"supplier_id": sid, "items": [{"product_id": pid, "qty_ordered": 1, "unit_cost": 1}]}), 201)["po_id"]
    name = f"Renamed {tag()}"
    ok(client.patch(f"/suppliers/{sid}", headers=h, json={"supplier_name": name}))
    assert ok(client.get(f"/products/{pid}", headers=h))["supplier"] == name
    assert ok(client.get(f"/purchase-orders/{po}", headers=h))["supplier_name"] == name


def test_category_rename_moves_products_and_promotions():
    h = admin(); old = f"Cat-{tag()}"
    cat = ok(client.post("/categories", headers=h, json={"name": old}), 201)["category_id"]
    pid = new_product(h, category=old); code = promo(h, category=old)
    new = f"Cat-{tag()}"
    ok(client.patch(f"/categories/{cat}", headers=h, json={"name": new}))
    assert ok(client.get(f"/products/{pid}", headers=h))["category"] == new
    # the promotion was for this group of products, so it must still work after the rename
    assert float(new_order(h, new_customer(h), pid, 1, code)["total"]) == 90


def test_deactivating_keeps_history():
    h = admin(); cid = new_customer(h); pid = new_product(h); o = new_order(h, cid, pid)
    ok(client.patch(f"/customers/{cid}/active?active=0", headers=h))
    ok(client.patch(f"/products/{pid}", headers=h, json={"is_active": 0}))
    d = ok(client.get(f"/orders/{o['order_id']}", headers=h))
    assert d["customer_id"] == cid and d["items"][0]["product_id"] == pid
