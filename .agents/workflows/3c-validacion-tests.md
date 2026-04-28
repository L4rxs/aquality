Workflow: Fase 3C - Tests Manuales de Calibración (Validación Final)

Trigger
`/run-3c`

Contexto
Ejecuta DESPUÉS de validar 3B (security.py funciona, dependencias instaladas).

Este workflow crea el login, protege endpoints sensibles y completa la Fase 3.

Tareas de Código a Generar

1. Crear Usuario Admin Seed
Generar hash e insertar ejecutando el siguiente script en la terminal:

```bash
HASH=$(docker exec bm-app python3 -c "
from api.core.security import hash_password
print(hash_password('CambiarEstaContraseña2025'))
")

docker exec -i bm-postgres psql -U bmuser -d bluemetrics << 'SQL'
INSERT INTO usuarios (rol_id, username, email, nombre_completo, hashed_password, activo)
VALUES (1, 'admin', 'admin@bluemetrics.com', 'Administrador BlueMetrics', '$HASH', TRUE)
ON CONFLICT (username) DO NOTHING;
SQL
```

2. Crear `src/api/routers/auth.py`
Generar archivo con el siguiente código:

```python
"""
Fase 3C: Autenticación y Protección de Endpoints de Calibración
(Aunque auth.py ya exista de Fase 2, verificamos que protege correctamente los nuevos endpoints)
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from datetime import datetime
from typing import Optional, Dict, Any

from pydantic import BaseModel, Field

from api.core.security import (
    authenticate_user, 
    create_access_token, 
    get_current_user,
    hash_password,
    verify_password
)
from api.core.database import SessionLocal
from sqlalchemy import text

router = APIRouter(prefix="/api/v1/auth", tags=["Autenticación"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_info: Dict[str, Any]


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    rol_nombre: str
    rol_id: int


class ChangePasswordRequest(BaseModel):
    password_actual: str = Field(..., min_length=8)
    password_nueva: str = Field(..., min_length=8)


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """Login con usuario y contraseña. Retorna JWT Bearer token."""
    
    user = authenticate_user(form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token = create_access_token({"sub": user["username"], "rol_id": user["rol_id"]})
    
    # Actualizar último login
    with SessionLocal() as db:
        db.execute(
            text("UPDATE usuarios SET ultimo_login=NOW() WHERE id=:uid"),
            {"uid": user["id"]}
        )
        db.commit()
    
    # Obtener nombre del rol
    with SessionLocal() as db:
        rol_row = db.execute(
            text("SELECT nombre FROM roles WHERE id=:rid"),
            {"rid": user["rol_id"]}
        ).fetchone()
        rol_nombre = rol_row[0] if rol_row else "desconocido"
    
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=86400,  # 24 horas
        user_info={
            "user_id": user["id"],
            "username": user["username"],
            "email": user["email"],
            "rol_id": user["rol_id"],
            "rol_nombre": rol_nombre
        }
    )


@router.get("/me", response_model=UserResponse)
def get_perfil(user: Dict = Depends(get_current_user)):
    """Obtener perfil del usuario autenticado desde token JWT."""
    return UserResponse(
        id=user["id"],
        username=user["username"],
        email=user["email"],
        rol_nombre=user.get("rol_nombre", "desconocido"),
        rol_id=user["rol_id"]
    )


@router.post("/cambiar-password")
def cambiar_password(
    data: ChangePasswordRequest,
    user: Dict = Depends(get_current_user)
):
    """Cambiar contraseña del usuario autenticado."""
    
    # Verificar contraseña actual
    with SessionLocal() as db:
        row = db.execute(
            text("SELECT hashed_password FROM usuarios WHERE id=:uid"),
            {"uid": user["id"]}
        ).fetchone()
        
        if not row or not verify_password(data.password_actual, row[0]):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Contraseña actual incorrecta"
            )
        
        # Hashear y actualizar nueva
        new_hash = hash_password(data.password_nueva)
        db.execute(
            text("UPDATE usuarios SET hashed_password=:hash WHERE id=:uid"),
            {"hash": new_hash, "uid": user["id"]}
        )
        db.commit()
    
    return {"mensaje": "Contraseña actualizada correctamente"}
```

3. Proteger Endpoints Sensibles
Modificar `src/api/routers/calibration.py` (crear en 3A) agregando al inicio:

```python
# Agregar imports adicionales
from api.core.security import get_current_user, require_role

# Modificar endpoint upload para agregar dependencia:
@router.post("/upload")
async def upload_csv_facturacion(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    municipio_codigo: str = "cerete",
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))  # <-- AGREGAR ESTO
):
    # ... resto del código igual ...
```

4. Validación Final Completa
Ejecutar la siguiente serie de comandos para comprobar la seguridad:

```bash
# Test 1: Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin&password=CambiarEstaContraseña2025!" | jq -r '.access_token')

echo "Token obtenido: ${TOKEN:0:50}..."

# Test 2: Perfil con token
curl -s http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer $TOKEN" | jq '{username, rol}'

# Test 3: Upload calibración CON token (debe ser 201)
curl -s -X POST http://localhost:8000/api/v1/calibracion/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@test_facturacion.csv" \
  -F "municipio_codigo=cerete" | jq '{mensaje, registros}'

# Test 4: Historial calibración CON token
curl -s http://localhost:8000/api/v1/calibracion/historial \
  -H "Authorization: Bearer $TOKEN" | jq '{total, municipio}'

# Test 5: Upload SIN token (debe ser 401)
curl -s -o /dev/null -w "%{http_code}" -X POST http://localhost:8000/api/v1/calibracion/upload \
  -F "file=@test.csv" -F "municipio_codigo=cerete"
# Esperado: 401

# Test 6: Regression (Fase 1 intacta)
curl -s http://localhost:8000/health | jq '.status'
# Esperado: "ok"

echo ""
echo "=== TODOS LOS TESTS COMPLETADOS ==="
```

Output Esperado
**Auth completo:** Funcionando (login, token, perfil, roles).
**Endpoints protegidos:** Verificado (401 sin token, 200 con token válido).
**Zero regression:** La Fase 1 y 2 siguen intactas.
**Reporte final:** Generado en `03-fase3-resumen.md`.
```

---

