# 01 · Base actual del código de Aquality

| Campo | Valor |
|---|---|
| ID del documento | `G-BAS` (01-BASE-ACTUAL) |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` (rama `docs/roadmap-aquality`; su HEAD `32967c4` solo añade `docs/horizonte/AQUALITY_ROADMAP.md`, así que el código es idéntico a `f9e802d`; comprobado con `git diff --stat f9e802d HEAD`) |
| Estado | borrador para revisión |

**Para qué sirve.** Describe cómo está hecho hoy el código, para que quien programe las etapas E0 a E6 copie sus patrones y no invente otros. No propone diseño nuevo. Cuando el código y una skill genérica de `.agents/skills` no coinciden, manda el código (ver G-BAS-14).

**Cómo leer las citas.** `[AQUALITY] ruta:línea` es una línea del repositorio en `f9e802d`, comprobada con `grep`/`sed`. `[EJECUTADO](evidencia/base/…)` es una salida guardada. Las rutas son relativas a la raíz del repositorio (una copia local del repositorio).

**Roadmap que cubre:** describe el estado que el roadmap llama `R-EST-02`, `R-EST-03` y `R-EST-05`, y da la base de código de `R-ETA-00` (E0) y `R-ARQ-02` (componentes HER/MCP/ORQ).

---

## G-BAS-01 · Estructura de carpetas

| Carpeta | Contenido | Fuente |
|---|---|---|
| `src/api/main.py` | Aplicación FastAPI: problemas RFC 9457, CORS, alias obsoletos, `include_router` | [AQUALITY] src/api/main.py:82, :109, :113-134 |
| `src/api/core/` | Infraestructura transversal: `database.py`, `conexion.py`, `rls.py`, `security.py`, `sesiones.py`, `errores.py`, `problemas.py`, `bitacora.py`, `compat.py`, `copia.py` | `ls src/api/core` |
| `src/api/routers/` | Un archivo por dominio (23): `alertas, auditoria, auth, balance, calibration, calidad, campo, firmas, ia, kpis, overview, perfil_profesional, red, redes, reportes, scada_control, scenarios, simulaciones, tareas, telemetria, usuarios, visitas` | `ls src/api/routers` |
| `src/api/schemas/` | Pydantic por dominio: `alertas, auditoria, autenticacion, calibracion, escenarios, red, redes, simulacion, telecontrol, visitas` | `ls src/api/schemas` |
| `src/api/services/` | Lógica de dominio. Subpaquetes `almacen/`, `auditoria/`, `ingesta/`; módulos sueltos como `firma.py`, `aval_reglas.py`, `escenarios.py`, `cierre.py`, `telecontrol.py`, `modelos.py`, **`telemetria_ingesta.py` (ya existe, ver Hallazgos H-15)** | `ls src/api/services` |
| `src/api/tasks/` | Tareas Celery (`*_tasks.py`, `scenarios.py`, `calibration.py`) y `progreso.py` | `ls src/api/tasks` |
| `src/core/` | `config.py` (Settings), `celery_app.py` (colas, límites, beat), `tareas.py` (TareaRastreada) | `ls src/core` |
| `src/scripts/` | `migraciones.py`, `inicializar_plataforma.py`, comparación de esquemas, etc. | [AQUALITY] src/scripts/migraciones.py:148 |
| `src/epanet/` | Código de simulación EPANET/WNTR | `ls src` |
| `alembic/` | `env.py`, `script.py.mako`, `versions/0001…0020`, `sql/0001_esquema_base.sql` | [EJECUTADO](evidencia/base/01_alembic_upgrade_head.out.txt) |
| `sql/`, `sql/legacy/` | SQL histórico **congelado**; no se toca | PLAN_MAESTRO §1.1 |
| `tests/` | pytest (`test_fNN_*.py`), `conftest.py`, `corpus/` | [AQUALITY] tests/conftest.py:33 |
| `frontend/aquality-web/` | Next.js 16 (App Router), Vitest, Playwright `e2e/` | G-BAS-10 |
| `frontend/aquality-landing/` | Plantilla Vite + React de la página pública | `package.json` del directorio |
| `epanet/{modelos,ejemplos,calibrados}` | Modelos `.inp`; `epanet/modelos/*/red_activa.inp` vigilado por pruebas y Makefile | [AQUALITY] Makefile:21-23 |
| `martin/`, `grafana/`, `caddy/admin/` | Configuración de teselas, paneles y fragmentos de Caddy (`*.example`) | `ls` |
| `docs/` | `adr/`, `arquitectura/`, `operacion/`, `proximos-pasos/PLAN_MAESTRO.md`, `horizonte/`, `normativa/`, etc. | `ls docs` |
| `.agents/skills`, `.agents/rules` | Skills y reglas para agentes de programación | G-BAS-14 |

Los paquetes nuevos del contrato del brief **no existen todavía** (`src/api/services/herramientas/`, `src/api/mcp/`, `src/api/services/asistente/`, `src/api/tasks/asistente.py`, `src/api/services/analitica/`): comprobado con `ls`. `src/api/services/telemetria_ingesta.py` **sí existe** (H-15).

---

## G-BAS-02 · Patrón de routers y servicios (ADR 0009) con un ejemplo completo

### G-BAS-02.1 · Reglas del patrón

- El router es **delgado y síncrono** (`def`, no `async def`): valida con Pydantic, pide `db` y usuario por `Depends`, llama a una función del servicio y devuelve su `dict`. FastAPI lo ejecuta en su pool de hilos.
- El servicio recibe `db: Session` como primer argumento, hace el SQL con `text()` y lanza `ErrorDeDominio(status, detalle)` cuando se incumple una regla de negocio. No importa nada de FastAPI.
- `ErrorDeDominio` se convierte en `application/problem+json` (RFC 9457) gracias a `registrar_problemas(app)` [AQUALITY] src/api/main.py:82.
- Todo endpoint no público lleva `Depends(require_role([...]))` (PLAN_MAESTRO §1.1; prueba en [AQUALITY] tests/test_f02_seguridad_acceso.py:34-48).
- La dependencia de sesión es `get_db`, que se reexporta en [AQUALITY] src/api/deps.py:9.

`ErrorDeDominio` [AQUALITY] src/api/core/errores.py:17-32:

```python
class ErrorDeDominio(Exception):
    """Regla de negocio incumplida, con su código HTTP y su mensaje para la persona."""

    def __init__(
        self,
        status: int,
        detalle: str,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
```

Forma de la respuesta: `type` (`about:blank`), `title`, `status`, `detail`, `instance` y las extensiones de `**extra`, con media type `application/problem+json` [AQUALITY] src/api/core/problemas.py:93-113. Manejadores en :148-168 y registro en :171-176.

### G-BAS-02.2 · Ejemplo de punta a punta: análisis de cierre (endpoint asíncrono)

**1. Esquema** [AQUALITY] src/api/schemas/escenarios.py:77-81: `CierreRequest(BaseModel)` con `red_id: int = Field(..., ge=1)` y `tuberia_id: str = Field(..., min_length=1, max_length=50)`.

**2. Router** [AQUALITY] src/api/routers/scenarios.py:42 (`router = APIRouter(prefix="/escenarios", tags=["Escenarios"])`) y :161-181:

```python
@router.post(
    "/cierre",
    status_code=202,
    summary="Analizar el cierre de una tubería (asíncrono)",
    response_description="Tarea encolada en simulacion_interactiva; sondear GET /tareas/{task_id}",
    response_model=None,
)
def analizar_cierre(
    data: CierreRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(require_role(["admin", "ingeniero", "operador"])),
) -> dict[str, Any]:
    ...
    return svc.encolar_cierre(db, data.red_id, data.tuberia_id, current_user)
```

**3. Registro del router** [AQUALITY] src/api/main.py:122: `app.include_router(scenarios_router, prefix="/api/v1")`. Algunos routers traen ya el prefijo completo, por ejemplo `APIRouter(prefix="/api/v1/telemetria", ...)` [AQUALITY] src/api/routers/telemetria.py:45, y `tareas` se monta con `prefix="/api/v1/tareas"` [AQUALITY] src/api/main.py:127. Lo nuevo debe seguir la forma mayoritaria: prefijo de dominio en el router y `/api/v1` en `include_router`.

**4. Servicio** [AQUALITY] src/api/services/escenarios.py:362-396 (fragmento):

```python
def encolar_cierre(db: Session, red_id: int, tuberia_id: str, usuario: dict[str, Any]) -> dict[str, Any]:
    """Valida la tubería y encola el análisis de cierre en ``simulacion_interactiva``."""
    red = db.execute(text("SELECT id, codigo FROM redes WHERE id = :id"), {"id": red_id}).first()
    if not red:
        raise ErrorDeDominio(404, f"La red {red_id} no existe")
    ...
    from core.tareas import encolar

    try:
        task_id = encolar(
            db,
            "api.tasks.scenarios.analizar_cierre",
            tipo="cierre",
            referencia_id=red_id,
            red_id=red_id,
            kwargs={"red_id": red_id, "tuberia_id": tuberia_id, "usuario_id": usuario.get("id")},
        )
    except Exception as exc:
        logger.error("No se pudo encolar el análisis de cierre: %s", exc)
        raise ErrorDeDominio(503, "No se pudo encolar el análisis (cola no disponible)") from exc
    ...
    return {"task_id": task_id, "estado": "encolado", "red_id": red_id, "tuberia_id": tuberia_id}
```

La consulta a `redes` corre bajo RLS: si la red es de otra organización, no aparece y el servicio responde 404, no 403.

**5. Tarea** [AQUALITY] src/api/tasks/scenarios.py:424-440:

```python
@shared_task(name="api.tasks.scenarios.analizar_cierre", bind=True)
def analizar_cierre(self: Any, red_id: int, tuberia_id: str, usuario_id: int | None = None) -> dict[str, Any]:
    ...
    from api.services.cierre import analizar_cierre as _analizar
    from api.tasks.progreso import informar

    t0 = time.monotonic()
    with sesion_de_tarea() as db:
```

- El nombre de la tarea es explícito (`name=`). La cola **no** se fija en el decorador: sale de `TASK_ROUTES` (G-BAS-05).
- El progreso se publica con `informar(self, pct, etapa, mensaje)`, que hace `update_state(state="IN_PROGRESS", meta={progress, etapa, mensaje})` [AQUALITY] src/api/tasks/progreso.py:23-33.
- Un fallo de dominio se devuelve como `{"estado": "error", "mensaje": ...}`.
- Para serializar el acceso al `.inp` usa `pg_advisory_xact_lock(hashtext('inp_lock_' || :mun))`.

**6. Sondeo** `GET /api/v1/tareas/{task_id}` [AQUALITY] src/api/routers/tareas.py:17-110:
- lee `tareas_async` bajo RLS; si no hay fila, responde `PENDING`;
- si el estado es `COMPLETED`, devuelve el resultado guardado en la base;
- si no, lo fusiona con `AsyncResult`.

Campos: `task_id, state, result, error, progress, etapa, mensaje, started_at, estado_db, intentos`. El frontend sondea con intervalo adaptativo (`.agents/rules/aquality.md`).

### G-BAS-02.3 · Patrón de un endpoint que registra en la bitácora

Router de firma [AQUALITY] src/api/routers/firmas.py:160-187 (`ROLES_FIRMA = ["admin", "ingeniero"]` en :35):

```python
    try:
        d = servicio.firmar(db, doc_id, current_user["id"], body.password, body.acepta_declaracion)
    except ErrorDeDominio as e:
        db.rollback()
        bitacora.registrar(
            bitacora.DOCUMENTO_FIRMA_FALLIDA,
            request=request,
            usuario=current_user,
            exito=False,
            detalle={"documento_id": doc_id, "estado_http": e.status, "motivo": e.detalle},
        )
        raise
    bitacora.registrar(
        bitacora.DOCUMENTO_FIRMADO,
        request=request,
        usuario=current_user,
        detalle={"documento_id": doc_id, "tipo": d["tipo"], "huella_firma": d["huella_firma"]},
    )
    return d
```

`bitacora.registrar(accion, *, request, usuario, username, exito, recurso, detalle)` inserta en `bitacora_accesos` con su propia `sesion_de_sistema` y nunca hace fallar la petición [AQUALITY] src/api/core/bitacora.py:82-113. Las acciones son constantes del mismo módulo (:26-72). Las nuevas (por ejemplo, la aprobación de calibración reautenticada) se añaden ahí.

### G-BAS-02.4 · Excepciones al patrón que hoy existen (no imitar)

`src/api/routers/ia.py:23-35` hace SQL directo en el router y usa `HTTPException` en lugar de `ErrorDeDominio`. Lo recoge H-02.

---

## G-BAS-03 · SQL con `text()` y psycopg 3 (ADR 0010)

- **SQLAlchemy Core síncrono** con `text("... :param ...")` y un diccionario de parámetros. Sin ORM. Nunca f-strings con datos del usuario (PLAN_MAESTRO §1.1). Las f-strings solo aparecen en migraciones, con nombres de tabla constantes (por ejemplo [AQUALITY] alembic/versions/0016_organizaciones_rls.py:334-339).
- **Driver:** `postgresql+psycopg` con `connect_args={"cursor_factory": psycopg.ClientCursor}` [AQUALITY] src/api/core/conexion.py:47-60. El cursor del lado del cliente permite varias sentencias por `execute` y es compatible con PgBouncer.
- **Conversiones de tipo:** se escriben con `CAST(:x AS jsonb)`, no con `:x::jsonb`, porque `::` junto a `:x` confunde al analizador de parámetros de `text()`. Ejemplo en [AQUALITY] src/api/services/firma.py:383-389:

```python
        text("""
            UPDATE documentos_firmados SET estado = 'firmado', firmante_id = :u, perfil_id = :p,
                firmante = CAST(:f AS jsonb), declaracion = :d, aval_reglas = CAST(:a AS jsonb), firma_tipo = :ft,
                huella_firma = :h, pdf_firmado_ruta = :r, pdf_firmado_sha256 = :s, firmado_en = :en
            WHERE id = :i
        """),
```

- **Engine:** `crear_engine(DATABASE_URL, pool_size=20, max_overflow=10, pool_pre_ping=True, pool_recycle=3600)`; después `rls.instalar(engine)` y `SessionLocal = sessionmaker(bind=engine, autoflush=False)` [AQUALITY] src/api/core/database.py:54-65. La URL sale de `DATABASE_URL` (o `DATABASE_URL_HOST`) [AQUALITY] src/api/core/database.py:46.
- **Sesiones:**
  - `get_db`: `yield` y `close`; el servicio hace su propio `commit`. [AQUALITY] src/api/core/database.py:68-79
  - `sesion_de_tarea`: `commit` al salir bien y `rollback` ante una excepción. [AQUALITY] src/api/core/database.py:82-100
  - `sesion_de_sistema`: abre un contexto RLS de sistema. [AQUALITY] src/api/core/database.py:103-113
- **Bloqueos:** `SELECT ... FOR UPDATE` para filas que cambian de estado (`_fila(db, doc_id, bloquear=True)` en firma) y `pg_advisory_xact_lock` para recursos lógicos (G-BAS-02.2).
- **Errores de la base traducidos a dominio:** se captura `DBAPIError`, se mira `str(exc.orig)` y se lanza `ErrorDeDominio(409)` [AQUALITY] src/api/services/firma.py:409-422 (`modificar_titulo`).
- **`statement_timeout`: no existe** en `src/`, `alembic/env.py`, `scripts/` ni en los compose. Solo aparece `SET statement_timeout = 0` en [AQUALITY] alembic/sql/0001_esquema_base.sql:10 (volcado de pg_dump). Coincide con `R-EST-03.07` y `R-BRE-11`; E0.6 lo añade.

---

## G-BAS-04 · Contexto de organización y RLS (ADR 0016)

### G-BAS-04.1 · Cómo funciona

- **Contexto por petición o tarea** en una `ContextVar` [AQUALITY] src/api/core/rls.py:
  - `Contexto` (dataclass con `modo`, `organizacion_id`, `usuario_id`) :55-69;
  - `SISTEMA` y `CERRADO` :72-73; `de_organizacion` :76;
  - `RLS_POR_DEFECTO` (por defecto `cerrado`) :93-95;
  - `fijar` :113; `contexto()` :122-129.
- **Aplicación en la base:** al empezar cada transacción del engine (`event.listens_for(engine, "begin")`, :170-175) se ejecuta [AQUALITY] src/api/core/rls.py:149-153:

```python
_SQL = (
    "SELECT set_config('role', %(rol)s, true), "
    "set_config('app.organizacion_id', %(org)s, true), "
    "set_config('app.usuario_id', %(usu)s, true)"
)
```

  En modo `sistema`, `rol = "none"`, es decir, el usuario de conexión. En `organizacion` y en `cerrado`, el rol es `aquality_rls` (:52, :156-167).
- **API:** `usuario_desde_token` llama a `rls.fijar(rls.de_organizacion(...))` [AQUALITY] src/api/core/security.py:419.
- **Workers:** el contexto viaja en las cabeceras del mensaje (`_adjuntar_contexto` con `@before_task_publish`, [AQUALITY] src/core/tareas.py:264-271) y `TareaRastreada.__call__` lo restaura con `with rls.contexto(contexto_de_tarea(self))` (:297-303). Las tareas del beat son de sistema porque están en `TAREAS_SISTEMA` [AQUALITY] src/core/celery_app.py:235.
- **Bloques explícitos de sistema:** `with rls.contexto(rls.SISTEMA):`, como en `/health`, el login y la verificación pública ([AQUALITY] src/api/routers/auditoria.py:327).
- **Pruebas:** `tests/conftest.py:13` fija `RLS_POR_DEFECTO=sistema` para la suite.
- **Funciones de la política:** `aq_org_actual`, `aq_usuario_actual`, `aq_org_unica`, `aq_redes_visibles`, `aq_usuario_limitado`, `aq_codigos_red_ocupados` [AQUALITY] alembic/versions/0016_organizaciones_rls.py:91-122. El disparador que rellena `organizacion_id` está en :129-151.
- **Permisos:**
  - `aq_otorgar_rls()` [AQUALITY] alembic/versions/0016_organizaciones_rls.py:155-182 concede `SELECT, INSERT, UPDATE, DELETE` sobre **todas** las tablas del esquema `public` (excepto particiones, `alembic_version`, `spatial_ref_sys` y `aq_*`).
  - El init la llama **en cada arranque**: `preparar_rls` [AQUALITY] src/scripts/migraciones.py:148-160, que después hace `REVOKE INSERT, UPDATE, DELETE ON organizaciones FROM aquality_rls` (:157). **Ese es el patrón para quitar permisos a una tabla concreta**: un `REVOKE` en la migración no basta, porque el siguiente arranque lo deshace (H-06).

### G-BAS-04.2 · Cómo se crea una tabla nueva con RLS

**Tabla con `red_id`.** Patrón de [AQUALITY] alembic/versions/0017_cartografia_red.py:118 y :149-151:

```python
POLITICA_RED = "red_id = ANY ((SELECT aq_redes_visibles())::integer[])"
...
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON caudales_tuberia TO aquality_rls")
    op.execute("ALTER TABLE caudales_tuberia ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY aq_aislamiento ON caudales_tuberia TO aquality_rls USING ({POLITICA_RED})")
```

(0017 redefine la constante en su propio archivo; las migraciones no importan unas de otras.)

**Tabla con `organizacion_id`.** Es el caso de `cuentas_servicio`, `registro_agente` y otras tablas por organización. Bucle de [AQUALITY] alembic/versions/0016_organizaciones_rls.py:315-339:
1. La columna `organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id)`.
2. El disparador de relleno:

   ```python
           op.execute(
               f"CREATE TRIGGER aq_completar_organizacion BEFORE INSERT ON {tabla} "
               f"FOR EACH ROW EXECUTE FUNCTION aq_completar_organizacion({argumentos})"
           )
           op.execute(f"CREATE INDEX idx_{tabla}_organizacion ON {tabla} (organizacion_id)")
   ```

3. La política, con `_politica_organizacion(col_red)` (:242-246):

   ```python
   def _politica_organizacion(col_red: str | None) -> str:
       base = "organizacion_id = (SELECT aq_org_actual())"
       if col_red:
           base += f" AND ({col_red} IS NULL OR {col_red} = ANY ((SELECT aq_redes_visibles())::integer[]))"
       return base
   ```

4. `ENABLE ROW LEVEL SECURITY` + `CREATE POLICY aq_aislamiento ON <tabla> TO aquality_rls USING (...)`.
5. Los permisos los da `aq_otorgar_rls()` en el siguiente arranque (también se puede `GRANT` en la migración, como 0017). Para una secuencia nueva hace falta `GRANT USAGE` si se inserta en modo organización. `aq_otorgar_rls` también lo da en el arranque (:171).
6. Las vistas nuevas se crean con `security_invoker` (:357-366).

**Prueba transversal que obliga a hacerlo.** `test_toda_tabla_con_datos_de_organizacion_tiene_rls` [AQUALITY] tests/test_f13_organizaciones.py:321-342. Toda tabla con `red_id`, `organizacion_id` o `red_objetivo_id` debe tener RLS y al menos una política, y las particiones no deben tener SELECT. Hay más pruebas en :344 (vistas con invoker), :355 (rol sin bypass) y :365 (contexto cerrado).

**Verificación ejecutada** [EJECUTADO](evidencia/base/02_rls_inmutabilidad.out.txt). Tabla de prueba con el patrón de 0017 sobre el esquema en 0020:

| Modo | Filas visibles |
|---|---|
| sistema | 4 |
| cerrado | 0 |
| organización 1 | 4 |
| organización 999 | 0 |

`aquality_rls` no tiene `BYPASSRLS`.

### G-BAS-04.3 · Lo que significa para las cuentas de servicio (contrato 1)

- `token_de_request` ya acepta `Authorization: Bearer` cuando no hay cookie [AQUALITY] src/api/core/security.py:369.
- Pero `usuario_desde_token` (:380-432) exige un JWT con `typ=access` y `sid`, una sesión viva en Redis (`sesiones.usuario_de_sesion`) y un usuario de la tabla `usuarios`.
- Un token opaco de cuenta de servicio necesita, por tanto, **una rama propia** (o una dependencia aparte) que termine igual: `rls.fijar(rls.de_organizacion(org_id, usuario_id=None))`.
- `require_role` [AQUALITY] src/api/core/security.py:472-515 trabaja con roles humanos y el atributo `roles_permitidos`. Los alcances (`telemetria:escribir`, etc.) necesitan una dependencia nueva del estilo `require_alcance`. Es diseño de E0; aquí solo se señala dónde engancha.

---

## G-BAS-05 · Colas y LÍMITES de Celery; cómo añadir la cola `agentes`

### G-BAS-05.1 · Cómo está hoy

En [AQUALITY] src/core/celery_app.py:
- **Colas** (:30-35): `simulacion_interactiva`, `simulacion_batch`, `auditoria`, `general` y `ml`. También existen `celery` (por defecto) y `simulacion`.
- **Límites:** `LIMITE_POR_DEFECTO = (270, 300)` (:38) y el diccionario `LIMITES = {"<nombre de tarea>": (blando, duro), ...}` (:39-73).
- **Rutas:** `TASK_ROUTES` (:82-107), con nombres exactos o comodines, por ejemplo `"api.tasks.auditoria_tasks.*": {"queue": QUEUE_AUDITORIA}`.
- **Aplicación** (:109-134): `celery_app = Celery("aquality", broker=..., backend=..., task_cls="core.tareas:TareaRastreada", include=[...])`. **Hay que añadir cada módulo nuevo de tareas a `include`.**
- **Configuración** (:138-169):
  - JSON;
  - `timezone="America/Bogota"`;
  - `task_acks_late` y `task_reject_on_worker_lost`;
  - `task_annotations` generadas desde `LIMITES`;
  - `visibility_timeout = 2 × máximo límite duro + 600`;
  - `worker_prefetch_multiplier=1`;
  - `task_routes=TASK_ROUTES`.
- **Beat:** `beat_schedule` (:171-214); `TAREAS_BEAT_ML` (:219) solo si `ML_HABILITADO`; `TAREAS_SISTEMA` (:235) se calcula del beat.

### G-BAS-05.2 · Tareas rastreadas

En [AQUALITY] src/core/tareas.py:
- `encolar(db, nombre, *, tipo, referencia_id, red_id, args, kwargs, task_id, antes_de_enviar)` (:112-145) inserta la fila en `tareas_async` (con `limite_s`), **hace commit** y después `send_task`. Si el broker falla, la marca en error y relanza.
- `TareaRastreada` (:297-351) restaura el contexto RLS, mantiene `tareas_async` y marca en error el dominio (`marcar_dominio_error`, :201-238) cuando la tarea falla.

### G-BAS-05.3 · Pasos para añadir la cola `agentes` (contrato 4)

Todos los puntos de anclaje están verificados:
1. Constante `QUEUE_AGENTES = "agentes"` junto a las de [AQUALITY] src/core/celery_app.py:30-35.
2. Entrada en `TASK_ROUTES` (:82-107), por ejemplo `"api.tasks.asistente.*": {"queue": QUEUE_AGENTES}`. **Prohibido** `queue=` en decoradores o `apply_async` fuera de `core/celery_app.py`: lo comprueba `test_nadie_fija_la_cola_fuera_de_task_routes` [AQUALITY] tests/test_f03_celery_robusto.py:88-97.
3. Una entrada por tarea en `LIMITES` (:39-73). Lo exige `test_cada_tarea_tiene_ruta_y_limite_propio` (:66). Ojo: el límite más alto aumenta `visibility_timeout` para **todas** las colas (:156-158).
4. `"api.tasks.asistente"` en `include` (:114-133).
5. Las tareas usan `@shared_task(name="api.tasks.asistente.<x>", bind=True)` y heredan `TareaRastreada` (prueba :74) y se encolan con `core.tareas.encolar`.
6. Worker en `docker-compose.prod.yml`, copiando `worker-auditoria` [AQUALITY] docker-compose.prod.yml:346-363:

```yaml
  worker-auditoria:
    <<: *imagen-api
    restart: always
    command: >
      celery -A core.celery_app worker
      --queues=auditoria
      --concurrency=1 --loglevel=info
      --max-memory-per-child=${CELERY_MAX_MEMORIA_HIJO_KB:-800000}
      --max-tasks-per-child=${CELERY_MAX_TAREAS_HIJO:-20}
```

   Lo exigen `test_cada_cola_tiene_un_worker_en_produccion` (:105-117) y `test_workers_reciclan_el_proceso_hijo` (:124).
7. Worker en `docker-compose.yml` de desarrollo, como las líneas :124/:241 (`celery -A src.core.celery_app worker ... --queues=...`).
8. Añadir `agentes` a las dos listas `--queues=` del CI [AQUALITY] .github/workflows/ci.yml:129 y :379 y a la de PLAN_MAESTRO §1.4.
9. Una tarea periódica del orquestador puesta en `beat_schedule` queda automáticamente en `TAREAS_SISTEMA`, y por tanto en modo sistema. Si debe correr por organización, tiene que fijar el contexto ella misma.

---

## G-BAS-06 · Convenciones de Alembic

- **Cadena actual:** de `0001_esquema_base` a `0020_presion_baja_alarma`. `alembic upgrade head` aplica las 20 revisiones sin errores sobre postgis 18-3.6 y `alembic current` = `0020_presion_baja_alarma (head)` [EJECUTADO](evidencia/base/01_alembic_upgrade_head.out.txt). **La siguiente es `0021_…`, con `down_revision = "0020_presion_baja_alarma"`** [AQUALITY] alembic/versions/0020_presion_baja_alarma.py:17-18.
- **Nombre de archivo y revisión:** `file_template = %%(rev)s` en `alembic.ini`. El archivo es `NNNN_nombre_en_snake.py` y dentro `revision = "NNNN_nombre_en_snake"` (por ejemplo [AQUALITY] alembic/versions/0017_cartografia_red.py:24-25).
- **Encabezado de cada revisión** (copiar):
  - `# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.`;
  - un docstring en español con la fase y el porqué;
  - `from __future__ import annotations` y `from alembic import op` (más `from sqlalchemy import text` si se ejecuta con `op.get_bind().execute(text(...))`, como 0020 en :13-15);
  - `branch_labels = None` y `depends_on = None`.
- **SQL escrito a mano** con `op.execute("""...""")`. No hay autogenerate: `alembic/env.py` no define `target_metadata` y usa `transaction_per_migration=True` y `NullPool`.
- **Downgrade:** la plantilla `alembic/script.py.mako` lanza `NotImplementedError`, pero 0015-0020 sí implementan `downgrade()` (H-08). Para lo nuevo se recomienda implementarlo, como hacen las últimas.
- **Prohibido** tocar `sql/`, `sql/legacy/` y `alembic/sql/0001_esquema_base.sql`; las revisiones solo avanzan (PLAN_MAESTRO §1.1).
- **Cómo se aplican** (no hay objetivo de migraciones en el Makefile):
  - desarrollo: servicio `migraciones` de `docker-compose.yml` (:61), `python -m scripts.migraciones migrar`;
  - producción: el servicio `init` (`python -m scripts.inicializar_plataforma` → `migrar_esquema` [AQUALITY] src/scripts/migraciones.py:93-130 → `preparar_rls` :148-160);
  - a mano: `PYTHONPATH=src:. python -m scripts.migraciones migrar|estado` o `alembic upgrade head`.

### G-BAS-06.1 · Disparadores de inmutabilidad (patrones exactos)

| Tabla | Función y disparador | Qué permite | Fuente |
|---|---|---|---|
| `documentos_firmados` | `documentos_firmados_inmutable()` y `tr_documentos_firmados_inmutable BEFORE UPDATE OR DELETE` | DELETE solo en `pendiente`. Desde `firmado` solo se puede pasar a `anulado`; lo comprueba comparando `to_jsonb(OLD)` y `to_jsonb(NEW)` sin las columnas permitidas. `ERRCODE='check_violation'` | [AQUALITY] alembic/versions/0010_documentos_firmados.py:79-102 |
| `avales_reglas` | `avales_reglas_inmutable()` y `tr_avales_reglas_inmutable` | Nada (ni UPDATE ni DELETE) | [AQUALITY] alembic/versions/0011_aval_reglas.py:41-47 |
| `revocaciones_aval` | `revocaciones_aval_inmutable()` | Nada | [AQUALITY] alembic/versions/0014_gestion_usuarios.py:55-62 |
| `modelos_version` | `modelos_version_inmutable()` (solo `BEFORE UPDATE`) | Solo los `SET NULL` de las FK | [AQUALITY] alembic/versions/0012_repositorio_modelos.py:65-80 |
| `reportes_generados` | `trg_prevent_mod_bloqueado` | Bloquea cuando `estado='bloqueado'` | [AQUALITY] alembic/sql/0001_esquema_base.sql:89-104 y :3012 |

El patrón más simple, para un registro de solo inserción como `registro_agente` o `bitacora_accesos` [AQUALITY] alembic/versions/0011_aval_reglas.py:41-47:

```sql
CREATE FUNCTION avales_reglas_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'aval_inmutable: un aval de reglas no se modifica ni se borra' USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_avales_reglas_inmutable BEFORE UPDATE OR DELETE ON avales_reglas
    FOR EACH ROW EXECUTE FUNCTION avales_reglas_inmutable();
```

**Verificado** [EJECUTADO](evidencia/base/02_rls_inmutabilidad.out.txt):
- `UPDATE` y `DELETE` sobre `avales_reglas` fallan con `aval_inmutable`.
- **`TRUNCATE avales_reglas, revocaciones_aval` sí borra las filas**, porque los disparadores `FOR EACH ROW` no se ejecutan en TRUNCATE.
- `aquality_rls` no tiene el privilegio TRUNCATE.
- El usuario de conexión `aquality_app` **es superusuario** en la imagen de postgres, y el compose de producción lo usa como `DATABASE_URL` [AQUALITY] docker-compose.prod.yml:41, :132.

En modo sistema (rol `none`) el código puede hacer TRUNCATE o `ALTER TABLE ... DISABLE TRIGGER`. Ver H-05 y H-06.

**Traducción del error a dominio** [AQUALITY] src/api/services/firma.py:415-421:

```python
    except DBAPIError as exc:
        db.rollback()
        if "documento_firmado_inmutable" in str(exc.orig):
            raise ErrorDeDominio(
                409, "Un documento firmado es inmutable: no se puede modificar, solo anular y reemplazar"
            ) from exc
        raise
```

---

## G-BAS-07 · Firma SHA-256, QR y reautenticación (contrato 2; E0 la reutiliza)

### G-BAS-07.1 · Reautenticación (lo que E0, E2, E3 y E5 deben llamar)

[AQUALITY] src/api/services/firma.py:68-69 y :286-307:

```python
MAX_FALLOS_REAUTENTICACION = 5
VENTANA_FALLOS_S = 15 * 60
...
def _clave_fallos(usuario_id: int) -> str:
    return f"aq:firma:fallos:{usuario_id}"


def reautenticar(db: Session, usuario_id: int, password: str) -> None:
    """Vuelve a comprobar la contraseña del firmante; 403 si no coincide y 429 tras 5 fallos en 15 min.

    403 y no 401: la sesión sigue válida; un 401 haría que el cliente la diera por vencida.
    """
    from api.core.sesiones import cliente_redis

    cli = cliente_redis()
    clave = _clave_fallos(usuario_id)
    if int(cli.get(clave) or 0) >= MAX_FALLOS_REAUTENTICACION:
        raise ErrorDeDominio(429, "Demasiados intentos de firma con contraseña incorrecta: espere 15 minutos")
    h = db.execute(text("SELECT hashed_password FROM usuarios WHERE id = :u"), {"u": usuario_id}).scalar()
    if not h or not verify_password(password, h):
        n = cli.incr(clave)
        if n == 1:
            cli.expire(clave, VENTANA_FALLOS_S)
        raise ErrorDeDominio(403, "Contraseña incorrecta: no se registró la firma")
    cli.delete(clave)
```

**Cómo se usa hoy** (las tres llamadas existentes):
- `firma.firmar`: [AQUALITY] src/api/services/firma.py:334.
- `aval_reglas.avalar`: importa la función de forma local con `from api.services.firma import reautenticar, version_reglas` [AQUALITY] src/api/services/aval_reglas.py:171 y la llama en :176.
- Excepciones de auditoría: `firma.reautenticar(db, usuario_id, password)` [AQUALITY] src/api/services/auditoria/excepcion.py:78.

**Contrato de entrada en el router.** Pydantic en línea [AQUALITY] src/api/routers/firmas.py:38-40: `password: str = Field(..., min_length=1, max_length=200)` y `acepta_declaracion: bool`. `AvalarIn` (:56-59) añade `reglas_version`.

**Orden dentro del servicio** (copiar):
1. Validar la declaración (422).
2. Bloquear la fila (`FOR UPDATE`) y comprobar el estado (409).
3. `reautenticar`.
4. Perfil profesional (`puede_firmar`, 403).
5. Actuar.
6. `commit`.

En el router, cualquier `ErrorDeDominio` hace `rollback` y se registra en la bitácora con `exito=False` (G-BAS-02.3).

**Observaciones para E0:**
- El mensaje de 403 dice "no se registró la firma" y el de 429 "intentos de firma". Si E0 reutiliza la función para aprobar calibraciones o telecontrol, los textos no encajan. Opciones: un parámetro de motivo o una función hermana que comparta la clave Redis. Es decisión de E0; aquí no se decide.
- La clave Redis es por usuario y compartida entre firma, aval y excepción: cinco fallos en cualquiera bloquean los demás durante 15 minutos.
- **Hoy no reautentican** `calibracion.aprobar` [AQUALITY] src/api/services/calibracion.py:454 ni `telecontrol.aprobar` [AQUALITY] src/api/services/telecontrol.py:153 (router [AQUALITY] src/api/routers/scada_control.py:131; en calibración la confirmación es una frase, `confirmacion_texto`). Coincide con `R-BRE-03` y E0.1.

### G-BAS-07.2 · Huella SHA-256 y versión de reglas

[AQUALITY] src/api/services/firma.py:89-121:

```python
def _canon(datos: Any) -> str:
    return json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
...
    return "R-" + hashlib.sha256(_canon(filas).encode()).hexdigest()[:12]


def huella_firma(doc: dict[str, Any], firmante: dict[str, Any], aval: dict[str, Any], firmado_en: datetime) -> str:
    """SHA-256 de lo firmado: contenido del documento + firmante + declaración + reglas y aval + fecha."""
    return hashlib.sha256(
        _canon(
            {
                "tipo": doc["tipo"],
                "referencia_id": doc["referencia_id"],
                "huella_contenido": doc["huella_contenido"],
                "pdf_base_sha256": doc["pdf_base_sha256"],
                "reglas_version": doc.get("reglas_version"),
                "aval": aval,
                "firmante": firmante,
                "declaracion": declaracion(doc["tipo"]),
                "firmado_en": firmado_en.isoformat(),
            }
        ).encode()
    ).hexdigest()
```

`_canon` es la serialización canónica que conviene reutilizar para `hash_fila` en `registro_agente` (contrato 3), en vez de definir otra. Es privada (`_canon`): reutilizarla exige exponerla o copiarla. Lo decide REG.

### G-BAS-07.3 · Flujo `firmar` y QR

`firmar` [AQUALITY] src/api/services/firma.py:324-406. Pasos tras la reautenticación:
1. Comprobar el SHA-256 de la firma escaneada y del PDF base (409 si no coinciden).
2. `firma_digital.proveedor_configurado()` (503 si PAdES está pedido sin proveedor).
3. Calcular la huella.
4. Dibujar el PDF con QR.
5. `firma_digital.aplicar`.
6. `documentos.guardar_bytes(f"{PREFIJO_FIRMADOS}/{nombre}", contenido, inmutable=True, tipo_contenido="application/pdf")`, en el almacén con bloqueo **antes** de quedar firmado en la base.
7. `UPDATE` y `commit`.

Detalles:
- `PREFIJO_FIRMADOS = "auditoria/firmados"` (:74).
- URL del QR: `url_verificacion(huella)` = `PUBLIC_API_URL` (por defecto `http://localhost:8000`) + `/api/v1/auditoria/verificar/{huella}` (:124-126).
- QR con reportlab [AQUALITY] src/api/services/firma_pdf.py:62-67:

```python
def qr(url: str, lado: float = 3.0 * cm) -> Drawing:
    w = QrCodeWidget(url)
    b = w.getBounds()
    d = Drawing(lado, lado, transform=[lado / (b[2] - b[0]), 0, 0, lado / (b[3] - b[1]), 0, 0])
    d.add(w)
    return d
```

- **Verificación pública** (destino del QR) [AQUALITY] src/api/routers/auditoria.py:320-328: sin `require_role` y con `rls.contexto(rls.SISTEMA)`. Llama a `proyectos.verificar` [AQUALITY] src/api/services/auditoria/proyectos.py:348, que exige 64 caracteres hex (400 si no). `firma.verificar` está en [AQUALITY] src/api/services/firma.py:470-499. La futura herramienta `verificar_firma` (contrato 7) envuelve estas funciones.
- PAdES: `FIRMA_DIGITAL_PROVEEDOR` [AQUALITY] src/api/services/firma_digital.py:53 y `aplicar` :66 (ADR 0014).

---

## G-BAS-08 · Almacén de objetos (ADR 0015)

- **Protocolo** `AlmacenObjetos` [AQUALITY] src/api/services/almacen/__init__.py:67-107: `guardar(clave, datos, *, inmutable, tipo_contenido)`, `leer`, `existe`, `borrar`, `listar`, `es_inmutable`, `preparar`, `descripcion`.
- **Implementaciones:** `local.py`, `s3.py`, `azure.py`; las elige `construir()` según `ALMACEN_TIPO` (`local`/`s3`/`azure`) (:152-167). `almacen()` las guarda en caché (:170).
- **Bloqueo:** `ALMACEN_BLOQUEO` (:119-121) y `ALMACEN_RETENCION_DIAS`, por defecto 3650 (:127-129).
- **Claves por organización:** `clave_modelo` → `org/<id>/modelos/<sha>.inp` [AQUALITY] src/api/services/modelos.py:113. `ModelStore.promover` (:224-286) usa `FOR UPDATE` y `padre_esperado`, inserta en `modelos_version` y actualiza `redes.modelo_version_id`; quien llama hace el commit.
- **Producción:** SeaweedFS 4.56 fijado por digest [AQUALITY] docker-compose.prod.yml:193, con Object Lock COMPLIANCE según el ADR. Azure "Locked" no se verificó con Azurite (lo dice el propio ADR) → `[NO VERIFICADO]`.
- **Para lo nuevo** (exportaciones del asistente, informes): usar `almacen().guardar(...)` con claves `org/<id>/...` y `inmutable=True` cuando sea evidencia.

---

## G-BAS-09 · Autenticación y sesión

- **JWT HS256** con `SECRET_KEY` obligatoria [AQUALITY] src/api/core/security.py:56-65. Bcrypt de 12 rondas (:79). Roles en `TODOS_LOS_ROLES` (:70): admin, gerencia, ingeniero, operador.
- **Cookies HttpOnly** `access_token` y `refresh_token` (:306-307); la de refresh solo viaja a `/api/v1/auth` (:310). `emitir_tokens` en :313.
- Atributos [AQUALITY] src/api/routers/auth.py:66-70: `Secure` solo con `app_env == "production"`; `SameSite=strict` en producción y `lax` fuera. El valor de la cookie es `"Bearer <token>"` (:73-93).
- **Sesión en Redis:** `crear_sesion`, `rotar_refresh` (Lua) y bloqueo de login [AQUALITY] src/api/core/sesiones.py:37-38, :78. La duración sale de `Settings`: `access_token_minutos=30`, `refresh_token_dias=7`, `login_max_fallos=10` (`src/core/config.py`).
- **Validación:** `token_de_request` mira primero la cookie y después `Authorization: Bearer` (:369). `usuario_desde_token` (:380-432) exige `typ=access` y `sid`, comprueba la sesión en Redis, lee el usuario con `sesion_de_sistema`, comprueba que la organización esté activa y fija la RLS (:419). `get_current_user` (:435) es async; `require_role` está en :472-515.
- **Rutas** de `/api/v1/auth` [AQUALITY] src/api/routers/auth.py:
  - `login` (:114, con `rls.contexto(rls.SISTEMA)`);
  - `refresh` (:155) y `logout` (:182), que se autentican con la cookie de refresh;
  - `sesion` (:198);
  - `teselas` (:209, el `forward_auth` de Caddy, que lee `X-Forwarded-Uri`);
  - `me` (:227); `cambiar-password` (:243); bloqueos y accesos.
- **Endpoints públicos** permitidos: `/health`, `/auth/login`, `/auditoria/verificar/{huella}` y `POST /visitas/enlace` (PLAN_MAESTRO §1.1). La prueba de [AQUALITY] tests/test_f02_seguridad_acceso.py:34-48 falla si aparece otro. **Una ruta pública nueva (por ejemplo, un endpoint MCP con token de servicio) obliga a tocar esa lista y el plan.**
- **Frontend:** `withCredentials: true` y renovación cada 25 minutos [AQUALITY] frontend/aquality-web/src/lib/api/client.ts:11, :53.

---

## G-BAS-10 · Frontend

### G-BAS-10.1 · Pila y reglas

- **Pila:** Next.js 16.2.6 (App Router), React 19.2.4, TanStack Query 5.100.14, Zustand 5.0.14, @base-ui/react 1.5.0 con shadcn 4.8.2 (estilo `base-nova`), Tailwind 4.3.0, axios 1.16.1, MapLibre 5.24.0 y ECharts 6.1.0 (versiones en "Versiones usadas").
- **"This is NOT the Next.js you know"**: antes de escribir código hay que leer `node_modules/next/dist/docs/` (`frontend/aquality-web/AGENTS.md`).
- **Reglas** (`.agents/rules/aquality.md`):
  - TypeScript estricto sin `any`; MapLibre y nunca Mapbox.
  - Zustand para el estado de la interfaz y TanStack Query para los datos.
  - Peticiones solo con `src/lib/api/client.ts`; la URL de la API sale de `/config.json` en ejecución.
  - Confirmación explícita para lo que cambie el modelo o registre una orden.
  - Errores en español claro; formatos con `src/lib/format.ts`.
- **Cliente** [AQUALITY] frontend/aquality-web/src/lib/api/client.ts:10-12: `baseURL: "/api/v1"`, `withCredentials: true`, `timeout: 30000`. Un interceptor completa el origen desde la configuración de ejecución (:22): `src/lib/config/runtime.ts` + `src/app/config.json/route.ts`, con las variables `AQUALITY_API_URL` y `AQUALITY_MARTIN_URL`.
- **Errores:** `describeApiError` lee `detail` (`src/lib/api/errors.ts`), así que el `detail` del problema RFC 9457 es lo que ve la persona.
- **Idioma:** `lang="es"` (`src/app/layout.tsx:35`); no hay biblioteca de i18n.
- **Modo demo:** `NEXT_PUBLIC_DEMO_MODE` (`src/lib/demo/index.ts`).
- **Gestor de paquetes:** npm (`package-lock.json`). También hay un `pnpm-lock.yaml` (H-10).

### G-BAS-10.2 · Cómo se añade una pantalla

**1. Hook de datos** en `src/hooks/useX.ts`, patrón de [AQUALITY] frontend/aquality-web/src/hooks/useFirma.ts:49-66:

```ts
export function useMiPerfil(habilitado = true) {
  return useQuery<MiPerfil>({
    queryKey: ["perfil-profesional"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<MiPerfil>("/perfil-profesional")).data,
  });
}

export function useGuardarPerfil() {
  const qc = useQueryClient();
  return useMutation<PerfilProfesional, unknown, FormData>({
    ...
    onSuccess: () => qc.invalidateQueries({ queryKey: ["perfil-profesional"] }),
  });
}
```

**2. Panel** en `src/features/<modulo>/<Modulo>Panel.tsx`.

**3. Página** en un grupo de rutas `src/app/(platform)/<ruta>/page.tsx`. Los grupos existentes son `(auth)`, `(campo)`, `(overview)`, `(platform)` y `(publico)`. Patrón de [AQUALITY] frontend/aquality-web/src/app/(platform)/firma/page.tsx:

```tsx
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// F27: perfil profesional, firma electrónica de documentos y aval de reglas (admin e ingeniero).
const FirmaPanel = dynamic(() => import("@/features/firma/FirmaPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={520} />,
});

export default function FirmaPage() {
  return <FirmaPanel />;
}
```

**4. Menú** en [AQUALITY] frontend/aquality-web/src/components/layout/modulos.ts: `GRUPOS` (:28) para los módulos operativos, y `gruposPorRol` (:73-80) para los que dependen del rol. Ejemplo: `if (rol === "admin" || rol === "ingeniero") administracion.push({ path: "/firma", name: "Firma", icono: PenLine });`. La autorización real la decide siempre el backend.

**5. Pruebas:** Vitest junto al código (`src/**/*.test.{ts,tsx}`) y E2E en `e2e/` con axe (G-BAS-11).

**6. Sin reconstruir Docker:** en desarrollo se usa `npm run dev` (`AGENTS.md`:17).

### G-BAS-10.3 · Resumen de DESIGN.md ("Sala de Control")

- **Modo oscuro por defecto.** El color solo aparece en estados anormales: ■ alarma, ▲ advertencia; sin color de acento decorativo (DESIGN.md:15-46, :212).
- **Tipografía:** una sola familia, Atkinson Hyperlegible Next; la versión Mono solo para identificadores y coordenadas. Ningún texto por debajo de 12 px (DESIGN.md:65-84).
- **Objetivos táctiles:** 44 px o más en acciones y 36-40 px en los chips de la barra superior (DESIGN.md:91).
- **Componentes:** catálogo de componentes existentes en DESIGN.md:171-188 (botón en `components/ui/button.tsx`, atribución del mapa, etc.). Se reutilizan antes de crear nuevos.
- **Antipatrones prohibidos** (DESIGN.md:234-245): texto de menos de 12 px, monoespaciada como adorno, mayúsculas espaciadas, desenfoques y sombras de color.
- **Accesibilidad:** axe sin violaciones WCAG 2.2 AA en todas las pantallas y en los dos temas, más regresión visual en el CI (DESIGN.md:255). PLAN_MAESTRO §1.5 dice 2.1 AA (H-11).

---

## G-BAS-11 · Pruebas

- **pytest** (`testpaths = ["tests"]` [AQUALITY] pyproject.toml:137-138; sin marcadores registrados).
  - Corre contra **PostgreSQL y Redis reales** indicados por `DATABASE_URL`/`REDIS_URL`, con `APP_ENV=test` y `PYTHONPATH=src:.`. No usa testcontainers.
  - Fixtures de [AQUALITY] tests/conftest.py: `client` (`TestClient` de sesión, :33), `limpiar_bloqueos_login` (:41), `clear_client_cookies` (:57), `admin_token` (:75), `operador_token` (:108), `db` (:159), `guard_modelos_activos` (autouse de sesión, :183; comprueba que `red_activa.inp` no cambie), `almacen_aislado` (:253) y `calibracion_aislada` (:260).
  - Convención de nombre: `tests/test_fNN_<tema>.py`. Hay pruebas **estructurales** que leen el código y los compose (por ejemplo `test_f03_celery_robusto.py`, `test_f13_organizaciones.py`): lo nuevo debe pasarlas sin excepciones.
  - **No se ejecutó la suite** en este trabajo → `[NO VERIFICADO]` que pase en verde en `f9e802d`.
- **Vitest:** `vitest.config.mts` con jsdom, `src/**/*.test.{ts,tsx}` y cobertura v8 sobre `hooks` y `lib`.
- **E2E (Playwright 1.60.0):**
  - `playwright.config.ts`: `testDir ./e2e`, timeout de 60 s, 1 worker, 1 reintento, `baseURL = E2E_BASE_URL` o `http://localhost:3002`.
  - `e2e/contenedor.sh` ejecuta `docker run --rm --network host --ipc=host -v <raíz>:/repo -w /repo/frontend/aquality-web` con la imagen `mcr.microsoft.com/playwright:v1.60.0-noble@sha256:9bd26ad9…` y `npx playwright test "$@"`, pasando las variables `E2E_*` y `CI`.
  - Cierre de fase: `npx playwright test --trace off` con `E2E_USER`/`E2E_PASSWORD` (PLAN_MAESTRO §1.3).
