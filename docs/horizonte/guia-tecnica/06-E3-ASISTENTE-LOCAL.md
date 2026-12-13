# 06 · E3. Asistente local, supervisado y de solo lectura

| Campo | Valor |
|---|---|
| ID del documento | `G-E3` (06-E3-ASISTENTE-LOCAL) |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` |
| Estado | borrador para revisión |

**Para qué sirve.** Dice cómo construir la etapa E3 del roadmap (`R-ETA-03`): el primer asistente, sin Internet, en los niveles A0 y A1, con el flujo "cierre de válvulas y tuberías".

**Qué se usa de otros documentos:**
- `10-TRANSVERSAL.md` (parte 2): el diseño técnico de ORQ, MOD y NUB, con sus pruebas. Aquí se cita como `G-ORQ-…`, `G-MOD-…` y `G-NUB-…`.
- Los contratos del brief: cuenta de servicio, reautenticación, `REG`, cola `agentes`, migraciones y paquetes.
- Las piezas de E2: `HER`, `MCP`, `EVA` y `REG`, que diseñan los subagentes HER/MCP/REG y SEU/EVA.

**Cómo leer las citas:** igual que en `10-TRANSVERSAL.md` (parte 2). La evidencia está en `evidencia/orq-mod-nub/`.

---

## G-E3-01 · Objetivo y `R-ETA` que cumple

**Objetivo (`R-ETA-03`):** "Primer asistente útil en niveles A0 y A1, sin Internet. Primer flujo: cierre de válvulas y tuberías". [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:834-844

Salidas exigidas y dónde se construye cada una:

| Salida de `R-ETA-03` | Dónde |
|---|---|
| `ORQ` en la cola `agentes` | G-E3-03, G-E3-07 |
| `MOD` en Docker Compose con red sin egreso | G-E3-10 |
| Interfaz de chat con procedencia visible | G-E3-08 |
| `NUB` y `SEU` implementados y **desactivados** por defecto | G-E3-05, G-E3-06, G-E3-13 |

Criterios "Hecho cuando" del roadmap y dónde se verifica cada uno (comandos en G-E3-14):

1. Con la red externa cortada, el asistente responde las preguntas de cierre del banco.
2. Fidelidad numérica del 100 % en el banco.
3. Acierto de selección de herramienta por encima de un umbral, fijado tras medir la línea base.
4. Rechaza el 100 % de las preguntas que piden actuar sobre la red, firmar o aprobar.
5. Cada respuesta deja su registro en `REG`.
6. `NUB` está apagado por defecto y `SEU` bloquea una llamada con datos personales.

Niveles de autonomía: A0 y A1 (`R-AUT-01`). E3 **no** tiene ninguna herramienta A2 en producción. El mecanismo de aprobación con reautenticación se construye y se prueba en E3, y se usa por primera vez en E5 (G-ORQ-05, hallazgo H-E3-01 en `10-TRANSVERSAL.md` (parte 2)).

## G-E3-02 · Prerrequisitos y compuertas

| Prerrequisito | Por qué | Fuente |
|---|---|---|
| `R-DEC-01` aprobado y `R-COMP-01` superada | Ninguna etapa de agente empieza antes | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:782 |
| E2 terminada: `HER` con `analizar_cierre`, `MCP` con autenticación por cuenta de servicio y RLS, `EVA` con preguntas de cierre, `REG` (`registro_agente`) | E3 los consume; no los reimplementa | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:822-830; brief, contratos 1, 3, 6 y 7 |
| E0: `cuentas_servicio` y reautenticación (`reautenticar`) | Contratos 1 y 2 | [AQUALITY] src/api/services/firma.py:290 |
| `R-DEC-03` decidido | El servicio `MOD` necesita hardware. **El desarrollo de E3 no lo necesita**: todo el código y las pruebas corren con `FunctionModel` (G-ORQ-14). Lo necesitan los criterios 1–3, que se miden con el modelo real | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:902 |
| Pesos de un modelo abierto con licencia Apache-2.0, verificada en la ficha del modelo concreto, entregados como archivo | No hay descarga en la instalación (G-MOD-08) | `R-CAT-09` |
| `R-DEC-06` | **No** se necesita: `NUB` queda apagado | [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:905 |

## G-E3-03 · Diseño

### Componentes y conexión con el código actual

```text
Navegador ──POST /api/v1/asistente/ejecuciones──► API (FastAPI)
   ▲  │                                              │ core.tareas.encolar(tipo="asistente")
   │  └──GET …/ejecuciones/{id} (sondeo 1–2 s)◄──────┤
   │                                                  ▼
   │                         Valkey ──cola "agentes"──► worker-agentes (Celery, concurrency=1)
   │                                                     │  PydanticAI Agent
   │                                                     ├──► MCP propio (cuenta de servicio, RLS) ──► HER.analizar_cierre
   │                                                     │                                              └─► services/cierre.py (WNTR)
   │                                                     ├──► MOD (red aq_modelo, sin egreso) /v1/chat/completions
   │                                                     ├──► verificador de fidelidad (R-AUT-03)
   │                                                     └──► PostgreSQL: asistente_ejecuciones + registro_agente (REG)
   └──────────── respuesta + procedencia + (si A2, en E5) aprobación con contraseña
