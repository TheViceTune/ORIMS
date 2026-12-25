"""Upgrades the schema to match the design document (idempotent: safe to run many times, on new or existing DBs).
   docker compose exec api python /scripts/migrate_v2.py"""
import os
from sqlalchemy import create_engine, text

def main():
    eng = create_engine(os.environ["DATABASE_URL"])
    with eng.begin() as c:
        def one(sql, **p): return c.execute(text(sql), p).scalar()
        def has_col(t, col):
            return one("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=:t AND column_name=:c", t=t, c=col) > 0
        def add(t, col, ddl):
            if not has_col(t, col): c.exec_driver_sql(f"ALTER TABLE {t} ADD COLUMN {col} {ddl}")

        # ---- users / roles
        add("users", "is_active", "TINYINT NOT NULL DEFAULT 1")
        c.exec_driver_sql("ALTER TABLE users MODIFY role ENUM('admin','manager','warehouse','sales','staff') NOT NULL DEFAULT 'sales'")
        # passwords: the bcrypt hash is stored encrypted with MySQL AES_ENCRYPT (existing rows are converted once)
        if one("SELECT data_type FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='users' AND column_name='password_hash'") == "varchar":
            c.exec_driver_sql("ALTER TABLE users MODIFY password_hash VARBINARY(255) NOT NULL")
        c.execute(text("UPDATE users SET password_hash = AES_ENCRYPT(password_hash, :k) WHERE LEFT(password_hash, 2) = '$2'"),
                  {"k": os.environ.get("DB_ENCRYPTION_KEY", "dev-encryption-key")})
        # ---- products
        add("products", "is_active", "TINYINT NOT NULL DEFAULT 1")
        add("products", "version", "INT NOT NULL DEFAULT 1")      # optimistic locking
        add("products", "sku", "VARCHAR(40) NULL")
        if one("SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='products' AND index_name='uq_products_sku'") == 0:
            c.exec_driver_sql("ALTER TABLE products ADD UNIQUE INDEX uq_products_sku (sku)")
        c.exec_driver_sql("UPDATE products SET sku = CONCAT('SKU-', LPAD(product_id, 6, '0')) WHERE sku IS NULL")
        # ---- customers
        for col, ddl in [("full_name", "VARCHAR(120) NULL"), ("phone", "VARCHAR(30) NULL"),
                         ("email", "VARCHAR(120) NULL"), ("is_active", "TINYINT NOT NULL DEFAULT 1"),
                         ("version", "INT NOT NULL DEFAULT 1")]:
            add("customers", col, ddl)
        # ---- orders / payments / shipments / returns
        add("orders", "employee_id", "INT NULL")
        add("payments", "payment_status", "VARCHAR(20) NOT NULL DEFAULT 'paid'")
        add("payments", "paid_at", "DATETIME NULL")
        add("shipments", "carrier", "VARCHAR(50) NULL")
        add("shipments", "tracking_number", "VARCHAR(60) NULL")
        add("shipments", "shipment_status", "VARCHAR(20) NULL")
        add("returns", "return_status", "VARCHAR(20) NULL")
        add("returns", "disposition", "VARCHAR(20) NULL")
        add("returns", "employee_id", "INT NULL")
        add("promotions", "is_active", "TINYINT NOT NULL DEFAULT 1")
        # returns imported from the dataset have no status: they are finished history (the app always sets one)
        c.exec_driver_sql("UPDATE returns SET return_status='refunded' WHERE return_status IS NULL OR return_status=''")
        # ---- suppliers / purchasing
        add("suppliers", "phone", "VARCHAR(30) NULL")
        add("suppliers", "address", "VARCHAR(200) NULL")
        add("suppliers", "is_active", "TINYINT NOT NULL DEFAULT 1")
        add("suppliers", "version", "INT NOT NULL DEFAULT 1")      # optimistic locking
        add("purchase_orders", "employee_id", "INT NULL")
        c.exec_driver_sql("ALTER TABLE purchase_orders MODIFY status ENUM('draft','ordered','partially_received','received','cancelled') NOT NULL DEFAULT 'draft'")

        # ---- new tables
        c.exec_driver_sql("""CREATE TABLE IF NOT EXISTS categories (
            category_id INT PRIMARY KEY AUTO_INCREMENT, name VARCHAR(50) NOT NULL UNIQUE, description VARCHAR(200) NULL) ENGINE=InnoDB""")
        c.exec_driver_sql("""CREATE TABLE IF NOT EXISTS supplier_contracts (
            contract_id INT PRIMARY KEY AUTO_INCREMENT, supplier_id INT NOT NULL, start_date DATE NOT NULL, end_date DATE NOT NULL,
            payment_terms VARCHAR(60), status VARCHAR(20) NOT NULL DEFAULT 'active',
            CONSTRAINT ck_contract_dates CHECK (end_date >= start_date),
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)) ENGINE=InnoDB""")
        c.exec_driver_sql("""CREATE TABLE IF NOT EXISTS supplier_products (
            supplier_id INT NOT NULL, product_id INT NOT NULL, supplier_sku VARCHAR(60), unit_cost DECIMAL(12,2) NOT NULL,
            lead_time_days INT NOT NULL DEFAULT 7, minimum_order_qty INT NOT NULL DEFAULT 1, is_preferred TINYINT NOT NULL DEFAULT 0,
            PRIMARY KEY (supplier_id, product_id),
            CONSTRAINT ck_sp_cost CHECK (unit_cost >= 0 AND minimum_order_qty > 0),
            FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
            FOREIGN KEY (product_id) REFERENCES products(product_id)) ENGINE=InnoDB""")
        c.exec_driver_sql("""CREATE TABLE IF NOT EXISTS order_status_history (
            history_id BIGINT PRIMARY KEY AUTO_INCREMENT, order_id INT NOT NULL, status VARCHAR(20) NOT NULL,
            changed_by INT NULL, changed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP, INDEX idx_hist_order (order_id)) ENGINE=InnoDB""")
        c.exec_driver_sql("""CREATE TABLE IF NOT EXISTS inventory_snapshots (
            snapshot_date DATE NOT NULL, product_id INT NOT NULL, stock_on_hand INT, units_received INT, units_sold INT,
            stockout_days INT, days_of_supply DECIMAL(10,2), fill_rate DECIMAL(8,4), stockout_flag TINYINT, overstock_flag TINYINT,
            reorder_flag TINYINT, sell_through_rate DECIMAL(8,4), PRIMARY KEY (snapshot_date, product_id)) ENGINE=InnoDB""")

        # ---- text-ID counters (returns / promotions use VARCHAR keys like RET-051504, PROMO-0050)
        c.exec_driver_sql("CREATE TABLE IF NOT EXISTS id_sequences (name VARCHAR(30) PRIMARY KEY, seq_value BIGINT NOT NULL DEFAULT 0) ENGINE=InnoDB")
        c.exec_driver_sql("""INSERT INTO id_sequences(name,seq_value)
            SELECT 'returns', COALESCE(MAX(CAST(SUBSTRING(return_id, 5) AS UNSIGNED)), 0) FROM returns
            ON DUPLICATE KEY UPDATE seq_value = GREATEST(seq_value, VALUES(seq_value))""")
        c.exec_driver_sql("""INSERT INTO id_sequences(name,seq_value)
            SELECT 'promotions', COALESCE(MAX(CAST(SUBSTRING(promo_id, 7) AS UNSIGNED)), 0) FROM promotions
            ON DUPLICATE KEY UPDATE seq_value = GREATEST(seq_value, VALUES(seq_value))""")

        # ---- seeds that depend on existing data (no-ops when tables are still empty)
        c.exec_driver_sql("INSERT IGNORE INTO categories(name) SELECT DISTINCT category FROM products WHERE category IS NOT NULL")
        c.exec_driver_sql("""INSERT IGNORE INTO supplier_products(supplier_id,product_id,supplier_sku,unit_cost,lead_time_days,minimum_order_qty,is_preferred)
            SELECT s.supplier_id, s.product_id, CONCAT('SUP', s.supplier_id, '-', s.product_id), p.cogs, 7, 10, 1
            FROM product_stock s JOIN products p ON p.product_id = s.product_id WHERE s.supplier_id IS NOT NULL""")
        if one("SELECT COUNT(*) FROM supplier_contracts") == 0:
            c.exec_driver_sql("""INSERT INTO supplier_contracts(supplier_id,start_date,end_date,payment_terms,status)
                SELECT supplier_id, '2026-01-01', DATE_ADD(CURDATE(), INTERVAL IF(supplier_id=1, 25, 365) DAY), 'Net 30', 'active' FROM suppliers""")
    print("schema upgrade (v2) done")

if __name__ == "__main__":
    main()
