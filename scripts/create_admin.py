"""docker compose exec api python /scripts/create_admin.py admin admin123"""
import os, sys, bcrypt
from sqlalchemy import create_engine, text
u, p = sys.argv[1], sys.argv[2]
h = bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()
with create_engine(os.environ["DATABASE_URL"]).begin() as c:
    c.execute(text("INSERT INTO users(username,password_hash,role) VALUES(:u,AES_ENCRYPT(:h,:k),'admin') "
                   "ON DUPLICATE KEY UPDATE password_hash=AES_ENCRYPT(:h,:k)"),
              {"u": u, "h": h, "k": os.environ.get("DB_ENCRYPTION_KEY", "dev-encryption-key")})
print("admin ready:", u)
