"""Every pytest run builds its own database (orims_test) with small made-up data.
Your real `orims` database is never read or written.

Inside Docker:  docker compose exec api pytest -v
Elsewhere:      set TEST_ADMIN_URL to a MySQL account that may create databases.
"""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import bcrypt
from pymysql.constants import CLIENT
from sqlalchemy import create_engine, text

ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "mysql+pymysql://root:root_pw@db:3306")
TEST_DB = "orims_test"
# must be set BEFORE anything imports `app`, which reads it once
os.environ["DATABASE_URL"] = f"{ADMIN_URL.rstrip('/')}/{TEST_DB}"


def _find(*candidates):
    for c in candidates:
        if Path(c).is_dir():
            return Path(c)
    raise RuntimeError(f"none of these folders exist: {candidates} (run `docker compose up -d` again after pulling)")


HERE = Path(__file__).resolve()
SCRIPTS = _find("/scripts", HERE.parents[2] / "scripts")
SQL = _find("/db/init", HERE.parents[2] / "db" / "init")


def _build():
    server = create_engine(ADMIN_URL.rstrip("/") + "/")
    with server.begin() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB}"))
        c.execute(text(f"CREATE DATABASE {TEST_DB}"))

    multi = create_engine(os.environ["DATABASE_URL"], connect_args={"client_flag": CLIENT.MULTI_STATEMENTS})
    raw = multi.raw_connection()
    cur = raw.cursor()
    for f in sorted(SQL.glob("*.sql")):
        cur.execute(f.read_text(encoding="utf-8"))
        while cur.nextset():
            pass
    raw.commit()
    raw.close()

    sys.path.insert(0, str(SCRIPTS))
    import create_routines, migrate_v2, seed_synthetic
    migrate_v2.main()
    create_routines.main()
    _seed()
    migrate_v2.main()          # second pass: sku, categories, supplier mappings, contracts
    seed_synthetic.main()      # names, phones, 12 more suppliers


def _seed():
    eng = create_engine(os.environ["DATABASE_URL"])
    today = date.today()
    with eng.begin() as c:
        c.execute(text("INSERT INTO geography VALUES (10000,'Hanoi','North','Hai Ba Trung'),(70000,'Ho Chi Minh','South','District 1')"))
        for i in range(1, 31):
            c.execute(text("""INSERT INTO products(product_id,product_name,category,size,color,price,cogs)
                              VALUES(:i,:n,:c,'M','black',:p,:k)"""),
                      {"i": i, "n": f"Test Product {i}", "c": ["Jackets", "Shoes", "Bags"][i % 3],
                       "p": 100 + i, "k": 50 + i})
        for i in range(1, 11):
            c.execute(text("INSERT INTO customers(customer_id,zip,signup_date) VALUES(:i,10000,:d)"), {"i": i, "d": today})
        c.execute(text("""INSERT INTO suppliers(supplier_id,supplier_name,email) VALUES
            (1,'Saigon Textiles','a@example.com'),(2,'Hanoi Garments','b@example.com'),(3,'Danang Apparel','c@example.com')"""))
        c.execute(text("""INSERT INTO product_stock(product_id,on_hand,supplier_id)
                          SELECT product_id, 500, 1 + (product_id % 3) FROM products"""))
        # a little history so dashboard and report tests have something to add up
        for i in range(1, 9):
            oid = c.execute(text("""INSERT INTO orders(order_date,customer_id,zip,order_status,payment_method)
                VALUES(:d,:c,10000,'delivered','card')"""), {"d": today - timedelta(days=i * 20), "c": i}).lastrowid
            c.execute(text("INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES(:o,:p,:q,100)"),
                      {"o": oid, "p": i, "q": i})
        pw = bcrypt.hashpw(b"admin123", bcrypt.gensalt()).decode()
        c.execute(text("INSERT INTO users(username,password_hash,role) VALUES('admin',:h,'admin')"), {"h": pw})


_build()
