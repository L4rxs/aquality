# Workflow: Fase 2C - Router Auth y Protección de Endpoints

## Trigger
`/run-2c`

## Contexto
Ejecutar DESPUÉS de validar 2B (`security.py` funciona, dependencias instaladas).
Este workflow crea el login, protege endpoints sensibles y completa la Fase 2.

## Tareas de Código a Generar

### 1. Crear Usuario Admin Seed
Generar hash e insertar ejecutando el siguiente script en la terminal:

```bash
HASH=$(docker exec bm-app python3 -c "
from app.core.security import hash_password; print(hash_password('CambiaEstaContrasena2025!'))
")

docker exec -i bm-postgres psql -U bmuser -d bluemetrics << SQL
INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
VALUES (1, 'admin', 'admin@bluemetrics.com', 'Administrador BlueMetrics', '$HASH', true)
ON CONFLICT (username) DO NOTHING;
SQL
```

### 2. Crear `src/api/app/routers/auth.py`
Generar archivo con el siguiente código:

```python
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import text
from datetime import datetime
from typing import Dict, Any, Optional
from pydantic import BaseModel
from app.core.security import authenticate_user, create_access_token, get_current_user, hash_password
from app.core.database import SessionLocal

router = APIRouter(prefix="/auth", tags=["Autenticación"])

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_info: Dict[str, Any]

@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(401, "Credenciales incorrectas")
    
    token = create_access_token({"sub": user["username"], "rol_id": user["rol_id"]})
    
    # Actualizar último login
    with SessionLocal() as db:
        db.execute(text("UPDATE usuarios SET ultimo_login=NOW() WHERE id=:uid"), {"uid": user["id"]})
        db.commit()
    
    # Obtener nombre rol
    with SessionLocal() as db:
        rol = db.execute(text("SELECT nombre FROM roles WHERE id=:rid"), {"rid": user["rol_id"]}).fetchone()
    
    return TokenResponse(
        access_token=token, token_type="bearer",
        expires_in=1440, user_info={
            "user_id": user["id"], "username": user["username"],
            "email": user.get("email"), "rol_id": user["rol_id"],
            "rol_nombre": rol.nombre if rol else "desconocido"
        }
    )

@router.get("/me")
def get_perfil(user: Dict=Depends(get_current_user)):
    with SessionLocal() as db:
        u = db.execute(text("""
            SELECT u.*, r.nombre as rol_nombre, r.permisos 
            FROM usuarios u JOIN roles r ON u.rol_id=r.id WHERE u.id=:uid
        """), {"uid": user["user_id"]}).fetchone()
        return {...dict(u)}  # Convertir row a dict

@router.post("/register")
def register_new_user():
    # Solo admin puede crear usuarios (require_role([1]))
    pass
```
*(Nota: Añadí la importación de `BaseModel` de `pydantic` que faltaba sutilmente en tu texto original para que no te dé error de compilación).*

### 3. Proteger Endpoints Sensibles
Modificar `src/api/app/routers/alertas.py`:

* **Agregar al inicio:** `from app.core.security import get_current_user, require_role`
* **En `PATCH /{id}/atender`:** Agregar `user=Depends(get_current_user)`
* **En `POST /`:** Agregar `user=Depends(require_role([1,2,3]))`

### 4. Validación Final Completa
Ejecutar la siguiente serie de comandos para comprobar la seguridad:

```bash
# Test 1: Login
TOKEN=$(curl -s -X POST http://localhost:8000/auth/login \
  -d "username=admin&password=CambiaEstaContrasena2025!" | jq -r '.access_token')

# Test 2: Perfil con token
curl -s http://localhost:8000/auth/me -H "Authorization: Bearer $TOKEN" | jq '.username'

# Test 3: Sin token (debe ser 401)
curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/auth/me

# Test 4: Crear alerta CON token (200)
curl -s -X POST http://localhost:8000/alertas/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"tipo":"test","severidad":"media","d":"test","accion":"none"}'

# Test 5: Crear alerta SIN token (debe ser 401)
curl -s -o /dev/null -w "%{http_code}" -X POST http://localhost:8000/alertas/ -d '{}'

# Test 6: Regression (Fase 1 intacta)
curl -s http://localhost:8000/health | jq '.status'
```

## Output Esperado
* **Auth completo:** Funcionando (login, token, perfil, roles).
* **Endpoints protegidos:** Verificado (401 sin token, 200 con token).
* **Zero regressions:** La Fase 1 sigue intacta.
* **Reporte final:** Generado en `02-fase2-resumen.md`.
```