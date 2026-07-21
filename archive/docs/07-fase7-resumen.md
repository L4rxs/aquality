# 📊 BlueMetrics v7.0 — Fase 7: Telemetría IoT/SCADA — Resumen

**Fecha:** 2026-05-14  
**Versión:** 7.0.0  
**Estado:** ✅ Código generado, sintaxis validada. Pendiente: ejecución Docker + pytest.

---

## 🏗️ Archivos Creados/Modificados

### Nuevos
| Archivo | Descripción | Líneas |
|---|---|---|
| `sql/008_telemetria.sql` | Schema: `telemetria_raw` + `telemetria_promedios` + índices + ALTER alertas | ~87 |
| `src/api/routers/telemetria.py` | Endpoints: POST ingesta + GET fusión | ~213 |
| `src/api/tasks/telemetry_tasks.py` | Tareas Celery: agregación + fusión + limpieza | ~190 |
| `tests/test_fase7.py` | Suite pytest: 23 tests (7A+7B+ZR) | ~280 |

### Modificados (append/merge only)
| Archivo | Cambio |
|---|---|
| `src/api/main.py` | +2 líneas: import + include_router telemetria |
| `src/core/celery_app.py` | +1 módulo en include, +2 entradas en beat_schedule |

### NO tocados (guardrails)
- ❌ `docker-compose.yml` — intacto
- ❌ Fases 1-6 — sin modificaciones destructivas

---

## 📐 Schema (008_telemetria.sql)

### Tablas
| Tabla | PK | Retención | Índices |
|---|---|---|---|
| `telemetria_raw` | `id BIGSERIAL` | **7 días** (Celery cleanup) | `(municipio_id, nodo_id, timestamp DESC)`, `(timestamp DESC)` |
| `telemetria_promedios` | `id BIGSERIAL` | **2 años** | `(ventana_inicio DESC, nodo_id)`, `(municipio_id, nodo_id, ventana_inicio DESC)` |

### ALTER TABLE
- `alertas.tipo`: añadido `'desviacion_telemetria'`
- `alertas.severidad`: añadido `'alta'`

---

## 🔌 Endpoints

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| `POST` | `/api/v1/telemetria/ingesta` | admin, ingeniero | Batch insert sensores SCADA |
| `GET` | `/api/v1/telemetria/fusion/{nodo_id}?municipio_id=N` | admin, ingeniero | Comparación medido vs simulado |

### Validaciones Pydantic (LecturaSchema)
- `tipo_sensor`: CHECK `('presion', 'caudal', 'cloro')`
- `valor`: rangos físicos → presión(0-120), caudal(0-500), cloro(0-5)
- Fuera de rango → `calidad_dato='fuera_rango'` (NUNCA rechaza batch)

---

## ⚙️ Tareas Celery

| Tarea | Cola | Schedule | Función |
|---|---|---|---|
| `agregar_fusionar_telemetria` | `general` | `*/5 min` | Agregación `date_bin` 5min + fusión LEFT JOIN LATERAL + alertas >15% |
| `limpiar_telemetria_raw` | `general` | `3:00 AM diario` | DELETE raw > 7 días |

### Pipeline de Fusión
1. **Agregación**: `date_bin('5 minutes', ...)` → tumbling windows
2. **Fusión**: `LEFT JOIN LATERAL` con `resultados_simulacion` (PK compuesta)
3. **Alertas**: `|medido - simulado| / simulado > 15%` → `tipo='desviacion_telemetria'`

---

## 🧪 Tests (test_fase7.py)

| Clase | Tests | Cobertura |
|---|---|---|
| `TestIngestaTelemetria` | 6 | Auth 401, batch 200, fuera_rango, array vacío, tipo inválido 422 |
| `TestLecturaSchema` | 6 | Unit tests rangos (presión, caudal, cloro), tipo inválido |
| `TestFusionEndpoint` | 3 | Auth 401, estructura 200, sin municipio_id 422 |
| `TestTareasCelery` | 3 | Import, callable, queue='general' |
| `TestZeroRegressions` | 8 | health, auth, red, calibración, KPIs, balance, calidad, reportes |
| **Total** | **26** | |

### Comando de ejecución
```powershell
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase7.py -v --tb=short
```

---

## 📋 Notas de Integración

1. **Migración**: `008_telemetria.sql` debe ejecutarse DESPUÉS de `007_ia_stubs_tables.sql`
2. **Workers**: Las tareas de telemetría corren en `celery-general` (concurrency=4), NUNCA en `celery-sim`
3. **Timezone**: Todo en UTC. Grafana convierte a `America/Bogota`
4. **PK Compuesta**: Todos los JOINs con `nodos` usan `(municipio_id, id)`
5. **date_bin**: Requiere PostgreSQL 14+. Prohibido `date_trunc - interval` por solapamiento temporal

---

## 🔜 Próximos Pasos
1. Ejecutar `docker compose build` + `docker compose up -d`
2. Aplicar migración: `docker exec bm_db psql -U bmuser -d bluemetrics -f /docker-entrypoint-initdb.d/008_telemetria.sql`
3. Ejecutar pytest: `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase7.py -v --tb=short`
4. Verificar Grafana dashboards con datos de telemetría
