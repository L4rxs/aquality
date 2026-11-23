# BlueMetrics - Gemelo Digital Hidráulico

## Plataforma de Gemelo Digital Hidráulico para Utilities de Agua
**Versión 10.5.1 - Fase 10.5.1: Dockerización Frontend Hub**

---

## Índice

1. [Descripción](#descripción)
2. [Arquitectura](#arquitectura)
3. [Fases Completadas](#fases-completadas)
4. [Requisitos](#requisitos)
5. [Estructura del Proyecto](#estructura-del-proyecto)
6. [Instalación con Docker (Recomendado)](#instalación-con-docker-recomendado)
7. [Instalación Local (Desarrollo)](#instalación-local-desarrollo)
8. [Configuración (.env)](#configuración-env)
9. [Uso de la API](#uso-de-la-api)
10. [Pipeline de Calibración](#pipeline-de-calibración)
11. [Tests Automatizados](#tests-automatizados)
12. [Comandos CLI](#comandos-cli)
13. [Dashboards y Visualización](#dashboards-y-visualización)
14. [Solución de Problemas](#solución-de-problemas)

---

## Descripción

BlueMetrics es una plataforma de **Gemelo Digital Hidráulico** diseñada para automatizar la gestión de redes de acueducto. Permite la integración de modelos EPANET, la ejecución de simulaciones hidráulicas en tiempo real, la **calibración automática de demandas a partir de datos de facturación**, la **simulación de escenarios hipotéticos what-if** y la visualización de indicadores críticos (presión, demanda, calidad) en dashboards operativos.

**Hitos alcanzados:**
- **Fase 1 — Motor de Simulación:** Simulaciones EPANET/WNTR automáticas con Celery + Redis.
- **Fase 2 — Seguridad JWT:** Autenticación con tokens, RBAC, endpoints GeoJSON, alertas CRUD.
- **Fase 3 — Calibración Automática:** Pipeline de 5 etapas que ajusta demandas EPANET desde CSV de facturación, con validación MAE y tests Pytest automatizados.
- **Fase 4 — Escenarios What-If:** Simulación comparativa de escenarios hipotéticos (cerrar válvulas, cambiar diámetros, modificar demandas) con cálculo de delta presión y semáforo de impacto.
- **Fase 5 — IA Predictiva:** Pipeline ETL para siembra y normalización, entrenamiento global de red neuronal N-HiTS (NeuralForecast) para predecir 24h, y cálculo de Matrix Profiles (STUMPY) para detectar anomalías diarias.
- **Fase 6 — Balance Hídrico, Calidad y Reportes:** Balance IANC, cloro químico y edad con WNTR, reportes regulatorios en PDF descargable (ReportLab) e historial.
- **Fase 7 — Telemetría IoT/SCADA:** Ingesta batch de sensores con validación física, agregación 5min (date_bin), fusión gemelo-sensor (LEFT JOIN LATERAL), alertas por desviación >15%, y limpieza automática.
- **Fase 7.5 — Hardening y Readiness:** Preparación para producción con rate limits (SlowAPI), orquestación asíncrona segura (Celery 202 Accepted + polling), limpieza de psycopg2 (SQLAlchemy puro), telemetría idempotente, inmutabilidad de reportes SSPD y logging estructurado.
- **Fase 8.5 — Plataforma Web Hub & Spoke:** SPA en Next.js App Router con Tailwind CSS, integrada con Mapbox GL JS interactivo para visualización cartográfica en tiempo real y panel de control "Command Surface".
- **Fase 9.0 — Estabilización y Calidad:** Makefile unificado, scripts de validación (`smoke-test`, `doctor`), suite con 105 tests e integración estructurada de logs en formato JSON.
- **Fase 9.1 — Empaquetado Portable Real:** Despliegue de producción con Docker Compose inmutable, usuario no-root, instalador `install.sh` y desinstalador.
- **Fase 9.2 — CI/CD & Release Management:** Pipelines en GitHub Actions para validación continua y CD seguro a GHCR, script `update.sh` para actualizaciones en caliente con rollback.
- **Fase 9.3 — Seguridad Productiva:** Cortafuegos restrictivo UFW, VPN administrativa Tailscale, proxy reverso seguro Caddy con HTTPS e inyección automática de cookies JWT HttpOnly.
- **Fase 9.4 — Respaldo Cloud:** Script automatizado de backup en caliente de PostgreSQL comprimido e integrado con AWS S3 y webhooks.
- **Fase 9.5 — Observabilidad Pragmática:** Endpoint `/health` dinámico, rate limiter de salud, logs JSON estructurados, Uptime Kuma y alarmas integradas vía Telegram Bot y SMTP.
- **Fase 9.6 — Handover y Entrega:** Documentación exhaustiva en español (Runbook de Operación, Runbook de Incidentes, Guías de Backup/Actualización y Matriz de Responsabilidades con firmas).
- ~~**Fase 10.1 — WASM Engine:** motor de simulación en el navegador.~~ **Retirada en F4** (motor WASM y PWA descartados, `docs/archive/wasm-pwa/`): el cálculo hidráulico vive solo en el backend.
- ~~**Fase 10.2 — PWA Avanzada:** aplicación offline para operarios de campo.~~ **Retirada en F4**: sin modo offline; la oficina prepara la visita y la lectura se registra en línea en `/campo` (plan maestro §1.2).
- **Fase 10.3 — BI Self-Service:** Tableros gerenciales en Grafana OSS usando Vistas Materializadas para proteger el motor de base de datos.
- **Fase 10.4 — Gestión de Redes (UI):** Carga e integración de redes hidráulicas mediante archivos `.inp` directamente desde la interfaz web, con validación EPANET y control de colisiones.
- **Fase 10.5 — UI/UX Premium (Front-end):** Refinamiento visual avanzado de interfaces (Hub y Landing). Inclusión de físicas interactivas (*Sticky Scroll*, *Scroll Spies*), re-escritura unificada del Isotipo corporativo en formato vector multicromático y resolución crítica de concurrencia (`Race Conditions`) en Mapbox GL GL/Next.js para teletransporte dinámico (flyTo).
- **Fase 10.5.1 — Dockerización Frontend Hub:** Integración completa de Next.js App Router como servicio `standalone` dentro de Docker Compose, optimizado sin `node_modules` locales, corriendo nativamente en la red de microservicios con proxy Caddy.

---

## Arquitectura

```
┌──────────────────────────────────────────────────────────────────────┐
│                    DOCKER COMPOSE STACK (9 servicios)                 │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────┐     ┌──────────────┐       ┌──────────────┐        │
│  │    Nginx     │────>│   FastAPI    │────>│ Redis Broker │        │
│  │ (Frontend UI)│     │  (17 endpts) │     └──────┬───────┘        │
│  └──────┬───────┘     └──────┬───────┘            │                │
│         │                    │               ┌────▼─────────┐        │
│         v                    v               │ Celery Worker│        │
│  ┌──────────────┐     ┌──────────────┐       │  (General &  │        │
│  │    Martin    │     │  PostgreSQL  │       │  Simulación) │        │
│  │ (MVT Server) │────>│  + PostGIS   │       └──────────────┘        │
│  └──────────────┘     │  (22 tablas) │       ┌──────────────┐        │
│                       └──────────────┘       │ Celery Beat  │        │
│                                              └──────────────┘        │
│  ┌──────────────┐                            ┌──────────────┐        │
│  │  CSV Factur. │                            │   Grafana    │        │
│  └──────────────┘                            └──────────────┘        │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Fases Completadas

### Fase 1 — Motor de Simulación Asíncrona ✅
- Simulaciones WNTR ejecutadas vía Celery (queue `simulations`, concurrency=1)
- Scheduler automático cada hora para todos los municipios activos
- CLI de importación de redes `.inp` a PostgreSQL/PostGIS

### Fase 2 — Infraestructura de Seguridad ✅
- **JWT con HS256:** Login → token 24h → Bearer en headers
- **RBAC (4 roles):** admin, gerencia, ingeniero, cuadrilla
- **SQLAlchemy 2.x Core:** `text()` + parámetros dict, connection pooling 20 conex.
- **GeoJSON PostGIS:** `/red/nodos` y `/red/tuberias` como FeatureCollection
- **Alertas CRUD:** Crear, listar, atender alertas operativas con auditoría

### Fase 3 — Calibración Automática ✅
- **Router REST** (`/api/v1/calibracion`): upload CSV, historial, detalle
- **Pipeline 5 etapas** ejecutado en FastAPI BackgroundTasks:
  1. Ingesta y validación CSV (columnas, encoding UTF-8, consumos ≥ 0)
  2. Asignación espacial PostGIS `ST_DWithin` radio 100 m → `nodo_epanet_id`
  3. Agregación por nodo: `SUM(m³) × 1000 / segundos_en_mes` → L/s
  4. Ajuste WNTR: factor `[0.3×, 3.0×]` + backup `.inp` automático
  5. Validación MAE: `< 5 mca` → exitoso, `≥ 5 mca` → revertir a backup
- **3 tablas nuevas:** `datos_facturacion`, `calibraciones`, `nodos_ajustados`
- **24 tests Pytest** (100% passing): autenticación, validación CSV, pipeline units, backup INP

### Fase 4 — Escenarios Hidráulicos What-If ✅
- **Router REST** (`/api/v1/escenarios`): crear, listar, detalle, simular, eliminar
- **8 tipos de modificación** soportados:
  - `cerrar_valvula`, `abrir_valvula` — Control de válvulas y bombas
  - `cambiar_diametro`, `cambiar_rugosidad` — Propiedades de tuberías
  - `agregar_demanda`, `quitar_demanda` — Demanda en nodos
  - `cambiar_elevacion` — Elevación de nodos
  - `cerrar_bomba` — Apagado de bombas
- **Pipeline de simulación comparativa** (7 pasos en BackgroundTasks):
  1. Leer modificaciones del escenario desde BD
  2. Localizar modelo base `.inp` (NUNCA modificar el original)
  3. Crear copia temporal (`tempfile.mkdtemp`)
  4. Aplicar modificaciones con WNTR (`LinkStatus` enum, `demand_timeseries_list`)
  5. Simular AMBOS modelos (base y modificado) con `EpanetSimulator`
  6. Calcular delta presión por nodo por hora y guardar resultados
  7. Actualizar estado y limpiar temporal (`shutil.rmtree`)
- **Semáforo de impacto** por delta presión:
  - 🟢 `delta > 0` → La modificación **mejora** la presión
  - 🟡 `-5 < delta ≤ 0` → Degradación leve, aceptable
  - 🔴 `delta ≤ -5 mca` → Caída crítica, riesgo de servicio
- **3 tablas nuevas:** `escenarios`, `modificaciones_escenario`, `resultados_escenario`
- **26 tests Pytest** (100% passing): auth, CRUD, validación parámetros, simulación, zero regressions

### Fase 5 — IA Predictiva y Detección de Anomalías ✅
- **Arquitectura de ML Optimizada (CPU-only):** Imágenes ligeras sin dependencias CUDA, usando `extra-index-url` para PyTorch.
- **Pipeline ETL & Entrenamiento Celery:** Tarea asíncrona periódica (cada 6 horas) en la cola `general`. Extrae las últimas 336h de nodos válidos, normaliza con `MinMaxScaler` y entrena un modelo **N-HiTS Global** para toda la red de forma unificada.
- **Detección de Anomalías con STUMPY:** Evaluador continuo de Matrix Profiles (ventanas de 24h) ejecutado vía Celery Beat cada 5 min. Inserta alertas categorizadas (`presion_baja`, `rotura_probable`, `demanda_anomala`) al cruzar el percentil 95 de discordancia temporal.
- **Router REST de Inferencias** (`/api/v1/kpis`): Endpoint protegido que consulta las proyecciones en vivo, aplicando transformación inversa del scaler para entregar consumos en L/s listos para dashboards.
- **17 tests Pytest** (100% passing): validación de DataFrame para NeuralForecast, clasificación de anomalías, lógica de Matrix Profile, endpoints seguros y prevención de regresiones.

### Fase 6 — Balance Hídrico, Calidad y Reportes Regulatorios ✅
- **Balance IANC (Fase 6A):** Cálculo periódico (cada 30 min) del Índice de Agua No Contabilizada agregando consumos y pérdidas por municipio. Endpoint seguro `/api/v1/balance/ianc` integrado.
- **Calidad y Edad del Agua (Fase 6B):** Simulación asíncrona dual (cloro químico y edad) con la API WNTR 1.x para modelar el comportamiento del agua en la red. Endpoint seguro `/api/v1/calidad/cloro`.
- **Generación de Reportes PDF (Fase 6C):** Integración de ReportLab (`SimpleDocTemplate`, `Paragraph`, `Spacer`) para generar PDFs consolidados semanales de IANC y calidad listos para auditar por la SSPD. Descarga segura `/api/v1/reportes/descargar/{id}`.
- **Suite de Pruebas Fase 6 (Fase 6D):** Cobertura exhaustiva en `tests/test_fase6.py` con 11 pruebas certificadas, incluyendo control total de no-regresiones (Zero Regressions) de Fases 1 a 5.

### Fase 7 — Telemetría IoT/SCADA ✅
- **Schema y Migración (Fase 7A):** Tablas `telemetria_raw` (retención 7 días) y `telemetria_promedios` (retención 2 años) con índices BTREE compuestos. ALTER de `alertas.tipo` para `desviacion_telemetria`. Migración `008_telemetria.sql`.
- **Ingesta Batch (Fase 7A):** Endpoint `POST /api/v1/telemetria/ingesta` con validación de rangos físicos Pydantic (presión 0-120 mca, caudal ≥0, cloro 0-5 mg/L). Valores fuera de rango persisten como `calidad_dato='fuera_rango'` (nunca rechaza batch).
- **Agregación y Fusión (Fase 7B):** Tarea Celery `agregar_fusionar_telemetria` (cada 5 min) que agrega en ventanas `date_bin('5 minutes')`, compara con simulación via `LEFT JOIN LATERAL`, y genera alertas si desviación > 15%.
- **Endpoint Fusión (Fase 7B):** `GET /api/v1/telemetria/fusion/{nodo_id}?municipio_id=N` para consultar las últimas 24 ventanas de comparación medido vs simulado.
- **Limpieza Automática (Fase 7B):** Tarea Celery diaria (3:00 AM) que elimina datos crudos > 7 días.
- **Suite de Pruebas (Fase 7C):** 26 tests en `tests/test_fase7.py` cubriendo ingesta, schema, fusión, tareas Celery y zero regressions F1-F6.

### Fase 7.5 — Hardening & Production Readiness ✅
- **Seguridad (7.5a):** Rate limiting (SlowAPI), protección path traversal, JWT/RBAC uniforme en routers.
- **Orquestación (7.5b):** Celery asíncrono con HTTP 202, tabla `tareas_async`, `pg_advisory_xact_lock` en PG.
- **Gobierno de Datos (7.5c):** Migración total a SQLAlchemy Core, telemetría idempotente (ON CONFLICT), filtro estricto por `municipio_id`.
- **Infraestructura (7.5d):** Healthcheck dinámico, logs JSON estructurados, Docker run as `appuser`, sin `--reload`.
- **QA & Cumplimiento (7.5e):** Inmutabilidad de reportes SSPD (`sha256_hash`, trigger bloqueado), tests de concurrencia.
- **Cierre de Release (7.5f):** Gate de validación superado (18/18).

### Fase 8 — Dashboards Gerenciales & UI Comercial ✅
- **Arquitectura Frontend:** SPA en React 18 con Vite + TypeScript. Gestión de estado híbrida con Context API (Auth) y React Query (Datos).
- **UX/UI Branding:** Sistema de diseño Tailwind v4 (colores primarios/secundarios estrictos), componentes modulares, Responsive Grid.
- **MapLibre GL & MVT:** Integración de MapLibre GL JS y deck.gl servidos directamente desde PostGIS a través del servidor Martin (MVT Tiles) en el puerto interno 3000.
- **Seguridad HttpOnly:** Reemplazo total de `localStorage` para JWT; ahora Nginx orquesta los endpoints de API inyectando y retransmitiendo la cookie `HttpOnly` para mitigar ataques XSS.
- **Testing E2E (Playwright):** Cobertura exhaustiva del flujo de usuario (Login → Map → Dashboard KPI) ejecutándose en pipelines nativos contra el bundle optimizado (54KB gzip).

### Fase 8.5 — Plataforma Web React & Arquitectura Hub & Spoke ✅
- **Arquitectura Hub & Spoke:** Estructura SPA modular y de alto rendimiento. Dashboard principal ("Hub") con widgets KPI (presión, IANC, cloro, alertas) con estética glassmorphic premium, y 4 vistas satélites ("Spokes") completamente funcionales y tipadas.
- **Visualización Cartográfica Mapbox GL JS:** Mapa interactivo en tiempo real con controles dinámicos de capas (Nodos, Tuberías, Embalses, Tanques).
- **Estilo Cartográfico Data-Driven:** Interpolación dinámica de la presión en nodos (`interpolate` en Mapbox), pintando degradados de color en tiempo real para detección visual inmediata de anomalías de presión.
- **Inicialización Robusta & Tipado Estricto:** Tipado completo de GeoJSON (`@types/geojson`) y Mapbox (`@types/mapbox-gl`). Gestión segura del ciclo de vida del mapa con inicialización perezosa (`useRef` + `useEffect`) evitando memory leaks y errores en Hot Module Replacement.
- **React State & TanStack Query:** Gestión de estado global de interfaz persistente usando Zustand (`uiStore.ts`). 6 custom hooks optimizados (`useKpis`, `useEscenarios`, `useInteligencia`, `useCalibraciones`, `useAlertas`, `useRedHidraulica`) para inyectar datos del backend FastAPI de manera reactiva.
- **Seguridad de Sesión & Robustez:** Cliente Axios configurado con `withCredentials: true` para transmisión segura de cookies HttpOnly JWT. Adaptadores custom en el frontend para mapear datos del backend sin excepciones en tiempo de ejecución.
- **Infraestructura de Contenedores:** Reconfiguración de healthchecks en Docker Compose (usando Python nativo en lugar de curl) y resolución de conflictos de puertos con Grafana en localhost.

### Fase 9.0 — Estabilización y Calidad del Sistema ✅
- **Makefile Unificado:** 12 comandos simplificados para pruebas, desarrollo y diagnóstico de infraestructura.
- **Scripts de Validación:** Implementación de `check-prereqs.sh`, `smoke-test.sh` (12 flujos integrales en vivo) y `doctor.sh` (diagnóstico robusto).
- **QA Exigente:** Suite de 105 tests backend completada con éxito. Resolución total de lints del frontend con tipado estricto.

### Fase 9.1 — Empaquetado Portable Real ✅
- **Docker Compose Productivo:** Stack completo de 7 servicios de producción con límites estrictos de hardware (RAM/CPU), sin bind-mounts y con imágenes versionadas inmutables.
- **Dockerfile Multi-stage:** `Dockerfile.prod` optimizado (< 1.5GB) basado en Debian Bookworm Slim, ejecutado bajo un usuario sin privilegios root (`appuser`).
- **Instalador y Desinstalador One-Click:** `install.sh` automatiza la verificación del host, aprovisionamiento de secrets de alta entropía, configuración de variables y automatización mediante Systemd. `uninstall.sh` ofrece desinstalación segura.

### Fase 9.2 — CI/CD & Release Management ✅
- **Automatización de Pipelines:** GitHub Actions implementados en `.github/workflows/ci.yml` (tests unitarios, lint Python/React, compilación estática) y `.github/workflows/cd.yml` (construcción y subida automática a GitHub Container Registry).
- **Zero-Downtime Update:** Utilidad `update.sh` para descargar, desplegar, migrar base de datos y realizar rollback en caliente ante fallos.

### Fase 9.3 — Seguridad Productiva ✅
- **Cortafuegos Perimetral UFW:** Reglas de firewall restrictivas automatizadas que bloquean todo acceso público excepto proxy reverso (`80`, `443`). SSH (`22`) redirigido a interfaz VPN.
- **VPN Tailscale:** Túnel seguro de Wireguard para administración remota y direccionamiento privado.
- **Proxy Reverso Caddy:** Proxy robusto nativo con HTTPS automático (Let's Encrypt / local_certs CA híbrido), compresión Gzip/Zstd y BasicAuth bcrypt para Grafana, Kuma y MLflow.
- **Inyección HttpOnly:** Configuración de CORS estricta y retransmisión HttpOnly de cookies JWT para erradicar ataques XSS/CSRF.
- **Rotador de Secretos:** Utilidad `rotate-secrets.sh` para rotar de manera caliente contraseñas de BD, secretos de JWT e identidades del stack.

### Fase 9.4 — Estrategia de Respaldo Cloud ✅
- **Respaldos cifrados fuera de sitio:** reemplazado en F7 por `scripts/respaldo.sh` (base + volúmenes de modelos, candidatos, dictámenes y reportes, cifrado con age, destino local o S3/MinIO, retención), `scripts/restore.sh` y el simulacro `scripts/prueba_restauracion.sh`. Ver `docs/GUIA_BACKUP_RESTORE.md`.

### Fase 9.5 — Observabilidad Pragmática ✅
- **Salud del Sistema Dinámica:** Endpoint `/health` enriquecido que audita la frescura del gemelo digital, uso de memoria Redis, workers Celery y salud del motor PostgreSQL bajo un rate limiter de 60 req/min.
- **Logs JSON Estructurados:** Integración unificada con `structlog` y Request Trace Middleware para registrar peticiones en formato JSON ISO 8601 en producción.
- **Uptime Kuma & Alertas:** Monitores externos expuestos bajo proxy seguro. Tarea programada cada 5 min (`check-system-health`) que despacha notificaciones automáticas mediante Telegram Bot y correos SMTP.
- **Dashboard Autoprovisionado:** Configuración automatizada de Grafana con orígenes de datos y paneles operativos listos al arrancar.
- **Simulador de Fallos:** Script interactivo `drill-incident.sh` para validar la resiliencia y el comportamiento del endpoint de salud.

### Fase 9.6 — Handover y Entrega al Cliente ✅
- **Runbooks Técnicos y Operacionales:** `RUNBOOK_OPERACION.md` (uso diario) y `RUNBOOK_INCIDENTES.md` (mitigación de fallos graves) redactados en español con comandos copiables.
- **Guías de Mantenimiento:** `GUIA_ACTUALIZACION.md` (flujos de update y rollback) y `GUIA_BACKUP_RESTORE.md` (restauración y planes de desastre DR).
- **Matriz de Responsabilidades y Firmas:** Delimitación de tareas (Niveles de Soporte 1, 2 y 3) con acuerdos SLA claros y actas formales de entrega en `MATRIZ_RESPONSABILIDADES.md`.
- **Vídeo Guías:** `VIDEO_SCRIPTS.md` con 5 guiones estructurados paso a paso para la auto-capacitación del personal técnico.

---

## Requisitos

### Software Requerido
- **Docker y Docker Compose** (Recomendado)
- **Python 3.11+** (Desarrollo local)
- **PostgreSQL 15+ con PostGIS 3.3**
- **Redis 7+** (Broker de mensajes)

### Dependencias Principales
- **FastAPI & Uvicorn:** Framework web REST de alto rendimiento
- **python-jose & passlib:** JWT HS256 + hashing bcrypt
- **SQLAlchemy 2.x (Core):** BD y connection pooling
- **WNTR 1.2.0:** Motor de simulación hidráulica EPANET
- **Celery & Redis:** Cola de tareas distribuida
- **pandas 2.x:** Procesamiento de CSV de facturación
- **pytest & httpx:** Tests automatizados

---

## Estructura del Proyecto

```
gemelo-hidraulico/
├── docs/                        # Documentación técnica, operativa y SLA (Fase 9.6) ← NUEVO
│   ├── RUNBOOK_OPERACION.md     # Runbook de operación diaria
│   ├── RUNBOOK_INCIDENTES.md    # Runbook de respuesta ante incidentes graves
│   ├── GUIA_ACTUALIZACION.md    # Guía de instalación de parches, updates y rollback
│   ├── GUIA_BACKUP_RESTORE.md   # Manual de respaldos y restauración en caliente
│   ├── MATRIZ_RESPONSABILIDADES.md # SLA de soporte y firmas de aceptación
│   ├── VIDEO_SCRIPTS.md         # Guiones de video para capacitación
│   └── FASE_9.6_REPORTE.md      # Reporte de cierre de fase
├── src/
│   ├── api/
│   │   ├── routers/
│   │   │   ├── auth.py          # Login, /me, cambiar-password (Fase 2)
│   │   │   ├── red.py           # GeoJSON nodos y tuberías (Fase 2)
│   │   │   ├── alertas.py       # CRUD alertas operativas (Fase 2)
│   │   │   ├── calibration.py   # Upload CSV, historial, detalle (Fase 3)
│   │   │   ├── scenarios.py     # Escenarios what-if: CRUD + simular (Fase 4)
│   │   │   ├── kpis.py          # Predicción demanda N-HiTS (Fase 5)
│   │   │   ├── balance.py       # Balance IANC (Fase 6)
│   │   │   ├── calidad.py       # Calidad cloro/edad (Fase 6)
│   │   │   ├── reportes.py      # Reportes PDF SSPD (Fase 6)
│   │   │   ├── telemetria.py    # Ingesta IoT + fusión gemelo-sensor (Fase 7)
│   │   │   ├── municipios.py
│   │   │   ├── nodos.py
│   │   │   └── simulaciones.py
│   │   ├── tasks/
│   │   │   ├── calibration.py     # Pipeline 5 etapas WNTR (Fase 3)
│   │   │   ├── scenarios.py       # Simulación comparativa what-if (Fase 4)
│   │   │   ├── ai_tasks.py        # N-HiTS + STUMPY (Fase 5)
│   │   │   ├── balance_tasks.py   # Balance hídrico (Fase 6)
│   │   │   ├── quality_tasks.py   # Calidad WNTR (Fase 6)
│   │   │   ├── report_tasks.py    # Reportes PDF (Fase 6)
│   │   │   └── telemetry_tasks.py # Agregación + fusión + alertas (Fase 7)
│   │   ├── core/
│   │   │   ├── database.py      # SQLAlchemy engine + SessionLocal
│   │   │   └── security.py      # JWT + bcrypt + require_role()
│   │   ├── deps.py              # get_db() para FastAPI
│   │   └── main.py              # App FastAPI + 9 routers registrados
│   ├── core/
│   │   ├── celery_app.py        # Celery + beat_schedule (7 tareas)
│   │   └── config.py            # Settings pydantic-settings
│   ├── tasks/
│   │   └── simulation_tasks.py  # Tareas WNTR (Fase 1)
│   └── epanet/
│       ├── importer.py          # Importación .inp → PostGIS
│       └── simulator.py         # Simulación EPANET
├── scripts/                     # Scripts de automatización, seguridad y Ops ← NUEVO
│   ├── setup-ufw.sh             # Configuración de cortafuegos restrictivo
│   ├── setup-tailscale.sh       # Túnel VPN Wireguard para admin seguro
│   ├── install-caddy.sh         # Despliegue de proxy reverso nativo Caddy
│   ├── rotate-secrets.sh        # Utilidad interactiva rotadora de secrets
│   ├── respaldo.sh              # Respaldo cifrado: base + volúmenes (F7)
│   ├── restore.sh               # Restauración verificada por SHA-256 (F7)
│   ├── prueba_restauracion.sh   # Simulacro en un compose desechable (F7)
│   ├── doctor.sh                # Script de diagnóstico post-despliegue
│   ├── smoke-test.sh            # Pruebas integrales de flujos críticos
│   ├── check-prereqs.sh         # Verificador de pre-requisitos de host
│   └── drill-incident.sh        # Simulador de fallos para drill de salud
├── epanet/
│   ├── modelos/                 # .inp activos por municipio
│   │   └── cerete/red_activa.inp
│   └── calibrados/              # Backups .inp pre-calibración
├── sql/
│   ├── schema.sql               # Schema base (Fase 1-2)
│   ├── 003_calibracion_tables.sql  # Tablas calibración (Fase 3)
│   ├── 004_escenarios_tables.sql   # Tablas escenarios (Fase 4)
│   ├── 007_ia_stubs_tables.sql     # Tablas IA stubs (Fase 5)
│   └── 008_telemetria.sql          # Tablas telemetría + ALTER alertas (Fase 7)
├── tests/
│   ├── conftest.py              # Fixtures: client, tokens, CSVs
│   ├── test_calibracion.py      # 24 tests Pytest (Fase 3)
│   ├── test_escenarios.py       # 26 tests Pytest (Fase 4)
│   ├── test_ia.py               # 17 tests Pytest (Fase 5)
│   ├── test_fase6.py            # 11 tests Pytest (Fase 6)
│   └── test_fase7.py            # 26 tests Pytest (Fase 7)
├── .github/                     # Pipelines de automatización CI/CD (Fase 9.2) ← NUEVO
│   └── workflows/
│       ├── ci.yml               # CI: tests unitarios, lint y React build
│       └── cd.yml               # CD: compilación y publicación a GHCR
├── .agents/
│   ├── personas/                # Contextos de agente por especialidad
│   └── workflows/               # Instrucciones de workflow por fase
├── Makefile                     # Automatización unificada del proyecto (Fase 9.0) ← NUEVO
├── install.sh                   # Instalador One-Click de producción (Fase 9.1) ← NUEVO
├── uninstall.sh                 # Desinstalador interactivo (Fase 9.1) ← NUEVO
├── update.sh                    # Actualizador zero-downtime con rollback (Fase 9.2) ← NUEVO
├── docker-compose.yml           # Compose de desarrollo
├── docker-compose.prod.yml      # Compose hardening de producción (Fase 9.1) ← NUEVO
├── Dockerfile                   # Dockerfile de desarrollo
├── Dockerfile.prod              # Dockerfile multi-stage root-less (Fase 9.1) ← NUEVO
└── requirements.txt
```

---

## Instalación con Docker (Recomendado)

1. **Configurar entorno:**
   ```bash
   cp .env.example .env
   # Editar .env con credenciales (SECRET_KEY, DATABASE_URL, etc.)
   ```

2. **Levantar el stack:**
   ```bash
   docker compose up -d --build
   ```

3. **Aplicar migraciones:**
   ```bash
   # PowerShell (Windows)
   Get-Content sql/003_calibracion_tables.sql | docker exec -i bm_postgres psql -U bmuser -d bluemetrics
   Get-Content sql/004_escenarios_tables.sql | docker exec -i bm_postgres psql -U bmuser -d bluemetrics
   Get-Content sql/007_ia_stubs_tables.sql | docker exec -i bm_postgres psql -U bmuser -d bluemetrics
   Get-Content sql/008_telemetria.sql | docker exec -i bm_postgres psql -U bmuser -d bluemetrics

   # Linux/Mac
   docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/003_calibracion_tables.sql
   docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/004_escenarios_tables.sql
   docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/007_ia_stubs_tables.sql
   docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/008_telemetria.sql
   ```

4. **Verificar:**
   - API: `http://localhost:8000`
   - Swagger UI: `http://localhost:8000/docs`
   - Health: `http://localhost:8000/health`

---

## Instalación Local (Desarrollo)

1. **Crear entorno virtual:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   ```

2. **Instalar dependencias:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Iniciar servicios:**
   ```bash
   uvicorn src.api.main:app --reload            # API
   celery -A src.core.celery_app worker -l info  # Worker
   ```

---

## Configuración (.env)

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `DATABASE_URL` | URL para Docker | `postgresql://user:pass@postgres:5432/db` |
| `DATABASE_URL_HOST` | URL para scripts locales | `postgresql://user:pass@localhost:5432/db` |
| `REDIS_URL` | URL del broker Celery | `redis://redis:6379/0` |
| `SECRET_KEY` | Clave para firmar tokens JWT | `[hex-32-bytes]` |
| `MUNICIPIOS` | Municipios activos | `cerete,sahagun` |
| `INP_DIR` | Directorio modelos EPANET | `/app/epanet/modelos` |
| `INP_BACKUP_DIR` | Directorio backups .inp | `/app/epanet/calibrados` |
| `SIMULATION_INTERVAL_HOURS` | Frecuencia auto-simulación | `1` |

---

## Uso de la API

La API expone documentación interactiva en Swagger UI (`/docs`). Todos los endpoints protegidos requieren `Authorization: Bearer <token>`.

### Flujo de autenticación

```bash
# 1. Login
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin&password=<tu_password>" | jq -r '.access_token')

# 2. Usar token en requests protegidos
curl http://localhost:8000/api/v1/calibracion/historial \
  -H "Authorization: Bearer $TOKEN" | jq
```

### Endpoints por módulo

#### Autenticación (`/api/v1/auth`) — Público y Protegido
| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `POST` | `/login` | No | Genera token JWT (form-urlencoded) |
| `GET` | `/me` | Token | Perfil del usuario autenticado |
| `POST` | `/cambiar-password` | Token | Cambio seguro de contraseña |

#### Red Geográfica (`/api/v1/red`) — Token requerido
| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/nodos` | FeatureCollection GeoJSON de nodos |
| `GET` | `/tuberias` | LineString GeoJSON de tuberías |
| `GET` | `/estadisticas` | Contadores rápidos de la red |

#### Alertas Operativas (`/api/v1/alertas`)
| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| `GET` | `/` | No | Lista alertas (dashboards) |
| `POST` | `/` | Token | Crear alerta |
| `PATCH` | `/{id}/atender` | Token | Marcar alerta como atendida |

#### Calibración Automática (`/api/v1/calibracion`) — Fase 3
| Método | Ruta | Roles | Descripción |
|--------|------|-------|-------------|
| `POST` | `/upload` | admin, ingeniero | Upload CSV facturación → pipeline |
| `GET` | `/historial` | admin, gerencia, ingeniero | Historial de calibraciones |
| `GET` | `/historial/{id}` | admin, gerencia, ingeniero | Detalle: MAE + nodos ajustados |

#### Escenarios What-If (`/api/v1/escenarios`) — Fase 4 ← NUEVO
| Método | Ruta | Roles | Descripción |
|--------|------|-------|-------------|
| `POST` | `/` | admin, ingeniero | Crear escenario con modificaciones |
| `GET` | `/` | admin, gerencia, ingeniero | Listar escenarios (filtro por estado) |
| `GET` | `/{id}` | admin, gerencia, ingeniero | Detalle completo + resultados delta |
| `POST` | `/{id}/simular` | admin, ingeniero | Disparar simulación comparativa |
| `DELETE` | `/{id}` | admin | Eliminar escenario (CASCADE) |

#### KPIs e Inferencia de IA (`/api/v1/kpis`) — Fase 5
| Método | Ruta | Roles | Descripción |
|--------|------|-------|-------------|
| `GET` | `/prediccion_demanda` | admin, gerencia, ingeniero | Devuelve predicción de 24h para Nodos consultados con modelo N-HiTS |

#### Telemetría IoT/SCADA (`/api/v1/telemetria`) — Fase 7 ← NUEVO
| Método | Ruta | Roles | Descripción |
|--------|------|-------|-------------|
| `POST` | `/ingesta` | admin, ingeniero | Batch insert lecturas sensores con validación física |
| `GET` | `/fusion/{nodo_id}?municipio_id=N` | admin, ingeniero | Últimas 24 ventanas: medido vs simulado + delta |

---

## Pipeline de Calibración

El pipeline se activa con `POST /api/v1/calibracion/upload` y ejecuta 5 etapas en background:

```
CSV Upload (UTF-8, coma, punto decimal)
    │
    ▼
ETAPA 1: Ingesta
  ├── Validar columnas: conexion_id, periodo_mes, periodo_ano, consumo_m3
  ├── Filtrar: consumo_m3 ≥ 0 (descartar negativos y nulos)
  └── Output: DataFrame limpio

ETAPA 2: Asignación Espacial (PostGIS)
  ├── ST_DWithin(geom::geography, ST_MakePoint(lon,lat), 100m)
  ├── Asignar nodo_epanet_id más cercano (≤ 100 m)
  └── Output: DataFrame con nodo_epanet_id

ETAPA 3: Agregación por Nodo
  ├── SUM(consumo_m3) por nodo_epanet_id
  ├── Conversión: m³ × 1000 / segundos_en_mes → L/s
  └── Output: Dict {nodo_id: demanda_lps}

ETAPA 4: Ajuste Modelo WNTR
  ├── Backup .inp ANTES de modificar: shutil.copy2()
  ├── Factor = demanda_nueva / demanda_base
  ├── Limitar: max(0.3, min(factor, 3.0))
  ├── wntr.epanet.InpFile().write(ruta, wn)
  └── Output: Lista de ajustes aplicados

ETAPA 5: Validación MAE
  ├── Simular con EpanetSimulator(wn).run_sim()
  ├── Comparar vs presiones históricas (últimos 7 días)
  ├── MAE < 5 mca  → estado "exitoso" ✅
  ├── MAE ≥ 5 mca  → restaurar backup, estado "pechoso" ⚠️
  └── Guardar en: calibraciones + nodos_ajustados
```

### Formato CSV requerido

```csv
conexion_id,periodo_mes,periodo_ano,consumo_m3,latitud,longitud
CRT-0001-A.3,1,2025,18.40,8.8902,-75.8123
CRT-0002-B.5,1,2025,22.15,8.8910,-75.8145
```

- **Encoding:** UTF-8 obligatorio
- **Separador:** coma (`,`)
- **Decimal:** punto (`.`)
- **Obligatorias:** `conexion_id`, `periodo_mes`, `periodo_ano`, `consumo_m3`
- **Opcionales:** `latitud`, `longitud` (sin ellas, asignación espacial se omite)

---

## Tests Automatizados

```bash
# Ejecutar suite completa (dentro del contenedor)
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/ -v --tb=short

# Solo tests de telemetría (Fase 7)
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_fase7.py -v

# Solo tests de IA (Fase 5)
docker exec -e PYTHONPATH=/app/src bm_app python -m pytest tests/test_ia.py -v
```

### Cobertura actual (Fases 3-7)

| Suite | Tests | Fase | Estado |
|-------|-------|------|--------|
| test_calibracion.py | 24 | Fase 3 | ✅ |
| test_escenarios.py | 26 | Fase 4 | ✅ |
| test_ia.py | 17 | Fase 5 | ✅ |
| test_fase6.py | 11 | Fase 6 | ✅ |
| test_fase7.py | 26 | Fase 7 | ✅ |
| test_concurrencia.py | 1 | Fase 7.5 | ✅ |
| **Total** | **105** | **F3-F7.5** | **100%** ✅ |

---

## Comandos CLI

```bash
# Importar red desde archivo .inp a la base de datos
python src/main.py --import cerete

# Correr simulación manual inmediata
python src/main.py --simulate

# Verificar conexión a base de datos
python src/main.py --check
```

---

## Dashboards y Visualización

### Grafana
1. Conectar a PostgreSQL (`localhost:5433` si usas Docker).
2. Importar el JSON desde `grafana/dashboard_gerencia.json`.
3. Los paneles muestran:
   - Evolución de presiones en las últimas 48h
   - Nodos con presiones críticas (< 10 mca)
   - Mapa de calor de demanda horaria

---

## Solución de Problemas

| Síntoma | Causa probable | Solución |
|---------|---------------|----------|
| `column "geom" does not exist` | Columna PostGIS mal nombrada | Usar `geom` (no `geometry`) en queries |
| `.inp no encontrado` | Ruta Windows en var de entorno | En Docker, rutas son `/app/epanet/modelos/` |
| `write_inpfile() not found` | WNTR 1.2.0 API diferente | Usar `wntr.epanet.InpFile().write(path, wn)` |
| `Credenciales incorrectas` | Password en BD ≠ .env | Verificar con `authenticate_user()` directo |
| Celery no procesa tareas | Redis caído | `docker compose logs redis` |
| MAE = null | Sin historial de presiones | Normal en primer run; historial crece con simulaciones |

---

## Roadmap

- ~~**Fase 4 — Escenarios What-If**~~ ✅ Simulaciones comparativas con semáforo de impacto
- ~~**Fase 5 — IA Predictiva**~~ ✅ N-HiTS para demanda 24h + STUMPY (Matrix Profiles) para anomalías
- ~~**Fase 6 — Balance Hídrico + Calidad**~~ ✅ Calidad del agua + Reportes regulatorios SSPD (ReportLab) + 11 tests
- ~~**Fase 7 — Telemetría IoT/SCADA**~~ ✅ Ingesta batch, agregación date_bin, fusión gemelo-sensor, alertas desviación + 26 tests
- ~~**Fase 7.5 — Hardening & Readiness**~~ ✅ Tests aislados, idempotencia DB, asincronismo Celery completo, RBAC estricto, healthchecks y logs.
- ~~**Fase 8 — Dashboards Gerenciales & UI**~~ ✅ Integración MapLibre GL, servidor Martin MVT, React Frontend + Vite, y Nginx (Zero Regressions).
- ~~**Fase 8.5 — Plataforma Web Hub & Spoke**~~ ✅ Arquitectura Next.js App Router, Mapbox GL JS interactivo, interfaz "Command Surface" asimétrica.
- ~~**Fase 9.0 — Estabilización y Verdad Operacional**~~ ✅ Alineación de versiones, Makefile, check-prereqs, smoke-test y doctor.sh.
- ~~**Fase 9.1 — Empaquetado Portable Real**~~ ✅ Dockerfile.prod, docker-compose.prod.yml, install.sh y desinstalador.
- ~~**Fase 9.2 — CI/CD & Release Management**~~ ✅ Pipelines en GitHub Actions para validación continua y CD seguro a GHCR, update.sh.
- ~~**Fase 9.3 — Seguridad Productiva**~~ ✅ Firewall restrictivo UFW, Tailscale VPN, proxy Caddy HTTPS, inyección HttpOnly y rotate-secrets.sh.
- ~~**Fase 9.4 — Estrategia de Respaldo Cloud**~~ ✅ pg_dump comprimido automatizado a AWS S3 con webhooks de alertas.
- ~~**Fase 9.5 — Observabilidad Pragmática**~~ ✅ Health endpoint seguro, structlog, Request Trace Middleware, Uptime Kuma y alertas Telegram.
- ~~**Fase 9.6 — Handover y Entrega al Cliente**~~ ✅ Runbooks de Operación e Incidentes, Guías de backup y actualización, Matriz de Responsabilidades con actas de firmas.
- ~~**Fase 10.1 — WASM Engine**~~ Retirada en F4: "Analizar un cierre" corre en el backend (WNTR) sobre la red completa.
- ~~**Fase 10.2 — PWA Avanzada**~~ Retirada en F4: sin PWA ni modo offline (plan maestro §1.2).
- ~~**Fase 10.3 — BI Self-Service**~~ ✅ Modelado dimensional con vistas materializadas, RBAC estricto en Grafana y 3 tableros gerenciales.
- **Fase 10.4 — Tele-control SCADA:** SCADA bidireccional para operar actuadores remotos.

---

## Licencia
Confidencial — Solo para uso interno.
**BlueMetrics v10.5.1** — 2026.
