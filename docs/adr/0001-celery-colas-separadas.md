# 0001 — Celery + Redis con colas separadas y tareas rastreadas

**Contexto.** Las simulaciones WNTR, las auditorías y la IA tardan de segundos a
minutos y no pueden bloquear la API. Un worker caído perdía la tarea y dejaba su
registro en "ejecutando" para siempre (auditoría de noviembre de 2026).

**Decisión.** Celery con Redis como broker y colas por tipo de trabajo (`general`,
`simulacion_batch`, `simulacion_interactiva`, `auditoria`, `ml`). `task_routes` es la
única fuente de rutas y `LIMITES` la de los tiempos. Toda tarea hereda de
`TareaRastreada` (`src/core/tareas.py`): la API registra la tarea en `tareas_async` antes
de enviarla (`encolar()`), `acks_late` y `reject_on_worker_lost`, y una limpieza
periódica marca error lo que lleve más del doble de su límite.

**Consecuencias.** Una tarea nunca queda colgada sin explicación; el frontend sondea
`/tareas/{id}` con plazo y reintento (paso 0 de F10a). Redis no se respalda: las sesiones
son efímeras y las tareas abiertas se cierran con un motivo al restaurar (F7).

**Actualización (E0i3, diciembre de 2026).** La decisión no cambia; los nombres pasan al
inglés: colas `default` (antes `general`), `simulation_batch` (`simulacion_batch`),
`simulation_interactive` (`simulacion_interactiva`), `audit` (`auditoria`) y `ml`; clase
`TrackedTask` y función `enqueue()` en `src/core/tracked_task.py`; tabla `async_tasks`.