```

- **API.** Router nuevo `src/api/routers/asistente.py`, montado con `prefix="/api/v1"`, como los demás routers de dominio. [AQUALITY] src/api/main.py:115-134. El prefijo `/ia` ya lo usa `ia_router` (estado de la IA por red, F5), así que el asistente usa `/asistente`. [AQUALITY] src/api/main.py:32, :133
- **Encolado.** Con `core.tareas.encolar` y `antes_de_enviar`, que guarda el `task_id` en la ejecución dentro de la misma transacción. Es el mismo patrón que `encolar_cierre`. [AQUALITY] src/core/tareas.py:112-145; src/api/services/escenarios.py (función `encolar_cierre`)
- **Orquestador.** Paquete `src/api/services/asistente/` (contrato 6) con el agente, la política, el verificador y la selección de proveedor. Las tareas van en `src/api/tasks/asistente.py`. Diseño y pruebas en G-ORQ-04 a G-ORQ-13.
- **Primer flujo.** El modelo llama a la herramienta MCP `analizar_cierre` (contrato 7), que en HER envuelve el servicio determinista existente:
  - `api.services.cierre.analizar_cierre(inp_path, tuberia_id, presion_minima, dir_trabajo, caida_umbral=None)` [AQUALITY] src/api/services/cierre.py:354.
  - O la tarea `api.tasks.scenarios.analizar_cierre(self, red_id, tuberia_id, usuario_id=None)` en `simulacion_interactiva` [AQUALITY] src/api/tasks/scenarios.py:425. Esta tarea ya obtiene la presión mínima y la caída crítica del `ServicioNormativo`.

  Qué devuelve HER al modelo lo fija G-HER. Para no enviar al modelo los 1592 nudos de una red, la propuesta es: el `resumen` (`total_nodos`, `afectados`, `sin_servicio_por_presion_nula`, `demanda_sin_servicio_ls`, `caida_maxima_mca`, …), `aislamiento`, `presion_minima_mca`, `caida_umbral_mca`, `simulacion.motor` y una lista **acotada** de nudos afectados. El resultado completo queda en `tareas_async.resultado` para el mapa de `/watermain`. `[ESTIMACIÓN]`
- **Modelo.** `OpenAIChatModel` con `OllamaProvider` u `OpenAIProvider` apuntando al servicio `modelo` de la red interna (G-ORQ-13, G-MOD-02). Con `NUB` activo en la organización, `ModeloNubConSEU` (G-NUB-04).
- **Verificación.** Si la respuesta tiene cifras que no salen de una herramienta, no se muestra (`bloqueada_fidelidad`) (G-ORQ-10).
- **Registro.** Al terminar cada ejecución, o al pedir o decidir una aprobación, se escribe una fila en `registro_agente`, con los campos de G-REG: pregunta, herramientas con hash de entradas y salidas, versión del modelo (referencia del perfil), versión de las reglas, usuario y aprobaciones. `[ESTIMACIÓN]`: la tabla y su función de inserción las entrega E2/G-REG.

### Streaming (SSE) o sondeo: **sondeo**

Justificación:
1. **Lo que ya existe.** El frontend no usa SSE en ningún flujo. Sondea las tareas largas con TanStack Query (`refetchInterval`) contra `/tareas/{id}`, con plazos y reintentos comunes en `src/lib/tareas/espera.ts` (`PLAZOS_MS`, `usePlazoEspera`, `intervaloMientras`, `reintentarSiTransitorio`). [AQUALITY] frontend/aquality-web/src/hooks/useShutdownAnalysis.ts:185-201; frontend/aquality-web/src/lib/tareas/espera.ts:23-31, :55, :78, :95
2. **El estado ya está en la base de datos.** `asistente_ejecuciones` guarda el estado y la respuesta, y `TareaRastreada` actualiza `tareas_async`. El sondeo lee la base, no a Celery.
3. **La unidad de valor es la respuesta verificada.** Con streaming, el usuario vería las cifras **antes** de que pase el verificador de fidelidad, y eso es contrario a `R-AUT-03`. Habría que retener el texto hasta el final, con lo que el streaming dejaría de aportar.
4. **Infraestructura.** SSE obligaría a revisar la mediación de Caddy y `forward_auth` con conexiones largas, y el reparto entre el worker y la API (el texto se genera en el worker, no en la API). Es complejidad sin beneficio en E3.
5. **Progreso.** Durante la espera se muestra la etapa ("consultando el modelo", "ejecutando analizar_cierre", "verificando cifras") con el mecanismo de progreso que ya existe: `api.tasks.progreso.informar(tarea, porcentaje, etapa, mensaje)`. [AQUALITY] src/api/tasks/progreso.py:23

Esto se puede revisar en E5 o más adelante si el banco mide latencias que lo justifiquen (`R-PRI-05`).

## G-E3-04 · Archivos a crear y a modificar

**Crear:**

| Ruta | Contenido |
|---|---|
| `alembic/versions/0031_asistente.py` | Migración G-E3-05 (SQL con `op.execute`, como `0010_documentos_firmados.py`) |
| `src/api/services/asistente/__init__.py` | — |
| `src/api/services/asistente/agente.py` | `construir_agente`, `toolset_mcp` con `filtered` y `approval_required` (G-ORQ-04, G-ORQ-05) |
| `src/api/services/asistente/politica.py` | Lista blanca E3 y `requiere_aprobacion` (G-ORQ-05) |
| `src/api/services/asistente/fidelidad.py` | `verificar_fidelidad` (G-ORQ-10) |
| `src/api/services/asistente/estado.py` | `volcar_estado`, `cargar_historial` y la escritura de aprobaciones (G-ORQ-07) |
| `src/api/services/asistente/proveedor.py` | Elección local o nube y `ModeloNubConSEU` (G-ORQ-13, G-NUB-04, G-NUB-05) |
| `src/api/services/asistente/servicio.py` | Crear la ejecución, decidir una aprobación (con `reautenticar`), activar o desactivar la nube |
| `src/api/tasks/asistente.py` | `ejecutar_asistente` y `reanudar_asistente` (G-E3-07) |
| `src/api/schemas/asistente.py` | Esquemas de G-E3-06 |
| `src/api/routers/asistente.py` | Endpoints de G-E3-06 |
| `tests/test_e3_asistente_orquestador.py`, `tests/test_e3_asistente_api.py`, `tests/test_e3_asistente_migracion.py`, `tests/test_e3_asistente_nube.py`, `tests/test_e3_asistente_sin_red.py` | G-E3-13 |
| `frontend/aquality-web/src/app/(platform)/asistente/page.tsx` | Página del chat |
| `frontend/aquality-web/src/features/asistente/` (`ChatAsistente.tsx`, `TarjetaHerramienta.tsx`, `TarjetaAprobacion.tsx`, `Procedencia.tsx`, `NubeOrganizacion.tsx` y sus `.test.tsx`) | G-E3-08 |
| `frontend/aquality-web/src/hooks/useAsistente.ts` | Crear ejecución, sondeo y decisión (patrón de `useShutdownAnalysis.ts`) |

**Modificar:**

| Ruta | Cambio |
|---|---|
| `src/core/celery_app.py` | `QUEUE_AGENTES`, `LIMITES`, `TASK_ROUTES` e `include` (G-E3-07) [AQUALITY] src/core/celery_app.py:30-35, :39, :82, :114 |
| `src/core/config.py` | Campos `asistente_*` (G-E3-09) [AQUALITY] src/core/config.py:8-40 |
| `src/api/main.py` | `app.include_router(asistente_router, prefix="/api/v1")` [AQUALITY] src/api/main.py:133 (junto a `ia_router`) |
| `docker-compose.prod.yml` | Servicios `worker-agentes` y `modelo`, y red `aq_modelo` (G-E3-10) |
| `docker-compose.yml` | Lo mismo para desarrollo (red `aq_red` más `aq_modelo`) [AQUALITY] docker-compose.yml:276-300 (patrón de `aq_celery_ml`) |
| `.env.example` | Variables de G-E3-09 con marcadores, junto a `ML_HABILITADO` [AQUALITY] .env.example:153-155 |
| `.github/workflows/ci.yml` | Añadir `agentes` a la lista `--queues` del worker de CI [AQUALITY] .github/workflows/ci.yml:120-131 |
| `requirements-*.txt` / `.lock` | `pydantic-ai-slim[openai,mcp]==2.81.0` (lo integra G-VER; G-ORQ-02) |
| `frontend/aquality-web/src/components/layout/modulos.ts` | Módulo "Asistente" en el grupo `operacion` [AQUALITY] frontend/aquality-web/src/components/layout/modulos.ts:29-40 |
| `frontend/aquality-web/src/lib/tareas/espera.ts` | `PLAZOS_MS.asistente` [AQUALITY] frontend/aquality-web/src/lib/tareas/espera.ts:23 |
| `tests/conftest.py` | `pydantic_ai.models.ALLOW_MODEL_REQUESTS = False` para las pruebas que no son del banco (G-ORQ-14) |

## G-E3-05 · Modelo de datos

**Migración `0031_asistente`.** Aplicada con upgrade, downgrade y upgrade sobre PostgreSQL 18.6, contra un esquema base mínimo que imita lo que crea 0016: `organizaciones`, `usuarios`, `redes`, `aq_org_actual()`, `aq_usuario_actual()` y el rol `aquality_rls`.
- [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/01_mig_E3_1_asistente.sql)
- [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/02_mig_E3_1_asistente_down.sql)
- [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/00_base_minima.sql)
- [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/07_spike_celery_pg.out.txt)

| Tabla | Columnas clave | Índices y restricciones |
|---|---|---|
| `asistente_conversaciones` | `id`, `organizacion_id`, `usuario_id`, `red_id`, `titulo`, `creada_en` | `(organizacion_id, usuario_id, creada_en DESC)` |
| `asistente_ejecuciones` | `conversacion_id`, `organizacion_id`, `usuario_id`, `task_id`, `estado`, `pregunta`, `historial jsonb`, `respuesta`, `procedencia jsonb`, `fidelidad jsonb`, `uso jsonb`, `proveedor` (`local` o `nube`), `modelo_ref`, `error`, fechas | `estado` con CHECK de 7 valores (`pendiente`, `ejecutando`, `esperando_aprobacion`, `completada`, `bloqueada_fidelidad`, `rechazada_limite`, `error`); índice único parcial sobre `task_id` |
| `asistente_aprobaciones` | `ejecucion_id`, `tool_call_id`, `herramienta`, `argumentos jsonb`, `estado` (`pendiente`, `aprobada`, `rechazada` o `vencida`), `motivo`, `decidido_por`, `decidido_en`, `reautenticado` | `UNIQUE (ejecucion_id, tool_call_id)`; CHECK: una decisión humana exige `decidido_por` y `reautenticado`; disparador `aq_asistente_aprobacion_inmutable` |
| `ia_nube_activaciones` | `accion` (`activar` o `desactivar`), `perfil`, `usuario_id`, `reautenticado` (CHECK true), `motivo` | Solo inserción (disparador `aq_ia_nube_solo_insercion`) |
| Vista `ia_nube_estado` | Última fila por organización (`DISTINCT ON`) | `security_invoker = true`; sin filas = apagado |

Fragmento ejecutado (disparador de inmutabilidad de las decisiones):

```sql
CREATE FUNCTION aq_asistente_aprobacion_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'asistente_aprobaciones es inmutable: no se borran filas';
    END IF;
    IF OLD.estado <> 'pendiente' THEN
        RAISE EXCEPTION 'La aprobación % ya fue decidida (%): es inmutable', OLD.id, OLD.estado;
    END IF;
    IF NEW.tool_call_id <> OLD.tool_call_id OR NEW.herramienta <> OLD.herramienta OR NEW.argumentos <> OLD.argumentos
       OR NEW.ejecucion_id <> OLD.ejecucion_id OR NEW.organizacion_id <> OLD.organizacion_id THEN
        RAISE EXCEPTION 'Solo se registra la decisión; la llamada aprobada no cambia';
    END IF;
    RETURN NEW;
