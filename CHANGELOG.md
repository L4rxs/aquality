# Registro de Cambios (Changelog) - BlueMetrics

## v7.5.0 - 2026-05-16

### 🔒 Seguridad (7.5a)
- **Implementación de Rate Limiting**: Añadido middleware `SlowAPI` a nivel de aplicación para proteger todos los endpoints de la API contra abusos (100 peticiones/minuto por defecto).
- **Protección contra Path Traversal**: Blindaje del endpoint de descarga de reportes PDF (`/api/v1/reportes/descargar`) verificando que el nombre del archivo solicitado solo contenga caracteres alfanuméricos, guiones y puntos, bloqueando caracteres como `../` o `%2e`.
- **Refuerzo de RBAC**: Revisión exhaustiva de todos los routers de la API (`municipios.py`, `nodos.py`, `simulaciones.py`, `calibration.py`, `scenarios.py`) para exigir el token JWT válido y el rol requerido a través de la inyección de dependencias (`Depends(require_role(...))`).

### ⚙️ Orquestación Asíncrona (7.5b)
- **Migración a Celery**: Sustitución total de `BackgroundTasks` de FastAPI por tareas distribuidas en Celery. Los procesos de larga duración (calibración y simulación de escenarios) ahora devuelven un `202 Accepted` de inmediato.
- **Trazabilidad de Tareas**: Creada la tabla SQL `tareas_async` para persistir el ciclo de vida (estado, progreso, resultados o errores) de los procesos en background.
- **Endpoint de Polling Universal**: Añadido `GET /api/v1/tareas/{task_id}` para consultar de forma unificada el estado asíncrono desde el frontend.
- **Bloqueo Transaccional Concurrente**: Integración de `pg_advisory_xact_lock` en PostgreSQL para asegurar la protección mutua sobre los archivos `.inp` cuando múltiples simulaciones intentan operar simultáneamente.

### 🗃️ Gobierno de Datos (7.5c)
- **Consolidación SQLAlchemy**: Eliminación definitiva de todos los cursores crudos heredados de `psycopg2`. La capa `db_helpers` fue reescrita usando `SessionLocal()` y `text()`.
- **Inyección Obligatoria de Tenant**: Se forzó el filtro `municipio_id` en todas las consultas (JOINs y WHEREs) para prevenir cualquier riesgo de fuga de datos entre municipios.
- **Integridad e Idempotencia**: Creado el índice de restricción `uq_telemetria_ventana` `(municipio_id, nodo_id, tipo_sensor, ventana_inicio)` y añadido un upsert seguro (`ON CONFLICT DO UPDATE`) en `telemetry_tasks.py` para evitar datos duplicados.

### 🛡️ Docker y Despliegue Operativo (7.5d)
- **Healthcheck Activo**: Refactorización profunda de `/health` para que verifique activamente las conexiones de PostgreSQL y Redis, devolviendo HTTP 503 si el sistema se encuentra degradado.
- **Logging Estructurado**: Implementación de un formateador JSON (`api.core.logging.py`) para normalizar logs, facilitando su recolección y análisis centralizado.
- **Hardening de Docker**: 
  - Retirado el uso de `--reload` en uvicorn en contenedores productivos.
  - El contenedor de la aplicación ahora ejecuta bajo el usuario sin privilegios `appuser` (UID 1000).
  - Integración de validaciones `healthcheck` y rotación de logs JSON para todos los contenedores en `docker-compose.yml`.

### 🧪 QA & Cumplimiento Regulatorio (7.5e)
- **Inmutabilidad de Reportes SSPD**: Adición de campo `sha256_hash` a los reportes generados. Implementado un trigger a nivel base de datos (`trg_prevent_mod_bloqueado`) que previene operaciones `UPDATE` y `DELETE` si el estado es 'bloqueado'.
- **Tests Aislados de Orquestador**: Reescritura de pruebas de los módulos F3/F4 (Calibración y Escenarios) para validar el nuevo contrato `202 Accepted`. Adición de un test de carga/concurrencia para ratificar los bloqueos.
- **Saneamiento de Entorno de Pruebas**: Eliminadas las contraseñas crudas y `admin123` de las especificaciones de test (`tests/`).

### 📝 Documentación y Cierre (7.5f)
- **Gate Final**: Superada la matriz de validación automatizada de 18 criterios.
- **Registro de Cambios**: Actualizado `README.md` y `CHANGELOG.md` para reflejar el estado actual del sistema.

---

## [v7.0.0] - 2026-05-14 (Telemetría IoT/SCADA)
- Incorporación de endpoints de ingesta batch para datos de telemetría IoT.
- Inyección asincrónica y agregación en intervalos discretos (date_bin de 5 min).
- Tarea analítica con Celery comparando mediciones SCADA contra Simulaciones del Gemelo, levantando alertas operativas en umbrales de > 15% de desviación.