- **Corpus** (`tests/corpus/README.md`):
  - los sintéticos son obra propia y se versionan;
  - las redes públicas **no se versionan**: las baja `descargar.py`, que verifica el SHA-256 contra `manifiesto.json`;
  - licencias: EPANET MIT y WNTR BSD verificadas según el README; las demás no verificadas y tratadas como no redistribuibles.
- **Makefile** (exporta `PYTHONPATH := src:.`):

  | Objetivo | Qué hace | Fuente |
  |---|---|---|
  | `test` | `test-backend` + `test-frontend` | Makefile:18 |
  | `test-backend` | sha256 de `red_activa.inp` + `pytest tests/ -q` + comprobación del hash | Makefile:20-23 |
  | `test-frontend` | Vitest | Makefile:25 |
  | `lint-backend` | `ruff check .`, `ruff format --check .`, `mypy` | Makefile:30-33 |
  | `lint-frontend` | ESLint | Makefile:35 |
  | `formato`, `build`, `compose-config`, `humo` | — | Makefile:38, :42, :46, :50 |

  No hay objetivo de E2E ni de migraciones.
- **Calidad estática:**
  - ruff `py314`, línea de 120, reglas E W F I B UP T20 BLE S110 E722 [AQUALITY] pyproject.toml:13-35. T20 prohíbe `print`; S110/E722 prohíben `except: pass`.
  - mypy gradual con lista estricta de módulos [AQUALITY] pyproject.toml:75-134. **`rls`, `security`, `firma`, `aval_reglas` y `core.tareas` no están en ella**; los módulos nuevos deben añadirse (PLAN §1.5).
  - pre-commit con pre-commit-hooks v6.0.0, ruff v0.17.6, gitleaks v8.30.1 y mypy local (`.pre-commit-config.yaml`).

