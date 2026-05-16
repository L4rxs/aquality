# Workflow: Fase 7B - Agregación, Fusión y Alertas por Desviación
## Trigger
`/run-7b`
## Contexto
Ejecuta tras validar 7A. Crea tarea Celery de agregación/fusión y endpoint de consulta.
## Tareas de Código a Generar (OBLIGATORIO)
### 1. Crear `src/api/tasks/telemetry_tasks.py`
```python
from celery import shared_task
from datetime import datetime, timedelta, timezone
from sqlalchemy import text
from api.core.database import SessionLocal
from api.core.config import MUNICIPIOS

@shared_task(queue="general", name="api.tasks.telemetry_tasks.agregar_fusionar_telemetria")
def agregar_fusionar_telemetria():
    with SessionLocal() as db:
        # 1. Agregar raw -> promedios (ventanas fijas de 5 min con date_bin PG14+)
        db.execute(text("""
            INSERT INTO telemetria_promedios (municipio_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor, valor_prom, valor_min, valor_max, muestras)
            SELECT municipio_id, nodo_id, 
                   date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') as v_ini,
                   date_bin('5 minutes', timestamp, TIMESTAMP '2000-01-01') + INTERVAL '5 minutes' as v_fin,
                   tipo_sensor, AVG(valor), MIN(valor), MAX(valor), COUNT(*)
            FROM telemetria_raw
            WHERE timestamp > NOW() - INTERVAL '10 minutes' AND calidad_dato = 'valido'
            GROUP BY municipio_id, nodo_id, v_ini, v_fin, tipo_sensor
        """))
        db.commit()
        
        # 2. Calcular desviación vs simulación (LEFT JOIN LATERAL para evitar N+1)
        alertas = 0
        rows = db.execute(text("""
            SELECT p.municipio_id, p.nodo_id, p.valor_prom as medido, r.presion as simulado
            FROM telemetria_promedios p
            LEFT JOIN LATERAL (
                SELECT presion FROM resultados_simulacion r 
                WHERE r.nodo_id = p.nodo_id AND r.municipio_id = p.municipio_id 
                ORDER BY r.timestamp DESC LIMIT 1
            ) r ON true
            WHERE p.ventana_fin > NOW() - INTERVAL '1 hour' AND p.tipo_sensor = 'presion'
        """)).fetchall()
        
        for r in rows:
            if r.simulado and r.simulado > 0:
                delta_pct = abs(r.medido - r.simulado) / r.simulado * 100
                if delta_pct > 15:
                    db.execute(text("""
                        INSERT INTO alertas (municipio_id, nodo_id, tipo, severidad, descripcion, accion_sugerida)
                        VALUES (:m, :n, 'desviacion_telemetria', 'alta', 
                                :desc, 'Verificar sensor o fuga física')
                    """), {"m": r.municipio_id, "n": r.nodo_id, "desc": f"Desviación {delta_pct:.1f}% (med:{r.medido:.2f} sim:{r.simulado:.2f})"})
                    alertas += 1
        db.commit()
    return {"agregados": "ok", "alertas_desviacion": alertas}
```
### 2. Crear endpoint en `src/api/routers/telemetria.py` (append)
```python
@router.get("/fusion/{nodo_id}")
def consultar_fusion(
    nodo_id: str,
    municipio_id: int = Query(...),
    current_user: dict = Depends(require_role(["admin", "ingeniero"]))
):
    with SessionLocal() as db:
        res = db.execute(text("""
            SELECT p.valor_prom as medido, r.presion as simulado, 
                   p.valor_prom - r.presion as delta, p.ventana_fin as tiempo
            FROM telemetria_promedios p
            LEFT JOIN resultados_simulacion r ON r.nodo_id = p.nodo_id AND r.municipio_id = p.municipio_id
            WHERE p.nodo_id = :n AND p.municipio_id = :m
            ORDER BY p.ventana_fin DESC LIMIT 24
        """), {"n": nodo_id, "m": municipio_id}).fetchall()
        return {"datos": [{"medido": r[0], "simulado": r[1], "delta": r[2], "tiempo": r[3].isoformat() if r[3] else None} for r in res]}
```
### 3. Modificaciones
* **`src/api/main.py`:** Ya registrado.
* **`src/core/celery_app.py`:** Añadir `"api.tasks.telemetry_tasks"` a `include` y al `beat_schedule`:
```python
"telemetria-agregar-fusion": {"task": "api.tasks.telemetry_tasks.agregar_fusionar_telemetria", "schedule": crontab(minute="*/5"), "options": {"queue": "general"}}
```
### 4. Validación
`py_compile`, `docker compose up -d app celery-worker`, verificar logs.
🛑 DETÉNTE tras validación. NO avances a 7C.