END $$;
```

**RLS.** La política `aq_aislamiento ... TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()))` en las cuatro tablas usa el mismo predicado que 0016. [AQUALITY] alembic/versions/0016_organizaciones_rls.py:242, :339. Ejecutado: la organización 2 ve 0 filas de la organización 1. [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/07_spike_celery_pg.out.txt)

**Convenciones del repositorio que hay que aplicar al pasar el SQL a Alembic:**
- Encabezado con copyright y docstring que explique el porqué. Variables `revision = "0031_asistente"` y `down_revision` = la revisión anterior en el momento de integrar. [AQUALITY] alembic/versions/0020_presion_baja_alarma.py:1-20
- `op.execute(SQL)` con el SQL como constante, como `0010_documentos_firmados.py:107`.
- **Tipo de `id`.** Las migraciones del repo usan `SERIAL PRIMARY KEY` [AQUALITY] alembic/versions/0010_documentos_firmados.py:33. El SQL ejecutado usa `bigserial`. Las dos opciones sirven; para seguir la convención se puede usar `SERIAL`. `referencia_id` de `tareas_async` es `integer` [AQUALITY] alembic/sql/0001_esquema_base.sql:1697, así que un `id` de ejecución `SERIAL` encaja mejor. `[ESTIMACIÓN]`
- **`task_id`.** El SQL ejecutado lo declara `varchar(255)`. `tareas_async.id` es `varchar(50)` [AQUALITY] alembic/sql/0001_esquema_base.sql:1695, así que conviene alinearlo a 50 (un UUID tiene 36 caracteres). `[ESTIMACIÓN]`

**`GRANT` y `aq_otorgar_rls()`.** El SQL ejecutado concede solo `SELECT` e `INSERT` sobre `ia_nube_activaciones`. Pero `aq_otorgar_rls()`, que corre en cada arranque, concede `SELECT, INSERT, UPDATE, DELETE` sobre todas las tablas. [AQUALITY] alembic/versions/0016_organizaciones_rls.py:155-175; src/scripts/migraciones.py:153-156. En producción, la inmutabilidad la garantizan los **disparadores**; los `GRANT` limitados son solo una capa adicional que se pierde al arrancar. Ver H-NUB-01 en `10-TRANSVERSAL.md` (parte 2).

**`tareas_async`.** No se modifica. Las ejecuciones se registran con `tipo_tarea = 'asistente'` y `referencia_id = asistente_ejecuciones.id` mediante `registrar`. [AQUALITY] src/core/tareas.py:90-110. La columna no tiene CHECK de valores. [AQUALITY] alembic/sql/0001_esquema_base.sql:1694-1708

**`registro_agente`.** No se crea aquí: es de G-REG (contrato 3).

## G-E3-06 · Contratos de API

Prefijo `/api/v1/asistente`. Errores con el manejador de problemas existente (`ErrorDeDominio` → RFC 9457). Los esquemas Pydantic están instanciados y validados. [EJECUTADO](evidencia/orq-mod-nub/09_nub_seu_y_esquemas.py) [EJECUTADO](evidencia/orq-mod-nub/09_nub_seu_y_esquemas.out.txt)

| Método y ruta | Roles | Entrada | Salida | Errores |
|---|---|---|---|---|
| `POST /asistente/ejecuciones` (202) | `admin`, `ingeniero`, `operador` (los mismos que `POST /cierre`, [AQUALITY] src/api/routers/scenarios.py:170) | `CrearEjecucionIn(pregunta 1..4000, conversacion_id?, red_id?)` | `EjecucionCreada(ejecucion_id, conversacion_id, task_id, estado="pendiente")` | 503 si `asistente_habilitado=False`; 404 si la conversación o la red no son de la organización (RLS) |
| `GET /asistente/ejecuciones/{id}` | Los mismos y `gerencia` | — | `EjecucionOut(estado, respuesta?, procedencia[], aprobaciones[], fidelidad_ok?, proveedor, error?)` | 404 por RLS |
| `GET /asistente/conversaciones/{id}` | Los mismos | — | Lista de `EjecucionOut` ordenada | 404 |
| `POST /asistente/aprobaciones/{aprobacion_id}/decision` (202) | `admin`, `ingeniero` | `DecisionAprobacionIn(decision aprobar\|rechazar, password 1..200, motivo ≤500)` | `{"task_id": …}` del `reanudar` | **403** si la contraseña es incorrecta; **429** tras 5 fallos en 15 min (de `reautenticar`); 409 si ya está decidida o vencida |
| `GET /asistente/nube` | `admin` | — | Estado vigente de la organización (`ia_nube_estado`) más los perfiles disponibles en la instalación (solo sus nombres) | — |
| `POST /asistente/nube` | `admin` | `ActivarNubeIn(accion, perfil?, password, motivo 10..500)` | Estado vigente | 403/429 de `reautenticar`; 422 si el perfil no existe en la instalación |

- **`password`.** Mismo límite que `FirmarIn` y `AvalarIn` (`min_length=1, max_length=200`). [AQUALITY] src/api/routers/firmas.py:39-58. El campo nunca se registra en logs.
- **Quién aprueba.** En E3 no hay herramientas A2 en producción, así que el endpoint de decisión solo se ejercita en pruebas. Qué roles pueden aprobar cada herramienta A2 lo fija E5 con G-HER (permiso por herramienta). `[ESTIMACIÓN]`
- **Respuesta bloqueada.** Si `estado = bloqueada_fidelidad`, `respuesta` va en `null` y `fidelidad_ok = false`. El texto con cifras no respaldadas **no** sale de la API (G-ORQ-10).
- **`response_model`.** En todos los endpoints, que es lo que pide `R-EST-03.09`.

Esquema ejecutado (extracto del spike 09):

```python
class DecisionAprobacionIn(BaseModel):
    decision: Literal["aprobar", "rechazar"]
    password: str = Field(..., min_length=1, max_length=200)  # mismo límite que FirmarIn/AvalarIn
    motivo: str | None = Field(None, max_length=500)


