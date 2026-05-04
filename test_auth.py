import os
from api.core.database import SessionLocal
from sqlalchemy import text
from api.core.security import verify_password

def test_auth(username, password):
    print("Testing auth...")
    with SessionLocal() as db:
        row = db.execute(text("""
            SELECT u.id, u.username, u.email, u.hashed_password, 
                   u.rol_id, u.activo, r.nombre as rol_nombre
            FROM usuarios u
            LEFT JOIN roles r ON u.rol_id = r.id
            WHERE u.username = :uname OR u.email = :uname
        """), {"uname": username}).fetchone()
        
        if not row:
            print("User not found in DB query")
            return
            
        print(f"Row found: activo={row.activo}, hash={row.hashed_password}")
        
        if not row.activo:
            print("User is inactive")
            return
            
        is_valid = verify_password(password, row.hashed_password)
        print(f"Password valid: {is_valid}")

test_auth('admin', 'admin123')
