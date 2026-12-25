"""Suppliers, contracts, supplier-product mapping and CSV imports."""
import csv, io
from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from ..db import get_conn, rows, one, audit
from ..security import allow

router = APIRouter(tags=["suppliers"])
VIEW = allow("manager", "warehouse")
MGR = allow("manager")

@router.get("/suppliers")
def list_suppliers(q: str | None = None, active: int | None = None, conn=Depends(get_conn), _=Depends(VIEW)):
    w, p = ["1=1"], {}
    if q: w.append("(s.supplier_name LIKE :q OR s.email LIKE :q)"); p["q"] = f"%{q}%"
    if active is not None: w.append("s.is_active=:a"); p["a"] = active
    return rows(conn, f"""SELECT s.*,
        (SELECT COUNT(*) FROM supplier_products sp WHERE sp.supplier_id=s.supplier_id) AS product_count,
        (SELECT MAX(end_date) FROM supplier_contracts c WHERE c.supplier_id=s.supplier_id AND c.status='active') AS contract_until
        FROM suppliers s WHERE {' AND '.join(w)} ORDER BY s.supplier_id""", **p)

class SupIn(BaseModel):
    supplier_name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    lead_time_days: int = Field(7, ge=0)

    @field_validator("lead_time_days", mode="before")
    @classmethod
    def blank_means_default(cls, v):              # the form sends null when left blank
        return 7 if v is None else v

@router.post("/suppliers", status_code=201)
def create_supplier(b: SupIn, conn=Depends(get_conn), user=Depends(MGR)):
    r = conn.execute(text("""INSERT INTO suppliers(supplier_name,phone,email,address,lead_time_days)
        VALUES(:supplier_name,:phone,:email,:address,:lead_time_days)"""), b.model_dump())
    audit(conn, user, "CREATE_SUPPLIER", "suppliers", r.lastrowid, new=b.model_dump())
    return {"supplier_id": r.lastrowid}

class SupPatch(BaseModel):
    supplier_name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    lead_time_days: int | None = Field(None, ge=0)
    is_active: int | None = Field(None, ge=0, le=1)
    version: int | None = None            # the version the editor loaded; if it is stale the update is refused

@router.put("/suppliers/{sid}")
@router.patch("/suppliers/{sid}")
def update_supplier(sid: int, b: SupPatch, conn=Depends(get_conn), user=Depends(MGR)):
    f = b.model_dump(exclude_unset=True)
    ver = f.pop("version", None)
    if not f: raise HTTPException(422, "Nothing to update")
    for k in ("supplier_name", "lead_time_days", "is_active"):
        if k in f and (f[k] is None or not str(f[k]).strip()): raise HTTPException(422, f"{k} cannot be empty")
    if not one(conn, "SELECT 1 AS x FROM suppliers WHERE supplier_id=:i", i=sid): raise HTTPException(404, "Supplier not found")
    r = conn.execute(text(f"UPDATE suppliers SET {', '.join(f'{k}=:{k}' for k in f)}, version = version + 1 WHERE supplier_id=:_id AND (:ver IS NULL OR version=:ver)"),
                     {**f, "_id": sid, "ver": ver})
    if r.rowcount == 0:
        raise HTTPException(409, "This supplier was changed by someone else. Close the form, reload, and try again.")
    audit(conn, user, "UPDATE_SUPPLIER", "suppliers", sid, new=f)
    return {"ok": True}

# ---- contracts
@router.get("/suppliers/{sid}/contracts")
def list_contracts(sid: int, conn=Depends(get_conn), _=Depends(VIEW)):
    return rows(conn, """SELECT *, DATEDIFF(end_date, CURDATE()) AS days_left FROM supplier_contracts
                         WHERE supplier_id=:s ORDER BY end_date DESC""", s=sid)

class ContractIn(BaseModel):
    start_date: date
    end_date: date
    payment_terms: str | None = None
    status: Literal["active", "expired", "terminated", "draft"] = "active"

@router.post("/suppliers/{sid}/contracts", status_code=201)
def create_contract(sid: int, b: ContractIn, conn=Depends(get_conn), user=Depends(MGR)):
    if b.end_date < b.start_date: raise HTTPException(422, "end_date must be on or after start_date")
    try:
        r = conn.execute(text("""INSERT INTO supplier_contracts(supplier_id,start_date,end_date,payment_terms,status)
            VALUES(:s,:a,:b,:t,:st)"""), {"s": sid, "a": b.start_date, "b": b.end_date, "t": b.payment_terms, "st": b.status})
    except DBAPIError:
        raise HTTPException(404, "Supplier not found")
    audit(conn, user, "CREATE_CONTRACT", "supplier_contracts", r.lastrowid, new=b.model_dump(mode="json"))
    return {"contract_id": r.lastrowid}

@router.patch("/supplier-contracts/{cid}/status")
def contract_status(cid: int, status: Literal["active", "expired", "terminated", "draft"], conn=Depends(get_conn), user=Depends(MGR)):
    r = conn.execute(text("UPDATE supplier_contracts SET status=:s WHERE contract_id=:i"), {"s": status, "i": cid})
    if r.rowcount == 0: raise HTTPException(404, "Contract not found")
    audit(conn, user, "CONTRACT_STATUS", "supplier_contracts", cid, new={"status": status})
    return {"ok": True}

@router.get("/supplier-contracts/expiring")
def expiring(days: int = 60, conn=Depends(get_conn), _=Depends(VIEW)):
    return rows(conn, """SELECT c.*, s.supplier_name, DATEDIFF(c.end_date, CURDATE()) AS days_left
        FROM supplier_contracts c JOIN suppliers s ON s.supplier_id=c.supplier_id
        WHERE c.status='active' AND c.end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL :d DAY)
        ORDER BY c.end_date""", d=days)

