from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from ..db import get_conn, rows, one, page, audit, plain_id
from ..security import current_user, allow

router = APIRouter(tags=["customers"])
SALES = allow("sales", "manager")

@router.get("/customers")
def list_customers(q: str | None = None, active: int | None = None, limit: int = Query(25, le=200), offset: int = 0,
                   conn=Depends(get_conn), _=Depends(current_user)):
    w, p = ["1=1"], {}
    if q:
        w.append("(CAST(customer_id AS CHAR)=:qid OR full_name LIKE :q OR email LIKE :q OR phone LIKE :q)"); p.update(q=f"%{q}%", qid=plain_id(q, "C"))
    if active is not None: w.append("is_active=:a"); p["a"] = active
    cols = """c.*,
        (SELECT COUNT(*) FROM orders o WHERE o.customer_id=c.customer_id AND o.order_status<>'cancelled') AS total_orders,
        (SELECT COALESCE(SUM(oi.quantity*oi.unit_price),0) FROM orders o JOIN order_items oi ON oi.order_id=o.order_id
          WHERE o.customer_id=c.customer_id AND o.order_status<>'cancelled') AS total_spent,
        (SELECT MAX(o.order_date) FROM orders o WHERE o.customer_id=c.customer_id AND o.order_status<>'cancelled') AS last_purchase"""
    return page(conn, cols, "customers c WHERE " + " AND ".join(w), p, "c.customer_id DESC", limit, offset)

@router.get("/customers/{cid}")
def get_customer(cid: int, conn=Depends(get_conn), _=Depends(current_user)):
    c = one(conn, "SELECT * FROM customers WHERE customer_id=:i", i=cid)
    if not c: raise HTTPException(404, "Customer not found")
    c["orders"] = rows(conn, """SELECT o.order_id, o.order_date, o.order_status,
        (SELECT COALESCE(SUM(quantity*unit_price),0) FROM order_items WHERE order_id=o.order_id) AS total
        FROM orders o WHERE o.customer_id=:i ORDER BY o.order_id DESC LIMIT 50""", i=cid)
    c["total_orders"] = one(conn, "SELECT COUNT(*) AS n FROM orders WHERE customer_id=:i AND order_status<>'cancelled'", i=cid)["n"]
    return c

class CustIn(BaseModel):
    full_name: str
    phone: str | None = None
    email: str | None = None
    zip: int
    gender: str | None = None
    age_group: str | None = None
    acquisition_channel: str | None = None

    @field_validator("full_name")
    @classmethod
    def not_blank(cls, v):
        if not v.strip(): raise ValueError("name cannot be blank")
        return v.strip()

@router.post("/customers", status_code=201)
def create_customer(b: CustIn, conn=Depends(get_conn), user=Depends(SALES)):
    try:
        r = conn.execute(text("""INSERT INTO customers(full_name,phone,email,zip,signup_date,gender,age_group,acquisition_channel)
            VALUES(:full_name,:phone,:email,:zip,CURDATE(),:gender,:age_group,:acquisition_channel)"""), b.model_dump())
    except DBAPIError:
        raise HTTPException(422, "ZIP code does not exist in geography")
    audit(conn, user, "CREATE_CUSTOMER", "customers", r.lastrowid, new=b.model_dump())
    return {"customer_id": r.lastrowid}

class CustPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1)
    phone: str | None = None
    email: str | None = None
    zip: int | None = None
    gender: str | None = None
    age_group: str | None = None
    acquisition_channel: str | None = None
    is_active: int | None = Field(None, ge=0, le=1)
    version: int | None = None            # the version the editor loaded; if it is stale the update is refused

@router.put("/customers/{cid}")
@router.patch("/customers/{cid}")
def update_customer(cid: int, b: CustPatch, conn=Depends(get_conn), user=Depends(SALES)):
    f = b.model_dump(exclude_unset=True)
    ver = f.pop("version", None)
    if not f: raise HTTPException(422, "Nothing to update")
    for k in ("zip", "full_name", "is_active"):
        if k in f and (f[k] is None or not str(f[k]).strip()): raise HTTPException(422, f"{k} cannot be empty")
    old = one(conn, "SELECT * FROM customers WHERE customer_id=:i", i=cid)
    if not old: raise HTTPException(404, "Customer not found")
    sets = ", ".join([f"{k}=:{k}" for k in f] + ["version = version + 1"])      # keys come from the Pydantic model
    try:
        r = conn.execute(text(f"UPDATE customers SET {sets} WHERE customer_id=:_id AND (:ver IS NULL OR version=:ver)"),
                         {**f, "_id": cid, "ver": ver})
    except DBAPIError:
        raise HTTPException(422, "ZIP code does not exist in geography")
    if r.rowcount == 0:
        raise HTTPException(409, "This customer was changed by someone else. Close the form, reload, and try again.")
    audit(conn, user, "UPDATE_CUSTOMER", "customers", cid, old={k: old[k] for k in f}, new=f)
    return {"ok": True}

@router.patch("/customers/{cid}/active")
def set_active(cid: int, active: int, conn=Depends(get_conn), user=Depends(SALES)):
    if not one(conn, "SELECT 1 AS x FROM customers WHERE customer_id=:i", i=cid): raise HTTPException(404, "Customer not found")
    conn.execute(text("UPDATE customers SET is_active=:a WHERE customer_id=:i"), {"a": 1 if active else 0, "i": cid})
    audit(conn, user, "SET_ACTIVE", "customers", cid, new={"is_active": active})
    return {"ok": True}

@router.get("/geography")
def geography(q: str | None = None, conn=Depends(get_conn), _=Depends(current_user)):
    return rows(conn, "SELECT * FROM geography WHERE (:q IS NULL OR CAST(zip AS CHAR) LIKE :l OR city LIKE :l) ORDER BY zip LIMIT 50",
                q=q, l=f"%{q}%" if q else None)
