# ORIMS – Project Documentation

*Online Retail Inventory Management System. A living reference for the report: it describes what the system is and what each function does, and it is edited in place whenever the system changes (it is not a change log).*

## 1. How to use this document

- Each section describes the **current** state. When a change is made, edit the matching section instead of appending a note.
- Section 6 (Functions) is organised by capability, such as access control or concurrency control. A new capability gets its own subsection.
- Section 11 lists known limitations. Remove an item when it is fixed.
- Update rule of thumb: a new table or column goes in Section 4, a new endpoint in Section 5, a new screen in Section 7, and a new rule or behaviour in Section 6.

## 2. Overview

ORIMS manages the full life of products and stock for an online store: catalogue, customers, orders, payments, shipments, returns, suppliers, purchase orders and stock levels. The database is seeded from an e-commerce dataset (CSV files) and extended with inventory and purchasing tables.

The project has three parts:

| Part | Role | Technology |
| --- | --- | --- |
| Relational database | Stores all data and enforces integrity (keys, checks, views, one trigger, one stored procedure) | MySQL 8.0 |
| Backend | REST API that applies business rules, access control and concurrency control | Python 3.12, FastAPI, SQLAlchemy (raw SQL), PyMySQL |
| Frontend | Single-page web application with role-aware menus and forms | React 18, React Router 6, Vite 5 |

The database and API run in Docker. The frontend runs locally with Node (`npm run dev`).

## 3. Architecture and repository layout

**Request flow:** browser (React, port 5173) sends HTTP and JSON with a bearer token to the API (FastAPI, port 8000), which runs SQL against MySQL (host port 3307, container port 3306).

**One transaction per request.** Each API call opens one database transaction. It commits if the request succeeds and rolls back if anything raises an error, so a failed request never leaves partial changes.

| Path | Contents |
| --- | --- |
| `docker-compose.yml` | Services: `db` (MySQL), `api` (FastAPI with live reload); optional `redis` and `minio` under the `extras` profile (unused) |
| `db/init/01_schema.sql` | Base tables. Runs only the first time the database container starts |
| `db/init/02_views_triggers_procs.sql` | Four views. Same first-start rule |
| `scripts/migrate_v2.py` | Idempotent upgrade: extra columns, new tables, seed data. Safe to run repeatedly |
| `scripts/create_routines.py` | Creates the trigger and the stored procedure |
| `scripts/load_csv.py` | Loads the CSV dataset (with a pre-flight check) |
| `scripts/seed_synthetic.py` | Fills empty contact fields with demo data and adds 12 demo suppliers |
| `scripts/create_admin.py` | Creates or resets an admin user |
| `backend/app/main.py` | App entry point, CORS, router registration, `/health` |
| `backend/app/security.py` | Passwords, tokens, role checks |
| `backend/app/db.py` | Engine, per-request transaction, query helpers, audit helper |
| `backend/app/ids.py` | Generator for text IDs such as `RET-000001` |
| `backend/app/routers/` | One module per business area (Section 5) |
| `backend/tests/` | Automated tests (Section 9) |
| `MANUAL_CHECKLIST.md` | Checks to do by hand |
| `frontend/src/` | `App.jsx` (routes), `perms.js` (menu visibility), `api.js` (HTTP client), `ui.jsx` (shared components), `pages/` (screens) |
| `GUIDE.md`, `FRONTEND_GUIDE.md` | Original setup notes |

## 4. Database design

### 4.1 Tables

