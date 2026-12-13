# 07 · E4 — Telemetría de solo lectura: diseño exacto sobre el código real

| Campo | Valor |
|---|---|
| ID del documento | `G-E4` (archivo `07-E4-TELEMETRIA.md`) |
| Versión | 0.1 |
| Fecha | 2026-12-12 (spikes del 2026-12-12 y 2026-12-13 UTC) |
| Base de código | `f9e802d` (el `src/` de `HEAD f9aa21f` es idéntico) |
| Estado | borrador para revisión |
| Cumple | `R-ETA-04` (§9.6 del roadmap), `R-AUT-04` (§8.4), `R-AUT-02.07`, `R-PRI-01` a `R-PRI-06`, `R-DEC-04` (sin decidirla), `R-ETA-07` (esfuerzo) |
| Detalle técnico en | `10-TRANSVERSAL.md` (parte 5) (`G-ING-01` a `G-ING-12`, `G-SER-01` a `G-SER-30`) |

Convenciones (las mismas de `03-E0`):

- `[AQUALITY] ruta:línea` se verificó con `grep -n`/`sed -n` sobre una copia local del repositorio, que es de solo lectura.
- `[EJECUTADO](evidencia/ing-ser/…)` remite a la salida guardada.
- Lo que no se ejecutó va como `[ESTIMACIÓN]` (pseudocódigo o lista de campos) o como `[NO VERIFICADO]` con su causa.
- Los IDs `G-E4-01` a `G-E4-17` son las 17 secciones de la plantilla. Los IDs desde `G-E4-20` son decisiones y pasos dentro de ellas.
- "La copia" es `repo f9e802d` + parches de E0 (`0021`–`0025`) + parches de E4. Corre sobre PostgreSQL 18.6 + PostGIS 3.6.4 + pg_partman 5.5.1 y Valkey 9.0.8.

**Resumen.** El spike comprobó lo siguiente:

- **Extremo a extremo:** un lector OPC UA de solo lectura (asyncua 2.2.0, `SignAndEncrypt`, usuario de rol lectura) empujó lotes al endpoint **existente** `POST /api/v1/telemetria/ingesta` con una cuenta de servicio `aqs_` de E0. Fueron 4 lotes, 17 lecturas aceptadas, y el reenvío del último lote no duplicó nada [EJECUTADO](evidencia/ing-ser/22_e2e_opcua_a_ingesta.out.txt).
- **Escritura OT:** el usuario lector no pudo escribir ni llamar métodos (`BadUserAccessDenied`) [EJECUTADO](evidencia/ing-ser/05_opcua_solo_lectura.out.txt).
- **Pruebas de la ingesta:** la extensión del endpoint pasa 17 comprobaciones en 4 pruebas [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt):
  - lista heredada;
  - lote idempotente;
  - aislamiento entre organizaciones;
  - 401, 403 y 422;
  - camino JWT intacto;
  - dato tardío agregado.
- **Suite existente:** de 182 pruebas, pasan 173. Fallan 7 de F8 previstas en la ruta pg_partman, 1 de F8 por el `pg_dump` 16 del entorno frente al servidor 18 y la de `/health`, porque no hay worker [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt).
- **Migraciones:** `0032` y las dos variantes de `0033` se aplicaron sobre la cadena real 0001–0025 con verificación de RLS [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt), [EJECUTADO](evidencia/ing-ser/18c_e4_tsdb.out.txt).
- **Fallo del repo que E4 corrige:** cerrar una alerta sin motivo hoy funciona. Con `0032` la base lo impide y `PATCH /alertas/{id}/atender` exige motivo [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt).

---

## G-E4-01 · Objetivo y `R-ETA` que cumple

