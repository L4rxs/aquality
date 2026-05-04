# Plan BlueMetrics v2.0: Gap Analysis + Roadmap Ejecutable

## Resumen
- Tomar como línea base el repo actual: 34 archivos Python, 2945 líneas, 12 tablas en [sql/schema.sql](C:/Users/victo/Videos/gemelo-hidraulico/sql/schema.sql), 4 servicios en [docker-compose.yml](C:/Users/victo/Videos/gemelo-hidraulico/docker-compose.yml), sin `tests/`, sin `./agents/`, y con un solo modelo `.inp` disponible (`epanet/modelos/cerete/red_activa.inp`).
- Tratar la guía como objetivo funcional completo: 28+ tablas, 65+ endpoints, 14 tareas Celery, 12 servicios/roles operativos, seguridad host-level y rollout de 26 semanas.
- Mantener la convención real del repo (`src/...`) y traducir la guía `api/app/...` a esa estructura; no hacer reestructura masiva de carpetas.
- Asumir: despliegue en Ubuntu 22.04 dedicado, piloto inicial solo Cereté, y calibración/IA con mocks-seeds hasta que lleguen CSV/mediciones reales.

## Cambios de Implementación
- Generar, cuando salgamos de Plan Mode, cuatro artefactos en `plans/`:
  - `PLAN_BLUEMETRICS_COMPLETO_<fecha>.md` con auditoría seccional 0-14, matriz de cobertura, roadmap por fases, 15 riesgos, quick wins, preguntas abiertas y próximos 7 días.
  - `EXECUTIVE_SUMMARY_BLUEMETRICS.md` para stakeholders no técnicos.
  - `TASK_BACKLOG_BLUEMETRICS.csv` con backlog importable y dependencias.
  - `QUICK_WINS_BLUEMETRICS.md` con pasos copy-paste y verificación.
- En el documento maestro, clasificar cada requisito guía-vs-repo como `COMPLETO`, `PARCIAL`, `FALTANTE` o `CRÍTICO`, con `%`, prioridad, esfuerzo y riesgo.
- Usar como brecha base cuantificada:
  - Esquema: 12 tablas actuales vs 28+ objetivo; faltan al menos `usuarios`, seeds de admin, calibración, escenarios, balance, continuidad, reportes y metadatos ML.
  - Servicios: hoy `postgres`, `redis`, `app`, `celery-worker`; faltan `grafana`, `celery-worker-sim`, `celery-worker-general`, `celery-beat`, `mlflow`, frontend PWA y capa host-level de producción.
  - Automatización: hoy hay 2 tasks Celery y además un scheduler en hilo; el objetivo debe centralizar scheduling en Celery Beat.
  - Datos: solo existe Cereté; Ciénaga de Oro, Sahagún y San Carlos quedan como expansión posterior al piloto.

## Roadmap por Fases
- **Fase 0, Semanas 1-2, Estabilización**
  - `T00.01`: reconciliar arquitectura y convenciones en [src/api/main.py](C:/Users/victo/Videos/gemelo-hidraulico/src/api/main.py), `src/api/deps.py`, `src/core/*`, `src/api/routers/*`; fijar `src/` como raíz canónica.
  - `T00.02`: ampliar `sql/schema.sql` hasta el mínimo operativo real: `usuarios`, relación con `roles`, seeds base, tablas faltantes para órdenes y referencias; agregar `sql/seed_config.sql`.
  - `T00.03`: corregir riesgos bloqueantes detectados en el plan: `celery-worker` WNTR con `--concurrency=1`, eliminar scheduler duplicado por hilo cuando exista Beat, y alinear `America/Bogota` end-to-end.
  - `T00.04`: crear `tests/` y smoke checks para auth, DB, rutas GeoJSON y simulación.
  - `T00.05`: actualizar `.env.example` con todas las variables esperadas por guía y por el stack objetivo.
- **Fase 1, Semanas 3-6, Core Missing Features**
  - `T01.01`: normalizar superficie REST bajo `/api/v1`; retirar duplicidades entre `municipios.py`, `nodos.py`, `red.py`, `simulaciones.py`.
  - `T01.02`: completar auth/RBAC en `src/api/routers/auth.py` y `src/api/core/security.py`: seed admin, cambio forzado de contraseña, roles `admin/gerencia/ingeniero/cuadrilla`, guards por endpoint.
  - `T01.03`: agregar routers `src/api/routers/kpis.py`, `orders.py`, `users.py` y completar `alertas.py` según tablas reales.
  - `T01.04`: incorporar `grafana` real al stack y documentar los 5 paneles base de gerencia.
  - `T01.05`: dividir Celery en `src/tasks/hydraulic.py` y `src/tasks/maintenance.py`, con colas separadas.
