"""The role table in readme.md section 6, checked against the API itself."""
import pytest
from tests.helpers import *

ROLES = ("admin", "manager", "warehouse", "sales")

# (method, path, roles allowed)
MATRIX = [
    ("get", "/reports/dashboard", ROLES),
    ("get", "/products", ROLES),
    ("get", "/inventory", ROLES),
    ("get", "/payments", ("admin", "manager", "sales")),
    ("get", "/shipments", ("admin", "manager", "warehouse", "sales")),
    ("get", "/returns", ("admin", "manager", "warehouse", "sales")),
    ("get", "/suppliers", ("admin", "manager", "warehouse")),
    ("get", "/purchase-orders", ("admin", "manager", "warehouse")),
    ("get", "/inventory/movements", ("admin", "manager", "warehouse")),
    ("get", "/reports/sales-trend", ("admin", "manager")),
    ("get", "/data/tables", ("admin", "manager")),
    ("get", "/users", ("admin",)),
    ("get", "/audit", ("admin",)),
    ("get", "/data/users", ("admin",)),
    ("get", "/data/users/csv", ("admin",)),
    ("get", "/data/audit_log", ("admin",)),
    ("post", "/products", ("admin", "manager")),
    ("post", "/categories", ("admin", "manager")),
    ("post", "/promotions", ("admin", "manager")),
    ("post", "/suppliers", ("admin", "manager")),
    ("post", "/customers", ("admin", "manager", "sales")),
    ("post", "/orders", ("admin", "manager", "sales")),
    ("post", "/purchase-orders", ("admin", "manager", "warehouse")),
    ("post", "/inventory/adjustments", ("admin", "manager", "warehouse")),
    ("post", "/returns/RET-0/inspect", ("admin", "manager", "warehouse")),
    ("post", "/returns/RET-0/reject", ("admin", "manager", "warehouse")),
]


@pytest.fixture(scope="module")
def tokens():
    return {r: admin() if r == "admin" else make_user(r) for r in ROLES}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("method,path,allowed", MATRIX, ids=[f"{m}{p}" for m, p, _ in MATRIX])
def test_role_matrix(tokens, role, method, path, allowed):
    # an empty body is enough: a permitted role gets 2xx / 404 / 422, a forbidden one gets 403
    r = client.request(method, path, headers=tokens[role], **({"json": {}} if method == "post" else {}))
    assert (r.status_code != 403) == (role in allowed), f"{role} {method} {path} -> {r.status_code}"
    assert r.status_code < 500


@pytest.mark.parametrize("url", ["status", "order"])
def test_warehouse_cannot_mark_an_order_paid(tokens, url):
    h = tokens["admin"]; o = new_order(h, new_customer(h), new_product(h))
    path = f"/orders/{o['order_id']}" + ("/status" if url == "status" else "")
    assert client.patch(path, headers=tokens["warehouse"], json={"status": "paid"}).status_code == 403
    assert ok(client.get(f"/orders/{o['order_id']}", headers=h))["order_status"] == "created"


def test_disabled_user_is_locked_out_immediately():
    h = admin(); token = make_user("sales")
    uid = ok(client.get("/auth/me", headers=token))["user_id"]
    ok(client.patch(f"/users/{uid}", headers=h, json={"is_active": 0}))
    assert client.get("/products", headers=token).status_code == 401


def test_admin_cannot_lock_themselves_out():
    h = admin(); me = ok(client.get("/auth/me", headers=h))["user_id"]
    assert client.patch(f"/users/{me}", headers=h, json={"is_active": 0}).status_code == 409
