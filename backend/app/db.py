import json
import re
from sqlalchemy import create_engine, text
from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10,
                       isolation_level="READ COMMITTED")

def get_conn():
    """One DB transaction per request: commit on success, rollback if anything raises."""
    with engine.begin() as conn:
        yield conn

def rows(conn, sql, **p):
    return [dict(r) for r in conn.execute(text(sql), p).mappings()]

def one(conn, sql, **p):
    r = conn.execute(text(sql), p).mappings().first()
    return dict(r) if r else None

def scalar(conn, sql, **p):
    return conn.execute(text(sql), p).scalar()

def plain_id(q, prefix):
    """'ORD-0007' / 'C0007' / '7' -> '7', so people can search with the code they see on screen."""
    m = re.fullmatch(rf"(?:{prefix})?0*(\d+)", q.strip(), re.IGNORECASE)
    return m.group(1) if m else q

def page(conn, cols, frm, params, order, limit, offset):
    """Paginated list: returns {"rows": [...], "total": N}. `frm` may include JOINs and a WHERE."""
    total = conn.execute(text(f"SELECT COUNT(*) FROM {frm}"), params).scalar()
    data = rows(conn, f"SELECT {cols} FROM {frm} ORDER BY {order} LIMIT :lim OFFSET :off", **params, lim=limit, off=offset)
    return {"rows": data, "total": total}

def audit(conn, user, action, table, record_id, old=None, new=None):
    conn.execute(text("""INSERT INTO audit_log(user_id,action,table_name,record_id,old_value,new_value)
                         VALUES(:u,:a,:t,:r,:o,:n)"""),
                 {"u": user["user_id"] if user else None, "a": action, "t": table, "r": str(record_id),
                  "o": json.dumps(old, default=str) if old is not None else None,
                  "n": json.dumps(new, default=str) if new is not None else None})
