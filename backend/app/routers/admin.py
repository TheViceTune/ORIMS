"""Users & audit (admin only) and the Data Explorer."""
import csv, io
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import text
from ..config import settings
from ..db import get_conn, rows, page, audit
from ..security import allow, hash_password

users_router = APIRouter(prefix="/users", tags=["users"])
audit_router = APIRouter(prefix="/audit", tags=["audit"])
data_router = APIRouter(prefix="/data", tags=["data explorer"])
ADMIN = allow()

@users_router.get("")
def list_users(conn=Depends(get_conn), _=Depends(ADMIN)):
    return rows(conn, "SELECT user_id, username, role, is_active, created_at FROM users ORDER BY user_id")

class UserPatch(BaseModel):
    role: str | None = None
    is_active: int | None = None
    password: str | None = None

@users_router.patch("/{uid}")
def patch_user(uid: int, b: UserPatch, conn=Depends(get_conn), user=Depends(ADMIN)):
    f = b.model_dump(exclude_unset=True)
    if "role" in f and f["role"] not in ("admin", "manager", "warehouse", "sales", "staff"): raise HTTPException(422, "Invalid role")
    if uid == user["user_id"] and (f.get("is_active") == 0 or ("role" in f and f["role"] != "admin")):
        raise HTTPException(409, "You cannot disable or demote your own account")
    if "password" in f:
        if len(f["password"]) < 6: raise HTTPException(422, "Password must have at least 6 characters")
        f["password_hash"] = hash_password(f.pop("password"))
    if not f: raise HTTPException(422, "Nothing to update")
    sets = ", ".join(f"{k}=AES_ENCRYPT(:{k}, :_key)" if k == "password_hash" else f"{k}=:{k}" for k in f)
    r = conn.execute(text(f"UPDATE users SET {sets} WHERE user_id=:_id"), {**f, "_id": uid, "_key": settings.db_encryption_key})
    if r.rowcount == 0: raise HTTPException(404, "User not found")
    audit(conn, user, "UPDATE_USER", "users", uid, new={k: v for k, v in f.items() if k != "password_hash"})
    return {"ok": True}

@audit_router.get("")
def search_audit(table_name: str | None = None, action: str | None = None, user_id: int | None = None, record_id: str | None = None,
                 limit: int = Query(25, le=200), offset: int = 0, conn=Depends(get_conn), _=Depends(ADMIN)):
    w, p = ["1=1"], {}
    if table_name: w.append("a.table_name=:t"); p["t"] = table_name
    if action: w.append("a.action LIKE :a"); p["a"] = f"%{action}%"
    if user_id: w.append("a.user_id=:u"); p["u"] = user_id
    if record_id: w.append("a.record_id=:r"); p["r"] = record_id
    return page(conn, "a.*, u.username", "audit_log a LEFT JOIN users u ON u.user_id=a.user_id WHERE " + " AND ".join(w), p, "a.audit_id DESC", limit, offset)

# ---------------- Data Explorer: browse any table/view, search, sort, export ----------------
HIDDEN = {"password_hash"}
ADMIN_TABLES = {"users", "audit_log"}
EXPLORE = allow("manager")

def _check_table(conn, name):
    t = rows(conn, "SELECT table_name AS n FROM information_schema.tables WHERE table_schema=DATABASE()")
    if name not in {r["n"] for r in t}: raise HTTPException(404, "Unknown table")
    cols = rows(conn, "SELECT column_name AS n, data_type AS t FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=:t ORDER BY ordinal_position", t=name)
    return [c for c in cols if c["n"] not in HIDDEN]

@data_router.get("/tables")
def tables(conn=Depends(get_conn), user=Depends(EXPLORE)):
    out = []
    for t in rows(conn, "SELECT table_name AS name, table_type AS type FROM information_schema.tables WHERE table_schema=DATABASE() ORDER BY table_type, table_name"):
        if t["name"] in ADMIN_TABLES and user["role"] != "admin": continue
        n = conn.execute(text(f"SELECT COUNT(*) FROM `{t['name']}`")).scalar()
        out.append({"name": t["name"], "kind": "view" if "VIEW" in t["type"] else "table", "rows": n})
    return out

def _query(conn, user, name, q, order_by, desc):
    if name in ADMIN_TABLES and user["role"] != "admin": raise HTTPException(403, "Insufficient permissions")
    cols = _check_table(conn, name)
    names = [c["n"] for c in cols]
    where, p = "", {}
    if q:
        where = " WHERE CONCAT_WS(' ', " + ", ".join(f"`{c}`" for c in names) + ") LIKE :q"; p["q"] = f"%{q}%"
    order = f" ORDER BY `{order_by}` {'DESC' if desc else 'ASC'}" if order_by in names else ""
    return names, f"FROM `{name}`{where}{order}", p

@data_router.get("/{name}")
def browse(name: str, q: str | None = None, order_by: str | None = None, desc: int = 0,
           limit: int = Query(25, le=500), offset: int = 0, conn=Depends(get_conn), user=Depends(EXPLORE)):
    names, frm, p = _query(conn, user, name, q, order_by, desc)
    total = conn.execute(text(f"SELECT COUNT(*) {frm.split(' ORDER BY')[0]}"), p).scalar()
    data = rows(conn, f"SELECT {', '.join(f'`{c}`' for c in names)} {frm} LIMIT :lim OFFSET :off", **p, lim=limit, off=offset)
    return {"columns": names, "rows": data, "total": total}

@data_router.get("/{name}/csv")
def export_csv(name: str, q: str | None = None, order_by: str | None = None, desc: int = 0,
               limit: int = Query(50000, le=200000), conn=Depends(get_conn), user=Depends(EXPLORE)):
    names, frm, p = _query(conn, user, name, q, order_by, desc)
    data = conn.execute(text(f"SELECT {', '.join(f'`{c}`' for c in names)} {frm} LIMIT :lim"), {**p, "lim": limit}).fetchall()
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(names); w.writerows(data)
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
