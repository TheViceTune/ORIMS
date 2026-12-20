from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from ..db import get_conn, rows, one, page, audit
from ..security import current_user, allow

router = APIRouter(tags=["customers"])
SALES = allow("sales", "manager")

@router.get("/customers")
def list_customers(q: str | None = None, limit: int = Query(25, le=200), offset: int = 0,
                   conn=Depends(get_conn), _=Depends(current_user)):
    w, p = ["1=1"], {}
    if q:
        w.append("(CAST(customer_id AS CHAR)=:qid OR full_name LIKE :q OR email LIKE :q OR phone LIKE :q)"); p.update(q=f"%{q}%", qid=q)
    return page(conn, "c.*", "customers c WHERE " + " AND ".join(w), p, "c.customer_id DESC", limit, offset)

@router.get("/customers/{cid}")
def get_customer(cid: int, conn=Depends(get_conn), _=Depends(current_user)):
    c = one(conn, "SELECT * FROM customers WHERE customer_id=:i", i=cid)
    if not c: raise HTTPException(404, "Customer not found")
    c["orders"] = rows(conn, """SELECT o.order_id, o.order_date, o.order_status,
        (SELECT COALESCE(SUM(quantity*unit_price),0) FROM order_items WHERE order_id=o.order_id) AS total
        FROM orders o WHERE o.customer_id=:i ORDER BY o.order_id DESC LIMIT 50""", i=cid)
    return c

class CustIn(BaseModel):
    full_name: str
    phone: str | None = None
    email: str | None = None
    zip: int
    gender: str | None = None
    age_group: str | None = None
    acquisition_channel: str | None = None

@router.post("/customers", status_code=201)
def create_customer(b: CustIn, conn=Depends(get_conn), user=Depends(SALES)):
    try:
        r = conn.execute(text("""INSERT INTO customers(full_name,phone,email,zip,signup_date,gender,age_group,acquisition_channel)
            VALUES(:full_name,:phone,:email,:zip,CURDATE(),:gender,:age_group,:acquisition_channel)"""), b.model_dump())
    except DBAPIError:
        raise HTTPException(422, "ZIP code does not exist in geography")
    audit(conn, user, "CREATE_CUSTOMER", "customers", r.lastrowid, new=b.model_dump())
    return {"customer_id": r.lastrowid}

@router.patch("/customers/{cid}/active")
def set_active(cid: int, active: int, conn=Depends(get_conn), user=Depends(SALES)):
    conn.execute(text("UPDATE customers SET is_active=:a WHERE customer_id=:i"), {"a": 1 if active else 0, "i": cid})
    audit(conn, user, "SET_ACTIVE", "customers", cid, new={"is_active": active})
    return {"ok": True}

@router.get("/geography")
def geography(q: str | None = None, conn=Depends(get_conn), _=Depends(current_user)):
    return rows(conn, "SELECT * FROM geography WHERE (:q IS NULL OR CAST(zip AS CHAR) LIKE :l OR city LIKE :l) ORDER BY zip LIMIT 50",
                q=q, l=f"%{q}%" if q else None)