---

## G-BAS-12 · CI (`.github/workflows/ci.yml`)

Se dispara con PR a `main`/`develop` y push a `main`, con `concurrency` y `cancel-in-progress`. Según el coordinador, hoy no corre por un problema de pago o límite de Actions; no se verificó → `[NO VERIFICADO]` que esté en verde.

| Trabajo | Línea | Resumen |
|---|---|---|
| `backend-tests` | :24 | 25 min. Matriz Valkey 9.0.8 / Redis 7.4.12. Servicio postgis 18-3.6, Python 3.14 con caché pip, Node 24, cliente PostgreSQL 18. Pasos: instala `requirements-dev.lock` y `pip check`; `scripts.comparar_esquemas`; `scripts.inicializar_plataforma`; worker Celery con todas las colas (:129); SeaweedFS + Azurite; ruff; mypy; caché y descarga del corpus; pytest con cobertura; comprobación del sha256 de `red_activa.inp`; Codecov |
| `pre-commit` | :211 | 10 min, con `SKIP=mypy` |
| `frontend-tests` | :230 | 10 min: `npm ci`, lint, Vitest, build y tamaño del bundle |
| `e2e` | :280 | ubuntu-24.04, 60 min. Inicialización, siembra de telemetría, Martin + uvicorn + worker (:379), `next build/start`, cuenta de ingeniero, `contenedor.sh` dos veces, artefactos si falla |
| `docker-validation` | :432 | 40 min. `.env` con secretos aleatorios, `compose config`, liberar espacio, build con `--profile ml` (la imagen api debe pesar menos de 1 GB), up, humo, respaldo cifrado con age, simulacro de restauración, restauración en sitio, `down -v` |
| `security-scan` | :552 | gitleaks 8.30.1 descargado con sha256 (:568); Trivy con `continue-on-error` |
| `ci-summary` | :604 | Resumen de los trabajos |

