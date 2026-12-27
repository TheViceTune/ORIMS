
# Online Retail Inventory and Order Management System (ORIMS)

## 1. Brief Description

Many small and mid-size online fashion and outdoor retailers in Vietnam still track inventory, orders, and returns across fragmented spreadsheets and disparate platform dashboards. Stock counts drift rapidly, garments span multiple sizing and color variants, orders undergo cancellation or post-delivery return cycles, overlapping discount rules cause pricing discrepancies, and operational staff struggle to maintain visibility over real-time available stock and supplier replenishment lead times.

**ORIMS** is a unified inventory, purchasing, and order fulfillment management system built on a relational database architecture. It integrates master product catalogs, customer profiles, supplier contracts, purchase orders, customer orders, payment verification, tracked shipments, inspected returns, promotional discount rules, multi-state stock tracking, and user audit logging into a single cohesive system. 

The platform guarantees data integrity through transactional stock reservations, tracks complete audit and status histories, handles high-concurrency race conditions (such as simultaneous checkouts and duplicate return submissions), and enforces role-based operational workflows across sales, warehouse, management, and administrative personnel.

---

## 2. Functional Requirements

- **Product & Category Management:** Create, view, update, and soft-deactivate products and categories. Store attributes including SKU, category, segment, size (`S`, `M`, `L`, `XL`), color, selling price, COGS, reorder thresholds, and active status. Enforce integrity checks ensuring unit price strictly exceeds cost.
- **Supplier & Contract Administration:** Maintain supplier contact profiles and supplier contracts (effective dates, payment terms). Surface contracts nearing expiration (within 60 days). Map products to multiple suppliers with unit costs, lead times, and preferred vendor flags. Support bulk onboarding via validated CSV imports.
- **Purchasing & Goods Receipt:** Generate multi-item purchase orders against active suppliers with valid contracts. Manage lifecycle states: `draft` $\to$ `ordered` $\to$ `partially_received` / `received` / `cancelled`. Support line-by-line partial receiving and one-click full receipt via stored procedures, atomically updating on-hand stock and ledger logs.
- **Order Lifecycle & Stock Reservation:** Process customer orders across a strict state machine: `created` $\to$ `paid` $\to$ `shipped` $\to$ `delivered` (or `cancelled`). 
  - On order creation, verify stock availability, apply active promotional discounts server-side, reserve stock, and open a pending payment record.
  - On cancellation, automatically release reserved stock back to available inventory.
  - On shipment, transition reserved units into confirmed sales and deduct stock on hand.
- **Payments & Logistics:** Track payments per order (payment method, amount, status, installment count). Track logistics per order (carrier, tracking code, shipping fee, departure date, delivery timestamp).
- **Inspected Returns Workflow:** Register customer return requests against delivered items, strictly capping quantities to units delivered minus units already returned. Warehouse staff inspect items with explicit dispositions (`restock`, `damaged`, or `discard`); items marked for restocking atomically replenish on-hand stock. Calculate and issue refunds accordingly.
- **Promotions Engine:** Create and evaluate targeted promotions (percentage or fixed discount, validity window, minimum order threshold, category restrictions, stackability rules). Evaluate and apply discounts deterministically on the server at order creation.
- **Inventory Control & Ledger Tracking:** Maintain real-time stock balances (`on_hand`, `reserved`, `available = on_hand - reserved`). Log every stock change to an append-only inventory movement ledger (`receipt`, `reserve`, `release`, `sale`, `return`, `adjustment`). Support manual inventory adjustments with recorded business reasons.
- **Reporting & Business Intelligence:** Provide operational dashboards (revenue, pending orders, low stock, expiring contracts) and detailed analytical reports (monthly sales trends, top-performing products, return rates by reason, monthly inventory snapshots, category inventory valuation, and days of supply).

---

## 3. Non-Functional Requirements & Engineering Guarantees

- **Transactional Consistency:** Every API operation runs within a single database transaction (`READ COMMITTED` isolation). If any step or validation fails, the entire transaction rolls back cleanly, preventing orphan records or partial stock adjustments.
- **Relational Integrity & Schema Constraints:** Enforce domain rules directly within MySQL using primary keys, foreign keys, and `CHECK` constraints (e.g., non-negative quantities, `reserved <= on_hand`, `price > cost`, and end dates after start dates).
- **Concurrency & Race Condition Control:**
  - **Pessimistic Row Locking (`SELECT ... FOR UPDATE`):** Critical checkout, status transition, payment, and receiving workflows lock affected rows to eliminate overselling and double-processing under high concurrent traffic.
  - **Deadlock Prevention:** All multi-row update operations lock product records in strictly ascending primary key order.
  - **Optimistic Concurrency Control:** Master entities (`products`, `customers`, `suppliers`) maintain a numeric `version` column. Concurrent update attempts with stale version numbers are rejected with an HTTP `409 Conflict`.
  - **Atomic Sequencing:** Text IDs (e.g., `RET-000001`, `PROMO-0001`) are generated via an atomic counter table (`id_sequences`), avoiding duplicate identifiers under high load.
