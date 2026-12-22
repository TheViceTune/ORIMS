from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text, bindparam
from sqlalchemy.exc import DBAPIError
from ..db import get_conn, rows, one, page, scalar, audit
from ..security import allow

router = APIRouter(prefix="/purchase-orders", tags=["purchase orders"])
WH = allow("warehouse", "manager")

class POLine(BaseModel):
    product_id: int
    qty_ordered: int = Field(gt=0)
    unit_cost: Decimal = Field(ge=0)

class POIn(BaseModel):
    supplier_id: int
    expected_date: date | None = None
    items: list[POLine] = Field(min_length=1)

@router.get("")
def list_pos(status: str | None = None, supplier_id: int | None = None, limit: int = Query(25, le=200), offset: int = 0,
             conn=Depends(get_conn), _=Depends(WH)):
    w, p = ["1=1"], {}
    if status: w.append("po.status=:s"); p["s"] = status
    if supplier_id: w.append("po.supplier_id=:sp"); p["sp"] = supplier_id
    cols = """po.po_id, po.supplier_id, s.supplier_name, po.status, po.created_at, po.expected_date, po.received_at,
        (SELECT COALESCE(SUM(qty_ordered),0) FROM purchase_order_items WHERE po_id=po.po_id) AS units_ordered,
        (SELECT COALESCE(SUM(qty_received),0) FROM purchase_order_items WHERE po_id=po.po_id) AS units_received,
        (SELECT COALESCE(SUM(qty_ordered*unit_cost),0) FROM purchase_order_items WHERE po_id=po.po_id) AS total_amount"""
    return page(conn, cols, "purchase_orders po JOIN suppliers s ON s.supplier_id=po.supplier_id WHERE " + " AND ".join(w),
                p, "po.po_id DESC", limit, offset)

@router.post("", status_code=201)
def create_po(b: POIn, conn=Depends(get_conn), user=Depends(WH)):
    sup = one(conn, "SELECT is_active FROM suppliers WHERE supplier_id=:s", s=b.supplier_id)
    if not sup: raise HTTPException(404, "Supplier not found")
    if not sup["is_active"]: raise HTTPException(409, "Supplier is inactive")
    if not scalar(conn, """SELECT COUNT(*) FROM supplier_contracts WHERE supplier_id=:s AND status='active'
                           AND CURDATE() BETWEEN start_date AND end_date""", s=b.supplier_id):
        raise HTTPException(409, "Supplier has no active contract")
    po = conn.execute(text("INSERT INTO purchase_orders(supplier_id,expected_date,employee_id) VALUES(:s,:e,:u)"),
                      {"s": b.supplier_id, "e": b.expected_date, "u": user["user_id"]}).lastrowid
    seen = set()
    for l in b.items:
        if l.product_id in seen: raise HTTPException(422, f"Product {l.product_id} appears twice")
        seen.add(l.product_id)
        try:
            conn.execute(text("INSERT INTO purchase_order_items(po_id,product_id,qty_ordered,unit_cost) VALUES(:po,:p,:q,:c)"),
                         {"po": po, "p": l.product_id, "q": l.qty_ordered, "c": l.unit_cost})
        except DBAPIError:
            raise HTTPException(422, f"Product {l.product_id} does not exist")
    audit(conn, user, "CREATE_PO", "purchase_orders", po, new=b.model_dump(mode="json"))
    return {"po_id": po, "status": "draft"}

@router.get("/{po_id}")
def get_po(po_id: int, conn=Depends(get_conn), _=Depends(WH)):
    po = one(conn, """SELECT po.*, s.supplier_name FROM purchase_orders po
                      JOIN suppliers s ON s.supplier_id=po.supplier_id WHERE po.po_id=:i""", i=po_id)
    if not po: raise HTTPException(404, "PO not found")
    po["items"] = rows(conn, """SELECT i.*, p.product_name, p.sku, (i.qty_ordered-i.qty_received) AS remaining
        FROM purchase_order_items i JOIN products p ON p.product_id=i.product_id WHERE i.po_id=:i ORDER BY i.product_id""", i=po_id)
    return po

