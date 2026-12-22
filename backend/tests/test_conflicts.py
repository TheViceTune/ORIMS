"""Run:  docker compose exec api pytest -q tests/test_conflicts.py
Edit conflicts (version column) and purchase-order receipt ordering. Needs the same data as test_api.py."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import text
from app.db import engine
from tests.test_api import client, login, pick, db


def test_stale_product_edit_is_rejected():
    h = login("admin", "admin123"); pid = pick()[0]
    cur = client.get(f"/products/{pid}", headers=h).json()
    v, old = cur["version"], cur["color"]
    assert client.patch(f"/products/{pid}", headers=h, json={"color": "A", "version": v}).status_code == 200
    assert client.patch(f"/products/{pid}", headers=h, json={"color": "B", "version": v}).status_code == 409   # stale
    assert client.get(f"/products/{pid}", headers=h).json()["color"] == "A"                                     # B did not overwrite A
    assert client.patch(f"/products/{pid}", headers=h, json={"color": old}).status_code == 200                  # no version = still allowed


def test_stale_supplier_edit_is_rejected():
    h = login("admin", "admin123")
    sid = db("SELECT supplier_id FROM suppliers LIMIT 1")[0]
    cur = next(s for s in client.get("/suppliers", headers=h).json() if s["supplier_id"] == sid)
    v, old = cur["version"], cur["address"]
    assert client.patch(f"/suppliers/{sid}", headers=h, json={"address": "A", "version": v}).status_code == 200
    assert client.patch(f"/suppliers/{sid}", headers=h, json={"address": "B", "version": v}).status_code == 409
    client.patch(f"/suppliers/{sid}", headers=h, json={"address": old})


def test_two_simultaneous_edits_only_one_wins():
    h = login("admin", "admin123"); pid = pick()[0]
    cur = client.get(f"/products/{pid}", headers=h).json()
    start = Barrier(2)
    def send(c):
        start.wait()
        return client.patch(f"/products/{pid}", headers=h, json={"color": c, "version": cur["version"]}).status_code
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(send, ["X", "Y"]))
    assert codes == [200, 409]
    client.patch(f"/products/{pid}", headers=h, json={"color": cur["color"]})


def test_opposite_order_receipts_do_not_deadlock():
    """Two POs for the same two products, received in opposite line order at the same moment (repeated, because it is timing dependent)."""
    h = login("admin", "admin123")
    with engine.connect() as c:
        a, b = [r[0] for r in c.execute(text("SELECT product_id FROM product_stock WHERE product_id IN (SELECT product_id FROM products WHERE is_active=1) ORDER BY product_id LIMIT 2"))]
    sup = db("SELECT supplier_id FROM supplier_contracts WHERE status='active' AND CURDATE() BETWEEN start_date AND end_date LIMIT 1")[0]
    for _ in range(8):
        pos = []
        for _i in range(2):
            po = client.post("/purchase-orders", headers=h, json={"supplier_id": sup, "items": [
                {"product_id": a, "qty_ordered": 1, "unit_cost": 5}, {"product_id": b, "qty_ordered": 1, "unit_cost": 5}]}).json()["po_id"]
            client.post(f"/purchase-orders/{po}/place", headers=h)
            pos.append(po)
        start = Barrier(2)
        def recv(args):
            po, order = args
            start.wait()
            return client.post(f"/purchase-orders/{po}/receive", headers=h,
                               json={"lines": [{"product_id": p, "quantity": 1} for p in order]}).status_code
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(recv, [(pos[0], [a, b]), (pos[1], [b, a])]))
        assert codes == [200, 200]
