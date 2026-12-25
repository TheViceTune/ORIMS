"""Money, stock and input rules."""
import pytest
from sqlalchemy import text

from app.db import engine
from tests.conftest import SCRIPTS
from tests.helpers import *


# ---- startup
def test_trigger_and_procedure_are_created_on_startup():
    compose = SCRIPTS.parent / "docker-compose.yml"
    if not compose.exists():
        pytest.skip("docker-compose.yml is not visible from inside the container")
    assert "create_routines.py" in compose.read_text(encoding="utf-8")


# ---- payments
def test_underpayment_does_not_mark_order_paid():
    h = admin(); o = new_order(h, new_customer(h), new_product(h, price=100))
    r = client.post(f"/orders/{o['order_id']}/payments", headers=h, json={"payment_method": "card", "payment_value": 1})
    assert r.status_code == 422, r.text
    assert ok(client.get(f"/orders/{o['order_id']}", headers=h))["order_status"] == "created"


@pytest.mark.parametrize("price,qty,off", [(10, 3, 1), ("9.99", 7, "0.5"), (100, 3, 33)])
def test_order_total_equals_payment_total(price, qty, off):
    """Rounding the unit price must not leave a 0.01 gap between the order and its payment."""
    h = admin(); pid = new_product(h, price=price, cogs=1)
    code = promo(h, "percentage", 33 if off == 33 else 10)
    o = new_order(h, new_customer(h), pid, qty, code)
    d = ok(client.get(f"/orders/{o['order_id']}", headers=h))
    assert float(o["total"]) == float(d["total"]) == float(d["payment"]["payment_value"])
    pay(h, o)


# ---- promotions
@pytest.mark.parametrize("value", [0.5, 1])
def test_tiny_percentage_is_not_read_as_a_fraction(value):
    """'1' must never silently become 100% off."""
    body = {"promo_name": "x", "promo_type": "percentage", "discount_value": value,
            "start_date": "2020-01-01", "end_date": "2099-12-31"}
    assert client.post("/promotions", headers=admin(), json=body).status_code == 422


def test_editing_a_promotion_cannot_exceed_100_percent():
    h = admin(); code = promo(h)
    body = {"promo_name": "x", "promo_type": "percentage", "discount_value": 500,
            "start_date": "2020-01-01", "end_date": "2099-12-31"}
    assert client.put(f"/promotions/{code}", headers=h, json=body).status_code == 422


def test_fixed_discount_never_makes_a_negative_total():
    h = admin(); pid = new_product(h, price=10, cogs=5)
    assert float(new_order(h, new_customer(h), pid, 2, promo(h, "fixed", 999))["total"]) == 0


@pytest.mark.parametrize("start,end", [("2000-01-01", "2000-12-31"), ("2098-01-01", "2099-01-01")])
def test_promotion_outside_its_dates_is_refused(start, end):
    h = admin()
    code = ok(client.post("/promotions", headers=h, json={"promo_name": "d", "promo_type": "fixed", "discount_value": 1,
                                                          "start_date": start, "end_date": end}), 201)["promo_id"]
    r = client.post("/orders", headers=h, json={"customer_id": new_customer(h),
                    "items": [{"product_id": new_product(h), "quantity": 1, "promo_id": code}]})
    assert r.status_code == 422


# ---- returns
def test_refund_cannot_exceed_what_was_paid():
    h = admin(); pid = new_product(h, price=100); o = new_order(h, new_customer(h), pid)
    deliver(h, o)
    r = client.post(f"/orders/{o['order_id']}/returns", headers=h,
                    json={"product_id": pid, "quantity": 1, "reason": "x", "refund_amount": 100000})
    assert r.status_code == 422, r.text


def test_return_counts_every_line_of_the_same_product():
    """Imported data can repeat a product on two lines of one order."""
    h = admin(); pid = new_product(h); o = new_order(h, new_customer(h), pid, 2)
    deliver(h, o)
    with engine.begin() as c:
        c.execute(text("INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(:o,:p,3,100)"),
                  {"o": o["order_id"], "p": pid})
    ok(client.post(f"/orders/{o['order_id']}/returns", headers=h,
                   json={"product_id": pid, "quantity": 5, "reason": "x"}), 201)


@pytest.mark.parametrize("disposition,restocked", [("restock", 1), ("damaged", 0), ("discard", 0)])
def test_only_restock_adds_stock(disposition, restocked):
    h = admin(); pid = new_product(h, stock=10); o = new_order(h, new_customer(h), pid)
    deliver(h, o)
    rid = ok(client.post(f"/orders/{o['order_id']}/returns", headers=h,
                         json={"product_id": pid, "quantity": 1, "reason": "x"}), 201)["return_id"]
    ok(client.post(f"/returns/{rid}/inspect", headers=h, json={"disposition": disposition}))
    assert stock(pid) == (9 + restocked, 0)


def test_rejected_return_frees_the_quantity_again():
    h = admin(); pid = new_product(h); o = new_order(h, new_customer(h), pid)
    deliver(h, o)
    body = {"product_id": pid, "quantity": 1, "reason": "x"}
    rid = ok(client.post(f"/orders/{o['order_id']}/returns", headers=h, json=body), 201)["return_id"]
    ok(client.post(f"/returns/{rid}/reject", headers=h))
    ok(client.post(f"/orders/{o['order_id']}/returns", headers=h, json=body), 201)


