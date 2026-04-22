"""
Módulo: deps (Dependencias FastAPI)
Autor: BlueMetrics Agent [Fase 2 - Migración SQLAlchemy]
Fecha: 2025-01-15
Versión: 2.0.0

Descripción:
  Dependencias inyectables para routers FastAPI.
  
  Migrado de psycopg2 puro (Fase 1) a SQLAlchemy Core síncrono (Fase 2).
  
  Exporta única función: get_db()
  - Retorna Generator[Session, None, None] para uso con Depends()
  - Los routers la usan así:
    
    from api.deps import get_db
    
    @router.get("/nodos")
    def get_nodos(db: Session = Depends(get_db)):
        rows = db.execute(text("SELECT * FROM nodos")).fetchall
        return [row._asdict() for row in rows]
  
  Nota: Los scripts CLI (src/orchestrator/, src/epanet/) continúan 
  usando psycopg2 directo. Solo la API FastAPI usa esta dependencia.
"""

from typing import Generator
from sqlalchemy.orm import Session
from api.core.database import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """
    Provee sesión de base de datos SQLAlchemy para endpoints FastAPI.
    
    Reemplaza antigua función get_db_cursor() que retornaba psycopg2 cursor.
    Ahora retorna sesión SQLAlchemy compatible con db.execute(text()).
    
    Uso típico en router:
        from api.deps import get_db
        from fastapi import Depends
        
        @router.get("/recurso")
        def listar_recurso(db: Session = Depends(get_db)):
            with db.begin():  # Transacción explícita (opcional)
                rows = db.execute(text("SELECT * FROM tabla")).fetchall()
            return rows
    
    Yields:
        Session: Sesión SQLAlchemy activa y conectada a PostGIS.
        
    Lifecycle:
        - Abre conexión al entrar al endpoint (yield)
        - Cierra automáticamente al terminar (finally block)
        - Libera conexión al pool incluso si hay excepción
    
    Example:
        >>> from api.deps import get_db
        >>> from fastapi import FastAPI, Depends
        >>> 
        >>> app = FastAPI()
        >>> 
        >>> @app.get("/health")
        >>> def health(db: Session = Depends(get_db)):
        ...     db.execute(text("SELECT 1"))
        ...     return {"status": "ok", "db": "connected"}
        
    Note:
        Siempre usar como dependency de FastAPI (Depends(get_db)).
        NUNCA instanciar SessionLocal() directamente en routers o tasks.
        Para Celery tasks, usar SessionLocal() manualmente (no este generator).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
