"""Generates prefixed text IDs (RET-000001, PROMO-0001) for tables whose primary key is VARCHAR.
Uses a one-row-per-table counter, so two simultaneous requests can never receive the same ID."""
from sqlalchemy import text

def next_id(conn, name: str, prefix: str, width: int) -> str:
    r = conn.execute(text("UPDATE id_sequences SET seq_value = LAST_INSERT_ID(seq_value + 1) WHERE name=:n"), {"n": name})
    if r.rowcount != 1:
        raise RuntimeError(f"id_sequences has no row for '{name}'; run scripts/migrate_v2.py")
    n = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    return f"{prefix}{n:0{width}d}"
