"""Orders. Stock policy (one, consistent): create -> RESERVE; shipped -> COMMIT; cancelled -> RELEASE.
Lifecycle: created -> paid -> shipped -> delivered ; cancel allowed from created/paid ; returns only after delivery.
Prices and discounts are always computed on the server."""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text, bindparam
from ..db import get_conn, rows, one, page, scalar, audit, plain_id
from ..ids import next_id
from ..security import current_user, allow

router = APIRouter(prefix="/orders", tags=["orders"])
SALES = allow("sales", "manager")
OPS = allow("sales", "warehouse", "manager")
Q2 = Decimal("0.01")
TRANSITIONS = {"created": ["paid", "cancelled"], "paid": ["shipped", "cancelled"], "shipped": ["delivered"]}

class Line(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    promo_id: str | None = None

class OrderIn(BaseModel):
    customer_id: int
    zip: int | None = None                 # defaults to the customer's zip
    order_source: str | None = "staff"
    device_type: str | None = None
    payment_method: str = "card"
    items: list[Line] = Field(min_length=1)

def _move(conn, pid, mtype, qty, order_id, uid):
    conn.execute(text("""INSERT INTO inventory_movements(product_id,movement_type,qty_change,ref_type,ref_id,created_by)
        VALUES(:p,:t,:q,'order',:o,:u)"""), {"p": pid, "t": mtype, "q": qty, "o": order_id, "u": uid})

def _hist(conn, oid, status, uid):
    conn.execute(text("INSERT INTO order_status_history(order_id,status,changed_by) VALUES(:o,:s,:u)"), {"o": oid, "s": status, "u": uid})

def _discount(conn, promo_id, category, price, qty):
    p = one(conn, "SELECT * FROM promotions WHERE promo_id=:i", i=promo_id)
    if not p: raise HTTPException(404, f"Promotion {promo_id} not found")
    if not p["is_active"]: raise HTTPException(422, f"Promotion {promo_id} is deactivated")
    if not (p["start_date"] <= date.today() <= p["end_date"]):
        raise HTTPException(422, f"Promotion {promo_id} is not active today")
    if p["applicable_category"] and p["applicable_category"] != category:
        raise HTTPException(422, f"Promotion {promo_id} only applies to category '{p['applicable_category']}'")
    gross, v = price * qty, Decimal(str(p["discount_value"]))
    if str(p["promo_type"]).lower().startswith("perc"):
        disc = gross * (v * 100 if v <= 1 else v) / 100       # dataset may store 0.1 or 10 for 10 %
    else:
        disc = v * qty
    return min(max(disc, Decimal(0)), gross).quantize(Q2, ROUND_HALF_UP)

@router.get("")
def list_orders(status: str | None = None, customer_id: int | None = None, date_from: date | None = None,
                date_to: date | None = None, q: str | None = None,
                limit: int = Query(25, le=200), offset: int = 0, conn=Depends(get_conn), _=Depends(current_user)):
    w, p = ["1=1"], {}
    if status: w.append("o.order_status=:s"); p["s"] = status
    if customer_id: w.append("o.customer_id=:c"); p["c"] = customer_id
    if date_from: w.append("o.order_date>=:df"); p["df"] = date_from
    if date_to: w.append("o.order_date<=:dt"); p["dt"] = date_to
    if q: w.append("CAST(o.order_id AS CHAR)=:q"); p["q"] = plain_id(q, "ORD-")
    cols = """o.order_id, o.order_date, o.customer_id, c.full_name, o.order_status, o.payment_method,
              (SELECT COALESCE(SUM(quantity*unit_price),0) FROM order_items WHERE order_id=o.order_id) AS total"""
    return page(conn, cols, "orders o LEFT JOIN customers c ON c.customer_id=o.customer_id WHERE " + " AND ".join(w),
                p, "o.order_id DESC", limit, offset)

@router.post("", status_code=201)
def create_order(b: OrderIn, conn=Depends(get_conn), user=Depends(SALES)):
    want, promo = {}, {}
    for l in b.items:
        want[l.product_id] = want.get(l.product_id, 0) + l.quantity
        if l.promo_id and l.product_id not in promo: promo[l.product_id] = l.promo_id
    ids = sorted(want)
    q = text("""SELECT p.product_id, p.price, p.category, p.is_active, s.on_hand, s.reserved
                FROM products p JOIN product_stock s ON s.product_id = p.product_id
                WHERE p.product_id IN :ids ORDER BY p.product_id FOR UPDATE""").bindparams(bindparam("ids", expanding=True))
    found = {r["product_id"]: r for r in conn.execute(q, {"ids": ids}).mappings()}
    for pid in ids:
        if pid not in found: raise HTTPException(404, f"Product {pid} not found")
        if not found[pid]["is_active"]: raise HTTPException(409, f"Product {pid} is deactivated")
        free = found[pid]["on_hand"] - found[pid]["reserved"]
        if want[pid] > free: raise HTTPException(409, f"INSUFFICIENT_STOCK: product {pid} has {free} available, {want[pid]} requested")
    cust = one(conn, "SELECT zip, is_active FROM customers WHERE customer_id=:c", c=b.customer_id)
    if not cust: raise HTTPException(404, "Customer not found")
    if not cust["is_active"]: raise HTTPException(409, "Customer is deactivated")
    oid = conn.execute(text("""INSERT INTO orders(order_date,customer_id,employee_id,zip,order_status,payment_method,device_type,order_source)
        VALUES(CURDATE(),:c,:e,:z,'created',:pm,:dev,:src)"""),
        {"c": b.customer_id, "e": user["user_id"], "z": b.zip if b.zip is not None else cust["zip"],
         "pm": b.payment_method, "dev": b.device_type, "src": b.order_source}).lastrowid
    total, lines = Decimal(0), []
    for pid in ids:
        r, qty = found[pid], want[pid]
        gross = r["price"] * qty
        disc = _discount(conn, promo[pid], r["category"], r["price"], qty) if pid in promo else Decimal(0)
        unit = ((gross - disc) / qty).quantize(Q2, ROUND_HALF_UP)
        disc = gross - unit * qty       # so that quantity x unit_price always equals what is charged
        total += gross - disc
        conn.execute(text("""INSERT INTO order_items(order_id,product_id,quantity,unit_price,discount_amount,promo_id)
            VALUES(:o,:p,:q,:u,:d,:pr)"""), {"o": oid, "p": pid, "q": qty, "u": unit, "d": disc, "pr": promo.get(pid)})
        conn.execute(text("UPDATE product_stock SET reserved = reserved + :q WHERE product_id=:p"), {"q": qty, "p": pid})
        _move(conn, pid, "reserve", qty, oid, user["user_id"])
        lines.append({"product_id": pid, "quantity": qty, "unit_price": unit, "discount": disc})
    conn.execute(text("""INSERT INTO payments(order_id,payment_method,payment_value,installments,payment_status)
        VALUES(:o,:m,:v,1,'pending')"""), {"o": oid, "m": b.payment_method, "v": total})
    _hist(conn, oid, "created", user["user_id"])
    audit(conn, user, "CREATE_ORDER", "orders", oid, new={"total": total, "lines": lines})
    return {"order_id": oid, "order_status": "created", "total": total, "items": lines}

@router.get("/{order_id}")
def order_detail(order_id: int, conn=Depends(get_conn), _=Depends(current_user)):
    o = one(conn, """SELECT o.*, c.full_name, c.phone, c.email FROM orders o
                     LEFT JOIN customers c ON c.customer_id=o.customer_id WHERE o.order_id=:o""", o=order_id)
    if not o: raise HTTPException(404, "Order not found")
    o["items"] = rows(conn, """SELECT oi.*, p.product_name, p.sku FROM order_items oi
        JOIN products p ON p.product_id=oi.product_id WHERE oi.order_id=:o ORDER BY oi.product_id""", o=order_id)
    o["total"] = sum(Decimal(str(i["quantity"])) * Decimal(str(i["unit_price"])) for i in o["items"])
    o["payment"] = one(conn, "SELECT * FROM payments WHERE order_id=:o", o=order_id)
    o["shipment"] = one(conn, "SELECT * FROM shipments WHERE order_id=:o", o=order_id)
    o["returns"] = rows(conn, "SELECT * FROM returns WHERE order_id=:o ORDER BY return_id", o=order_id)
    o["history"] = rows(conn, "SELECT status, changed_by, changed_at FROM order_status_history WHERE order_id=:o ORDER BY history_id", o=order_id)
    o["allowed_next"] = TRANSITIONS.get(o["order_status"], [])
    return o

def transition(conn, order_id, new, user, ship=None):
    o = one(conn, "SELECT order_status FROM orders WHERE order_id=:o FOR UPDATE", o=order_id)
    if not o: raise HTTPException(404, "Order not found")
    cur = o["order_status"]
    if new not in TRANSITIONS.get(cur, []):
        raise HTTPException(409, f"Cannot change order from '{cur}' to '{new}'" + (" (use the return workflow)" if cur == "delivered" else ""))
    items = rows(conn, "SELECT product_id, quantity FROM order_items WHERE order_id=:o ORDER BY product_id", o=order_id)
    uid = user["user_id"]
    if new == "paid":
        if user["role"] not in ("admin", "sales", "manager"):
            raise HTTPException(403, "Only sales, managers and admins can mark an order as paid")
        conn.execute(text("UPDATE payments SET payment_status='paid', paid_at=NOW() WHERE order_id=:o"), {"o": order_id})
    elif new == "shipped":
        for it in items:        # commit the reservation: on_hand and reserved both drop
            conn.execute(text("""UPDATE product_stock SET on_hand = GREATEST(on_hand - :q, 0), reserved = GREATEST(reserved - :q, 0)
                                 WHERE product_id=:p"""), {"q": it["quantity"], "p": it["product_id"]})
            _move(conn, it["product_id"], "sale", -it["quantity"], order_id, uid)
        s = ship or {}
        conn.execute(text("""INSERT INTO shipments(order_id,ship_date,shipping_fee,carrier,tracking_number,shipment_status)
            VALUES(:o,CURDATE(),:fee,:car,:trk,'shipped')
            ON DUPLICATE KEY UPDATE ship_date=CURDATE(), shipping_fee=:fee, carrier=:car, tracking_number=:trk, shipment_status='shipped'"""),
            {"o": order_id, "fee": s.get("shipping_fee") or 0, "car": s.get("carrier"), "trk": s.get("tracking_number")})
    elif new == "delivered":
        conn.execute(text("UPDATE shipments SET delivery_date=CURDATE(), shipment_status='delivered' WHERE order_id=:o"), {"o": order_id})
    elif new == "cancelled":
        for it in items:
            conn.execute(text("UPDATE product_stock SET reserved = GREATEST(reserved - :q, 0) WHERE product_id=:p"),
                         {"q": it["quantity"], "p": it["product_id"]})
            _move(conn, it["product_id"], "release", -it["quantity"], order_id, uid)
        conn.execute(text("UPDATE payments SET payment_status = IF(payment_status='paid','refunded','cancelled') WHERE order_id=:o"), {"o": order_id})
    conn.execute(text("UPDATE orders SET order_status=:s WHERE order_id=:o"), {"s": new, "o": order_id})
    _hist(conn, order_id, new, uid)
    audit(conn, user, "ORDER_STATUS", "orders", order_id, old={"status": cur}, new={"status": new})
    return {"order_id": order_id, "order_status": new}

class StatusIn(BaseModel):
    status: str
    carrier: str | None = None
    tracking_number: str | None = None
    shipping_fee: Decimal | None = Field(None, ge=0)

class OrderPatch(BaseModel):
    status: str | None = None                  # moves the order along its lifecycle (same rules as PATCH /{id}/status)
    carrier: str | None = None                 # used when status = shipped
    tracking_number: str | None = None
    shipping_fee: Decimal | None = Field(None, ge=0)
    zip: int | None = None                     # delivery postal code
    payment_method: str | None = None
    device_type: str | None = None
    order_source: str | None = None

INFO_FIELDS = ("zip", "payment_method", "device_type", "order_source")

@router.put("/{order_id}")
@router.patch("/{order_id}")
def update_order(order_id: int, b: OrderPatch, conn=Depends(get_conn), user=Depends(OPS)):
    """Edit order details (only while it is created or paid) and/or change its status, in one transaction."""
    d = b.model_dump(exclude_unset=True)
    status = d.pop("status", None)
    ship = {k: d.pop(k, None) for k in ("carrier", "tracking_number", "shipping_fee")}
    info = {k: d[k] for k in INFO_FIELDS if k in d}
    if not info and status is None: raise HTTPException(422, "Nothing to update")
    o = one(conn, "SELECT * FROM orders WHERE order_id=:o FOR UPDATE", o=order_id)
    if not o: raise HTTPException(404, "Order not found")
    if info:
        if user["role"] not in ("admin", "sales", "manager"): raise HTTPException(403, "Insufficient permissions")
        if o["order_status"] not in ("created", "paid"):
            raise HTTPException(409, f"Order details can only be edited before shipping (order is '{o['order_status']}')")
        if "zip" in info and (info["zip"] is None or not one(conn, "SELECT 1 AS x FROM geography WHERE zip=:z", z=info["zip"])):
            raise HTTPException(422, "ZIP code does not exist in geography")
        conn.execute(text("UPDATE orders SET " + ", ".join(f"{k}=:{k}" for k in info) + " WHERE order_id=:_id"), {**info, "_id": order_id})
        if "payment_method" in info:
            conn.execute(text("UPDATE payments SET payment_method=:m WHERE order_id=:o AND payment_status='pending'"), {"m": info["payment_method"], "o": order_id})
        audit(conn, user, "UPDATE_ORDER", "orders", order_id, old={k: o[k] for k in info}, new=info)
    if status is not None:
        transition(conn, order_id, status, user, {**ship, "status": status})
    return {"order_id": order_id, "order_status": scalar(conn, "SELECT order_status FROM orders WHERE order_id=:o", o=order_id)}

@router.patch("/{order_id}/status")
def set_status(order_id: int, b: StatusIn, conn=Depends(get_conn), user=Depends(OPS)):
    return transition(conn, order_id, b.status, user, b.model_dump())

class PaymentIn(BaseModel):
    payment_method: str
    payment_value: Decimal = Field(ge=0)
    installments: int | None = Field(1, ge=1)     # the form sends null when left blank

@router.post("/{order_id}/payments", status_code=201)
def add_payment(order_id: int, b: PaymentIn, conn=Depends(get_conn), user=Depends(SALES)):
    o = one(conn, "SELECT order_status FROM orders WHERE order_id=:o FOR UPDATE", o=order_id)
    if not o: raise HTTPException(404, "Order not found")
    if o["order_status"] not in ("created", "paid"): raise HTTPException(409, f"Cannot record payment on a '{o['order_status']}' order")
    due = scalar(conn, "SELECT COALESCE(SUM(quantity*unit_price),0) FROM order_items WHERE order_id=:o", o=order_id)
    if abs(b.payment_value - Decimal(str(due))) > Q2:
        raise HTTPException(422, f"Payment must equal the order total ({due})")
    conn.execute(text("""INSERT INTO payments(order_id,payment_method,payment_value,installments,payment_status,paid_at)
        VALUES(:o,:m,:v,:i,'paid',NOW())
        ON DUPLICATE KEY UPDATE payment_method=:m, payment_value=:v, installments=:i, payment_status='paid', paid_at=NOW()"""),
        {"o": order_id, "m": b.payment_method, "v": b.payment_value, "i": b.installments or 1})
    audit(conn, user, "RECORD_PAYMENT", "payments", order_id, new=b.model_dump(mode="json"))
    if o["order_status"] == "created":
        transition(conn, order_id, "paid", user)
    return {"order_id": order_id, "payment_status": "paid"}

class ShipIn(BaseModel):
    carrier: str | None = None
    tracking_number: str | None = None
    shipping_fee: Decimal | None = Field(None, ge=0)

@router.post("/{order_id}/shipments", status_code=201)
def create_shipment(order_id: int, b: ShipIn, conn=Depends(get_conn), user=Depends(OPS)):
    return transition(conn, order_id, "shipped", user, b.model_dump())

class ReturnIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    reason: str
    refund_amount: Decimal | None = Field(None, ge=0)

@router.post("/{order_id}/returns", status_code=201)
def register_return(order_id: int, b: ReturnIn, conn=Depends(get_conn), user=Depends(allow("warehouse", "sales", "manager"))):
    o = one(conn, "SELECT order_status FROM orders WHERE order_id=:o FOR UPDATE", o=order_id)
    if not o: raise HTTPException(404, "Order not found")
    if o["order_status"] != "delivered": raise HTTPException(409, "Only delivered orders can be returned")
    # a product can sit on several lines of an imported order, so add them up
    line = one(conn, """SELECT SUM(quantity) AS quantity, SUM(quantity*unit_price) AS value FROM order_items
                        WHERE order_id=:o AND product_id=:p""", o=order_id, p=b.product_id)
    if line["quantity"] is None: raise HTTPException(404, "That product is not on this order")
    already = scalar(conn, """SELECT COALESCE(SUM(return_quantity),0) FROM returns
        WHERE order_id=:o AND product_id=:p AND COALESCE(return_status,'')<>'rejected'""", o=order_id, p=b.product_id)
    if b.quantity > line["quantity"] - already:
        raise HTTPException(409, f"Only {line['quantity'] - already} unit(s) of this line can still be returned")
    # imported orders store unit_price BEFORE discount: scale the line down to what was actually paid
    gross = scalar(conn, "SELECT SUM(quantity*unit_price) FROM order_items WHERE order_id=:o", o=order_id)
    paid = scalar(conn, "SELECT payment_value FROM payments WHERE order_id=:o", o=order_id)
    ratio = min(Decimal(1), Decimal(str(paid)) / Decimal(str(gross))) if paid is not None and gross else Decimal(1)
    most = (Decimal(str(line["value"])) * ratio * b.quantity / Decimal(str(line["quantity"]))).quantize(Q2, ROUND_HALF_UP)
    refund = b.refund_amount if b.refund_amount is not None else most
    if refund > most:
        raise HTTPException(422, f"Refund cannot be more than what was paid for these units ({most})")
    rid = next_id(conn, "returns", "RET-", 6)
    conn.execute(text("""INSERT INTO returns(return_id,order_id,product_id,return_date,return_reason,return_quantity,refund_amount,return_status,employee_id)
        VALUES(:id,:o,:p,CURDATE(),:r,:q,:a,'requested',:e)"""),
        {"id": rid, "o": order_id, "p": b.product_id, "r": b.reason, "q": b.quantity, "a": refund, "e": user["user_id"]})
    audit(conn, user, "REGISTER_RETURN", "returns", rid, new=b.model_dump(mode="json"))
    return {"return_id": rid, "return_status": "requested"}
