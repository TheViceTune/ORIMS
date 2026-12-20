from datetime import datetime, timedelta, timezone
import bcrypt, jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text
from .config import settings
from .db import get_conn

oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    return bcrypt.checkpw(pw.encode(), hashed.encode())

def create_token(user_id: int, role: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode({"sub": str(user_id), "role": role, "exp": exp},
                      settings.jwt_secret, algorithm="HS256")

def current_user(token: str = Depends(oauth2), conn=Depends(get_conn)):
    try:
        data = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    row = conn.execute(text("SELECT user_id, username, role, is_active FROM users WHERE user_id=:i"),
                       {"i": int(data["sub"])}).mappings().first()
    if not row or not row["is_active"]:
        raise HTTPException(401, "User no longer exists or is disabled")
    # Make the user id visible to DB triggers (see trg_products_price_audit)
    conn.execute(text("SET @app_user_id = :u"), {"u": row["user_id"]})
    return dict(row)

def require_roles(*roles: str):
    """Usage: user = Depends(require_roles('admin','manager'))"""
    def checker(user=Depends(current_user)):
        if user["role"] not in roles:
            raise HTTPException(403, "Insufficient permissions")
        return user
    return checker

def allow(*roles: str):
    """Roles from the design document. Admin is always allowed.
    allow("manager") -> manager + admin;  allow("warehouse","manager") -> warehouse, manager, admin."""
    return require_roles("admin", *roles)
