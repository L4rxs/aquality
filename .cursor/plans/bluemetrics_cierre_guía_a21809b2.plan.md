---
name: BlueMetrics cierre guía
overview: "El repositorio cumple una **Fase 1 parcial** respecto a [docs/GUIA_COMPLETA_BLUEMETRICS.md](docs/GUIA_COMPLETA_BLUEMETRICS.md): núcleo de datos espaciales, simulación hidráulica WNTR, API REST básica y contenedores mínimos. Falta la mayor parte del stack operativo de la guía (~12 servicios), seguridad, orquestación con Celery Beat alineada, y los ocho módulos funcionales (calibración, escenarios, calidad/IA, frontends, etc.)."
todos:
  - id: deploy-baseline
    content: Unificar orquestación (Celery Beat vs scheduler API), añadir Grafana + Beat al compose, corregir conectividad DB en Docker, completar .inp por municipio activo
    status: pending
  - id: auth-api
    content: Implementar JWT/RBAC y routers de alertas/config/órdenes según guía y esquema existente
    status: pending
  - id: module-calibration
    content: "SQL + Celery + REST para pipeline de calibración (Sección 8): facturación, ST_DWithin, WNTR 1.x, MAE"
    status: pending
  - id: module-scenarios
    content: Persistencia y API de escenarios + simulación y comparación (Sección 9)
    status: pending
  - id: modules-advanced
    content: "Módulos 3–8: calidad WNTR, reportes/balance, ML (Prophet/IF) + MLflow según guía"
    status: pending
  - id: gis-frontend
    content: GeoServer + nginx/TLS + frontends/PWA consumiendo API y capas
    status: pending
  - id: prod-observability
    content: Backups, monitoreo (Grafana/Uptime-Kuma), pruebas y hardening de producción
    status: pending
isProject: false
---

# Estado del proyecto vs Guía BlueMetrics

## Qué describe la guía

[docs/GUIA_COMPLETA_BLUEMETRICS.md](docs/GUIA_COMPLETA_BLUEMETRICS.md) es un manual de **26 semanas**: prerrequisitos de servidor (Sección 0), flujo operativo QGIS → EPANET (1–2), **infraestructura base** Docker + PostGIS + importación (3), y luego servicios y producto (reverse proxy/TLS, API, workers, **GeoServer**, **Grafana**, **Celery Beat**, **MLflow**, frontends **nginx**, PWA, monitoreo, etc.). A partir de la **Sección 8** define **Módulo 1** (calibración con CSV de facturación, asignación espacial `ST_DWithin`, calibración WNTR, validación MAE), **Módulo 2** (escenarios y comparación vía API), y en la **Sección 10** los **módulos 3–8** (calidad del agua con WNTR 1.x, balance hídrico, reportes SSPD, IA/Prophet, anomalías, etc., según el cuerpo del documento).

## Estado actual del código (síntesis)

**Implementado de forma relevante**

- **PostGIS + esquema amplio**: [sql/schema.sql](sql/schema.sql) con `municipios`, `nodos`, `tuberias`, `patrones_demanda`, `simulaciones`, `resultados_simulacion`, tablas de calidad/alertas/órdenes y roles semilla — alineado con la *intención* de la guía para datos y KPIs.
- **Motor hidráulico**: [src/epanet/simulator.py](src/epanet/simulator.py) y [src/epanet/importer.py](src/epanet/importer.py) con WNTR (`wntr==1.2.0` en [requirements.txt](requirements.txt)).
- **API FastAPI mínima**: [src/api/main.py](src/api/main.py) con routers de municipios, nodos y simulaciones; [src/api/routers/simulaciones.py](src/api/routers/simulaciones.py) expone disparo asíncrono vía Celery y lectura de resultados.
- **Colas**: [src/core/celery_app.py](src/core/celery_app.py) + [src/tasks/simulation_tasks.py](src/tasks/simulation_tasks.py) (`simulate_municipio_task` / `simulate_all_municipios_task`).
- **Docker parcial**: [docker-compose.yml](docker-compose.yml) levanta **Postgres/PostGIS, Redis, app (uvicorn), celery-worker** — muy por debajo del stack multi-servicio de la guía.
- **Orquestación en proceso**: [src/orchestrator/scheduler.py](src/orchestrator/scheduler.py) ejecuta `simulate_all` en un **hilo** al arrancar la API (duplicación conceptual respecto a “simulación solo vía Celery/Beat” de la guía).
- **Visualización**: assets en [grafana/](grafana/) pero **no hay servicio Grafana** en el `docker-compose` actual (solo volumen `grafana_data` huérfano).
- **Modelos EPANET en repo**: solo [epanet/modelos/cerete/red_activa.inp](epanet/modelos/cerete/red_activa.inp); la guía asume carpetas por los cuatro municipios sembrados en SQL.