def _status(conn, po_id, to, frm):
    r = conn.execute(text("UPDATE purchase_orders SET status=:t WHERE po_id=:i AND status IN :f").bindparams(bindparam("f", expanding=True)), {"t": to, "i": po_id, "f": frm})
    if r.rowcount == 0: raise HTTPException(409, f"PO not found or not in {'/'.join(frm)} status")

@router.post("/{po_id}/place")
def place(po_id: int, conn=Depends(get_conn), user=Depends(WH)):
    _status(conn, po_id, "ordered", ["draft"]); audit(conn, user, "PLACE_PO", "purchase_orders", po_id)
    return {"status": "ordered"}

@router.post("/{po_id}/cancel")
def cancel(po_id: int, conn=Depends(get_conn), user=Depends(WH)):
    _status(conn, po_id, "cancelled", ["draft", "ordered"]); audit(conn, user, "CANCEL_PO", "purchase_orders", po_id)
    return {"status": "cancelled"}

class RecvLine(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)

class RecvIn(BaseModel):
    lines: list[RecvLine] = Field(min_length=1)

@router.post("/{po_id}/receive")
def receive_lines(po_id: int, b: RecvIn, conn=Depends(get_conn), user=Depends(WH)):
    """Partial or full receipt: one transaction updates PO lines, stock balance and the movement ledger."""
    po = one(conn, "SELECT status FROM purchase_orders WHERE po_id=:i FOR UPDATE", i=po_id)
    if not po: raise HTTPException(404, "PO not found")
    if po["status"] not in ("ordered", "partially_received"): raise HTTPException(409, f"PO is '{po['status']}', cannot receive")
    for l in sorted(b.lines, key=lambda l: l.product_id):      # always lock rows in the same order, so two receipts cannot deadlock
        it = one(conn, "SELECT qty_ordered, qty_received FROM purchase_order_items WHERE po_id=:i AND product_id=:p FOR UPDATE", i=po_id, p=l.product_id)
        if not it: raise HTTPException(404, f"Product {l.product_id} is not on this PO")
        if l.quantity > it["qty_ordered"] - it["qty_received"]:
            raise HTTPException(409, f"Product {l.product_id}: only {it['qty_ordered'] - it['qty_received']} remaining")
        conn.execute(text("UPDATE purchase_order_items SET qty_received = qty_received + :q WHERE po_id=:i AND product_id=:p"), {"q": l.quantity, "i": po_id, "p": l.product_id})
        conn.execute(text("UPDATE product_stock SET on_hand = on_hand + :q WHERE product_id=:p"), {"q": l.quantity, "p": l.product_id})
        conn.execute(text("""INSERT INTO inventory_movements(product_id,movement_type,qty_change,ref_type,ref_id,created_by)
            VALUES(:p,'receipt',:q,'po',:i,:u)"""), {"p": l.product_id, "q": l.quantity, "i": po_id, "u": user["user_id"]})
    remaining = scalar(conn, "SELECT SUM(qty_ordered-qty_received) FROM purchase_order_items WHERE po_id=:i", i=po_id)
    status = "received" if remaining == 0 else "partially_received"
    conn.execute(text("UPDATE purchase_orders SET status=:s, received_at=IF(:s='received', NOW(), received_at) WHERE po_id=:i"), {"s": status, "i": po_id})
    audit(conn, user, "RECEIVE_PO", "purchase_orders", po_id, new={"lines": [l.model_dump() for l in b.lines], "status": status})
    return {"status": status}

@router.post("/{po_id}/receive-all")
def receive_all(po_id: int, conn=Depends(get_conn), user=Depends(WH)):
    """Receives every remaining unit using the stored procedure sp_receive_po (only for status 'ordered')."""
    try:
        conn.execute(text("CALL sp_receive_po(:i,:u)"), {"i": po_id, "u": user["user_id"]})
    except DBAPIError as e:
        raise HTTPException(409, str(e.orig.args[1]) if e.orig and len(e.orig.args) > 1 else "Cannot receive PO")
    audit(conn, user, "RECEIVE_PO_ALL", "purchase_orders", po_id)
    return {"status": "received"}
