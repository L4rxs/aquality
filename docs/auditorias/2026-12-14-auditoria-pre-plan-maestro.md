# Auditoría Técnica Integral Pre-Plan Maestro Post-M2 y Plan de Acción de Saneamiento

- **Fecha de auditoría:** 2026-12-14
- **Repositorio y rama auditada:** `L4rxs/aquality` — `main` (`origin/main` en el commit `b51c981`)
- **Hitos de referencia:** `M2` (PR `#15`, `f9e802d`), investigación arquitectónica `F29`–`F30` (PR `#16`, `e9f8713`) y Plan Maestro operativo post-M2 (PR `#20`: `E0p` → `E0i1`–`E0i4` → `E0a`–`E6c`)
- **Modo de auditoría:** Inspección exhaustiva de solo lectura sobre código fuente, migraciones, infraestructura, configuración y suites de pruebas, respaldada por rastreo sistemático de referencias cruzadas.
- **Veredicto ejecutivo:** **`GO CON CONDICIONES`**
- **Seguimiento (2026-12-22):** condiciones de código cumplidas en la fase `S0`. Ver [§7](#7-cierre-y-correcciones-posteriores-2026-12-22). Las secciones 1 a 6 se conservan como se escribieron.

---

## Tabla de contenido

1. [Resumen ejecutivo y veredicto](#1-resumen-ejecutivo-y-veredicto)
2. [Matriz de verificaciones ejecutadas](#2-matriz-de-verificaciones-ejecutadas)
3. [Auditoría transversal por dominio arquitectónico](#3-auditoría-transversal-por-dominio-arquitectónico)
   - [3.1 Seguridad, autenticación, sesiones y control de acceso (RBAC)](#31-seguridad-autenticación-sesiones-y-control-de-acceso-rbac)
   - [3.2 Aislamiento multi-tenant (PostgreSQL RLS, Martin y almacén de objetos)](#32-aislamiento-multi-tenant-postgresql-rls-martin-y-almacén-de-objetos)
   - [3.3 Capa de datos, SQLAlchemy Core y cadena Alembic (0001–0020)](#33-capa-de-datos-sqlalchemy-core-y-cadena-alembic-00010020)
   - [3.4 Motor hidráulico (EPANET/WNTR), Celery y rigor analítico de datos](#34-motor-hidráulico-epanetwntr-celery-y-rigor-analítico-de-datos)
   - [3.5 Backend FastAPI y Frontend Next.js 16](#35-backend-fastapi-y-frontend-nextjs-16)
4. [Catálogo detallado de hallazgos priorizados](#4-catálogo-detallado-de-hallazgos-priorizados)
   - [P0 — Bloqueantes](#41-p0--bloqueantes)
   - [P1 — Altos](#42-p1--altos)
   - [P2 — Medios](#43-p2--medios)
   - [P3 — Bajos y mejoras de defensa en profundidad](#44-p3--bajos-y-mejoras-de-defensa-en-profundidad)
   - [Tabla resumen de hallazgos](#45-tabla-resumen-de-hallazgos)
5. [Mapa de acoplamientos y riesgos para la transición al inglés (E0i1–E0i4)](#5-mapa-de-acoplamientos-y-riesgos-para-la-transición-al-inglés-e0i1e0i4)
6. [Plan de acción propuesto (Saneamiento previo a E0p / E0i1)](#6-plan-de-acción-propuesto-saneamiento-previo-a-e0p--e0i1)
7. [Cierre y correcciones posteriores (2026-12-22)](#7-cierre-y-correcciones-posteriores-2026-12-22)

---

## 1. Resumen ejecutivo y veredicto

### Veredicto: `GO CON CONDICIONES`

La arquitectura base en `main` (`b51c981`) cumple con solidez las invariantes estructurales más delicadas de la plataforma:

- **Persistencia limpia y segura:** 100 % de acceso mediante SQLAlchemy Core síncrono con `psycopg 3`, sin ORM declarativo ni motores asíncronos paralelos, y sin vulnerabilidades de inyección SQL en las consultas `text()`.
- **Cadena de migraciones consistente:** 20 revisiones lineales (`0001_esquema_base` a `0020_presion_baja_alarma`), todas con identificadores ≤ 32 caracteres y `downgrade()` reales a partir de `0015_renombre_red`.
- **Aislamiento transaccional y seguridad OT:** Row-Level Security (RLS) aplicada al inicio de cada transacción con `set_config(..., true)` (alcance local a la transacción, sin contaminación del *pool*) y modo por defecto `cerrado`; modelos activos `epanet/modelos/*/red_activa.inp` protegidos contra escritura silenciosa; telecontrol implementado estrictamente como registro de órdenes sin actuación física sobre equipos OT/SCADA; documentos firmados protegidos con bloqueo de objetos (*Object Lock*).
- **Calidad estática Python:** `ruff check .` y `ruff format --check .` pasan con 0 errores sobre los 300 archivos Python del repositorio.

No obstante, **antes de ejecutar el bloque de transición al inglés (`E0i1`–`E0i4`) —y como parte o antesala inmediata de `E0p`— deben resolverse dos bloqueantes (`P0`) y un conjunto acotado de defectos funcionales (`P1`)** para no arrastrar fallas de aislamiento, datos fabricados ni errores silenciosos a una refactorización masiva de esquema, código Python, tareas Celery y contratos JSON:

1. **Bloqueante operativo (`P0-01`):** Las últimas 5 ejecuciones de `CI Pipeline` en `main` fallaron instantáneamente (~2 s) en sus 8 *jobs* sin ejecutar pasos. La estrategia *nube-primero* del Plan Maestro exige restablecer el CI en GitHub Actions antes de iniciar cambios estructurales.
2. **Bloqueante de aislamiento multi-tenant (`P0-02`):** Los endpoints `GET /api/v1/auth/bloqueos` y `POST /api/v1/auth/bloqueos/desbloquear` leen y borran contadores globales en Valkey/Redis sin filtrar por `organizacion_id`, permitiendo que el administrador de una organización enumere cuentas bloqueadas e IPs de otras organizaciones y levante sus bloqueos.
3. **Defectos funcionales altos (`P1-01` a `P1-06`):**
   - El resumen en tiempo real de telecontrol (`datos_tiempo_real`) consulta una tabla inexistente (`alertas_anomalia`), reportando siempre `alertas_activas: 0`.
   - Dos flujos asíncronos (`POST /api/v1/redes/{red_id}/simulate` y `POST /api/v1/red/confianza/recalcular`) no registran su tarea en `tareas_async`, haciendo que `GET /api/v1/tareas/{task_id}` responda `PENDING` indefinidamente bajo RLS.
   - `panel_general.py` fabrica `0.0` cuando faltan registros de `balance_hidrico` o `resultados_simulacion`, mostrando `IANC global: 0,00 %` dentro de banda normal en `/overview` en lugar de `"Sin datos"`.
   - El WebSocket `/api/v1/scada/control/ws/{red_id}` no verifica pertenencia de `red_id`, omite `debe_cambiar_password`, no comprueba revocación de sesión durante el *stream*, bloquea el *event loop* con SQL síncrono y filtra `str(e)`.
   - `src/api/routers/simulaciones.py` filtra `str(e)` en respuestas HTTP 500, saltándose el manejador global RFC 9457.
   - El tablero `dashboard_gerencia.json` de Grafana tiene una consulta SQL rota (`SELECT COUNT(DISTINCT nodo_id) FROM nodos`).

---

## 2. Matriz de verificaciones ejecutadas

| Verificación / Comando | Estado | Evidencia / Resumen de salida |
|---|---|---|
| `git status && git branch -a && git log -n 5 --oneline` | **OK** | Rama `main` alineada con `origin/main` en `b51c981`. Árbol de trabajo limpio, sin archivos huérfanos. |
| `ruff check .` | **OK** | `All checks passed!` (código `0`). |
| `ruff format --check .` | **OK** | `300 files already formatted` (código `0`). |
| `mypy` | **No verificado** | El binario global `/opt/pipx/bin/mypy` falla al cargar el plugin `pydantic.mypy` (`No module named 'pydantic'`). El entorno aislado de auditoría no cuenta con `requirements-dev.lock` instalado. |
| `APP_ENV=test PYTHONPATH=src:. pytest tests/` | **No verificado** | `/opt/pipx/bin/pytest` carece de las dependencias del proyecto (`ModuleNotFoundError: No module named 'fastapi'`) y no hay servicios PostgreSQL 18 ni Valkey/Redis activos en la máquina virtual de auditoría. |
| `cd frontend/aquality-web && npm run lint && npm run build && npm run test` | **No verificado** | `frontend/aquality-web/node_modules` no está instalado en el entorno de solo lectura. |
| Escaneo de secretos (`.gitleaks.toml` + búsqueda de patrones) | **No verificado** *(parcial OK)* | Binario `gitleaks` no preinstalado en la VM. Revisión estática de [`.gitleaks.toml`](../../.gitleaks.toml), [`.gitleaksignore`](../../.gitleaksignore) y escaneo `rg` de llaves privadas/tokens (`PRIVATE KEY`, `ghp_`, `AIza`, `sk-`, `AKIA`) con `0` hallazgos en el árbol versionado. |
| Estado de CI en GitHub (`gh run list -L 5 --branch main`) | **Falla** | Los 5 runs más recientes en `main` (`49059843791`, `49056765844`, `49056529809`, `49056436124`, `49015862569`) finalizaron con `conclusion: failure` en ~2 s y `steps: []` en los 8 *jobs*. |

---

## 3. Auditoría transversal por dominio arquitectónico

### 3.1 Seguridad, autenticación, sesiones y control de acceso (RBAC)

#### Inventario de rutas y cumplimiento de `require_role`
Se auditaron mediante análisis AST todos los enrutadores bajo [`src/api/routers/`](../../src/api/routers/) (22 módulos) y [`src/api/main.py`](../../src/api/main.py):

- **Rutas públicas explícitas (4):**
  1. `GET /health` ([`src/api/main.py`](../../src/api/main.py) líneas 158–173): protegida con `health_limiter` (60 req/min/IP) y ejecutada bajo `rls.contexto(rls.SISTEMA)` sin exponer datos de ninguna red ni credenciales.
  2. `POST /api/v1/auth/login` ([`src/api/routers/auth.py`](../../src/api/routers/auth.py) líneas 114–152): protegida con bloqueo progresivo en Valkey/Redis por IP y por usuario (`10` fallos → HTTP `429` con cabecera `Retry-After` durante `15` min).
  3. `GET /api/v1/auditoria/verificar/{huella}` ([`src/api/routers/auditoria.py`](../../src/api/routers/auditoria.py) líneas 320–328): destino público del QR de dictámenes; devuelve únicamente metadatos de autenticidad y SHA-256 sin geometrías ni datos de la red.
  4. `POST /api/v1/visitas/enlace` ([`src/api/routers/visitas.py`](../../src/api/routers/visitas.py) líneas 295–322): recibe el token en el cuerpo JSON (nunca en query string), resuelve su `organizacion_id` en modo `SISTEMA`, registra el acceso en `bitacora_accesos` y consulta la vista pública bajo `rls.de_organizacion(organizacion)`.
- **Rutas autenticadas por cookie de renovación (2):**
  - `POST /api/v1/auth/refresh` y `POST /api/v1/auth/logout` ([`src/api/routers/auth.py`](../../src/api/routers/auth.py) líneas 155–196): validan criptográficamente el JWT de refresh (`typ == "refresh"`), rotan atómicamente `refresh_jti` mediante script Lua (`_LUA_ROTAR` en [`src/api/core/sesiones.py`](../../src/api/core/sesiones.py) líneas 114–134) y revocan la sesión completa si detectan reutilización de un `jti` anterior.
- **Documentación OpenAPI protegida (3):**
  - `GET /openapi.json`, `GET /docs` y `GET /redoc` ([`src/api/main.py`](../../src/api/main.py) líneas 140–155): deshabilitadas públicamente en `FastAPI(...)` y servidas únicamente a `require_role(["admin"])`.
- **Rutas HTTP de negocio:** **100 %** declaran `Depends(require_role(...))` usando exclusivamente roles válidos del catálogo `TODOS_LOS_ROLES = ["admin", "gerencia", "ingeniero", "operador"]` (respaldado por [`tests/test_f02_seguridad_acceso.py`](../../tests/test_f02_seguridad_acceso.py)).
- **Ruta WebSocket (1):** `WS /api/v1/scada/control/ws/{red_id}` ([`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py) líneas 210–246) valida cookie `httpOnly` `access_token` y pertenencia a `ROLES_TELECONTROL = ["admin", "ingeniero"]`, rechazando el *handshake* con `send_denial_response` (401/403). Presenta, sin embargo, brechas de revocación y validación detalladas en `P1-03`.

#### Cookies, JWT, proxy inverso y contenedores
- **Cookies de sesión ([`src/api/routers/auth.py`](../../src/api/routers/auth.py) líneas 67–107):** `HttpOnly=True`, `Secure=(app_env == "production")`, `SameSite="strict"` en producción (`"lax"` fuera de producción). La cookie `refresh_token` restringe su `path` a `/api/v1/auth` para no viajar a `/tiles` ni al resto de endpoints.
- **Caddy ([`Caddyfile`](../../Caddyfile)):** Unifica frontend, API y Martin bajo un mismo origen, fija cabeceras HSTS, `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff` y `Referrer-Policy`, elimina `Server`, sincroniza `keepalive 60s` frente a los `75s` de `uvicorn` y protege `/tiles/*` con `forward_auth` hacia `/api/v1/auth/teselas`.
- **Imágenes y Compose ([`Dockerfile.prod`](../../Dockerfile.prod), [`docker-compose.prod.yml`](../../docker-compose.prod.yml)):** Imágenes de terceros fijadas por digest SHA-256 (`postgis:18-3.6`, `valkey:9.0.8-alpine`, `seaweedfs:4.56`, `martin:1.16.1`, `caddy:2.11.9-alpine`, `grafana:12.4.16`, `uptime-kuma:2.5.13`), dependencias Python instaladas con `--require-hashes --no-deps`, ejecución sin privilegios (`USER appuser`, UID 1000), PostgreSQL sin puerto publicado al host y servicios auxiliares publicados únicamente en `127.0.0.1`.

---

### 3.2 Aislamiento multi-tenant (PostgreSQL RLS, Martin y almacén de objetos)

- **Mecanismo RLS ([`src/api/core/rls.py`](../../src/api/core/rls.py) y [`src/api/core/database.py`](../../src/api/core/database.py)):**
  - Un único `engine` síncrono registra un listener `@event.listens_for(engine, "begin")` que ejecuta en cada transacción:
    ```sql
    SELECT set_config('role', %(rol)s, true),
           set_config('app.organizacion_id', %(org)s, true),
           set_config('app.usuario_id', %(usu)s, true)
    ```
  - Al pasar `is_local = true` a `set_config`, la configuración vive estrictamente durante la transacción en curso y **jamás contamina la conexión al volver al pool de SQLAlchemy**, incluso si una petición falla o hace `rollback()`.
  - El valor inicial del proceso es `CERRADO` (`role = aquality_rls`, `org = ''`, `usu = ''`), por lo que cualquier ruta o worker que olvide fijar contexto lee cero filas y no puede insertar.
- **Propagación a Celery ([`src/core/tareas.py`](../../src/core/tareas.py) líneas 264–303):**
  - El signal `before_task_publish` inyecta `aq_modo`, `aq_organizacion_id` y `aq_usuario_id` en las cabeceras del mensaje.
  - `TareaRastreada.__call__` restaura ese contexto con `with rls.contexto(contexto_de_tarea(self)):` antes de tocar `tareas_async` o ejecutar la tarea. Solo las tareas declaradas en `TAREAS_SISTEMA` (programadas por Celery Beat) caen a `rls.SISTEMA` cuando llegan sin cabeceras.
- **Teselas vectoriales Martin ([`martin/config.yaml`](../../martin/config.yaml), [`src/api/services/teselas.py`](../../src/api/services/teselas.py)):**
  - `auto_publish: false`; solo se exponen las funciones `mvt_red_nodos` y `mvt_red_tuberias`.
  - Caddy intercepta `/tiles/*` y delega en `/api/v1/auth/teselas`, donde la API verifica `?red=<id>` contra `aq_redes_visibles()` bajo RLS (respetando también restricciones por usuario en `usuarios_redes`) o `?org=<id>` si el usuario no está limitado a subconjunto de redes.
- **Almacén de objetos ([`src/api/services/documentos.py`](../../src/api/services/documentos.py) líneas 61–98):**
  - Todo objeto nuevo se guarda bajo `org/<organizacion_id>/<clave>` y `comprobar_acceso()` valida coincidencia estricta con `rls.actual().organizacion_id` (las claves históricas sin prefijo previas a F13 solo son legibles por `rls.organizacion_inicial()`).
- **Brechas detectadas en el aislamiento:**
  1. Contadores de bloqueo de login en Redis sin partición por organización (`P0-02`).
  2. Handshake de WebSocket SCADA sin validación previa de visibilidad de `red_id` (`P1-03`).
  3. Dashboards de Grafana conectados directamente con el usuario propietario del esquema (`POSTGRES_USER`, sin RLS), lo que mezcla organizaciones si se despliega más de una organización en la misma instancia (`P1-06`).

---

### 3.3 Capa de datos, SQLAlchemy Core y cadena Alembic (0001–0020)

- **Ausencia total de ORM declarativo:** Búsqueda exhaustiva en `src/` confirma `0` usos de `declarative_base`, `DeclarativeBase`, `Mapped[...]`, `mapped_column`, `psycopg2`, `asyncpg` o `create_async_engine`.
- **Auditoría de interpolación SQL (`text()`):** Se inspeccionaron las 61 coincidencias de `text(f...)` o concatenación en `src/` y `alembic/`:
  - Todas las interpolaciones en `src/api/` usan listas constantes de columnas (`_COLUMNAS`), cláusulas condicionales estáticas con placeholders nombrados (`filtros += " AND a.severidad = :sev"`), `FOR UPDATE` booleano o nombres de tabla de listas cerradas internas (`auditoria_corridas` / `reportes_generados`, vistas materializadas fijas en tareas BI). Ningún dato de usuario se interpola jamás en SQL.
- **Auditoría de la cadena Alembic (`alembic/versions/0001` a `0020`):**

| Archivo | `revision` (longitud) | `down_revision` | Estado de `downgrade()` |
|---|---|---|---|
| `0001_esquema_base.py` | `0001_esquema_base` (17) | `None` | `NotImplementedError` (permitido ≤ 0014) |
| `0002_enlace_visita_reimprimible.py` | `0002_enlace_visita_reimprimible` (31) | `0001_esquema_base` | `NotImplementedError` (permitido ≤ 0014) |
| `0003_importacion_universal.py` | `0003_importacion_universal` (26) | `0002_enlace_visita_reimprimible` | `NotImplementedError` (permitido ≤ 0014) |
| `0004_reglas_hidrantes_y_avisos.py` | `0004_reglas_hidrantes_y_avisos` (30) | `0003_importacion_universal` | `NotImplementedError` (permitido ≤ 0014) |
| `0005_particionado_mensual.py` | `0005_particionado_mensual` (25) | `0004_reglas_hidrantes_y_avisos` | `NotImplementedError` (permitido ≤ 0014) |
| `0006_importacion_asincrona.py` | `0006_importacion_asincrona` (26) | `0005_particionado_mensual` | `NotImplementedError` (permitido ≤ 0014) |
| `0007_reglas_tipo_fuente.py` | `0007_reglas_tipo_fuente` (23) | `0006_importacion_asincrona` | `NotImplementedError` (permitido ≤ 0014) |
| `0008_cotejo_texto_literal.py` | `0008_cotejo_texto_literal` (25) | `0007_reglas_tipo_fuente` | `NotImplementedError` (permitido ≤ 0014) |
| `0009_perfil_profesional.py` | `0009_perfil_profesional` (23) | `0008_cotejo_texto_literal` | `NotImplementedError` (permitido ≤ 0014) |
| `0010_documentos_firmados.py` | `0010_documentos_firmados` (24) | `0009_perfil_profesional` | `NotImplementedError` (permitido ≤ 0014) |
| `0011_aval_reglas.py` | `0011_aval_reglas` (16) | `0010_documentos_firmados` | `NotImplementedError` (permitido ≤ 0014) |
| `0012_repositorio_modelos.py` | `0012_repositorio_modelos` (24) | `0011_aval_reglas` | `NotImplementedError` (permitido ≤ 0014) |
| `0013_auditoria_acoplada.py` | `0013_auditoria_acoplada` (23) | `0012_repositorio_modelos` | `NotImplementedError` (permitido ≤ 0014) |
| `0014_gestion_usuarios.py` | `0014_gestion_usuarios` (21) | `0013_auditoria_acoplada` | `NotImplementedError` (frontera de reversibilidad) |
| `0015_renombre_red.py` | `0015_renombre_red` (17) | `0014_gestion_usuarios` | **Real** (revierte `redes` → `municipios`, `red_id` → `municipio_id`, vistas y funciones) |
| `0016_organizaciones_rls.py` | `0016_organizaciones_rls` (23) | `0015_renombre_red` | **Real** (revierte `security_invoker`, políticas RLS, triggers, `organizacion_id`, `usuarios_redes` y nombres `aq_nombres_red_f13`) |
| `0017_cartografia_red.py` | `0017_cartografia_red` (20) | `0016_organizaciones_rls` | **Real** (restaura funciones MVT `0016`, elimina `caudales_tuberia` y columnas de cartografía) |
| `0018_teselas_todas_tuberias.py` | `0018_teselas_todas_tuberias` (27) | `0017_cartografia_red` | **Real** (`op.execute(FUNCION_0017)`) |
| `0019_impacto_incremental_empalme.py` | `0019_impacto_incremental_empalme` (32) | `0018_teselas_todas_tuberias` | **Real** (elimina columnas `excepcion`/`veredicto_automatico` y restaura `auditoria_reglas`) |
| `0020_presion_baja_alarma.py` | `0020_presion_baja_alarma` (24) | `0019_impacto_incremental_empalme` | **Real** *(con matiz de datos: revierte `critical` → `warning` en todas las alertas activas de `presion_baja`)* |

---

### 3.4 Motor hidráulico (EPANET/WNTR), Celery y rigor analítico de datos

- **Aislamiento de ejecución EPANET ([`src/epanet/simulator.py`](../../src/epanet/simulator.py)):**
  - Todas las corridas usan `tempfile.TemporaryDirectory(prefix="aq_sim_")` para evitar colisión de archivos `.inp`/`.rpt`/`.bin` entre procesos concurrentes.
  - Respeta el `hydraulic_timestep` del modelo (solo lo acota a `3600 s` si supera 1 h) y traduce detenciones de EPANET (`EXECUTION HALTED` / `UNBALANCED STOP`) a `SimulationError` explícito en español.
  - Si falta una hora esperada en la matriz de resultados, lanza `SimulationError` en vez de rellenar con ceros, y cuando el modelo no simula calidad (`NONE`), guarda `NULL` en `calidad` y `edad_agua` (líneas 240–261).
- **Inmutabilidad de `red_activa.inp`:**
  - Ninguna tarea de simulación, cierre, plan de visita, auditoría ni calibración escribe sobre `epanet/modelos/*/red_activa.inp`. Los modelos activos se gestionan mediante `ModelStore` (`modelos_version` + almacén de objetos con verificación SHA-256) y [`tests/conftest.py`](../../tests/conftest.py) verifica la huella SHA-256 al cerrar la sesión de pruebas.
- **Robustez de Celery ([`src/core/celery_app.py`](../../src/core/celery_app.py) y [`src/core/tareas.py`](../../src/core/tareas.py)):**
  - `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, límites `(soft_time_limit, time_limit)` explícitos por tarea (`LIMITES`), `visibility_timeout` calculado como `2 * _MAX_LIMITE + 600` (`4200 s`, superior a los `1800 s` de auditoría) y reciclaje de hijos en producción (`--max-memory-per-child=800000`, `--max-tasks-per-child=20`).
  - Separación de colas dedicada: `simulacion_interactiva` (`worker-sim-interactivo`), `simulacion_batch` (`worker-sim` con `cpu_shares: 256`), `auditoria` (`worker-auditoria`), `general` (`worker-general`) y `ml` (`worker-ml`, solo bajo perfil `ml` y `ML_HABILITADO=true`).
- **Desviaciones detectadas:** flujos que omiten `core.tareas.encolar()` (`P1-02`), fabricación de `0.0` en `panel_general.py` y `1.0` en `importer.py` (`P1-04`), precalentamiento WNTR innecesario en `worker-general` (`P2-04`) y asimetría de registro de fallo en `TareaAbandonada` (`P2-07`).

---

### 3.5 Backend FastAPI y Frontend Next.js 16

- **Contrato de errores RFC 9457 ([`src/api/core/problemas.py`](../../src/api/core/problemas.py)):** Todos los `HTTPException`, `ErrorDeDominio`, `RequestValidationError` (422 con mensajes de campos traducidos al español) y excepciones no controladas devuelven `application/problem+json` con `type`, `title`, `status`, `detail` e `instance`, conservando cabeceras (`Retry-After`, `WWW-Authenticate`). La única desviación son dos capturas manuales con `str(e)` en `src/api/routers/simulaciones.py` (`P1-05`).
- **Separación de capas en backend:** Respetada en 19 de los 22 routers; persiste SQL directo en [`src/api/routers/reportes.py`](../../src/api/routers/reportes.py), [`src/api/routers/campo.py`](../../src/api/routers/campo.py) y [`src/api/routers/tareas.py`](../../src/api/routers/tareas.py) (`P2-05`).
- **Frontend Next.js 16 ([`frontend/aquality-web/`](../../frontend/aquality-web/)):**
  - Configuración 100 % en tiempo de ejecución vía [`src/app/config.json/route.ts`](../../frontend/aquality-web/src/app/config.json/route.ts) y [`src/lib/config/runtime.ts`](../../frontend/aquality-web/src/lib/config/runtime.ts) (`AQUALITY_API_URL`, `AQUALITY_MARTIN_URL`), permitiendo una única imagen Docker para cualquier entorno. La única variable `NEXT_PUBLIC_*` activa en código de producción es `NEXT_PUBLIC_DEMO_MODE` (aislada con marca de agua).
  - [`src/lib/api/client.ts`](../../frontend/aquality-web/src/lib/api/client.ts) centraliza llamadas con `withCredentials: true`, deduplica renovaciones concurrentes de sesión (`renovacionEnCurso`), utiliza `fetch(..., { keepalive: true })` en `/auth/refresh` para evitar pérdidas de cookie rotada durante navegaciones y evita redirecciones múltiples al login (`navegandoAlLogin`).
  - Cero cálculo hidráulico en cliente (ni `epanet-js` ni WASM); cartografía 100 % en MapLibre GL consumiendo Martin.
  - **Deuda de tipado:** Existen **66** directivas `@typescript-eslint/no-explicit-any` en `frontend/aquality-web/src/`, incluyendo mapeadores de respuestas HTTP en `hooks/` y `store/`, lo que representa un riesgo alto de regresiones silenciosas al renombrar claves JSON en `E0i4` (`P2-05`).

---

## 4. Catálogo detallado de hallazgos priorizados

### 4.1 P0 — Bloqueantes

---

#### `P0-01` — Fallo instantáneo sistemático del `CI Pipeline` en los últimos 5 commits de `main`

- **Severidad:** P0 (Bloqueante operativo)
- **Ubicación:** [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) líneas 8–631 y ejecuciones en GitHub Actions de `main`: `#49059843791` (`b51c981`), `#49056765844` (`8e05cb7`), `#49056529809` (`420aedc`), `#49056436124` (`e9f8713`) y `#49015862569` (`f9e802d`).
- **Evidencia:**
  La consulta `gh run view 49059843791 --json jobs` sobre el último commit de `main` muestra los 8 *jobs* (`Producción (imágenes, compose y humo)`, `Security Scanning`, `Calidad (pre-commit)`, `E2E (Playwright, axe AA y regresión visual)`, `Backend Tests (Python, valkey)`, `Frontend Tests (TypeScript/React)`, `Backend Tests (Python, redis)` y `CI Summary`) con:
  - `conclusion: "failure"`
  - `steps: []` (ningún paso llega a iniciar en el runner)
  - Duración total entre `startedAt` y `completedAt` de **1 a 2 segundos** (`03:06:56Z` → `03:06:58Z`).
- **Impacto:**
  El Plan Maestro (PR `#20`) fija la nube como entorno de verificación por defecto (`entorno_pruebas_defecto: "nube"`, dado el límite de 8 GB de RAM del PC local) y define `E0p` como compuerta de línea base en la nube antes de iniciar `E0i1`–`E0i4`. Ejecutar una migración completa de esquema PostgreSQL (`E0i2`), módulos Python/Celery (`E0i3`) y contratos API/Frontend (`E0i4`) con GitHub Actions inoperativo elimina la red de seguridad automatizada.
- **¿Bloquea el inicio del Plan Maestro?:** **Sí** (debe quedar resuelto como primer paso de `E0p` o antes de fusionar cambios de código).
- **Remediación recomendada:**
  1. Verificar en la pestaña *Actions* / *Billing & plans* de GitHub el motivo administrativo del rechazo inmediato de runners (límite de gasto o cuota de minutos de Actions en repositorio privado, o permisos de Actions).
  2. Aplicar la regla de ahorro de minutos prevista en el Plan Maestro para PRs en borrador (ejecutar matriz pesada solo en `ready_for_review`, `push` a `main`, `workflow_dispatch` o etiqueta `ci-completo`) y confirmar una corrida verde íntegra sobre `main`.

---

#### `P0-02` — Fuga de aislamiento multi-tenant en consulta y levantamiento de bloqueos de login (`/api/v1/auth/bloqueos`)

- **Severidad:** P0 (Seguridad / Aislamiento entre organizaciones)
- **Ubicación:**
  - [`src/api/routers/auth.py`](../../src/api/routers/auth.py) líneas 262–284 (`listar_bloqueos`, `desbloquear_login`)
  - [`src/api/services/autenticacion.py`](../../src/api/services/autenticacion.py) líneas 192–219 (`bloqueos`, `desbloquear`)
  - [`src/api/core/sesiones.py`](../../src/api/core/sesiones.py) líneas 166–172 y 236–275 (`contadores_login`, `desbloquear_login`)
- **Evidencia:**
  ```python
  # src/api/core/sesiones.py:236-247
  def contadores_login() -> list[dict]:
      """Contadores de fallos vigentes (por IP y por usuario), con su estado de bloqueo."""
      prefijo = f"{PREFIJO}:login:fallos:"
      filas = []
      try:
          cli = cliente_redis()
          for clave in cli.scan_iter(match=prefijo + "*", count=500):
              ...
  ```
  Y en [`src/api/routers/auth.py`](../../src/api/routers/auth.py) líneas 262–284:
  ```python
  @router.get("/bloqueos", response_model=None)
  def listar_bloqueos(current_user: dict = Depends(require_role(["admin"]))) -> dict[str, Any]:
      return svc.bloqueos()
  ```
  El rol `admin` es un rol **por organización** (cada organización creada bajo ADR 0016 tiene su propio usuario `admin`, como demuestra `f13_admin_b` en [`tests/test_f13_organizaciones.py`](../../tests/test_f13_organizaciones.py) líneas 140–156). Sin embargo, `listar_bloqueos` no recibe `db: Session = Depends(get_db)` ni filtra en Redis por organización, y `desbloquear_login` borra cualquier clave `aq:login:fallos:usuario:<valor>` o `aq:login:fallos:ip:<valor>` sin comprobar a qué organización pertenece `<valor>`.
- **Impacto:**
  1. **Fuga de información entre tenants:** El `admin` de la Organización A ve en texto plano los nombres de usuario/correos intentados y las direcciones IP públicas de los operadores de la Organización B.
  2. **Debilitamiento de control anti-fuerza bruta:** El `admin` de una organización puede desbloquear cuentas o IPs atacantes dirigidas contra usuarios de otra organización.
- **¿Bloquea el inicio del Plan Maestro?:** **Sí** (vulnera la invariante de aislamiento multi-tenant antes de `E0i3`/`E0i4`).
- **Remediación recomendada:**
  1. Pasar `db: Session = Depends(get_db)` a `listar_bloqueos` y `desbloquear_login`.
  2. Bajo la sesión RLS activa del `admin` (que solo ve filas de `usuarios` de su propia organización):
     - Filtrar los contadores de `tipo == "usuario"` conservando únicamente aquellos cuyo `valor` coincida con `lower(username)` o `lower(email)` de un usuario de su organización.
     - Mostrar y permitir desbloquear contadores de `tipo == "ip"` únicamente cuando la instalación tenga una sola organización (`SELECT aq_org_unica() IS NOT NULL`) o para cuentas de la organización inicial si así se define explícitamente; en multi-organización devolver `403`/`404` si el usuario objetivo no pertenece a la organización del administrador.
  3. Añadir prueba de aislamiento cruzado `A ↔ B` en [`tests/test_f13_organizaciones.py`](../../tests/test_f13_organizaciones.py).

---

### 4.2 P1 — Altos

---

#### `P1-01` — Consulta a tabla inexistente `alertas_anomalia` en `telecontrol.datos_tiempo_real` oculta siempre las alertas activas (`0`)

- **Severidad:** P1 (Bug funcional + violación de rigor de datos en tiempo real)
- **Ubicación:** [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 209–224 (`datos_tiempo_real`).
- **Evidencia:**
  ```python
  alertas = 0
  if db.execute(
      text("""
          SELECT EXISTS (
              SELECT 1 FROM information_schema.tables
              WHERE table_schema = 'public' AND table_name = 'alertas_anomalia'
          )
      """)
  ).scalar():
      alertas = (
          db.execute(
              text("SELECT COUNT(*) FROM alertas_anomalia WHERE red_id = :mun AND atendida = FALSE"),
              {"mun": red_id},
          ).scalar()
          or 0
      )
  ```
  El rastreo completo en `alembic/`, `sql/` y `src/` confirma que **la tabla `alertas_anomalia` no existe en ninguna migración**; las tablas reales del esquema son `alertas` (`activa = TRUE AND atendida_en IS NULL`) y `detecciones_anomalias`.
- **Impacto:**
  1. El WebSocket SCADA (`/api/v1/scada/control/ws/{red_id}`) emite **siempre `"alertas_activas": 0`**, incluso durante alarmas críticas activas de baja presión o anomalías en la red.
  2. Ejecuta una consulta superflua contra `information_schema.tables` cada 5 segundos por cada cliente conectado.
  3. Si se migra mecánicamente al inglés en `E0i2`/`E0i3`, el defecto quedará camuflado con un nombre nuevo en inglés.
- **¿Bloquea el inicio del Plan Maestro?:** **No**, pero debe corregirse antes de `E0i2`.
- **Remediación recomendada:**
  Reemplazar el bloque por una consulta directa sobre la tabla real bajo RLS:
  ```sql
  SELECT COUNT(*) FROM alertas
  WHERE red_id = :red_id AND activa = TRUE AND atendida_en IS NULL
  ```
  eliminando la verificación contra `information_schema.tables`.

---

#### `P1-02` — Tareas asíncronas lanzadas sin `core.tareas.encolar()` quedan en `PENDING` permanente al consultar `/api/v1/tareas/{task_id}`

- **Severidad:** P1 (Bug funcional en seguimiento de tareas bajo RLS)
- **Ubicación:**
  - [`src/api/routers/simulaciones.py`](../../src/api/routers/simulaciones.py) línea 35 (`api_lanzar_simulacion`)
  - [`src/api/routers/red.py`](../../src/api/routers/red.py) líneas 81–82 (`post_recalcular_confianza`)
  - [`src/api/services/calibracion.py`](../../src/api/services/calibracion.py) línea 485 (simulación post-aprobación)
  - [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 99–109 (`solicitar`)
  - [`src/api/routers/tareas.py`](../../src/api/routers/tareas.py) líneas 27–47 (`get_task_status`)
- **Evidencia:**
  En [`src/api/routers/tareas.py`](../../src/api/routers/tareas.py) líneas 27–37:
  ```python
  row = db.execute(
      text("SELECT estado, resultado, error, creado_en, intentos FROM tareas_async WHERE id=:id"), {"id": task_id}
  ).fetchone()
  if row is None:
      # F13: Sin registro visible no se consulta Redis...
      return {"task_id": task_id, "state": "PENDING", "result": None, ...}
  ```
  Sin embargo, `POST /api/v1/red/confianza/recalcular` devuelve `{"banda_task_id": task.id}` tras invocar `celery_app.send_task(...)` directamente, y `POST /api/v1/redes/{red_id}/simulate` devuelve `Task ID: {task.id}` tras invocar `simular_red_interactiva.apply_async(args=[red_id])`, **sin insertar fila en `tareas_async`**. Como `_iniciar()` en [`src/core/tareas.py`](../../src/core/tareas.py) líneas 151–170 hace `UPDATE tareas_async ... WHERE id = :id` (no `INSERT`), la fila nunca llega a existir.
- **Impacto:**
  1. Todo sondeo a `GET /api/v1/tareas/{task_id}` para `banda_task_id` o para una simulación manual responde `state: "PENDING"` para siempre, aunque el worker ya haya completado o fallado la tarea.
  2. Esas tareas quedan fuera del alcance de `limpiar_tareas_colgadas`.
  3. En `telecontrol.solicitar()`, si el worker muere repetidamente o la tarea expira, `marcar_dominio_error` tampoco pasa la fila de `comandos_scada` de `pendiente_simulacion` a `error`/`rechazado`.
- **¿Bloquea el inicio del Plan Maestro?:** **No**, pero debe corregirse antes de `E0i3`.
- **Remediación recomendada:**
  Enrutar `api_lanzar_simulacion`, `post_recalcular_confianza` y `telecontrol.solicitar` a través de [`core.tareas.encolar()`](../../src/core/tareas.py), y contemplar `comandos_scada` (si se vincula `task_id` o manejo equivalente) o su limpieza de órdenes estancadas.

---

#### `P1-03` — Brechas de seguridad y concurrencia en WebSocket SCADA (`/api/v1/scada/control/ws/{red_id}`)

- **Severidad:** P1 (Seguridad de sesión / Aislamiento / Concurrencia ASGI)
- **Ubicación:**
  - [`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py) líneas 196–246 (`_obtener_datos_realtime`, `websocket_scada`)
  - [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 244–246 (`datos_tiempo_real`)
- **Evidencia:**
  1. **Sin validación de `debe_cambiar_password`:** `websocket_scada` llama a `usuario_de_websocket(websocket)` y `rol_de_usuario(usuario["id"])`, pero omite verificar `if usuario.get("debe_cambiar_password"):` (control que `require_role` sí aplica en todas las rutas HTTP en [`src/api/core/security.py`](../../src/api/core/security.py) líneas 495–500).
  2. **Sin validación previa de pertenencia de `red_id`:** Acepta la conexión (`await websocket.accept()`) sin comprobar `SELECT 1 FROM redes WHERE id = :id` bajo el contexto RLS del usuario; ante un `red_id` de otra organización mantiene abierto el socket enviando contadores en `0` en vez de rechazar con `403`/`404`.
  3. **Sin verificación de revocación de sesión durante la vida del socket:** El bucle `while True:` (líneas 236–238) nunca vuelve a consultar `sesiones.usuario_de_sesion(usuario["sid"])`. Si el usuario cierra sesión, cambia su contraseña o es desactivado por un administrador, el WebSocket sigue transmitiendo indefinidamente.
  4. **Bloqueo del *event loop* y retención de sesión:** `websocket_scada` es `async def`, recibe `db: Session = Depends(get_db)` abierta durante toda la vida del socket y llama síncronamente a `_obtener_datos_realtime(db, red_id)` dentro del hilo del *event loop*.
  5. **Fuga de excepción interna:** En [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) línea 246 devuelve `"error": str(e)` al cliente.
- **Impacto:** Incumplimiento de las garantías de revocación inmediata (F2) y cambio obligatorio de contraseña inicial (F27b), exposición de detalles internos de base de datos y degradación de latencia HTTP en `uvicorn` cuando hay múltiples conexiones WebSocket activas.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:**
  1. Rechazar el *handshake* con `403` si `usuario.get("debe_cambiar_password")` es verdadero o si `red_id` no es visible en `redes` bajo el contexto RLS del usuario.
  2. No inyectar `Depends(get_db)` de larga duración en el WebSocket; abrir una sesión corta por ciclo dentro de una función ejecutada con `await asyncio.to_thread(...)`, revalidando antes `sesiones.usuario_de_sesion(usuario["sid"]) == usuario["id"]` (y cerrando con `code=1008` si la sesión expiró o fue revocada).
  3. Sustituir `"error": str(e)` por un mensaje estático en español (`"No fue posible consultar el estado del telecontrol"`).

---

#### `P1-04` — Fabricación de valores `0.0` en `panel_general.py` (y `1.0` en `importer.py`) cuando no existen datos

- **Severidad:** P1 (Incumplimiento de invariante de dominio `"Sin datos"`, nunca `0`)
- **Ubicación:**
  - [`src/api/services/panel_general.py`](../../src/api/services/panel_general.py) líneas 41–61, 86 y 113
  - [`frontend/aquality-web/src/features/overview/components/NetworkVariables.tsx`](../../frontend/aquality-web/src/features/overview/components/NetworkVariables.tsx) líneas 39–50 y 81–89
  - [`src/epanet/importer.py`](../../src/epanet/importer.py) líneas 224, 247, 256 y 258
- **Evidencia:**
  En [`src/api/services/panel_general.py`](../../src/api/services/panel_general.py) líneas 41–51:
  ```python
  balance_data = {
      "ianc_pct": 0.0,
      "perdidas_reales_pct": 0.0,
      "perdidas_aparentes_pct": 0.0,
      "consumo_autorizado_pct": 0.0,
      "cmn_l_con_dia": 0.0,
      "historial_7d": [],
      "recomendaciones": ["Sin datos suficientes en base de datos para generar recomendaciones."],
  }
  ianc_pct = 0.0
  ```
  En líneas 58–61 convierte `NULL` de columnas opcionales a `0.0` (`perd_reales = float(current_balance.perdidas_reales_pct or 0.0)`), y en línea 113 fija `demanda_actual_lps = 0.0` cuando no hay simulaciones.
  En el frontend (`NetworkVariables.tsx` líneas 39–50), `data.ianc_pct` se pinta directamente como **`IANC global: 0,00 %`** dentro de la banda normal regulatoria (`0` a `30 %` SSPD), incluso en una red recién importada que sí tiene simulación hidráulica (`data.sin_datos == False`) pero cero registros de facturación/balance hídrico.
  Adicionalmente, en [`src/epanet/importer.py`](../../src/epanet/importer.py) línea 224:
  ```python
  return NodoModelo(
      ...,
      calidad_entrada=float(getattr(nodo, "initial_quality", 1.0) or 1.0),
  )
  ```
  El operador `or 1.0` sobrescribe un valor real `0.0` del archivo `.inp` con `1.0`.
- **Impacto:**
  Viola directamente la regla innegociable de `AGENTS.md` (*"Never fabricate data—missing data is 'Sin datos', never `0` or mock values"*). En operación real —y más aún cuando el copiloto agéntico (`E3`) consuma servicios del panel— reportar `0,00 %` de pérdidas de agua (IANC) cuando falta facturación induce conclusiones operativas y regulatorias falsas.
- **¿Bloquea el inicio del Plan Maestro?:** **No**, pero debe sanearse antes de `E0i4` y `E3`.
- **Remediación recomendada:**
  1. En `panel_general.py`, devolver `None` para `ianc_pct`, `perdidas_*`, `consumo_autorizado_pct`, `cmn_l_con_dia` y `demanda_actual_lps` cuando no existan filas fuente o la columna sea `NULL` (igual que ya hacen `balance_hidrico.py` y `calidad_agua.py`).
  2. En `NetworkVariables.tsx` (y tipos de `useOverviewDashboard.ts`), aceptar `number | null` y mostrar `"Sin datos"` / `"—"` cuando el indicador sea `null` (tal como ya hace el bloque `Error del pronóstico` en las líneas 109–116 del mismo componente).
  3. En `importer.py:224`, evaluar explícitamente `is not None` en vez de `or 1.0` para no alterar `initial_quality == 0.0`.

---

#### `P1-05` — Exposición de mensajes internos de excepción (`str(e)`) en respuestas HTTP 500 de `simulaciones.py`

- **Severidad:** P1 (Seguridad / Cumplimiento RFC 9457)
- **Ubicación:** [`src/api/routers/simulaciones.py`](../../src/api/routers/simulaciones.py) líneas 51–55 y 68–72 (`api_listar_ultimas_simulaciones`, `api_obtener_resultados`).
- **Evidencia:**
  ```python
  except Exception as e:
      logger.error(f"Error extrayendo resultados analiticos: {str(e)}")
      raise HTTPException(
          status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error al obtener resultados: {str(e)}"
      ) from e
  ```
- **Impacto:**
  Al convertir una excepción inesperada (p. ej. `OperationalError` o `ProgrammingError` de `psycopg`) en `HTTPException(500, detail=...)`, entra por `manejar_http` en vez de `manejar_no_controlada` ([`src/api/core/problemas.py`](../../src/api/core/problemas.py) líneas 148–169), enviando la cadena cruda de la excepción interna al cliente HTTP.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:**
  Eliminar ambos bloques `try ... except Exception` en `src/api/routers/simulaciones.py` para que cualquier fallo inesperado sea registrado con traza completa por `manejar_no_controlada` y responda el mensaje genérico RFC 9457 sin detalles internos (o propagar `ErrorDeDominio` con código 404 cuando `sim_id` no exista).

---

#### `P1-06` — Consulta SQL inválida en `dashboard_gerencia.json` de Grafana y conexión global sin RLS

- **Severidad:** P1 (Bug funcional en observabilidad / Riesgo de aislamiento en Grafana)
- **Ubicación:**
  - [`grafana/provisioning/dashboards/general/dashboard_gerencia.json`](../../grafana/provisioning/dashboards/general/dashboard_gerencia.json) línea 301
  - [`docker-compose.prod.yml`](../../docker-compose.prod.yml) líneas 525–527
- **Evidencia:**
  En `dashboard_gerencia.json` línea 301:
  ```json
  "rawSql": "SELECT COUNT(DISTINCT nodo_id)\nFROM nodos\nWHERE activo = TRUE"
  ```
  La clave primaria de `nodos` es `(red_id, id)`; la columna `nodo_id` no existe en `nodos` (`ERROR: column "nodo_id" does not exist`). Además, Grafana se conecta con `${POSTGRES_USER:-aquality_app}` (dueño del esquema, sin `SET ROLE aquality_rls`), por lo que sus paneles ven todas las organizaciones.
- **Impacto:**
  El indicador de nodos activos falla siempre en Grafana, y en la fase `E0i2` (que exige adaptar las consultas de Grafana al esquema en inglés) arrastraría un SQL inválido.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:**
  Cambiar la consulta a `SELECT COUNT(*) FROM nodos WHERE activo = TRUE` (filtrando por red cuando aplique) y documentar en `docs/operacion/` que Grafana es una consola de operación de plataforma (restringida a `admin` de infraestructura detrás de BasicAuth en `caddy/admin/`).

---

### 4.3 P2 — Medios

---

#### `P2-01` — Condición de carrera (TOCTOU) en `telecontrol.aprobar()` y `telecontrol.rechazar()`

- **Ubicación:** [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 153–191.
- **Evidencia:** Ambas funciones ejecutan primero `SELECT id, estado ... FROM comandos_scada WHERE id = :id` sin `FOR UPDATE` y luego `UPDATE comandos_scada SET estado = ... WHERE id = :id` sin incluir el estado esperado en la cláusula `WHERE`.
- **Impacto:** Dos peticiones simultáneas (p. ej. aprobar y rechazar al mismo tiempo) pueden superar ambas la validación en Python, sobrescribir el estado final y dejar dos entradas contradictorias (`telecontrol_aprobado` y `telecontrol_rechazado`) en `bitacora_accesos`.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Añadir `FOR UPDATE` al `SELECT` inicial (o ejecutar `UPDATE comandos_scada SET ... WHERE id = :id AND estado = 'simulacion_exitosa' RETURNING ...`).

---

#### `P2-02` — `autenticacion.renovar()` no verifica que `organizaciones.activa` siga en `TRUE`

- **Ubicación:** [`src/api/services/autenticacion.py`](../../src/api/services/autenticacion.py) líneas 108–116.
- **Evidencia:** `SELECT id, username, email, rol_id, activo FROM usuarios WHERE id = :uid` no hace `JOIN organizaciones o ON o.id = u.organizacion_id`, a diferencia de `authenticate_user` (`security.py:268-272`) y `usuario_desde_token` (`security.py:407-419`).
- **Impacto:** Si se desactiva una organización completa (`organizaciones.activa = FALSE`), sus sesiones abiertas aún pueden rotar `refresh_token` en `/api/v1/auth/refresh` y mantener llaves vivas en Valkey/Redis (aunque `usuario_desde_token` bloquea luego el uso del `access_token`).
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Incluir `JOIN organizaciones o ON o.id = u.organizacion_id` en `renovar()` y revocar inmediatamente la sesión en Redis si `not row.organizacion_activa`.

---

#### `P2-03` — Creación repetida de clientes/pools Redis por tarea en `core/tareas.py` y Valkey sin autenticación

- **Ubicación:** [`src/core/tareas.py`](../../src/core/tareas.py) líneas 70–75 (`_redis`) y [`docker-compose.prod.yml`](../../docker-compose.prod.yml) líneas 168–176.
- **Evidencia:** `_redis()` llama a `redis.Redis.from_url(settings.redis_url, socket_timeout=5)` en cada invocación de `_contar_ejecucion()`, creando un `ConnectionPool` nuevo por tarea sin cerrarlo explícitamente. Por su parte, el servicio `redis` (Valkey) en `docker-compose.prod.yml` no configura `--requirepass`.
- **Impacto:** Acumulación innecesaria de sockets/pools hasta recolección de basura en los workers y menor defensa en profundidad local sobre el almacén donde residen las sesiones `aq:sesion:*`.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Reutilizar un cliente singleton por proceso en `core/tareas.py` (análogo a `api.core.sesiones.cliente_redis()`) y planificar contraseña/ACL de Valkey en el endurecimiento de despliegue (`E6`).

---

#### `P2-04` — `precalentar()` carga WNTR, SciPy, Pandas y Matplotlib también en `worker-general`

- **Ubicación:** [`src/core/celery_app.py`](../../src/core/celery_app.py) líneas 238–286 y [`docker-compose.prod.yml`](../../docker-compose.prod.yml) líneas 276–293.
- **Evidencia:** El signal `@worker_init.connect` ejecuta `precalentar()` en todo proceso worker salvo que `CELERY_PRECALENTAR != "1"`. En `docker-compose.prod.yml`, `worker-general` (`--queues=celery,general,alertas,reportes,balance`, `--concurrency=2`) no define `CELERY_PRECALENTAR=0`.
- **Impacto:** Incremento innecesario de huella de RAM y tiempo de arranque en un worker que no ejecuta simulaciones hidráulicas WNTR (relevante para entornos ajustados de memoria).
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Definir `CELERY_PRECALENTAR: "0"` en `worker-general` (y en `worker-ml`) dentro de `docker-compose.prod.yml`.

---

#### `P2-05` — Consultas SQL directas en 3 routers y 66 supresiones `@typescript-eslint/no-explicit-any` en frontend

- **Ubicación:**
  - Backend: [`src/api/routers/reportes.py`](../../src/api/routers/reportes.py) líneas 36, 66–72, 105–118; [`src/api/routers/campo.py`](../../src/api/routers/campo.py) líneas 139–151; [`src/api/routers/tareas.py`](../../src/api/routers/tareas.py) líneas 27–29.
  - Frontend: 66 ocurrencias de `no-explicit-any` en `frontend/aquality-web/src/` (destacando [`src/hooks/useSimulacion.ts`](../../frontend/aquality-web/src/hooks/useSimulacion.ts), [`src/hooks/useAnomalias.ts`](../../frontend/aquality-web/src/hooks/useAnomalias.ts), [`src/hooks/useNodosRed.ts`](../../frontend/aquality-web/src/hooks/useNodosRed.ts), [`src/hooks/useTelecontrol.ts`](../../frontend/aquality-web/src/hooks/useTelecontrol.ts), [`src/hooks/useForecast.ts`](../../frontend/aquality-web/src/hooks/useForecast.ts), [`src/store/mapStore.ts`](../../frontend/aquality-web/src/store/mapStore.ts) y [`src/store/scenarioStore.ts`](../../frontend/aquality-web/src/store/scenarioStore.ts)).
- **Impacto:**
  1. En backend rompe la regla de capas (`.agents/rules/aquality.md`: *"routers handles request/response validation only; business logic lives in services"*).
  2. En frontend, cuando `E0i4` renombre los campos JSON de la API al inglés, los mapeos tipados como `any` (`(data.resultados ?? []).map((x: any) => ...)`, `features.map((f: any) => ...)`) **no fallarán en `npm run build`**, desplazando errores de contrato a tiempo de ejecución.
- **¿Bloquea el inicio del Plan Maestro?:** **No**, pero eliminar los `any` en `hooks/` y `store/` antes de `E0i4` reduce sustancialmente el riesgo de regresión.
- **Remediación recomendada:** Extraer las consultas de `reportes.py`, `campo.py` y `tareas.py` a `src/api/services/` y definir interfaces DTO explícitas en los hooks de TanStack Query antes de renombrar el contrato HTTP en `E0i4`.

---

#### `P2-06` — Brechas puntuales de cobertura de pruebas en flujos sensibles

- **Ubicación:** [`tests/test_f13_organizaciones.py`](../../tests/test_f13_organizaciones.py), [`tests/test_f02_seguridad_acceso.py`](../../tests/test_f02_seguridad_acceso.py) y [`tests/test_f03_celery_robusto.py`](../../tests/test_f03_celery_robusto.py).
- **Evidencia:** Aunque el repositorio cuenta con 62 módulos de prueba muy completos, no existen casos automatizados para:
  1. Aislamiento entre organizaciones A y B en `/api/v1/auth/bloqueos` y `/api/v1/auth/bloqueos/desbloquear`.
  2. Rechazo de `websocket_scada` con `debe_cambiar_password=True`, rechazo de `red_id` ajeno a la organización y corte del *stream* al revocar la sesión en Redis.
  3. Sondeo `GET /api/v1/tareas/{task_id}` hasta `SUCCESS` para `POST /api/v1/red/confianza/recalcular` y `POST /api/v1/redes/{red_id}/simulate`.
  4. Conteo real de `alertas_activas > 0` en `telecontrol.datos_tiempo_real()`.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Incorporar estos 4 bloques de pruebas como criterio de cierre del saneamiento previo.

---

#### `P2-07` — Asimetría de registro de error en `TareaAbandonada` y doble escritura en fallos ordinarios de `TareaRastreada`

- **Ubicación:** [`src/core/tareas.py`](../../src/core/tareas.py) líneas 319–356.
- **Evidencia:**
  En fallos normales dentro de `super().__call__`, `_ejecutar_rastreada` llama a `_registrar(marcar_error, ...)` **antes** de que Celery escriba en el backend Redis (línea 342) —y luego Celery invoca además `on_failure` (línea 355), ejecutando `marcar_error` por segunda vez—. En cambio, cuando se supera `max_reentregas()`, `raise TareaAbandonada(mensaje)` (línea 325) ocurre fuera del `try`, dependiendo exclusivamente de `on_failure` (que corre **después** de que Celery actualiza el backend Redis, reabriendo la ventana de carrera documentada en las líneas 332–336).
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Llamar a `_registrar(marcar_error, task_id, f"TareaAbandonada: {mensaje}")` antes de lanzar `TareaAbandonada`, y evitar la segunda escritura redundante en `on_failure` cuando `_ejecutar_rastreada` ya persistió el fallo.

---

### 4.4 P3 — Bajos y mejoras de defensa en profundidad

---

#### `P3-01` — `RateLimiter` en memoria de `/health` no purga claves de IPs inactivas y `uvicorn` confía en `--forwarded-allow-ips *`

- **Ubicación:** [`src/api/core/rate_limit.py`](../../src/api/core/rate_limit.py) líneas 10–29 y [`Dockerfile.prod`](../../Dockerfile.prod) línea 116.
- **Evidencia:** `self.requests[client_ip]` conserva listas vacías indefinidamente en el `defaultdict(list)` cuando una IP deja de consultar `/health`. En `Dockerfile.prod`, `--forwarded-allow-ips *` es seguro únicamente mientras el puerto `8000` permanezca ligado a `127.0.0.1` detrás de Caddy.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Hacer `del self.requests[client_ip]` cuando la lista filtrada quede vacía (con tope defensivo de claves) y documentar/parametrizar `FORWARDED_ALLOW_IPS` para despliegues en nube (`E6`).

---

#### `P3-02` — Terminología `"Comando aprobado y ejecutado"` en respuesta de telecontrol frente a convención `"Orden registrada"`

- **Ubicación:** [`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py) línea 155 y [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 154–175.
- **Evidencia:** El endpoint `POST /api/v1/scada/control/comandos/{comando_id}/aprobar` responde `"mensaje": "Comando aprobado y ejecutado"`. Aunque el código no realiza ninguna escritura sobre equipos OT/SCADA, la regla de gobernanza en `.agents/rules/aquality.md` exige rotular las entradas de telecontrol como `"Orden registrada"`.
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Ajustar el texto humano `mensaje` a `"Orden aprobada y registrada"` (coordinando cualquier aserción textual en tests).

---

#### `P3-03` — Limpieza de listas vacías en `_ws_connections` y endurecimiento adicional de redirección `next` en `/login`

- **Ubicación:** [`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py) líneas 244–245 y [`frontend/aquality-web/src/app/(auth)/login/page.tsx`](../../frontend/aquality-web/src/app/(auth)/login/page.tsx) línea 93.
- **Evidencia:** `_ws_connections[red_id]` deja una lista vacía `[]` por cada `red_id` desconectado; en `login/page.tsx`, `next.startsWith("/") && !next.startsWith("//")` ya previene `//evil.com`, pero conviene rechazar también `/\` (`!next.startsWith("/\\")`).
- **¿Bloquea el inicio del Plan Maestro?:** **No**.
- **Remediación recomendada:** Hacer `pop(red_id, None)` si la lista queda vacía y añadir `!next.startsWith("/\\")` en `login/page.tsx`.

---

### 4.5 Tabla resumen de hallazgos

| ID | Severidad | Título resumido | Archivo principal | ¿Bloquea Plan Maestro? | Momento recomendado |
|---|---|---|---|---|---|
| `P0-01` | **P0** | Fallo instantáneo de los 8 jobs del `CI Pipeline` en `main` | `.github/workflows/ci.yml` / GitHub Actions | **Sí** | Antes / inicio de `E0p` |
| `P0-02` | **P0** | Fuga multi-tenant en `/api/v1/auth/bloqueos` y `/desbloquear` | `src/api/core/sesiones.py`, `routers/auth.py` | **Sí** | Saneamiento previo `S0` |
| `P1-01` | **P1** | Tabla inexistente `alertas_anomalia` fuerza `alertas_activas: 0` | `src/api/services/telecontrol.py` | No | Saneamiento previo `S0` |
| `P1-02` | **P1** | Tareas lanzadas sin `encolar()` quedan `PENDING` para siempre | `routers/simulaciones.py`, `routers/red.py` | No | Saneamiento previo `S0` |
| `P1-03` | **P1** | WebSocket SCADA sin `debe_cambiar_password`, revocación ni hilo sync | `routers/scada_control.py`, `telecontrol.py` | No | Saneamiento previo `S0` |
| `P1-04` | **P1** | Fabricación de `0.0` en `panel_general.py` (`IANC 0,00 %`) e `importer.py` | `services/panel_general.py`, `NetworkVariables.tsx` | No | Saneamiento previo `S0` |
| `P1-05` | **P1** | Fuga de `str(e)` en respuestas HTTP 500 de `simulaciones.py` | `src/api/routers/simulaciones.py` | No | Saneamiento previo `S0` |
| `P1-06` | **P1** | Columna inexistente `nodo_id` en `dashboard_gerencia.json` | `grafana/.../dashboard_gerencia.json` | No | Saneamiento previo `S0` / `E0i2` |
| `P2-01` | **P2** | Condición de carrera TOCTOU en `telecontrol.aprobar`/`rechazar` | `src/api/services/telecontrol.py` | No | Saneamiento previo `S0` |
| `P2-02` | **P2** | `autenticacion.renovar()` no comprueba `organizaciones.activa` | `src/api/services/autenticacion.py` | No | Saneamiento previo `S0` |
| `P2-03` | **P2** | Pool Redis por tarea en `core/tareas.py` y Valkey sin clave | `src/core/tareas.py`, `docker-compose.prod.yml` | No | `S0` (pool) / `E6` (ACL Valkey) |
| `P2-04` | **P2** | `precalentar()` carga WNTR innecesariamente en `worker-general` | `docker-compose.prod.yml`, `celery_app.py` | No | Saneamiento previo `S0` |
| `P2-05` | **P2** | SQL directo en 3 routers y 66 `no-explicit-any` en frontend | `routers/{reportes,campo,tareas}.py`, `hooks/*` | No | `E0i3` (routers) / pre-`E0i4` (TS) |
| `P2-06` | **P2** | Brechas de tests en bloqueos multi-org, WS SCADA y `encolar()` | `tests/test_f13_*`, `test_f02_*`, `test_f03_*` | No | Saneamiento previo `S0` |
| `P2-07` | **P2** | Asimetría pre/post backend en `TareaAbandonada` y doble `marcar_error` | `src/core/tareas.py` | No | Saneamiento previo `S0` |
| `P3-01` | **P3** | `RateLimiter` sin purga de IPs inactivas y `--forwarded-allow-ips *` | `src/api/core/rate_limit.py`, `Dockerfile.prod` | No | `S0` / `E6` |
| `P3-02` | **P3** | Mensaje `"ejecutado"` frente a convención `"Orden registrada"` | `src/api/routers/scada_control.py` | No | `S0` / `E0i4` |
| `P3-03` | **P3** | Claves vacías en `_ws_connections` y filtro `/\` en `login/page.tsx` | `scada_control.py`, `login/page.tsx` | No | `S0` |

---

## 5. Mapa de acoplamientos y riesgos para la transición al inglés (`E0i1`–`E0i4`)

La migración completa al inglés planificada en la PR `#20` (`E0i1` glosario/reglas → `E0i2` esquema `0020b_english_schema` → `E0i3` código interno Python/Celery → `E0i4` rutas/JSON API + Frontend + guardia anti-Spanglish) atraviesa **8 zonas de acoplamiento implícito** donde un renombre parcial no es detectado por `ruff` ni por `mypy`:

| # | Zona de alto acoplamiento | Ubicación exacta | Riesgo durante `E0i2`–`E0i4` | Mitigación obligatoria |
|---|---|---|---|---|
| **R-ING-01** | **Triggers RLS con argumentos textuales (`TG_ARGV`)** | [`alembic/versions/0016_organizaciones_rls.py`](../../alembic/versions/0016_organizaciones_rls.py) líneas 49–69, 129–151 y 315–327 | `aq_completar_organizacion()` recibe nombres de tablas y columnas como literales en `CREATE TRIGGER ... ('red_objetivo_id', 'redes', 'org')` y ejecuta `EXECUTE format('... FROM %I WHERE id = ($1).%I', ...)`. `ALTER TABLE RENAME` **no actualiza** `TG_ARGV` ni el cuerpo PL/pgSQL: todo `INSERT` sin `organizacion_id` explícito fallará en ejecución. | En `0020b_english_schema` (`E0i2`), reemplazar la función trigger y recrear explícitamente los 18 triggers con los nuevos nombres en inglés (y restaurar los 18 originales en `downgrade()`). |
| **R-ING-02** | **Funciones SQL de RLS, variables GUC y particionado mensual** | [`src/api/core/rls.py`](../../src/api/core/rls.py) líneas 149–153 (`app.organizacion_id`, `app.usuario_id`), `0016_organizaciones_rls.py` líneas 91–182 (`aq_redes_visibles`, `aq_otorgar_rls`), [`0005_particionado_mensual.py`](../../alembic/versions/0005_particionado_mensual.py) y [`src/api/services/particionado.py`](../../src/api/services/particionado.py) | Si cambian las variables GUC `app.organizacion_id` / `app.usuario_id` o los sufijos `_pdefecto` / `_pYYYY_MM` de las tablas particionadas (`resultados_simulacion`, `telemetria_raw`, `mediciones_campo`), cualquier desalineación entre funciones SQL y `rls.py` / `particionado.py` dejará la RLS cerrada (0 filas) o romperá el mantenimiento diario de particiones. | Definir los nombres GUC y de particiones en el glosario de `E0i1` y actualizarlos atómicamente en `E0i2` junto con una prueba `upgrade head` → `downgrade 0014` → `upgrade head`. |
| **R-ING-03** | **Contrato cuádruple de teselas Martin (PostGIS ↔ Martin ↔ API/Caddy ↔ MapLibre)** | `0017_cartografia_red.py` / `0018_teselas_todas_tuberias.py` (`mvt_red_nodos`, `mvt_red_tuberias`, capas `'mvt_nodos'`/`'mvt_tuberias'`, propiedades MVT y `query->>'todas'`), [`martin/config.yaml`](../../martin/config.yaml), [`Caddyfile`](../../Caddyfile) (`/api/v1/auth/teselas`), [`src/api/services/teselas.py`](../../src/api/services/teselas.py) y [`frontend/aquality-web/src/lib/maplibre/styles.ts`](../../frontend/aquality-web/src/lib/maplibre/styles.ts) (15 referencias a `source-layer`) | `E0i2` exige mantener el contrato HTTP/Frontend intacto mientras migra el esquema PostgreSQL. Si `0020b_english_schema` cambia en `E0i2` los alias de columnas devueltos dentro de `ST_AsMVT` (`diametro_mm`, `tipo_valvula`, `caudal_lps`, `elemento`) o el nombre de las funciones publicadas en Martin antes de `E0i4`, el mapa quedará en blanco en `E0i2` y `E0i3`. | En `E0i2`, actualizar las tablas base dentro de las funciones MVT conservando temporalmente con `AS` los nombres de atributos/capas consumidos por MapLibre, o coordinar el corte de propiedades MVT exactamente en `E0i4`. |
| **R-ING-04** | **Vistas materializadas BI y paneles de Grafana** | [`src/api/tasks/bi_refresh_tasks.py`](../../src/api/tasks/bi_refresh_tasks.py), [`src/api/tasks/bi_maintenance_tasks.py`](../../src/api/tasks/bi_maintenance_tasks.py) y 5 JSON en [`grafana/provisioning/dashboards/`](../../grafana/provisioning/dashboards/) | Las 6 vistas `mv_*` están escritas como literales tanto en las tareas Celery como en los archivos JSON de Grafana. | Renombrar en un mismo commit de `E0i2`: vistas `mv_*` en `0020b_english_schema`, listas de vistas en `bi_*_tasks.py` y `rawSql` de los 5 tableros de Grafana. |
| **R-ING-05** | **Consultas a catálogos (`information_schema.tables`, `to_regclass`) y comparador de esquemas** | [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py) líneas 129 y 213, [`src/api/services/escenarios.py`](../../src/api/services/escenarios.py) línea 152, [`src/scripts/respaldo.py`](../../src/scripts/respaldo.py), [`src/scripts/esquema_legado.py`](../../src/scripts/esquema_legado.py) y [`src/scripts/comparar_esquemas.py`](../../src/scripts/comparar_esquemas.py) | Las consultas a `information_schema.tables WHERE table_name = '...'` no fallan al renombrar la tabla: simplemente devuelven `FALSE` y hacen que endpoints como `telecontrol.listar` o `escenarios` devuelvan listas vacías en silencio. Además, `comparar_esquemas.py` compara contra `sql/legacy/` (en español). | Eliminar las comprobaciones `information_schema.tables` innecesarias en servicios (las tablas ya existen desde `0001`) y ajustar `comparar_esquemas.py` en `E0i2` para comparar hasta `0020` o validar la biyección de `0020b`. |
| **R-ING-06** | **Inmutabilidad de filas firmadas y triggers de auditoría/documentos** | `documentos_firmados`, `avales_reglas`, `auditoria_reglas` y claves de almacén `auditoria/firmados/...` ([`src/api/services/firma.py`](../../src/api/services/firma.py), [`src/api/services/documentos.py`](../../src/api/services/documentos.py)) | `documentos_firmados` posee triggers de inmutabilidad en BD y referencias `obj:org/<id>/auditoria/firmados/...` con bloqueo COMPLIANCE en S3/Azure. Si `0020b_english_schema` intenta hacer `UPDATE` de valores enum/rutas sobre filas firmadas sin considerar el trigger o cambia prefijos de claves históricas en `documentos.py`, romperá la lectura o validación SHA-256 de PDFs ya firmados. | Usar solo `ALTER TABLE ... RENAME` (operación de catálogo que no dispara triggers por fila) y mantener en `documentos.py` compatibilidad de lectura para prefijos de objetos existentes (`auditoria/`, `reportes/`, `calibrados/`, `legado/modelos/`). |
| **R-ING-07** | **Nombres de tareas y colas Celery entre código, tests y Docker Compose** | [`src/core/celery_app.py`](../../src/core/celery_app.py) (`LIMITES`, `TASK_ROUTES`, `beat_schedule`), [`docker-compose.prod.yml`](../../docker-compose.prod.yml) (`--queues=...` en 4 workers), [`docker-compose.yml`](../../docker-compose.yml), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) línea 129 y [`tests/test_f10a_orden_estandar.py`](../../tests/test_f10a_orden_estandar.py) líneas 113–123 | Hoy coexisten prefijos históricos (`tasks.simulation_tasks.*`, `observability.check_system_health`) con `api.tasks.*`, protegidos explícitamente por `test_nombres_de_tareas_de_simulacion_conservados`. Si en `E0i3` se cambia una cola en `celery_app.py` y se omite en `--queues=` de `ci.yml` o `docker-compose*.yml`, las tareas quedarán encoladas sin consumidor. | Actualizar de forma atómica en `E0i3`: `celery_app.py`, decoradores `name=`, `docker-compose.yml`, `docker-compose.prod.yml`, `.github/workflows/ci.yml` y `test_f10a_orden_estandar.py`. |
| **R-ING-08** | **Alias obsoletos `municipio` y 66 `any` en TypeScript** | [`src/api/core/compat.py`](../../src/api/core/compat.py), `target_municipio_id` en [`src/api/routers/auditoria.py`](../../src/api/routers/auditoria.py) líneas 57 y 94 y [`src/api/services/auditoria/servicio.py`](../../src/api/services/auditoria/servicio.py) línea 203; 66 `no-explicit-any` en `frontend/aquality-web/src/` | Mantener `compat.py` o `target_municipio_id` tras `E0i4` chocará con la guardia automática anti-Spanglish; mantener `any` en hooks ocultará campos JSON renombrados. | Decidir en `E0i1` (ADR 0018) el retiro definitivo de los alias `municipio` de F13 al cerrar `E0i4` y tipar los DTOs de los hooks de `frontend/aquality-web` antes de cambiar las respuestas JSON. |

---

## 6. Plan de acción propuesto (Saneamiento previo a `E0p` / `E0i1`)

Se propone ejecutar una **intervención corta y quirúrgica de saneamiento (`S0`)** antes de arrancar `E0i1` (integrable junto con la verificación en nube de `E0p`), **sin crear migraciones Alembic nuevas** para no alterar la numeración prevista de `0020b_english_schema` en la PR `#20` y **sin tocar `epanet/modelos/*/red_activa.inp`**.

```mermaid
flowchart LR
    A["Lote S0.1: Restablecer CI en GitHub Actions (P0-01)"] --> B["Lote S0.2: Seguridad Multi-Tenant, Auth y WS SCADA (P0-02, P1-03, P1-05, P2-02)"]
    B --> C["Lote S0.3: Rigor de Datos, Telecontrol y Celery (P1-01, P1-02, P1-04, P2-01, P2-03, P2-07)"]
    C --> D["Lote S0.4: Operación, Grafana y Suite de Regresión (P1-06, P2-04, P2-06, P3-01..03)"]
    D --> E["Fase E0p: Línea base post-M2 en frío en la nube"]
    E --> F["Fases E0i1–E0i4: Transición completa al inglés"]
```

---

### Lote `S0.1` — Restablecimiento del `CI Pipeline` en GitHub Actions (Cierra `P0-01`)

- **Objetivo:** Recuperar la ejecución real de los 8 *jobs* de [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) en la nube.
- **Acciones:**
  1. Inspeccionar en la interfaz web de GitHub (`Actions` → run `#49059843791` y `Settings` → `Billing` / `Actions`) la causa por la que GitHub rechaza la asignación de runners en 2 segundos (`steps: []`).
  2. Habilitar o regularizar la cuota de minutos/runners y disparar una ejecución de validación sobre `main` (o sobre la rama de saneamiento).
- **Criterio de aceptación:** Los *jobs* de `CI Pipeline` inician sus contenedores (`postgis:18-3.6`, `valkey:9.0.8`, `redis:7.4.12`, `seaweedfs`, `azurite`) y ejecutan todos sus pasos hasta completar.

---

### Lote `S0.2` — Cierre de brechas de aislamiento multi-tenant, WebSocket SCADA y errores HTTP 500 (Cierra `P0-02`, `P1-03`, `P1-05`, `P2-02`, `P3-03`)

- **Archivos a intervenir:**
  - [`src/api/routers/auth.py`](../../src/api/routers/auth.py)
  - [`src/api/services/autenticacion.py`](../../src/api/services/autenticacion.py)
  - [`src/api/core/sesiones.py`](../../src/api/core/sesiones.py)
  - [`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py)
  - [`src/api/routers/simulaciones.py`](../../src/api/routers/simulaciones.py)
  - [`frontend/aquality-web/src/app/(auth)/login/page.tsx`](../../frontend/aquality-web/src/app/(auth)/login/page.tsx)
- **Cambios técnicos concretos:**
  1. **Aislamiento de `/api/v1/auth/bloqueos` (`P0-02`):**
     - Inyectar `db: Session = Depends(get_db)` en `listar_bloqueos` y `desbloquear_login`.
     - En `autenticacion.bloqueos(db)`, consultar los `username` y `email` visibles en `usuarios` (ya filtrados automáticamente por RLS a la organización del `admin`) y filtrar los contadores de `tipo == "usuario"`. Mostrar contadores `tipo == "ip"` únicamente si `SELECT aq_org_unica() IS NOT NULL`.
     - En `autenticacion.desbloquear(db, ...)`, validar bajo RLS que el usuario objetivo pertenezca a la organización del `admin` (o que `aq_org_unica() IS NOT NULL` cuando `tipo == "ip"`), respondiendo `404` en caso contrario para no permitir enumeración entre organizaciones.
  2. **Validación de organización activa en refresh (`P2-02`):**
     - Añadir `JOIN organizaciones o ON o.id = u.organizacion_id` en `autenticacion.renovar()` y revocar la sesión si `not row.organizacion_activa`.
  3. **Endurecimiento de `websocket_scada` (`P1-03`, `P3-03`):**
     - Rechazar *handshake* con `403` si `usuario.get("debe_cambiar_password")` es `True`.
     - Verificar en una sesión corta bajo el contexto RLS del usuario que `SELECT 1 FROM redes WHERE id = :r` exista; si no existe, rechazar el *handshake* con `404` antes de `websocket.accept()`.
     - Dentro del bucle de 5 s, ejecutar la consulta síncrona en hilo trabajador (`await asyncio.to_thread(...)`) abriendo y cerrando una sesión corta por iteración (sin retener `Depends(get_db)` durante horas) y verificando `sesiones.usuario_de_sesion(usuario["sid"]) == usuario["id"]` en cada ciclo; si la sesión fue revocada, cerrar con `await websocket.close(code=1008)`.
     - Limpiar la clave de `_ws_connections` cuando quede sin clientes.
  4. **Eliminación de fugas `str(e)` (`P1-05`, `P1-03`):**
     - Retirar los `try/except Exception` de `src/api/routers/simulaciones.py` líneas 48–55 y 66–72, y reemplazar `"error": str(e)` en `telecontrol.datos_tiempo_real` por un mensaje constante en español.
  5. **Defensa adicional en redirección post-login (`P3-03`):**
     - Añadir `!next.startsWith("/\\")` en `login/page.tsx:93`.

---

### Lote `S0.3` — Rigor de datos (`"Sin datos"`), telecontrol y trazabilidad Celery (Cierra `P1-01`, `P1-02`, `P1-04`, `P2-01`, `P2-03`, `P2-07`, `P3-02`)

- **Archivos a intervenir:**
  - [`src/api/services/telecontrol.py`](../../src/api/services/telecontrol.py)
  - [`src/api/routers/scada_control.py`](../../src/api/routers/scada_control.py)
  - [`src/api/routers/simulaciones.py`](../../src/api/routers/simulaciones.py)
  - [`src/api/routers/red.py`](../../src/api/routers/red.py)
  - [`src/core/tareas.py`](../../src/core/tareas.py)
  - [`src/api/services/panel_general.py`](../../src/api/services/panel_general.py)
  - [`src/epanet/importer.py`](../../src/epanet/importer.py)
  - [`frontend/aquality-web/src/hooks/useOverviewDashboard.ts`](../../frontend/aquality-web/src/hooks/useOverviewDashboard.ts)
  - [`frontend/aquality-web/src/features/overview/components/NetworkVariables.tsx`](../../frontend/aquality-web/src/features/overview/components/NetworkVariables.tsx)
- **Cambios técnicos concretos:**
  1. **Conteo real de alertas en telecontrol y bloqueo pesimista (`P1-01`, `P2-01`, `P3-02`):**
     - Sustituir en `telecontrol.datos_tiempo_real()` la consulta a `alertas_anomalia` por `SELECT COUNT(*) FROM alertas WHERE red_id = :mun AND activa = TRUE AND atendida_en IS NULL`, y eliminar la consulta innecesaria a `information_schema.tables` en `telecontrol.listar()`.
     - Añadir `FOR UPDATE` en las lecturas previas de `telecontrol.aprobar()` y `telecontrol.rechazar()`.
     - Ajustar el mensaje humano en `scada_control.py:155` a `"Orden aprobada y registrada"`.
  2. **Registro uniforme en `tareas_async` y cliente Redis singleton (`P1-02`, `P2-03`, `P2-07`):**
     - Cambiar `simular_red_interactiva.apply_async` en `routers/simulaciones.py:35`, `celery_app.send_task` en `routers/red.py:81` y `telecontrol.solicitar` en `services/telecontrol.py:99` para que usen `core.tareas.encolar(...)`.
     - Reutilizar un cliente Redis singleton en `core/tareas.py:_redis()`.
     - Persistir `_registrar(marcar_error, task_id, ...)` inmediatamente antes de `raise TareaAbandonada(mensaje)` en `TareaRastreada._ejecutar_rastreada` y evitar doble escritura en `on_failure`.
  3. **Eliminación de datos `0.0` fabricados en el centro de operaciones (`P1-04`):**
     - En `panel_general.py`, devolver `None` cuando no haya filas en `balance_hidrico` o cuando las columnas opcionales (`perdidas_reales_pct`, `perdidas_aparentes_pct`, `consumo_autorizado_pct`, `cmn_l_con_dia`) sean `NULL`, así como `None` en `demanda_actual_lps` cuando `demanda_rows` esté vacío.
     - En `useOverviewDashboard.ts` y `NetworkVariables.tsx` (conservando fin de línea del archivo), admitir `number | null` y renderizar `"Sin datos"` cuando `ianc_pct` o `demanda_actual_lps` sean `null`.
     - En `src/epanet/importer.py:224`, preservar `0.0` cuando `initial_quality` esté definido como `0.0` (`float(q) if (q := getattr(nodo, "initial_quality", None)) is not None else 1.0`).

---

### Lote `S0.4` — Grafana, eficiencia de workers y pruebas de regresión (Cierra `P1-06`, `P2-04`, `P2-06`, `P3-01`)

- **Archivos a intervenir:**
  - [`grafana/provisioning/dashboards/general/dashboard_gerencia.json`](../../grafana/provisioning/dashboards/general/dashboard_gerencia.json)
  - [`docker-compose.prod.yml`](../../docker-compose.prod.yml)
  - [`src/api/core/rate_limit.py`](../../src/api/core/rate_limit.py)
  - [`tests/test_f13_organizaciones.py`](../../tests/test_f13_organizaciones.py)
  - [`tests/test_f02_seguridad_acceso.py`](../../tests/test_f02_seguridad_acceso.py)
  - [`tests/test_f03_celery_robusto.py`](../../tests/test_f03_celery_robusto.py)
- **Cambios técnicos concretos:**
  1. Corregir `SELECT COUNT(DISTINCT nodo_id) FROM nodos` → `SELECT COUNT(*) FROM nodos WHERE activo = TRUE` en `dashboard_gerencia.json:301`.
  2. Añadir `CELERY_PRECALENTAR: "0"` en `worker-general` y `worker-ml` dentro de `docker-compose.prod.yml`.
  3. Purgar claves sin marcas vigentes en `RateLimiter.check()` (`src/api/core/rate_limit.py`).
  4. Agregar pruebas automatizadas para:
     - Aislamiento `Org A ↔ Org B` en `GET /api/v1/auth/bloqueos` y `POST /api/v1/auth/bloqueos/desbloquear`.
     - Rechazo del WebSocket SCADA con `debe_cambiar_password=True`, con `red_id` de otra organización y desconexión al revocar sesión.
     - Seguimiento en `/api/v1/tareas/{task_id}` de `POST /api/v1/red/confianza/recalcular` y `POST /api/v1/redes/{red_id}/simulate`.
     - Conteo real de `alertas_activas` en `telecontrol.datos_tiempo_real()` y ausencia de `0.0` fabricado en `panel_general` sin balance hídrico.
- **Compuerta de verificación completa del saneamiento `S0`:**
  ```bash
  ruff check . && ruff format --check . && mypy
  APP_ENV=test PYTHONPATH=src:. pytest tests/
  cd frontend/aquality-web && npm run lint && npm run build && npm run test
  sha256sum epanet/modelos/*/red_activa.inp
  ```

Una vez fusionada la PR de saneamiento `S0` con el `CI Pipeline` en verde, el repositorio queda en condición **`GO` pleno** para ejecutar `E0p` y abordar sin deuda oculta la transición integral al inglés (`E0i1`–`E0i4`).

---

## 7. Cierre y correcciones posteriores (2026-12-22)

La fase `S0` del [plan maestro](../proximos-pasos/PLAN_MAESTRO.md) reprodujo los hallazgos contra PostgreSQL 18, Valkey y *workers* reales, los corrigió y dejó una prueba por cada uno (`tests/test_s0_saneamiento.py` y Vitest). La fase asignada a cada punto abierto está en `§2.4` del plan.

| Hallazgo | Estado | Nota |
|---|---|---|
| `P0-01` | **Abierto** | Depende del pago o límite de gasto de GitHub, no del código |
| `P0-02`, `P1-01`, `P1-02`, `P1-03`, `P1-05` | Cerrado | |
| `P1-04` | Cerrado en el panel y en la calidad inicial | El importador también asume diámetro, longitud y rugosidad ausentes: `E0p` |
| `P1-06` | Parcial | Consulta corregida; el usuario de base de datos de Grafana cambia en `E0c` |
| `P2-01`, `P2-02`, `P2-04`, `P2-06`, `P2-07`, `P3-03` | Cerrado | |
| `P2-03`, `P3-01` | Parcial | Contraseña de Valkey y proxy de confianza: `E0b`, antes del piloto y no en `E6` |
| `P3-02` | Parcial | Mensaje de la API corregido; el estado guardado y la interfaz cambian en `E0a` |
| `P2-05` | Abierto | `E0i3` y `E0i4` |
| `R-ING-01`–`08` | Abierto | Son riesgos del renombre: `E0i1`–`E0i4` |

**Correcciones a este documento:**

1. **`P0-01`:** no todas las corridas citadas fallaron completas. La `49015862569` (`f9e802d`, cierre de M2) tuvo 7 trabajos en verde; el que no arrancó fue `CI Summary`. El bloqueo total empezó después.
2. **`R-ING-04`:** ninguna migración crea las seis vistas `mv_*`. No hay nada que renombrar en `E0i2`, y los tableros `bi/` de Grafana no muestran datos hasta `E0c`.
3. **Pruebas (`§2`):** la auditoría no pudo correr `pytest`. Al correrlo aparecieron **2 pruebas rotas en `main`** desde `bc168d5` (`test_licencia_propietaria_en_espanol` y `test_c4_adr_producto_y_readme`), corregidas en `S0`.
4. **Defectos que no detectó**, corregidos en `S0`: una orden de telecontrol ya decidida volvía a quedar por aprobar si su simulación terminaba después, y el borrado de un plan de visita podía interbloquearse con su simulación.