**Impacto de la cola `agentes`:** añadirla en :129 y :379. Un worker nuevo en el compose de producción pasa por `docker-validation`, y un servicio de modelo local pesado puede romper la regla de "imagen api < 1 GB" si se mete en la imagen api.

---

## G-BAS-13 · Docker Compose, Dockerfiles, Caddyfiles y `.env.example`

### G-BAS-13.1 · Desarrollo (`docker-compose.yml`)

| Servicio | Detalle | Fuente |
|---|---|---|
| `postgres` | postgis 18-3.6 por digest, `5433:5432` | :8-9 |
| `redis` | Valkey 9.0.8, 6379 | :40-41 |
| `migraciones` | `python -m scripts.migraciones migrar` | :61 |
| `app` | uvicorn, puerto 8000 | :81 |
| `aq_celery_*` | general (`celery,general`, concurrencia 4), wntr, wntr_interactivo, auditoria, ml (sin perfil) y beat (con `ML_HABILITADO=true`) | :124, :162, :202, :241, :281 |
| `grafana` | 3000 | :351 |
| `martin` | `3001:3000` | :387 |
| `frontend-hub` | 3002 | :447 |

Red `aq_red`. No hay SeaweedFS ni Caddy. Usa `-A src.core.celery_app`, mientras que producción usa `core.celery_app` (H-13).