- **Role-Based Access Control (RBAC):** Passwords hashed using `bcrypt`. Authentication via signed JWT tokens (120-minute expiry). Roles (`admin`, `manager`, `warehouse`, `sales`) are evaluated dynamically per request against database state.
- **Comprehensive Audit Trail:** All mutation endpoints call a structured audit logger writing user, action, target entity, record ID, and JSON snapshots of old and new data. A database trigger (`trg_products_price_audit`) guarantees product price and cost modifications are captured even when initiated outside the API.
- **Single-Command Containerized Deployment:** Fully orchestrated using Docker Compose for turnkey local setup and reproducible testing environments.

---

## 4. Tech Stack

- **Relational Database:** MySQL 8.0 (Normalized schema, foreign keys, check constraints, stored procedures `sp_receive_po` and `sp_adjust_stock`, trigger `trg_products_price_audit`, analytical views)
- **Backend API:** Python 3.12, FastAPI, SQLAlchemy (Core / raw SQL execution), PyMySQL, Pydantic (validation and serialization)
- **Frontend SPA:** React 18, React Router 6, Vite 5, Tailwind CSS
- **Testing Suite:** Pytest (integration tests covering concurrency, transactional rollbacks, and role boundaries)
- **DevOps & Infrastructure:** Docker, Docker Compose

---

## 5. System Architecture & Core Entities

### 5.1 Architecture Overview

```
                      +-----------------------------+
                      |   React 18 SPA (Vite)       |
                      |   Port 5173 (Role-based UI) |
                      +--------------+--------------+
                                     |  HTTP / JSON + Bearer Token
                                     v
                      +-----------------------------+
                      |   FastAPI REST Service      |
                      |   Port 8000 (Auth, RBAC,    |
                      |   Concurrency, Business)    |
                      +--------------+--------------+
                                     |  Per-request Tx / Raw SQL
                                     v
                      +-----------------------------+
                      |   MySQL 8.0 Database        |
                      |   Port 3307:3306 (Engine)   |
                      |   - Constraints & Triggers  |
                      |   - Stored Procedures       |
                      |   - Analytical Views        |
                      +-----------------------------+
```

### 5.2 Database Entities & Relationships

| Table | Primary Key | Description & Domain Rules |
| --- | --- | --- |
| `geography` | `zip` | Reference geography lookup (city, region, district). |
| `categories` | `category_id` | Unique category definitions. |
| `products` | `product_id` | Master catalog. Unique SKU, size constrained to S/M/L/XL, check constraint `cost < price`, optimistic locking `version` column. |
| `customers` | `customer_id` | Customer directory with soft deactivation (`is_active`) and `version` tracking. |
| `promotions` | `promo_id` | Discount rules (`PROMO-xxxx`). Percentage or fixed discount, validity period, optional category limit. |
| `orders` | `order_id` | Customer order headers. Status: `created`, `paid`, `shipped`, `delivered`, `cancelled`, `returned`. |
| `order_items` | `order_item_id` | Order line items storing executed unit price, promotional discount, and promo reference. |
| `payments` | `order_id` | Payment details per order (method, value, status: `pending`, `paid`, `refunded`, `partially_refunded`). |
| `shipments` | `order_id` | Logistics tracking (carrier, tracking number, ship date, delivery date, status). |
| `returns` | `return_id` | Return requests (`RET-xxxx`). Reason, status, quantity, refund value, and disposition (`restock`, `damaged`, `discard`). |
| `suppliers` | `supplier_id` | Active vendor directory with contact details and optimistic locking `version`. |
| `supplier_contracts` | `contract_id` | Valid contract terms per supplier. Enforces `end_date >= start_date`. |
| `supplier_products` | (`supplier_id`, `product_id`) | Vendor price catalog, unit costs, lead times, and preferred vendor designation. |
| `product_stock` | `product_id` | Current inventory positions: `on_hand`, `reserved`, `reorder_point`, `reorder_quantity`. Checks: non-negative counts and `reserved <= on_hand`. |
| `inventory_movements` | `movement_id` | Append-only ledger recording all stock movements (`receipt`, `reserve`, `release`, `sale`, `return`, `adjustment`). |
| `inventory_snapshots` | (`snapshot_date`, `product_id`) | Historical monthly stock metrics (days of supply, fill rates, sell-through). |
| `purchase_orders` | `po_id` | PO headers tracking procurement from suppliers. Status: `draft`, `ordered`, `partially_received`, `received`, `cancelled`. |
| `purchase_order_items` | (`po_id`, `product_id`) | PO line items recording ordered and received unit counts and negotiated unit cost. |
| `order_status_history` | `history_id` | Audit tracking of state changes across order lifecycles. |
| `users` | `user_id` | System user accounts, role definitions (`admin`, `manager`, `warehouse`, `sales`), and bcrypt hashes. |
| `audit_log` | `audit_id` | System-wide audit log storing user, action, target entity, record ID, and JSON delta payloads. |
| `id_sequences` | `name` | Atomic sequence counters for text IDs (`return`, `promotion`). |
| `reviews` | `review_id` | Customer product reviews, with ratings from 1 to 5. |
| `sales` | `sale_date` | Daily sales aggregates from the dataset. |
| `web_traffic` | None | Web traffic data, created from its CSV by `load_csv.py`. |