| Table | Purpose | Key | Notes |
| --- | --- | --- | --- |
| `geography` | ZIP code, city, region, district | `zip` | Reference data |
| `products` | Catalogue | `product_id` (auto) | Check: cost below price. Size limited to S/M/L/XL. Adds `sku` (unique), `is_active`, `version` |
| `customers` | Customers | `customer_id` (auto) | Adds name, phone, email, `is_active`, `version` |
| `promotions` | Discount rules | `promo_id` (text, `PROMO-0001`) | Type percentage or fixed; date range; optional category; `is_active` on/off switch |
| `orders` | Order header | `order_id` (auto) | Status: created, paid, shipped, delivered, cancelled, returned. Adds `employee_id` |
| `order_items` | Order lines | `order_item_id` | Price after discount, discount amount, optional promo |
| `payments` | One payment per order | `order_id` | Adds `payment_status`, `paid_at` |
| `shipments` | One shipment per order | `order_id` | Adds carrier, tracking number, `shipment_status` |
| `returns` | Return requests | `return_id` (text, `RET-000001`) | Adds `return_status`, `disposition`, `employee_id` |
| `reviews`, `sales` | Dataset tables (reviews, daily revenue) | review id, date | Loaded and browsable; not used by business logic |
| `suppliers` | Suppliers | `supplier_id` (auto) | Adds phone, address, `is_active`, `version` |
| `supplier_contracts` | Contract periods per supplier | `contract_id` | End date must not precede start date |
| `supplier_products` | Which supplier sells which product, at what cost, lead time, minimum order | (`supplier_id`, `product_id`) | One supplier can be preferred |
| `product_stock` | Current stock per product | `product_id` | `on_hand`, `reserved`, reorder point and quantity. Checks: both non-negative, reserved not above on-hand |
| `inventory_movements` | Append-only stock ledger | `movement_id` | Types: receipt, reserve, release, sale, return, adjustment |
| `inventory_snapshots` | Monthly stock dataset | (`snapshot_date`, `product_id`) | Used by monthly inventory report |
| `purchase_orders` | PO header | `po_id` (auto) | Status: draft, ordered, partially_received, received, cancelled |
| `purchase_order_items` | PO lines | (`po_id`, `product_id`) | Ordered and received quantities, unit cost |
| `categories` | Managed category list | `category_id` | Name is unique |
| `order_status_history` | Every status change of an order | `history_id` | Who and when |
| `users` | Application accounts | `user_id` | Roles: admin, manager, warehouse, sales (staff is legacy). Password stored as a bcrypt hash. `is_active` flag |
| `audit_log` | Who changed what | `audit_id` | Old and new values stored as JSON |
| `id_sequences` | Counters for text IDs | `name` | Used by returns and promotions |
| `web_traffic` | Extra dataset | created from CSV | Browsable only |

### 4.2 Views

- `v_low_stock`: products whose available stock (on-hand minus reserved) is at or below the reorder point.
- `v_inventory_value`: units and value at cost per category.
- `v_demand_90d`: units sold in the 90 days up to the latest order date in the data (the dataset is historical, so today’s date would return nothing).
- `v_days_of_supply`: days of supply and sell-through per product.

### 4.3 Trigger and stored procedure

- **`trg_products_price_audit`** fires after a product update. If price or cost changed, it writes an `UPDATE_PRICE` row to `audit_log`, recording the user through the session variable `@app_user_id` that the API sets on every request.
- **`sp_receive_po(po_id, user_id)`** receives every remaining unit of a purchase order in one transaction: locks the PO, records receipt movements, raises stock, marks lines and PO as received. It only accepts POs in status `ordered`.

### 4.4 ID conventions

Most tables use auto-increment numbers. Returns and promotions keep text IDs from the dataset (`RET-051504`, `PROMO-0050`). New ones are generated by the API from the `id_sequences` counter table, so two simultaneous requests can never receive the same ID.

### 4.5 How the schema evolves

The SQL in `db/init` runs only when the database is first created. Every later change goes into `scripts/migrate_v2.py` (idempotent), then is applied automatically when the API container starts (or with `docker compose exec api python /scripts/migrate_v2.py`). The API container then runs `create_routines.py` and `seed_synthetic.py`. Resetting everything (`docker compose down -v`) deletes the database.

## 5. Backend API

