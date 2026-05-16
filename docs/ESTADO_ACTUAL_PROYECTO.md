# 📘 BlueMetrics - Estado Actual del Proyecto (v6.0)
> Generado automáticamente para orientación de IA. Fecha: 2026-05-14

## 🎯 Resumen Ejecutivo
- Versión funcional documentada: **BlueMetrics v6.0 - Producción Certificada** según `06-fase6-resumen.md`. La metadata FastAPI en `src/api/main.py` aún expone `version="0.1.0"`.
- Objetivo del gemelo: simular redes de acueducto con EPANET/WNTR, persistir resultados en PostgreSQL/PostGIS, exponer API FastAPI, visualizar en Grafana, calibrar demandas, simular escenarios what-if, ejecutar IA predictiva/anomalías y generar KPIs regulatorios.
- Municipios activos reales en `.env` y BD: `cerete`, `cienaga_de_oro`, `sahagun`, `san_carlos`. Hay modelos `.inp` en `epanet/modelos/*/red_activa.inp`.
- Estado verificado en runtime Docker: 5 contenedores `Up`, `bm_postgres` healthy, `/health` responde `healthy` con `scheduler_running=True`.
- Tests verificados en esta sesión: `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -q` -> **78 passed, 7 warnings** en 187.27 s.
- Estado general: v6.0 operativo en entorno local Docker; hardening de producción host-level sigue pendiente.

## 🏗️ Arquitectura & Stack Tecnológico
- Lenguaje/runtime: Python 3.11 (`Dockerfile`, `requirements.txt`).
- Framework web: FastAPI + Uvicorn (`src/api/main.py`).
- Motor hidráulico: WNTR 1.2.0 sobre EPANET (`src/epanet/simulator.py`, `src/api/tasks/quality_tasks.py`).
- Broker/tareas: Celery + Redis (`src/core/celery_app.py`, `docker-compose.yml`).
- Base de datos: PostgreSQL 15 + PostGIS 3.3 (`docker-compose.yml`, `sql/schema.sql`).
- Visualización: Grafana 10.2.0 (`grafana/dashboard_integral_v6.0.json`).
- IA: NeuralForecast N-HiTS, STUMPY, scikit-learn, PyTorch CPU-only (`Dockerfile`, `src/api/tasks/ai_tasks.py`).
- Patrón SQL: SQLAlchemy Core síncrono con `text()` + diccionarios en `src/api/core/database.py`; convive con helpers legacy `psycopg2` en `src/epanet/simulator.py`.
- Sincronía vs asincronía real:
  - API y consultas SQL son síncronas.
  - Calibración, escenarios y reportes se disparan con `FastAPI BackgroundTasks` desde routers.
  - Simulación horaria también corre en un hilo interno `SimulationScheduler` iniciado por lifespan de FastAPI (`src/orchestrator/scheduler.py`).
  - Existen tareas Celery y `beat_schedule`, pero `docker-compose.yml` no define contenedor `celery-beat`; los schedules de IA/balance/calidad requieren beat manual o agregar servicio.
- Colas Celery reales: worker único `bm_celery_worker` escucha `celery,general,simulations,simulacion` con `--concurrency=2`.
- Decisión 5 contenedores vs 12 de la guía:
  - Real actual: `postgres`, `redis`, `app`, `celery-worker`, `grafana`.
  - Guía objetivo (`docs/GUIA_COMPLETA_BLUEMETRICS.md`, `docs/PLAN.md`): separa API, workers sim/general, beat, MLflow, frontend y servicios host-level.
  - Razón técnica inferida del repo actual: simplificación operativa local y menor superficie Docker. Impacto: stack más pequeño y fácil de levantar, pero menor aislamiento de WNTR no thread-safe, sin Celery Beat dedicado, sin MLflow/frontend y sin hardening host-level.

## 📦 Infraestructura Docker & Puertos
- Servicios actuales en `docker-compose.yml`:
  - `postgres` -> contenedor `bm_postgres`, imagen `postgis/postgis:15-3.3`, puerto `5433 -> 5432`, volumen `postgres_data:/var/lib/postgresql/data`, `./sql:/app/sql`.
  - `redis` -> contenedor `bm_redis`, imagen `redis:7-alpine`, puerto `6379 -> 6379`.
  - `app` -> contenedor `bm_app`, build local, puerto `8000 -> 8000`, volúmenes `.:/app` y `./reportes:/app/reportes`.
  - `celery-worker` -> contenedor `bm_celery_worker`, build local, sin puerto host, volúmenes `.:/app` y `./reportes:/app/reportes`.
  - `grafana` -> contenedor `bm-grafana`, imagen `grafana/grafana:10.2.0`, puerto `3000 -> 3000`, volumen `grafana_data:/var/lib/grafana`.
