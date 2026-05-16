# Workflow: Orquestador Fase 6 (Balance Hídrico + Calidad + Reportes)

## Descripción
Manager workflow que coordina la Fase 6, dividida en 4 pasos manejables para evitar exceder la ventana de contexto del IDE (límite ~12,000 chars).

## Trigger
`/start-fase6`

---

## ⚙️ STEPS (Ejecutar secuencialmente)

### STEP 1: Análisis y Entorno
* Lee `src/api/main.py` completo.
* Lee `src/core/celery_app.py` (confirmar includes y beat_schedule actual).
* Lee `src/api/routers/kpis.py` (patrón de código Fase 5 existente).
* Lee `src/api/core/database.py` (confirmar `SessionLocal` síncrono).
* **Genera archivo `00-analisis-fase6.md` con:**
  * Endpoints existentes (debe mostrar `/api/v1/kpis/*`, `/api/v1/calibracion/*`).
  * Patrón de código detectado (`require_role` + `text()` + return dict/lista).
  * Tablas BD disponibles (ejecutar mentalmente `\dt` sabiendo que existen las 6 nuevas de Fase 6).
  * Estructura de carpetas ACTUAL.
  * **VALIDACIÓN CRÍTICA:** Confirmar que la tabla `nodos` usa PK compuesta `(municipio_id, id)`.

### STEP 2: Ejecutar Fase 6A (Balance Hídrico - IANC)
* **Dile al usuario:** *"Iniciando Fase 6A - Balance Hídrico y Cálculo IANC"*
* **Luego escribe:** `/run-6a`
* **El orquestador PAUSA aquí y espera resultado del sub-workflow.**
* **Validación:** Verificar que `src/api/tasks/balance_tasks.py` fue creado.
* **Validación:** Verificar que `src/api/routers/balance.py` fue creado y registrado en `main.py`.

### STEP 3: Ejecutar Fase 6B (Calidad del Agua - WNTR Quality)
* Una vez validada 6A (Router responde 200/401):
* **Dile al usuario:** *"Iniciando Fase 6B - Simulación de Calidad del Agua (Cloro/Edad)"*
* **Luego escribe:** `/run-6b`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `quality_tasks.py` creado. **OJO:** Confirmar que la tarea usa la cola `simulacion` (concurrency=1).
* **Validación:** Endpoint `/api/v1/calidad/cloro` registrado.

### STEP 4: Ejecutar Fase 6C (Reportes SSPD - PDFs)
* Una vez validada 6B (Task de calidad no crashea al importar):
* **Dile al usuario:** *"Iniciando Fase 6C - Generación de Reportes PDF (ReportLab)"*
* **Luego escribe:** `/run-6c`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `report_tasks.py` creado.
* **Validación:** Endpoint descarga PDF registrado en `main.py`.

### STEP 5: Ejecutar Fase 6D (Tests y Regresiones OBLIGATORIO)
* Una vez validada 6C (Todo importado sin errores):
* **Dile al usuario:** *"Iniciando Fase 6D - Tests Pytest y Validación Cero Regresiones"*
* **Luego escribe:** `/run-6d`
* **El orquestador PAUSA aquí y espera resultado final.**
* **Validación:** `tests/test_fase6.py` creado.
* **Validación EJECUTAR EL COMANDO:** `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase6.py -v --tb=short`
* **CRITERIO DE ÉXITO:** Todo debe estar en verde (passed). Si hay 1 fallo, corregir antes de generar reporte.

---

## 🥇 Reglas de Oro para el Agente
* **NUNCA** saltar al siguiente STEP sin validar el anterior.
* **Si un sub-workflow falla:** NO ejecutar el siguiente, reportar error de inmediato.
* **Al final de STEP 5:** Generar artifact `06-fase6-resumen.md` con el output del pytest.