Interactive documentation is served at `http://localhost:8000/docs`. Paged list endpoints return `{rows, total}` with `limit` and `offset`.

- Orders, products and customers can be searched by the codes shown on screen (`ORD-0001`, `P0001`, `C0001`).
- Product search also matches the category, and product responses include `supplier`.
- `GET /customers` accepts `active=1` and includes `total_orders`, `total_spent` and `last_purchase`.

| Area (module) | Main endpoints |
| --- | --- |
| Authentication (`auth`) | `POST /auth/login`, `GET /auth/me`, `POST /auth/users` |
| Users and audit (`admin`) | `GET/PATCH /users`, `GET /audit` |
| Data explorer (`admin`) | `GET /data/tables`, `GET /data/{table}`, `GET /data/{table}/csv` |
| Products | `GET /products`, `GET/PUT/PATCH /products/{id}`, `POST /products` |
| Categories | `GET/POST /categories`, `PATCH/DELETE /categories/{id}` |
| Customers | `GET/POST /customers`, `GET/PUT/PATCH /customers/{id}`, `PATCH /customers/{id}/active`, `GET /geography` |
| Promotions | `GET/POST /promotions`, `PUT /promotions/{id}`, `PATCH /promotions/{id}/active` |
| Orders | `GET/POST /orders`, `GET/PUT/PATCH /orders/{id}`, `PATCH /orders/{id}/status`, `POST /orders/{id}/payments`, `/shipments`, `/returns` |
| Payments, shipments, returns | `GET /payments`, `GET /shipments`, `POST /shipments/{order}/deliver`, `GET /returns`, `POST /returns/{id}/inspect`, `/reject` |
| Suppliers | `/suppliers`, `/suppliers/{id}/contracts`, `/suppliers/{id}/products`, `/supplier-contracts/expiring`, `POST /imports/{kind}` |
| Purchase orders | `GET/POST /purchase-orders`, `/place`, `/cancel`, `/receive`, `/receive-all` |
| Inventory | `GET /inventory`, `/inventory/low-stock`, `/inventory/movements`, `POST /inventory/adjustments`, `PATCH /inventory/{id}/reorder` |
| Reports | `/reports/dashboard`, `/sales-trend`, `/top-products`, `/returns-summary`, `/monthly-inventory`, `/inventory-value`, `/days-of-supply`, `/top-customers`, `/by-supplier` |

## 6. Functions

### 6.1 Authentication

Users sign in with username and password. Passwords are stored as bcrypt hashes. A successful login returns a signed token (JWT, valid for 120 minutes) that the frontend sends on every request. On each request the API re-reads the user from the database, so disabling an account or changing a role takes effect immediately, and rejects tokens of users who no longer exist or are disabled.

### 6.2 Access control (role-based)

Four roles are in use. **Admin** can do everything. Rules are enforced in the API (the authoritative check) and mirrored in the frontend menu (convenience only).

| Capability | Roles allowed (admin always included) |
| --- | --- |
| View products, categories, customers, promotions, orders, stock levels, dashboard | any signed-in user |
| Create and edit products, categories, promotions; manage suppliers, contracts, supplier-product mapping, CSV imports | manager |
| Create and edit customers, deactivate customers, create orders, record payments | sales, manager |
| Change order status, ship, mark delivered | sales, warehouse, manager |
| Mark an order as paid | sales, manager |
| View payments | sales, manager |
| View shipments | warehouse, sales, manager |
| Register and view returns | warehouse, sales, manager |
| Inspect or reject returns | warehouse, manager |
| View suppliers; create, place, cancel and receive purchase orders; stock adjustments, movements, reorder settings | warehouse, manager (suppliers view: manager, warehouse) |
| Reports (except dashboard), data explorer | manager |
| Manage users, read audit log (also through the data explorer) | admin only |

An administrator cannot disable or demote their own account. Roles are changed through the API (`PATCH /users`), as the Users and Audit screen is not in the current menu.

