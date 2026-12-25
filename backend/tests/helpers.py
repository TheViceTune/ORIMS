"""Small builders so each test reads as a story. All of them create NEW records."""
import uuid

from tests.test_api import client, login, make_user, db


def admin():
    return login("admin", "admin123")


def tag():
    return uuid.uuid4().hex[:8]


def ok(r, code=200):
    assert r.status_code == code, f"expected {code}, got {r.status_code}: {r.text}"
    return r.json()


def new_product(h, price=100, cogs=40, stock=50, category=None):
    body = {"product_name": f"P-{tag()}", "price": price, "cogs": cogs, "initial_stock": stock, "category": category}
    return ok(client.post("/products", headers=h, json=body), 201)["product_id"]


def new_customer(h):
    return ok(client.post("/customers", headers=h, json={"full_name": f"C-{tag()}", "zip": 10000}), 201)["customer_id"]


def new_order(h, cust, pid, qty=1, promo=None):
    body = {"customer_id": cust, "items": [{"product_id": pid, "quantity": qty, "promo_id": promo}]}
    return ok(client.post("/orders", headers=h, json=body), 201)


def pay(h, order):
    body = {"payment_method": "card", "payment_value": order["total"]}
    return ok(client.post(f"/orders/{order['order_id']}/payments", headers=h, json=body), 201)


def deliver(h, order):
    pay(h, order)
    ok(client.post(f"/orders/{order['order_id']}/shipments", headers=h, json={}), 201)
    ok(client.post(f"/shipments/{order['order_id']}/deliver", headers=h))


def promo(h, kind="percentage", value=10, category=None):
    body = {"promo_name": f"promo-{tag()}", "promo_type": kind, "discount_value": value,
            "start_date": "2020-01-01", "end_date": "2099-12-31", "applicable_category": category}
    return ok(client.post("/promotions", headers=h, json=body), 201)["promo_id"]


def stock(pid):
    return tuple(db("SELECT on_hand, reserved FROM product_stock WHERE product_id=:p", p=pid))
