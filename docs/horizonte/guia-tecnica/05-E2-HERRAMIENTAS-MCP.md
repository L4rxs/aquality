# 05 · E2 · Capa de herramientas, servidor MCP y banco de evaluación

| Campo | Valor |
|---|---|
| ID del documento | `05-E2-HERRAMIENTAS-MCP` |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` |
| Estado | borrador para revisión |
| Área | `E2` |
| Roadmap | `R-ETA-02` (§9.4), `R-ARQ-02`, `R-EST-05.01`, `R-EST-05.02`, `R-EST-03.09`, `R-AUT-01`…`R-AUT-04`, `R-PRI-01`…`R-PRI-06` |
| Diseño de referencia | `10-TRANSVERSAL.md` (parte 1) (`G-HER-…`, `G-MCP-…`, `G-REG-…`). El banco `EVA` lo diseña otro documento (`G-EVA-…`) |

Las rutas `evidencia/her-mcp-reg/…` son relativas a la carpeta `docs/horizonte/guia-tecnica/`. Lo que este archivo marca como `[ESTIMACIÓN]` es diseño aún no ejecutado. El código y el SQL que llevan `[EJECUTADO]` vienen de los spikes de HER/MCP/REG.

---

## G-E2-01 · Objetivo y `R-ETA` que cumple

**Objetivo (`R-ETA-02`):** construir el contrato que hace segura cualquier IA posterior, todavía sin modelo de lenguaje. Al cerrar E2 existen:

1. `HER`: las 11 herramientas de `R-ETA-02` y la auxiliar `estado_tarea`, cada una con esquema de entrada y salida, permiso, nivel, versión, idempotencia, procedencia y prueba de contrato (`G-HER-03`…`G-HER-12`).
2. `MCP`: servidor `mcp` 2.3.0 montado en la API en `/mcp/`, con Streamable HTTP sin estado, cuenta de servicio Bearer y RLS por llamada (`G-MCP-01`…`G-MCP-10`).
3. `REG`: tabla `registro_agente`, inmutable y encadenada por hash, con script de verificación (`G-REG-01`…`G-REG-10`).
4. `EVA`: banco y su ejecución en CI con un orquestador de prueba sin modelo (`G-EVA-…`).
5. `response_model` en los endpoints que usan las herramientas (`R-EST-03.09`, `G-E2-06`).

Criterios del roadmap y dónde se verifican: los seis puntos de "Hecho cuando" de `R-ETA-02` se mapean uno a uno en `G-E2-14`.

## G-E2-02 · Prerrequisitos y compuertas

| Prerrequisito | Por qué | Estado en `f9e802d` |
|---|---|---|
| `R-DEC-01` aprobado | Ninguna etapa de agente empieza antes (`R-CON-07`, roadmap §9 "Orden") | Abierto |
| `R-COMP-01` superada | Compuerta de piloto | Abierto |
| E0: tabla `cuentas_servicio`, emisión y revocación de tokens, alcances `herramientas:leer` y `herramientas:calcular` (**cuenta de servicio, ver 03-E0**) | El MCP solo consume la cuenta | No existe |
| E0: reautenticación reutilizable (ver 03-E0) | No se usa en E2. `REG` ya exige `reautenticado=true` en las aprobaciones (E5) | Existe en firma y aval |
| E1/ANA: servicio de balance por sector | `calcular_balance_ipuf` lo envuelve | **No existe** (`G-HER-11`, fila 11) |
| PostGIS en toda base de pruebas | `aq_otorgar_rls()` falla sin `spatial_ref_sys` (`G-REG-06`) | Cumple en CI (`postgis/postgis:18-3.6` en [AQUALITY] `.github/workflows/ci.yml:41`) |
| `R-DEC-04`, `R-DEC-05` | No bloquean E2. `G-MCP-10` documenta las dos opciones de `R-DEC-05` | Abiertas |

## G-E2-03 · Diseño: componentes y conexión con el código actual

```text
cliente MCP (EVA en CI; ORQ en E3)
   │  POST http://api:8000/mcp/   Authorization: Bearer <token de cuenta de servicio>
   ▼