### 5.3 Stored Routines, Triggers, and Views

- **Trigger (`trg_products_price_audit`):** Automatically executes after any product update. If `price` or `cost` is modified, it logs an `UPDATE_PRICE` entry to `audit_log` with the initiating user captured via `@app_user_id`.
- **Stored Procedure (`sp_receive_po(po_id, user_id)`):** Atomically receives all remaining outstanding items of an `ordered` PO in a single transaction, incrementing on-hand stock, generating movement ledger rows, and updating status flags.
- **Stored Procedure (`sp_adjust_stock(product_id, delta, user_id)`):** Adjusts stock, rejects a result below the reserved quantity, and logs the movement.
- **Analytical Views:**
  - `v_low_stock`: Lists products where available stock (`on_hand - reserved`) is at or below the reorder point.
  - `v_inventory_value`: Aggregates total units and cost-basis inventory valuation grouped by product category.
  - `v_demand_90d`: Calculates trailing 90-day demand up to the latest dataset activity date.
  - `v_days_of_supply`: Estimates real-time days of supply and sell-through rates per SKU.
  - `v_sales_daily`, `v_sales_monthly`, `v_sales_annual`: Orders, units and revenue per period, with running totals, change and moving averages.

---

## 6. Role-Based Access Control (RBAC) Matrix

System actions are strictly authenticated and authorized by role:

| Feature Area | Admin | Manager | Warehouse | Sales |
| --- | :---: | :---: | :---: | :---: |
| **View Dashboard, Products & Stock** | Yes | Yes | Yes | Yes |
| **Manage Catalog (Products, Categories, Promos)** | Yes | Yes | - | - |
| **Manage Customers (Create, Edit, Deactivate)** | Yes | Yes | - | Yes |
| **Create Orders & Record Payments** | Yes | Yes | - | Yes |
| **Order Status Transitions (Ship, Mark Delivered)** | Yes | Yes | Yes | Yes |
| **Mark an Order as Paid** | Yes | Yes | - | Yes |
| **Log Return Requests** | Yes | Yes | Yes | Yes |
| **Inspect / Reject Returns (Stock Restoring)** | Yes | Yes | Yes | - |
| **Manage Suppliers, Contracts & CSV Imports** | Yes | Yes | View only | - |
| **Purchasing (Create, Place, Receive POs)** | Yes | Yes | Yes | - |
| **Stock Adjustments & Reorder Configurations** | Yes | Yes | Yes | - |
| **Business Intelligence Reports & Data Explorer** | Yes | Yes | - | - |
| **User Administration & System Audit Logs** | Yes | - | - | - |

---

## 7. Project Setup & Quickstart

