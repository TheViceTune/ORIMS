"""What the screens rely on: searching by the on-screen codes and enough demo suppliers."""
from tests.test_api import client, login, db


def test_search_by_screen_codes():
    h = login("admin", "admin123")
    for path, table, col, prefix in [("/orders", "orders", "order_id", "ORD-"), ("/products", "products", "product_id", "P"),
                                     ("/customers", "customers", "customer_id", "C")]:
        i = db(f"SELECT MIN({col}) FROM {table}")[0]
        rows = client.get(path, headers=h, params={"q": f"{prefix}{i:04d}"}).json()["rows"]
        assert i in [r[col] for r in rows], path


def test_demo_suppliers_have_products_and_contracts():
    rows = client.get("/suppliers", headers=login("admin", "admin123")).json()
    assert len(rows) >= 15
    assert all(r["product_count"] > 0 and r["contract_until"] and r["phone"] and r["address"] for r in rows[:15])
