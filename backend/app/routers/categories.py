from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DBAPIError
from ..db import get_conn, rows, one, audit
from ..security import current_user, allow

router = APIRouter(prefix="/categories", tags=["categories"])
MGR = allow("manager")

@router.get("")
def list_categories(conn=Depends(get_conn), _=Depends(current_user)):
    return rows(conn, """SELECT c.category_id, c.name, c.description,
        (SELECT COUNT(*) FROM products p WHERE p.category = c.name) AS product_count
        FROM categories c ORDER BY c.name""")

class CatIn(BaseModel):
    name: str
    description: str | None = None

@router.post("", status_code=201)
def create(b: CatIn, conn=Depends(get_conn), user=Depends(MGR)):
    try:
        r = conn.execute(text("INSERT INTO categories(name,description) VALUES(:n,:d)"), {"n": b.name.strip(), "d": b.description})
    except DBAPIError:
        raise HTTPException(409, "Category already exists")
    audit(conn, user, "CREATE_CATEGORY", "categories", r.lastrowid, new=b.model_dump())
    return {"category_id": r.lastrowid}

class CatPatch(BaseModel):
    name: str | None = None
    description: str | None = None

@router.patch("/{cid}")
def rename(cid: int, b: CatPatch, conn=Depends(get_conn), user=Depends(MGR)):
    old = one(conn, "SELECT * FROM categories WHERE category_id=:i", i=cid)
    if not old: raise HTTPException(404, "Category not found")
    name = (b.name or old["name"]).strip()
    try:
        conn.execute(text("UPDATE categories SET name=:n, description=COALESCE(:d, description) WHERE category_id=:i"),
                     {"n": name, "d": b.description, "i": cid})
    except IntegrityError:
        raise HTTPException(409, "Another category already has that name")
    if name != old["name"]:
        conn.execute(text("UPDATE products SET category=:n, version=version+1 WHERE category=:o"), {"n": name, "o": old["name"]})
        conn.execute(text("UPDATE promotions SET applicable_category=:n WHERE applicable_category=:o"), {"n": name, "o": old["name"]})
    audit(conn, user, "UPDATE_CATEGORY", "categories", cid, old=old, new={"name": name})
    return {"ok": True}

@router.delete("/{cid}")
def delete(cid: int, conn=Depends(get_conn), user=Depends(MGR)):
    old = one(conn, "SELECT * FROM categories WHERE category_id=:i", i=cid)
    if not old: raise HTTPException(404, "Category not found")
    n = conn.execute(text("SELECT COUNT(*) FROM products WHERE category=:n"), {"n": old["name"]}).scalar()
    if n: raise HTTPException(409, f"{n} products still use this category")
    conn.execute(text("DELETE FROM categories WHERE category_id=:i"), {"i": cid})
    audit(conn, user, "DELETE_CATEGORY", "categories", cid, old=old)
    return {"ok": True}
