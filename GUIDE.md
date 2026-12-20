# ORIMS: Step-by-Step Build Guide

Stack: **MySQL 8 + FastAPI (Python) + Docker Compose**. Databricks is used only for analytics (Step 10).
Every step ends with a **✅ Check** you must pass before moving on.

> Assumption: I have not seen your CSV headers. The schema in `db/init/01_schema.sql` follows your ERD.
> Step 4 prints any column mismatch so you can fix the DDL or the CSV.

---
## Step 0. Prerequisites (15 min)
Install Docker Desktop, Git, VS Code. Unzip this project, then `cd orims`.
Copy your 14 CSV files into `./data/` (names must match tables: `products.csv`, `orders.csv`, ...).

## Step 1. Architecture and Docker (Design doc §2, §10)
File: `docker-compose.yml`. Services:
- `db`: MySQL 8. Runs every `*.sql` in `db/init/` automatically the **first** time it starts.
- `api`: FastAPI. Source is mounted so code changes reload live.
- `redis`, `minio`: optional (`--profile extras`). Skip until the core works.

```bash
docker compose up -d --build
docker compose ps                 # db should be "healthy"
curl http://localhost:8000/health # {"status":"ok"}
```
✅ Check: `/health` works and http://localhost:8000/docs opens.
If you edit the SQL later, reset the DB: `docker compose down -v && docker compose up -d`.

## Step 2. Data model / DDL (Design doc §3. Deadline Dec 25)
File: `db/init/01_schema.sql`. Read it top-down; tables are in dependency order (parents first):
1. Master: `geography, products, customers, promotions`
2. Transactions: `orders, order_items, payments, shipments, returns, reviews, sales`
3. ORIMS extension: `suppliers, product_stock, inventory_movements, purchase_orders, purchase_order_items`
4. Security: `users, audit_log`

Key design decisions to explain in your report:
- **Composite PK** `order_items(order_id, product_id)` is the associative entity.
- **Shared PK** `payments.order_id` / `shipments.order_id` enforce 1:1 / 0..1 with orders.
- **CHECK constraints** (`cogs < price`, `rating 1..5`, `on_hand >= 0`) put business rules in the database.
- **`product_stock` (current state) + `inventory_movements` (append-only ledger)**: you can always explain *why* stock changed.

```bash
docker compose exec db mysql -uorims -porims_pw orims -e "SHOW TABLES;"
```
✅ Check: 20 tables listed. Draw the final ERD to match (add the ORIMS tables to your existing ERD).

## Step 3. Views, trigger, stored procedure (§9, §7)
File: `db/init/02_views_triggers_procs.sql`.

| Object | Purpose |
|---|---|
| `v_low_stock` | products where available <= reorder point |
| `v_inventory_value` | stock value at cost per category |
| `v_demand_90d`, `v_days_of_supply` | demand over the last 90 days of data; days of supply and sell-through |
| `trg_products_price_audit` | writes to `audit_log` on every price/cogs change |
| `sp_receive_po` | receives a PO atomically (stock + ledger + status) |

Why demand is anchored to `MAX(order_date)`: the dataset is historical, so "last 90 days from today" would be empty.

✅ Check: `docker compose exec db mysql -uorims -porims_pw orims -e "SHOW FULL TABLES WHERE Table_type='VIEW'; SHOW TRIGGERS; SHOW PROCEDURE STATUS WHERE Db='orims';"`

## Step 4. Load data (§8)
```bash
docker compose exec api python /scripts/load_csv.py
docker compose exec api python /scripts/create_admin.py admin admin123
```
The loader disables FK checks, loads in dependency order, then creates 3 suppliers and starting stock for each product.
Read the `!` warnings. They list CSV columns not in the table (and the reverse). Fix by editing the DDL
(then `down -v` and restart) or renaming columns in `RENAME` inside the script.

Common problems: `zip` as text instead of int (change the column types), dates in `dd/mm/yyyy` (convert in pandas
with `pd.to_datetime(df[c], dayfirst=True)`), `order_status` casing (normalise with `.str.lower()`).

✅ Check:
```sql
SELECT COUNT(*) FROM orders;  SELECT COUNT(*) FROM product_stock;
SELECT * FROM v_low_stock LIMIT 5;  SELECT * FROM v_days_of_supply LIMIT 5;
```

## Step 5. Backend skeleton + auth (§5, §10)
Files: `backend/app/{config,db,security,main}.py`, `routers/auth.py`.
- `db.get_conn` gives **one transaction per request**: commit on success, rollback on any exception.
- `security.py`: bcrypt password hashing, JWT tokens, and `require_roles('admin','manager')` as a reusable dependency.
- It also runs `SET @app_user_id` so DB triggers know who made the change.

Try it at http://localhost:8000/docs → **Authorize** with `admin / admin123`, or:
```bash
TOKEN=$(curl -s -d "username=admin&password=admin123" localhost:8000/auth/login | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Bearer $TOKEN" localhost:8000/products?limit=3
```
✅ Check: the call returns products with `on_hand`; without a token you get 401.