### 6.3 Concurrency control

Goal: two people working at the same moment must never corrupt stock, double-process a return or silently overwrite each other.

| Mechanism | Where it applies | Effect |
| --- | --- | --- |
| Row locks (`SELECT ... FOR UPDATE`) | Creating orders, status changes, payments, returns, stock adjustments, PO receipts | The second request waits, then sees the first one’s result. Two buyers cannot take the last unit |
| `READ COMMITTED` isolation | All requests | After waiting for a lock, a request reads committed data, so the units already returned are counted correctly |
| Consistent lock order | Order creation, shipping, cancelling and PO receipt lock products in ascending ID order | Prevents deadlocks between simultaneous requests |
| Optimistic locking (`version` column) | Product, supplier, and customer edits | The form sends the version it loaded. If someone saved in between, the API answers 409 and the user must reload. Requests without a version are still accepted |
| Atomic counters (`id_sequences`) | New return and promotion IDs | No duplicate IDs under load |
| Conditional status updates | PO place and cancel | Only moves from an allowed previous status |

Tests for these rules are in Section 9.

### 6.4 Order lifecycle and stock reservation

1. **Create order.** Locks the products, checks the customer and product are active and enough stock is available (on-hand minus reserved), applies promotions server-side, stores lines, **reserves** stock, writes a ledger movement and a pending payment.
2. **Pay.** A payment must equal the order total. It moves the order from created to paid.
3. **Ship.** Allowed only after payment. On-hand and reserved both decrease (a `sale` movement) and a shipment record is created.
4. **Deliver.** Marks the shipment delivered.
5. **Cancel.** Allowed from created or paid. Releases the reservation and cancels or refunds the payment.

A cancelled order cannot be re-activated: ordering again creates a new order and checks stock again. Stock is reserved at order time and leaves `on_hand` only at shipping. Order creation is one transaction in the API code, not a stored procedure.

Allowed transitions: created to paid or cancelled; paid to shipped or cancelled; shipped to delivered. Every change is stored in `order_status_history`. Prices are always taken from the product table on the server.

### 6.5 Promotions and pricing

A promotion has a type (percentage or fixed), a value, a date range and an optional category. When an order line uses a promo, the API checks that it exists, is switched on, is inside its dates and matches the product category, then computes the discount (never more than the line total). The discounted unit price is rounded first, so order and payment totals always match. A percentage entered through the API must be more than 1 and at most 100, because values up to 1 in the dataset are read as fractions. Creating a promotion requires manager rights and a valid date range. A manager can switch a promotion off and on without changing its dates; an expired promotion needs a new end date to work again.

### 6.6 Returns

Only delivered orders can have returns. A return is limited to the units not already returned (rejected returns do not count), and the refund cannot exceed what was paid for those units. Warehouse staff then **inspect** it with a disposition: restock (stock increases and a movement is logged), damaged or discard (no stock change). The refund is recorded, the payment becomes refunded or partially refunded, and when all units are returned the order becomes returned. A request can also be rejected.

### 6.7 Purchasing and receiving

A PO is created for an active supplier that has an active contract. Lines cannot repeat a product. Status flow: draft, ordered (place), partially\_received or received, or cancelled. **Receive** accepts partial quantities per line (never more than outstanding) and updates stock and the ledger in one transaction. **Receive all** uses the stored procedure for POs still in status ordered.

### 6.8 Inventory control

Stock is kept per product with a reorder point and reorder quantity. Every change is also written to the append-only ledger (`inventory_movements`). Manual adjustments require a reason and cannot reduce on-hand below the reserved quantity. Low stock is derived from the `v_low_stock` view.

### 6.9 Supplier management and CSV import

Suppliers have contracts (with an expiring-soon list, 60 days by default) and a mapping to the products they supply. Managers can import suppliers, contracts and supplier-product mappings from CSV in insert-only or upsert mode; each row is validated, bad rows are reported with their row number and good rows are still saved.

