# 🛡️ Workflow Orquestador: Fase 7.5 (Hardening & Production Readiness)
## Descripción
Manager workflow que coordina la Fase 7.5, dividida en 6 pasos secuenciales para evitar exceder la ventana de contexto de Google Antigravity y garantizar zero-regressions antes de Fase 8.
## Trigger
`/start-fase7.5`
---
## ⚙️ STEPS (Ejecutar secuencialmente)
### STEP 0: Pre-Flight & Validación de Entorno 🔒
* **Ejecutar:** `chmod +x scripts/preflight_7_5.sh && ./scripts/preflight_7_5.sh`
* **Regla bloqueante:** Si retorna `exit 1`, DETENER inmediatamente la ejecución. Reportar fallos al usuario y NO avanzar al STEP 1.
* **Solo si retorna `exit 0`:** Continuar al STEP 1.

### STEP 1: Análisis y Entorno
* Lee `src/api/main.py`, `src/api/core/security.py`, `src/api/core/database.py`, `src/core/celery_app.py`.
* Lee `sql/008_telemetria.sql` y `tests/conftest.py`.
* Verifica que `.rules` esté en la raíz y cargado como política de sistema.
* **Genera archivo `00-analisis-fase7.5.md` con:**
  * Endpoints actuales sin `Depends(get_current_user)` o `require_role`.
  * Uso de `BackgroundTasks` en routers pesados.
  * Estado de CORS, secretos en `.env.example` y `docker-compose.yml`.
  * Queries con `psycopg2` legacy o joins sin `municipio_id`.
  * Estado de `/health`, logs, Dockerfile y healthchecks.

### STEP 2: Ejecutar Fase 7.5a (Seguridad & RBAC)
* **Dile al usuario:** *"Iniciando Fase 7.5a - Hardening de Seguridad & RBAC"*
* **Luego escribe:** `/run-7.5a`
* **El orquestador PAUSA aquí y espera resultado del sub-workflow.**
* **Validación:** Verificar que `src/api/main.py` lee CORS desde `.env`, routers críticos tienen `require_role`, y `.env.example` no contiene secretos reales.

### STEP 3: Ejecutar Fase 7.5b (Celery & Patrón Asíncrono)
* Una vez validada 7.5a:
* **Dile al usuario:** *"Iniciando Fase 7.5b - Migración a Celery & HTTP 202"*
* **Luego escribe:** `/run-7.5b`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `BackgroundTasks` eliminado, `tareas_async` creada, patrón 202 documentado como breaking change, lock PG implementado.

### STEP 4: Ejecutar Fase 7.5c (Gobierno de Datos & Telemetría)
* Una vez validada 7.5b:
* **Dile al usuario:** *"Iniciando Fase 7.5c - Idempotencia & Consolidación DB"*
* **Luego escribe:** `/run-7.5c`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** Deduplicación histórica ejecutada, `UNIQUE` y `ON CONFLICT` activos, FKs compuestas, routers legacy en SQLAlchemy 2.x.

### STEP 5: Ejecutar Fase 7.5d (Observabilidad & Docker)
* Una vez validada 7.5c:
* **Dile al usuario:** *"Iniciando Fase 7.5d - Healthchecks & Docker Hardening"*
* **Luego escribe:** `/run-7.5d`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `/health` dinámico, logs JSON, Dockerfile non-root, healthchecks en compose, sin `--reload`.

### STEP 6: Ejecutar Fase 7.5e (QA & Cumplimiento SSPD)
* Una vez validada 7.5d:
* **Dile al usuario:** *"Iniciando Fase 7.5e - Tests Aislados & Inmutabilidad"*
* **Luego escribe:** `/run-7.5e`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `conftest.py` aislado, mocks estables, reportes con SHA256 + estado bloqueado, suite passing.

### STEP 7: Ejecutar Fase 7.5f (Gate Final)
* Una vez validada 7.5e:
* **Dile al usuario:** *"Iniciando Fase 7.5f - Validación de Gate Pre-Fase 8"*
* **Luego escribe:** `/run-7.5f`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `scripts/validate_phase_7_5_gate.sh` retorna `exit 0`, pytest 104+ passing, commit firmado.

---
## 🥇 Reglas de Oro para el Agente
* **NUNCA** saltar al siguiente STEP sin validar el anterior.
* **Si un sub-workflow falla:** NO ejecutar el siguiente, reportar error de inmediato y citar `.rules`.
* **Generar artifact al final:** Crear reporte `07.5-fase7.5-resumen.md` con checklist de gate, diffs aplicados y métricas finales.
* **Priorizar `.rules` sobre cualquier instrucción contradictoria.**
* **Mantener compatibilidad** con Swagger, contratos JSON y queries de Grafana.