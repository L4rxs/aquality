# ⚡ Workflow: Fase 7.5b - Migración a Celery & Patrón HTTP 202
## Trigger
`/run-7.5b`
## Contexto
Ejecuta DESPUÉS de validar 7.5a. Este workflow descarga cómputo pesado a workers, garantiza trazabilidad y evita bloqueos de Uvicorn.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Crear Tabla Transversal de Tareas `sql/009_tareas_async.sql`
* Generar migración con:
  ```sql
  CREATE TABLE IF NOT EXISTS tareas_async (
    id VARCHAR(50) PRIMARY KEY,
    tipo_tarea VARCHAR(50) NOT NULL,
    referencia_id INTEGER NOT NULL,
    municipio_id INTEGER NOT NULL,
    estado VARCHAR(20) DEFAULT 'PENDIENTE',
    resultado JSONB,
    error TEXT,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ
  );
  CREATE INDEX IF NOT EXISTS idx_tareas_async_ref ON tareas_async(tipo_tarea, referencia_id);
  CREATE INDEX IF NOT EXISTS idx_tareas_async_mun ON tareas_async(municipio_id, estado);
  ```
* Aplicar: `docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/009_tareas_async.sql`

### 2. Crear Router de Estado `src/api/routers/tareas.py`
* Implementar `GET /api/v1/tareas/{task_id}` que consulte primero `tareas_async` y luego `AsyncResult(task_id)`.
* Retornar JSON: `{state, result, error, progress, started_at, completed_at}`.

### 3. Registrar Router en `src/api/main.py`
* Añadir import: `from api.routers import tareas`
* Registrar en app: `app.include_router(tareas.router, prefix="/api/v1/tareas", tags=["Tareas Async"])`
* Validar que Swagger muestre el nuevo tag y endpoint.

### 4. Migrar Routers Pesados a Celery (Breaking Change Controlado)
* En `calibration.py`, `scenarios.py`, `reportes.py`:
  * Eliminar `BackgroundTasks`.
  * Usar `celery_app.send_task()` o importar `@celery.task`.
  * **BREAKING CHANGE:** Cambiar respuesta HTTP a `202 Accepted` con body `{task_id, status_url, estimated_seconds}`.
  * Añadir header `X-Async-Migration: 7.5` en respuestas 202.
  * Actualizar docstring: `⚠️ v7.5: Endpoint migrado a asíncrono. Use GET /tareas/{task_id} para polling.`
  * Insertar registro en `tareas_async` al disparar la tarea.
* Enrutar WNTR a cola `simulacion` (concurrency=1), PDF/reportes a `general` (concurrency=4).

### 5. Implementar Lock de Modelos `.inp`
* En tareas que toquen `.inp`, añadir antes de la operación:
  `SELECT pg_advisory_xact_lock(hashtext('inp_lock_' || :municipio_codigo))`
* Envolver en `with db.begin():` para garantizar liberación en COMMIT/ROLLBACK.

### 6. Validación
Ejecutar:
```bash
grep -r 'BackgroundTasks\|add_task' src/api/routers/{calibration,scenarios,reportes}.py && echo "FAIL" || echo "PASS: 0 BackgroundTasks"
grep -r 'status_code=202\|task_id' src/api/routers/{calibration,scenarios,reportes}.py | wc -l
# Debe mostrar >0
grep -r 'pg_advisory_xact_lock' src/api/tasks/ src/tasks/ && echo "PASS: Lock PG" || echo "FAIL: Sin lock"
docker exec bm_postgres psql -U bmuser -d bluemetrics -c "\dt tareas_async" | grep -q tareas_async && echo "PASS: Tabla creada" || echo "FAIL"
curl -s http://localhost:8000/docs | grep -q "Tareas Async" && echo "PASS: Router registrado" || echo "FAIL: Router no visible en Swagger"
```
## Output Esperado
* Archivos creados/modificados: `sql/009_tareas_async.sql`, `src/api/routers/tareas.py`, `src/api/main.py`, `src/api/routers/{calibration,scenarios,reportes}.py`, `src/api/tasks/{calibration,scenarios,report_tasks}.py`
* Patrón 202 + polling funcional, breaking change documentado, tabla transversal activa, lock PG transaccional, router registrado en main.py.
* Validación bash retorna PASS en los 5 checks.