# ---- supplier <-> product mapping
@router.get("/suppliers/{sid}/products")
def supplier_products(sid: int, conn=Depends(get_conn), _=Depends(VIEW)):
    return rows(conn, """SELECT sp.*, p.product_name, p.sku FROM supplier_products sp
        JOIN products p ON p.product_id=sp.product_id WHERE sp.supplier_id=:s ORDER BY sp.product_id LIMIT 500""", s=sid)

class MapIn(BaseModel):
    product_id: int
    supplier_sku: str | None = None
    unit_cost: Decimal = Field(ge=0)
    lead_time_days: int = Field(7, ge=0)
    minimum_order_qty: int = Field(1, gt=0)
    is_preferred: int = Field(0, ge=0, le=1)

    @field_validator("lead_time_days", "minimum_order_qty", mode="before")
    @classmethod
    def blank_means_default(cls, v, info):        # the form sends null when left blank
        return cls.model_fields[info.field_name].default if v is None else v

@router.post("/suppliers/{sid}/products", status_code=201)
def map_product(sid: int, b: MapIn, conn=Depends(get_conn), user=Depends(MGR)):
    try:
        conn.execute(text("""INSERT INTO supplier_products(supplier_id,product_id,supplier_sku,unit_cost,lead_time_days,minimum_order_qty,is_preferred)
            VALUES(:s,:product_id,:supplier_sku,:unit_cost,:lead_time_days,:minimum_order_qty,:is_preferred)
            ON DUPLICATE KEY UPDATE supplier_sku=VALUES(supplier_sku), unit_cost=VALUES(unit_cost), lead_time_days=VALUES(lead_time_days),
                                    minimum_order_qty=VALUES(minimum_order_qty), is_preferred=VALUES(is_preferred)"""), {"s": sid, **b.model_dump()})
    except DBAPIError:
        raise HTTPException(422, "Supplier or product does not exist")
    audit(conn, user, "MAP_SUPPLIER_PRODUCT", "supplier_products", f"{sid}-{b.product_id}", new=b.model_dump(mode="json"))
    return {"ok": True}

@router.delete("/suppliers/{sid}/products/{pid}")
def unmap_product(sid: int, pid: int, conn=Depends(get_conn), user=Depends(MGR)):
    conn.execute(text("DELETE FROM supplier_products WHERE supplier_id=:s AND product_id=:p"), {"s": sid, "p": pid})
    audit(conn, user, "UNMAP_SUPPLIER_PRODUCT", "supplier_products", f"{sid}-{pid}")
    return {"ok": True}

# ---- CSV import (design doc section 8): validated, parameterised, insert_only or upsert, per-row error report
IMPORTS = {   # kind: (table, {csv header: column}, key columns)
    "suppliers": ("suppliers", {"supplier_id": "supplier_id", "name": "supplier_name", "phone": "phone", "email": "email",
                                "address": "address", "is_active": "is_active"}, ["supplier_id"]),
    "supplier_contracts": ("supplier_contracts", {c: c for c in ["contract_id", "supplier_id", "start_date", "end_date", "payment_terms", "status"]}, ["contract_id"]),
    "supplier_products": ("supplier_products", {c: c for c in ["supplier_id", "product_id", "supplier_sku", "unit_cost", "lead_time_days",
                                                               "minimum_order_qty", "is_preferred"]}, ["supplier_id", "product_id"]),
}

@router.post("/imports/{kind}")
async def import_csv(kind: str, mode: Literal["insert_only", "upsert"] = "insert_only", file: UploadFile = File(...),
                     conn=Depends(get_conn), user=Depends(MGR)):
    if kind not in IMPORTS: raise HTTPException(404, f"kind must be one of {list(IMPORTS)}")
    table, cmap, keys = IMPORTS[kind]
    reader = csv.DictReader(io.StringIO((await file.read()).decode("utf-8-sig")))
    missing = [h for h in cmap if h not in (reader.fieldnames or []) and cmap[h] in keys]
    if missing: raise HTTPException(422, f"CSV is missing required header(s): {missing}")
    cols = [cmap[h] for h in cmap if h in reader.fieldnames]
    ins = f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join(':' + c for c in cols)})"
    if mode == "upsert":
        upd = [c for c in cols if c not in keys]
        if upd: ins += " ON DUPLICATE KEY UPDATE " + ", ".join(f"{c}=VALUES({c})" for c in upd)
    inserted = updated = unchanged = 0
    errors = []
    for n, row in enumerate(reader, start=2):                 # row 1 is the header
        vals = {cmap[h]: (row.get(h) or None) for h in cmap if h in reader.fieldnames}
        if kind == "supplier_contracts" and vals.get("start_date") and vals.get("end_date") and vals["end_date"] < vals["start_date"]:
            errors.append(f"row {n}: end_date before start_date"); continue
        sp = conn.begin_nested()
        try:
            rc = conn.execute(text(ins), vals).rowcount
            sp.commit()
            if rc == 1: inserted += 1
            elif rc == 2: updated += 1
            else: unchanged += 1
        except Exception as e:
            sp.rollback()
            errors.append(f"row {n}: {str(getattr(e, 'orig', e))[:120]}")
    audit(conn, user, "IMPORT_CSV", table, kind, new={"mode": mode, "inserted": inserted, "updated": updated, "rejected": len(errors)})
    return {"kind": kind, "mode": mode, "inserted": inserted, "updated": updated, "unchanged": unchanged,
            "rejected": len(errors), "errors": errors[:25]}
