from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from ..db import get_conn, rows, one, scalar
from ..security import current_user, allow

router = APIRouter(prefix="/reports", tags=["reports"])
MGR = allow("manager")
# The dataset is historical, so "recent" means: relative to the LAST order date in the data.
ANCHOR = "COALESCE((SELECT MAX(order_date) FROM orders), CURDATE())"

@router.get("/dashboard")
def dashboard(conn=Depends(get_conn), _=Depends(current_user)):
    a = scalar(conn, f"SELECT {ANCHOR}")
    rev = scalar(conn, """SELECT COALESCE(SUM(oi.quantity*oi.unit_price),0) FROM orders o JOIN order_items oi ON oi.order_id=o.order_id
        WHERE o.order_status<>'cancelled' AND o.order_date > DATE_SUB(:a, INTERVAL 30 DAY)""", a=a)
    n = scalar(conn, "SELECT COUNT(*) FROM orders WHERE order_status<>'cancelled' AND order_date > DATE_SUB(:a, INTERVAL 30 DAY)", a=a)
    # the 30 days before that window, so the UI can show a % change
    prev = one(conn, """SELECT COALESCE(SUM(oi.quantity*oi.unit_price),0) AS revenue, COUNT(DISTINCT o.order_id) AS orders
        FROM orders o LEFT JOIN order_items oi ON oi.order_id=o.order_id
        WHERE o.order_status<>'cancelled' AND o.order_date > DATE_SUB(:a, INTERVAL 60 DAY)
          AND o.order_date <= DATE_SUB(:a, INTERVAL 30 DAY)""", a=a)
    # the latest 12 months that HAVE sales, oldest first, so a gap after the historical data does not blank the chart
    monthly = rows(conn, """SELECT YEAR(o.order_date) AS y, MONTH(o.order_date) AS m, SUM(oi.quantity*oi.unit_price) AS revenue
        FROM orders o JOIN order_items oi ON oi.order_id=o.order_id WHERE o.order_status<>'cancelled'
        GROUP BY y, m ORDER BY y DESC, m DESC LIMIT 12""")[::-1]
    change = lambda now, before: round((float(now) - float(before)) * 100 / float(before), 1) if before else None
    return {
        "total_revenue": scalar(conn, """SELECT COALESCE(SUM(oi.quantity*oi.unit_price),0) FROM orders o
            JOIN order_items oi ON oi.order_id=o.order_id WHERE o.order_status<>'cancelled'"""),
        "total_products": scalar(conn, "SELECT COUNT(*) FROM products WHERE is_active=1"),
        "total_customers": scalar(conn, "SELECT COUNT(*) FROM customers WHERE is_active=1"),
        "total_orders": scalar(conn, "SELECT COUNT(*) FROM orders WHERE order_status<>'cancelled'"),
        "revenue_change_pct": change(rev, prev["revenue"]),     # null when the previous period had nothing
        "orders_change_pct": change(n, prev["orders"]),
        "recent_orders": rows(conn, """SELECT o.order_id, o.order_date, o.customer_id, c.full_name, o.order_status,
              (SELECT COALESCE(SUM(quantity*unit_price),0) FROM order_items WHERE order_id=o.order_id) AS total
            FROM orders o LEFT JOIN customers c ON c.customer_id=o.customer_id
            ORDER BY o.order_date DESC, o.order_id DESC LIMIT 10"""),
        "as_of": a, "revenue_30d": rev, "orders_30d": n,
        "revenue_prev_30d": prev["revenue"], "orders_prev_30d": prev["orders"],
        "monthly_revenue": [{"month": date(r["y"], r["m"], 1).strftime("%b"), "year": r["y"], "revenue": r["revenue"]} for r in monthly],
        "open_orders": scalar(conn, "SELECT COUNT(*) FROM orders WHERE order_status IN ('created','paid')"),
        "pending_returns": scalar(conn, "SELECT COUNT(*) FROM returns WHERE return_status='requested'"),
        "low_stock_count": scalar(conn, "SELECT COUNT(*) FROM v_low_stock"),
        "low_stock": rows(conn, "SELECT product_id, product_name, on_hand, reserved, available, reorder_point FROM v_low_stock ORDER BY available LIMIT 8"),
        "expiring_contracts": rows(conn, """SELECT c.contract_id, s.supplier_name, c.end_date, DATEDIFF(c.end_date, CURDATE()) AS days_left
            FROM supplier_contracts c JOIN suppliers s ON s.supplier_id=c.supplier_id
            WHERE c.status='active' AND c.end_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 60 DAY) ORDER BY c.end_date"""),
    }

