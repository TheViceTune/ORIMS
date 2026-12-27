"""Index benchmark on generated data, in a throw-away database (orims_bench).
   docker compose exec api python /scripts/benchmark.py
Each query runs with its index and with IGNORE INDEX: median of 5 warm runs, plus both EXPLAIN ANALYZE plans."""
import os, statistics, time
from pathlib import Path
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

N, DB = 200_000, "orims_bench"
url = make_url(os.environ["SECURITY_ADMIN_URL"])          # needs CREATE DATABASE (root in docker-compose)
schema = next(p for p in (Path("/db/init/01_schema.sql"), Path(__file__).resolve().parents[1] / "db/init/01_schema.sql") if p.exists())

with create_engine(url).begin() as c:
    c.execute(text(f"DROP DATABASE IF EXISTS {DB}"))
    c.execute(text(f"CREATE DATABASE {DB}"))
eng = create_engine(url.set(database=DB))
with eng.begin() as c:
    ddl = "\n".join(l.split("--")[0] for l in schema.read_text(encoding="utf-8").splitlines())
    for stmt in ddl.split(";"):
        if stmt.strip():
            c.exec_driver_sql(stmt)
    c.exec_driver_sql(f"SET SESSION cte_max_recursion_depth = {N + 1}")
    seq = f"WITH RECURSIVE s(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM s WHERE n < {N}) "
    c.exec_driver_sql("INSERT INTO geography VALUES (1,'c','r','d')")
    c.exec_driver_sql("INSERT INTO customers(customer_id,zip) VALUES (1,1)")
    c.exec_driver_sql("INSERT INTO products(product_id,product_name,price,cogs) " + seq + "SELECT n,CONCAT('P',n),100,50 FROM s WHERE n<=1000")
    # dates spread over 2 years; 1 order in 1000 is still 'created'
    c.exec_driver_sql("INSERT INTO orders(order_id,order_date,customer_id,zip,order_status) " + seq +
                      "SELECT n, DATE_SUB('2026-12-31', INTERVAL n MOD 730 DAY), 1, 1, IF(n MOD 1000=0,'created','delivered') FROM s")
    c.exec_driver_sql("INSERT INTO order_items(order_id,product_id,quantity,unit_price) " + seq + "SELECT n, 1 + n MOD 1000, 1, 100 FROM s")
    c.exec_driver_sql("INSERT INTO inventory_movements(product_id,movement_type,qty_change,created_at) " + seq +
                      "SELECT 1 + n MOD 1000, 'sale', -1, TIMESTAMP('2025-01-01') + INTERVAL n MINUTE FROM s")
    c.exec_driver_sql("ANALYZE TABLE orders, order_items, inventory_movements")

QUERIES = [
    ("Order value, last 7 days", "idx_orders_date",
     "SELECT SUM(oi.quantity*oi.unit_price) FROM orders o {hint} JOIN order_items oi ON oi.order_id=o.order_id WHERE o.order_date > '2026-12-24'"),
    ("Orders still created", "idx_orders_status",
     "SELECT order_id, order_date FROM orders {hint} WHERE order_status='created'"),
    ("Latest 25 movements of a product", "idx_mov_product",
     "SELECT * FROM inventory_movements {hint} WHERE product_id=7 ORDER BY created_at DESC LIMIT 25"),
]

def median_ms(c, sql):
    c.exec_driver_sql(sql).fetchall()                      # warm-up
    times = []
    for _ in range(5):
        t = time.perf_counter(); c.exec_driver_sql(sql).fetchall(); times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)

with eng.connect() as c:
    for title, index, sql in QUERIES:
        # idx_mov_product also backs the foreign key, so IGNORE (not DROP) it
        without, with_ = sql.format(hint=f"IGNORE INDEX ({index})"), sql.format(hint="")
        a, b = median_ms(c, without), median_ms(c, with_)
        print(f"\n## {title} ({index}): without {a:.2f} ms, with {b:.2f} ms, {a / b:.0f}x\n{with_}")
        for label, q in (("WITHOUT", without), ("WITH", with_)):
            print(f"-- {label}\n" + c.exec_driver_sql("EXPLAIN ANALYZE " + q).scalar())
with create_engine(url).begin() as c:
    c.execute(text(f"DROP DATABASE {DB}"))
