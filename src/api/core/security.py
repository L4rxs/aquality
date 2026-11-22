"""
Módulo: Security (Autenticación JWT y Hashing)
Autor: BlueMetrics Agent [Fase 2B - Seguridad Core]
Fecha: 2025-01-15
Versión: 2.0.0
Dependencias: PyJWT, bcrypt, pydantic

Descripción:
  Funciones criptográficas para autenticación JWT y manejo de contraseñas.
  
  Implementa:
  - Hashing seguro de contraseñas (bcrypt, cost=12)
  - Verificación de contraseñas contra hash almacenado
  - Creación y decodificación de tokens JWT (HS256)
  - Obtención de usuario actual desde token
  
  Patrón de seguridad:
  - SECRET_KEY desde variables de entorno (NUNCA hardcodear)
  - Tokens expiran en 24 horas (configurable)
  - Algoritmo HS256 (estándar industria)
  
  Uso típico en routers:
    from api.core.security import (
        hash_password, verify_password,
        create_access_token, decode_token,
        get_current_user
    )
    
    @router.post("/login")
    def login(form_data: OAuth2PasswordRequestForm = Depends()):
        user = authenticate_user(form_data.username, form_data.password)
        if not user:
            raise HTTPException(401, "Credenciales incorrectas")
        token = create_access_token({"sub": user["username"], "rol_id": user["rol_id"]})
        return {"access_token": token, "token_type": "bearer"}
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
import bcrypt
import jwt
from jwt import PyJWTError
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from sqlalchemy import text
from api.core.database import SessionLocal


# =============================================================================
# CONFIGURACIÓN
# =============================================================================

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError(
        "SECRET_KEY no encontrada en variables de entorno. "
        "Agregar al archivo .env con: python -c \"import secrets; print(secrets.token_hex(32))\""
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

# Contexto para hashing (bcrypt con cost=12 por defecto)
# bcrypt directo (sin passlib, abandonado e incompatible con bcrypt>=4.1).
# Los hashes $2a$/$2b$ generados antes por passlib siguen siendo válidos.
BCRYPT_ROUNDS = 12
# bcrypt solo usa los primeros 72 bytes; passlib truncaba en silencio y
# bcrypt>=5 lanza ValueError. Truncamos igual que antes para no romper
# contraseñas existentes.
_BCRYPT_MAX_BYTES = 72


def _pwd_bytes(plain_password: str) -> bytes:
    return plain_password.encode("utf-8")[:_BCRYPT_MAX_BYTES]

# Scheme OAuth2 para extraer token del header Authorization: Bearer <token>
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


# =============================================================================
# FUNCIONES DE PASSWORD (Hashing y Verificación)
# =============================================================================

def hash_password(plain_password: str) -> str:
    """
    Hashea contraseña usando bcrypt (cost=12).
    
    Args:
        plain_password: Contraseña en texto plano del usuario.
        
    Returns:
        str: Hash bcrypt ($2b$12$...60 caracteres aprox).
        
    Example:
        >>> hashed = hash_password("MiPassword123!")
        >>> print(hashed[:10])
        $2b$12$ABC...
        
    Note:
        El hash incluye salt automático (único por contraseña).
        Cost=12 es balance seguridad/rendimiento recomendado para 2025.
        Cada llamada genera hash diferente mêmeo para mismo password (por salt).
    """
    return bcrypt.hashpw(_pwd_bytes(plain_password), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifica contraseña contra hash almacenado.
    
    Args:
        plain_password: Contraseña a verificar (input del usuario).
        hashed_password: Hash almacenado en BD (de columna hashed_password).
        
    Returns:
        bool: True si coincide, False si no.
        
    Security:
        Esta función es resistente a timing attacks (bcrypt implementa esto).
        Siempre retorna True/False, nunca lance excepciones por seguridad.
        
    Example:
        >>> if verify_password("input", stored_hash):
        ...     print("Acceso concedido")
    """
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(_pwd_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        # Hash con formato inválido / no bcrypt
        return False


# =============================================================================
# FUNCIONES JWT (Token Creation y Decoding)
# =============================================================================

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """
    Crea token JWT con expiración.
    
    Args:
        data: Payload a codificar (dict con claims como sub, rol_id, etc.).
        expires_delta: Tiempo hasta expiración (default: 24 horas).
        
    Returns:
        str: Token JWT codificado (string largo ~300+ caracteres).
        
    Structure del token:
        Header: {"alg": "HS256", "typ": "JWT"}
        Payload: {"sub": username, "rol_id": 1, "exp": timestamp, "iat": timestamp}
        Signature: HMAC-SHA256 del header+payload con SECRET_KEY
        
    Example:
        >>> token = create_access_token({"sub": "admin", "rol_id": 1})
        >>> print(len(token))
        347  # longitud típica
        
    Note:
        El token expira en ACCESS_TOKEN_EXPIRE_HOURS (24h) por defecto.
        Pasar expires_delta=timedelta(minutes=30) para tokens cortos (ej: reset password).
    """
    to_encode = data.copy()
    
    # Calcular fecha expiración
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    
    # Agregar claims estándar JWT
    to_encode.update({"exp": expire, "iat": datetime.now(timezone.utc)})
    
    # Codificar token
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    
    return encoded_jwt


def decode_token(token: str) -> Dict[str, Any]:
    """
    Decodifica y valida token JWT.
    
    Args:
        token: Token JWT string (del header Authorization: Bearer xxx).
        
    Returns:
        dict: Payload decodificado con claims (sub, rol_id, exp, iat).
        
    Raises:
        HTTPException: 401 si token inválido, expirado, o corrupto.
                  Incluye header WWW-Authenticate: Bearer para clientes.
                  
    Example:
        >>> try:
        ...     payload = decode_token(token)
        ...     print(payload["sub"])  # username
        ... except HTTPException as e:
        ...     print(e.detail)  # "Token inválido o expirado"
        
    Security:
        Valida: firma (SECRET_KEY), algoritmo (HS256), expiración (exp).
        Si cualquier validación falla → lanza 401 inmediatamente.
        NUNCA retornar info del error que ayude a atacante (solo "inválido/expirado").
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"}
        )


# =============================================================================
# FUNCIÓN DE AUTENTICACIÓN (Usuario + Password → User dict)
# =============================================================================

def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    """
    Autentica usuario por username/password contra BD.
    
    Args:
        username: Username o email del usuario.
        password: Contraseña en texto plano (se hasheará y comparará).
        
    Returns:
        dict: Datos del usuario si credenciales válidas:
              {"id": int, "username": str, "email": str, "rol_id": int, "rol_nombre": str}
        None: Si credenciales incorrectas o usuario inactivo.
              
    Security:
        - Consulta parameterizada (SQL injection safe)
        - Password verificada con timing-safe comparison (bcrypt)
        - Usuario inactivo retorna None (no error específico por seguridad)
        
    Note:
        Esta función NO crea sesión (stateless). Solo verifica credenciales.
        La "sesión" es el token JWT que se crea después con create_access_token().
    """
    with SessionLocal() as db:
        # Buscar usuario por username O email (login flexible)
        row = db.execute(text("""
            SELECT u.id, u.username, u.email, u.hashed_password, 
                   u.rol_id, u.activo, r.nombre as rol_nombre
            FROM usuarios u
            LEFT JOIN roles r ON u.rol_id = r.id
            WHERE u.username = :uname OR u.email = :uname
        """), {"uname": username}).fetchone()
        
        # Usuario no existe
        if not row:
            return None
            
        # Usuario inactivo (cuenta deshabilitada)
        if not row.activo:
            return None
            
        # Verificar contraseña
        if not verify_password(password, row.hashed_password):
            return None
            
        # Retornar datos sin password hash (NUNCA exponer en responses)
        return {
            "id": row.id,
            "username": row.username,
            "email": row.email,
            "rol_id": row.rol_id,
            "rol_nombre": row.rol_nombre
        }


from fastapi import Request

async def get_current_user(request: Request) -> Dict[str, Any]:
    """
    Extrae usuario actual desde token JWT en request.
    
    Uso en endpoints protegidos:
        from api.core.security import get_current_user
        
        @router.get("/perfil")
        def mi_perfil(current_user: dict = Depends(get_current_user)):
            return current_user  # {id, username, email, rol_id}
            
    Args:
        request: Objeto Request para leer cookies y headers.
              
    Returns:
        dict: Datos del usuario autenticado.
        
    Raises:
        HTTPException: 401 si token inválido/expirado.
        HTTPException: 401 si usuario no encontrado o inactivo.
    """
    # Intentar obtener token de la cookie
    token = request.cookies.get("access_token")
    
    # Fallback al header Authorization para compatibilidad con tests
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
        else:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
                headers={"WWW-Authenticate": "Bearer"}
            )
    else:
        if token.startswith("Bearer "):
            token = token.split(" ")[1]
    # Decodificar token (lanza 401 si inválido)
    payload = decode_token(token)
    
    username: str = payload.get("sub")
    
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sin identidad válida (sin claim 'sub')"
        )
    
    # Buscar usuario en BD (verificar que aún existe y está activo)
    with SessionLocal() as db:
        user = db.execute(text("""
            SELECT id, username, email, rol_id, activo
            FROM usuarios 
            WHERE username = :u
        """), {"u": username}).fetchone()
        
        if not user or not user.activo:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Usuario inactivo o no existe"
            )
        
        return {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "rol_id": user.rol_id
        }


def require_role(allowed_roles: list):
    """
    Generador de dependencias para RBAC (Role-Based Access Control).
    
    Uso:
        from api.core.security import require_role
        
        @router.delete("/usuarios/{user_id}")
        def eliminar_usuario(
            user_id: int,
            current_user: dict = Depends(get_current_user),
            role_checker: dict = Depends(require_role(["admin"]))
        ):
            # Solo admin puede eliminar usuarios
            ...
            
    Args:
        allowed_roles: Lista de nombres de roles permitidos 
                        (ej: ["admin"], ["admin", "gerencia"]).
                        
    Returns:
        Callable: Dependency que valida rol del usuario actual.
        
    Raises:
        HTTPException: 403 si usuario no tiene permiso.
        
    Example:
        # Endpoint solo para admin
        Depends(require_role(["admin"]))
        
        # Endpoint para admin O gerencia
        Depends(require_role(["admin", "gerencia"]))
        
        # Endpoint para ingeniero (puede calibrar)
        Depends(require_role(["admin", "ingeniero"]))
    """
    async def role_checker(user: dict = Depends(get_current_user)):
        """Valida que el usuario tenga uno de los roles permitidos."""
        # Obtener nombre del rol del usuario (requiere query adicional)
        with SessionLocal() as db:
            rol_row = db.execute(text("""
                SELECT r.nombre FROM roles r 
                JOIN usuarios u ON u.rol_id = r.id 
                WHERE u.id = :uid
            """), {"uid": user["id"]}).fetchone()
            
            if not rol_row:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Rol no encontrado para usuario {user['id']}"
                )
            
            rol_nombre = rol_row[0]
            
            if rol_nombre not in allowed_roles:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Acceso denegado. Rol '{rol_nombre}' no autorizado. "
                          f"Se requieren roles: {allowed_roles}"
                )
            
            # Retornar user + rol_info para uso posterior en endpoint
            return {**user, "rol_nombre": rol_nombre}
    
    return role_checker