# ---- stock
def test_one_bad_line_rolls_back_the_whole_order():
    h = admin(); good = new_product(h, stock=5); bad = new_product(h, stock=1)
    r = client.post("/orders", headers=h, json={"customer_id": new_customer(h), "items": [
        {"product_id": good, "quantity": 2}, {"product_id": bad, "quantity": 2}]})
    assert r.status_code == 409 and stock(good) == (5, 0) and stock(bad) == (1, 0)


def test_duplicate_lines_are_added_together_before_the_stock_check():
    h = admin(); pid = new_product(h, stock=3)
    r = client.post("/orders", headers=h, json={"customer_id": new_customer(h), "items": [
        {"product_id": pid, "quantity": 2}, {"product_id": pid, "quantity": 2}]})
    assert r.status_code == 409 and stock(pid) == (3, 0)


@pytest.mark.parametrize("what", ["product", "customer"])
def test_deactivated_records_cannot_be_ordered(what):
    h = admin(); pid = new_product(h); cid = new_customer(h)
    if what == "product":
        ok(client.patch(f"/products/{pid}", headers=h, json={"is_active": 0}))
    else:
        ok(client.patch(f"/customers/{cid}/active?active=0", headers=h))
    r = client.post("/orders", headers=h, json={"customer_id": cid, "items": [{"product_id": pid, "quantity": 1}]})
    assert r.status_code == 409


@pytest.mark.parametrize("qty", [0, -1])
def test_order_quantity_must_be_positive(qty):
    h = admin()
    r = client.post("/orders", headers=h, json={"customer_id": 1, "items": [{"product_id": 1, "quantity": qty}]})
    assert r.status_code == 422


# ---- input validation: bad input must give a clear 4xx, never a crash (500)
@pytest.mark.parametrize("body", [{"supplier_name": None}, {"lead_time_days": None}, {"is_active": None}])
def test_supplier_required_fields_cannot_be_blanked(body):
    assert client.patch("/suppliers/1", headers=admin(), json=body).status_code == 422


@pytest.mark.parametrize("body", [{"full_name": None}, {"full_name": "   "}, {"is_active": None}])
def test_customer_required_fields_cannot_be_blanked(body):
    h = admin()
    assert client.patch(f"/customers/{new_customer(h)}", headers=h, json=body).status_code == 422


def test_customer_cannot_be_created_with_a_blank_name():
    assert client.post("/customers", headers=admin(), json={"full_name": "  ", "zip": 10000}).status_code == 422


def test_optional_customer_fields_can_be_cleared():
    h = admin(); cid = new_customer(h)
    ok(client.patch(f"/customers/{cid}", headers=h, json={"phone": "1", "email": "a@example.com"}))
    ok(client.patch(f"/customers/{cid}", headers=h, json={"phone": None, "email": None}))
    c = ok(client.get(f"/customers/{cid}", headers=h))
    assert c["phone"] is None and c["email"] is None


@pytest.mark.parametrize("body", [{"price": 30}, {"cogs": 200}])
def test_price_stays_above_cost_even_without_the_database_check(body):
    """load_csv.py can DROP the CHECK constraint when the dataset breaks it, so the API has to check too."""
    h = admin(); pid = new_product(h, price=100, cogs=40)
    with engine.begin() as c:
        c.execute(text("ALTER TABLE products DROP CHECK ck_prod_margin"))
    try:
        assert client.patch(f"/products/{pid}", headers=h, json=body).status_code == 422
    finally:
        with engine.begin() as c:
            c.execute(text("UPDATE products SET price=100, cogs=40 WHERE product_id=:p"), {"p": pid})
            c.execute(text("ALTER TABLE products ADD CONSTRAINT ck_prod_margin CHECK (cogs < price)"))


def test_deactivating_a_missing_customer_is_404():
    assert client.patch("/customers/999999999/active?active=0", headers=admin()).status_code == 404


def test_negative_shipping_fee_is_refused():
    h = admin(); o = new_order(h, new_customer(h), new_product(h)); pay(h, o)
    r = client.patch(f"/orders/{o['order_id']}/status", headers=h, json={"status": "shipped", "shipping_fee": -5})
    assert r.status_code == 422


@pytest.mark.parametrize("prefix", ["", "P"])
def test_inventory_search_accepts_the_on_screen_code(prefix):
    h = admin(); pid = new_product(h)
    rows = ok(client.get("/inventory", headers=h, params={"q": f"{prefix}{pid:04d}"}))["rows"]
    assert pid in [r["product_id"] for r in rows]


def test_blank_optional_numbers_in_supplier_forms_use_defaults():
    """The screens send null for a box left empty."""
    h = admin()
    sid = ok(client.post("/suppliers", headers=h, json={"supplier_name": f"S-{tag()}", "lead_time_days": None}), 201)["supplier_id"]
    ok(client.post(f"/suppliers/{sid}/products", headers=h,
                   json={"product_id": new_product(h), "unit_cost": 1, "lead_time_days": None, "minimum_order_qty": None}), 201)


def test_blank_installments_means_one():
    h = admin(); o = new_order(h, new_customer(h), new_product(h))
    ok(client.post(f"/orders/{o['order_id']}/payments", headers=h,
                   json={"payment_method": "card", "payment_value": o["total"], "installments": None}), 201)
    assert ok(client.get(f"/orders/{o['order_id']}", headers=h))["payment"]["installments"] == 1


def test_a_fully_discounted_order_can_still_be_paid():
    h = admin(); pid = new_product(h, price=10, cogs=5)
    pay(h, new_order(h, new_customer(h), pid, 1, promo(h, "fixed", 999)))
