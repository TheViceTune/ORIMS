from datetime import date
from decimal import Decimal
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from ..db import get_conn, one, page, audit
from ..ids import next_id
from ..security import current_user, allow

router = APIRouter(prefix="/promotions", tags=["promotions"])
MGR = allow("manager")
LIVE = "is_active = 1 AND CURDATE() BETWEEN start_date AND end_date"     # switched on AND inside its dates

@router.get("")
def list_promos(active: int | None = None, q: str | None = None, limit: int = Query(25, le=200), offset: int = 0,
                conn=Depends(get_conn), _=Depends(current_user)):
    w, p = ["1=1"], {}
    if active: w.append(LIVE)
    if q: w.append("promo_name LIKE :q"); p["q"] = f"%{q}%"
    return page(conn, f"*, ({LIVE}) AS is_active_now",
                "promotions WHERE " + " AND ".join(w), p, "promo_id DESC", limit, offset)

class PromoIn(BaseModel):
    promo_name: str
    promo_type: Literal["percentage", "fixed"]
    discount_value: Decimal = Field(gt=0)
    start_date: date
    end_date: date
    applicable_category: str | None = None

def _check(b: PromoIn):
    if b.end_date < b.start_date: raise HTTPException(422, "end_date must be on or after start_date")
    # values up to 1 are read as fractions for the imported dataset (1 = 100 %), so do not accept them from people
    if b.promo_type == "percentage" and not 1 < b.discount_value <= 100:
        raise HTTPException(422, "percentage must be more than 1 and at most 100 (10 means 10 %)")

@router.post("", status_code=201)
def create(b: PromoIn, conn=Depends(get_conn), user=Depends(MGR)):
    _check(b)
    pid = next_id(conn, "promotions", "PROMO-", 4)
    conn.execute(text("""INSERT INTO promotions(promo_id,promo_name,promo_type,discount_value,start_date,end_date,applicable_category)
        VALUES(:promo_id,:promo_name,:promo_type,:discount_value,:start_date,:end_date,:applicable_category)"""),
        {**b.model_dump(), "promo_id": pid})
    audit(conn, user, "CREATE_PROMO", "promotions", pid, new=b.model_dump(mode="json"))
    return {"promo_id": pid}

@router.put("/{pid}")
def update(pid: str, b: PromoIn, conn=Depends(get_conn), user=Depends(MGR)):
    old = one(conn, "SELECT * FROM promotions WHERE promo_id=:i", i=pid)
    if not old: raise HTTPException(404, "Promotion not found")
    _check(b)
    conn.execute(text("""UPDATE promotions SET promo_name=:promo_name, promo_type=:promo_type, discount_value=:discount_value,
        start_date=:start_date, end_date=:end_date, applicable_category=:applicable_category WHERE promo_id=:_id"""),
        {**b.model_dump(), "_id": pid})
    audit(conn, user, "UPDATE_PROMO", "promotions", pid, old=old, new=b.model_dump(mode="json"))
    return {"ok": True}

@router.patch("/{pid}/active")
def set_active(pid: str, active: int = Query(ge=0, le=1), conn=Depends(get_conn), user=Depends(MGR)):
    """Switch a promotion on or off without touching its dates."""
    old = one(conn, "SELECT is_active FROM promotions WHERE promo_id=:i", i=pid)
    if not old: raise HTTPException(404, "Promotion not found")
    conn.execute(text("UPDATE promotions SET is_active=:a WHERE promo_id=:i"), {"a": active, "i": pid})
    audit(conn, user, "SET_ACTIVE", "promotions", pid, old=old, new={"is_active": active})
    return {"ok": True}
