-- =============================================================================
-- 024: Celery robusto (F3) — seguimiento de tareas, reintentos e idempotencia
-- =============================================================================
-- Toda tarea que pide un usuario se registra en tareas_async ANTES de enviarse
-- a Celery (con un task_id generado por la API). La base común TareaRastreada
-- (src/core/tareas.py) actualiza aquí el estado, los intentos y la hora de
-- inicio; la limpieza periódica del beat marca FAILED lo que lleve más del
-- doble de su límite de tiempo en PENDIENTE o IN_PROGRESS.
--
-- task_id en calibraciones y reportes_generados (y único en audit_runs): una
-- tarea reentregada por Celery (task_acks_late) con el mismo task_id no
-- duplica filas.
-- Idempotente.
-- =============================================================================

-- La auditoría de un proyecto nuevo no tiene red asociada
ALTER TABLE tareas_async ALTER COLUMN municipio_id DROP NOT NULL;

ALTER TABLE tareas_async ADD COLUMN IF NOT EXISTS nombre_tarea VARCHAR(150);
ALTER TABLE tareas_async ADD COLUMN IF NOT EXISTS intentos     INTEGER NOT NULL DEFAULT 0;
ALTER TABLE tareas_async ADD COLUMN IF NOT EXISTS limite_s     INTEGER;
ALTER TABLE tareas_async ADD COLUMN IF NOT EXISTS iniciado_en  TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_tareas_async_estado ON tareas_async (estado, creado_en);

COMMENT ON COLUMN tareas_async.intentos IS
'Veces que un worker empezó la tarea. Más de una significa que Celery la reentregó (worker caído) o la reintentó.';
COMMENT ON COLUMN tareas_async.limite_s IS
'Límite duro de tiempo de la tarea (s) al encolarla. La limpieza marca FAILED a las 2× sin respuesta.';

ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS task_id VARCHAR(60);
CREATE UNIQUE INDEX IF NOT EXISTS uq_calibraciones_task_id
    ON calibraciones (task_id) WHERE task_id IS NOT NULL;

ALTER TABLE reportes_generados ADD COLUMN IF NOT EXISTS task_id VARCHAR(60);
CREATE UNIQUE INDEX IF NOT EXISTS uq_reportes_generados_task_id
    ON reportes_generados (task_id) WHERE task_id IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_audit_runs_task_id
    ON audit_runs (task_id) WHERE task_id IS NOT NULL;
