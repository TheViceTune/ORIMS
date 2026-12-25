# ORIMS: Setup, Frontend and Screen Guide (v2)

## 1. One-time setup (existing project or new)
```powershell
docker compose up -d --build
docker compose exec api python /scripts/create_routines.py     # trigger + stored procedure
docker compose exec api python /scripts/migrate_v2.py          # NEW: adds the tables/columns the proposal needs (safe to repeat)
docker compose exec api python /scripts/load_csv.py            # skip if your data is already loaded
docker compose exec api python /scripts/create_admin.py admin admin123
docker compose exec api pytest -q                              # optional: uses its own test database
```
`migrate_v2.py` works on your existing database: it keeps your loaded data. It adds categories, customer/supplier details,
payment/shipment/return status columns, supplier contracts, supplier-product mapping, order status history, monthly inventory snapshots
and the new roles (warehouse, sales). `load_csv.py` also loads `inventory.csv` into the snapshot table if you have it.

## 2. Start the frontend
```powershell
cd frontend
npm install
npm run dev          # http://localhost:5173  (login: admin / admin123)
```

## 3. Roles (create users in "Users & Audit")
| Role | Sees |
|---|---|
| admin | everything, including Users & Audit |
| manager | everything except Users & Audit |
| warehouse | Dashboard, Products (read), Orders, Shipments, Returns, Suppliers, Purchasing, Inventory |
| sales | Dashboard, Products (read), Customers, Orders, Payments, Shipments, Returns |

The API enforces the same rules, so hiding a button is not the only protection (a forbidden call returns 403).

## 4. Screens → proposal §4.1
| Screen | What you can do |
|---|---|
| **Dashboard** | revenue/orders KPIs, open orders, low-stock SKUs, pending returns, expiring supplier contracts |
| **Products** | search/filter, create, edit, deactivate/activate (image upload is not included: it needs the MinIO service) |
| **Categories** | create, rename (updates products), delete (blocked if in use), product counts |
| **Customers** | search, create, deactivate, purchase history |
| **Orders** | filters; create order (server prices, promo discounts, stock reserved); detail with items, payment, shipment, returns, timeline; record payment, ship, deliver, cancel, register return |
| **Payments** | list/filter, record payment |
| **Shipments** | list/filter, create shipment (carrier, tracking, fee), mark delivered |
| **Returns** | register, inspect with disposition (restock / damaged / discard), reject; refund and order status updated |
| **Promotions** | create/edit, date range, percentage or fixed, category, "active today" filter |
| **Suppliers** | directory (create/edit/deactivate), contracts with expiry warnings, supplier-product mapping, CSV import (insert_only / upsert) |
| **Purchasing** | create PO (suggested costs from the supplier mapping, needs an active contract), place, cancel, partial or full receipt, "receive everything" via the stored procedure |
| **Inventory** | stock by SKU with reorder status, adjust, reorder settings, movement history, monthly snapshots |
| **Reports** | sales trend, top products, stock-out and sell-through, days of supply, inventory value, returns by reason |
| **Data explorer** | every table and view with live row counts, search, sort, paging, CSV download |
| **Users & Audit** | create users, change role, enable/disable, reset password; audit search with old/new values |

## 5. How to see your data (no frontend work needed)
Open **Data explorer**: the left list shows every table with its row count. A table showing 0 means its CSV was not loaded.
Click a table to browse it; type in the search box to filter on any column; click a column title to sort; **Download CSV** exports the view.

## 6. Demo script
1. Data explorer: show all tables loaded (row counts).
2. Dashboard → Inventory (status "At/below reorder point") → Purchasing → new PO for that product → Place → open it → enter a partial quantity → Record received quantities (status becomes partially_received) → receive the rest.
3. Promotions: create "10% off" valid today. Orders → New order with that promo ID → total shows the discount.
4. Open the order → Record payment → Create shipment → Mark delivered → Register return → Returns page → Restock. The order becomes `returned`; Inventory shows stock restored.
5. Try to order more than the stock: the red INSUFFICIENT_STOCK message appears and nothing changes.
6. Products → edit a price. Users & Audit → Audit log shows UPDATE_PRICE written by the database trigger, with old and new values.
7. Log in as a `sales` user: no Purchasing, Inventory or Reports links.

## 7. Notes and known limits (say these openly)
- Promotion `percentage` values: 10 means 10 %. Values ≤ 1 are treated as fractions (0.1 = 10 %), because the dataset format is unknown.
- Dataset promotions are probably from past years, so none is "active today": create a current one to demo discounts.
- `payments` and `shipments` stay one row per order (shared primary key from your ERD). Recording payment again overwrites it.
- Not included: product image upload (MinIO), Redis caching, promotion stacking and minimum-order rules, refresh tokens.
- Historical orders have no status history; the timeline fills in for orders created in the system.