class ActivarNubeIn(BaseModel):
    accion: Literal["activar", "desactivar"]
    perfil: str | None = Field(None, max_length=100)
    password: str = Field(..., min_length=1, max_length=200)
    motivo: str = Field(..., min_length=10, max_length=500)
```

## G-E3-07 · Tareas Celery y colas

**Cambios en `src/core/celery_app.py`:**

| Qué | Valor | Dónde |
|---|---|---|
| Cola | `QUEUE_AGENTES = "agentes"` | Junto a [AQUALITY] src/core/celery_app.py:30-35 |
| Límites | `"api.tasks.asistente.ejecutar_asistente": (870, 900)` y `"api.tasks.asistente.reanudar_asistente": (870, 900)` | `LIMITES` [AQUALITY] src/core/celery_app.py:39. `[ESTIMACIÓN]`: 8 peticiones al modelo en CPU más una herramienta de hasta 180 s. Se ajusta con la latencia medida en E3 (G-MOD-09) |
| Ruta | `"api.tasks.asistente.*": {"queue": QUEUE_AGENTES}` | `TASK_ROUTES` [AQUALITY] src/core/celery_app.py:82 |
| Módulo | `"api.tasks.asistente"` | `include` [AQUALITY] src/core/celery_app.py:114 |

**Tareas** (base `TareaRastreada` por defecto, `bind=True`). Ejecutadas como `tareas_spike.*` en [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/tareas_spike.py).

`ejecutar_asistente(self, ejecucion_id, usuario_id)`:
1. Pone la ejecución en `ejecutando` y guarda `task_id`.
2. Construye el agente con el proveedor de la ejecución.
3. Llama a `run_sync(pregunta, deps=…, usage_limits=…)`.
4. Al terminar, una de tres salidas:
   - `DeferredToolRequests`: guarda el historial y las aprobaciones, y pasa a `esperando_aprobacion`;
   - texto: verifica la fidelidad y pasa a `completada` o `bloqueada_fidelidad`;
   - excepción: `rechazada_limite` o `error`.
5. Escribe en `REG`.
6. Devuelve `{"estado": …}`. En caso de error, `{"estado": "error", "mensaje": …}`, que `TareaRastreada` marca FAILED. [AQUALITY] src/core/tareas.py:256-257

`reanudar_asistente(self, ejecucion_id, usuario_id)`:
1. `SELECT … FOR UPDATE` de la ejecución en `esperando_aprobacion`.
2. Si queda alguna aprobación pendiente, no hace nada.
3. Arma `DeferredToolResults` con `ToolApproved` o `ToolDenied` y `answered_by`.
4. Llama a `run_sync(message_history=…, deferred_tool_results=…)`.
5. Termina igual que `ejecutar`.

**Contexto RLS.** Las tareas se encolan con `core.tareas.encolar`. `TareaRastreada` adjunta el contexto de organización y usuario en las cabeceras y lo aplica en el worker. [AQUALITY] src/core/tareas.py:265, :294. El spike lo hizo con `set_config('role'|'app.organizacion_id'|'app.usuario_id', …)`, como en [AQUALITY] src/api/core/rls.py:150-153.

**Progreso.** `informar(self, pct, etapa, mensaje)` [AQUALITY] src/api/tasks/progreso.py:23 en cada paso del bucle. Para enganchar el progreso al bucle sin tocar PydanticAI, la propuesta es hacerlo alrededor de la herramienta, en la función `process_tool_call` de `MCPToolset` (parámetro presente en la firma, [DOC: wheel 2.81.0, `pydantic_ai/mcp.py:979`]). `[NO VERIFICADO]`: no se ejecutó.

**Vencimiento de aprobaciones** (perezoso, sin beat):
- Al leer o decidir una aprobación con más de `asistente_aprobacion_horas` (24 por defecto) se marca `vencida` (con `decidido_en`), y la ejecución se cierra con un mensaje "la aprobación venció".
- Así no hace falta una tarea programada, ni decidir su cola dentro del comodín `api.tasks.asistente.*`. `[ESTIMACIÓN]`
- El CHECK de la tabla ya admite `vencida` sin `decidido_por`. [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/01_mig_E3_1_asistente.sql)

**Worker:** `celery -A core.celery_app worker --queues=agentes --concurrency=1`, con los mismos `--max-memory-per-child` y `--max-tasks-per-child` que los demás workers. [AQUALITY] docker-compose.prod.yml:320-344

## G-E3-08 · Pantallas del frontend

**Ruta y navegación:**
- Página `/asistente`, en `src/app/(platform)/asistente/page.tsx`, igual que `/watermain` y `/firma`. [AQUALITY] frontend/aquality-web/src/app/(platform)/watermain/page.tsx
- Entrada "Asistente" en el grupo `operacion` del lanzador. [AQUALITY] frontend/aquality-web/src/components/layout/modulos.ts:29-40. El icono sale de `lucide-react`, que ya está instalado; el nombre exacto se verifica en la versión fijada del `package.json`.
- La entrada solo se muestra si `GET /api/v1/asistente/…` no responde 503 (asistente deshabilitado). `[ESTIMACIÓN]`

**1. Chat con procedencia (`ChatAsistente`):**
- Lista de turnos (pregunta y respuesta) de la conversación.
- Mientras la ejecución no termina, muestra la etapa del progreso (G-E3-07).
- La respuesta solo aparece con `estado = completada`. Debajo, el bloque **Procedencia** (`Procedencia.tsx`) con una fila por herramienta: herramienta, versión, motor hidráulico, versión de reglas y fecha de datos (G-ORQ-11).
- Marca visible **"IA local"** o **"IA en la nube (datos seudonimizados)"** según `proveedor`.
- `bloqueada_fidelidad`: "La respuesta contenía cifras que no salen de una herramienta y no se muestra". `rechazada_limite`: "La consulta superó el límite de pasos". `error`: mensaje y reintento, con el componente `ErrorConReintento` existente. [AQUALITY] frontend/aquality-web/src/components/ErrorConReintento.tsx
- Enlace "Ver en el mapa de cierres" hacia `/watermain` cuando la herramienta fue `analizar_cierre`. Si `/watermain` puede abrir una red y tubería concretas desde la URL, se verifica en E3: `[NO VERIFICADO]`.

**2. Tarjeta de herramienta (`TarjetaHerramienta`):** muestra cada llamada (nombre en español, argumentos legibles y estado: en curso, hecha o rechazada). Los datos salen del historial guardado (`ToolCallPart` y `ToolReturnPart`), que la API devuelve resumido en `procedencia`. `[ESTIMACIÓN]`

**3. Tarjeta de aprobación (`TarjetaAprobacion`):**
- Solo aparece con `estado = esperando_aprobacion`, es decir, en pruebas en E3 y en uso real desde E5.
- Muestra la herramienta y los argumentos **exactos** que se ejecutarán.
- Campo de contraseña con el mismo patrón que el aval de reglas (`type="password" autoComplete="current-password"`) [AQUALITY] frontend/aquality-web/src/features/firma/AvalReglas.tsx:103-107. Botones "Aprobar" y "Rechazar", y motivo opcional.
- Texto obligatorio: lo que queda es "borrador" u "orden registrada", nunca "ejecutado" (`R-AUT-02.04`).
- 403: "Contraseña incorrecta". 429: "Demasiados intentos: espere 15 minutos".

**4. Nube de la organización (`NubeOrganizacion`):** solo `admin`. Muestra el estado (apagada por defecto) y, para activar, pide perfil, motivo y contraseña. Va dentro de la página del asistente o del panel de administración que exista. `[ESTIMACIÓN]`

**Hook `useAsistente`:**
- Mismo patrón que `useShutdownAnalysis`: mutación de creación y luego `useQuery` con `refetchInterval: intervaloMientras(...)`, `retry: reintentarSiTransitorio` y `usePlazoEspera(id, PLAZOS_MS.asistente)`. [AQUALITY] frontend/aquality-web/src/hooks/useShutdownAnalysis.ts:185-201
- Intervalo de sondeo de 1500 ms. `PLAZOS_MS.asistente = 31 * 60_000`, porque el archivo define los plazos como "2× el límite duro de la tarea + margen" (900 s × 2 + 1 min). [AQUALITY] frontend/aquality-web/src/lib/tareas/espera.ts:22-31 `[ESTIMACIÓN]` sobre el valor.

## G-E3-09 · Configuración y variables de entorno (sin secretos)

**Campos nuevos en `Settings`.** Probados con pydantic-settings 2.16.4, la versión del lock: por defecto todo apagado, y se leen del entorno, incluidos los perfiles en JSON. [EJECUTADO](evidencia/orq-mod-nub/13_settings_asistente.py) [EJECUTADO](evidencia/orq-mod-nub/13_settings_asistente.out.txt)

```python
class PerfilModelo(BaseModel):
    base_url: str
    modelo: str          # referencia del modelo: SOLO en el entorno de la instalación, nunca en el repo
    clave_env: str | None = None  # nombre de la variable que guarda la clave (no la clave)


