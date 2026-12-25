# ORIMS change log

## Part 1. Changes made on the `frontend` branch (compared with `main`)

**Shared**
- [x] New panel, table, badge and action-button styles (`styles.css`)
- [x] Menu and routes cut to Dashboard, Products, Customers, Orders, Returns, Promotions, Suppliers (`App.jsx`: `PAGES`, `SHOWN`)
- [x] Hidden: Categories, Payments, Shipments, Purchasing, Inventory, Reports, Data explorer, Users & audit (`App.jsx`)
- [x] CSV export added to the redesigned list pages (`exportCsv` in each page)

**Pages**
- [x] Dashboard replaced by a near-copy of the Customers page (`Dashboard.jsx`)
- [x] Products: new table and row menu, add/edit popup, delete confirmation (`Products.jsx`: `ProductModal`, `DeleteModal`)
- [x] Customers: new table and row menu, add/edit popup, delete confirmation, order history (`Customers.jsx`: `save`, `remove`, `viewOrders`)
- [x] Orders: new table and popups, customer and product details, delete (cancels the order) (`Orders.jsx`: `showCustomer`, `showProduct`, `remove`)
- [x] Returns: new table and row menu, register popup, order and product details (`Fulfilment.jsx`: `Returns`, `showOrder`, `showProduct`)
- [x] Suppliers: row menu, details popup, delete and restore, CSV import popup (`Suppliers.jsx`: `setActive`, `doImport`)
- [x] Promotions: new table and row menu; on/off worked by changing dates (`Promotions.jsx`: `toggle`)

## Part 2. Changes made after merging it (`integration` branch)

**Merge fixes**
- [x] Promo and return IDs handled as text (`Orders.jsx`, `Fulfilment.jsx`, `Promotions.jsx`)
- [x] Product, customer and supplier edits send `version` to reject stale saves (`Products.jsx`, `Customers.jsx`, `Suppliers.jsx`)

**Screens**
- [x] Real dashboard: totals, monthly revenue, recent orders, low stock, expiring contracts (`Dashboard.jsx`)
- [x] Revenue chart shows the latest 12 months with sales, labelled with the year (`reports.py`: `dashboard`; `Dashboard.jsx`)
- [x] Totals in the billions shortened to fit the card (`Dashboard.jsx`: `short`)
- [x] Open an order from Dashboard or a customer's history (`Orders.jsx`: `?view=ID`; `Customers.jsx`)
- [x] Customer popup shows the full order count (`Orders.jsx`: `showCustomer`; `customers.py`: `get_customer`)
- [x] Only managers and admins can add, edit or delete products (`Products.jsx`: `canEdit`)
- [x] Inactive customers filtered before paging (`Customers.jsx`; `customers.py`: `list_customers`)
- [x] Promotion on/off keeps the dates (`Promotions.jsx`: `toggle`; `promotions.py`: `set_active`; `orders.py`: `_discount`)

**Backend**
- [x] Dashboard totals, % change, monthly revenue, recent orders (`reports.py`: `dashboard`)
- [x] Totals by customer and supplier (`reports.py`: `top_customers`, `by_supplier`)
- [x] Order count, amount spent and last purchase in the customer list (`customers.py`: `list_customers`)
- [x] Product search by category, supplier name in results (`products.py`)
- [x] Search by `ORD-0001`, `P0001`, `C0001` (`db.py`: `plain_id`)

**Data and setup**
- [x] New `promotions.is_active` column; imported returns with no status marked `refunded` (`migrate_v2.py`)
- [x] Made-up customer and supplier contacts, 12 extra suppliers with contracts, products shared among them (`seed_synthetic.py`; `load_csv.py`)
- [x] Migration and demo data run when the API starts (`docker-compose.yml`)

**Tests and docs**
- [x] New tests (`test_frontend_todo.py`, `test_checklist.py`, `test_screens.py`)
- [x] Added notes on the new APIs and screens (`ORIMS – Project Documentation.md`)
- [x] Documentation updated section by section to match the merged system

## Part 3. Testing and bug fixes (`integration` branch)

**Money and stock rules**
- [x] A payment must equal the order total (`orders.py`: `add_payment`)
- [x] A refund cannot exceed what was paid; returns count every line of the same product (`orders.py`: `register_return`)
- [x] Order total and payment total no longer differ by rounding (`orders.py`: `create_order`)
- [x] Percentage promotions must be more than 1 and at most 100, on create and edit (`promotions.py`)
- [x] Price stays above cost even if the database check was dropped during loading (`products.py`)

**Access control**
- [x] Only sales, managers and admins can mark an order as paid (`orders.py`)
- [x] Users and audit tables in the data explorer are admin only (`admin.py`)

**Data entry**
- [x] Renaming a category also updates its promotions (`categories.py`)
- [x] Emptied optional boxes are saved when editing customers and products (`Customers.jsx`, `Products.jsx`)
- [x] Blank names and required fields are refused; blank optional numbers use defaults (`customers.py`, `suppliers.py`)
- [x] Negative shipping fee refused; inventory search accepts `P0001`; missing customer returns 404

**Setup**
- [x] Trigger and stored procedure are created when the API starts (`docker-compose.yml`)
- [x] Database health check waits for network connections (`docker-compose.yml`)

**Tests**
- [x] Tests build their own `orims_test` database (`conftest.py`)
- [x] New tests: `test_business_rules.py`, `test_permissions.py`, `test_propagation.py`
- [x] Manual checklist added (`MANUAL_CHECKLIST.md`)

## Still open
- [ ] Decide whether to bring back the eight hidden screens
- [ ] Show the customer and supplier totals reports on a screen
- [x] Dashboard checked with the real CSV data
- [x] Check the screens with the real data (manual checklist passed)
- [x] Hide inspect and reject from sales users on the Returns screen (`Fulfilment.jsx`)
- [ ] Confirm whether the instructor requires order creation as a stored procedure (it is a transaction in Python)
