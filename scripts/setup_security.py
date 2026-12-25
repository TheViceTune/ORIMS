"""MySQL roles and least-privilege accounts (idempotent). Needs an account that may create users.
   docker compose exec api python /scripts/setup_security.py
Accounts for database `orims`: orims_app (used by the API), orims_admin, orims_manager, orims_warehouse, orims_sales."""
import os
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

# demo passwords: override with DB_APP_PASSWORD, DB_ADMIN_PASSWORD, ... outside a classroom
ACCOUNTS = ("app", "admin", "manager", "warehouse", "sales")
APPEND_ONLY = {"audit_log", "inventory_movements", "order_status_history"}


def grants(db, tables):
    on = lambda privs, names: [f"{privs} ON `{db}`.`{t}`" for t in names]
    everything = [f"SELECT ON `{db}`.*", f"EXECUTE ON `{db}`.*"]
    return {
        # the API: read and add everywhere, change only mutable tables, delete from two
        "app": everything + on("INSERT", tables) + on("UPDATE", [t for t in tables if t not in APPEND_ONLY])
               + on("DELETE", ["categories", "supplier_products"]),
        "admin": [f"ALL PRIVILEGES ON `{db}`.*"],
        # manager: reads business data (not users or the audit log), maintains the catalog and suppliers
        "manager": on("SELECT", [t for t in tables if t not in ("users", "audit_log")]
                      + ["v_low_stock", "v_inventory_value", "v_demand_90d", "v_days_of_supply",
                         "v_sales_daily", "v_sales_monthly", "v_sales_annual"])
                   + on("INSERT, UPDATE", ["products", "categories", "promotions", "suppliers",
                                           "supplier_contracts", "supplier_products", "product_stock"]),
        # warehouse: stock changes only through the two procedures
        "warehouse": on("SELECT", ["products", "categories", "suppliers", "product_stock", "inventory_movements",
                                   "purchase_orders", "purchase_order_items", "orders", "order_items",
                                   "shipments", "returns", "v_low_stock"])
                     + on("UPDATE", ["shipments"])
                     + [f"EXECUTE ON PROCEDURE `{db}`.`{p}`" for p in ("sp_receive_po", "sp_adjust_stock")],
        # sales: reads what is needed to sell, maintains customers; orders go through the application
        "sales": on("SELECT", ["products", "categories", "promotions", "geography", "customers", "orders",
                               "order_items", "payments", "shipments", "returns", "product_stock"])
                 + on("INSERT, UPDATE", ["customers"]),
    }


def main():
    url = os.environ.get("SECURITY_ADMIN_URL")
    if not url:
        print("[security] SECURITY_ADMIN_URL not set, skipping MySQL accounts")
        return
    db = make_url(os.environ["DATABASE_URL"]).database
    eng = create_engine(make_url(url).set(database=db))
    raw = eng.raw_connection()
    try:
        cur = raw.cursor()
        cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'", (db,))
        tables = sorted(r[0] for r in cur.fetchall())
        per = grants(db, tables)
        for name in ACCOUNTS:
            user, role = f"'{db}_{name}'@'%'", f"'{db}_role_{name}'@'%'"
            pw = os.environ.get(f"DB_{name.upper()}_PASSWORD", f"{name}_pw")
            cur.execute(f"DROP ROLE IF EXISTS {role}")          # rebuilt from scratch, so removed grants do not linger
            cur.execute(f"CREATE ROLE {role}")
            for g in per[name]:
                cur.execute(f"GRANT {g} TO {role}")
            cur.execute(f"CREATE USER IF NOT EXISTS {user} IDENTIFIED BY '{pw}'")
            cur.execute(f"GRANT {role} TO {user}")
            cur.execute(f"SET DEFAULT ROLE ALL TO {user}")
        raw.commit()
    finally:
        raw.close()
    print(f"[security] MySQL roles and accounts ready for `{db}`")


if __name__ == "__main__":
    main()