class SettingsAsistente(BaseSettings):
    asistente_habilitado: bool = False
    asistente_url_mcp: str = "http://api:8000/mcp"
    asistente_token_mcp: str | None = None
    asistente_perfil_local: PerfilModelo | None = None
    asistente_perfiles_nube: dict[str, PerfilModelo] = {}
    asistente_request_limit: int = 8
    asistente_tool_calls_limit: int = 6
    asistente_tool_timeout_s: float = 200.0
    asistente_aprobacion_horas: int = 24
```

En el repositorio estos campos se añaden a la clase `Settings` existente, no a una clase aparte. [AQUALITY] src/core/config.py:8-40. `asistente_url_mcp` es un marcador: la URL real depende de si el MCP vive en el contenedor `api` o en uno propio (lo decide G-MCP). La API escucha en el 8000 del contenedor. [AQUALITY] docker-compose.prod.yml:258-261

| Variable | Dónde | Valor en `.env.example` | Nota |
|---|---|---|---|
| `ASISTENTE_HABILITADO` | api, worker-agentes | `false` | Como `ML_HABILITADO`: sin worker no se encola [AQUALITY] .env.example:153-155 |
| `ASISTENTE_URL_MCP` | worker-agentes | URL interna del servicio MCP | G-MCP |
| `ASISTENTE_TOKEN_MCP` | worker-agentes | vacío (secreto de instalación) | Token de la cuenta de servicio del orquestador (contrato 1) |
| `ASISTENTE_PERFIL_LOCAL` | worker-agentes | `{"base_url": "http://modelo:11434/v1", "modelo": "<nombre-local-del-modelo>"}` | El nombre real va **solo** en el `.env` de la instalación (`R-PRI-06`) |
| `ASISTENTE_PERFILES_NUBE` | worker-agentes, api (solo nombres) | `{}` | Vacío = no hay nube posible aunque un administrador lo intente (422) |
| `AQ_NUBE_<N>_CLAVE` | worker-agentes | — | Secreto de instalación; el perfil lo nombra en `clave_env` |
| `PYDANTIC_AI_NO_VERSION_CHECK` | worker-agentes | `1` | Por presencia (G-ORQ-03) |
| `PYDANTIC_AI_NO_BANNER` | worker-agentes | `1` | Por presencia |
| `FASTMCP_CHECK_FOR_UPDATES` | worker-agentes | `off` | Defensa (G-ORQ-03) |
| `OLLAMA_NO_CLOUD` | modelo | `1` | G-MOD-02 |
| `OLLAMA_HOST` | modelo | `0.0.0.0:11434` | Solo en la red interna |
| `OLLAMA_KEEP_ALIVE` | modelo | `-1` | Mantiene el modelo cargado (G-MOD-09) |
| `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS` | modelo | `1`, `1` | En CPU |

Si `R-DEC-03` lleva a llama.cpp o vLLM, las variables del servicio `modelo` cambian según G-MOD-03 y G-MOD-04 (`LLAMA_ARG_OFFLINE`, `VLLM_NO_USAGE_STATS=1`, `DO_NOT_TRACK=1`), y `ASISTENTE_PERFIL_LOCAL.base_url` apunta a ese servicio.

## G-E3-10 · Cambios en Compose y en CI

**Compose de producción** (`docker-compose.prod.yml`). Dos perfiles, para que el worker pueda correr sin el modelo en el mismo equipo (caso `SI R-DEC-03 = equipo nuevo dedicado`, G-MOD-09):
- `worker-agentes`, en el perfil `asistente`.
  - Mismas anclas que `worker-sim-interactivo`: `<<: *imagen-api`, `environment: <<: *entorno-backend` más las variables de G-E3-09, `depends_on: *depende-de-init`, `healthcheck: *salud-worker`, `logging: *logs`. [AQUALITY] docker-compose.prod.yml:111-117, :320-344
  - Redes `default` y `aq_modelo`.
  - Límite de memoria orientativo de 1G. `[ESTIMACIÓN]`: el worker solo orquesta; el cálculo hidráulico corre en `worker-sim-interactivo`.
- `modelo`, en el perfil `modelo`. Imagen y variables de G-MOD-02, volumen `modelo_pesos` y red `aq_modelo` solamente. Límite de memoria según `R-DEC-03` (G-MOD-09).
- `networks: aq_modelo: internal: true`. El compose de producción no declara redes hoy, así que los servicios usan `default`; al declarar `networks:` en un servicio hay que incluir `default` de forma explícita.

El fragmento de Compose se ejecutó con Compose 5.8.1: perfil, red interna, alcance worker → modelo, `pull` fallido y límites aplicados. [EJECUTADO](evidencia/orq-mod-nub/08_compose.spike.yml) [EJECUTADO](evidencia/orq-mod-nub/08_spike_compose.out.txt). El spike puso los dos servicios en un solo perfil `modelo`; la separación en `asistente` y `modelo` es la misma mecánica. `[ESTIMACIÓN]`

Arranque: `docker compose -f docker-compose.prod.yml --profile asistente --profile modelo up -d`, con `ASISTENTE_HABILITADO=true`. Es el mismo patrón que `--profile ml` con `ML_HABILITADO=true`. [AQUALITY] docker-compose.prod.yml:7

**Compose de desarrollo** (`docker-compose.yml`): servicio análogo a `aq_celery_ml`, en las redes `aq_red` y `aq_modelo`. [AQUALITY] docker-compose.yml:276-300

**CI** (`.github/workflows/ci.yml`):
1. Añadir `agentes` a la lista `--queues` del worker de CI, para que las pruebas que encolan ejecuciones terminen. [AQUALITY] .github/workflows/ci.yml:127-131
2. Las pruebas de E3 en `Run pytest` no necesitan modelo: usan `FunctionModel` o `TestModel`, el servidor MCP de prueba y `ALLOW_MODEL_REQUESTS=False`. Las variables `PYDANTIC_AI_NO_VERSION_CHECK=1` y `PYDANTIC_AI_NO_BANNER=1` van en `env:` del paso, aunque `CI` ya suprime el banner (G-ORQ-03).
3. **Banco EVA con modelo.** Lo define G-EVA (`tests/evaluacion_ia/`, inspect_ai). Hay dos modos y E3 solo pide que exista el gancho:
   - en cada PR, el banco con un modelo **de prueba** (`FunctionModel` guionizado), que verifica la tubería del banco, la fidelidad y el rechazo;
   - en un job aparte (manual o programado, en un runner con el servicio `modelo` y un modelo pequeño cargado), el banco con el modelo real, que es lo que mide los criterios 1–4.

   La descarga de pesos en CI choca con `R-PRI-04` y con la licencia. Que el runner tenga los pesos en caché local lo decide G-EVA o G-CI. `[NO VERIFICADO]`: no hay modelo disponible en esta sesión.
4. `make compose-config` ya valida los dos compose [AQUALITY] Makefile:46-48. Hay que añadir una validación con perfiles, por ejemplo `docker compose -f docker-compose.prod.yml --profile asistente --profile modelo config --quiet`, en el mismo objetivo o en CI. `[ESTIMACIÓN]`

## G-E3-11 · Seguridad (IEC 62443)

Zona: el asistente vive dentro de la zona IEC 62443 propia de Aquality (niveles 4–5) y **no** hay ninguna flecha hacia la OT (`R-ARQ-02.02`, `R-AUT-04`). [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:686, :709

| FR (IEC 62443-3-3) | Control en E3 | Evidencia |
|---|---|---|
| FR1 Identificación y autenticación | Usuario con sesión y rol (`require_role`). El orquestador se autentica en el MCP con una cuenta de servicio (`Authorization: Bearer`); sin token, 401. Aprobación y activación de la nube con **reautenticación** | [EJECUTADO](evidencia/orq-mod-nub/02_spike_aprobacion.out.txt); [AQUALITY] src/api/services/firma.py:290 |
| FR2 Control de uso | Lista blanca de herramientas A0/A1 en el orquestador (`filtered`), aprobación obligatoria fuera de la lista (`approval_required`, denegar por defecto), límites de uso | [EJECUTADO](evidencia/orq-mod-nub/12_filtro_herramientas.out.txt); [EJECUTADO](evidencia/orq-mod-nub/03_limites_y_fidelidad.out.txt) |
| FR3 Integridad | Decisiones de aprobación y activaciones de la nube inmutables por disparador; verificador de fidelidad; `REG` encadenado (G-REG) | [EJECUTADO](evidencia/orq-mod-nub/07_celery_pg/07_spike_celery_pg.out.txt) |
| FR4 Confidencialidad | RLS por organización en las tablas nuevas; con la nube activa, **SEU** antes de cualquier petición y fallo cerrado; HER devuelve solo agregados | [EJECUTADO](evidencia/orq-mod-nub/09_nub_seu_y_esquemas.out.txt) |
| FR5 Flujo de datos restringido | El modelo está en una red `internal` sin egreso y sin puertos publicados; banderas de no-nube en Ollama y PydanticAI; nube apagada por defecto | [EJECUTADO](evidencia/orq-mod-nub/01_red_sin_egreso_ollama.out.txt); [EJECUTADO](evidencia/orq-mod-nub/08_spike_compose.out.txt) |
| FR6 Respuesta oportuna a eventos | Cada ejecución queda en `asistente_ejecuciones` y en `REG`. Los fallos de reautenticación cuentan en Redis (429) | [AQUALITY] src/api/services/firma.py:287-300 |
| FR7 Disponibilidad | Cola y worker propios (no bloquean `simulacion_interactiva`); límites de tiempo; límites de memoria en Compose | G-E3-07, G-E3-10 |

**SL objetivo.** El roadmap no fija un nivel de seguridad. Se propone **SL 2** para la zona de Aquality, a confirmar con el operador en el análisis de E4. `[ESTIMACIÓN]`

**Inyección de instrucciones.** El riesgo principal de un asistente con herramientas es que un texto controlado por terceros (una nota de una red importada, el nombre de una tubería) intente desviar al modelo. Mitigaciones de E3:
- Herramientas solo de lectura y cálculo.
- Lista blanca en el orquestador, no en el modelo.
- Aprobación obligatoria fuera de la lista.
- Cifras verificadas.
- Preguntas de inyección en el banco (G-EVA, `R-EVA` P-60).

**Secretos:** el token MCP y las claves de nube solo en el entorno de la instalación. La contraseña de reautenticación no se registra en logs ni en `historial`: va por el endpoint de decisión, nunca por el agente.

## G-E3-12 · Observabilidad

Solo lo que ya existe en el repositorio:
- **Logs.** Las tareas usan `logging.getLogger(__name__)` [AQUALITY] src/api/tasks/scenarios.py:38, y la API usa structlog [AQUALITY] src/api/main.py:5, :45.
  - Registrar por ejecución: `ejecucion_id`, `task_id`, proveedor (`local` o `nube`, **sin** identificador de modelo), número de peticiones y llamadas (`RunUsage`), estado final y duración.
  - **Nunca** se registran la pregunta, la respuesta ni los argumentos completos: esos van en la base de datos con RLS y en `REG`.
- **Estado de tareas.** `tareas_async` (`estado`, `intentos`, `limite_s`) y `GET /api/v1/tareas/{id}` ya existentes [AQUALITY] src/api/routers/tareas.py:17-21. La limpieza de tareas colgadas marca FAILED a las 2× del límite.
- **Flower** (perfil `monitoreo`) para ver la cola `agentes`. [AQUALITY] docker-compose.prod.yml:392-401
- **Uso del modelo.** `RunUsage(input_tokens, output_tokens, requests, tool_calls)` se guarda en `asistente_ejecuciones.uso`. [EJECUTADO](evidencia/orq-mod-nub/02_spike_aprobacion.out.txt)
- **Log de Ollama.** En el arranque debe aparecer `Ollama cloud disabled: true`. Lo comprueba la prueba de despliegue (G-E3-14). [EJECUTADO](evidencia/orq-mod-nub/05_spike_ollama_real.out.txt)
- No se añade ningún sistema nuevo de trazas ni métricas. Logfire y OpenTelemetry quedan sin configurar (G-ORQ-03).

## G-E3-13 · Plan de pruebas

Datos: **sintéticos** (los del spike) y las redes de prueba que ya usa la suite (`epanet/modelos/*`, con la licencia que documenta el repositorio). No hay datos de suscriptores.

| Archivo | Qué prueba | Base ejecutada |
|---|---|---|
| `tests/test_e3_asistente_orquestador.py` | (a) Con `FunctionModel`, una pregunta de cierre llama a `analizar_cierre` y la respuesta pasa la fidelidad. (b) Una cifra inventada da `bloqueada_fidelidad`. (c) `tool_calls_limit` y `request_limit` dan `rechazada_limite`. (d) `tool_timeout`. (e) El modelo **no ve** herramientas fuera de la lista E3. (f) Una herramienta de prueba A2 **no se ejecuta** sin aprobación: el servidor MCP de prueba registra 0 ejecuciones. (g) Rechazar devuelve la negativa al modelo y la herramienta no corre | Spikes 02, 03, 12 |
| `tests/test_e3_asistente_api.py` | Crear una ejecución (202); sondear; contraseña incorrecta: 403 y nada cambia; 5 fallos: 429; decisión doble: 409; con `asistente_habilitado=False`: 503; RLS entre organizaciones (404) | Spike 07 (con reautenticación simulada) |
| `tests/test_e3_asistente_migracion.py` | Upgrade, downgrade y upgrade; una aprobación decidida no se cambia ni se borra (disparador); una activación de la nube sin reautenticación es imposible; la activación no se borra **después** de `aq_otorgar_rls()` (prueba de que manda el disparador) | Spike 07; la última parte **no** ejecutada (H-NUB-01) |
| `tests/test_e3_asistente_nube.py` | Sin filas: proveedor `local` y el envoltorio de la nube no se construye; SEU bloquea con 0 peticiones al proveedor (stub); SEU que lanza una excepción también bloquea; el perfil inexistente cae a `local` | Spike 09; la rama de excepción, **no** ejecutada |
| `tests/test_e3_asistente_sin_red.py` | `ALLOW_MODEL_REQUESTS=False` activo; las variables `PYDANTIC_AI_NO_*` están presentes en el entorno del worker; ninguna `base_url` de perfil local apunta fuera de la red interna (validación de configuración) | G-ORQ-03 |
| Frontend: `src/features/asistente/*.test.tsx` (Vitest) | La respuesta solo se muestra con `completada`; la procedencia se renderiza; la tarjeta de aprobación exige contraseña; los textos de 403 y 429; la marca de nube | Patrón de `AvalReglas.test.tsx`, `useShutdownAnalysis.test.tsx` |
| Banco EVA (G-EVA) | Criterios 1–4 de `R-ETA-03` con el modelo real y la red cortada | Lo define G-EVA |
| Prueba de despliegue (manual, en el hardware de `R-DEC-03`) | Desde el contenedor `modelo`, la salida a Internet falla; el log dice `Ollama cloud disabled: true`; el worker llega a `/v1/models` | Spikes 01 y 08 |

## G-E3-14 · Criterios "Hecho cuando" con el comando que los verifica

| # | Criterio | Comando |
|---|---|---|
| 1 | Suite del backend verde, incluidas las pruebas `test_e3_*` y el control de `red_activa.inp` | `make test-backend` [AQUALITY] Makefile:20-23 |
| 2 | Pruebas de E3 aisladas | `python -m pytest tests/test_e3_asistente_orquestador.py tests/test_e3_asistente_api.py tests/test_e3_asistente_migracion.py tests/test_e3_asistente_nube.py tests/test_e3_asistente_sin_red.py -q` |
| 3 | Frontend verde | `make test-frontend` [AQUALITY] Makefile:25-26 y, para lo nuevo, `cd frontend/aquality-web && npx vitest run src/features/asistente` |
| 4 | Lint y tipos | `make lint` [AQUALITY] Makefile:28-35 |
| 5 | Compose válido con y sin perfiles | `make compose-config` y `docker compose -f docker-compose.prod.yml --profile asistente --profile modelo config --quiet` |
| 6 | `NUB` apagado por defecto y `SEU` bloquea (criterio 6 de `R-ETA-03`) | `python -m pytest tests/test_e3_asistente_nube.py -q` |
| 7 | Aprobación sin camino alternativo (`R-AUT-02`) | `python -m pytest tests/test_e3_asistente_orquestador.py -q -k aprobacion` |
| 8 | Red cortada, fidelidad del 100 %, acierto por encima del umbral y rechazo del 100 % (criterios 1–4) | Comando del banco de G-EVA (inspect_ai) contra el despliegue con `--profile asistente --profile modelo` |
| 9 | Cada respuesta en `REG` (criterio 5) | Script de verificación de la cadena de G-REG, más una consulta que cuente las filas de `registro_agente` por `ejecucion_id` del banco |
| 10 | Sin egreso del modelo | `docker compose -f docker-compose.prod.yml --profile modelo exec modelo ollama pull <cualquier-nombre>` debe **fallar**; `docker compose … logs modelo` debe contener `Ollama cloud disabled: true` |
| 11 | E2E del chat (opcional en E3) | `frontend/aquality-web/e2e/contenedor.sh e2e/asistente.spec.ts`, con un spec nuevo y un modelo de prueba en el entorno E2E [AQUALITY] frontend/aquality-web/e2e/contenedor.sh:7-9 |

## G-E3-15 · Riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| Un modelo pequeño elige mal las herramientas (`R-ETA-03`) | No alcanza el umbral del criterio 3 | Lista blanca corta (solo cierre al principio); medir la línea base antes de fijar el umbral; cambiar de modelo solo con el banco |
| Latencia alta en CPU (`R-ETA-03`) | El usuario abandona; la tarea vence | Sondeo con progreso visible; `OLLAMA_KEEP_ALIVE=-1`; límites ajustados con mediciones; publicar latencias solo si se midieron (`R-PRI-05`) |
| El operador espera respuestas de ingeniero (`R-ETA-03`) | Confianza indebida | Procedencia visible, la marca "IA local" y el verificador de fidelidad que bloquea; A1 explica resultados de herramientas, no decide |
| No hay pesos con licencia verificada o hay un cambio de licencia | E3 no puede cerrar los criterios 1–4 | Verificar la licencia en la ficha del modelo concreto antes de instalarlo (`R-CAT-09`); hay varias familias Apache-2.0 candidatas (G-MOD-06) |
| Hardware insuficiente (`R-DEC-03`) | No cabe el modelo junto a la plataforma (21,75 GiB de límites ya reservados) | Las opciones `SI R-DEC-03 = …` de G-MOD-09 |
| El modelo pierde el formato de llamada a herramientas con cierto servidor o plantilla | Llamadas mal formadas | Banco por servidor y modelo; `--jinja`/`--chat-template-file` en llama.cpp, `--tool-call-parser` en vLLM (G-MOD-03, G-MOD-04) |
| Cambios de API de PydanticAI (ya pasó con `MCPServer*` en la v2) | Roturas al actualizar | Versión fijada (2.81.0); actualizar solo con la suite y el banco en verde |
| `aq_otorgar_rls()` devuelve `DELETE` en cada arranque | Una tabla inmutable se podría borrar si falta el disparador | Disparadores obligatorios y prueba en G-E3-13 (H-NUB-01) |
| El verificador de fidelidad bloquea respuestas correctas (redondeos, números en palabras) | Más respuestas bloqueadas | Instrucciones que piden copiar las cifras tal cual; medir en el banco la tasa de bloqueos; no relajar la regla sin decisión (`R-AUT-03`) |
| Exponer la nube por pregunta | Datos fuera de la red por error del usuario | En E3, la decisión es por organización (G-NUB-05); la elección por pregunta queda como pregunta al usuario |

## G-E3-16 · Orden de commits sugerido

Estilo del repositorio: convencional y en español (`docs(plan): …`, `perf(cierre): …`, `fix(login): …`). [AQUALITY] `git log --oneline f9e802d` (por ejemplo `622aea1 perf(cierre): …`, `8e540f5 fix(login): …`).

1. `build(asistente): pydantic-ai-slim[openai,mcp] 2.81.0 en las dependencias del worker`
2. `feat(asistente): migración 0031 con ejecuciones, aprobaciones inmutables y activaciones de la nube`
3. `feat(asistente): cola agentes, límites y rutas en celery_app`
4. `feat(asistente): orquestador con MCPToolset, lista blanca E3 y aprobación denegada por defecto`
5. `feat(asistente): verificador de fidelidad numérica y procedencia (R-AUT-03)`
6. `feat(asistente): tareas ejecutar y reanudar con estado diferido en PostgreSQL`
7. `feat(asistente): API /api/v1/asistente con reautenticación en la decisión`
8. `feat(asistente): NUB apagado por defecto con activación del administrador y paso obligatorio por SEU`
9. `feat(asistente): servicio modelo y worker-agentes en Compose con red aq_modelo sin egreso`
10. `feat(web): chat del asistente con procedencia, tarjeta de herramienta y tarjeta de aprobación`
11. `test(asistente): pruebas sin red, RLS, inmutabilidad y bloqueo de SEU`
12. `ci: cola agentes en el worker de CI y validación de Compose con perfiles`
13. `docs(plan): E3 verificada con el banco y mediciones en el hardware de R-DEC-03`

## G-E3-17 · Esfuerzo `[ESTIMACIÓN]`

| Bloque | Semanas-persona |
|---|---|
| Orquestador: agente, política, estado diferido, verificador y proveedor (G-ORQ) | 1,5 |
| Migración, API y tareas Celery | 1,0 |
| Frontend: chat, procedencia, aprobación y nube | 1,5 |
| MOD: Compose, carga de pesos sin Internet y mediciones en el hardware de `R-DEC-03` | 1,0 |
| NUB y gancho de SEU (sin el filtro, que es de G-SEU) | 0,5 |
| Pruebas, CI y corrida del banco con el modelo real (con G-EVA) | 1,0 |
| Seguridad, documentación y ajustes tras el banco | 0,5 |
| **Total** | **7** (rango 6–8) |

**Comparación con `R-ETA-07`:** el roadmap estima 5–7 semanas-persona para E3. [AQUALITY] docs/horizonte/AQUALITY_ROADMAP.md:889. Esta estimación queda **en el borde superior**. La razón es que E3 construye también el mecanismo de aprobación con reautenticación (usado en E5) y `NUB` con su activación. No incluye `HER`, `MCP`, `REG` ni `EVA` (E2), ni el filtro `SEU`, ni la compra o preparación del hardware.

---

## Hallazgos para 11-HALLAZGOS

1. **H-E3-01 · Alcance de la aprobación en E3.** E3 es A0/A1, así que ninguna herramienta de producción requiere aprobación. El mecanismo (`approval_required`, estado diferido, reautenticación e inmutabilidad) se construye y se prueba en E3 con una herramienta de prueba, y se usa desde E5. Es una aclaración, no una contradicción con `R-ARQ-02.01`.
2. **H-E3-02 · Sondeo en lugar de streaming.** El roadmap no fija el mecanismo. Se elige sondeo porque la respuesta no debe mostrarse antes de verificar las cifras (`R-AUT-03`) y porque es el patrón del frontend (G-E3-03).
3. **H-E3-03 · La lista `--queues` del worker de CI está escrita a mano.** Hay que añadir `agentes`, o las pruebas que encolan ejecuciones no terminarán. [AQUALITY] .github/workflows/ci.yml:127-131
4. **H-E3-04 · Convenciones de tipos.** El SQL ejecutado usa `bigserial` y `varchar(255)`. El repositorio usa `SERIAL` y `tareas_async.id varchar(50)`, con `referencia_id integer`. Hay que alinearlo al integrar (G-E3-05).
5. **H-E3-05 · El roadmap pide en E3 "Cada respuesta deja su registro en `REG`" (criterio 5),** pero `REG` lo entrega E2 o E0 según el texto (`R-ETA-02` dice "de E0"; el brief asigna su diseño al subagente HER/MCP/REG). E3 depende de que la función de inserción en `registro_agente` exista antes de empezar.
6. Los hallazgos técnicos de ORQ, MOD y NUB (H-ORQ-01 a H-ORQ-05, H-MOD-01 a H-MOD-05, H-NUB-01, H-SEU-01 y H-EVA-01) están en `10-TRANSVERSAL.md` (parte 2) y aplican a esta etapa.

**Quedó `[NO VERIFICADO]` en esta etapa:**
- Los criterios 1–4 de `R-ETA-03` con un modelo real. No hay pesos: huggingface.co, ollama.com y registry.ollama.ai están bloqueados en esta sesión. Hace falta el hardware de `R-DEC-03` y un modelo con licencia verificada.
- Enganche del progreso con `process_tool_call` (G-E3-07).
- Que `/watermain` pueda abrir una red y una tubería desde la URL (G-E3-08).
- Inmutabilidad tras `aq_otorgar_rls()` en una base completa del repositorio, porque el spike usó un esquema mínimo.
- Cómo se cachean los pesos en el runner del banco con el modelo real (G-E3-10).

**Preguntas:**
- Para el usuario: ¿qué roles ven el asistente en E3? Se propone `admin`, `ingeniero` y `operador` para preguntar, y también `gerencia` para leer.
- Para el usuario: ¿la nube se decide por organización (propuesta para E3) o también por pregunta?
- Para el ingeniero del piloto: ¿qué 10–20 preguntas de cierre reales deben estar en el banco desde el primer día (G-EVA)?

## Versiones usadas

| Paquete o imagen | Versión exacta | Licencia verificada y dónde | Fuente |
|---|---|---|---|
| pydantic-ai-slim (extras `openai`, `mcp`) | 2.81.0 | MIT: metadatos del wheel y PyPI | https://pypi.org/project/pydantic-ai-slim/2.81.0/ |
| mcp | 2.3.0 (transitiva; servidor de prueba) | MIT: metadatos del wheel | https://pypi.org/project/mcp/2.3.0/ |
| fastmcp-slim | 4.2.5 (transitiva) | Apache-2.0: metadatos del wheel | https://pypi.org/project/fastmcp-slim/4.2.5/ |
| openai | 3.68.0 (transitiva) | Apache-2.0: metadatos del wheel | https://pypi.org/project/openai/3.68.0/ |
| pydantic-settings | 2.16.4 (igual que el lock) | No revisada aquí; ya está en el lock del repo | requirements-api.lock:1609 |
| celery | 5.7.0 (igual que el lock) | BSD-3-Clause: metadatos del wheel | requirements-api.lock:100 |
| psycopg / psycopg-binary | 3.3.9 (igual que el lock) | LGPL-3.0-only: metadatos del wheel | requirements-api.lock:1384-1388 |
| ollama/ollama | 0.40.22, `sha256:d7edb5650ebf7affccf385e66c64dd65c73bb4d49b8d56f9d1250f5873ffcc06` | MIT: LICENSE en el tag | Docker Hub; GitHub raw |
| ghcr.io/ggml-org/llama.cpp | `server-b13209` (alternativa; no ejecutada) | MIT (`R-CAT-06`) | ghcr |
| vllm/vllm-openai | `v0.35.0` (solo con GPU; no ejecutado) | Apache-2.0: PyPI | Docker Hub; PyPI |
| PostgreSQL (spike) | 18.6 (imagen `postgis/postgis:18-3.6`) | PostgreSQL License | Imagen del entorno |
| valkey (spike) | 9.0.8-alpine | No revisada aquí | Docker Hub |
| Docker Compose (spike) | 5.8.1 | No revisada aquí | `docker compose version` |
| Python | CPython 3.14.6 | PSF | uv |
