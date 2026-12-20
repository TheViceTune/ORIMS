from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .routers import (auth, products, categories, customers, promotions, orders, fulfilment, suppliers,
                      purchase_orders, inventory, reports, admin)

app = FastAPI(title="ORIMS API", version="2.0")
# any localhost / 127.0.0.1 port is allowed, so it still works when Vite falls back to 5174, 5175...
app.add_middleware(CORSMiddleware, allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, products.router, categories.router, customers.router, promotions.router, orders.router,
          fulfilment.payments_router, fulfilment.shipments_router, fulfilment.returns_router, suppliers.router,
          purchase_orders.router, inventory.router, reports.router, admin.users_router, admin.audit_router, admin.data_router):
    app.include_router(r)

@app.get("/health")
def health():
    return {"status": "ok"}