@router.get("/sales-trend")
def sales_trend(months: int = Query(12, le=60), conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, f"""SELECT DATE_FORMAT(o.order_date, '%Y-%m') AS month, COUNT(DISTINCT o.order_id) AS orders,
          SUM(oi.quantity) AS units, SUM(oi.quantity*oi.unit_price) AS revenue
        FROM orders o JOIN order_items oi ON oi.order_id=o.order_id
        WHERE o.order_status NOT IN ('cancelled') AND o.order_date > DATE_SUB({ANCHOR}, INTERVAL :m MONTH)
        GROUP BY month ORDER BY month""", m=months)

@router.get("/top-products")
def top_products(limit: int = Query(10, le=100), days: int = Query(365, le=5000), conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, f"""SELECT p.product_id, p.product_name, p.category, SUM(oi.quantity) AS units, SUM(oi.quantity*oi.unit_price) AS revenue
        FROM order_items oi JOIN orders o ON o.order_id=oi.order_id JOIN products p ON p.product_id=oi.product_id
        WHERE o.order_status<>'cancelled' AND o.order_date > DATE_SUB({ANCHOR}, INTERVAL :d DAY)
        GROUP BY p.product_id, p.product_name, p.category ORDER BY revenue DESC LIMIT :l""", d=days, l=limit)

@router.get("/returns-summary")
def returns_summary(conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, """SELECT COALESCE(return_reason,'(none)') AS reason, COUNT(*) AS returns, SUM(return_quantity) AS units,
        SUM(refund_amount) AS refunded FROM returns GROUP BY reason ORDER BY returns DESC""")

@router.get("/monthly-inventory")
def monthly_inventory(months: int = Query(24, le=120), conn=Depends(get_conn), _=Depends(MGR)):
    """From the monthly InventorySnapshot dataset (inventory.csv)."""
    return rows(conn, """SELECT * FROM (
        SELECT snapshot_date, COUNT(*) AS skus, SUM(stock_on_hand) AS stock_on_hand, SUM(units_received) AS units_received,
          SUM(units_sold) AS units_sold, SUM(stockout_flag) AS stockout_skus, SUM(overstock_flag) AS overstock_skus,
          SUM(reorder_flag) AS reorder_skus, ROUND(AVG(days_of_supply),1) AS avg_days_of_supply,
          ROUND(AVG(fill_rate),3) AS avg_fill_rate, ROUND(AVG(sell_through_rate),3) AS avg_sell_through
        FROM inventory_snapshots GROUP BY snapshot_date ORDER BY snapshot_date DESC LIMIT :m) t ORDER BY snapshot_date""", m=months)

@router.get("/inventory-value")
def inventory_value(conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, "SELECT * FROM v_inventory_value ORDER BY value_at_cost DESC")

@router.get("/days-of-supply")
def days_of_supply(limit: int = Query(25, le=500), conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, """SELECT * FROM v_days_of_supply WHERE days_of_supply IS NOT NULL ORDER BY days_of_supply LIMIT :l""", l=limit)

@router.get("/top-customers")
def top_customers(limit: int = Query(10, ge=1, le=100), conn=Depends(get_conn), _=Depends(MGR)):
    return rows(conn, """SELECT c.customer_id, c.full_name, COUNT(DISTINCT o.order_id) AS total_orders,
          SUM(oi.quantity*oi.unit_price) AS total_spent, MAX(o.order_date) AS last_purchase
        FROM customers c JOIN orders o ON o.customer_id=c.customer_id JOIN order_items oi ON oi.order_id=o.order_id
        WHERE o.order_status<>'cancelled'
        GROUP BY c.customer_id, c.full_name ORDER BY total_spent DESC, c.customer_id LIMIT :l""", l=limit)