- Estado runtime verificado: todos `Up`; `bm_postgres` `Up (healthy)`.
- Comandos rápidos:
  - `docker compose ps`
  - `Invoke-RestMethod http://localhost:8000/health`
  - `docker exec bm_postgres pg_isready -U bmuser -d bluemetrics`
  - `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -q`
- Nota Grafana: `grafana/provisioning/*` existe, pero el `docker-compose.yml` actual no monta `grafana/provisioning` dentro del contenedor; el dashboard integral puede requerir importación manual o ajuste de volumen.

## 🗄️ Base de Datos & Schema Actual
- Motor: PostgreSQL/PostGIS. Extensiones verificadas: `postgis`, `postgis_topology`, `postgis_tiger_geocoder`, `fuzzystrmatch`, `plpgsql`.
- PK compuesta real en `nodos`: `PRIMARY KEY (municipio_id, id)`, definida en `sql/schema.sql` y reforzada por `sql/006_fix_nodos_scope_por_municipio.sql`.
- Relaciones/vistas públicas verificadas en BD: 32.
- Tablas críticas base: `municipios`, `nodos`, `tuberias`, `patrones_demanda`, `simulaciones`, `resultados_simulacion`, `resultados_calidad`, `alertas`, `configuracion_alertas`, `roles`, `usuarios`, `cuadrillas`, `ordenes`.
- Fase 3: `datos_facturacion`, `calibraciones`, `nodos_ajustados` (`sql/003_calibracion_tables.sql`).
- Fase 4: `escenarios`, `modificaciones_escenario`, `resultados_escenario` (`sql/004_escenarios_tables.sql`).
- Fase 6: `sectores_hidraulicos`, `balance_hidrico`, `configuracion_calidad`, `plantillas_reportes`, `reportes_generados` (`sql/005_balance_calidad_reportes.sql`).
- Stubs IA presentes en BD pero sin DDL versionado en `sql/`:
  - `predicciones_demanda(id, nodo_id, timestamp, demanda_predicha)` -> 0 filas.
  - `detecciones_anomalias(id, nodo_id, timestamp, anomaly_score, is_anomaly)` -> 0 filas.
- Migraciones versionadas presentes: `sql/schema.sql`, `sql/003_calibracion_tables.sql`, `sql/004_escenarios_tables.sql`, `sql/005_balance_calidad_reportes.sql`, `sql/005_ensure_municipios_grafana.sql`, `sql/006_fix_nodos_scope_por_municipio.sql`.
- Pendientes de versionar: DDL formal para `usuarios` y stubs IA; hoy su origen no está trazado dentro de `sql/`.

## ✅ Fases Completadas (1-6)
### Fase 1 - Motor de Simulación
- Objetivo: ejecutar simulaciones WNTR/EPANET por municipio y persistir presiones/demandas.
- Endpoints principales: `/api/v1/municipios/{municipio_id}/simulate`, `/api/v1/municipios/{municipio_id}/simulations`, `/api/v1/simulations/{sim_id}/resultados`, `/health`.
- Tareas: `simulate_municipio_task`, `simulate_all_municipios_task` en `src/tasks/simulation_tasks.py`; scheduler en hilo en `src/orchestrator/scheduler.py`.
- Tablas: `simulaciones`, `resultados_simulacion`, `municipios`, `nodos`, `tuberias`.
- Tests: cubierto por zero-regression en `tests/test_escenarios.py`, `tests/test_ia.py`, `tests/test_fase6.py`; suite completa actual pasa.
- Nota crítica: `src/epanet/simulator.py` usa `EpanetSimulator`, convierte demanda de m3/s a L/s con `*1000` y crea alertas por presión baja/alta.

### Fase 2 - Seguridad, GeoJSON y Alertas
- Objetivo: JWT HS256, RBAC, GeoJSON PostGIS y CRUD de alertas.
- Endpoints: `/api/v1/auth/login`, `/api/v1/auth/me`, `/api/v1/auth/cambiar-password`, `/api/v1/red/nodos`, `/api/v1/red/nodos/{nodo_id}`, `/api/v1/red/tuberias`, `/api/v1/red/estadisticas`, `/api/v1/alertas/`.
- Tareas Celery: no aplica; módulo API síncrono.
- Tablas: `roles`, `usuarios`, `alertas`, `configuracion_alertas`, `cuadrillas`, `ordenes`.
- Tests: auth/RBAC cubiertos en suites de calibración, escenarios, IA y fase 6.
- Nota crítica: no imprimir ni replicar credenciales de fixtures; `SECRET_KEY` viene de `.env`.

