"""Dashboard totals, aggregations, and the cancel / re-order edge cases."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from tests.test_api import client, login, pick, stock


def _order(h, cust, pid, qty):
    return client.post("/orders", headers=h, json={"customer_id": cust, "items": [{"product_id": pid, "quantity": qty}]})


def _together(call):
    start = Barrier(2)
    def run(_):
        start.wait()
        return call().status_code
    with ThreadPoolExecutor(2) as pool:
        return sorted(pool.map(run, range(2)))


def test_cancelled_order_stays_cancelled_and_reorder_is_new():
    h = login("admin", "admin123"); pid, cust = pick(); before = stock(pid)
    oid = _order(h, cust, pid, 2).json()["order_id"]
    assert client.put(f"/orders/{oid}", headers=h, json={"status": "cancelled"}).status_code == 200
    for status in ("cancelled", "created", "paid"):           # no second restock, no re-activation
        assert client.put(f"/orders/{oid}", headers=h, json={"status": status}).status_code == 409
    assert stock(pid) == before
    again = _order(h, cust, pid, 2).json()["order_id"]
    assert again != oid and stock(pid) == (before[0], before[1] + 2)
    client.put(f"/orders/{again}", headers=h, json={"status": "cancelled"})


def test_double_cancel_releases_stock_once():
    h = login("admin", "admin123"); pid, cust = pick(); before = stock(pid)
    oid = _order(h, cust, pid, 2).json()["order_id"]
    assert _together(lambda: client.put(f"/orders/{oid}", headers=h, json={"status": "cancelled"})) == [200, 409]
    assert stock(pid) == before


def test_two_orders_cannot_take_the_same_stock():
    h = login("admin", "admin123"); pid, cust = pick(); before = stock(pid)
    free = before[0] - before[1]
    made = []
    def call():
        r = _order(h, cust, pid, free)
        if r.status_code == 201: made.append(r.json()["order_id"])
        return r
    assert _together(call) == [201, 409]
    client.put(f"/orders/{made[0]}", headers=h, json={"status": "cancelled"})
    assert stock(pid) == before


def test_dashboard_and_aggregations():
    h = login("admin", "admin123")
    d = client.get("/reports/dashboard", headers=h).json()
    assert {"total_revenue", "total_products", "total_orders", "total_customers",
            "revenue_change_pct", "orders_change_pct"} <= set(d)
    assert 0 < len(d["recent_orders"]) <= 10
    top = client.get("/reports/top-customers?limit=3", headers=h).json()
    assert top and top[0]["total_spent"] >= top[-1]["total_spent"]
    row = client.get("/customers", headers=h, params={"q": top[0]["customer_id"]}).json()["rows"]
    mine = next(c for c in row if c["customer_id"] == top[0]["customer_id"])
    assert (mine["total_orders"], mine["total_spent"]) == (top[0]["total_orders"], top[0]["total_spent"])
    sup = client.get("/reports/by-supplier", headers=h).json()
    assert sup and {"products_supplied", "on_hand", "units_sold", "units_received"} <= set(sup[0])