**Brechas claras respecto a la guía**

| Área | Guía | Repo |
|------|------|------|
| Compose / plataforma | ~12 servicios (GeoServer, Beat, MLflow, nginx, Grafana, etc.) | 4 servicios |
| Autenticación / RBAC | API protegida, JWT/OAuth2 | Sin router `auth`; CORS abierto; roles en BD sin enforcement |
| Módulo 1 calibración | Tablas `datos_facturacion`, endpoints `POST /calibracion/upload`, tareas Celery | No hay tablas ni routers de calibración en el esquema actual |
| Módulo 2 escenarios | CRUD escenarios, `.inp` derivados, comparación | No implementado |
| Módulos 3–8 | Calidad WNTR, balance, reportes, ML… | Sin tareas/API dedicadas (el simulador actual es hidráulico estándar) |
| GIS web | GeoServer + capas WMS/WFS | No hay GeoServer ni integración |
| Frontends | nginx + PWA + panel gerencia | No hay `frontend/` ni `pwa/` en el árbol actual |
| ML / experimentación | MLflow, Prophet, anomalías (según guía y [docs/implementation_plan 2 .md](docs/implementation_plan%202%20.md)) | No figura en dependencias ni servicios |
| Beat programado | Celery Beat para jobs periódicos | Comentarios en tareas apuntan a Beat, pero **no hay servicio `celery_beat`** en compose |
| Documentación interna | — | [docs/implementation_plan.md](docs/implementation_plan.md) describe refactor antiguo; [docs/implementation_plan 2 .md](docs/implementation_plan%202%20.md) está parcialmente desactualizado (ya existen Docker/FastAPI/Celery) |

**Riesgo técnico a tener en cuenta al ejecutar el plan** (sin corregir ahora): posible desalineación de `DATABASE_URL` del servicio `app` vs `postgres` en [docker-compose.yml](docker-compose.yml) (`host.docker.internal:5432` vs puerto mapeado `5433`) — conviene validar en la fase de endurecimiento del despliegue.

---

## Plan recomendado para “cerrar” según la guía (orden lógico)

### Fase A — Baseline de despliegue fiable

1. **Congelar arquitectura de runtime**: un solo camino para simulaciones periódicas — o **Celery Beat** (guía) o scheduler en API, no ambos sin criterio; documentar la decisión en README.
2. **Completar `docker-compose` mínimo de operación**: al menos **Grafana** (los provisioning ya existen), **Celery Beat** enlazado a `simulate_all_municipios_task` (o tarea equivalente), y corregir conectividad **app ↔ postgres** en red Docker.
3. **Modelos por municipio**: añadir/alinear `.inp` bajo `epanet/modelos/{cienaga_de_oro,sahagun,san_carlos}/` o desactivar municipios sin modelo para evitar fallos en `simulate_all`.

### Fase B — Seguridad y API de producto (alineado a secciones API de la guía y a [.agents/workflows/2c-auth-proteccion.md](.agents/workflows/2c-auth-proteccion.md))