### Fase 3 - Calibración Automática
- Objetivo: calibrar demandas EPANET desde CSV de facturación.
- Endpoints: `POST /api/v1/calibracion/upload`, `GET /api/v1/calibracion/historial`, `GET /api/v1/calibracion/historial/{id}` (`src/api/routers/calibration.py`).
- Tarea async: `run_calibration_pipeline()` en `src/api/tasks/calibration.py` vía FastAPI BackgroundTasks; no está decorada como Celery task.
- Tablas: `datos_facturacion`, `calibraciones`, `nodos_ajustados`.
- Tests: `tests/test_calibracion.py` contiene 24 tests; suite completa actual pasa.
- Notas críticas: CSV UTF-8, columnas obligatorias `conexion_id`, `periodo_mes`, `periodo_ano`, `consumo_m3`; asignación espacial `ST_DWithin` 100 m; fórmula `SUM(m3)*1000/segundos_mes`; factor limitado `[0.3, 3.0]`; rollback si `MAE >= 5`.

### Fase 4 - Escenarios Hidráulicos What-If
- Objetivo: simular modificaciones sin tocar el `.inp` base y comparar delta de presión.
- Endpoints: `POST /api/v1/escenarios/`, `GET /api/v1/escenarios/`, `GET /api/v1/escenarios/{id}`, `POST /api/v1/escenarios/{id}/simular`, `DELETE /api/v1/escenarios/{id}` (`src/api/routers/scenarios.py`).
- Tarea async: `run_scenario_simulation()` en `src/api/tasks/scenarios.py` vía FastAPI BackgroundTasks; no está decorada como Celery task.
- Tablas: `escenarios`, `modificaciones_escenario`, `resultados_escenario`.
- Tests: `tests/test_escenarios.py` contiene 26 tests; suite completa actual pasa.
- Tipos soportados: `cerrar_valvula`, `abrir_valvula`, `cambiar_diametro`, `cambiar_rugosidad`, `agregar_demanda`, `quitar_demanda`, `cambiar_elevacion`, `cerrar_bomba`.
- Notas críticas: usar `LinkStatus`, convertir diámetro `mm/1000`, modificar `demand_timeseries_list[0].base_value`, limpiar temporales.

### Fase 5 - IA Predictiva y Anomalías
- Objetivo: entrenar N-HiTS global para demanda 24 h y detectar anomalías con STUMPY.
- Endpoint: `GET /api/v1/kpis/prediccion_demanda?nodos=...` (`src/api/routers/kpis.py`).
- Tareas Celery: `entrenar_nhits()` y `detectar_anomalias_stumpy()` en cola `general` (`src/api/tasks/ai_tasks.py`).
- Tablas/artefactos: lee `resultados_simulacion`, escribe alertas en `alertas`; artefactos en `ia/datasets/` y `ia/modelos/`. Stubs de dashboard `predicciones_demanda` y `detecciones_anomalias` existen en BD con 0 filas.
- Tests: `tests/test_ia.py` contiene 17 tests; suite completa actual pasa.
- Notas críticas: mínimo `336` registros por nodo; `ds` sin timezone para NeuralForecast; inferencia de API es on-demand, no depende de filas en `predicciones_demanda`.

### Fase 6 - Balance Hídrico, Calidad y Reportes
- Objetivo: IANC, cloro residual/edad del agua y reportes SSPD PDF.
- Endpoints: `GET /api/v1/balance/ianc`, `GET /api/v1/calidad/cloro`, `POST /api/v1/reportes/semanal`, `GET /api/v1/reportes/descargar/{id}`, `GET /api/v1/reportes/historial`.
- Tareas: `calcular_balance_hidrico()` cola `general`; `simular_calidad_agua()` cola `simulacion`; `generar_pdf_semanal()` cola `general`.
- Tablas: `sectores_hidraulicos`, `balance_hidrico`, `configuracion_calidad`, `resultados_calidad`, `plantillas_reportes`, `reportes_generados`.
- Tests: `tests/test_fase6.py` contiene 11 tests; verificado `11 passed`; suite completa actual pasa.
- Nota crítica: `06-fase6-resumen.md` dice balance cada 30 min y calidad cada 10 min, pero `src/core/celery_app.py` actualmente configura balance con `crontab(minute=10)` y calidad cada 4 h. Además no hay contenedor `celery-beat` en `docker-compose.yml`.