@router.get("/by-supplier")
def by_supplier(conn=Depends(get_conn), _=Depends(MGR)):
    """Each product counts once, under its preferred supplier, so totals are not doubled."""
    return rows(conn, """WITH main AS (
          SELECT s.product_id, s.on_hand, s.reserved, COALESCE((SELECT sp.supplier_id FROM supplier_products sp
              WHERE sp.product_id=s.product_id ORDER BY sp.is_preferred DESC, sp.supplier_id LIMIT 1), s.supplier_id) AS supplier_id
          FROM product_stock s),
        sold AS (
          SELECT oi.product_id, SUM(oi.quantity) AS units, SUM(oi.quantity*oi.unit_price) AS revenue
          FROM order_items oi JOIN orders o ON o.order_id=oi.order_id
          WHERE o.order_status<>'cancelled' GROUP BY oi.product_id)
        SELECT su.supplier_id, su.supplier_name, COUNT(m.product_id) AS products_supplied,
          COALESCE(SUM(m.on_hand),0) AS on_hand, COALESCE(SUM(m.reserved),0) AS reserved,
          COALESCE(SUM(sold.units),0) AS units_sold, COALESCE(SUM(sold.revenue),0) AS revenue,
          (SELECT COALESCE(SUM(i.qty_received),0) FROM purchase_order_items i JOIN purchase_orders po ON po.po_id=i.po_id
            WHERE po.supplier_id=su.supplier_id) AS units_received
        FROM suppliers su LEFT JOIN main m ON m.supplier_id=su.supplier_id LEFT JOIN sold ON sold.product_id=m.product_id
        GROUP BY su.supplier_id, su.supplier_name ORDER BY revenue DESC, su.supplier_id""")


DIMS = {"month": "DATE_FORMAT(o.order_date, '%Y-%m')", "year": "YEAR(o.order_date)", "category": "p.category",
        "product": "p.product_name", "status": "o.order_status", "payment": "o.payment_method", "source": "o.order_source"}
MEASURES = {"revenue": "SUM(oi.quantity*oi.unit_price)", "units": "SUM(oi.quantity)", "orders": "COUNT(DISTINCT o.order_id)"}

@router.get("/custom")
def custom(group_by: str = "month", measure: str = "revenue", date_from: str | None = None, date_to: str | None = None,
           product_id: int | None = None, status: str | None = None, conn=Depends(get_conn), _=Depends(MGR)):
    """Read-only chart builder. Column expressions come only from the two dictionaries above; values are bound."""
    if group_by not in DIMS or measure not in MEASURES:
        raise HTTPException(422, "unknown group_by or measure")
    where, p = [], {}
    if date_from:
        where.append("o.order_date >= :f"); p["f"] = date_from
    elif not date_to:
        where.append("o.order_date > (SELECT DATE_SUB(MAX(order_date), INTERVAL 12 MONTH) FROM orders)")
    if date_to:
        where.append("o.order_date <= :t"); p["t"] = date_to
    if product_id:
        where.append("p.product_id = :pid"); p["pid"] = product_id
    if status:
        where.append("o.order_status = :s"); p["s"] = status
    elif group_by != "status":
        where.append("o.order_status <> 'cancelled'")
    order = "label" if group_by in ("month", "year") else "value DESC"
    return rows(conn, f"""SELECT {DIMS[group_by]} AS label, {MEASURES[measure]} AS value
        FROM order_items oi JOIN orders o ON o.order_id=oi.order_id JOIN products p ON p.product_id=oi.product_id
        WHERE {" AND ".join(where) or "1=1"} GROUP BY label ORDER BY {order} LIMIT 120""", **p)

PERIODS = {"day": "v_sales_daily", "month": "v_sales_monthly", "year": "v_sales_annual"}

@router.get("/periods")
def periods(period: str = "month", limit: int = Query(12, ge=1, le=400), conn=Depends(get_conn), _=Depends(MGR)):
    """Daily, monthly or annual statistics from the window-function views, newest first."""
    if period not in PERIODS: raise HTTPException(422, "period must be day, month or year")
    return rows(conn, f"SELECT * FROM {PERIODS[period]} ORDER BY period DESC LIMIT :l", l=limit)
