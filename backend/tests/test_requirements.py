"""MySQL accounts, encrypted passwords, sp_adjust_stock and the window-function reports."""
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from .conftest import ADMIN_URL, TEST_DB
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def token():
    r = client.post("/auth/login", data={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def as_user():
    import setup_security
    os.environ["SECURITY_ADMIN_URL"] = ADMIN_URL
    setup_security.main()

    def run(name, sql):
        url = make_url(f"{ADMIN_URL.rstrip('/')}/{TEST_DB}").set(username=f"{TEST_DB}_{name}", password=f"{name}_pw")
        with create_engine(url).begin() as c:
            return c.execute(text(sql))
    return run


@pytest.mark.parametrize("name,sql", [
    ("sales", "SELECT * FROM users"),
    ("sales", "UPDATE product_stock SET on_hand = 0"),
    ("warehouse", "UPDATE product_stock SET on_hand = 0"),
    ("manager", "SELECT * FROM audit_log"),
    ("app", "DELETE FROM audit_log"),
    ("app", "UPDATE inventory_movements SET qty_change = 0"),
    ("app", "DROP TABLE reviews"),
])
def test_database_account_is_refused(as_user, name, sql):
    with pytest.raises(DBAPIError, match="denied"):
        as_user(name, sql)


def test_warehouse_changes_stock_only_through_the_procedure(as_user):
    as_user("warehouse", "CALL sp_adjust_stock(1, 3, NULL)")
    as_user("warehouse", "CALL sp_adjust_stock(1, -3, NULL)")


def test_password_hash_is_encrypted_at_rest():
    token()
    with create_engine(os.environ["DATABASE_URL"]).begin() as c:
        stored = c.execute(text("SELECT password_hash FROM users WHERE username='admin'")).scalar()
    assert not bytes(stored).startswith(b"$2")


def test_adjustment_uses_procedure_errors():
    h = token()
    post = lambda p, q: client.post("/inventory/adjustments", headers=h, json={"product_id": p, "qty_change": q, "reason": "count"})
    assert post(999999, 1).status_code == 404
    assert post(1, -10**6).status_code == 409


@pytest.mark.parametrize("period", ["day", "month", "year"])
def test_period_reports(period):
    data = client.get(f"/reports/periods?period={period}", headers=token()).json()
    assert data and {"running_revenue", "change_pct", "moving_avg"} <= set(data[0])
