# Workflow: Fase 6A - Balance Hídrico (Cálculo IANC)

## Trigger
`/run-6a`

## Contexto
Ejecuta DESPUÉS del análisis previo. Tablas de la Fase 6 ya existen en PostgreSQL.

## 🛠️ STEP 0: Migración Rápida (Ejecutar ANTES de crear código)
```sql
-- Agregar columna municipio_id si no existe (evita error de schema)
ALTER TABLE balance_hidrico ADD COLUMN IF NOT EXISTS municipio_id INTEGER REFERENCES municipios(id);
CREATE INDEX IF NOT EXISTS idx_balance_mun ON balance_hidrico(municipio_id);
```

## Tareas de Código a Generar (OBLIGATORIO)

### 1. Crear `src/api/tasks/balance_tasks.py`
```python
"""
Fase 6A: Tarea Celery para Balance Hídrico (IANC).
Entrada = Reservorios/Tanks. Consumido = Junctions.
"""
from datetime import datetime, timezone
from sqlalchemy import text
from api.core.database import SessionLocal
from core.celery_app import celery
from api.core.config import MUNICIPIOS

@celery.task(name="api.tasks.balance_tasks.calcular_balance_hidrico", queue="general")
def calcular_balance_hidrico():
    ts = datetime.now(timezone.utc)
    resultados = []
    with SessionLocal() as db:
        for mun_codigo in MUNICIPIOS:
            mun_row = db.execute(text("SELECT id FROM municipios WHERE codigo = :c"), {"c": mun_codigo}).fetchone()
            if not mun_row: continue
            mun_id = mun_row[0]

            last_ts_row = db.execute(text("SELECT MAX(timestamp) FROM resultados_simulacion WHERE municipio_id = :m"), {"m": mun_id}).fetchone()
            if not last_ts_row or not last_ts_row[0]: continue
            last_ts = last_ts_row[0]

            # JOIN COMPUESTO OBLIGATORIO
            bal = db.execute(text("""
                SELECT 
                    SUM(CASE WHEN n.tipo IN ('reservoir', 'tank') THEN ABS(rs.demanda) ELSE 0 END),
                    SUM(CASE WHEN n.tipo = 'junction' THEN rs.demanda ELSE 0 END)
                FROM resultados_simulacion rs
                JOIN nodos n ON rs.nodo_id = n.id AND rs.municipio_id = n.municipio_id
                WHERE rs.municipio_id = :m AND rs.timestamp = :t
            """), {"m": mun_id, "t": last_ts}).fetchone()

            if not bal or not bal[0]: continue
            entrada, consumido = float(bal[0]), float(bal[1])
            perdido = entrada - consumido
            ianc = round((perdido / entrada) * 100, 2) if entrada > 0 else 0.0
            alerta = ianc > 30.0

            db.execute(text("""
                INSERT INTO balance_hidrico (municipio_id, timestamp, caudal_entrada_ls, caudal_facturado_ls, caudal_perdido_ls, ianc_pct, alerta_regulatoria)
                VALUES (:m, :t, :e, :c, :p, :i, :a)
                ON CONFLICT DO NOTHING
            """), {"m": mun_id, "t": last_ts, "e": entrada, "c": consumido, "p": perdido, "i": ianc, "a": alerta})
            resultados.append(f"{mun_codigo}: IANC={ianc}%")
        db.commit()
    return {"estado": "exitoso", "detalle": resultados}
```

### 2. Crear `src/api/routers/balance.py`
```python
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/balance", tags=["Balance Hídrico"])

@router.get("/ianc")
def obtener_ianc(
    municipio: str = Query(None, description="Código municipio (ej: cerete)"), 
    current_user: dict = Depends(require_role(["admin", "gerencia", "ingeniero"]))
):
    with SessionLocal() as db:
        base_q = """
            SELECT b.timestamp, m.nombre, b.caudal_entrada_ls, b.caudal_facturado_ls, 
                   b.caudal_perdido_ls, b.ianc_pct, b.alerta_regulatoria
            FROM balance_hidrico b 
            JOIN municipios m ON b.municipio_id = m.id
        """
        if municipio:
            mun_check = db.execute(text("SELECT id FROM municipios WHERE codigo=:c"), {"c": municipio}).fetchone()
            if not mun_check:
                raise HTTPException(404, "Municipio no encontrado")
            q = text(base_q + " WHERE m.codigo = :c ORDER BY b.timestamp DESC LIMIT 24")
            res = db.execute(q, {"c": municipio}).fetchall()
        else:
            res = db.execute(text(base_q + " ORDER BY b.timestamp DESC LIMIT 48")).fetchall()

        if not res:
            return {"mensaje": "Sin datos de balance aún. Ejecute la tarea Celery.", "datos": []}

        datos = [{
            "timestamp": r[0].isoformat(),
            "municipio": r[1],
            "entrada_ls": float(r[2]),
            "facturado_ls": float(r[3]),
            "perdido_ls": float(r[4]),
            "ianc_pct": float(r[5]),
            "alerta_sspd": r[6]
        } for r in res]
        
        return {"total": len(datos), "datos": datos}
```

### 3. Modificaciones existentes
* **`src/api/main.py`:** `from api.routers import balance` y `app.include_router(balance.router)`
* **`src/core/celery_app.py`:** Agregar `"api.tasks.balance_tasks"` a `include` y al `beat_schedule`:
```python
"balance-hidrico": {
    "task": "api.tasks.balance_tasks.calcular_balance_hidrico",
    "schedule": crontab(minute=10),
    'options': {'queue': 'general'},
},
```

### 4. Validación
Ejecutar: `docker compose build api && docker compose up -d api bm-celery-general bm-celery-beat`
Verificar logs sin errores de importación.