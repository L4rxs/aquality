# Workflow: Orquestador Fase 4 (Escenarios Hidráulicos What-If)

## Descripción
Manager workflow que coordina la Fase 4, dividida en 3 pasos manejables para mantener calidad y no exceder ventana de contexto.

## Trigger
`/start-fase4`

## Dependencias
- Fase 3 COMPLETA (calibración automática funcional)
- Tablas `calibraciones`, `nodos_ajustados` existen en BD
- Router `calibration.py` registrado en `main.py`
- 24 tests de Fase 3 pasando

---

## ⚙️ STEPS (Ejecutar secuencialmente)

### STEP 0: Validación Pre-Fase
* Ejecutar: `docker exec -e PYTHONPATH=/app/src bm_app pytest tests/ -v --tb=short`
* Verificar que todos los tests existentes pasan (zero regressions)
* Ejecutar: `docker exec bm-postgres psql -U bmuser -d bluemetrics -c "\dt"`
* Confirmar tablas Fase 3 existen: `datos_facturacion`, `calibraciones`, `nodos_ajustados`
* **Si algún test falla:** NO continuar, reportar error inmediatamente

### STEP 1: Análisis y Entorno
* Leer `src/api/main.py` completo.
* Leer `src/api/routers/calibration.py` (patrón de código existente con BackgroundTasks).
* Leer `src/api/tasks/calibration.py` (patrón de tarea Celery con WNTR).
* Leer `src/api/core/config.py` (verificar rutas `INP_DIR`, `INP_BACKUP_DIR`).
* **Genera archivo `00-analisis-fase4.md` con:**
  * Endpoints existentes (debe mostrar `/api/v1/*` incluyendo calibración).
  * Patrón de código detectado (`SessionLocal` + `text()` + BackgroundTasks).
  * Tablas BD disponibles (`\dt` en PostgreSQL).
  * Estructura de carpetas ACTUAL.
  * Rutas `.inp` detectadas (`find /app/epanet -name "*.inp"`).

### STEP 2: Ejecutar Fase 4A (Router Escenarios)
* **Dile al usuario:** *"Iniciando Fase 4A - Router de Escenarios What-If"*
* **Luego escribe:** `/run-4a`
* **El orquestador PAUSA aquí y espera resultado del sub-workflow.**
* **Validación:** Verificar que `src/api/routers/scenarios.py` fue creado.
* **Validación:** Verificar que `main.py` incluye el import de scenarios router.
* **Validación:** `docker compose logs bm_app --tail 20` sin errores de import.

### STEP 3: Ejecutar Fase 4B (Task Celery + SQL)
* Una vez validada 4A (router funcional, endpoints responden):
* **Dile al usuario:** *"Iniciando Fase 4B - Task de Simulación Comparativa"*
* **Luego escribe:** `/run-4b`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `sql/004_escenarios_tables.sql` ejecutado sin errores.
* **Validación:** `src/api/tasks/scenarios.py` creado.
* **Validación:** Tarea registrada en Celery: `docker exec bm_app celery -A src.core.celery_app inspect registered`

### STEP 4: Ejecutar Fase 4C (Tests Pytest)
* Una vez validada 4B (task registrada, tablas creadas):
* **Dile al usuario:** *"Iniciando Fase 4C - Tests Automatizados Escenarios"*
* **Luego escribe:** `/run-4c`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `tests/test_escenarios.py` creado.
* **Validación:** Todos los tests pasan: `pytest tests/test_escenarios.py -v`
* **Validación:** Zero regressions en tests Fase 1-3.

### STEP 5: Reporte Final
* Generar `04-fase4-resumen.md` con:
  * Archivos creados/modificados
  * Tests agregados y resultados
  * Endpoints nuevos disponibles
  * Comandos de validación
  * Próximos pasos (Fase 5: Grafana o IA)

---

## 🥇 Reglas de Oro para el Agente

* **NUNCA** saltar al siguiente STEP sin validar el anterior.
* **Si un sub-workflow falla:** NO ejecutar el siguiente, reportar error de inmediato.
* **NUNCA modificar archivos de Fases anteriores** (calibration.py, auth.py, etc.)
* **SIEMPRE** verificar zero regressions después de cada STEP.
* **Generar artifact al final:** Crear reporte `04-fase4-resumen.md`.