Cumple `R-ETA-04`. Objetivo del roadmap: "Recibir datos del SCADA del operador sin tocar la OT, y correr F15 y A3 sobre datos reales" [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:850`.

| Salida de `R-ETA-04` [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:853` | ID de diseño | Estado al cierre de esta guía |
|---|---|---|
| **F18:** conector de empuje unidireccional | `G-E4-20`, `G-E4-21`, `G-ING-03` a `G-ING-10` | Lector OPC UA y extensión del endpoint ejecutados; MQTT ejecutado en el broker; búfer persistente en diseño |
| Calidad de datos (huecos, saltos, fuera de rango) | `G-E4-23`, `G-E4-25`, `G-ING-11` | Esquema y tipos de alerta ejecutados; tarea `vigilar_ingesta` en pseudocódigo |
| **F19:** partición de series según `R-DEC-04` | `G-E4-05`, `G-SER-10` a `G-SER-24` | Dos rutas ejecutadas como migración; la decisión es del usuario |
| Alertas A3 con evidencia | `G-E4-26`, `G-E4-27` | Cierre con resultado, motivo y persona ejecutado; evidencia en `alertas.detalle` ejecutada en SQL |

Autonomía: A3 (`R-ETA-07`) [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:890`. Las alertas las genera una herramienta determinista. Ningún modelo de lenguaje produce ni cierra una alerta (`R-PRI-01`, `R-AUT-02.07`).

## G-E4-02 · Prerrequisitos y compuertas

Cumple `R-ETA-04` (dependencias "E1; cuentas de servicio; acuerdo técnico con el operador; `R-DEC-04`") [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:851`.

| Prerrequisito | Qué bloquea | Fuente |
|---|---|---|
| **E0 integrada:** `0021` (`aq_permisos_rls`), `0024` (`cuentas_servicio`) y `api.core.cuentas_servicio` | Todo E4: la cuenta `aqs_` y `aq_permisos_rls` | `G-E0-21`, `G-E0-37` |
| Compuerta `R-COMP-01` cerrada (entrada a E1) | E1 y, por lo tanto, E4 | `03-E0`, roadmap §9.2 |
| **E1:** F15 (residuo modelo-medición, CUSUM, caudal nocturno) | "Hecho cuando" 4 (`G-E4-27`); no bloquea la ingesta | `04-E1-ANALITICA.md`, `10-TRANSVERSAL.md` (parte 4) (`G-ANA-07`, `G-ANA-08`) |
| **Acuerdo técnico con el operador:** DMZ, conducto C1a o C1b, diagrama firmado, usuario OPC UA de lectura o usuario MQTT, puntos y periodos | El despliegue del conector y "Hecho cuando" 1–3 | `G-ING-02`, `G-ING-04` |
| **`R-DEC-04` decidida** | Solo `0033` y lo que depende de ella (`G-E4-05`, `G-E4-10`). `0032`, el endpoint y el conector pueden avanzar antes | `G-SER-30` |
| `R-DEC-05` (despliegue en el servidor del operador o en la nube) | El destino del conducto C2 (URL de la API). No cambia el diseño | Roadmap `R-DEC-05` |

## G-E4-03 · Diseño: componentes y cómo se conectan al código actual

Cumple `R-ETA-04` y `R-AUT-04`.

```
DMZ del operador                                   Aquality (código actual + E4)
┌───────────────────────────┐   HTTPS  Bearer aqs_  ┌───────────────────────────────────────────────────────┐
│ conector-dmz (G-E4-20)    │──────────────────────►│ routers/telemetria.py  POST /ingesta  (G-E4-21)         │
│  lector OPC UA (asyncua)  │                       │   └ usuario_o_cuenta → cuentas_servicio (E0) | require_role│
│  o suscriptor MQTT local  │◄── 200/401/403/422 ───│ services/telemetria_ingesta.ingerir                     │
│  búfer local, reintentos  │                       │   ├ INSERT … ON CONFLICT  → telemetria_raw (G-E4-05)    │
└───────────────────────────┘                       │   └ INSERT telemetria_lotes (G-E4-22)                   │
                                                    │ Celery general: agregar_fusionar_telemetria (G-E4-24)   │
                                                    │                 vigilar_ingesta (G-E4-25)               │
                                                    │                 mantener_particiones (+pg_partman)      │
                                                    │ alertas: calidad_dato / ingesta_detenida / desviación   │
                                                    │   PATCH /alertas/{id}/atender con motivo (G-E4-26)      │
                                                    └───────────────────────────────────────────────────────┘
```

Puntos de anclaje en el código actual:

- **Endpoint:** `POST /api/v1/telemetria/ingesta` [AQUALITY] `src/api/routers/telemetria.py:106-110`, que hoy exige `require_role(["admin", "ingeniero"])`. Se extiende sin romper el camino de personas (`G-E4-21`, `G-ING-09`).
- **Servicio:** `ingerir()` [AQUALITY] `src/api/services/telemetria_ingesta.py:25-84`, que hoy inserta sin `ON CONFLICT` (L62). Pasa a ser idempotente (`G-ING-10`).
- **Agregación y fusión:** `agregar_fusionar_telemetria` [AQUALITY] `src/api/tasks/telemetry_tasks.py:42`. La agregación cambia para datos tardíos (`G-E4-24`). Las alertas de desviación (L148-160) pasan a llevar evidencia (`G-E4-26`).
- **Particionado:** `api.services.particionado` [AQUALITY] `src/api/services/particionado.py:39` y la tarea `particiones-mensuales` [AQUALITY] `src/core/celery_app.py:189-192` (`G-SER-13`).
- **RLS:** contexto por transacción con `set_config('role', …, true)` [AQUALITY] `src/api/core/rls.py:149-152`. La cuenta de servicio usa `rls.de_organizacion(org, None)` (`G-E0-37`). La beat corre en modo sistema.
- **Alertas:** `alertas.atender` [AQUALITY] `src/api/services/alertas.py:163-195` y `PATCH /api/v1/alertas/{id}/atender` [AQUALITY] `src/api/routers/alertas.py:86-98`.

## G-E4-04 · Archivos a crear y a modificar

Cumple `R-ETA-04`. "Ejecutado" significa que el cambio existe en la copia del spike y corrió [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt).

| Ruta | Acción | Contenido | Estado |
|---|---|---|---|
| `alembic/versions/0032_telemetria_conector.py` | Crear | `puntos_telemetria`, `telemetria_lotes`, tipos de alerta y cierre con motivo (`G-E4-05`) | [EJECUTADO](evidencia/ing-ser/15_mig_e4_1_telemetria_conector.py) |
| `alembic/versions/0033_telemetria_partman.py` **o** `…_telemetria_timescaledb.py` | Crear (solo la de la opción elegida) | `G-SER-11` / `G-SER-22` | [EJECUTADO](evidencia/ing-ser/16_mig_e4_2_telemetria_partman.py) / [EJECUTADO](evidencia/ing-ser/17_mig_e4_2_telemetria_timescaledb.py) (sin bajada) |
| `src/api/core/cuentas_servicio.py` (de E0) | Modificar | Agregar `usuario_o_cuenta(roles, alcance)` | Ejecutado |
| `src/api/routers/telemetria.py` | Modificar | `calidad_dato` como `Literal`, `calidad_origen`, `LecturaLote`, `LoteTelemetria`, unión de cuerpos y dependencia `usuario_o_cuenta` | Ejecutado |
| `src/api/services/telemetria_ingesta.py` | Modificar | `ON CONFLICT`, conteo de aceptadas y duplicadas, registro en `telemetria_lotes` y un solo `commit` | Ejecutado |
| `src/api/tasks/telemetry_tasks.py` | Modificar | Agregación por ventanas tocadas por `recibido_en`. En la ruta TimescaleDB, quitar el paso 1 | Ejecutado (pg_partman); [ESTIMACIÓN] (TimescaleDB) |
| `src/api/services/particionado.py` | Modificar (solo pg_partman) | `TABLAS_PARTMAN` y `mantener_partman()` | Ejecutado |
| `src/api/schemas/alertas.py`, `src/api/services/alertas.py` | Modificar | `cierre_resultado` y `cierre_motivo`; `atender()` exige un motivo de 10 o más caracteres y guarda `cerrada_por_id` | Ejecutado |
| `src/api/tasks/telemetry_tasks.py` (tarea nueva `vigilar_ingesta`) | Crear función | Huecos y saltos con alerta (`G-E4-25`) | [ESTIMACIÓN] |
| `src/api/routers/telemetria.py` (rutas nuevas `GET/POST /puntos` y `GET /lotes`) | Modificar | `G-E4-06` | [ESTIMACIÓN] |
| `src/core/celery_app.py` | Modificar | Beat: quitar `telemetria-limpieza-raw`, agregar `telemetria-vigilancia`; `LIMITES` | [ESTIMACIÓN] |
| `docker/postgres/Dockerfile` | Crear (solo pg_partman) | Imagen derivada de `postgis/postgis:18-3.6@sha256:4a43…` con el SQL de pg_partman 5.5.1 (`G-SER-10`) | [EJECUTADO](evidencia/ing-ser/10_imagen_partman.Dockerfile.txt) |
| `docker-compose.yml`, `docker-compose.prod.yml`, `.github/workflows/ci.yml` | Modificar | Imagen de PostgreSQL según `R-DEC-04` (`G-E4-10`) | [ESTIMACIÓN] |
| `conectores/dmz/` (paquete aparte con su `pyproject.toml` y su lock) | Crear | Conector de la DMZ (`G-E4-20`) | Núcleo [EJECUTADO](evidencia/ing-ser/22b_lector_opcua_a_aquality.py); empaquetado [ESTIMACIÓN] |
| `frontend/aquality-web/src/features/telemetria/` | Modificar o crear | Estado de la ingesta, puntos y cierre de alertas con motivo (`G-E4-08`) | [ESTIMACIÓN] |
| `tests/test_e4_ingesta.py` | Crear | A partir de la prueba del spike (`G-E4-13`) | [EJECUTADO](evidencia/ing-ser/21_test_e4_spike_ingesta.py) |
| `tests/test_f08_particionado.py`, `tests/test_f10a_servicios.py`, `tests/test_f13_organizaciones.py` | Modificar | `G-E4-13` | f10a ejecutado; f08 y f13 [ESTIMACIÓN] |

## G-E4-05 · Modelo de datos: tablas, columnas, índices, RLS y migraciones

Cumple `R-ETA-04` (F18, F19) y `R-AUT-02.07`.

### Migraciones (marcadores del brief; las renumera el coordinador)

| Marcador y nombre propuesto | En el spike | `down_revision` | Longitud tras renumerar (máx. 32) |
|---|---|---|---|
| `0032_telemetria_conector` | `e401_telemetria_conector` | La última de E0–E3 (en el spike, `0025_vistas_bi`) | p. ej. `0026_telemetria_conector` = 24 |
| `0033_telemetria_partman` (**SI R-DEC-04 = pg_partman**) | `e402_telemetria_partman` | `0032_telemetria_conector` | p. ej. `0027_telemetria_partman` = 23 |
| `0033_telemetria_timescaledb` (**SI R-DEC-04 = TimescaleDB**) | `e402_telemetria_timescaledb` | `0032_telemetria_conector` | p. ej. `0027_telemetria_timescaledb` = 27 |

Las dos variantes de `0033` son excluyentes: se integra solo la de la opción elegida. Las dos tienen la misma `down_revision`.

### `0032_telemetria_conector` [EJECUTADO](evidencia/ing-ser/15_mig_e4_1_telemetria_conector.py)

**`puntos_telemetria`:** los puntos que empuja el conector.

- **Columnas:**
  - `id SERIAL PK`;
  - `red_id INTEGER NOT NULL REFERENCES redes ON DELETE CASCADE`;
  - `nodo_id VARCHAR(50) NOT NULL`;
  - `tipo_sensor VARCHAR(20) NOT NULL CHECK IN ('presion','caudal','cloro')`;
  - `codigo VARCHAR(100) NOT NULL`, el tag acordado con el operador;
  - `unidad_origen VARCHAR(10) NOT NULL CHECK IN ('mca','kPa','bar','psi','L/s','m3/h','mg/L')`;
  - `rango_min`, `rango_max` y `salto_max` como `NUMERIC(10,4)`;
  - `periodo_esperado_s INTEGER NOT NULL DEFAULT 300 CHECK BETWEEN 1 AND 86400`;
  - `activo BOOLEAN NOT NULL DEFAULT TRUE`;
  - `creado_en TIMESTAMPTZ`.
- **Restricciones:**
  - FK `(red_id, nodo_id) → nodos(red_id, id) ON DELETE CASCADE`;
  - `UNIQUE (red_id, codigo)` y `UNIQUE (red_id, nodo_id, tipo_sensor)`.
- **RLS:** `aq_aislamiento` por red (`red_id = ANY ((SELECT aq_redes_visibles())::integer[])`), el patrón de 0016.

**`telemetria_lotes`:** un registro por lote.

- **Columnas:**
  - `id BIGSERIAL PK`;
  - `organizacion_id NOT NULL`, que llena el disparador `aq_completar_organizacion('red_id','redes','org')`;
  - `red_id NOT NULL`;
  - `cuenta_servicio_id REFERENCES cuentas_servicio ON DELETE SET NULL`;
  - `id_lote UUID` y `conector VARCHAR(100)`;
  - `recibido_en`;
  - `lecturas`, `aceptadas`, `duplicadas`, `rechazadas` y `marcadas`;
  - `ts_min`, `ts_max` y `retraso_max_s`;
  - `errores JSONB`.
- **Restricciones e índices:** `UNIQUE (organizacion_id, id_lote)` e índice `(red_id, recibido_en DESC)`.
- **RLS:** por organización y red.
- **Permisos:** `aq_permisos_rls` = `{SELECT, INSERT}`. Un lote no se corrige ni se borra desde la API.

**`alertas`:**

- **Tipos nuevos** `ingesta_detenida` y `calidad_dato`, que se agregan al `CHECK` de [AQUALITY] `alembic/sql/0001_esquema_base.sql:148`.
- **Columnas nuevas:**
  - `cierre_resultado VARCHAR(20) CHECK IN ('atendida','descartada','falsa_alarma')`;
  - `cierre_motivo TEXT`;
  - `cerrada_por_id INTEGER REFERENCES usuarios(id) ON DELETE RESTRICT`.
- **`ck_alertas_cierre_con_motivo`** = `atendida_en IS NULL OR (cierre_resultado IS NOT NULL AND coalesce(length(btrim(cierre_motivo)), 0) >= 10 AND cerrada_por_id IS NOT NULL)`, declarada `NOT VALID`: no revisa las alertas que se atendieron antes de E4.

Comprobado [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt), [EJECUTADO](evidencia/ing-ser/18c_e4_tsdb.out.txt):

- **Puntos y lotes:**
  - la org 1 no crea puntos en la red de la org 2;
  - la org 2 no ve puntos ni lotes de la org 1;
  - un `id_lote` repetido viola `uq_telemetria_lotes_id_lote`;
  - un `UPDATE` de un lote da `permission denied`.
- **Cierre de alertas:**
  - cerrar sin motivo, con el motivo en NULL o con un motivo de 9 caracteres viola la restricción;
  - cerrar con resultado, motivo y persona funciona;
  - borrar a la persona que cerró da `RestrictViolation`.

Dos correcciones que salieron del spike:

1. **Motivo NULL.** `length(btrim(NULL)) >= 10` da NULL, y un `CHECK` lo acepta. Por eso se usa `coalesce(…, 0)` [EJECUTADO](evidencia/ing-ser/19_check_motivo.out.txt).
2. **Borrar a quien cerró.** `ON DELETE SET NULL` en `cerrada_por_id` haría fallar el borrado de un usuario que cerró alertas, porque el `SET NULL` viola la restricción de cierre. Se usa `RESTRICT`, y la persona que cerró no se puede borrar mientras exista la alerta [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).

### `0033`: según `R-DEC-04`

- **SI R-DEC-04 = pg_partman:** `telemetria_raw` particionada por pg_partman, con clave natural, `calidad_dato` cerrada, `calidad_origen`, BRIN, retención de 13 meses, RLS de 0016 y bajada al particionado nativo. Detalle en `G-SER-11` y `G-SER-12`.
- **SI R-DEC-04 = TimescaleDB:** hypertable `telemetria_lecturas` sin permisos para `aquality_rls`, vistas `telemetria_raw` y `telemetria_promedios` (`security_barrier` + filtro), columnstore, agregado continuo `telemetria_5min`, políticas y cambio de `aq_permisos_rls`/`aq_otorgar_rls()`. Detalle en `G-SER-21` y `G-SER-22`. **Requisito antes de integrar:** escribir su bajada.

## G-E4-06 · Contratos de API: endpoints y esquemas Pydantic

Cumple `R-ETA-04`, `R-EST-03.06` y `R-AUT-02.07`.

| Endpoint | Autenticación | Cuerpo y respuesta | Estado |
|---|---|---|---|
| `POST /api/v1/telemetria/ingesta` | `usuario_o_cuenta(["admin","ingeniero"], "telemetria:escribir")` | `list[LecturaSchema]` (heredado) o `LoteTelemetria`. Respuesta: `recibidos`, `aceptadas`, `duplicadas`, `rechazados`, `errores`, `timestamp` y, con lote, `id_lote` y `lote_repetido`. Detalle en `G-ING-08` | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| `PATCH /api/v1/alertas/{id}/atender` | `require_role(ROLES)`, sin cambios | `AlertaUpdate` + `cierre_resultado: Literal["atendida","descartada","falsa_alarma"] = "atendida"` + `cierre_motivo: str \| None` (máx. 1000). Sin un motivo de 10 o más caracteres, 422. Guarda `cerrada_por_id = usuario["id"]` | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) (`test_f10a_servicios.py` adaptada: 81 aprobadas) |
| `GET /api/v1/telemetria/lotes?red_id=&desde=&limit=` | `require_role(["admin","ingeniero","operador"])`; **no** acepta cuentas de servicio | Lista de `telemetria_lotes` con todas sus columnas salvo `errores` (que va resumido) | [ESTIMACIÓN] lista de campos |
| `GET /api/v1/telemetria/puntos?red_id=` | `require_role(["admin","ingeniero","operador"])` o `usuario_o_cuenta(…, "telemetria:escribir")`, para que el conector baje su mapa | Lista de `puntos_telemetria` | [ESTIMACIÓN] |
| `POST/PATCH /api/v1/telemetria/puntos` | `require_role(["admin","ingeniero"])` | Campos de `puntos_telemetria` | [ESTIMACIÓN] |

Ninguna ruta de lectura de series acepta el token `aqs_` con alcance `telemetria:escribir`. Una cuenta comprometida no puede leer datos (`G-ING-12`).

## G-E4-07 · Tareas Celery y colas

Cumple `R-ETA-04`. Todo va en la cola `general`, como hoy: `api.tasks.telemetry_tasks.*` [AQUALITY] `src/core/celery_app.py:100` y `particiones_tasks.*` (L105). No usa la cola `agentes`.

| Tarea | Cambio | Beat | `LIMITES` | Estado |
|---|---|---|---|---|
| `agregar_fusionar_telemetria` [AQUALITY] `src/api/tasks/telemetry_tasks.py:42` | **pg_partman:** agrega las ventanas tocadas por `recibido_en > NOW() - 10 min` (`G-E4-24`). **TimescaleDB:** se quita el paso 1 (lo hace el agregado continuo) y quedan fusión y alertas | Igual, cada 5 min [AQUALITY] `src/core/celery_app.py:184-187` | (240, 270), igual [AQUALITY] `src/core/celery_app.py:62` | pg_partman [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt); TimescaleDB [ESTIMACIÓN] |
| `mantener_particiones` | **pg_partman:** `particionado.mantener()` llama además a `mantener_partman()` (`G-SER-13`) | Igual, 2:20 | (270, 300) | [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt) |
| `limpiar_telemetria_raw` [AQUALITY] `src/api/tasks/telemetry_tasks.py:174` | **Quitar del beat** en las dos rutas: la retención va por partición o por política TSL. Pregunta abierta (`G-E4-15`) | Quitar `telemetria-limpieza-raw` [AQUALITY] `src/core/celery_app.py:193-196` | Quitar L63 | [ESTIMACIÓN] |
| `vigilar_ingesta` (nueva) | Huecos y saltos (`G-E4-25`) | `telemetria-vigilancia`, `crontab(minute="*/5")` | (240, 270) [ESTIMACIÓN] | [ESTIMACIÓN] |

## G-E4-08 · Pantallas del frontend

Cumple `R-ETA-04` y `R-AUT-02.07`. Todo es [ESTIMACIÓN]; no hubo spike del frontend.

- **Hoy existe:** la página `/telemetria` [AQUALITY] `frontend/aquality-web/src/app/(platform)/telemetria/page.tsx:7-8`, que muestra `TelemetriaPanel`. Ese panel ya menciona la ingesta HTTP [AQUALITY] `frontend/aquality-web/src/features/telemetria/TelemetriaPanel.tsx:157` y consulta `/sensores` con `useTelemetria` [AQUALITY] `frontend/aquality-web/src/hooks/useTelemetria.ts:35-42`.
- **Ninguna pantalla llama hoy a `PATCH /alertas/{id}/atender`.** Un `grep` de `atender` en `frontend/aquality-web/src` solo encuentra comentarios.

| Pantalla | Dónde | Contenido | Datos |
|---|---|---|---|
| Estado de la ingesta | Sección nueva en `TelemetriaPanel` | Último lote por red, retraso máximo, aceptadas/duplicadas/rechazadas de las últimas 24 h y estado "Sin datos desde …" | `GET /telemetria/lotes` |
| Puntos de telemetría | Administración de la red (admin o ingeniero) | Tabla de puntos: código, nodo, tipo, unidad, rango, salto y periodo | `GET/POST/PATCH /telemetria/puntos` |
| Cierre de alerta | Cola de alertas (`useAlertasActivas` [AQUALITY] `frontend/aquality-web/src/hooks/useAlertasActivas.ts:103-124`) | Diálogo con resultado (atendida, descartada o falsa alarma) y motivo obligatorio de 10 o más caracteres. El botón queda deshabilitado hasta cumplirlo | `PATCH /alertas/{id}/atender` |
| Evidencia de la alerta | Detalle de la alerta | Serie (red, nodo, tipo, desde-hasta, muestras), herramienta, versión, regla y parámetros, leídos de `alertas.detalle` (`G-E4-26`) | `GET /alertas/{id}` (ya existe) |

## G-E4-09 · Configuración y variables de entorno (sin secretos)

Cumple `R-PRI-06`.

| Variable | Dónde | Valor | Estado |
|---|---|---|---|
| `RETENCION_TELEMETRIA_RAW_MESES` | API y worker (ya existe [AQUALITY] `.env.example:162`, `src/core/config.py:37`) | **pg_partman:** alimenta `part_config.retention`, con 0 = sin límite. **TimescaleDB:** no se usa; manda la política de la migración | [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt) |
| `PARTICIONES_MESES_ADELANTE` | Ya existe (`.env.example:160`) | No afecta a `telemetria_raw` con pg_partman (`premake` está en `part_config`) | [ESTIMACIÓN] |
| Línea de comandos de PostgreSQL (solo TimescaleDB) | `docker-compose*.yml`, `command:` | `postgres -c timescaledb.telemetry_level=off` | [EJECUTADO](evidencia/ing-ser/14_tsdb_telemetria_off.out.txt) |
| Configuración del conector (en la DMZ, **no** en Aquality) | Archivo del conector | URL de la API, token `aqs_` (secreto del operador), URL OPC UA, rutas de certificado y clave, usuario OPC UA, o host/usuario MQTT, mapa de puntos, tamaño de lote (≤ 5000), periodo de envío y ruta del búfer | Campos [ESTIMACIÓN]; los de OPC UA ejecutados en el lector |

No se agrega ninguna variable con credenciales OT al `.env` de Aquality ("Hecho cuando" 2).

## G-E4-10 · Cambios en Compose y en CI

Cumple `R-DEC-04` y `R-PRI-04`.

**SI R-DEC-04 = pg_partman:**

- El servicio `postgres` pasa de `image: postgis/postgis:18-3.6@sha256:4a43…` [AQUALITY] `docker-compose.yml:9` a `build: docker/postgres` con la imagen derivada (`G-SER-10`). Mismo volumen y misma base: no hace falta restaurar.
- **CI:** los servicios de PostgreSQL de `ci.yml` usan `postgis/postgis:18-3.6` [AQUALITY] `.github/workflows/ci.yml:41,289`. Un servicio de GitHub Actions no se construye en el propio job. [ESTIMACIÓN] Se publica la imagen derivada en el registro del proyecto con digest, o se arranca con `docker run` en un paso previo.
- `make compose-config` debe seguir pasando.

**SI R-DEC-04 = TimescaleDB:**

- `image: timescale/timescaledb-ha:pg18.7-ts2.32.3@sha256:861802f3…` más `command: postgres -c timescaledb.telemetry_level=off`.
- Cambio de base y de volumen, con respaldo y restauración (`G-SER-20`) **[NO VERIFICADO]**.
- La misma imagen en CI.

**Conector (las dos rutas):** imagen propia `conectores/dmz` con su lock (asyncua 2.2.0, httpx 0.29.0, aiomqtt 2.5.1 si se usa MQTT). No entra en `docker-compose.yml` de Aquality: se despliega en la DMZ. En CI corre un job aparte con:

- el `grep` de llamadas de escritura de `G-ING-04`, que debe dar 0;
- las pruebas del conector contra el servidor OPC UA de prueba [EJECUTADO](evidencia/ing-ser/01_servidor_opcua_prueba.py).

[ESTIMACIÓN] asyncua es LGPL-3.0+ y Aquality la **distribuye** dentro de la imagen del conector. Hay que incluir el aviso de licencia en `THIRD_PARTY_NOTICES.md` y no modificarla (`G-ING-07`).

## G-E4-11 · Seguridad (IEC 62443)

Cumple `R-AUT-04` y `R-ETA-04` ("Hecho cuando" 1 y 2). El detalle está en `10-TRANSVERSAL.md` (parte 5):

- zonas Z1 (OT), Z2 (DMZ del operador) y Z3 (Aquality);
- conductos C1a, C1b y C2;
- mapeo FR1–FR7 en `G-ING-02`;
- barreras de solo lectura en `G-ING-04`;
- certificados en `G-ING-05`;
- MQTT en `G-ING-06`;
- lo que el conector nunca hace en `G-ING-12`.

Resumen:

- **Ninguna conexión iniciada desde Aquality** hacia la DMZ o la OT. El único conducto que Aquality ve es HTTPS entrante a su API desde la DMZ.
- **Dos barreras independientes contra la escritura OT:** un cliente sin llamadas de escritura y un rol de lectura en el servidor [EJECUTADO](evidencia/ing-ser/05_opcua_solo_lectura.out.txt).
- **Token de alcance mínimo:** `aqs_` con `telemetria:escribir` solo sirve en `/ingesta`. No lee series ni entra a rutas de personas (401) [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt). Revocarlo corta el conducto al momento (prueba 15).
- **Aislamiento entre organizaciones:** una cuenta de la org B no puede escribir en redes de la org A (`nodo_inexistente`, 0 filas) [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt). Las particiones y los chunks no son accesibles por `SELECT` directo (`G-SER-12`, `G-SER-21`).
- **SL objetivo:** lo fija el operador. [ESTIMACIÓN] Esta guía no lo decide.

## G-E4-12 · Observabilidad

Cumple `R-ETA-04` y `R-PRI-05`. Solo se usa lo que ya existe.

- **Log por petición:** `request_completed` con `path`, `status_code` y `duration_ms` [AQUALITY] `src/api/core/logging.py:81`. Se vio en el spike para `/api/v1/telemetria/ingesta` [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt). No se registra el token: la dependencia de E0 solo compara hashes (`G-E0-37`).
- **Registro de negocio:** `telemetria_lotes`, uno por lote, con conteos y `retraso_max_s` (`G-E4-22`). Es la fuente de la pantalla de estado y de `ingesta_detenida`.
- **Logs de Celery:** `[TELEMETRIA] …`, como hoy [AQUALITY] `src/api/tasks/telemetry_tasks.py:100,160`.
- **`/health`** [AQUALITY] `src/api/main.py:159` ya informa la frescura de datos. [ESTIMACIÓN] Se agregaría "último lote por red", sin cambiar el contrato del estado general.
- **Grafana:** ya está en el compose [AQUALITY] `docker-compose.yml:351-352`. [ESTIMACIÓN] Un panel de `telemetria_lotes`. Si se hace, va por las vistas BI de E0 (`G-E0-28`) y no con acceso directo a tablas.
- No se agregan métricas Prometheus en la API ni trazas: hoy la API no las expone. Lo único con `/metrics` de Prometheus es Flower, opcional, en el perfil `monitoreo` de producción [AQUALITY] `docker-compose.prod.yml:386-392`, alimentado por los eventos de Celery [AQUALITY] `src/core/celery_app.py:165-167`. Las tareas de E4 (`vigilar_ingesta`, la agregación) aparecen ahí sin cambios.

## G-E4-13 · Plan de pruebas

Cumple `R-ETA-04` y `R-PRI-05`. **Datos:** solo sintéticos (presión senoidal más ruido) o BattLeDIM/L-Town (CC BY 4.0, ya catalogado en el roadmap [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:343`, usado por E1/ANA). No hay datos de operadores en el repositorio.

| Prueba | Qué comprueba | Estado |
|---|---|---|
| `tests/test_e4_ingesta.py` (de `21_test_e4_spike_ingesta.py`) | Lista heredada con cuenta; reenvío idempotente; mezcla de repetidas y nuevas (`rowcount`); lote nuevo y repetido; registro en `telemetria_lotes`; 422 por hora sin zona, dos redes o calidad fuera de lista; aislamiento entre organizaciones; 403 sin alcance; 401 por token inventado o revocado; JWT admin 200 y operador 403; cuenta en `/fusion` 401; dato tardío agregado | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) (4 pruebas, 17 comprobaciones numeradas) |
| `tests/test_f02_seguridad_acceso.py` sin cambios | La ruta sigue declarando `roles_permitidos`; sin token da 401 | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| `tests/test_f10a_servicios.py`, adaptada | `atender()` sin motivo da 422; con motivo funciona | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| `tests/test_f13_organizaciones.py` | **pg_partman:** pasa, incluida la bajada a 0014. **TimescaleDB:** necesita excepciones (`G-SER-23`) | pg_partman [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt); TimescaleDB [ESTIMACIÓN] |
| `tests/test_f08_particionado.py`, adaptada | **pg_partman:** quitar `telemetria_raw` de `TABLAS` (L47) y de las pruebas de mantenimiento y migración que la nombran (7 de 26 fallan por la ruta; una octava falla por el `pg_dump` 16 del entorno), y agregar pruebas de `mantener_partman`. **TimescaleDB:** quitar `telemetria_raw` de F8 | [ESTIMACIÓN] (la lista de fallos está [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt)) |
| Prueba nueva de zona horaria (solo pg_partman) | Con `TZ=America/Bogota` en PostgreSQL, `run_maintenance` crea límites mensuales en UTC 00:00 | [ESTIMACIÓN]; requisito por `G-SER-13` |
| Prueba de migración ida y vuelta | head → `0032` → head | pg_partman [EJECUTADO](evidencia/ing-ser/23_ida_y_vuelta_e402.out.txt) |
| Conector (job aparte) | Contra el servidor OPC UA de prueba: lectura, suscripción, lote, reintento ante 429 y 5xx, `grep` de escritura en 0, prueba negativa de escritura | [EJECUTADO](evidencia/ing-ser/05_opcua_solo_lectura.out.txt) (ante el sustituto), [EJECUTADO](evidencia/ing-ser/22_e2e_opcua_a_ingesta.out.txt) (ante la API real) |
| MQTT (opcional, job aparte) | ACL, TLS, anónimos y sesión persistente | [EJECUTADO](evidencia/ing-ser/08_mqtt_tls_acl.out.txt) |
| Prueba de carga (`G-E4-28`) | Volumen real del operador | **[NO VERIFICADO]**: se hace con el operador |

## G-E4-14 · Criterios "Hecho cuando", con el comando que los verifica

Cumple `R-ETA-04` ("Hecho cuando" 1–5) [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:855`. Los comandos existen en el repo: `make test-backend` (Makefile L20-23), `make lint-backend` (L30), `make compose-config` (L46-48), `make humo` (L50-51) y `pytest`. Las pruebas nombradas se crean en E4.

| # | Criterio | Cómo se verifica |
|---|---|---|
| 1 | **(R-ETA-04 n.º 1)** El operador firma un diagrama sin conexión entrante de Aquality a su OT, con los conductos de `G-ING-02` | Revisión documental con el operador. No hay comando; el diagrama firmado se archiva en la carpeta de verificación del operador, fuera del repositorio |
| 2 | **(n.º 2)** Aquality no guarda credenciales OT | `pytest tests/test_e4_ingesta.py -k sin_credenciales_ot` [ESTIMACIÓN] (prueba nueva: busca `opc.tcp://`, `mqtts://`, `password_file` y los usuarios OT en `.env.example`, `docker-compose.yml` y `docker-compose.prod.yml`; debe dar 0) y la búsqueda en la base de `G-ING-12` |
| 3 | El endpoint acepta lotes idempotentes con cuenta de servicio sin romper el camino de personas | `pytest tests/test_e4_ingesta.py tests/test_f02_seguridad_acceso.py -q` |
| 4 | Toda alerta cerrada lleva resultado, motivo y persona (`R-AUT-02.07`) | `pytest tests/test_f10a_servicios.py tests/test_e4_ingesta.py -k "alerta or atender" -q` |
| 5 | Aislamiento y migraciones en la ruta elegida de `R-DEC-04` | `pytest tests/test_f13_organizaciones.py tests/test_f08_particionado.py -q` (adaptadas) |
| 6 | Suite completa, lint y compose | `make test-backend`, `make lint-backend`, `make compose-config` |
| 6b | Pantallas de `G-E4-08` (estado de la ingesta, puntos, cierre con motivo) | `npx vitest` en `frontend/aquality-web` y `frontend/aquality-web/e2e/contenedor.sh` [ESTIMACIÓN] (pruebas nuevas por escribir) |
| 7 | **(n.º 3)** La ingesta funciona de forma continua durante el periodo acordado | `make humo` contra el despliegue del piloto (con `BASE_URL`, `HUMO_USUARIO` y `HUMO_PASSWORD`) más el informe de `telemetria_lotes` del periodo, sin alertas `ingesta_detenida` abiertas sin motivo. [ESTIMACIÓN] `scripts/humo_produccion.sh` no cubre hoy la telemetría: hay que agregarle una consulta a `GET /telemetria/lotes` |
| 8 | **(n.º 4)** F15 corre sobre datos reales y cada alerta muestra serie, herramienta y versión | `pytest tests/test_e4_ingesta.py -k evidencia_alerta -q` [ESTIMACIÓN] (toda alerta de origen `telemetria` creada por una tarea tiene `detalle.serie`, `detalle.herramienta` y `detalle.version`) y revisión con datos reales |
| 9 | **(n.º 5)** Prueba de carga con el volumen real medido | Informe de `G-E4-28`. No hay comando de repo; es un script del spike reproducido con el volumen real |
| 10 | El conector no escribe en la OT | Job de CI del conector: `grep` de `G-ING-04` = 0, más la prueba negativa del operador (`G-ING-04`) |

## G-E4-15 · Riesgos

Cumple `R-ETA-04` (riesgos "El operador no tiene DMZ; datos de mala calidad; volumen mayor que el previsto").

| Riesgo | Mitigación | Fuente |
|---|---|---|
| El operador no tiene DMZ | [ESTIMACIÓN] Conector en un equipo dedicado con dos interfaces y cortafuegos, o publicación MQTT saliente desde una pasarela de borde (C1b). Nunca se abre un acceso entrante a la OT | Roadmap §9.6 |
| Datos de mala calidad | `calidad_dato` cerrada, `calidad_origen`, `fuera_rango` en la API, `salto` y huecos en `vigilar_ingesta`. Solo `valido` entra a los promedios | `G-E4-23` |
| Volumen mayor que el previsto | Las cifras del contenedor de prueba (`G-SER-03`) son solo orientativas. Prueba de carga con el volumen real (`G-E4-28`). Con TimescaleDB, compresión; con pg_partman, retención por partición | `G-SER-03` |
| La agregación ignora datos tardíos (hoy) | Agregación por `recibido_en` | `G-E4-24`, [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| **Cerrar alertas cambia de contrato** (`PATCH /atender` exige motivo) | No hay pantalla que lo llame hoy. Las integraciones externas, si existen, deben enviar `cierre_motivo` | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| Retención: hoy se borra a los 7 días | Pregunta para el usuario (meses de serie cruda) antes de quitar `limpiar_telemetria_raw` | `G-SER-01` |
| Las alertas de desviación se repiten cada 5 min | Hoy, `agregar_fusionar_telemetria` inserta una alerta por cada ventana desviada de la última hora en cada corrida, sin deduplicar [AQUALITY] `src/api/tasks/telemetry_tasks.py:110-158`. [ESTIMACIÓN] Antes de insertar, revisar si ya hay una alerta abierta del mismo nodo y tipo | Lectura del código |
| TimescaleDB rompe invariantes de F13 y el contrato de E0 | Excepciones explícitas y una prueba de cero privilegios (`G-SER-23`); coordinarlo con E0 | `G-SER-21` |
| pg_partman calcula límites con la zona de la sesión | Prueba requerida (`G-E4-13`) | `G-SER-13` |
| Pérdida de datos en la DMZ si cae el conector | Búfer persistente con límite y alerta | `G-ING-10` [NO VERIFICADO] |

## G-E4-16 · Orden de commits sugerido

Cumple el estilo del repo: prefijo convencional con ámbito, en español, como `fix(login): …`, `perf(cierre): …` y `docs(plan): …` (`git log` de `f9e802d`). Cada commit deja `make test-backend` en verde.

1. `feat(telemetria): puntos, lotes de ingesta y cierre de alertas con motivo (0032)`. Migración más `schemas/alertas.py`, `services/alertas.py` y la adaptación de `test_f10a_servicios.py`.
2. `feat(ingesta): cuenta de servicio en POST /telemetria/ingesta, lotes idempotentes y calidad cerrada`. `usuario_o_cuenta`, router, servicio y `tests/test_e4_ingesta.py`.
3. `fix(telemetria): la agregación de 5 min incluye los datos que llegan tarde`.
4. `feat(series): telemetria_raw con pg_partman (0033)` **o** `feat(series): telemetria_raw en hypertable de TimescaleDB (0033)`. Migración, imagen o compose, CI, `particionado.py` o la tarea, y adaptación de F8 o F13.
5. `chore(beat): retirar limpiar_telemetria_raw; retención por partición`. Va después de la respuesta del usuario sobre la retención.
6. `feat(telemetria): vigilancia de huecos y saltos con alertas ingesta_detenida y calidad_dato`.
7. `feat(telemetria): GET /lotes y puntos de telemetría`.
8. `feat(web): estado de la ingesta, puntos y cierre de alertas con motivo`.
9. `feat(conector): conector de la DMZ de solo lectura (OPC UA y MQTT) con búfer local`. Paquete `conectores/dmz` y su job de CI.
10. `docs(plan): E4 verificada con el operador (diagrama, carga, periodo continuo)`.

## G-E4-17 · Esfuerzo

[ESTIMACIÓN] en semanas-persona. No incluye el tiempo del operador.

| Bloque | Semanas-persona |
|---|---|
| Migración 1, endpoint, idempotencia, cierre de alertas y pruebas (commits 1–3) | 1,0 |
| Ruta de `R-DEC-04`: migración 2, imagen o compose, CI y adaptación de pruebas (commit 4–5). pg_partman tiene menos trabajo; TimescaleDB requiere además la bajada y las excepciones de F13 | 0,5–1,0 |
| Vigilancia de calidad, rutas `lotes` y `puntos`, evidencia en alertas (commits 6–7) | 1,0 |
| Frontend (commit 8) | 0,5–1,0 |
| Conector de la DMZ: búfer persistente, configuración, empaquetado, MQTT opcional y CI (commit 9) | 1,0–1,5 |
| Puesta en marcha con el operador, prueba de carga e informe (commit 10) | 0,5 |
| **Total** | **4,5–6,0** |

Comparación: `R-ETA-07` estima E4 en **4–6** semanas-persona [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:890`. La estimación cae dentro del rango, en su mitad alta, por el conector con búfer y la ruta de series.

---

## G-E4-20 · Conector de la DMZ

Cumple `R-ETA-04` (F18) y `R-AUT-04`.

- **Núcleo ejecutado** [EJECUTADO](evidencia/ing-ser/22b_lector_opcua_a_aquality.py):
  - suscripción OPC UA cada 500 ms;
  - mapa de `NodeId` a `(red_id, nodo_id, tipo_sensor)`;
  - `calidad_dato` derivada del `StatusCode` (`G-ING-11`);
  - lote cada 2 s con `id_lote` uuid4 y `conector = "<nombre>/<versión>"`;
  - reintento ante 429 y 5xx;
  - reenvío idéntico al final para comprobar la idempotencia.
- **Resultado contra la API real:** 4 lotes con `200` y `aceptadas` igual a `n`. El reenvío dio `aceptadas=0 duplicadas=4 lote_repetido=True` [EJECUTADO](evidencia/ing-ser/22_e2e_opcua_a_ingesta.out.txt).
- **Variante MQTT:** suscriptor local `aquality_ingesta` del broker de la DMZ con el mismo empaquetado de lote (`G-ING-06`). [ESTIMACIÓN] No se ejecutó el puente MQTT → HTTPS completo.
- **Pendiente** [ESTIMACIÓN]:
  - búfer persistente en disco (SQLite o archivo de cola), con tamaño máximo y antigüedad máxima;
  - configuración por archivo;
  - descarga del mapa desde `GET /telemetria/puntos`;
  - un registro local que guarde conteos y nunca valores de credenciales;
  - un servicio del sistema en la DMZ con un usuario sin privilegios.

## G-E4-21 · Extensión del endpoint

Cumple `R-EST-03.06`. Detalle y justificación en `G-ING-08` y `G-ING-09`. Código ejecutado en [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt). Fragmento clave del router, copiado del parche ejecutado (se omite la docstring):

```python
@router.post("/ingesta", response_model=None)
def ingesta_telemetria(
    cuerpo: list[LecturaSchema] | LoteTelemetria,
    db: Session = Depends(get_db),
    current_user: dict = Depends(usuario_o_cuenta(["admin", "ingeniero"], "telemetria:escribir")),
) -> dict[str, Any]:
    cuenta = current_user.get("cuenta_servicio")
    if isinstance(cuerpo, LoteTelemetria):
        lote = {"id_lote": cuerpo.id_lote, "conector": cuerpo.conector}
        return telemetria_ingesta.ingerir(db, [lec.model_dump() for lec in cuerpo.lecturas], lote=lote, cuenta=cuenta)
    return telemetria_ingesta.ingerir(db, [lec.model_dump() for lec in cuerpo], cuenta=cuenta)
```

## G-E4-22 · Registro de lotes y estado de la ingesta

Cumple `R-ETA-04` ("la ingesta funciona de forma continua") y FR6.

`ingerir()` hace lo siguiente, todo en **una sola transacción** con un único `commit` [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt):

1. Inserta las lecturas válidas con `ON CONFLICT DO NOTHING`.
2. Si hay lote, inserta en `telemetria_lotes` con `ON CONFLICT (organizacion_id, id_lote) DO NOTHING RETURNING id`. `lote_repetido = (fila is None)`.
3. Registra `retraso_max_s = now() - ts_min` y `marcadas` (lecturas con `calidad_dato` distinto de `valido`).

Ejemplo verificado: en un lote con lecturas de hace 2 días, `retraso_max_s` es de al menos 2 días y `cuenta_servicio_id` es el de la cuenta que lo envió [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) (prueba 5).

## G-E4-23 · Calidad de datos

Cumple `R-ETA-04` (salida "calidad de datos"). La tabla de condiciones y su estado está en `G-ING-11`. Lo verificado:

- La lista cerrada de `calidad_dato` está en Pydantic y en el `CHECK` de la tabla. Un valor fuera de lista da 422 en la API y `CheckViolation` en la base [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt), [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).
- `calidad_origen` guarda el `StatusCode` crudo. En el extremo a extremo hubo 17 filas con `calidad_origen` no nulo [EJECUTADO](evidencia/ing-ser/22_e2e_opcua_a_ingesta.out.txt).

## G-E4-24 · Agregación de datos tardíos

Cumple `R-ETA-04` y FR7. El cambio, en la ruta pg_partman y en el código actual [EJECUTADO](evidencia/ing-ser/20_parche_e4.diff.txt):

1. Un CTE `ventanas` reúne las ventanas `date_bin('5 minutes', "timestamp", TIMESTAMPTZ '2000-01-01 00:00:00+00')` de las filas con `recibido_en > NOW() - 10 min`.
2. Se recalcula cada ventana completa con `JOIN` a `telemetria_raw` y se hace UPSERT, igual que hoy.

Resultado: una lectura de hace 3 días, recibida ahora, produce su ventana en `telemetria_promedios` [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) (prueba 16), [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).

En la ruta TimescaleDB lo hace el agregado continuo, con `start_offset => '3 days'`. [ESTIMACIÓN] Un dato que llega con más de 3 días de retraso no se reagrega solo: hace falta un `refresh_continuous_aggregate` manual o un `start_offset` mayor.

## G-E4-25 · Vigilancia de huecos y saltos

Cumple `R-ETA-04` (huecos y saltos). [ESTIMACIÓN] pseudocódigo; no se ejecutó.

```
[ESTIMACIÓN] pseudocódigo — tarea vigilar_ingesta (cola general, cada 5 min, modo sistema)
para cada punto activo p de puntos_telemetria:
    ultimo = max("timestamp") de telemetria_raw del punto
    si ahora - ultimo > k × p.periodo_esperado_s  (k a acordar con el operador):
        si no hay alerta ingesta_detenida abierta para (p.red_id, p.nodo_id):
            crear alerta tipo='ingesta_detenida', origen='telemetria',
                 detalle = {serie: {...desde ultimo...}, herramienta: 'vigilar_ingesta', version: <versión>,
                            regla: 'periodo_esperado', parametros: {periodo_esperado_s, k}}
    para las lecturas recibidas en la última corrida, ordenadas por "timestamp":
        si |valor - valor_anterior| > p.salto_max: marcar calidad_dato='salto' (UPDATE de esa fila)
        y crear alerta tipo='calidad_dato' (una abierta por punto como máximo)
```

- **Corrección de calidad tras el insert:** en la ruta TimescaleDB, una fila en un chunk ya comprimido no se puede actualizar de forma barata. [ESTIMACIÓN] Conviene que el salto lo marque el conector o la API antes de insertar, comparando con la última lectura guardada del punto.
- **Lo que existe:** los tipos de alerta y las columnas de `puntos_telemetria` [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).

## G-E4-26 · Alertas A3 con evidencia y cierre con motivo

Cumple `R-ETA-04` ("cada alerta muestra serie, herramienta y versión") y `R-AUT-02.07` [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:760`.

- **Dónde va la evidencia.** `alertas` ya tiene `origen` (con `telemetria` en su `CHECK`) y `detalle jsonb` [AQUALITY] `alembic/sql/0001_esquema_base.sql:143-146`. El spike guardó y leyó una alerta `calidad_dato` con `detalle = {serie: {red_id, nodo_id, tipo_sensor, desde, hasta, muestras}, herramienta, version, regla, parametros}` [EJECUTADO](evidencia/ing-ser/18_verificar_e4.py), [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).
- **Lo que falta.** Las alertas de desviación actuales **no** llevan `detalle` [AQUALITY] `src/api/tasks/telemetry_tasks.py:148-158`. Se agrega la misma estructura, con `herramienta = 'agregar_fusionar_telemetria'` y la versión de la aplicación [ESTIMACIÓN]. F15 de E1 debe escribir la misma estructura (`G-E4-27`).
- **Cierre:** resultado, motivo y persona, exigidos en la base y en la API. La cuenta de servicio no puede cerrar alertas, porque la ruta usa `require_role` (`G-E0-37`) [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt).

## G-E4-27 · F15 sobre datos reales

Cumple `R-ETA-04` ("Hecho cuando" 4). F15 la construye E1 (`10-TRANSVERSAL.md` (parte 4), `G-ANA-07` y `G-ANA-08`), que lee `telemetria_promedios` emparejada con `resultados_simulacion` por `date_bin('1 hour', …)`. E4 garantiza dos cosas:

- **Mismas columnas en las dos rutas:** `telemetria_promedios` conserva sus columnas. Con pg_partman es la tabla de siempre, que ahora también recibe datos tardíos. Con TimescaleDB es una vista con las mismas columnas [EJECUTADO](evidencia/ing-ser/18c_e4_tsdb.out.txt) ("columnas de la vista").
- **Solo datos reales:** solo `calidad_dato = 'valido'` entra a los promedios.

**Contrato con E1** [ESTIMACIÓN]: toda alerta de F15 se crea con `origen = 'telemetria'` y el `detalle` de `G-E4-26`.

## G-E4-28 · Prueba de carga con el volumen real

Cumple `R-ETA-04` ("Hecho cuando" 5) y `R-PRI-05`.

**[NO VERIFICADO]**: el volumen real no se conoce, y no se inventa. Procedimiento [ESTIMACIÓN]:

1. Con el operador: número de puntos, periodo de muestreo y horizonte de retención.
2. Generar ese volumen sintético con [EJECUTADO](evidencia/ing-ser/12_medir_ser.py), ajustando las constantes de puntos y periodo.
3. Medir, sobre la imagen y el servidor del piloto, con la ruta de `R-DEC-04` elegida:
   - ritmo de inserción por la ruta de la app;
   - latencia de `POST /ingesta` con lotes del tamaño del conector;
   - tamaño en disco;
   - consulta horaria de 7 días;
   - duración del mantenimiento o de las políticas.
4. Publicar solo las cifras medidas, con la fecha y la máquina.

---

## Hallazgos para 11-HALLAZGOS

### Contradicciones o correcciones al roadmap y a los contratos

1. **H-E4-01, contrato E0 `aq_permisos_rls`.** La ruta TimescaleDB necesita listas vacías y aplicar `aq_otorgar_rls()` a las vistas; contradice `CHECK cardinality(permisos) > 0` de `G-E0-21` (`H-ING-01`).
2. **H-E4-02, invariantes de F13.** La ruta TimescaleDB requiere excepciones en `tests/test_f13_organizaciones.py:321` y `:344` (`H-ING-02`).
3. **H-E4-03, cierre de alertas.** Hoy `PATCH /alertas/{id}/atender` cierra sin motivo ni persona [AQUALITY] `src/api/services/alertas.py:179-191`. Esto contradice `R-AUT-02.07`, que el roadmap da por "Parcial" [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:760`. Con `0032`, la llamada actual sin motivo falla con `CheckViolation` hasta que se cambia el servicio [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt). Es un cambio de contrato de la API.
4. **H-E4-04, bajada (`downgrade`).** La convención de que las revisiones solo avanzan (`raise NotImplementedError`) vale en el repo para 0001–0014, pero `TestMigracionF27b` baja de head a `0014`. Toda migración posterior a 0014, también las de E4, **debe** tener bajada. La ruta pg_partman la tiene [EJECUTADO](evidencia/ing-ser/23_ida_y_vuelta_e402.out.txt); la TimescaleDB no.
5. **H-E4-05, retención real de la serie cruda: 7 días, no 1 mes** (`H-ING-04`).
6. **H-E4-06, alcance de la cuenta de servicio por organización y no por red** (`H-ING-06`).

### Hallazgos técnicos

7. **H-E4-07:** el `CHECK` de motivo con `length(btrim(x)) >= 10` acepta NULL. Se usa `coalesce` [EJECUTADO](evidencia/ing-ser/19_check_motivo.out.txt).
8. **H-E4-08:** `ON DELETE SET NULL` en la persona que cerró rompe el borrado de usuarios. Se usa `RESTRICT` [EJECUTADO](evidencia/ing-ser/18_e4_partman.out.txt).
9. **H-E4-09:** la agregación actual ignora los datos tardíos y las alertas de desviación se repiten sin deduplicar (`G-E4-15`, `G-E4-24`).
10. **H-E4-10:** `/health` da 503 sin worker de Celery. La prueba transversal de F13 que recorre listados (`TestApi::test_listados_con_la_red_de_b_transversal`) falla por eso en un entorno sin worker. Además, `test_f08_particionado.py::TestMigracionConDatos::test_restauracion_de_respaldo_anterior_a_f8` falló porque el `pg_dump` del entorno del spike es 16.15 y el servidor es 18. CI y el compose deben usar `pg_dump` 18 [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt).
11. **H-E4-11:** la partición `pg_partman` usa otros nombres (`_pYYYYMMDD`, `_default`) que el particionado nativo (`_pYYYYMM`, `_pdefecto`) [EJECUTADO](evidencia/ing-ser/23_ida_y_vuelta_e402.out.txt).

### [NO VERIFICADO], con causa y qué haría falta

- **Búfer persistente del conector, puente MQTT → HTTPS completo y empaquetado del conector:** fuera del alcance del spike.
- **Frontend completo:** no hubo spike de interfaz.
- **`vigilar_ingesta`:** pseudocódigo.
- **Rutas `GET /lotes` y `/puntos`:** solo lista de campos.
- **Ruta TimescaleDB:** bajada, F13 y cambio de volumen.
- **pg_partman con `PGTZ=America/Bogota`:** no se probó.
- **`test_restauracion_de_respaldo_anterior_a_f8` con `pg_dump` 18 en la ruta pg_partman:** el entorno solo tenía `pg_dump` 16.15.
- **Volumen real y prueba de carga:** dependen del operador.
- **Servidor OPC UA real del operador:** roles y prueba negativa en sitio.
- **IEC 62443-3-3 y OPC UA Part 4:** son normas de pago y no se consultaron.

### Preguntas

- **Para el usuario:**
  - `R-DEC-04`: pg_partman o TimescaleDB, con `G-SER-30` como insumo.
  - Meses de retención de la serie cruda.
  - ¿Se retira `limpiar_telemetria_raw`?
- **Para el operador:** conducto C1a o C1b; producto OPC UA; puntos y periodos; SL objetivo; periodo de ingesta continua para "Hecho cuando" 3.
- **Para el ingeniero:**
  - umbral `k` de huecos;
  - ¿el salto se marca en el conector o en Aquality?
  - ¿restringir las cuentas a sus puntos?
  - ¿deduplicar las alertas de desviación?

## Versiones usadas

Las versiones de ING y SER (asyncua, Mosquitto, aiomqtt, paho-mqtt, pg_partman, imágenes de TimescaleDB con digest) están en la tabla "Versiones usadas" de `10-TRANSVERSAL.md` (parte 5). Además, E4 usó en la copia del repo:

| Paquete | Versión exacta | Licencia verificada y dónde | Fuente |
|---|---|---|---|
| Python | 3.14.6 | — | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
| fastapi | 0.165.1 | ya fijada en `02-VERSIONES.md` | ídem |
| starlette | 1.10.0 | ya fijada en `02-VERSIONES.md` | ídem |
| pydantic | 2.14.4 | ya fijada | ídem |
| sqlalchemy | 2.1.9 | ya fijada | ídem |
| alembic | 1.20.1 | ya fijada | ídem |
| psycopg | 3.3.9 | ya fijada | ídem (`rowcount` con `executemany` verificado) |
| pytest | 9.2.0 | ya fijada | ídem |
| httpx | 0.29.0 | ya fijada | ídem |
| uvicorn | 0.55.0 | ya fijada en `02-VERSIONES.md` | [EJECUTADO](evidencia/ing-ser/22_e2e_opcua_a_ingesta.out.txt) |
| postgis/postgis (+ pg_partman 5.5.1) | 18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4 | GPL-2.0+ (PostGIS) y PostgreSQL License (pg_partman) | [EJECUTADO](evidencia/ing-ser/10_imagen_partman.out.txt) |
| valkey/valkey | 9.0.8-alpine | ya fijada [AQUALITY] `docker-compose.yml:41` | [EJECUTADO](evidencia/ing-ser/21_pytest_e4.out.txt) |