### Prerequisites
- [Docker](https://www.docker.com/) and Docker Compose
- [Node.js](https://nodejs.org/) (v18+)

### Step-by-Step Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/TheViceTune/ORIMS.git
   cd ORIMS
   ```

2. **Add Seed Data:**
   Download the [dataset](https://drive.google.com/file/d/179D0WbLcXvNC2aXg9mA0YtRRgGz5bYsm/view?usp=drive_link) and copy these CSV files into the `data/` directory in the project root: `geography`, `products`, `customers`, `promotions`, `orders`, `order_items`, `payments`, `shipments`, `returns`, `reviews`, `sales`, `inventory` and `web_traffic`.

3. **Start Core Services via Docker:**
   ```bash
   docker compose up -d --build
   ```
   *This starts MySQL (port `3307` host $\to$ `3306` container) and the FastAPI backend (port `8000`).*

4. **Load the Dataset** (schema migrations, the trigger and the stored procedure run automatically when the API starts). Re-running this replaces the loaded tables:
   ```bash
   # Run validation pre-flight and import baseline CSV data
   docker compose exec api python /scripts/load_csv.py

   ```

5. **Initialize Administrator Account:**
   ```bash
   docker compose exec api python /scripts/create_admin.py admin admin123
   ```

6. **Start Frontend Development Server:**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

7. **Access Applications:**
   - **Web UI:** `http://localhost:5173`
   - **Interactive API Documentation:** `http://localhost:8000/docs`
   - **API Health Check:** `http://localhost:8000/health`

---

## Database security and statistics

- **MySQL accounts** (`scripts/setup_security.py`, run when the API starts): `orims_app` (used by the API), `orims_admin`, `orims_manager`, `orims_warehouse`, `orims_sales`, each through a role with least-privilege grants. Demo passwords are `<name>_pw`. Example: `docker compose exec db mysql -uorims_sales -psales_pw orims`
- **Passwords:** bcrypt hash, stored encrypted with MySQL `AES_ENCRYPT` (`DB_ENCRYPTION_KEY`). Changing the key locks existing users out until `create_admin.py` resets them.
- **Stored procedures:** `sp_receive_po`, `sp_adjust_stock`
- **Window functions:** views `v_sales_daily`, `v_sales_monthly`, `v_sales_annual`, shown on the Reports page

---

## 8. Verification & Automated Testing

The backend includes a comprehensive automated test suite testing concurrency control, transaction isolation, security barriers, and business constraints:

```bash
docker compose exec api pytest -v
```

Tests build their own database (`orims_test`) with made-up data, so no CSV files are needed and your real data is not touched. See `MANUAL_CHECKLIST.md` for the checks to do by hand.

### Test Suite Coverage
- `test_api.py`: authentication, overselling, order lifecycle, promotions, PO receiving, price audit, CSV import.
- `test_business_rules.py`: payment and refund limits, promotion values, stock and input validation.
- `test_permissions.py`: the role matrix in section 6, checked against the API.
- `test_propagation.py`: renamed records show everywhere, and old order prices do not change.
- `test_conflicts.py`, `test_concurrency.py`: stale or simultaneous edits and returns, deadlock-free receiving.
- `test_requirements.py`: refused database actions, encrypted passwords, the stock procedure and period reports.
- `test_crud.py`: create and update of products, customers, suppliers and orders.
- `test_checklist.py`, `test_frontend_todo.py`, `test_screens.py`: cancel and re-order rules, dashboard and screen behaviour.

---

## 9. Team Members and Project Roles

| Name | Student ID | Core Responsibilities |
| --- | --- | --- |
| **Truong Hoang Bach** | V202300999 | **Relational Database Design & Engineering:** ER diagramming, relational normalization, schema implementation, domain constraints, stored procedures (`sp_receive_po`), triggers (`trg_products_price_audit`), analytical SQL views, and migration scripts. |
| **Tran Minh Khang** | V202301067 | **Backend & Systems Development:** FastAPI architecture, per-request transactional lifecycle, REST routing, business rule implementations, RBAC authorization, pessimistic and optimistic concurrency control, and automated pytest suites. |
| **Tran Binh Minh** | V202301069 | **Frontend & User Experience:** React single-page application design, Vite tooling, UI component library (`ui.jsx`), dynamic role-aware navigation, interactive operational forms, and API integration (`api.js`). |

---

## 10. Project Milestones & Timeline

| Milestone | Target Date | Status |
| --- | --- | :---: |
| Topic Selection, Problem Definition & Team Registration | Dec 13, 2026 | Completed |
| Peer Review of Project Proposals | Dec 18, 2026 | Completed |
| Conceptual Modeling & Relational Schema Normalization | Dec 23, 2026 | Completed |
| Database Implementation, Constraints & Architecture Document | Dec 25, 2026 | Completed |
| Triggers, Stored Procedures, API Routers, Frontend & Concurrency Control | Dec 26, 2026 | Completed |
| End-to-End Testing, Concurrency Verification, Documentation & Final Defense | Dec 27–28, 2026 | In Progress |