## 🔑 Credenciales & Accesos (Solo referencias)
- Usuario API: `admin` es el usuario usado por fixtures de tests; la contraseña no se documenta aquí.
- Usuario Grafana: admin de Grafana configurado por `GF_SECURITY_ADMIN_PASSWORD` en `.env`; valor no impreso.
- Variables activas en `.env`: `DATABASE_URL_HOST`, `SIMULATION_INTERVAL_HOURS=1`, `SIMULATION_DURATION_HOURS=24`, `MUNICIPIOS`, `INP_DIR`, `INP_BACKUP_DIR`, `PRESION_MIN_MCA=10`, `PRESION_MAX_MCA=70`, `GF_SECURITY_ADMIN_PASSWORD`, `LOG_LEVEL=INFO`, `LOG_DIR`, `SECRET_KEY`.
- URLs locales:
  - API: `http://localhost:8000`
  - Swagger: `http://localhost:8000/docs`
  - Health: `http://localhost:8000/health`
  - Grafana: `http://localhost:3000`
  - PostgreSQL host: `localhost:5433`, contenedor `postgres:5432`
  - Redis: `localhost:6379`

## ⚠️ Comportamientos Esperados & Limitaciones Conocidas
- Paneles IA en Grafana: `No data` es esperado si `predicciones_demanda` y `detecciones_anomalias` están vacías. En BD existen como stubs, pero ambas tienen 0 filas; la inferencia real vive en `/api/v1/kpis/prediccion_demanda`.
- `grafana/dashboard_integral_v6.0.json`: variable `${municipio}` es query multi-select con `includeAll=true`, `allValue=Todos`, query `SELECT codigo FROM municipios ORDER BY codigo`. Los paneles usan patrón `('Todos' IN (${municipio:sqlstring}) OR m.codigo IN (${municipio:sqlstring}))`.
- Rango temporal por defecto del dashboard integral: `now-48h -> now`; paneles sin filas recientes mostrarán vacío aunque el schema exista.
- WNTR 1.x:
  - Calidad: usar `wn.options.quality.parameter = 'CHEMICAL'` y luego `'AGE'`.
  - Cloro: usar `wn.add_source(... source_type='CONCEN', quality=...)`.
  - Decaimiento: `bulk_lcoeff = -abs(constante_decaimiento)`.
  - Edad: convertir `quality / 3600.0`.
  - Escritura INP: `wntr.epanet.InpFile().write(path, wn)`.
- Qué NO modificar sin validación previa:
  - No tocar `.inp` base sin backup en `epanet/calibrados/`.
  - No romper PK compuesta `(municipio_id, id)` en `nodos`.
  - No cambiar SQL síncrono `text()` + dict por interpolación insegura.
  - No asumir que Celery Beat corre: hoy no existe servicio en compose.
  - No imprimir ni hardcodear credenciales de `.env`, Grafana datasource o tests.

## 🗺️ Roadmap & Próximos Pasos
- Fase 7 - Telemetría IoT/SCADA: ⏳ No implementado. Fuente guía: `docs/GUIA_MODULO_TELEMETRIA_IOT_SCADA.md`.
- Objetivos Fase 7: incorporar mediciones físicas sin mezclar datos simulados y medidos; soportar CSV/export SCADA, API REST push, MQTT/worker y gateway OPC UA/Modbus.
- Tablas planeadas sugeridas por guía: `telemetria_fuentes`, `telemetria_mapeos`, `telemetria_lecturas`.
- Endpoints planeados sugeridos: `POST /api/v1/telemetria/lecturas`, `GET /api/v1/telemetria/nodos/{nodo_id}/serie`.
- Estrategia de fusión: mantener `resultados_simulacion` como capa simulada y tablas `telemetria_*` como capa medida; comparar por ventana temporal (`presion_medida - presion_simulada`) antes de alertar.
- Fase 8 - Optimización: ⏳ No implementado. README solo define alcance general: análisis costo-beneficio de intervenciones.
- Hardening pendiente: Uptime Kuma, backups automatizados/Restic, HTTPS/Caddy, UFW/Tailscale, pruebas de carga, split de workers Celery, Celery Beat dedicado, versionar DDL de stubs IA/usuarios.

