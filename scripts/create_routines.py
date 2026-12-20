"""Creates the trigger and stored procedure (idempotent).
Run:  docker compose exec api python /scripts/create_routines.py
(load_csv.py also calls this automatically.) Each CREATE is sent as ONE statement,
so no DELIMITER trick is needed."""
import os
from sqlalchemy import create_engine, text

STATEMENTS = [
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
]

def main():
    eng = create_engine(os.environ["DATABASE_URL"])
    with eng.begin() as c:
        for s in STATEMENTS:
            c.exec_driver_sql(s)
    print("trigger + procedure created")

if __name__ == "__main__":
    main()
