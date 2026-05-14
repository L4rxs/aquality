# Workflow: Orquestador Fase 7 (Telemetría IoT + Fusión Gemelo)
## Descripción
Manager workflow que coordina la Fase 7 en 4 pasos secuenciales. Evita exceder contexto del IDE y garantiza validación por etapa.
## Trigger
`/start-fase7`
---
## ⚙️ STEPS (Ejecutar secuencialmente)
### STEP 1: Análisis y Entorno
* Lee `src/api/main.py`, `src/core/celery_app.py`, `src/api/routers/kpis.py`, `src/api/core/database.py`.
* Confirma PK compuesta, colas, patrón `text()`, y estructura actual.
* **Genera `00-analisis-fase7.md`** con: endpoints activos, colas, tablas existentes, estructura de carpetas.
* **VALIDACIÓN CRÍTICA:** Confirmar que `nodos` usa `(municipio_id, id)` y que no se tocará `docker-compose.yml`.

### STEP 2: Ejecutar Fase 7A (Schema + Ingesta HTTP)
* Dile al usuario: *"Iniciando Fase 7A - Schema Telemetría y Endpoint de Ingesta"*
* Escribe: `/run-7a`
* PAUSA y espera validación: `sql/007_telemetria.sql` creado, `telemetria.py` router creado, sintaxis OK.

### STEP 3: Ejecutar Fase 7B (Fusión Gemelo+Sensores y Alertas)
* Validada 7A → Dile: *"Iniciando Fase 7B - Agregación, Fusión y Desviaciones"*
* Escribe: `/run-7b`
* PAUSA y espera validación: `telemetry_tasks.py` creado, endpoint fusión registrado, lógica delta >15% implementada.

### STEP 4: Ejecutar Fase 7C (Tests y Zero Regressions)
* Validada 7B → Dile: *"Iniciando Fase 7C - Tests Pytest y Validación Cero Regresiones"*
* Escribe: `/run-7c`
* PAUSA y espera: `tests/test_fase7.py` creado y `pytest` 100% passed.

### STEP 5: Cierre y Reporte
* Genera `07-fase7-resumen.md` con: tablas creadas, endpoints, tareas Celery, tests passing, notas de integración.
---
## 🥇 Reglas de Oro para el Agente
* NUNCA saltar STEP sin validar el anterior.
* Si un sub-workflow falla: NO ejecutar siguiente, reportar error, DETENERSE.
* NO modificar Fases 1-6. Solo append/merge en `main.py` y `celery_app.py`.
* SQL SIEMPRE `text()` + dict. JOINs con PK compuesta.
* Al final, generar artifact `07-fase7-resumen.md`.