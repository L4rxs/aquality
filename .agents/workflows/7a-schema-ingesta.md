# Workflow: Fase 7A - Schema Telemetría + Ingesta HTTP
## Trigger
`/run-7a`
## Contexto
Ejecuta tras STEP 1. Crea tablas y endpoint de ingesta para sensores/SCADA.
## Tareas de Código a Generar (OBLIGATORIO)
### 1. Crear `sql/007_telemetria.sql`
```sql
-- Fase 7A: Tablas de Telemetría IoT/SCADA
-- Retención sugerida: raw=7d, promedios=2y (gestionado por tarea Celery de limpieza)
CREATE TABLE IF NOT EXISTS telemetria_raw (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER NOT NULL,
    nodo_id VARCHAR(50) NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    tipo_sensor VARCHAR(20) CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
    valor NUMERIC(10,4),
    calidad_dato VARCHAR(20) DEFAULT 'valido',
    recibido_en TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_telem_raw_time ON telemetria_raw(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_telem_raw_node ON telemetria_raw(nodo_id, timestamp DESC);
COMMENT ON TABLE telemetria_raw IS 'Datos crudos de sensores. Retención 7 días.';

CREATE TABLE IF NOT EXISTS telemetria_promedios (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER NOT NULL,
    nodo_id VARCHAR(50) NOT NULL,
    ventana_inicio TIMESTAMPTZ NOT NULL,
    ventana_fin TIMESTAMPTZ NOT NULL,
    tipo_sensor VARCHAR(20) NOT NULL,
    valor_prom NUMERIC(10,4),
    valor_min NUMERIC(10,4),
    valor_max NUMERIC(10,4),
    muestras INTEGER
);
CREATE INDEX IF NOT EXISTS idx_telem_prom_window ON telemetria_promedios(ventana_inicio DESC, nodo_id);
COMMENT ON TABLE telemetria_promedios IS 'Agregados 5min/1h. Retención 2 años.';
```
### 2. Crear `src/api/routers/telemetria.py`
```python
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from datetime import datetime, timezone
from typing import List
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.security import require_role

router = APIRouter(prefix="/api/v1/telemetria", tags=["Telemetría IoT"])

class LecturaSchema(BaseModel):
    municipio_id: int
    nodo_id: str
    timestamp: datetime
    tipo_sensor: str
    valor: float
    calidad_dato: str = "valido"

    @field_validator("valor")
    @classmethod
    def validar_rango_fisico(cls, v, info):
        tipo = info.data.get("tipo_sensor")
        rangos = {"presion": (0, 120), "caudal": (0, 500), "cloro": (0, 5)}
        if tipo in rangos:
            min_v, max_v = rangos[tipo]
            if not (min_v <= v <= max_v):
                info.data["calidad_dato"] = "fuera_rango"
        return v

@router.post("/ingesta")
def ingesta_telemetria(
    lecturas: List[LecturaSchema],
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    if not lecturas:
        raise HTTPException(400, "Array vacío")
    with SessionLocal() as db:
        query = text("""
            INSERT INTO telemetria_raw (municipio_id, nodo_id, timestamp, tipo_sensor, valor, calidad_dato)
            VALUES (:m, :n, :t, :tipo, :v, :c)
        """)
        params = [
            {
                "m": l.municipio_id, "n": l.nodo_id,
                "t": l.timestamp.replace(tzinfo=timezone.utc),
                "tipo": l.tipo_sensor, "v": l.valor, "c": l.calidad_dato
            } for l in lecturas
        ]
        db.execute(query, params)
        db.commit()
    return {"recibidos": len(lecturas), "errores": [], "timestamp": datetime.now(timezone.utc).isoformat()}
```
### 3. Modificaciones existentes
* **`src/api/main.py`:** `from api.routers import telemetria` + `app.include_router(telemetria.router)`
* Validar sintaxis: `python -m py_compile src/api/routers/telemetria.py`
### 4. Validación
Ejecutar: `docker compose build app && docker compose up -d app`
Verificar logs sin errores. Disparar prueba:
```powershell
$TOKEN = (Invoke-RestMethod -Uri "http://localhost:8000/api/v1/auth/login" -Method Post -Body "username=admin&password=admin123" -ContentType "application/x-www-form-urlencoded").access_token
$BODY = @(
  @{municipio_id=1; nodo_id="J-1"; timestamp=(Get-Date).ToUniversalTime().ToString("o"); tipo_sensor="presion"; valor=25.5}
) | ConvertTo-Json -Depth 2
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/telemetria/ingesta" -Method Post -Headers @{Authorization="Bearer $TOKEN"} -ContentType "application/json" -Body $BODY
```
🛑 DETÉNTE tras mostrar resultado. NO avances a 7B hasta confirmación.