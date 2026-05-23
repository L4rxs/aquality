"""
Módulo: Autenticación (Login y Perfil)
Autor: BlueMetrics Agent [Fase 2C - Auth Router]
Fecha: 2025-01-15
Versión: 2.0.0
Dependencias: fastapi.security, pydantic, sqlalchemy, api.core.security

Descripción:
  Endpoints de autenticación JWT para BlueMetrics.
  
  Expone:
  - POST /api/v1/auth/login → Retorna token JWT al validar credenciales
  - GET /api/v1/auth/me → Retorna perfil del usuario autenticado
  
  Flujo de autenticación:
  1. Cliente envía username + password (form-urlencoded o JSON)
  2. Server verifica contra BD (authenticate_user())
  3. Si válido → genera token JWT (create_access_token())
  4. Cliente recibe token y lo guarda (localStorage / httpOnly cookie)
  5. En requests siguientes → Header: Authorization: Bearer <token>
  6. Server decodifica token (decode_token() via get_current_user())
  7. Endpoint ejecuta con usuario identificado
  
  Seguridad implementada:
  - Contraseñas hasheadas con bcrypt (nunca almacenadas en texto plano)
  - Tokens JWT firmados con HS256 (SECRET_KEY del .env)
  - Tokens expiran en 24 horas (configurable)
  - Rate limiting recomendable en producción (no implementado aún)
"""

from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.orm import Session
from sqlalchemy import text
from api.deps import get_db
from api.core.security import (
    authenticate_user,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Autenticación"])

# =============================================================================
# SCHEMAS PYDANTIC (Respuestas de Auth)
# =============================================================================

class TokenResponse(BaseModel):
    """Schema para respuesta de login exitoso."""
    
    access_token: str = Field(
        ..., 
        description="Token JWT Bearer (usar en header Authorization)"
    )
    token_type: str = Field(
        default="bearer", 
        description="Tipo de token (siempre 'bearer' para JWT)"
    )
    expires_in: int = Field(
        default=86400, 
        description="Tiempo de vida del token en segundos (24h default)"
    )
    user_info: dict = Field(
        ..., 
        description="Datos básicos del usuario autenticado"
    )

class UserResponse(BaseModel):
    """Schema para perfil de usuario (GET /me)."""
    
    id: int
    username: str
    email: Optional[str]
    nombre_completo: Optional[str]
    rol_id: int
    rol_nombre: str
    ultimo_login: Optional[datetime]

class ChangePasswordRequest(BaseModel):
    """Schema para cambio de contraseña (futuro)."""
    
    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=100)

# =============================================================================
# ENDPOINTS PÚBLICOS (Sin auth requerido)
# =============================================================================

@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """
    Autentica usuario y retorna token JWT.
    
    Args:
        form_data: Formulario OAuth2 con username y password.
                   Envia como: application/x-www-form-urlencoded
                   body: username=admin&password=CambiaEstaContrasena2025!
        db: Sesión de base de datos.
        
    Returns:
        TokenResponse: Objeto con access_token, token_type, expires_in, user_info.
        
    Raises:
        HTTPException: 401 si credenciales incorrectas o usuario inactivo.
                  Detalle: "Credenciales incorrectas"
                  
    Example (curl):
        # Login exitoso
        TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \\
          -H "Content-Type: application/x-www-form-urlencoded" \\
          -d "username=admin&password=CambiaEstaContrasena2025!" | jq -r '.access_token')
        
        echo "Token: ${TOKEN:0:20}..."
        
        # Login fallido
        curl -s -X POST http://localhost:8000/api/v1/auth/login \\
          -d "username=admin&password=wrong" | jq '.detail'
        # Output: "Credenciales incorrectas"
    """
    # Autenticar usuario (verifica password vs hash BD)
    user_dict = authenticate_user(form_data.username, form_data.password)
    
    if not user_dict:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    # Generar token JWT con claims
    token_data = {
        "sub": user_dict["username"],          # subject (identidad)
        "rol_id": user_dict["rol_id"],         # rol para RBAC
        "user_id": user_dict["id"]             # ID para auditoría
    }
    
    access_token = create_access_token(token_data)
    
    # Actualizar último login en BD
    db.execute(text("""
        UPDATE usuarios SET ultimo_login = NOW() WHERE id = :uid
    """), {"uid": user_dict["id"]})
    db.commit()
    
    # Establecer JWT en cookie httpOnly
    from core.config import settings
    response.set_cookie(
        key="access_token",
        value=f"Bearer {access_token}",
        httponly=True,
        secure=settings.app_env == "production",
        samesite="strict" if settings.app_env == "production" else "lax",
        max_age=settings.jwt_expiry_hours * 3600
    )
    
    # Retornar token + info usuario (sin password hash!)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=24 * 60 * 60,  # 86400 segundos = 24 horas
        user_info={
            "id": user_dict["id"],
            "username": user_dict["username"],
            "email": user_dict.get("email"),
            "rol_id": user_dict["rol_id"],
            "rol_nombre": user_dict.get("rol_nombre", "desconocido")
        }
    )