FastAPI (api.main)  ──mount("/mcp")──►  LímiteTasa (Valkey) ─► app Streamable HTTP del SDK (sin estado, JSON)
                                          │  BearerAuthBackend + TokenVerifier(cuentas_servicio)  → 401/403
                                          │  middleware: argumentos no permitidos → isError
                                          ▼
                                     envoltorio por herramienta (src/api/mcp/servidor.py)
                                          │ alcance → organización de la cuenta → revalidar entrada
                                          │ rls.contexto(de_organizacion(org)) en el hilo
                                          │ tiempo máximo / tamaño máximo / inspección de datos personales
                                          │ REG en finally (conexión propia, falla cerrada)
                                          ▼
                     adaptadores HER (src/api/services/herramientas/*)
                        ├─ síncronos: ServicioNormativo, proyectos.resultado, campo.metricas, …
                        └─ tarea: core.tareas.encolar(task_id = uuid5(clave)) ─► Celery (simulacion_interactiva / simulacion_batch)
                                                                                 └─ TareaRastreada → tareas_async (RLS)
```

Puntos de anclaje en el código actual:

- **App y ciclo de vida**: `lifespan` [AQUALITY] `src/api/main.py:49-54`; `include_router` [AQUALITY] `src/api/main.py:113-134`. El montaje está ejecutado con FastAPI 0.165.1 (`G-MCP-03`, [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt)).
- **RLS**: `rls.contexto` y `rls.de_organizacion` [AQUALITY] `src/api/core/rls.py:76`, `:123`; el evento `begin` [AQUALITY] `src/api/core/rls.py:170`.
- **Sesiones**: `SessionLocal` [AQUALITY] `src/api/core/database.py:65`; `sesion_de_sistema` para buscar la cuenta por hash [AQUALITY] `src/api/core/database.py:104`.
- **Tareas**: `encolar` [AQUALITY] `src/core/tareas.py:112-145`; `TareaRastreada` [AQUALITY] `src/core/tareas.py:294`; rutas y límites [AQUALITY] `src/core/celery_app.py:39`, `:82`.
- **Servicios envueltos**: tabla `G-HER-11`, con `ruta:línea` de cada uno.

## G-E2-04 · Archivos a crear y a modificar

**Crear:**

| Ruta | Contenido |
|---|---|
| `src/api/services/herramientas/__init__.py` | `registro` único |
| `src/api/services/herramientas/base.py` | Contrato (`G-HER-03`), basado en [EJECUTADO](evidencia/her-mcp-reg/03_herramientas_base.py) |
| `src/api/services/herramientas/procedencia.py` | `G-HER-04` |
| `src/api/services/herramientas/simular_red.py`, `analizar_cierre.py`, `calcular_banda_confianza.py`, `auditar_proyecto.py`, `consultar_norma.py`, `informe_importacion.py`, `comparar_campo.py`, `series_telemetria.py`, `sugerir_visitas.py`, `verificar_firma.py`, `calcular_balance_ipuf.py`, `estado_tarea.py` | Una herramienta por módulo (`G-HER-12`) |
| `src/api/tasks/herramientas_tasks.py` | Tareas nuevas de solo lectura: `simular_red` y `calcular_banda_confianza` (`G-E2-07`) |
| `src/api/mcp/__init__.py`, `src/api/mcp/servidor.py` | `construir_servidor`, envoltorio y middleware de argumentos, basados en [EJECUTADO](evidencia/her-mcp-reg/05_mcp_servidor.py). Expone `mcp` y `app_mcp` |
| `src/api/mcp/auth.py` | `TokenVerifier` sobre `cuentas_servicio` (`G-MCP-04`), según [EJECUTADO](evidencia/her-mcp-reg/06_cuentas_servicio.py) |
| `src/api/mcp/limite_tasa.py` | Envoltorio ASGI con contador en Valkey (`G-MCP-07`) |
| `src/api/services/registro_agente.py` | `registrar_evento(...)` (conexión propia, falla cerrada) y `verificar(db, organizacion_id, ancla=None)` |
| `src/scripts/verificar_registro_agente.py` | Script de punta a punta (`G-REG-08`), basado en [EJECUTADO](evidencia/her-mcp-reg/14_verificar_cadena.py) |
| `src/api/routers/herramientas.py` | Endpoints de `G-E2-06` |
| `src/api/schemas/herramientas.py` y los `response_model` nuevos en `src/api/schemas/` | `G-E2-06` |
| `alembic/versions/0030_registro_agente.py` | `G-E2-05` |
| `tests/test_e2_herramientas_contrato.py`, `tests/test_e2_mcp.py`, `tests/test_e2_rls_herramientas.py`, `tests/test_e2_sin_datos_personales.py`, `tests/test_e2_registro_agente.py`, `tests/golden/herramientas/*.json` | `G-E2-13` |
| `frontend/aquality-web/src/app/(platform)/herramientas/page.tsx`, `frontend/aquality-web/src/features/herramientas/HerramientasPanel.tsx` | `G-E2-08` |

**Modificar:**

| Ruta | Cambio |
|---|---|
| `src/api/main.py` | `lifespan` con `async with mcp.session_manager.run():`; `app.mount("/mcp", LimiteTasa(app_mcp))`; `include_router(herramientas_router, prefix="/api/v1")` |
| `src/scripts/migraciones.py` | En `preparar_rls`, después de `aq_otorgar_rls()` [AQUALITY] `src/scripts/migraciones.py:156-157`: `REVOKE UPDATE, DELETE, TRUNCATE ON registro_agente FROM aquality_rls` y `REVOKE ALL ON registro_agente_cabeza FROM aquality_rls` ([EJECUTADO](evidencia/her-mcp-reg/12_permisos.sql)) |
| `src/core/celery_app.py` | Entradas en `LIMITES` y `TASK_ROUTES` (`G-E2-07`) |
| Routers de `G-E2-06` | `response_model` explícito |
| `requirements-core.txt` (o el `.txt` del que sale `requirements-api.lock`) y el lock regenerado | `mcp==2.3.0` y sus transitivas nuevas (`G-MCP-01`) |
| `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml` | Variables de `G-E2-09` |
| `THIRD_PARTY_NOTICES.md` | `mcp` (MIT), `httpx2`/`httpcore2`/`sse-starlette` (BSD-3-Clause), `jsonschema` (MIT) y las demás transitivas nuevas |

## G-E2-05 · Modelo de datos: tablas, índices, RLS y migraciones

Migración **`0030_registro_agente`**. El cuerpo SQL es el ejecutado en PostgreSQL 18.6: [EJECUTADO](evidencia/her-mcp-reg/11_registro_agente.sql). Columnas y restricciones en `G-REG-02`.

- **Tablas**: `registro_agente` y `registro_agente_cabeza`.
- **Funciones**:
  - `aq_registro_agente_canon(registro_agente)` y `aq_registro_agente_hash(registro_agente)`;
  - `aq_registro_agente_encadenar()` (`SECURITY DEFINER`, `BEFORE INSERT`);
  - `registro_agente_inmutable()` (`BEFORE UPDATE OR DELETE` por fila y `BEFORE TRUNCATE` por sentencia; también protege la cabeza).
  
  El patrón viene de [AQUALITY] `alembic/versions/0010_documentos_firmados.py:79-102`.
- **Índices**: `(organizacion_id, ejecucion_id)`, `(organizacion_id, creado_en)`; `UNIQUE (organizacion_id, secuencia)`; `UNIQUE (hash_fila)`.
- **RLS**:
  - `registro_agente`: `FOR SELECT` y `FOR INSERT TO aquality_rls` con `organizacion_id = (SELECT aq_org_actual())`.
  - `registro_agente_cabeza`: una política cerrada `USING (false) WITH CHECK (false)`. La exige [AQUALITY] `tests/test_f13_organizaciones.py:321-340` ([EJECUTADO](evidencia/her-mcp-reg/13_prueba_reg.out.txt), punto 7).
- **Permisos**: los REVOKE van en `preparar_rls` (`G-E2-04`), porque `aq_otorgar_rls()` vuelve a otorgar UPDATE y DELETE en cada arranque [AQUALITY] `alembic/versions/0016_organizaciones_rls.py:155-181`.
- **Encabezado**: el del repositorio (copyright, docstring con el porqué), `revision = "0030_registro_agente"`, `down_revision = <última de E0/E1>`, como en [AQUALITY] `alembic/versions/0020_presion_baja_alarma.py:17-18`. `downgrade()` lanza `NotImplementedError`, como `0010`.
- **FK a `cuentas_servicio(id)`**: se añade en esta migración si la de E0 ya está aplicada (depende del orden que fije el coordinador). En el spike hubo un stub de `cuentas_servicio` [EJECUTADO](evidencia/her-mcp-reg/10_base_simulada.sql).
- **CI**: el paso "Comparación de esquemas" aplica `upgrade head` sobre la cadena legada estampada y sobre una base nueva, y las compara [AQUALITY] `.github/workflows/ci.yml:105-110`, `src/scripts/comparar_esquemas.py:259-272`. La migración nueva entra en ambas; no hay que tocar `sql/legacy/`.

No hay más tablas en E2. El texto de las preguntas (si se guarda) es de ORQ en E3 (`G-REG-03`).

## G-E2-06 · Contratos de API: endpoints y esquemas Pydantic

### Endpoints nuevos (`src/api/routers/herramientas.py`, prefijo `/api/v1`)

| Método y ruta | Rol | `response_model` | Qué hace |
|---|---|---|---|
| `GET /api/v1/herramientas` | `admin`, `ingeniero` | `list[HerramientaCatalogo]` | `registro.catalogo()` más los JSON schema de entrada y salida ([EJECUTADO](evidencia/her-mcp-reg/07_contrato_her.out.txt), punto 5) |
| `GET /api/v1/herramientas/{nombre}` | `admin`, `ingeniero` | `HerramientaDetalle` | Una herramienta con sus esquemas |
| `GET /api/v1/registro-agente?ejecucion_id=&desde=&hasta=&limite=` | `admin` | `list[EventoRegistro]` | Lectura con RLS (sesión normal) |
| `POST /api/v1/registro-agente/verificar` | `admin` | `VerificacionCadena` | Verifica la cadena **de la organización del usuario**. Usa `sesion_de_sistema` porque la cabeza está cerrada al rol RLS, y filtra por `organizacion_id` del usuario: "cada uso devuelve solo lo suyo" [AQUALITY] `src/api/core/database.py:104-110` |

El rol se exige con `require_role([...])` [AQUALITY] `src/api/core/security.py:472`, como `listar_bloqueos` [AQUALITY] `src/api/routers/auth.py:263`.

Las cuentas de servicio (alta, alcances, revocación) **no** son endpoints de E2: son de E0 (ver 03-E0).

### Esquemas Pydantic nuevos (`src/api/schemas/herramientas.py`)

[ESTIMACIÓN] Campos de diseño. Los nombres de campo vienen del catálogo ya ejecutado:

- `HerramientaCatalogo`: `nombre`, `version`, `alcance`, `nivel`, `modo`, `solo_lectura`, `requiere_aprobacion`.
- `HerramientaDetalle`: lo anterior más `titulo`, `descripcion`, `esquema_entrada: dict`, `esquema_salida: dict`.
- `EventoRegistro`: las columnas de `G-REG-02` salvo `organizacion_id`.
- `VerificacionCadena`: `organizacion_id`, `filas`, `integra: bool`, `fallos: list[str]`, `cabeza_secuencia`, `verificado_en`.

### `response_model` que falta en los endpoints que usan las herramientas (`R-EST-03.09`)

El roadmap cuenta "unos 76 endpoints sin `response_model`". En `f9e802d` hay 76 `response_model=None` explícitos y 12 `response_model=dict` (`grep -rn "response_model=None" src/api/routers | wc -l` y lo mismo con `dict`). E2 tipa **los que corresponden a una herramienta**. Las herramientas no llaman a los endpoints, pero comparten los datos; tiparlos fija el mismo contrato para la web y para el agente.

| Endpoint (ruta completa) | Archivo:línea | Hoy | Herramienta |
|---|---|---|---|
| `POST /api/v1/escenarios/cierre` | [AQUALITY] `src/api/routers/scenarios.py:161-166` | `response_model=None` | `analizar_cierre` |
| `GET /api/v1/red/confianza/resumen` | [AQUALITY] `src/api/routers/red.py:56` | `response_model=dict` | `calcular_banda_confianza` |
| `POST /api/v1/red/confianza/recalcular` | [AQUALITY] `src/api/routers/red.py:69` | `response_model=dict`; además encola con `send_task` directo ([AQUALITY] `src/api/routers/red.py:81`) | `calcular_banda_confianza` |
| `POST /redes/{red_id}/simulate` | [AQUALITY] `src/api/routers/simulaciones.py:18` | `Message`; encola con `apply_async` ([AQUALITY] `src/api/routers/simulaciones.py:35`) | `simular_red` |
| `GET /simulations/{sim_id}/resultados` | [AQUALITY] `src/api/routers/simulaciones.py:58` | sin `response_model` | `simular_red` |
| `GET /api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}` | [AQUALITY] `src/api/routers/auditoria.py:211` | `None` | `auditar_proyecto` |
| `GET /api/v1/auditoria/reglas` | [AQUALITY] `src/api/routers/auditoria.py:277` | `None` | `consultar_norma` |
| `GET /api/v1/auditoria/verificar/{huella}` | [AQUALITY] `src/api/routers/auditoria.py:320` | `None` | `verificar_firma` |
| `GET /api/v1/redes/importaciones/{importacion_id}` | [AQUALITY] `src/api/routers/redes.py:45` | `None` | `informe_importacion` |
| `GET /api/v1/campo/metricas` | [AQUALITY] `src/api/routers/campo.py:179` | sin `response_model` | `comparar_campo` |
| `GET /api/v1/telemetria/fusion/{nodo_id}` | [AQUALITY] `src/api/routers/telemetria.py:125` | `None` | `series_telemetria` |
| `GET /api/v1/telemetria/sensores` | [AQUALITY] `src/api/routers/telemetria.py:136` | `None` | `series_telemetria` |
| `GET /api/v1/visitas/sugerencias` | [AQUALITY] `src/api/routers/visitas.py:47` | `None` | `sugerir_visitas` |
| `GET /api/v1/balance/ianc` | [AQUALITY] `src/api/routers/balance.py:21` | `None` | `calcular_balance_ipuf` |
| `GET /api/v1/tareas/{task_id}` | [AQUALITY] `src/api/routers/tareas.py:17` | sin `response_model` | `estado_tarea` |

Prefijos verificados:

- `/escenarios` [AQUALITY] `src/api/routers/scenarios.py:42`, `/red` [AQUALITY] `src/api/routers/red.py:25`, `/auditoria` [AQUALITY] `src/api/routers/auditoria.py:35`, `/redes` [AQUALITY] `src/api/routers/redes.py:23`, `/campo` [AQUALITY] `src/api/routers/campo.py:22` y `/visitas` [AQUALITY] `src/api/routers/visitas.py:38`, todos montados con `prefix="/api/v1"` [AQUALITY] `src/api/main.py:113-134`.
- `/api/v1/telemetria` [AQUALITY] `src/api/routers/telemetria.py:45` y `/api/v1/balance` [AQUALITY] `src/api/routers/balance.py:18` ya traen el prefijo completo.
- `simulaciones` se monta sin prefijo [AQUALITY] `src/api/main.py:113`.

Regla para tipar: el modelo describe **exactamente** lo que el endpoint devuelve hoy, porque la web ya lo consume. No se quitan campos en E2. La prueba de contrato compara el `openapi.json` antes y después en esos 15 endpoints. Que `red.py:81` y `simulaciones.py:35` encolen sin `encolar` se anota (`G-E2-15`) pero no se cambia en E2, salvo que la herramienta lo necesite: las herramientas usan siempre `encolar`.

### Contrato MCP (no es HTTP de la API)

`POST /mcp/` con JSON-RPC del protocolo 2026-07-28. Los métodos que se usan son `tools/list` y `tools/call`. Esquemas en `G-HER-12`; errores en `G-MCP-08`. `POST /mcp` sin barra da 307 [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt).

## G-E2-07 · Tareas Celery y colas

- **Tareas nuevas** en `src/api/tasks/herramientas_tasks.py`, ambas `TareaRastreada` y de solo lectura:
  - `api.tasks.herramientas_tasks.simular_red(red_id, hora, duracion_horas, presion_minima_mca)`: copia el modelo activo a un directorio temporal, corre `run_simulation` y `extract_results` y devuelve el resumen de `G-HER-12`. No escribe resultados en la base. Se ejecuta bajo `pg_advisory_xact_lock('inp_lock_'||codigo)` mientras copia el `.inp`, como hace `analizar_cierre` [AQUALITY] `src/api/tasks/scenarios.py:424`.
  - `api.tasks.herramientas_tasks.calcular_banda_confianza(red_id, hora_objetivo, muestras)`: `calcular_banda_montecarlo` sobre una copia, sin `guardar_banda`.
- **Rutas** (`TASK_ROUTES`, [AQUALITY] `src/core/celery_app.py:82`) por nombre exacto, sin comodín, porque van a colas distintas:
  - `"api.tasks.herramientas_tasks.simular_red": {"queue": QUEUE_SIM_INTERACTIVA}`
  - `"api.tasks.herramientas_tasks.calcular_banda_confianza": {"queue": QUEUE_SIM_BATCH}` (el Monte Carlo corre en el worker de baja prioridad, como la confianza actual: comentario F24d en [AQUALITY] `docker-compose.prod.yml:296-299`).
- **Límites** (`LIMITES`, [AQUALITY] `src/core/celery_app.py:39`): `simular_red` con (240, 300), igual que `simular_red_interactiva` [AQUALITY] `src/core/celery_app.py:42`; `calcular_banda_confianza` con (270, 300), igual que `recalcular_confianza_task`.
- **`analizar_cierre`**: se reutiliza la tarea existente sin cambios.
- **Cola `agentes`**: **no** se crea en E2. Es del orquestador (contrato 4 del brief, E3, `G-ORQ-…`). Las herramientas corren donde ya corre su cálculo.
- **Workers**: sin cambios. `worker-sim-interactivo` y `worker-sim` ya escuchan esas colas [AQUALITY] `docker-compose.prod.yml:299-345`.

## G-E2-08 · Pantallas del frontend

E2 no tiene asistente ni chat; eso es E3. Se añade una sola pantalla de administración, con el patrón de las existentes (página que carga dinámicamente un panel de `features/`, como [AQUALITY] `frontend/aquality-web/src/app/(platform)/accesos/page.tsx`):

- `(platform)/herramientas`: solo `admin` e `ingeniero`.
  - **Catálogo**: nombre, versión, nivel, alcance, modo, y los esquemas de entrada y salida en una vista plegable.
  - **Registro de agentes** (solo `admin`): eventos por ejecución, sin textos.
  - **Botón "Verificar cadena"** (solo `admin`): llama a `POST /api/v1/registro-agente/verificar` y muestra el resultado.
- [ESTIMACIÓN] Diseño. Las pruebas son Vitest del panel (`make test-frontend`) y una prueba e2e de que la página carga con un admin (`e2e/contenedor.sh`).

## G-E2-09 · Configuración y variables de entorno (sin secretos)

| Variable | Valor por defecto | Uso |
|---|---|---|
| `MCP_HABILITADO` | `true` | Si es `false`, no se monta `/mcp/` (el `lifespan` no arranca el gestor) |
| `MCP_HOSTS_PERMITIDOS` | `api:8000,app:8000,127.0.0.1:*` | `TransportSecuritySettings.allowed_hosts` (`G-MCP-09`). En desarrollo el servicio se llama `app` [AQUALITY] `docker-compose.yml:81`; en producción, `api` [AQUALITY] `docker-compose.prod.yml:246` |
| `MCP_MAX_CUERPO_BYTES` | `262144` | `max_request_body_size` ([EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt) con 256 KiB) |
| `MCP_LLAMADAS_POR_MINUTO` | `60` [ESTIMACIÓN] | Tasa por cuenta de servicio (`G-MCP-07`) |
| `MCP_TIEMPO_MAX_SINCRONA_S` | `30` | Envoltorio (`G-MCP-07`) |
| `HERRAMIENTAS_MAX_BYTES_SALIDA` | `64000` | Tope por defecto de la salida |
| `MCP_EMISOR_INTERNO` | `http://api.interno` | `AuthSettings.issuer_url`, obligatorio en el SDK aunque no se use OAuth (`G-MCP-04`) |

Se añaden a `x-entorno-backend` [AQUALITY] `docker-compose.prod.yml:40` y a `.env.example`. **Ningún token de cuenta de servicio va en variables ni en el repositorio** (`R-PRI-06`): los emite E0 y los guarda quien los usa (ORQ en E3; el job de `EVA` en CI usa una cuenta creada por la propia prueba).

## G-E2-10 · Cambios en Compose y en CI

**Compose**:

- **No hay servicio nuevo ni puerto nuevo**: el MCP va montado en `api` (`G-MCP-03`).
- Solo se añaden las variables de `G-E2-09`.
- El puerto de `api` sigue atado a `127.0.0.1` [AQUALITY] `docker-compose.prod.yml:257-258`, y Caddy solo enruta `/api/*`, `/health` y la documentación [AQUALITY] `Caddyfile:40-42`, de modo que `/mcp/` no queda expuesto.
- **Verificación**: `make compose-config` [AQUALITY] `Makefile:46-48`.

**SI R-DEC-05 = servidor del operador**: nada más. Los clientes (EVA en CI, ORQ en E3) usan `http://api:8000/mcp/` en la red de Compose.

**SI R-DEC-05 = nube**: igual. Se comprueba además que el balanceador o ingreso de la nube no publique `/mcp/` (la regla la define `G-DES-…`).

**CI** (`.github/workflows/ci.yml`, job `backend-tests` [AQUALITY] `.github/workflows/ci.yml:24`):

- Las pruebas nuevas de `G-E2-13` entran solas en `python -m pytest tests/` [AQUALITY] `.github/workflows/ci.yml:194`, con la base PostGIS del job [AQUALITY] `.github/workflows/ci.yml:41`.
- `python -m scripts.inicializar_plataforma` [AQUALITY] `.github/workflows/ci.yml:118` corre las migraciones y `preparar_rls`, con lo que el REVOKE se ejercita en CI.
- **Paso nuevo** "Verificar cadena del registro de agentes": `python -m scripts.verificar_registro_agente` después de pytest. Debe salir con código 0.
- El job de `EVA` (banco con inspect_ai y orquestador de prueba sin modelo) lo define `G-EVA-…`. Necesita el servicio `api` levantado o la app ASGI en proceso, más una cuenta de servicio de prueba.

## G-E2-11 · Seguridad (IEC 62443)

**Zonas y conductos.** El servidor MCP vive en la zona de Aquality (niveles 4–5, roadmap §7.2, diagrama `R-ARQ-02.02`). E2 **no** añade conductos: los clientes MCP son procesos de la misma zona (EVA en CI; ORQ en E3) por la red interna de Compose. No hay ninguna ruta hacia la OT (`R-AUT-04`). Un cliente MCP externo sería un conducto nuevo y queda fuera de E2.

**SL objetivo**: lo fija el análisis de E0/DES (`G-E0-…`, `G-DES-…`). Este documento no fija un SL [NO VERIFICADO]; aquí solo se mapean controles.

| Requisito fundamental | Control en E2 | Evidencia |
|---|---|---|
| FR1 Identificación y autenticación | Cuenta de servicio Bearer, hash SHA-256 en base, comparación en tiempo constante; 401 sin token, con token inválido o con cuenta revocada | [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt), [EJECUTADO](evidencia/her-mcp-reg/06_cuentas_servicio.py) |
| FR2 Control de uso | Alcance de servidor (403 `insufficient_scope`) y por herramienta (`isError`); nivel A0/A1; ninguna herramienta escribe; argumentos desconocidos rechazados | [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt), [EJECUTADO](evidencia/her-mcp-reg/02_cliente_mcp.out.txt) |
| FR3 Integridad del sistema | `REG` inmutable por disparador y permisos, encadenado por hash, con verificación; validación Pydantic con `extra="forbid"` | [EJECUTADO](evidencia/her-mcp-reg/13_prueba_reg.out.txt) |
| FR4 Confidencialidad de los datos | RLS por organización en cada llamada; salidas sin datos personales (esquema e inspección de valores); preguntas solo como hash | [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt), [EJECUTADO](evidencia/her-mcp-reg/07_contrato_her.out.txt) |
| FR5 Flujo de datos restringido | `/mcp/` no publicado (Caddy, puerto en 127.0.0.1); cabecera Host restringida (421) | [AQUALITY] `Caddyfile:40-42`, [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt) |
| FR6 Respuesta oportuna a eventos | Cada llamada (éxito, error, denegación) queda en `REG`; el log estructurado existente registra cada petición | `G-E2-12` |
| FR7 Disponibilidad de recursos | Cuerpo ≤ 256 KiB (413), salida ≤ 64 KB, 30 s por llamada síncrona, cálculo pesado en Celery, tasa por cuenta (429) | [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt) |

Además:

- `R-PRI-06`: sin tokens ni identificadores de modelos en el repositorio; `configuracion_modelo` en `REG` es una etiqueta.
- `R-PRI-02`: E2 no tiene aprobaciones. El CHECK de `REG` ya impide registrar una aprobación sin reautenticación.

## G-E2-12 · Observabilidad (lo que ya existe)

- **Logs**: structlog configurado por `setup_logging` [AQUALITY] `src/api/main.py:43` y `src/api/core/logging.py:12`. El middleware `log_requests` registra método, ruta, estado y duración de cada petición, también las de `/mcp/` [AQUALITY] `src/api/core/logging.py:71-89`. El envoltorio añade un evento `herramienta_llamada` con `herramienta`, `version`, `cuenta_servicio_id`, `organizacion_id`, `es_error` y `duracion_ms`, sin argumentos ni salidas. Son los mismos campos que van a `REG`.
- **Tareas**: `tareas_async` con estado y progreso, como hoy.
- **Grafana**: el repositorio tiene `grafana/provisioning` [AQUALITY] `grafana/provisioning`. No se encontró un exportador de métricas Prometheus en `src/` (`grep -rn "prometheus" src` sin resultados). **No se añade** stack de métricas en E2. Un tablero de uso de herramientas, si se quiere, consulta `registro_agente` en modo lectura. [ESTIMACIÓN] Diseño, no ejecutado.
- **Trazas**: el SDK trae `opentelemetry-api` como dependencia (`G-MCP-01`), pero el repositorio no configura OpenTelemetry. No se activa en E2 [ESTIMACIÓN].

## G-E2-13 · Plan de pruebas

**Datos**:

- Base de pruebas del CI (PostGIS) con las redes que ya usa la suite.
- Red **Net3** de EPANET (licencia MIT, [AQUALITY] `tests/corpus/README.md`) para `simular_red`.
- Organizaciones, usuarios y cuentas de servicio **sintéticos**, creados por las fixtures.
- Sin datos de clientes.

| Archivo | Qué prueba | Criterio de `R-ETA-02` |
|---|---|---|
| `tests/test_e2_herramientas_contrato.py` | Por cada herramienta del registro: esquema de entrada y salida, alcance, nivel, versión semver, `procedencia` presente, invariantes del contrato; JSON schema igual al de `tests/golden/herramientas/<nombre>.json` salvo cambio de versión; las 11 herramientas más `estado_tarea` registradas con sus nombres exactos | 1 |
| `tests/test_e2_mcp.py` | Con la app ASGI y el cliente del SDK (`Client(streamable_http_client(...))`): sin token 401; token inválido 401; cuenta revocada 401; solo `telemetria:escribir` 403; cuenta `leer` llamando a una herramienta `calcular` da `isError`; argumento extra da `isError`; cuerpo de más de 256 KiB da 413; Host no permitido da 421; tasa excedida da 429. Basado en [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.py) | 2 |
| `tests/test_e2_rls_herramientas.py` | **A/B**: cuenta de la organización A y cuenta de B. Cada herramienta llamada por A sobre recursos de B (`red_id`, `importacion_id`, `proyecto_id`, `task_id`, `huella`) devuelve `isError` o vacío, nunca datos. Llamadas concurrentes A/B ven cada una su organización (versión con base real de [EJECUTADO](evidencia/her-mcp-reg/09_pruebas_fastapi.out.txt), punto 4) | 3 |
| `tests/test_e2_sin_datos_personales.py` | Llama a cada herramienta con entradas válidas y pasa la salida por `campos_prohibidos_en_esquema` y `valores_sospechosos`; inserta un correo y un móvil sintéticos en un texto que una herramienta devolvería y comprueba el bloqueo. Basado en [EJECUTADO](evidencia/her-mcp-reg/07_contrato_her.out.txt) | 4 |
| `tests/test_e2_registro_agente.py` | Inserciones concurrentes sin huecos; UPDATE, DELETE y TRUNCATE fallan como `aquality_rls` (42501) y como dueño (23514); RLS de lectura e inserción; CHECK de aprobación; alteración por superusuario detectada; el script sale con 1 si hay fallos. Basado en [EJECUTADO](evidencia/her-mcp-reg/13_prueba_reg.py) | 5 |
| `test_toda_tabla_con_datos_de_organizacion_tiene_rls` (existente) | Debe seguir pasando con las dos tablas nuevas [AQUALITY] `tests/test_f13_organizaciones.py:321` | 3 |
| Banco `EVA` | Al menos 100 preguntas con respuesta verificable por herramienta, revisadas por el ingeniero del piloto; corre en CI con inspect_ai sobre un orquestador de prueba sin modelo. **Lo diseña `G-EVA-…`** | 6 |
| Humo de integración | Con el `api.main` real: `tools/list` por `/mcp/` responde con los middlewares reales (`log_requests`, CORS, `AliasObsoletos`) activos | Cierra el `[NO VERIFICADO]` de `G-MCP-03` |
| Idempotencia | `analizar_cierre` llamado dos veces con la misma entrada da el mismo `task_id` y `reutilizada=True`, contra Celery real del CI | Cierra el `[NO VERIFICADO]` de `G-HER-06` |

`make test-backend` sigue comprobando que `red_activa.inp` no cambia [AQUALITY] `Makefile:20-23`. Eso confirma que ninguna herramienta escribe en el modelo activo.

## G-E2-14 · Criterios "Hecho cuando"

Los comandos de `make` existen en [AQUALITY] `Makefile:18-48`. Los archivos de prueba y el script son los que crea E2.

| # | Criterio (`R-ETA-02`) | Comando que lo verifica |
|---|---|---|
| 1 | El 100 % de las herramientas tiene esquema de entrada y salida, permiso, nivel, versión y prueba de contrato | `python -m pytest tests/test_e2_herramientas_contrato.py -q` |
| 2 | El servidor MCP rechaza toda llamada sin cuenta de servicio válida | `python -m pytest tests/test_e2_mcp.py -q` |
| 3 | Una cuenta de la organización A no recibe datos de B | `python -m pytest tests/test_e2_rls_herramientas.py tests/test_f13_organizaciones.py -q` |
| 4 | Ninguna herramienta devuelve datos personales de suscriptores | `python -m pytest tests/test_e2_sin_datos_personales.py -q` |
| 5 | La cadena de `REG` se verifica de punta a punta con un script | `python -m pytest tests/test_e2_registro_agente.py -q` y `python -m scripts.verificar_registro_agente` (código de salida 0) |
| 6 | El banco tiene al menos 100 preguntas y corre en CI | Comando de `G-EVA-…` |
| — | Suite, lint y compose sin regresiones | `make test-backend`, `make lint-backend`, `make test-frontend`, `make compose-config` |
| — | Migración coherente con la cadena legada | `python -m scripts.comparar_esquemas --url-admin <url>` (paso de CI [AQUALITY] `.github/workflows/ci.yml:110`) |
| — | Los 15 endpoints de `G-E2-06` tienen `response_model` | `grep -n "response_model" <cada archivo:línea de G-E2-06>`, y la prueba de contrato del `openapi.json` |

## G-E2-15 · Riesgos

| Riesgo | Mitigación |
|---|---|
| Herramientas demasiado amplias ("toda función", G-01 del roadmap) | Una herramienta por pregunta del piloto; listas recortadas; sin `dict` crudos (`G-HER-08`) |
| El banco se diseña sin el operador | Revisión del ingeniero del piloto (`G-EVA-…`) |
| La API de middleware del SDK es provisional y puede cambiar en 2.x | `mcp==2.3.0` fijado; prueba del argumento extra en `test_e2_mcp.py` |
| Una herramienta síncrona lenta bloquea un hilo de la API (el hilo abandonado sigue corriendo) | Lo pesado va a Celery; tope de 30 s; `simular_red` es tarea |
| El REVOKE se pierde (`aq_otorgar_rls()` re-otorga en cada arranque) | El REVOKE va en `preparar_rls`, y la prueba de `REG` lo verifica tras `inicializar_plataforma` |
| Un superusuario reescribe la cadena completa | Ancla externa diaria (`G-REG-09`); fuera de los criterios de E2 |
| Datos personales en un texto libre que devuelve un servicio (avisos, nombres de archivo) | Inspección de valores en cada salida (bloquea); `informe_importacion` omite `nombre_archivo` |
| `calcular_balance_ipuf` sin servicio | E2 entrega la herramienta solo si ANA entregó el servicio. Si no, el criterio 1 se cumple sobre 10 + `estado_tarea` y se registra la excepción para revisión del usuario |
| Rutas que encolan sin `encolar` (`red.py:81`, `simulaciones.py:35`) | Las herramientas no las usan; se anotan para corregir fuera de E2 |
| Tasa por cuenta en memoria con `--workers 2` | Contador en Valkey (`G-MCP-07`) |

## G-E2-16 · Orden de commits sugerido

Estilo del repositorio: `tipo(ámbito): descripción` en español y en minúsculas, por ejemplo `perf(cierre): …`, `fix(login): …`, `docs(plan): …` (`git log` en `f9e802d`).

1. `feat(reg): registro_agente inmutable y encadenado por hash`: migración `0030`, REVOKE en `preparar_rls`, `services/registro_agente.py`, `scripts/verificar_registro_agente.py`, `tests/test_e2_registro_agente.py`.
2. `feat(herramientas): contrato, procedencia y registro de herramientas`: `services/herramientas/base.py` y `procedencia.py`; prueba de contrato.
3. `feat(herramientas): consultar_norma, verificar_firma e informe_importacion` (A0).
4. `feat(herramientas): comparar_campo, series_telemetria, sugerir_visitas y auditar_proyecto (lectura)`.
5. `feat(herramientas): simular_red, analizar_cierre, calcular_banda_confianza y estado_tarea`: más las tareas, `LIMITES` y `TASK_ROUTES`.
6. `feat(mcp): servidor MCP montado en /mcp con cuenta de servicio, RLS por llamada y límites`: `src/api/mcp/`, cambios en `main.py`, variables y `test_e2_mcp.py`.
7. `test(herramientas): aislamiento A/B y salidas sin datos personales`.
8. `refactor(api): response_model en los endpoints que usan las herramientas (R-EST-03.09)`.
9. `feat(web): pantalla de herramientas y verificación del registro`.
10. `feat(herramientas): calcular_balance_ipuf` (cuando exista el servicio de ANA).
11. `ci: verificación de la cadena del registro de agentes` (más el job de EVA de `G-EVA-…`).
12. `docs(e2): THIRD_PARTY_NOTICES y lock con mcp 2.3.0`.

## G-E2-17 · Esfuerzo

[ESTIMACIÓN] semanas-persona de código, sin `EVA` (lo estima `G-EVA-…`) ni el servicio de balance (ANA):

| Bloque | Semanas-persona |
|---|---|
| REG (migración, permisos, servicio, script, pruebas) | 0,5–1 |
| HER: contrato, procedencia, 11 herramientas + `estado_tarea`, 2 tareas | 2–2,5 |
| MCP: montaje, autenticación, límites, pruebas | 0,5–1 |
| `response_model` de 15 endpoints sin romper la web | 0,5–1 |
| Pantalla de administración | 0,5 |
| **Total sin EVA** | **4–6** |

`R-ETA-07` estima **5–7** semanas-persona para todo E2, `EVA` incluido. Con 4–6 sin el banco, el total queda en el extremo alto o por encima del rango, según lo que estime `G-EVA-…`. Los spikes redujeron la incertidumbre de MCP y REG. La mayor parte del esfuerzo restante está en los adaptadores y en tipar los endpoints existentes.

---

## Hallazgos para 11-HALLAZGOS

1. **Dependencia de REG.** `R-ETA-02` dice "cuentas de servicio y `REG` (de E0)" [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:827`. Este documento pone la migración de `REG` en E2, según el brief. El coordinador decide si se mueve a E0.
2. **Doce herramientas, no once**: `estado_tarea` es necesaria para sondear las tareas (`G-HER-09`).
3. **`auditar_proyecto` solo lee en E2**: lanzar una auditoría escribe un documento pendiente de firma (A2, E5). Pregunta para el usuario en `10-TRANSVERSAL.md` (parte 1).
4. **`calcular_balance_ipuf` depende de un servicio que no existe** en `f9e802d`. Riesgo para el criterio 1 si ANA no lo entrega antes.
5. **Esfuerzo**: sin `EVA`, E2 ya está en 4–6 semanas-persona. Con el banco, probablemente supera las 5–7 de `R-ETA-07` [ESTIMACIÓN].
6. **El servicio se llama `app` en `docker-compose.yml` y `api` en producción**: afecta a `MCP_HOSTS_PERMITIDOS` y a la URL que usan los clientes en desarrollo.
7. **`R-EST-03.09`**: 76 `response_model=None` y 12 `response_model=dict`. E2 tipa los 15 que tocan las herramientas; los demás quedan fuera.
8. **Encolado directo** en `src/api/routers/red.py:81` (`send_task`) y `src/api/routers/simulaciones.py:35` (`apply_async`): sin `tareas_async`, así que no hay seguimiento con RLS. No se corrige en E2.
9. **SL de IEC 62443**: no fijado en este documento; depende de E0/DES.

**`[NO VERIFICADO]`** (detalle en `10-TRANSVERSAL.md` (parte 1)):

- Los middlewares reales de `api.main` con `/mcp/` montado.
- `rls.contexto` del repositorio dentro de `to_thread`.
- `encolar` con un `task_id` repetido contra Celery real.
- La tasa con Valkey.
- La firma de `calcular_balance_ipuf`.
- Las fichas de herramientas marcadas `[ESTIMACIÓN]` en `G-HER-12`.

Todos se cierran con las pruebas de `G-E2-13`.

**Preguntas**:

- **Para el usuario**: retención del texto de las preguntas (E3); nombre y matrícula del firmante en `verificar_firma`; `auditar_proyecto` de solo lectura en E2.
- **Para el ingeniero del piloto**: ¿qué preguntas reales cubre el banco?, y ¿qué tamaño de red y qué tiempo se aceptan para una respuesta síncrona?

## Versiones usadas

| Paquete | Versión exacta | Licencia | Dónde se verificó | Fuente |
|---|---|---|---|---|
| `mcp` | 2.3.0 | MIT | Metadata del wheel y `LICENSE` del tag v2.3.0 ([EJECUTADO](evidencia/her-mcp-reg/16_sdk_dependencias_y_limites.out.txt)) | https://pypi.org/project/mcp/2.3.0/ |
| `mcp-types` | 2.3.0 | MIT | Metadata del wheel | PyPI |
| `httpx2` / `httpcore2` | 2.18.1 / 2.18.1 | BSD-3-Clause | Metadata del wheel | PyPI |
| `sse-starlette` | 3.7.2 | BSD-3-Clause | Metadata del wheel | PyPI |
| `jsonschema` | 4.26.0 | MIT | Metadata del wheel | PyPI |
| `fastapi` | 0.165.1 | MIT | `versiones.yaml` | `requirements-api.lock` |
| `starlette` | 1.10.0 | ver `versiones.yaml` | — | `requirements-api.lock` |
| `uvicorn` | 0.55.0 | BSD-3-Clause | `versiones.yaml` | `requirements-api.lock` |
| `pydantic` | 2.14.4 | MIT | `versiones.yaml` | `requirements-api.lock` |
| `wntr` | 1.5.0 | Revised BSD | `versiones.yaml` | `requirements-api.lock` |
| `psycopg` | 3.3.9 | LGPL-3.0 | `versiones.yaml` | `requirements-api.lock` |
| PostgreSQL / PostGIS | 18.6 / `postgis/postgis:18-3.6` | PostgreSQL / GPL-2.0 | `versiones.yaml` | `docker-compose.yml:9` |

Lista completa con las transitivas en `10-TRANSVERSAL.md` (parte 1), sección "Versiones usadas".