### 6.10 Auditing

Every write action calls an audit helper that stores user, action, table, record ID and old and new values as JSON. Price and cost changes are also captured by the database trigger, so they are logged even if changed outside the API. Admins search the log by table, action, user or record.

### 6.11 Reporting and dashboard

The dashboard shows:

- All-time revenue and counts of orders, products and customers.
- Revenue and orders for the last 30 days, with the % change against the 30 days before.
- Revenue for the latest 12 months that have sales, and the 10 latest orders.
- Pending returns (status `requested`), low-stock items and contracts expiring within 60 days.

Revenue excludes cancelled orders and does not subtract refunds. The 30-day window counts back from the latest order date, because the dataset is historical. One order dated today therefore moves the window away from the historical data.

Manager reports: monthly sales trend, top products, returns by reason, monthly inventory (from the snapshot dataset), inventory value by category, days of supply, top customers and totals by supplier. In the supplier totals each product counts once, under its preferred supplier.

### 6.12 Data explorer

Managers can browse any table or view, search, sort and export to CSV. Table names are checked against the database catalogue, so only real tables are reachable, and password hashes are never shown. The `users` and `audit_log` tables are visible to admins only.

### 6.13 Data loading and migration

`load_csv.py` first checks every CSV against the table definitions (types, required columns) and loads nothing if any problem is found. It then empties and reloads the tables that have a CSV, creates placeholder shipments if no shipment file exists, runs the migration (which marks imported returns without a status as `refunded`) and fills demo data. Missing CSV files are skipped.

The dataset has no contact details and no suppliers. `seed_synthetic.py` fills empty customer and supplier contact fields, and adds 12 suppliers to the 3 starter ones, with contracts and a share of the products. Phone numbers start with 000 and e-mail addresses use example.com.


### 6.14 Record maintenance

Standard master records are created and maintained through dedicated API endpoints with validation, role-based access control, and concurrency protection.

| Record | Creation | Update | Applicable rules | Allowed roles |
| --- | --- | --- | --- | --- |
| **Products** | `POST /products` | `PUT/PATCH /products/{id}` | Unique `sku`; size limited to `S`, `M`, `L`, `XL`; `cost` must be strictly below `price`; optimistic locking conflict check via `version` (HTTP 409 on mismatch, increments on save). | `manager` |
| **Customers** | `POST /customers` | `PUT/PATCH /customers/{id}`, `PATCH /customers/{id}/active` | Requires name and ZIP; soft deactivation via `is_active`; optimistic locking conflict check via `version` (HTTP 409 on mismatch, increments on save). | `sales`, `manager` |
| **Categories** | `POST /categories` | `PATCH/DELETE /categories/{id}` | Category `name` must be unique; deletion rejected while products use it; renaming also updates its products and promotions. | `manager` |
| **Promotions** | `POST /promotions` | `PUT /promotions/{id}`, `PATCH /promotions/{id}/active` | Text ID formatted via atomic `id_sequences` (`PROMO-0001`); type percentage or fixed; date range valid (end date not before start date); optional category binding. | `manager` |

*(Note: Supplier records are similarly maintained under `/suppliers` by `manager` using optimistic locking on `version`, while Orders follow the transactional status workflow).*

## 7. Frontend

| Screen | Route | Visible to | What it does |
| --- | --- | --- | --- |
| Dashboard | `/` | everyone | Figures in 6.11. A recent order opens in Orders |
| Products | `/products` | everyone (add, edit, delete: manager) | Search, add, edit; delete hides the product |
| Customers | `/customers` | sales, manager | Add, edit, delete (hides), order history. An order in the history opens in Orders |
| Orders | `/orders` (`?view=ID` opens one) | sales, warehouse, manager | Create, pay, ship, deliver, cancel, register a return; customer and product details |
| Returns | `/returns` | warehouse, sales, manager | Register, inspect, reject; order and product details |
| Promotions | `/promotions` | manager | Add, edit, switch on or off |
| Reports | `/reports` | manager | Charts and report tables |
| Suppliers | `/suppliers` | manager, warehouse | Add, edit, delete and restore, products, contracts, CSV import |

