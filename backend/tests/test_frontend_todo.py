"""Checks for the frontend to-do list. Needs the same data as test_api.py."""
import uuid
from tests.test_api import client, login, make_user, db, pick


def test_dashboard_has_previous_period_and_12_months():
    d = client.get("/reports/dashboard", headers=login("admin", "admin123")).json()
    assert {"revenue_prev_30d", "orders_prev_30d"} <= set(d)
    assert 0 < len(d["monthly_revenue"]) <= 12 and set(d["monthly_revenue"][0]) == {"month", "year", "revenue"}


def test_product_search_by_category_and_supplier_name():
    h = login("admin", "admin123")
    cat = db("SELECT category FROM products WHERE category IS NOT NULL LIMIT 1")[0]
    r = client.get("/products", headers=h, params={"q": cat}).json()
    assert r["total"] > 0 and "supplier" in r["rows"][0]


def test_inactive_customers_filtered_by_api():
    h = login("admin", "admin123")
    zip_ok = db("SELECT zip FROM geography LIMIT 1")[0]
    name = f"Inactive {uuid.uuid4().hex[:8]}"
    cid = client.post("/customers", headers=h, json={"full_name": name, "zip": zip_ok}).json()["customer_id"]
    client.patch(f"/customers/{cid}/active?active=0", headers=h)
    assert client.get("/customers", headers=h, params={"q": name, "active": 1}).json()["total"] == 0
    assert client.get("/customers", headers=h, params={"q": name}).json()["total"] == 1     # default is unchanged


def test_promotion_switch_keeps_dates():
    h = login("admin", "admin123"); pid, cust = pick()
    body = {"promo_name": f"sw-{uuid.uuid4().hex[:6]}", "promo_type": "fixed", "discount_value": 1,
            "start_date": "2020-01-01", "end_date": "2099-12-31"}
    promo = client.post("/promotions", headers=h, json=body).json()["promo_id"]
    assert client.patch(f"/promotions/{promo}/active?active=0", headers=h).status_code == 200
    row = client.get("/promotions", headers=h, params={"q": body["promo_name"]}).json()["rows"][0]
    assert (row["start_date"], row["end_date"], row["is_active_now"]) == ("2020-01-01", "2099-12-31", 0)
    r = client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": 1, "promo_id": promo}]})
    assert r.status_code == 422 and "deactivated" in r.text
    assert client.patch(f"/promotions/{promo}/active?active=1", headers=make_user("sales")).status_code == 403
    assert client.patch("/promotions/PROMO-nope/active?active=1", headers=h).status_code == 404