### G-BAS-13.2 · Producción (`docker-compose.prod.yml`)

- `name: aquality` y anclas `x-imagen-api`, `x-entorno-backend` (:40-84), `x-salud-worker`, `x-logs`.
- Servicios:

  | Servicio | Línea | Detalle |
  |---|---|---|
  | `postgres` | :127 | 2 GB, sin puerto publicado |
  | `redis` | :168 | `maxmemory 256mb noeviction` |
  | `almacen` | :192 | SeaweedFS |
  | `init` | :223 | — |
  | `api` | :246 | `start_period` de 180 s |
  | `worker-general` | :276 | `--queues=celery,general,alertas,reportes,balance` (:281) |
  | `worker-sim` | :299 | 4 GB |
  | `worker-sim-interactivo` | :320 | — |
  | `worker-auditoria` | :346 | — |
  | `worker-ml` | :368 | perfil `ml`; las colas vienen del CMD de `Dockerfile.prod` |
  | `flower` | :392 | perfil `monitoreo` |
  | `beat` | :417 | — |
  | `martin` | :439 | — |
  | `frontend-hub` | :462 | — |
  | `caddy` | :488 | 80/443 |
  | `grafana` | :517 | — |
  | `uptime-kuma` | :554 | — |

- `DATABASE_URL: postgresql://${POSTGRES_USER:-aquality_app}:${POSTGRES_PASSWORD:?...}@postgres:5432/...` (:41): el mismo usuario que crea la base, que es superusuario (H-05).
- PostgreSQL no configura `max_connections` (`grep` sin resultados), así que vale el de la imagen.

