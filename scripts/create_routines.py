"""Creates the trigger and stored procedure (idempotent).
Run:  docker compose exec api python /scripts/create_routines.py
(load_csv.py also calls this automatically.) Each CREATE is sent as ONE statement,
so no DELIMITER trick is needed."""
import os
from sqlalchemy import create_engine, text

STATEMENTS = [
# daily / monthly / annual statistics: GROUP BY + window functions (running total, change on the previous period, moving average)
"""CREATE OR REPLACE VIEW v_sales_daily AS
SELECT period, orders, units, revenue,
       SUM(revenue) OVER (PARTITION BY YEAR(period) ORDER BY period) AS running_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (ORDER BY period)) / NULLIF(LAG(revenue) OVER (ORDER BY period), 0), 1) AS change_pct,
       ROUND(AVG(revenue) OVER (ORDER BY period ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS moving_avg
FROM (SELECT o.order_date AS period, COUNT(DISTINCT o.order_id) AS orders, SUM(oi.quantity) AS units,
             SUM(oi.quantity * oi.unit_price) AS revenue
      FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
      WHERE o.order_status <> 'cancelled' GROUP BY o.order_date) t""",
"""CREATE OR REPLACE VIEW v_sales_monthly AS
SELECT period, orders, units, revenue,
       SUM(revenue) OVER (PARTITION BY LEFT(period, 4) ORDER BY period) AS running_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (ORDER BY period)) / NULLIF(LAG(revenue) OVER (ORDER BY period), 0), 1) AS change_pct,
       ROUND(AVG(revenue) OVER (ORDER BY period ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS moving_avg
FROM (SELECT DATE_FORMAT(o.order_date, '%%Y-%%m') AS period, COUNT(DISTINCT o.order_id) AS orders, SUM(oi.quantity) AS units,
             SUM(oi.quantity * oi.unit_price) AS revenue
      FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
      WHERE o.order_status <> 'cancelled' GROUP BY DATE_FORMAT(o.order_date, '%%Y-%%m')) t""",
"""CREATE OR REPLACE VIEW v_sales_annual AS
SELECT period, orders, units, revenue,
       SUM(revenue) OVER (ORDER BY period) AS running_revenue,
       ROUND(100 * (revenue - LAG(revenue) OVER (ORDER BY period)) / NULLIF(LAG(revenue) OVER (ORDER BY period), 0), 1) AS change_pct,
       ROUND(AVG(revenue) OVER (ORDER BY period ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS moving_avg
FROM (SELECT YEAR(o.order_date) AS period, COUNT(DISTINCT o.order_id) AS orders, SUM(oi.quantity) AS units,
             SUM(oi.quantity * oi.unit_price) AS revenue
      FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
      WHERE o.order_status <> 'cancelled' GROUP BY YEAR(o.order_date)) t""",
"DROP TRIGGER IF EXISTS trg_products_price_audit",
"""CREATE TRIGGER trg_products_price_audit
AFTER UPDATE ON products FOR EACH ROW
BEGIN
  IF OLD.price <> NEW.price OR OLD.cogs <> NEW.cogs THEN
    INSERT INTO audit_log (user_id, action, table_name, record_id, old_value, new_value)
    VALUES (@app_user_id, 'UPDATE_PRICE', 'products', NEW.product_id,
            JSON_OBJECT('price', OLD.price, 'cogs', OLD.cogs),
            JSON_OBJECT('price', NEW.price, 'cogs', NEW.cogs));
  END IF;
END""",
"DROP PROCEDURE IF EXISTS sp_receive_po",
"""CREATE PROCEDURE sp_receive_po (IN p_po_id INT, IN p_user_id INT)
BEGIN
  DECLARE v_status VARCHAR(20);
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN ROLLBACK; RESIGNAL; END;

  START TRANSACTION;
  SELECT status INTO v_status FROM purchase_orders WHERE po_id = p_po_id FOR UPDATE;
  IF v_status IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PO not found';
  ELSEIF v_status <> 'ordered' THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'PO is not in ordered status';
  END IF;

  INSERT INTO inventory_movements (product_id, movement_type, qty_change, ref_type, ref_id, created_by)
  SELECT product_id, 'receipt', qty_ordered - qty_received, 'po', p_po_id, p_user_id
  FROM purchase_order_items WHERE po_id = p_po_id AND qty_ordered > qty_received;

  UPDATE product_stock s
  JOIN purchase_order_items i ON i.product_id = s.product_id AND i.po_id = p_po_id
  SET s.on_hand = s.on_hand + (i.qty_ordered - i.qty_received);

  UPDATE purchase_order_items SET qty_received = qty_ordered WHERE po_id = p_po_id;
  UPDATE purchase_orders SET status = 'received', received_at = NOW() WHERE po_id = p_po_id;
  COMMIT;
END""",
"DROP PROCEDURE IF EXISTS sp_adjust_stock",
# no COMMIT inside: it runs in the caller's transaction, so the audit entry is saved with it
"""CREATE PROCEDURE sp_adjust_stock (IN p_product_id INT, IN p_delta INT, IN p_user_id INT)
BEGIN
  DECLARE v_on_hand INT;
  DECLARE v_reserved INT;
  SELECT on_hand, reserved INTO v_on_hand, v_reserved FROM product_stock WHERE product_id = p_product_id FOR UPDATE;
  IF v_on_hand IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Product not found';
  ELSEIF v_on_hand + p_delta < v_reserved THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Adjustment would drop stock below the reserved quantity';
  END IF;
  UPDATE product_stock SET on_hand = on_hand + p_delta WHERE product_id = p_product_id;
  INSERT INTO inventory_movements (product_id, movement_type, qty_change, ref_type, created_by)
  VALUES (p_product_id, 'adjustment', p_delta, 'manual', p_user_id);
END""",
]

def main():
    eng = create_engine(os.environ["DATABASE_URL"])
    with eng.begin() as c:
        for s in STATEMENTS:
            c.exec_driver_sql(s)
    print("trigger + procedure created (2 procedures, 3 sales views)")

if __name__ == "__main__":
    main()
