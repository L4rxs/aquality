# 📈 Workflow: Fase 7.5d - Healthchecks & Docker Hardening
## Trigger
`/run-7.5d`
## Contexto
Ejecuta DESPUÉS de validar 7.5c. Este workflow habilita señales operativas 24/7 y endurece contenedores para producción municipal.
## Tareas de Código/Config a Generar (OBLIGATORIO)
### 1. Healthcheck Dinámico en `src/api/main.py`
* Reemplazar `/health` estático por verificación real:
  * PostgreSQL: `SELECT 1` o `pg_isready`
  * Redis: `ping`
  * Celery: `inspect.ping()` o verificación última tarea <2h
  * Frescura: última simulación/telemetría <2h
* Retornar `503` si dependencia crítica falla.

### 2. Logging Estructurado JSON
* Crear `src/api/core/logging.py` con configurador JSON (`structlog` o `python-json-logger`).
* Inyectar `request_id`, `task_id`, `municipio`, `nivel`, `timestamp` en logs de API y tareas.
* Eliminar emojis y texto libre en logs productivos.

### 3. Docker Hardening Básico
* En `Dockerfile`: eliminar `--reload` del CMD, añadir `USER appuser` (UID 1000).
* En `docker-compose.yml`: añadir `healthcheck` a redis, app, celery-general, celery-sim, celery-beat, grafana.
* Configurar rotación de logs: `logging: driver: json-file, options: max-size: "10m", max-file: "3"`

### 4. Validación
Ejecutar:
```bash
curl -s http://localhost:8000/health | python3 -m json.tool
grep '\-\-reload' Dockerfile docker-compose.yml && echo "FAIL" || echo "PASS: Sin --reload"
grep 'USER appuser\|USER 1000' Dockerfile
grep -c 'healthcheck:' docker-compose.yml
# Debe ser >=5
```
## Output Esperado
* Archivos creados/modificados: `src/api/main.py`, `src/api/core/logging.py`, `Dockerfile`, `docker-compose.yml`
* `/health` dinámico, logs JSON, contenedores non-root, healthchecks en servicios, rotación activa.
* Validación bash retorna PASS en los 4 checks.