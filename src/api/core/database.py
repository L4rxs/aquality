# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Módulo: database
Fecha: 2025-01-15
Versión: 2.0.0
Dependencias: sqlalchemy, python-dotenv, os

Descripción:
  Configura conexión a PostgreSQL/PostGIS usando SQLAlchemy Core síncrono.
  Provee engine con connection pooling y SessionLocal para inyección 
  de dependencias en FastAPI endpoints.
  
  Patrón adoptado: SQLAlchemy Core + text() (NO ORM).
  Justificación: Geoespacial PostGIS optimizado, performance WNTR, 
  zero regression de Fase 1.
"""

# =============================================================================
# 1. IMPORTS (Orden estricto: stdlib → third-party → locales)
# =============================================================================

import os
from typing import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool
from dotenv import load_dotenv

# =============================================================================
# 2. CONFIGURACIÓN
# =============================================================================

# Cargar variables de entorno desde .env
load_dotenv()

# Obtener URL de base de datos
# Soporta DATABASE_URL (para contenedores Docker) o DATABASE_URL_HOST (legacy)
DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_HOST")

if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL o DATABASE_URL_HOST no encontrada en variables de entorno. "
        "Verificar que existe archivo .env con la configuración."
    )

# =============================================================================
# 3. ENGINE (Conexión global con pooling)
# =============================================================================

engine = create_engine(
    DATABASE_URL,
    pool_size=20,              # Máximo 20 conexiones simultáneas
    max_overflow=10,           # Permitir hasta 10 extra bajo carga
    pool_pre_ping=True,       # Verificar conexión antes de usar (detectar caídas)
    pool_recycle=3600,        # Reciclar conexiones cada 1 hora (evitar stale)
    echo=False                # False en producción (True para debug SQL)
)

# =============================================================================
# 4. SESSION LOCAL (Fábrica de sesiones)
# =============================================================================

SessionLocal = sessionmaker(
    autocommit=False,         # Requiere commit() explícito (seguro)
    autoflush=False,          # No auto-flush (control manual)
    bind=engine               # Usar engine configurado arriba
)

# =============================================================================
# 5. DEPENDENCY INJECTION (Para FastAPI routers)
# =============================================================================

def get_db() -> Generator[Session, None, None]:
    """
    Generador de sesiones de base de datos para inyección en FastAPI.
    
    Uso en endpoints:
        @router.get("/ejemplo")
        def endpoint(db: Session = Depends(get_db)):
            rows = db.execute(text("SELECT...")).fetchall()
    
    Yields:
        Session: Sesión SQLAlchemy activa y lista para queries.
    
    Cierra automáticamente la sesión al finalizar el request,
    incluso si ocurre una excepción (garantiza liberar conexión al pool).
    
    Example:
        >>> from app.core.database import get_db
        >>> from fastapi import Depends
        >>> 
        >>> @app.get("/health")
        >>> def health(db: Session = Depends(get_db)):
        ...     db.execute(text("SELECT 1"))
        ...     return {"status": "ok"}
        
    Note:
        Siempre usar dentro de 'with' o como dependency de FastAPI.
        NUNCA instanciar SessionLocal() directamente en routers.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# =============================================================================
# 6. FUNCIÓN DE VERIFICACIÓN (Para tests y health checks)
# =============================================================================

def test_connection() -> bool:
    """
    Verifica que la conexión a PostgreSQL/PostGIS funciona correctamente.
    
    Returns:
        bool: True si la conexión es exitosa, False si hay error.
        
    Example:
        >>> from app.core.database import test_connection
        >>> if test_connection():
        ...     print("BD OK")
        ... else:
        ...     print("BD FALLA")
    """
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1"))
            return True
    except Exception as e:
        print(f"Error conectando a BD: {e}")
        return False

# =============================================================================
# 7. METADATA (Información de versión para debugging)
# =============================================================================

__version__ = "2.0.0"
__pattern__ = "SQLAlchemy_Core_Sync"  # Patrón adoptado
__compatibility__ = "PostgreSQL 15+ / PostGIS 3.3+"