@router.get("/me", response_model=UserResponse)
def get_perfil_actual(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retorna perfil del usuario autenticado actualmente.
    
    Requiere token válido en header: Authorization: Bearer <token>
    
    Args:
        current_user: Dict inyectado por get_current_user() desde token JWT.
        db: Sesión BD.
        
    Returns:
        UserInfo: Datos del usuario (sin password hash).
        
    Raises:
        HTTPException: 401 si token inválido/expirado (via get_current_user).
                  
    Example (curl):
        # Con token válido
        curl -s http://localhost:8000/api/v1/auth/me \\
          -H "Authorization: Bearer $TOKEN" | jq '{username, email, rol}'
          
        # Sin token (debe fallar)
        curl -s http://localhost:8000/api/v1/auth/me | jq '.detail'
        # Output: "Token inválido o expirado" (o similar)
    """
    # Obtener datos completos del usuario (incluyendo rol nombre)
    row = db.execute(text("""
        SELECT u.id, u.username, u.email, u.nombre_completo, 
               u.rol_id, u.ultimo_login, r.nombre as rol_nombre
        FROM usuarios u
        LEFT JOIN roles r ON u.rol_id = r.id
        WHERE u.id = :uid
    """), {"uid": current_user["id"]}).fetchone()
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuario no encontrado (inconsistencia token-BD)"
        )
    
    return UserResponse(
        id=row.id,
        username=row.username,
        email=row.email,
        nombre_completo=row.nombre_completo,
        rol_id=row.rol_id,
        rol_nombre=row.rol_nombre or "desconocido",
        ultimo_login=row.ultimo_login
    )


# =============================================================================
# ENDPOINTS PROTEGIDOS (Requieren auth + rol específico)
# =============================================================================

@router.post("/cambiar-password", status_code=status.HTTP_200_OK)
def cambiar_password(
    request: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Cambia contraseña del usuario autenticado.
    
    Requiere:
    - Token válido (via get_current_user)
    - Password actual correcto (verificación antes de cambiar)
    - Nueva password cumple políticas (mínimo 8 chars)
    
    Args:
        request: Objeto con current_password y new_password.
        current_user: Usuario autenticado (del token).
        db: Sesión BD.
        
    Returns:
        dict: Confirmación de cambio.
        
    Raises:
        HTTPException: 400 si password actual incorrecta.
        HTTPException: 401 si token inválido.
    """
    # Verificar password actual
    row = db.execute(text("""
        SELECT hashed_password FROM usuarios WHERE id = :uid
    """), {"uid": current_user["id"]}).fetchone()
    
    if not row or not verify_password(request.current_password, row.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password actual incorrecta"
        )
    
    # Hashear nueva password y actualizar
    new_hash = hash_password(request.new_password)
    
    db.execute(text("""
        UPDATE usuarios SET hashed_password = :hash WHERE id = :uid
    """), {"hash": new_hash, "uid": current_user["id"]})
    db.commit()
    
    return {
        "mensaje": "Password actualizada exitosamente",
        "usuario_id": current_user["id"]
    }