### G-BAS-13.3 · Dockerfiles

- **`Dockerfile`** (desarrollo): `python:3.14-slim-trixie` (:7). Instala `requirements-dev.lock` con hashes y el índice de torch CPU, más gcc (para WNTR). Usuario `appuser` 1000. Uvicorn con `--timeout-keep-alive 75`.
- **`Dockerfile.prod`:** base `python:3.14-slim-trixie` (:25). Etapas:
  - `deps`: `requirements-api.lock`;
  - `api`: uvicorn `--workers 2 --proxy-headers --timeout-keep-alive 75`, con HEALTHCHECK;
  - `worker-ml`: `requirements-worker-ml.lock`, CMD `"--queues=ml"`;
  - `predeterminada`.
- **`frontend/aquality-web/Dockerfile`:** `node:24.23.0-alpine` (:3), salida standalone, puerto 3002, usuario `nextjs`.

### G-BAS-13.4 · Caddy

- **`Caddyfile`:**
  - matcher `@api` (`/api/*`, `/health`, `/docs`, `/redoc`, `/openapi.json`) en :40, con `reverse_proxy` y keepalive de 60 s (:42-55);
  - `handle_path /tiles/*` con `forward_auth ... uri /api/v1/auth/teselas` (:61-66);
  - frontend (:68-70); `import admin/*.caddy` (:73).
- **`Caddyfile.dev`:** `app.local → localhost:8085` y `api.local → localhost:8000`. Está obsoleto (H-12).
- **Para un endpoint nuevo** (por ejemplo MCP por HTTP bajo `/api/v1/mcp`): el matcher `/api/*` ya lo cubre. Si fuera un proceso aparte con otra ruta, hay que añadir un matcher.

### G-BAS-13.5 · `.env.example` (solo nombres, sin valores)

- **Definidas:** `APP_ENV`, `TZ`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_MINUTOS`, `REFRESH_TOKEN_DIAS`, `LOGIN_MAX_FALLOS`, `LOGIN_BLOQUEO_MINUTOS`, `ALMACEN_TIPO`, `CELERY_MAX_REENTREGAS`, `CELERY_MAX_MEMORIA_HIJO_KB`, `CELERY_MAX_TAREAS_HIJO`, `REDIS_URL`, `MUNICIPIOS`, `INP_DIR`, `INP_BACKUP_DIR`, `CALIBRATION_TMP_DIR`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`, `DOMAIN`, `CORS_ORIGINS`, `NEXT_PUBLIC_API_URL`, `IMAGE_REGISTRY`, `VERSION`, `PUBLIC_URL`, `ADMIN_INICIAL_USUARIO`, `ADMIN_INICIAL_PASSWORD`, `INICIALIZAR_REDES`, `ML_HABILITADO`, `PARTICIONES_MESES_ADELANTE`, `RETENCION_*`.
- **Comentadas:** `ALMACEN_S3_*`, `ALMACEN_AZURE_*`, `ALMACEN_BLOQUEO`, `ALMACEN_RETENCION_DIAS`, `FLOWER_BASIC_AUTH`, `GRAFANA_ROOT_URL`, `TELEGRAM_*`, `ALERT_SMTP_*`, `RESPALDO_*`, `AWS_*`, `VISITA_ENLACE_DIAS`, `ADMIN_INICIAL_EMAIL`, `INIT_FORZAR_MIGRACION`, `MARTIN_IMAGE`, `CADDY_HTTP(S)_PORT`, `PUERTO_*`, `GRAFANA_ADMIN_HASH`, `KUMA_*`.
- Las variables nuevas (proveedor del modelo, URL del modelo local, timeouts) deben añadirse aquí y a `x-entorno-backend` (:40-84).
- El encabezado del archivo dice "v9.0.0" (H-14).

---

## G-BAS-14 · Skills (`.agents/skills`) y reglas (`.agents/rules`)

`AGENTS.md`:9-11 manda leer el `SKILL.md` que corresponda. Una línea por skill:

| Skill | Para qué |
|---|---|
| async-python-patterns | Patrones asyncio. **Cuidado:** el backend es síncrono |
| brainstorming | Explorar opciones antes de diseñar |
| changelog-generator | Redactar el changelog desde los commits |
| docker-expert | Dockerfiles y compose |
| e2e-testing-patterns | Diseño de pruebas E2E |
| error-handling-patterns | Manejo de errores |
| fastapi-python | FastAPI. **Choca:** recomienda asyncpg y `HTTPException`; aquí son psycopg síncrono y `ErrorDeDominio` |
| full-stack-orchestration-full-stack-feature | Orquestar una funcionalidad de punta a punta |
| github-actions-templates | Plantillas de workflows |
| impeccable | Calidad de interfaz |
| interface-design | Diseño de interfaz |
| ml-pipeline-workflow | Flujos de ML |
| nextjs-app-router-patterns | App Router. **Choca:** habla de Next 14+; aquí es Next 16 y hay que leer `node_modules/next/dist/docs/` |
| playwright-skill | Playwright |
| postgres-best-practices | PostgreSQL |
| python-performance-optimization | Rendimiento en Python |
| systematic-debugging | Depuración metódica |
| vercel-react-best-practices | React/Next |
| web-design-guidelines | Pautas web |

`skills-lock.json` fija las versiones de las skills. **Regla:** donde una skill choque con el repositorio, PLAN_MAESTRO o DESIGN.md, manda el repositorio.

`.agents/rules/aquality.md` (28 líneas): manda el plan, más las reglas de frontend resumidas en G-BAS-10.1.

---

## G-BAS-15 · Reglas de `AGENTS.md` y PLAN_MAESTRO §1 (sin las fases)

**`AGENTS.md`** (17 líneas):
- Leer PLAN_MAESTRO antes de cualquier tarea; "la siguiente fase" es la primera `pendiente` (:3).
- Leer la skill que corresponda (:9-11).
- No reconstruir Docker al tocar el frontend (:17).

**PLAN_MAESTRO §1.1 · Arquitectura** (`docs/proximos-pasos/PLAN_MAESTRO.md`:30-43):
- SQLAlchemy Core síncrono con `text()` y diccionario; sin ORM; sin f-strings con datos del usuario.
- `require_role` en todo endpoint no público. Los públicos están cerrados en lista (G-BAS-09).
- `/auth/refresh` y `/auth/logout` se autentican con la cookie de refresh.
- Cero datos inventados; DESIGN.md estricto.
- `red_activa.inp` solo cambia por aprobación humana.
- Migraciones solo con Alembic, sin tocar `sql/`; el init aplica `upgrade head`.

**§1.2 · Decisiones de producto:**
- Sin WASM ni PWA; nombres de dominio en español; tres destinos de despliegue con las mismas imágenes; redes de demostración.
- **IA:** el motor decide. Firmar, aprobar el modelo, avalar reglas y actuar sobre equipos exigen persona, reautenticación y bitácora. Ningún dato personal de suscriptores va al modelo. El proveedor queda abierto y todo debe funcionar sin Internet. No se publican cifras sin medir.
- Telecontrol muestra "Orden registrada".

**§1.3 · Forma de trabajo:**
- Ramas `fase/FNN-...`, desde `origin/main` tras M2, con un PR que fusiona el usuario.
- Commits en español con la forma `tipo(ámbito): resumen`, sin identificadores de modelos de IA.
- Los archivos del frontend con CRLF se conservan en CRLF.
- Antes de cerrar una fase deben estar en verde pytest, `npm run lint/build/test`, el E2E y el hash de `red_activa.inp`.

**§1.4 · Entorno local** (:140-160):
- PostgreSQL en 5433 y Valkey en 6379.
- `uvicorn api.main:app` con `PYTHONPATH=src:.`.
- Worker con las colas `celery,general,simulacion_batch,simulacion_interactiva,simulacion,ml,auditoria`.
- `APP_ENV=test` para pytest.
- `pip install --require-hashes --no-deps -r requirements-dev.lock --extra-index-url https://download.pytorch.org/whl/cpu`.

**§1.5 · Estándar de código** (:116-138):
- Capas; mypy en los módulos nuevos o tocados; ruff.
- Nada de `print`; nada de `except: pass`.
- RFC 9457; docstrings en español; una prueba por cambio; la cobertura no baja.
- Frontend con hooks; WCAG 2.1 AA con axe.
- Un ADR por decisión.

---

## G-BAS-16 · Dependencias Python

- **Fuentes con rangos:** `requirements-core.txt`, `requirements-sim.txt`, `requirements-ml.txt` y `requirements-dev.txt`. `requirements.txt` los agrega.
- **Locks** generados con `scripts/bloquear_dependencias.sh`: `uv pip compile --generate-hashes --universal --python-version 3.14`, con `--upgrade` opcional.

  | Lock | Contenido | Quién lo instala |
  |---|---|---|
  | `requirements-api.lock` | core + sim | Imagen `api` de `Dockerfile.prod` (también los workers que usan `x-imagen-api`) |
  | `requirements-worker-ml.lock` | core + sim + ml, restringido por api.lock | Etapa `worker-ml` |
  | `requirements-dev.lock` | todo + dev (torch CPU, neuralforecast, pytest, ruff, mypy…) | `Dockerfile` de desarrollo y el CI |

- **Instalación:** siempre `pip install --require-hashes --no-deps -r <lock>` (PLAN §1.4).
- **Para añadir un paquete** (por ejemplo un SDK MCP o un cliente HTTP del modelo):
  1. Añadirlo al `requirements-*.txt` que corresponda (core si lo usa la api).
  2. Regenerar con el script.
  3. Comprobar que la imagen api siga por debajo de 1 GB (`docker-validation`).
  4. Registrar la licencia en `THIRD_PARTY_NOTICES.md`.
- El código usa sintaxis de Python 3.14 (PEP 758, `except TypeError, ValueError:` en [AQUALITY] src/core/tareas.py:83 y :339): no se puede bajar de versión.

---

## Hallazgos para 11-HALLAZGOS

| ID | Hallazgo | Fuente | Relación con el roadmap |
|---|---|---|---|
| H-01 | Calibración y telecontrol se aprueban sin reautenticación | [AQUALITY] src/api/services/calibracion.py:454; src/api/services/telecontrol.py:153 | Coincide con `R-BRE-03` / E0.1 |
| H-02 | `routers/ia.py` hace SQL en el router y usa `HTTPException` | [AQUALITY] src/api/routers/ia.py:23-35 | Contra ADR 0009; deuda menor |
| H-03 | El docstring de `rls.py` cita `contexto_sistema=True`, que no existe; el mecanismo real es `TAREAS_SISTEMA` | [AQUALITY] src/api/core/rls.py:29; src/core/celery_app.py:235 | Documentación interna |
| H-04 | El docstring de 0016 dice que los códigos de red son únicos "por organización"; el ADR 0016 dice que son globales | [AQUALITY] alembic/versions/0016_organizaciones_rls.py:14 | Menor |
| H-05 | **La app se conecta como superusuario** (`POSTGRES_USER` de la imagen). En modo sistema (`role none`) no la frena ningún REVOKE y puede hacer TRUNCATE o `DISABLE TRIGGER`. `bitacora.registrar` escribe en modo sistema | [EJECUTADO](evidencia/base/02_rls_inmutabilidad.out.txt); [AQUALITY] docker-compose.prod.yml:41, :132; src/api/core/bitacora.py:82-113 | Debilita E0.2 y el contrato 3: el disparador protege frente a errores de la aplicación, pero no frente al dueño del esquema. La detección real la da el encadenado SHA-256. Pregunta para el usuario/ingeniero: ¿separar el usuario de migraciones del de la aplicación? |
| H-06 | **`aq_otorgar_rls()` vuelve a conceder UPDATE/DELETE en todas las tablas en cada arranque.** Un `REVOKE` en la migración 0021 sobre `bitacora_accesos` o `registro_agente` se pierde al reiniciar. El patrón existente es un REVOKE posterior en `preparar_rls`, o bien `CREATE OR REPLACE FUNCTION aq_otorgar_rls()` con una lista de exclusión | [AQUALITY] alembic/versions/0016_organizaciones_rls.py:155-182; src/scripts/migraciones.py:148-160 (:157) | **Corrige** el contrato 3 del brief ("quitar UPDATE/DELETE al rol" no basta con un REVOKE en la migración) y precisa `R-EST-03.03` |
| H-07 | Los disparadores `FOR EACH ROW` no cubren TRUNCATE: verificado que TRUNCATE vacía `avales_reglas` pese a su disparador. Para `registro_agente` y `bitacora_accesos` hace falta además `BEFORE TRUNCATE ... FOR EACH STATEMENT` | [EJECUTADO](evidencia/base/02_rls_inmutabilidad.out.txt) | Completa E0.2 y el contrato 3 |
| H-08 | La plantilla mako lanza `NotImplementedError` en el downgrade, pero 0015-0020 sí implementan downgrade | `alembic/script.py.mako`; 0015-0020 | Convención ambigua; E0 debe elegir (se recomienda implementarlo) |
| H-09 | `components.json` apunta a `src/app/globals.css`, pero el archivo real es `src/styles/globals.css` | `frontend/aquality-web/components.json` | Rompe `npx shadcn add` |
| H-10 | Conviven `package-lock.json` y `pnpm-lock.yaml` | `frontend/aquality-web/` | Se usa npm |
| H-11 | WCAG 2.1 AA (PLAN §1.5) frente a 2.2 AA (DESIGN.md:255 y CI) | — | Unificar en 2.2 |
| H-12 | `Caddyfile.dev` apunta a `localhost:8085`, el nginx de gerencia que ya no existe | `Caddyfile.dev` | Obsoleto |
| H-13 | Desarrollo usa `-A src.core.celery_app` y producción `core.celery_app`; el worker ML de desarrollo no tiene perfil | [AQUALITY] docker-compose.yml:124, :281 | Inconsistencia |
| H-14 | `.env.example` dice "Aquality v9.0.0" | `.env.example` | Cosmético |
| H-15 | **`src/api/services/telemetria_ingesta.py` ya existe** (F10b: `ingerir` :25, `fusion` :87) y el router la usa en `POST /api/v1/telemetria/ingesta` con `require_role(["admin","ingeniero"])` | [AQUALITY] src/api/routers/telemetria.py:39, :106-110 | **Contradice** el contrato 6 del brief, que la presenta como paquete nuevo de ING. ING debe **extenderla**, no crearla; aceptar una cuenta de servicio con `telemetria:escribir` exige cambiar la dependencia de ese endpoint |
| H-16 | `token_de_request` ya acepta `Authorization: Bearer`, pero `usuario_desde_token` exige un JWT con `sid` y sesión en Redis. La cuenta de servicio necesita una rama propia. También hay que añadir sus rutas a `RUTAS_PUBLICAS` en la prueba F02 si alguna queda fuera de `require_role` | [AQUALITY] src/api/core/security.py:369, :380-432; tests/test_f02_seguridad_acceso.py:34-48 | Precisa el contrato 1 |
| H-17 | No hay `statement_timeout`. Pool de 20+10 por proceso × 2 workers de uvicorn + workers de Celery, con `max_connections` sin configurar → riesgo de agotar conexiones `[ESTIMACIÓN]` | [AQUALITY] src/api/core/database.py:54-60 | Coincide con `R-EST-03.07` / E0.6 |
| H-18 | `worker-general` consume las colas `alertas`, `reportes` y `balance`, que no aparecen en `TASK_ROUTES` | [AQUALITY] docker-compose.prod.yml:281; src/core/celery_app.py:82-107 | Menor |
| H-19 | Los mensajes de `reautenticar` hablan de "firma"; reutilizarlos para aprobar calibración o telecontrol da textos equivocados | [AQUALITY] src/api/services/firma.py:300, :306 | E0 decide: parámetro de motivo o función hermana con la misma clave Redis |
| H-20 | El comentario de `aq_otorgar_rls` dice que también la llama "la tarea de particiones", pero en `src/` solo la llama `scripts/migraciones.py` | [AQUALITY] alembic/versions/0016_organizaciones_rls.py:153-154; `grep -rn aq_otorgar_rls src/` | `[NO VERIFICADO]` cómo reciben los permisos las particiones nuevas (no se ejecutó la tarea de particiones) |
| H-21 | Las skills `fastapi-python` y `nextjs-app-router-patterns` contradicen los patrones del repositorio | G-BAS-14 | Manda el repositorio |

