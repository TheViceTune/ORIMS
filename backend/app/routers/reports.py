from datetime import date
from fastapi import APIRouter, Depends, Query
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
    # 12 calendar months ending with the month of `a`, oldest first; months without sales are 0
    months = [divmod(a.year * 12 + a.month - 1 - i, 12) for i in range(11, -1, -1)]
    months = [date(y, m + 1, 1) for y, m in months]
    by_month = {r["ym"]: r["revenue"] for r in rows(conn, """SELECT DATE_FORMAT(o.order_date, '%Y-%m') AS ym,
          SUM(oi.quantity*oi.unit_price) AS revenue FROM orders o JOIN order_items oi ON oi.order_id=o.order_id
        WHERE o.order_status<>'cancelled' AND o.order_date >= :s AND o.order_date <= :a GROUP BY ym""", s=months[0], a=a)}
    return {
        "as_of": a, "revenue_30d": rev, "orders_30d": n,
        "revenue_prev_30d": prev["revenue"], "orders_prev_30d": prev["orders"],
        "monthly_revenue": [{"month": m.strftime("%b"), "revenue": by_month.get(m.strftime("%Y-%m"), 0)} for m in months],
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
