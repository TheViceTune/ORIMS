"""Payments, shipments and returns screens."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from ..db import get_conn, one, page, scalar, audit
from ..security import current_user, allow
from .orders import transition, _hist, TRANSITIONS

payments_router = APIRouter(prefix="/payments", tags=["payments"])
shipments_router = APIRouter(prefix="/shipments", tags=["shipments"])
returns_router = APIRouter(prefix="/returns", tags=["returns"])

@payments_router.get("")
def list_payments(status: str | None = None, method: str | None = None, order_id: int | None = None,
                  limit: int = Query(25, le=200), offset: int = 0,
                  conn=Depends(get_conn), _=Depends(allow("sales", "manager"))):
    w, p = ["1=1"], {}
    if status: w.append("p.payment_status=:s"); p["s"] = status
    if method: w.append("p.payment_method=:m"); p["m"] = method
    if order_id: w.append("p.order_id=:o"); p["o"] = order_id
    return page(conn, "p.*, o.order_status, o.customer_id", "payments p JOIN orders o ON o.order_id=p.order_id WHERE " + " AND ".join(w),
                p, "p.order_id DESC", limit, offset)

@shipments_router.get("")
def list_shipments(status: str | None = None, order_id: int | None = None, limit: int = Query(25, le=200), offset: int = 0,
                   conn=Depends(get_conn), _=Depends(allow("warehouse", "sales", "manager"))):
    w, p = ["1=1"], {}
    if status: w.append("s.shipment_status=:s"); p["s"] = status
    if order_id: w.append("s.order_id=:o"); p["o"] = order_id
    return page(conn, "s.*, o.order_status", "shipments s JOIN orders o ON o.order_id=s.order_id WHERE " + " AND ".join(w),
                p, "s.order_id DESC", limit, offset)

@shipments_router.post("/{order_id}/deliver")
def deliver(order_id: int, conn=Depends(get_conn), user=Depends(allow("warehouse", "sales", "manager"))):
    return transition(conn, order_id, "delivered", user)

@returns_router.get("")
def list_returns(status: str | None = None, order_id: int | None = None, limit: int = Query(25, le=200), offset: int = 0,
                 conn=Depends(get_conn), _=Depends(allow("warehouse", "sales", "manager"))):
    w, p = ["1=1"], {}
    if status: w.append("r.return_status=:s"); p["s"] = status
    if order_id: w.append("r.order_id=:o"); p["o"] = order_id
    return page(conn, "r.*, pr.product_name", "returns r LEFT JOIN products pr ON pr.product_id=r.product_id WHERE " + " AND ".join(w),
                p, "r.return_id DESC", limit, offset)

class Inspect(BaseModel):
    disposition: Literal["restock", "damaged", "discard"]

@returns_router.post("/{rid}/inspect")
def inspect(rid: int, b: Inspect, conn=Depends(get_conn), user=Depends(allow("warehouse", "manager"))):
    r = one(conn, "SELECT * FROM returns WHERE return_id=:i FOR UPDATE", i=rid)
    if not r: raise HTTPException(404, "Return not found")
    if r["return_status"] != "requested": raise HTTPException(409, f"Return is already '{r['return_status']}'")
    if b.disposition == "restock":            # only restockable units create positive stock movements
        conn.execute(text("UPDATE product_stock SET on_hand = on_hand + :q WHERE product_id=:p"), {"q": r["return_quantity"], "p": r["product_id"]})
        conn.execute(text("""INSERT INTO inventory_movements(product_id,movement_type,qty_change,ref_type,ref_id,created_by)
            VALUES(:p,'return',:q,'order',:o,:u)"""), {"p": r["product_id"], "q": r["return_quantity"], "o": r["order_id"], "u": user["user_id"]})
    conn.execute(text("UPDATE returns SET return_status='refunded', disposition=:d, employee_id=:e WHERE return_id=:i"),
                 {"d": b.disposition, "e": user["user_id"], "i": rid})
    refunded = scalar(conn, "SELECT COALESCE(SUM(refund_amount),0) FROM returns WHERE order_id=:o AND return_status='refunded'", o=r["order_id"])
    conn.execute(text("""UPDATE payments SET payment_status = IF(:t >= payment_value, 'refunded', 'partially_refunded')
                         WHERE order_id=:o"""), {"t": refunded, "o": r["order_id"]})
    ordered = scalar(conn, "SELECT COALESCE(SUM(quantity),0) FROM order_items WHERE order_id=:o", o=r["order_id"])
    returned = scalar(conn, "SELECT COALESCE(SUM(return_quantity),0) FROM returns WHERE order_id=:o AND return_status='refunded'", o=r["order_id"])
    if returned >= ordered:
        conn.execute(text("UPDATE orders SET order_status='returned' WHERE order_id=:o"), {"o": r["order_id"]})
        _hist(conn, r["order_id"], "returned", user["user_id"])
    audit(conn, user, "INSPECT_RETURN", "returns", rid, new={"disposition": b.disposition, "refund": r["refund_amount"]})
    return {"return_id": rid, "return_status": "refunded", "disposition": b.disposition}

@returns_router.post("/{rid}/reject")
def reject(rid: int, conn=Depends(get_conn), user=Depends(allow("warehouse", "manager"))):
    r = one(conn, "SELECT return_status FROM returns WHERE return_id=:i FOR UPDATE", i=rid)
    if not r: raise HTTPException(404, "Return not found")
    if r["return_status"] != "requested": raise HTTPException(409, "Only requested returns can be rejected")
    conn.execute(text("UPDATE returns SET return_status='rejected', employee_id=:e WHERE return_id=:i"), {"e": user["user_id"], "i": rid})
    audit(conn, user, "REJECT_RETURN", "returns", rid)
    return {"return_status": "rejected"}
