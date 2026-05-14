# Rule: BlueMetrics Core Architecture & Phase 7 Constraints (Telemetría IoT/SCADA)
## Context Activation
**Mode:** Always On
**Scope:** Entire Workspace (gemelo-hidraulico/)
---
## 🎯 ESTADO ACTUAL DEL PROYECTO (FASE 6 COMPLETADA + HARDENING)
✅ Stack: FastAPI + Celery (workers separados: `celery-general` concurrency=4, `celery-sim` concurrency=1, `celery-beat` activo) + PostgreSQL/PostGIS + Redis
✅ PK Compuesta: `nodos(municipio_id, id)`. TODO JOIN debe usar ambas columnas.
✅ SQL: SQLAlchemy 2.x SÍNCRONO (`text()` + dict). Prohibido ORM o interpolación insegura.
✅ IA: N-HiTS + STUMPY operativos. Stubs `predicciones_demanda`/`detecciones_anomalias` existen.
✅ Dashboards: Grafana v6.0 integral, variable `${municipio}` multi-select con patrón `('Todos' IN (...) OR ...)`.
🎯 **FASE 7 - TELEMETRÍA IoT/SCADA:** Ingesta HTTP, almacenamiento raw/promedios, fusión gemelo+sensores, alertas por desviación >15%. CERO mezcla de `resultados_simulacion` con `telemetria_*`.
---
## 🛡️ REGLAS TÉCNICAS INQUEBRANTABLES
### 1. Ingesta & Persistencia
- Endpoint `POST /api/v1/telemetria/ingesta` recibe JSON array, valida con Pydantic (rangos físicos), inserta en `telemetria_raw` vía batch `text()` + dict.
- `telemetria_raw`: retención 7 días (comentario SQL + tarea Celery de limpieza).
- `telemetria_promedios`: agregados 5min/1h, retención 2 años.
- `calidad_dato`: enum/string (`valido`, `fuera_rango`, `desconectado`, `calibrando`).
- NUNCA usar `INSERT` unitario en loop. Siempre batch con lista de dicts.

### 2. Fusión Gemelo + Sensores
- Mantener capas separadas: `resultados_simulacion` (simulado) vs `telemetria_promedios` (medido).
- Tarea Celery calcula `delta = valor_medido - valor_simulado`. Si `abs(delta) > 15%` → alerta en `alertas` tipo `desviacion_telemetria`.
- JOINs con `nodos` SIEMPRE: `ON t.nodo_id = n.id AND t.municipio_id = n.municipio_id`.
- Optimización: Usar `LEFT JOIN LATERAL` o CTEs para evitar queries N+1 al cruzar con simulaciones.

### 3. Colas Celery & Docker (POST-HARDENING)
- `celery-sim`: WNTR hidráulico/calidad (`--concurrency=1`, queue `simulacion`). AISLADO OBLIGATORIAMENTE.
- `celery-general`: Ingesta, agregación, fusión, limpieza, reportes (`--concurrency=4`, queue `general`).
- `celery-beat`: Programador central. Ejecuta agregación 5min y fusión horaria.
- ✅ `docker-compose.yml` YA FUE ACTUALIZADO en hardening pre-Fase 7. NO revertir split de workers.

### 4. Validación & Seguridad
- RBAC: `admin`, `ingeniero`. Endpoint de ingesta expuesto a red interna/SCADA, protegido por token o IP whitelist (documentado).
- Timezone: TODO en UTC. Grafana convierte a `America/Bogota`.
- Sintaxis Python: `py_compile` o `ast.parse` antes de cualquier `docker exec`.