4. **Autenticación JWT** (login, refresh opcional), hash de usuarios, tablas `usuarios` si la guía las define más adelante (o reutilizar esquema propuesto en la guía).
5. **Dependencias `Depends` por rol** usando los permisos semilla de [sql/schema.sql](sql/schema.sql).
6. **Endpoints REST** que la guía asume para operación: alertas (lectura/ack), configuración de umbrales, órdenes/cuadrillas si aplica al MVP operativo.

### Fase C — Módulo 1 (calibración) según Sección 8

7. **Migración SQL**: `datos_facturacion` (con `UNIQUE` multi-municipio), historial de calibraciones, rutas `epanet/calibrados/...` en volumen o host.
8. **Pipeline Celery** validando CSV, asignación `ST_DWithin`, agregación, ajuste WNTR con las correcciones críticas que la guía lista (setters WNTR 1.x, `wn.write_inpfile`, etc.).
9. **Routers** `POST /calibracion/upload`, consulta de estado/MAE y rollback de calibración si la guía lo especifica.

### Fase D — Módulo 2 (escenarios) según Sección 9

10. Tablas de escenarios + almacenamiento de variantes `.inp` o parches JSON; endpoints de creación, simulación y comparación; colas Celery dedicadas si el volumen lo exige.

### Fase E — Módulos 3–8 y stack “plataforma completa”

11. **Calidad del agua**: tarea Celery siguiendo la guía (Sección 10: `quality.parameter`, fuentes `add_source`, `bulk_lcoeff`, conversión edad).
12. **Balance hídrico / reportes regulatorios**: endpoints y jobs según especificación en la guía (SSPD u otros formatos citados).
13. **IA/ML**: añadir dependencias (Prophet, sklearn, etc. según guía), **MLflow** en compose o alternativa ligera, jobs de entrenamiento e inferencia.
14. **GeoServer**: servicio, datastore PostGIS, capas desde vistas (`vista_ultimos_resultados`, etc.) y estilos.
15. **Frontends**: panel gerencia estático + PWA según estructura de carpetas de la guía; **nginx** como reverse proxy y TLS (Sección de hardening de la guía).

### Fase F — Producción y observabilidad

16. Backups (Restic u opción de la guía), healthchecks cruzados, logs agregados, **Uptime Kuma** (si se sigue la guía al pie de la letra), pruebas de carga mínimas sobre `/api/v1`.

---

## Diagrama de evolución (objetivo)

```mermaid
flowchart LR
  subgraph today [Hoy]
    QGIS[QGIS_EPANET_manual]
    INP[INP_files]
    API[FastAPI_core]
    PG[(PostGIS)]
    WNTR[WNTR_hydraulic]
    Celery[Celery_worker]
    QGIS --> INP
    INP --> API
    API --> Celery
    Celery --> WNTR
    WNTR --> PG
  end

  subgraph target [Objetivo_guia]
    Auth[JWT_RBAC]
    Cal[Modulo1_calibracion]
    Esc[Modulo2_escenarios]
    Qual[Modulo3_calidad]
    GS[GeoServer]
    FE[Frontends_PWA]
    Beat[Celery_Beat]
    Mon[Grafana_Uptime]
  end

  today --> Auth
  today --> Beat
  Auth --> Cal
  Cal --> Esc
  Esc --> Qual
  PG --> GS
  API --> FE
  Qual --> Mon
```

---

## Entregable de “desarrollo terminado” (criterio)

Coincidencia verificable con la guía: **stack compose operativo**, **API con auth**, **simulación programada vía Beat**, **al menos un municipio con flujo E2E** (import → simular → resultados → Grafana), **Módulos 1 y 2 funcionales con endpoints de verificación** descritos en la guía, y **resto de módulos 3–8** implementados o explícitamente recortados con decisión documentada (si el alcance final es un subconjunto negociado).
