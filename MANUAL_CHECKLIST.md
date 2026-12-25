# ORIMS manual checklist

Web app: http://localhost:5173 (login `admin` / `admin123`). API page: http://localhost:8000/docs.
Do the sections in order: later ones reuse the records made in section 0.
Tip: keep two browser tabs open, and press F5 after a change to be sure you see saved data.

## 0. Setup
- [ ] `docker compose up -d --build`, then `docker compose logs api` shows "trigger + procedure created" and no traceback
- [ ] `docker compose exec api python /scripts/create_admin.py admin admin123`
- [ ] `docker compose exec api pytest -q` ends with all tests passed
- [ ] `cd frontend && npm install && npm run dev`, then log in. A wrong password shows an error
- [ ] Customers: add **Test Customer** (ZIP must be one that exists in your data). Note the ID C____
- [ ] Products: add **Test Jacket**, price 100, cost 40, quantity 20, category Jackets. Note the ID P____
- [ ] Orders: add an order for that customer, quantity 2. Total is 200. Note the ID ORD-____
- [ ] Products: quantity still 20, and View Details / the order's product popup shows Reserved 2

## 1. A change shows everywhere
Customer
- [ ] Customers, Edit: rename to **Renamed Customer**, change phone and email
- [ ] Orders list shows the new name on ORD
- [ ] Clicking the name in Orders shows the new phone and email
- [ ] Dashboard, Recent orders shows the new name
- [ ] Customers, View orders: title has the new name and ORD is still listed
- [ ] Edit again, empty the phone box, save, reopen: the phone stays empty

Product
- [ ] Rename to **Renamed Jacket**: ORD's product line shows the new name
- [ ] Change the price to 150: ORD still totals 200. A new order for 1 unit totals 150
- [ ] Empty the Color box, save, reopen: it stays empty
- [ ] Set price below cost (30): an error appears and the price does not change

Supplier
- [ ] Suppliers: add **Test Supplier**, View details, add product P____ with Preferred ticked and lead time left blank
- [ ] The list shows Products = 1
- [ ] Rename the supplier: View details shows the new name, and `GET /products/{id}` shows it under `supplier`

Category (no screen, use the API page: Authorize first)
- [ ] Promotions (web): make "Jacket 10", percentage 10, today to next month, category Jackets
- [ ] `GET /categories`, then `PATCH /categories/{id}` to rename Jackets to Outerwear
- [ ] Test Jacket now shows Outerwear, and the promotion's Category does too
- [ ] An order for Test Jacket with that promo ID still gets 10% off
- [ ] Rename it back to Jackets

## 2. Order lifecycle and stock
Before starting, write down Test Jacket's quantity (Q) and reserved (R).
- [ ] New order, 3 units: quantity Q, reserved R+3
- [ ] Record payment with amount 1: refused. Status stays `created`
- [ ] Record the full amount: status `paid`
- [ ] Create shipment (carrier, tracking): status `shipped`, quantity Q-3, reserved R
- [ ] Mark delivered: status `delivered`, delivery date filled
- [ ] Timeline shows created, paid, shipped, delivered in order
- [ ] New order, 1 unit, then Delete order: status `cancelled`, reserved goes back to R
- [ ] Order more than the available quantity: INSUFFICIENT_STOCK, and no new order appears
- [ ] Two lines of the same product that add up to more than the stock: also refused

## 3. Returns
Use the delivered 3-unit order.
- [ ] Register a return of 4: refused
- [ ] Register 1 with refund 100000: refused
- [ ] Register 1 (refund blank): status `requested`, refund equals the unit price paid
- [ ] Returns, Restock: quantity goes up by 1, payment shows `partially_refunded`
- [ ] Register 1, choose Damaged: quantity does NOT change
- [ ] Register the last 1, choose Restock: order becomes `returned`, payment `refunded`
- [ ] A second inspection of the same return is not offered

## 4. Promotions
- [ ] 10% on 2 units at 150: total 270, discount 30
- [ ] Percentage 1 or 0.5, or 500: refused (also when editing)
- [ ] Deactivate: ordering with it fails; dates are unchanged. Activate again: works
- [ ] A promotion that ended yesterday is refused
- [ ] A Shoes-only promotion on the jacket is refused

## 5. Deleting keeps history
- [ ] Delete Test Customer: gone from Customers, ORD still shows the name
- [ ] A new order with that customer ID is refused
- [ ] Delete Test Jacket: gone from Products, old orders still show it, new orders refused
- [ ] Delete Test Supplier, tick "Show deleted", Restore

## 6. Two people at once
- [ ] Open the same product's details in two tabs. Save in tab A, then in tab B: B gets "changed by someone else"
- [ ] Same test with a customer

## 7. Roles
Create users on the API page with `POST /auth/users` (roles `sales`, `warehouse`, `manager`). Use a private window.
- [ ] sales: no Suppliers, Promotions or Reports links; can create customers and orders
- [ ] sales: Returns menu has no Restock / Damaged / Discard / Reject
- [ ] warehouse: can ship and inspect; cannot add products or customers
- [ ] warehouse: `PATCH /orders/{id}/status` with `paid` gives 403
- [ ] manager: `GET /data/users` and `GET /data/audit_log` give 403
- [ ] admin: `GET /audit?action=UPDATE_PRICE` shows your price change with old and new values

## 8. Features with no screen (API page)
- [ ] Purchase order: `POST /purchase-orders`, `/place`, `/receive` part of it: `partially_received`, stock up
- [ ] Receive the rest: `received`. Receiving again gives 409
- [ ] Another PO: `/place`, then `/receive-all` returns 200 and stock rises
- [ ] `POST /inventory/adjustments` with -5: stock drops; a movement of type `adjustment` exists

## 9. With your real CSV data
The automated tests use made-up data, so check these yourself.
- [ ] CSV data is loaded. To load it: `docker compose exec api python /scripts/load_csv.py` (**replaces** the loaded tables, so records made by hand can be lost)
- [ ] Dashboard totals and chart look plausible; Reports opens without errors
- [ ] Search works for `ORD-0001`, `P0001`, `C0001`
- [ ] Open a few old orders: items and totals display
- [ ] Lists with thousands of rows page forward and back without long delays
