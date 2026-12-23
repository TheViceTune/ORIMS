"""Fills EMPTY contact fields with made-up demo data (the dataset has none). Existing values are never changed.
Run:  docker compose exec api python /scripts/seed_synthetic.py      (load_csv.py also calls this)
Phones start with 000 and e-mails use example.com, so none of them can reach a real person."""
import os
from sqlalchemy import create_engine, text

# names are picked from the ID, so every run and every teammate gets the same data
NAME = """CONCAT_WS(' ',
    ELT(1 + customer_id % 10, 'Nguyen','Tran','Le','Pham','Hoang','Vu','Vo','Dang','Bui','Do'),
    ELT(1 + (customer_id DIV 10) % 5, 'Van','Thi','Minh','Ngoc','Duc'),
    ELT(1 + (customer_id DIV 50) % 12, 'An','Binh','Chi','Dung','Giang','Ha','Khanh','Linh','Nam','Phuong','Quan','Trang'))"""

FILL = [("customers", "full_name", NAME),
        ("customers", "phone", "CONCAT('000', LPAD(customer_id, 7, '0'))"),
        ("customers", "email", "CONCAT('customer', customer_id, '@example.com')"),
        ("suppliers", "phone", "CONCAT('000', LPAD(supplier_id, 7, '0'))"),
        ("suppliers", "address", "CONCAT(supplier_id, ' Sample Street, Vietnam')")]

MORE = ["Mekong Fabrics", "Red River Apparel", "Hue Silk House", "Da Lat Knitwear", "Can Tho Cotton", "Bien Hoa Footwear",
        "Hai Phong Outfitters", "Nha Trang Sportswear", "Binh Duong Stitching", "Long An Accessories", "Vinh Denim", "Quy Nhon Textiles"]

def add_suppliers(c):
    """Once, when the 3 starter suppliers are there: add 12 and share their products among all 15."""
    names = [r[0] for r in c.execute(text("SELECT supplier_name FROM suppliers"))]
    starters = c.execute(text("SELECT COUNT(*) FROM suppliers WHERE email IN ('a@example.com','b@example.com','c@example.com')")).scalar()
    if starters != 3 or set(names) & set(MORE):
        return
    base = c.execute(text("SELECT MAX(supplier_id) FROM suppliers")).scalar()
    for i, name in enumerate(MORE, 1):
        sid = base + i
        c.execute(text("INSERT INTO suppliers(supplier_id,supplier_name,email,lead_time_days) VALUES(:i,:n,:e,:d)"),
                  {"i": sid, "n": name, "e": f"supplier{sid}@example.com", "d": 4 + i % 10})
        c.execute(text("""INSERT INTO supplier_contracts(supplier_id,start_date,end_date,payment_terms,status)
            VALUES(:i, '2026-01-01', DATE_ADD(CURDATE(), INTERVAL :days DAY), 'Net 30', 'active')"""),
                  {"i": sid, "days": 20 + i * 30})
        # products with remainder 3..14 move to a new supplier; 0..2 stay where they are
        p = {"i": sid, "r": i + 2}
        c.execute(text("""UPDATE supplier_products SET supplier_id=:i, supplier_sku=CONCAT('SUP', :i, '-', product_id)
            WHERE product_id % 15 = :r AND supplier_sku = CONCAT('SUP', supplier_id, '-', product_id)"""), p)
        c.execute(text("UPDATE product_stock SET supplier_id=:i WHERE product_id % 15 = :r"), p)
    print(f"[suppliers] added {len(MORE)} demo suppliers")

def main():
    with create_engine(os.environ["DATABASE_URL"]).begin() as c:
        add_suppliers(c)
        for table, col, value in FILL:
            n = c.execute(text(f"UPDATE {table} SET {col} = {value} WHERE {col} IS NULL OR {col} = ''")).rowcount
            print(f"[{table}.{col}] filled {n:,} empty rows")

if __name__ == "__main__":
    main()
