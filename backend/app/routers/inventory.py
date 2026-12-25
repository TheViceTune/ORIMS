from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from ..db import get_conn, rows, one, page, audit, plain_id
from ..security import current_user, allow

router = APIRouter(prefix="/inventory", tags=["inventory"])
WH = allow("warehouse", "manager")

@router.get("")
def stock(q: str | None = None, category: str | None = None, status: str | None = None,
          limit: int = Query(25, le=200), offset: int = 0, conn=Depends(get_conn), _=Depends(current_user)):
    """Stock by SKU. status: out | reorder | ok"""
    w, p = ["p.is_active=1"], {}
    if q: w.append("(p.product_name LIKE :q OR p.sku LIKE :q OR CAST(p.product_id AS CHAR)=:qid)"); p.update(q=f"%{q}%", qid=plain_id(q, "P"))
    if category: w.append("p.category=:c"); p["c"] = category
    avail = "(s.on_hand - s.reserved)"
    if status == "out": w.append(f"{avail} <= 0")
    elif status == "reorder": w.append(f"{avail} > 0 AND {avail} <= s.reorder_point")
    elif status == "ok": w.append(f"{avail} > s.reorder_point")
    cols = f"""p.product_id, p.sku, p.product_name, p.category, p.size, p.color, s.on_hand, s.reserved, {avail} AS available,
        s.reorder_point, s.reorder_qty, s.supplier_id,
        CASE WHEN {avail} <= 0 THEN 'out' WHEN {avail} <= s.reorder_point THEN 'reorder' ELSE 'ok' END AS stock_status"""
    return page(conn, cols, "product_stock s JOIN products p ON p.product_id=s.product_id WHERE " + " AND ".join(w), p, "p.product_id", limit, offset)

@router.get("/low-stock")
def low_stock(conn=Depends(get_conn), _=Depends(current_user)):
    return rows(conn, "SELECT * FROM v_low_stock ORDER BY available LIMIT 500")

@router.get("/movements")
def movements(product_id: int | None = None, movement_type: str | None = None, limit: int = Query(25, le=200), offset: int = 0,
              conn=Depends(get_conn), _=Depends(WH)):
    w, p = ["1=1"], {}
    if product_id: w.append("m.product_id=:p"); p["p"] = product_id
    if movement_type: w.append("m.movement_type=:t"); p["t"] = movement_type
    return page(conn, "m.*, pr.product_name", "inventory_movements m JOIN products pr ON pr.product_id=m.product_id WHERE " + " AND ".join(w),
                p, "m.movement_id DESC", limit, offset)

class Adjust(BaseModel):
    product_id: int
    qty_change: int
    reason: str

@router.post("/adjustments", status_code=201)
def adjust(b: Adjust, conn=Depends(get_conn), user=Depends(WH)):
    if b.qty_change == 0: raise HTTPException(422, "qty_change cannot be 0")
    row = one(conn, "SELECT on_hand, reserved FROM product_stock WHERE product_id=:p FOR UPDATE", p=b.product_id)
    if not row: raise HTTPException(404, "Product not found")
    if row["on_hand"] + b.qty_change < row["reserved"]:
        raise HTTPException(409, "Adjustment would drop stock below the reserved quantity")
    conn.execute(text("UPDATE product_stock SET on_hand = on_hand + :d WHERE product_id=:p"), {"d": b.qty_change, "p": b.product_id})
    conn.execute(text("""INSERT INTO inventory_movements(product_id,movement_type,qty_change,ref_type,created_by)
        VALUES(:p,'adjustment',:d,'manual',:u)"""), {"p": b.product_id, "d": b.qty_change, "u": user["user_id"]})
    audit(conn, user, "ADJUST_STOCK", "product_stock", b.product_id, new={"qty_change": b.qty_change, "reason": b.reason})
    return {"ok": True}

class Reorder(BaseModel):
    reorder_point: int = Field(ge=0)
    reorder_qty: int = Field(gt=0)

@router.patch("/{product_id}/reorder")
def set_reorder(product_id: int, b: Reorder, conn=Depends(get_conn), user=Depends(WH)):
    r = conn.execute(text("UPDATE product_stock SET reorder_point=:a, reorder_qty=:b WHERE product_id=:p"),
                     {"a": b.reorder_point, "b": b.reorder_qty, "p": product_id})
    if r.rowcount == 0: raise HTTPException(404, "Product not found")
    audit(conn, user, "SET_REORDER", "product_stock", product_id, new=b.model_dump())
    return {"ok": True}
