"""Load the dataset into MySQL.
   docker compose exec api python /scripts/load_csv.py

Safe to re-run: each table is emptied and reloaded in its own transaction.
Step 1 is a PRE-FLIGHT: every CSV is checked against the table definitions BEFORE anything is written,
and all problems are listed at once (wrong data types, missing NOT NULL values, duplicate keys...).
Nothing is loaded until the pre-flight is clean."""
import os, sys, time
import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(__file__))
import create_routines, migrate_v2, seed_synthetic, setup_security
create_routines.main()
migrate_v2.main()                      # make sure v2 tables/columns exist

eng = create_engine(os.environ["DATABASE_URL"])
DATA = os.environ.get("DATA_DIR", "/data")
ORDER = ["geography", "products", "customers", "promotions", "orders", "order_items",
         "payments", "shipments", "returns", "reviews", "sales", "inventory"]
TABLE_OF = {"inventory": "inventory_snapshots"}          # csv name -> table name
RENAME = {"sales": {"date": "sale_date"}}                 # csv header -> column name
NUM = {"tinyint", "smallint", "mediumint", "int", "bigint", "decimal", "float", "double"}
DATE = {"date", "datetime", "timestamp"}
# business-rule CHECKs that real data may violate: dropped automatically (the API still enforces them for new rows)
CHECKS = [("products", "ck_prod_margin", lambda d: (pd.to_numeric(d["cogs"], errors="coerce") >= pd.to_numeric(d["price"], errors="coerce")).sum() if {"cogs", "price"} <= set(d) else 0),
          ("products", "ck_prod_size", lambda d: (~d["size"].isin(["S", "M", "L", "XL"]) & d["size"].notna()).sum() if "size" in d else 0),
          ("reviews", "ck_rating", lambda d: (~pd.to_numeric(d["rating"], errors="coerce").between(1, 5) & d["rating"].notna()).sum() if "rating" in d else 0)]

def read(csv_name):
    path = f"{DATA}/{csv_name}.csv"
    if not os.path.exists(path): return None
    df = pd.read_csv(path, low_memory=False)
    df.columns = [x.strip().lower() for x in df.columns]
    t = TABLE_OF.get(csv_name, csv_name)
    return df.rename(columns=RENAME.get(t, {}))

def table_meta(c, t):
    r = c.execute(text("""SELECT column_name, data_type, is_nullable, column_default, extra FROM information_schema.columns
                          WHERE table_schema=DATABASE() AND table_name=:t"""), {"t": t}).fetchall()
    return {x[0].lower(): {"type": x[1].lower(), "null": x[2] == "YES", "default": x[3], "extra": (x[4] or "").lower()} for x in r}

def pk_cols(c, t):
    return [x[0].lower() for x in c.execute(text("""SELECT column_name FROM information_schema.key_column_usage
        WHERE table_schema=DATABASE() AND table_name=:t AND constraint_name='PRIMARY' ORDER BY ordinal_position"""), {"t": t})]

# ------------------------------------------------------------------ 1) pre-flight
frames, problems, notes = {}, [], []
print("=== Pre-flight check (nothing is written yet) ===")
with eng.connect() as c:
    for name in ORDER:
        df = read(name)
        t = TABLE_OF.get(name, name)
        if df is None:
            print(f"[{name}] no {name}.csv in /data -> skipped"); continue
        meta, pk = table_meta(c, t), pk_cols(c, t)
        shared = [x for x in df.columns if x in meta]
        print(f"[{t}] {len(df):,} rows | loading {len(shared)} columns" +
              (f" | CSV columns ignored: {sorted(set(df.columns) - set(shared))}" if set(df.columns) - set(shared) else ""))
        for col in shared:
            s, ty = df[col], meta[col]["type"]
            if ty in NUM:
                bad = s.notna() & pd.to_numeric(s, errors="coerce").isna()
            elif ty in DATE:
                bad = s.notna() & pd.to_datetime(s, errors="coerce").isna()
            else:
                continue
            if bad.any(): problems.append(f"{t}.{col} is {ty.upper()} in the database but the CSV has values like {s[bad].iloc[0]!r} ({bad.sum():,} rows)")
        for col, m in meta.items():
            if m["null"] or m["default"] is not None or "auto_increment" in m["extra"] or "generated" in m["extra"]: continue
            if col not in df.columns: problems.append(f"{t}.{col} is NOT NULL but the CSV has no such column")
            elif df[col].isna().any(): problems.append(f"{t}.{col} is NOT NULL but {df[col].isna().sum():,} CSV rows are empty")
        if pk and set(pk) <= set(df.columns) and df.duplicated(pk).any():
            problems.append(f"{t}: {df.duplicated(pk).sum():,} duplicate rows for primary key {pk}")
        for ct, cname, fn in CHECKS:
            if ct == t and fn(df): notes.append((t, cname, int(fn(df))))
        frames[name] = df