## Step 6. Products and inventory endpoints (§6)
Files: `routers/products.py`, `routers/inventory.py`.
- Product list supports search, category filter and pagination.
- `PATCH /products/{id}/price` → trigger writes the audit row. Verify: `GET /reports/audit`.
- `POST /inventory/adjust` locks the stock row (`FOR UPDATE`), refuses to go below reserved, writes a movement and an audit row.

✅ Check: change a price, see an `UPDATE_PRICE` row in the audit; adjust stock by -5, see an `adjustment` movement.

## Step 7. Order workflow: the core of the project (§7)
File: `routers/orders.py`. Stock policy, simple and defensible:

| Action | `on_hand` | `reserved` | Movement |
|---|---|---|---|
| Create order | n/a | +qty | `reserve` |
| Ship | -qty | -qty | `sale` |
| Cancel | n/a | -qty | `release` |

Three ideas to mention in your defence:
1. **Pessimistic locking**: `SELECT ... FOR UPDATE` on stock rows stops two customers buying the last item at once.
2. **Sorted lock order** (`ORDER BY product_id`) prevents deadlocks between concurrent orders.
3. **All-or-nothing**: the whole request is one transaction, so a failure on line 3 undoes lines 1 and 2.

✅ Check (run Step 11 tests, or manually): order 2 units → `reserved` +2; ship → `on_hand` -2; ship again → 409.

## Step 8. Purchase orders and supplier restock (§7)
File: `routers/purchase_orders.py` and `sp_receive_po` in SQL.
Flow: `POST /purchase-orders` (draft) → `POST /{id}/place` (ordered) → `POST /{id}/receive` (stock goes up).
Receiving twice returns 409 because the procedure checks the status inside the transaction.

✅ Check: take a product from `/inventory/low-stock`, create a PO for it, place, receive; stock rises and
a `receipt` movement exists; the product leaves `v_low_stock` once available > reorder point.

## Step 9. Reports/KPIs (§9)
File: `routers/reports.py`. Metrics and definitions to write in the report:
- **Days of supply** = on_hand ÷ (units sold in last 90 days ÷ 90)
- **Sell-through** = units sold ÷ (units sold + on_hand)
- **Inventory value** = Σ on_hand × cogs
- **Reorder flag** = available ≤ reorder_point

## Step 10. Databricks (optional analytics layer)
Why not as the main DB: Delta tables don't enforce PK/FK, have no row locks (`FOR UPDATE`) and no triggers. This is the
part your order workflow depends on.
Use it for dashboards instead:
1. Export views: `docker compose exec db mysql -uorims -porims_pw orims -e "SELECT * FROM v_days_of_supply" -B > dos.tsv`
2. Upload the file to a Databricks workspace (Catalog → Create table, or a Volume).
3. In a notebook:
```python
df = spark.read.option("header", True).option("sep", "\t").csv("/Volumes/main/orims/raw/dos.tsv")
df.write.mode("overwrite").saveAsTable("main.orims.days_of_supply")
```
4. Build a dashboard: top 20 lowest days-of-supply, inventory value by category.

Alternative: **Lakebase** (managed Postgres inside Databricks). It supports your OLTP needs, but you would change the DDL
to Postgres syntax (`GENERATED AS IDENTITY`, `ON CONFLICT`, PL/pgSQL triggers and procedures, `postgresql+psycopg://` URL) and
confirm the course allows it. Ask your instructor before switching.

## Step 11. Testing (§12)
```bash
docker compose exec api pytest -q
```
Covers: auth required, role check (staff gets 403), overselling blocked with nothing changed, ship flow updates
stock and cannot ship twice. Add tests for PO receive twice and negative adjustment.

## Step 12. Frontend (minimal)
Not included to save time. Fastest path: Vite + React.
```bash
npm create vite@latest frontend -- --template react && cd frontend && npm i && npm run dev   # :5173 (CORS already allows it)
```
```js
// api.js
const API = "http://localhost:8000";
export async function login(u, p) {
  const r = await fetch(`${API}/auth/login`, { method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username: u, password: p }) });
  const { access_token } = await r.json(); localStorage.setItem("t", access_token);
}
export const get = (path) => fetch(API + path,
  { headers: { Authorization: `Bearer ${localStorage.getItem("t")}` } }).then(r => r.json());
```
Pages in priority order: Login → Products (table) → Low stock → Create order → PO list.
If time is short, demo with Swagger (`/docs`) and say the UI is future work.

---
## Suggested schedule
| Day | Do |
|---|---|
| Dec 19–21 | Steps 0–2; reconcile ERD and design doc; submit DDL early |
| Dec 22–23 | Steps 3–5 (data loaded, login works) |
| Dec 24–25 | Steps 6–7 (**vertical slice**: login → product → order → ship → stock change) |
| Dec 26 | Steps 8–9, tests |
| Dec 27 | Databricks dashboard or UI, slides, demo rehearsal |

## Known simplifications (say these openly)
Audit log is readable by any logged-in user; no refresh tokens; no returns endpoint (a `returns` row should add stock back with a
`return` movement); Redis/MinIO are in Compose but unused until you add caching/image upload.