**Quedó `[NO VERIFICADO]`:**
- **CI en verde.** Causa: Actions no corre (según el coordinador). Haría falta una ejecución en GitHub o en local con `act`.
- **pytest, Vitest y E2E en verde en `f9e802d`.** Causa: no se ejecutaron por tiempo. Haría falta la copia del spike con Postgres, Valkey y las dependencias de `requirements-dev.lock`.
- **Object Lock en Azure.** Causa: el propio ADR 0015 dice que no se probó con Azurite.
- **Licencias del corpus**, salvo EPANET y WNTR (lo dice el README del corpus).
- **Licencias de los paquetes**, salvo los cinco instalados en el venv del spike.

**Preguntas:**
- **Para el usuario y el ingeniero:** ¿se acepta separar el usuario PostgreSQL de migraciones (dueño) del de la aplicación (no dueño y sin superusuario)? Es lo único que hace robusta la inmutabilidad (H-05).
- **Para el coordinador:** ¿el contrato 6 se corrige para que ING extienda `telemetria_ingesta.py` (H-15)?

---

## Versiones usadas

| Paquete / imagen | Versión exacta | Licencia | Fuente |
|---|---|---|---|
| fastapi | 0.165.1 | [NO VERIFICADO] | requirements-api.lock:552 |
| starlette | 1.10.0 | [NO VERIFICADO] | requirements-api.lock:1948 |
| pydantic | 2.14.4 | [NO VERIFICADO] | requirements-api.lock:1460 |
| uvicorn | 0.55.0 | [NO VERIFICADO] | requirements-api.lock:2043 |
| sqlalchemy | 2.1.9 | MIT [EJECUTADO](evidencia/base/03_licencias_venv.out.txt) | requirements-api.lock:1872 |
| psycopg | 3.3.9 | LGPL-3.0-only [EJECUTADO](evidencia/base/03_licencias_venv.out.txt) | requirements-api.lock:1384 |
| psycopg-binary | 3.3.9 | LGPL-3.0-only [EJECUTADO](evidencia/base/03_licencias_venv.out.txt) | requirements-api.lock:1388 |
| alembic | 1.20.1 | MIT [EJECUTADO](evidencia/base/03_licencias_venv.out.txt) | requirements-api.lock:3 |
| python-dotenv | 1.2.4 | BSD-3-Clause [EJECUTADO](evidencia/base/03_licencias_venv.out.txt) | requirements-api.lock:1688 |
| celery | 5.7.0 | [NO VERIFICADO] | requirements-api.lock:100 |
| kombu | 5.7.0 | [NO VERIFICADO] | requirements-api.lock:914 |
| redis (cliente) | 8.2.0 | [NO VERIFICADO] | requirements-api.lock:1782 |
| pyjwt | 2.15.1 | [NO VERIFICADO] | requirements-api.lock:1613 |
| bcrypt | 5.1.0 | [NO VERIFICADO] | requirements-api.lock:40 |
| structlog | 26.1.0 | [NO VERIFICADO] | requirements-api.lock:1952 |
| wntr | 1.5.0 | [NO VERIFICADO] (BSD según tests/corpus/README.md, no comprobado en el paquete) | requirements-api.lock:2339 |
| pandas | 2.3.3 | [NO VERIFICADO] | requirements-api.lock:1230 |
| numpy | 2.5.5 | [NO VERIFICADO] | requirements-api.lock:1146 |
| scipy | 1.18.1 | [NO VERIFICADO] | requirements-api.lock:1803 |
| networkx | 3.7 | [NO VERIFICADO] | requirements-api.lock:1140 |
| pyproj | 3.8.0 | [NO VERIFICADO] | requirements-api.lock:1623 |
| boto3 | 1.44.19 | [NO VERIFICADO] | requirements-api.lock:90 |
| azure-storage-blob | 12.31.1 | [NO VERIFICADO] | requirements-api.lock:36 |
| azure-identity | 1.27.1 | [NO VERIFICADO] | requirements-api.lock:32 |
| reportlab | 5.1.3 | [NO VERIFICADO] | requirements-api.lock:1788 |
| pytest | 9.2.0 | [NO VERIFICADO] | requirements-dev.lock:3197 |
| pytest-cov | 7.1.0 | [NO VERIFICADO] | requirements-dev.lock:3203 |
| ruff | 0.17.6 | [NO VERIFICADO] | requirements-dev.lock:3514 |
| mypy | 2.4.1 | [NO VERIFICADO] | requirements-dev.lock:2259 |
| pre-commit | 4.7.0 | [NO VERIFICADO] | requirements-dev.lock:2657 |
| torch (CPU) | 2.15.0 | [NO VERIFICADO] | requirements-dev.lock:3801 |
| neuralforecast | 3.4.0 | [NO VERIFICADO] | requirements-dev.lock:2334 |
| stumpy | 1.14.1 | [NO VERIFICADO] | requirements-dev.lock:3777 |
| next | 16.2.6 | [NO VERIFICADO] | frontend/aquality-web/package-lock.json:10056 |
| react / react-dom | 19.2.4 | [NO VERIFICADO] | package-lock.json:11057 / :11066 |
| @tanstack/react-query | 5.100.14 | [NO VERIFICADO] | package-lock.json:3938 |
| zustand | 5.0.14 | [NO VERIFICADO] | package-lock.json:13872 |
| @base-ui/react | 1.5.0 | [NO VERIFICADO] | package-lock.json:515 |
| shadcn | 4.8.2 | [NO VERIFICADO] | package-lock.json:11656 |
| tailwindcss | 4.3.0 | [NO VERIFICADO] | package-lock.json:12416 |
| axios | 1.16.1 | [NO VERIFICADO] | package-lock.json:5475 |
| maplibre-gl | 5.24.0 | [NO VERIFICADO] | package-lock.json:9747 |
| echarts | 6.1.0 | [NO VERIFICADO] | package-lock.json:6398 |
| framer-motion | 12.40.0 | [NO VERIFICADO] | package-lock.json:7673 |
| typescript | 5.9.3 | [NO VERIFICADO] | package-lock.json:12885 |
| eslint | 9.39.4 | [NO VERIFICADO] | package-lock.json:6781 |
| vitest | 3.2.7 | [NO VERIFICADO] | package-lock.json:13285 |
| @playwright/test | 1.60.0 | [NO VERIFICADO] | package-lock.json:2802 |
| Python (imagen) | `python:3.14-slim-trixie` (el spike usó 3.14.6) | PSF [NO VERIFICADO] | Dockerfile:7; Dockerfile.prod:25 |
| Node (imagen) | `node:24.23.0-alpine` | [NO VERIFICADO] | frontend/aquality-web/Dockerfile:3 |
| PostgreSQL + PostGIS | `postgis/postgis:18-3.6@sha256:4a43e3c3…` (servidor 18.6, PostGIS 3.6.4 en el spike) | [NO VERIFICADO] | docker-compose.yml:9; docker-compose.prod.yml:128; [EJECUTADO](evidencia/base/02_rls_inmutabilidad.out.txt) |
| Valkey | `9.0.8-alpine@sha256:139d21c9…` | [NO VERIFICADO] | docker-compose.yml:41; docker-compose.prod.yml:169 |
| Redis (matriz CI) | `7.4.12-alpine` | [NO VERIFICADO] | .github/workflows/ci.yml:35 |
| SeaweedFS | `4.56@sha256:01e431db…` | [NO VERIFICADO] | docker-compose.prod.yml:193 |
| Caddy | `2.11.9-alpine@sha256:003a9780…` | [NO VERIFICADO] | docker-compose.prod.yml:489 |
| Martin | `1.16.1@sha256:59902019…` | [NO VERIFICADO] | docker-compose.yml:389; docker-compose.prod.yml:440 |
| Grafana | `12.4.16@sha256:982fa6bf…` | [NO VERIFICADO] | docker-compose.yml:352; docker-compose.prod.yml:518 |
| Uptime Kuma | `2.5.13@sha256:d4cc60d8…` | [NO VERIFICADO] | docker-compose.prod.yml:555 |
| Azurite (CI) | `3.35.0@sha256:647c63a9…` | [NO VERIFICADO] | .github/workflows/ci.yml:148 |
| Playwright (imagen E2E) | `v1.60.0-noble@sha256:9bd26ad9…` | [NO VERIFICADO] | .github/workflows/ci.yml:320; frontend/aquality-web/e2e/contenedor.sh |
| gitleaks | 8.30.1 | [NO VERIFICADO] | .github/workflows/ci.yml:568; .pre-commit-config.yaml |
| pre-commit-hooks | v6.0.0 | [NO VERIFICADO] | .pre-commit-config.yaml |