if problems:
    print("\nPRE-FLIGHT FAILED. Fix these, then run the loader again (nothing was loaded):")
    for p in problems: print("  -", p)
    print("\nFix by changing the column type in db/init/01_schema.sql (then: docker compose down -v && docker compose up -d), or by cleaning the CSV.")
    sys.exit(1)
print("Pre-flight OK.\n")

# ------------------------------------------------------------------ 2) load (one transaction per table)
with eng.begin() as c:
    for t, cname, n in notes:
        print(f"[note] {n:,} rows in {t} break the rule {cname}; dropping that CHECK (the API still enforces it for new rows)")
        c.exec_driver_sql(f"ALTER TABLE {t} DROP CHECK {cname}")
for name in ORDER:
    if name not in frames: continue
    t, df = TABLE_OF.get(name, name), frames.pop(name)
    t0 = time.time()
    with eng.begin() as c:
        c.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        meta = table_meta(c, t)
        keep = [x for x in df.columns if x in meta]
        if c.execute(text(f"SELECT COUNT(*) FROM `{t}`")).scalar(): c.execute(text(f"DELETE FROM `{t}`"))
        data = df[keep].astype(object).where(df[keep].notna(), None)
        data.to_sql(t, c, if_exists="append", index=False, chunksize=20000)
        c.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    print(f"[{t}] loaded {len(df):,} rows in {time.time() - t0:.0f}s")

# extra datasets with no table: create the table from the CSV so you can browse it in the Data explorer
if os.path.exists(f"{DATA}/web_traffic.csv"):
    wt = pd.read_csv(f"{DATA}/web_traffic.csv"); wt.columns = [x.strip().lower() for x in wt.columns]
    with eng.begin() as c: wt.to_sql("web_traffic", c, if_exists="replace", index=False, chunksize=5000)
    print(f"[web_traffic] created from CSV, {len(wt):,} rows")

# ------------------------------------------------------------------ 3) ORIMS seed data
with eng.begin() as c:
    if c.execute(text("SELECT COUNT(*) FROM suppliers")).scalar() == 0:
        c.execute(text("""INSERT INTO suppliers(supplier_name,lead_time_days,email) VALUES
          ('Saigon Textiles',7,'a@example.com'),('Hanoi Garments',10,'b@example.com'),('Danang Apparel',5,'c@example.com')"""))
    c.execute(text("""INSERT IGNORE INTO product_stock(product_id,on_hand,reserved,reorder_point,reorder_qty,supplier_id)
        SELECT product_id, 10 + (product_id * 7) % 90, 0, 30, 100, 1 + (product_id % 3) FROM products"""))
    if c.execute(text("SELECT COUNT(*) FROM shipments")).scalar() == 0 and c.execute(text("SELECT COUNT(*) FROM orders")).scalar():
        c.execute(text("""INSERT INTO shipments(order_id,ship_date,delivery_date,shipping_fee,shipment_status)
            SELECT order_id, DATE_ADD(order_date, INTERVAL 1 DAY),
                   IF(order_status IN ('delivered','returned'), DATE_ADD(order_date, INTERVAL 4 DAY), NULL), 0,
                   IF(order_status IN ('delivered','returned'), 'delivered', 'shipped')
            FROM orders WHERE order_status IN ('shipped','delivered','returned')"""))
        print("[shipments] no shipments.csv: generated placeholder shipments from orders (ship = order date + 1 day, delivered = + 4 days)")
migrate_v2.main()                      # second pass: sku, categories, supplier mappings, contracts, return status
seed_synthetic.main()                  # demo names / phones / e-mails where the dataset has none
setup_security.main()                  # recreating the procedures removes their grants

print("\n=== Row counts ===")
with eng.connect() as c:
    for t in [TABLE_OF.get(n, n) for n in ORDER] + ["web_traffic", "product_stock", "suppliers", "supplier_products", "supplier_contracts", "categories", "users"]:
        try: print(f"  {t:22s}{c.execute(text(f'SELECT COUNT(*) FROM `{t}`')).scalar():>12,}")
        except Exception: pass
print("Done.")