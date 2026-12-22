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

def main():
    with create_engine(os.environ["DATABASE_URL"]).begin() as c:
        for table, col, value in FILL:
            n = c.execute(text(f"UPDATE {table} SET {col} = {value} WHERE {col} IS NULL OR {col} = ''")).rowcount
            print(f"[{table}.{col}] filled {n:,} empty rows")

if __name__ == "__main__":
    main()
