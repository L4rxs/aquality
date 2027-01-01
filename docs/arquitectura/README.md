# Arquitectura de Aquality (modelo C4)

Tres niveles del modelo C4: contexto, contenedores y componentes del backend. Los
diagramas usan Mermaid (GitHub los dibuja). Las decisiones que explican esta forma
están en `docs/adr/`.

## 1. Contexto

```mermaid
flowchart LR
    ing["Ingeniero / operador de oficina<br/>(admin, ingeniero)"]
    ger["Gerencia"]
    cua["Cuadrilla de campo<br/>(operador)"]
    aq(["Aquality<br/>gemelo digital hidráulico"])
    modelos[("Modelos EPANET .inp<br/>del operador")]
    fact[("Facturación (CSV)")]
    scada["SCADA / sensores<br/>(F18, condicional)"]
    carto["Mapa base CARTO"]

    ing -- "prepara visitas, cierres,<br/>calibra, audita" --> aq
    ger -- "indicadores y reportes" --> aq
    cua -- "plan en el celular (enlace),<br/>lecturas en /field" --> aq
    modelos -- "carga de redes" --> aq
    fact -- "calibración" --> aq
    scada -. "telemetría real" .-> aq
    aq -- "teselas del mapa base" --> carto
```

## 2. Contenedores (`docker-compose.prod.yml`)

```mermaid
flowchart TB
    nav["Navegador"]
    subgraph servidor["Servidor del operador o nube (mismo compose)"]
        caddy["Caddy 2.11<br/>TLS, /api y /tiles → API,<br/>/ → frontend"]
        front["frontend-hub<br/>Next.js 16 standalone<br/>/config.json en ejecución"]
        api["api<br/>FastAPI (uvicorn, 2 procesos)<br/>y teselas MVT (ADR 0019)"]
        init["init<br/>Alembic upgrade head,<br/>admin inicial, redes"]
        wg["worker-general"]
        ws["worker-sim /<br/>worker-sim-interactivo"]
        wa["worker-auditoria"]
        wml["worker-ml<br/>(perfil ml)"]
        wag["worker-agents<br/>(perfil assistant)"]
        beat["beat<br/>(Celery Beat)"]
        pg[("PostgreSQL 18 + PostGIS 3.6")]
        redis[("Valkey 9 (o Redis 7.4)<br/>broker, sesiones,<br/>límite de login")]
        vols[("Volúmenes: epanet_modelos,<br/>calibrados, auditoría, reportes")]
        graf["Grafana (opcional)"]
        kuma["Uptime Kuma"]
    end
    nav --> caddy
    caddy --> front
    caddy --> api
    api --> pg
    api --> redis
    api --> vols
    init --> pg
    beat --> redis
    wg & ws & wa & wml & wag --> redis
    wg & ws & wa & wml & wag --> pg
    ws & wa --> vols
    wag -->|"/mcp/ (red interna)"| api
    graf --> pg
```

- La imagen `api` (< 1 GB, sin PyTorch) corre la API, el `init` y los workers de
  simulación, auditoría y generales; `worker-ml` es opcional. `worker-agents` (asistente, E3a) también, y no corre simulaciones.
- Ningún puerto queda abierto fuera de `127.0.0.1` salvo Caddy (80/443).
- Respaldo y restauración (`scripts/respaldo.sh`, `restore.sh`) corren desde el host:
  base, volúmenes y manifiesto con SHA-256, cifrados con age (`docs/operacion/`).

## 3. Componentes del backend (`src/`)

```mermaid
flowchart LR
    subgraph api_pkg["src/api"]
        routers["routers/<br/>reciben, validan, responden"]
        services["services/<br/>lógica de negocio"]
        tasks["tasks/<br/>tareas Celery"]
        core["core/<br/>BD, seguridad, sesiones,<br/>bitácora, errores RFC 9457"]
        schemas["schemas/"]
    end
    corep["src/core<br/>Celery (rutas, límites),<br/>TrackedTask, configuración"]
    epanet["src/epanet<br/>importador y simulador WNTR"]
    scripts["src/scripts<br/>init, migraciones, respaldo,<br/>comparación de esquemas"]
    alembic["alembic/<br/>revisiones del esquema"]

    routers --> services
    routers --> core
    routers -- "enqueue()" --> corep
    tasks --> services
    tasks --> epanet
    services --> core
    corep --> tasks
    scripts --> alembic
    scripts --> epanet
```

Servicios principales (nombres en inglés desde E0i3): `regulatory` (único lector de
`audit_rules`), `shutdown`, `confidence`, `field_measurements`, `visits`, `visit_workflow` y
`visit_pdf`, `pressure_status`, `ai_telemetry`, `audit/` (ingesta, motor, dictamen,
proyectos), `networks`, `simulations`, `reports`, `async_tasks` y, desde el cierre de F10a,
`scenarios`, `calibration`, `remote_control`, `hydraulic_network`, `authentication`,
`alerts` y `overview`.

Reglas de capas (plan maestro §1.5): los routers no tienen lógica de negocio; el acceso
a datos es SQLAlchemy Core con `text()` y parámetros; todo endpoint no público declara
`require_role`. Ningún router pasa de unas 300 líneas ni ejecuta SQL; los servicios no
importan FastAPI y lanzan `DomainError`, que la API responde en RFC 9457
([ADR 0009](../adr/0009-routers-delgados-y-servicios.md)).

La API está en inglés desde E0i4 ([ADR 0018](../adr/0018-codigo-y-esquema-en-ingles.md)). El
nombre nuevo de cada ruta, parámetro, clave y capa está en
[`CORRESPONDENCIA_API_E0i4.md`](CORRESPONDENCIA_API_E0i4.md). El JSON que ya estaba guardado en
la base conserva sus claves en español y se traduce al responder, solo en
`src/api/core/stored_json.py`.

## 4. Frontend (`frontend/aquality-web`)

Next.js 16 + React 19, TanStack Query (datos del servidor) y Zustand (estado de la
interfaz), MapLibre GL con teselas vectoriales de la API, ECharts. La lógica de datos vive en
`src/hooks/`; las esperas de tareas largas usan `src/lib/tasks/wait.ts` (reintento
solo de errores transitorios, plazo y "Reintentar"). Tests unitarios con Vitest y E2E
con Playwright.
