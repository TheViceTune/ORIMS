from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import text
from ..config import settings
from ..db import get_conn
from ..security import verify_password, hash_password, create_token, require_roles, current_user

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), conn=Depends(get_conn)):
    u = conn.execute(text("SELECT user_id, CAST(AES_DECRYPT(password_hash, :k) AS CHAR) AS password_hash, role, is_active FROM users WHERE username=:n"),
                     {"n": form.username, "k": settings.db_encryption_key}).mappings().first()
    if not u or not u["is_active"] or not u["password_hash"] or not verify_password(form.password, u["password_hash"]):
        raise HTTPException(401, "Wrong username or password")
    return {"access_token": create_token(u["user_id"], u["role"]), "token_type": "bearer"}

class NewUser(BaseModel):
    username: str
    password: str
    role: str = "staff"

@router.post("/users", status_code=201)
def create_user(body: NewUser, conn=Depends(get_conn), _=Depends(require_roles("admin"))):
    if body.role not in ("admin", "manager", "warehouse", "sales", "staff"):
        raise HTTPException(422, "role must be admin/manager/warehouse/sales")
    try:
        r = conn.execute(text("INSERT INTO users(username,password_hash,role) VALUES(:u,AES_ENCRYPT(:p,:k),:r)"),
                         {"u": body.username, "p": hash_password(body.password), "r": body.role, "k": settings.db_encryption_key})
    except Exception:
        raise HTTPException(409, "Username already exists")
    return {"user_id": r.lastrowid}

@router.get("/me")
def me(user=Depends(current_user)):
    return user