## 🤖 Guía de Orientación para IA
- Archivos sagrados: `sql/schema.sql`, `sql/006_fix_nodos_scope_por_municipio.sql`, `.env`, `docker-compose.yml`, `epanet/modelos/*/red_activa.inp`, `src/api/core/security.py`, `src/api/core/database.py`, `src/core/celery_app.py`, `grafana/dashboard_integral_v6.0.json`.
- Patrones de código: conservar SQLAlchemy Core síncrono con `text()` + dict; respetar `require_role([...])`; no introducir ORM completo sin migración planificada.
- Celery queues: `simulations` y `simulacion` para hidráulica/WNTR; `general` para IA, balance y reportes. Riesgo actual: un solo worker con `concurrency=2`.
- Comandos de validación rápida:
  - `docker compose ps`
  - `Invoke-RestMethod http://localhost:8000/health`
  - `docker exec bm_postgres psql -U bmuser -d bluemetrics -c "\dt"`
  - `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -q`
  - `docker logs bm_app --tail 80`
  - `docker logs bm_celery_worker --tail 80`
- Guardrails inquebrantables: no sobrescribir fases anteriores, respetar PK compuesta, cero hardcoding de secretos, no simular WNTR en paralelo sin aislamiento, no crear endpoints/tablas no verificadas sin migración y tests.
- Errores comunes:
  - Paneles vacíos: revisar rango temporal, filas recientes y stubs IA con 0 filas.
  - Imports faltantes: ejecutar dentro de contenedor con `PYTHONPATH=/app/src`.
  - Conflictos de puerto: `postgres` usa host `5433`, no `5432`; API `8000`; Grafana `3000`; Redis `6379`.
  - Auth falla: verificar existencia de `usuarios`, roles y `SECRET_KEY`; no imprimir credenciales.

## 📁 Estructura de Archivos Crítica
- API app y routers: `src/api/main.py`, `src/api/routers/auth.py`, `src/api/routers/red.py`, `src/api/routers/alertas.py`, `src/api/routers/calibration.py`, `src/api/routers/scenarios.py`, `src/api/routers/kpis.py`, `src/api/routers/balance.py`, `src/api/routers/calidad.py`, `src/api/routers/reportes.py`.
- Tareas: `src/tasks/simulation_tasks.py`, `src/api/tasks/calibration.py`, `src/api/tasks/scenarios.py`, `src/api/tasks/ai_tasks.py`, `src/api/tasks/balance_tasks.py`, `src/api/tasks/quality_tasks.py`, `src/api/tasks/report_tasks.py`.
- Core: `src/core/celery_app.py`, `src/core/config.py`, `src/api/core/database.py`, `src/api/core/security.py`, `src/orchestrator/scheduler.py`.
- Hidráulica: `src/epanet/simulator.py`, `src/epanet/importer.py`, `epanet/modelos/`, `epanet/calibrados/`.
- SQL: `sql/schema.sql`, `sql/003_calibracion_tables.sql`, `sql/004_escenarios_tables.sql`, `sql/005_balance_calidad_reportes.sql`, `sql/005_ensure_municipios_grafana.sql`, `sql/006_fix_nodos_scope_por_municipio.sql`.
- Tests: `tests/conftest.py`, `tests/test_calibracion.py`, `tests/test_escenarios.py`, `tests/test_ia.py`, `tests/test_fase6.py`.
- Dashboards: `grafana/dashboard_integral_v6.0.json`, `grafana/dashboard_gerencia.json`, `grafana/provisioning/datasources/datasources.yaml`, `grafana/provisioning/dashboards/dashboards.yaml`.
- Agentes: `.agents/rules/` y `.agents/workflows/` existen pero no contienen archivos actualmente; `.agents/personas/` sí contiene contexto especializado.

## 🧪 Checklist de Salud del Sistema
- `docker compose ps` -> esperar `bm_app`, `bm_celery_worker`, `bm_postgres`, `bm_redis`, `bm-grafana` en `Up`; Postgres `healthy`.
- `Invoke-RestMethod http://localhost:8000/health` -> esperar `status=healthy` y `scheduler_running=True`.
- `docker exec bm_postgres pg_isready -U bmuser -d bluemetrics` -> esperar `accepting connections`.
- `docker exec bm_postgres psql -U bmuser -d bluemetrics -c "SELECT extname FROM pg_extension ORDER BY extname;"` -> esperar PostGIS presente.
- `docker exec bm_postgres psql -U bmuser -d bluemetrics -c "SELECT conname, pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid WHERE t.relname='nodos' AND contype='p';"` -> esperar `PRIMARY KEY (municipio_id, id)`.
- `docker exec bm_postgres psql -U bmuser -d bluemetrics -c "SELECT COUNT(*) FROM predicciones_demanda; SELECT COUNT(*) FROM detecciones_anomalias;"` -> si `0`, paneles IA pueden mostrar `No data`.
- `docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -q` -> estado verificado: `78 passed, 7 warnings`.
- `docker logs bm_app --tail 80` y `docker logs bm_celery_worker --tail 80` -> revisar errores WNTR, DB o imports.

---