The pages for Categories, Payments, Shipments, Purchasing, Inventory, Data explorer, and Users and audit exist in the code and their API works, but they are not in the current menu.

Shared pieces: `api.js` (adds the token, handles errors), `ui.jsx` (tables, pager, filters, generic form), `perms.js` (which roles see which screen). Hiding a button or menu item is only a convenience; the API enforces every rule.

## 8. Setup and operation

1. Requirements: Docker Desktop and Node.js.
2. Put the dataset CSV files in `data/` (they are not stored in Git).
3. `docker compose up -d --build`
4. `docker compose exec api python /scripts/load_csv.py`
5. `docker compose exec api python /scripts/create_admin.py admin admin123`
6. `cd frontend`, `npm install`, `npm run dev`, then open `http://localhost:5173`.
7. API documentation: `http://localhost:8000/docs`. Health check: `http://localhost:8000/health`.

The API container runs `migrate_v2.py`, `create_routines.py` and `seed_synthetic.py` on every start, so after pulling new code `docker compose up -d` is enough. To reset to the clean dataset, run `docker compose down -v` (erases the database), then repeat steps 3 to 5; wait until the API documentation page opens before step 4. Step 4 replaces the loaded tables, so do not re-run it on data you want to keep.

## 9. Testing

Run with `docker compose exec api pytest -q`. The tests create a separate `orims_test` database with made-up data each time, so they need no CSV files and do not touch real data. There are 184 tests; inside Docker 183 pass and 1 is skipped (it reads `docker-compose.yml`, which the container cannot see).

| File | Tests | Covers |
| --- | --- | --- |
| `test_api.py` | 11 | Authentication, overselling, order lifecycle, PO receipts, price audit, CSV import, data explorer |
| `test_business_rules.py` | 40 | Payments, refunds, promotions, stock, input validation |
| `test_permissions.py` | 108 | Role matrix checked against the API |
| `test_propagation.py` | 6 | Renames show everywhere; old order prices do not change |
| `test_conflicts.py` | 4 | Stale and simultaneous edits, deadlock-free receipts |
| `test_concurrency.py` | 1 | Simultaneous returns |
| `test_crud.py` | 4 | Create and update of products, customers, suppliers, orders |
| `test_checklist.py` | 4 | Cancel and re-order, double cancel, same-stock orders, dashboard totals |
| `test_frontend_todo.py` | 4 | Fields and filters the screens rely on |
| `test_screens.py` | 2 | Search by on-screen codes, demo suppliers |

Manual checks are listed in `MANUAL_CHECKLIST.md`.

## 10. Security notes

Passwords are hashed with bcrypt. All database queries use bound parameters, and the only dynamic SQL (column lists for updates, table names in the explorer) comes from fixed models or the database catalogue. CORS allows only localhost origins. See Section 11 for what must change before real use.

## 11. Known limitations and open items

- The token secret in `docker-compose.yml` is a placeholder and the sample admin password is weak; both must change before any deployment.
- Promotion edits have no version check, and supplier CSV imports do not raise the version number.
- `receive-all` (stored procedure) does not use the ordered line locking of the normal receive.
- Re-running `load_csv.py` replaces data in every table that has a CSV, including records created in the app.
- After an edit conflict the form keeps the old version, so the user must close and reopen it.
- `staff` remains in the role list for backward compatibility but has no permissions beyond viewing.
- Port 3307 (database) and the default passwords are for development only.
- The Orders screen has no form for editing order details, so that exists only in the API.
- The top customers and supplier totals reports have no screen.
- Seven pages are not in the menu (Section 7).

