-- Views, triggers and a stored procedure.
DROP VIEW IF EXISTS v_low_stock;
DROP VIEW IF EXISTS v_inventory_value;
DROP VIEW IF EXISTS v_demand_90d;
DROP VIEW IF EXISTS v_days_of_supply;

-- 1) Products at/below reorder point
CREATE VIEW v_low_stock AS
SELECT p.product_id, p.product_name, p.category,
       s.on_hand, s.reserved, (s.on_hand - s.reserved) AS available,
       s.reorder_point, s.reorder_qty, s.supplier_id
FROM product_stock s JOIN products p USING (product_id)
WHERE (s.on_hand - s.reserved) <= s.reorder_point;

-- 2) Stock value at cost, per category
CREATE VIEW v_inventory_value AS
SELECT p.category, SUM(s.on_hand) AS units, SUM(s.on_hand * p.cogs) AS value_at_cost
FROM product_stock s JOIN products p USING (product_id)
GROUP BY p.category;

-- 3) Units sold in the 90 days ending at the LAST order date in the data
--    (the dataset is historical, so "today" would give empty results)
CREATE VIEW v_demand_90d AS
SELECT oi.product_id, SUM(oi.quantity) AS units_90d
FROM order_items oi JOIN orders o USING (order_id)
WHERE o.order_status <> 'cancelled'
  AND o.order_date > DATE_SUB((SELECT MAX(order_date) FROM orders), INTERVAL 90 DAY)
GROUP BY oi.product_id;

-- 4) Days of supply + sell-through
CREATE VIEW v_days_of_supply AS
SELECT p.product_id, p.product_name, s.on_hand,
       COALESCE(d.units_90d, 0) AS units_90d,
       ROUND(s.on_hand / NULLIF(COALESCE(d.units_90d,0) / 90, 0), 1) AS days_of_supply,
       ROUND(COALESCE(d.units_90d,0) / NULLIF(COALESCE(d.units_90d,0) + s.on_hand, 0), 3) AS sell_through
FROM product_stock s
JOIN products p USING (product_id)
LEFT JOIN v_demand_90d d USING (product_id);

-- Trigger and stored procedure are created by scripts/create_routines.py
-- (no DELIMITER needed, so no client/line-ending problems).