- **Fase 2, Semanas 7-10, IA/ML**
  - `T02.01`: añadir servicio `mlflow` y `src/tasks/ai_tasks.py` para Prophet, Isolation Forest y score de riesgo.
  - `T02.02`: definir tablas de features/resultados/model registry y enlazarlas con `resultados_simulacion`.
  - `T02.03`: preparar entrenamiento con mocks y reglas de activación cuando haya al menos 48 registros por nodo.
  - `T02.04`: registrar métricas y artefactos en MLflow; no introducir dependencias fuera del stack Docker.
- **Fase 3, Semanas 11-16, Módulos Avanzados**
  - `T03.01`: construir pipeline de calibración en `src/tasks/calibration.py` y router `src/api/routers/calibracion.py`; usar CSV mock primero, luego real.
  - `T03.02`: construir escenarios what-if en `src/tasks/scenarios.py` y router `src/api/routers/escenarios.py`, cubriendo los 8 tipos de modificación.
  - `T03.03`: añadir calidad del agua y edad del agua en `src/tasks/quality.py` y router `src/api/routers/calidad.py`.
  - `T03.04`: añadir balance hídrico/IANC y continuidad en `src/tasks/balance.py` y router `src/api/routers/balance.py`.
  - `T03.05`: añadir reportes SSPD y envío programado en `src/tasks/reporting.py` y router `src/api/routers/reportes.py`.
- **Fase 4, Semanas 17-20, Producción**
  - `T04.01`: construir PWA React + Leaflet como app separada `frontend/` con offline básico, órdenes, alertas y mapa.
  - `T04.02`: preparar host Ubuntu con Caddy, UFW, Tailscale, Restic y `systemd`; Caddy no va en contenedor.
  - `T04.03`: completar seeds operativos: `seed.py`, `seed_config.sql`, usuario admin y datos de referencia.
  - `T04.04`: ejecutar verificación final: build, smoke API, worker serial WNTR, Grafana, MLflow, reportes, backups.
- **Semanas 21-26, Rollout controlado**
  - Replicar plantilla del piloto Cereté a los demás municipios solo cuando existan `.inp`, catastro y datos mínimos.
  - Reservar este bloque para UAT, tuning hidráulico, cierre de gaps regulatorios y buffer de integración.

## APIs, Interfaces y Datos
- Mantener SQLAlchemy 2.x Core síncrono para API nueva; no introducir ORM. El legado `psycopg2` solo sobrevive donde aún no se migre.
- Estandarizar nuevas tablas dentro de `sql/schema.sql` y complementar con `sql/seed_config.sql`; no meter Alembic en esta iteración.
- Nuevos routers mínimos: `kpis`, `ordenes`, `usuarios`, `calibracion`, `escenarios`, `calidad`, `balance`, `reportes`.
- Nuevas tareas mínimas: `hydraulic`, `maintenance`, `ai_tasks`, `calibration`, `scenarios`, `quality`, `balance`, `reporting`.
- Topología objetivo: `postgres`, `redis`, `api`, `celery-worker-sim`, `celery-worker-general`, `celery-beat`, `grafana`, `mlflow`, `frontend`; Caddy/UFW/Tailscale/Restic/systemd quedan fuera de Docker.

## Plan de Pruebas y Aceptación
- Añadir `tests/` desde Fase 0 con `pytest` para auth, rutas, DB helpers y tasks.
- Gates obligatorios por fase:
  - `docker compose config` y `docker compose up -d --build` sin errores.
  - `pytest` verde para el alcance tocado.
  - `curl` válido para `/health`, `/api/v1/auth/login`, `/api/v1/red/nodos`, `/api/v1/alertas`, y luego calibración/escenarios/reportes.
  - Worker WNTR validado con `concurrency=1` y sin scheduler duplicado.
  - Verificación manual de Grafana, MLflow, PWA en HTTPS y backups Restic.
- Para calibración e IA, usar fixtures reproducibles y datos mock hasta disponibilidad de CSV reales.

## Supuestos y Defaults
- Dueños del backlog usarán etiquetas simbólicas `@architect`, `@senior-dev`, `@tester`, `@security-reviewer`; hoy no existe `./agents/` en el repo.
- Solo Cereté entra al build inicial; los otros municipios quedan explícitamente como expansión del piloto.
- La ausencia actual de `usuarios`, seeds y pruebas convierte auth, schema y bootstrap en prioridad P0 antes de módulos nuevos.
- Se preserva `src/` y no se replica literalmente la estructura `api/app/...` de la guía.
- El backlog final debe incluir quick wins inmediatos: corregir `concurrency`, completar `.env.example`, introducir `tests/`, agregar `grafana` real y documentar health checks.
