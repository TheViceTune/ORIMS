from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from ..db import get_conn, one, page, audit
from ..security import current_user, allow

router = APIRouter(prefix="/products", tags=["products"])
MGR = allow("manager")

@router.get("")
def list_products(q: str | None = None, category: str | None = None, active: int | None = None,
                  limit: int = Query(25, le=200), offset: int = 0,
                  conn=Depends(get_conn), _=Depends(current_user)):
    w, p = ["1=1"], {}
    if q:
        w.append("(p.product_name LIKE :q OR p.sku LIKE :q OR CAST(p.product_id AS CHAR) = :qid)"); p["q"] = f"%{q}%"; p["qid"] = q
    if category: w.append("p.category = :c"); p["c"] = category
    if active is not None: w.append("p.is_active = :a"); p["a"] = active
    frm = "products p LEFT JOIN product_stock s ON s.product_id = p.product_id WHERE " + " AND ".join(w)
    return page(conn, "p.*, s.on_hand, s.reserved", frm, p, "p.product_id", limit, offset)

@router.get("/{product_id}")
def get_product(product_id: int, conn=Depends(get_conn), _=Depends(current_user)):
    r = one(conn, """SELECT p.*, s.on_hand, s.reserved, s.reorder_point FROM products p
                     LEFT JOIN product_stock s ON s.product_id = p.product_id WHERE p.product_id=:i""", i=product_id)
    if not r: raise HTTPException(404, "Product not found")
    return r

class ProductIn(BaseModel):
    product_name: str
    sku: str | None = None
    category: str | None = None
    segment: str | None = None
    size: str | None = None
    color: str | None = None
    price: Decimal = Field(gt=0)
    cogs: Decimal = Field(gt=0)
    initial_stock: int = Field(0, ge=0)

@router.post("", status_code=201)
def create_product(b: ProductIn, conn=Depends(get_conn), user=Depends(MGR)):
    if b.cogs >= b.price: raise HTTPException(422, "cogs must be lower than price")
    try:
        pid = conn.execute(text("""INSERT INTO products(product_name,sku,category,segment,size,color,price,cogs)
            VALUES(:product_name,:sku,:category,:segment,:size,:color,:price,:cogs)"""),
            b.model_dump(exclude={"initial_stock"})).lastrowid
    except DBAPIError as e:
        raise HTTPException(422, f"Cannot create product: {e.orig}")
    if not b.sku:
        conn.execute(text("UPDATE products SET sku=CONCAT('SKU-', LPAD(product_id, 6, '0')) WHERE product_id=:i"), {"i": pid})
    if b.category:
        conn.execute(text("INSERT IGNORE INTO categories(name) VALUES(:c)"), {"c": b.category})
    conn.execute(text("INSERT INTO product_stock(product_id,on_hand) VALUES(:p,:q)"), {"p": pid, "q": b.initial_stock})
    audit(conn, user, "CREATE_PRODUCT", "products", pid, new=b.model_dump(mode="json"))
    return {"product_id": pid}

class ProductPatch(BaseModel):
    product_name: str | None = None
    sku: str | None = None
    category: str | None = None
    segment: str | None = None
    size: str | None = None
    color: str | None = None
    price: Decimal | None = Field(None, gt=0)
    cogs: Decimal | None = Field(None, gt=0)
    is_active: int | None = Field(None, ge=0, le=1)
    version: int | None = None            # the version the editor loaded; if it is stale the update is refused

@router.patch("/{product_id}")
def update_product(product_id: int, b: ProductPatch, conn=Depends(get_conn), user=Depends(MGR)):
    fields = b.model_dump(exclude_unset=True)
    ver = fields.pop("version", None)
    if not fields: raise HTTPException(422, "Nothing to update")
    old = one(conn, "SELECT * FROM products WHERE product_id=:i", i=product_id)
    if not old: raise HTTPException(404, "Product not found")
    sets = ", ".join(f"{k}=:{k}" for k in fields)        # keys come from the Pydantic model, never from the client
    try:
        r = conn.execute(text(f"UPDATE products SET {sets}, version = version + 1 WHERE product_id=:_id AND (:ver IS NULL OR version=:ver)"),
                         {**fields, "_id": product_id, "ver": ver})
    except DBAPIError as e:
        raise HTTPException(422, f"Update rejected (price must stay above cogs, SKU must be unique): {e.orig}")
    if r.rowcount == 0:
        raise HTTPException(409, "This product was changed by someone else. Close the form, reload, and try again.")
    if fields.get("category"):
        conn.execute(text("INSERT IGNORE INTO categories(name) VALUES(:c)"), {"c": fields["category"]})
    audit(conn, user, "UPDATE_PRODUCT", "products", product_id, old={k: old[k] for k in fields}, new=fields)
    return {"ok": True}
