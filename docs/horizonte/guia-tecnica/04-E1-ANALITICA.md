# 04 · E1 · Analítica no generativa

| Campo | Valor |
|---|---|
| ID del documento | `04-E1-ANALITICA` |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` |
| Estado | borrador para revisión |
| Área | `E1` |
| Roadmap | `R-ETA-01` (§9.3), `R-COMP-01` (§9.2), `R-ETA-07` (§9.9), `R-ARQ-02` (componente `ANA`), `R-SOB-01`, `R-BRE-05`, `R-BRE-06`, `R-BRE-09`, `R-MER-08`, `R-CON-16`, `R-EST-02.04`, `R-EST-02.13`, `R-PRI-01`…`R-PRI-06` |
| Diseño de referencia | `10-TRANSVERSAL.md` (parte 4) (`G-ANA-01`…`G-ANA-13`): versiones, funciones, parámetros y de dónde salen. Este archivo fija **qué se construye**: archivos, tablas, endpoints, tareas, pantallas, pruebas y criterios |

Las rutas `evidencia/ana/…` son relativas a la carpeta `docs/horizonte/guia-tecnica/`. Las evidencias `00`…`12` son de los spikes de diseño de `10-TRANSVERSAL.md` (parte 4); las `14`…`21` y `migraciones_e1/` se hicieron para este documento sobre una copia de `f9e802d` con las migraciones 0021–0025 de E0 ya aplicadas, el código real del repositorio (`api.core.database`, `api.core.rls`, `telemetria_ia.series_horarias`, `scripts.comparar_esquemas`) y PostgreSQL 18.6 + PostGIS 3.6 en contenedor. **Todas las cifras de los spikes salen de datos sintéticos o de la red de ejemplo Net3 en un contenedor de prueba; no son métricas del producto** (`R-PRI-05`). Lo que este archivo marca `[ESTIMACIÓN]` es diseño aún no ejecutado.

Las migraciones de la evidencia se llaman `0026`…`0029` porque se encadenaron detrás de `0025_vistas_bi` de E0. En el repositorio llevan los marcadores `0026`…`0029` y el coordinador asigna el número (`G-E1-05`).

---

## G-E1-01 · Objetivo y `R-ETA` que cumple

**Objetivo (`R-ETA-01`, [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:810-820`):** dar valor medible al operador sin IA generativa. Al cerrar E1 existen:

1. **F14 Pronóstico** de caudal por sensor (y por sector cuando haya un único sensor de entrada) con statsforecast y mlforecast en la imagen `api`, sin PyTorch, ajustado **por red dentro del contexto RLS de su organización**, y publicado siempre con su error medido en un periodo reservado de 7 días frente a `SeasonalNaive(168)` (`G-E1-20`, `G-ANA-03`…`G-ANA-06`).
2. **F15 Detección** por residuo modelo–medición y por caudal mínimo nocturno (MNF), ambos con CUSUM unilateral, con parámetros leídos de `auditoria_reglas` (`G-E1-21`, `G-ANA-07`, `G-ANA-08`).
3. **F16 Calibración de rugosidad por grupos** con WNTR, secuencial al escalado de demanda, como **otro** candidato que se aprueba con el flujo actual más la reautenticación de E0, y que se reporta aunque no mejore (`G-E1-22`, `G-ANA-09`).
4. **Balance en IPUF** desde macromedición y facturación **agregada**. La tabla, la carga y la pantalla existen; **el número del IPUF no se calcula mientras la fórmula no esté transcrita del texto oficial** (`G-E1-23`, `G-ANA-10`).
5. **Umbrales** del IANC (30 % y 20 %), de pérdidas reales (15 %) y de desviación de telemetría (15 %) movidos a `auditoria_reglas` como reglas operativas. El IANC simulado y el "CMN" simulado se rotulan como indicadores técnicos del modelo (`G-E1-23`).
6. **Panel de calibración** que dice lo que hace (`R-CON-16`, `G-E1-08`).
7. **N-HiTS fuera del camino principal** y `GET /api/v1/kpis/prediccion_demanda` convertido en lectura de tabla (`G-E1-25`, `G-ANA-12`).

Los cinco puntos de "Hecho cuando" de `R-ETA-01` se mapean uno a uno en `G-E1-14`. El punto 4 queda **parcial** hasta que exista la fórmula del IPUF (ver `G-E1-15` y Hallazgos).

## G-E1-02 · Prerrequisitos y compuertas

| Prerrequisito | Por qué | Estado en `f9e802d` |
|---|---|---|
| `R-COMP-01` superada (lista en `G-E0-38`) | E1 se puede **desarrollar** en paralelo con E0, pero no se **activa** en el piloto antes de la compuerta ([AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:799-808`, `:887`) | Abierto. E1 entra con `ANALITICA_HABILITADA=false` (`G-E1-09`) |
| E0.1 reautenticación al aprobar calibración (`G-E0-20`, `G-E0-36`) | El candidato de rugosidad es un modelo que se aprueba (`R-PRI-02`); E1 reutiliza ese flujo, no crea otro | No existe; lo entrega E0 |
| E0: tabla `aq_permisos_rls` y `aq_otorgar_rls()` que la respeta (`G-E0-21`) | Las tablas de evidencia de E1 (`pronostico_corridas`, `balance_ipuf`) son de solo inserción para `aquality_rls`; sin esa tabla `aq_otorgar_rls()` les vuelve a dar UPDATE y DELETE en cada arranque ([AQUALITY] `src/scripts/migraciones.py:148-160`) | No existe; lo entrega E0 (migración `0021` en la numeración de E0). Probado con E1 encima: [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 3 |
| E0.8 vistas BI en Alembic (`G-E0-28`) | Las migraciones de E1 se encadenan detrás de la última de E0 | No existe; lo entrega E0 |
| Telemetría real de caudal en `telemetria_promedios` (≥ 28 días por sensor) | Sin ella no hay pronóstico ni MNF; nada se rellena con datos sintéticos (`R-PRI-05`) | Depende del operador (`R-DEC-02`) |
| Macromedición y número de suscriptores facturados agregados | Entradas del balance IPUF | Depende del operador (pregunta 2 de `10-TRANSVERSAL.md` (parte 4)) |
| Fórmula del IPUF transcrita del texto oficial (CRA 1032/1038) | Sin ella `ipuf` queda `NULL` (`R-PRI-05`) | **[NO VERIFICADO]**: sitios de la CRA y la SSPD bloqueados en esta sesión (`G-ANA-10`) |
| Campaña de campo F17 con lecturas de presión | Hecho cuando 3 se mide "sobre las lecturas de la campaña" | Depende del operador |
| `libgomp1` aceptado en la imagen `api` | LightGBM lo necesita y, si falta, rompe `import mlforecast` (`G-ANA-02.2` punto 4) | Decisión del ingeniero de despliegue (pregunta 1 de `10-TRANSVERSAL.md` (parte 4)); alternativa sin paquete del sistema en `G-E1-20` |
| `R-DEC-04`, `R-DEC-05` | No bloquean E1. Ver los bloques condicionales de `G-E1-07` y `G-E1-10` | Abiertas |

## G-E1-03 · Diseño: componentes y conexión con el código actual

E1 añade un paquete de servicios deterministas, un módulo de tareas, un router y cuatro migraciones. No toca el motor hidráulico ni el motor de reglas; los usa.

| Pieza nueva | Se apoya en (código existente) |
|---|---|
| `src/api/services/analitica/` (paquete; ubicación fijada por el brief común) | `telemetria_ia.series_horarias(db, red_id, tipo, dias)` [AQUALITY] `src/api/services/telemetria_ia.py:61-66`; `ServicioNormativo.regla(codigo)` [AQUALITY] `src/api/services/normativo.py:172-174` |
| `src/api/tasks/analitica_tasks.py` | `core.tareas.encolar` [AQUALITY] `src/core/tareas.py:112-148`; propagación del contexto RLS a la tarea hija [AQUALITY] `src/core/tareas.py:264-291`; `rls.contexto(rls.de_organizacion(org))` [AQUALITY] `src/api/core/rls.py:76`, `:123-130` |
| Calibración de rugosidad en `src/api/tasks/calibration.py` | Candidato, SHA-256, subida al almacén y validación MAE ya existentes [AQUALITY] `src/api/tasks/calibration.py:384-392`, `:508-543`, `:546-675`; aprobación [AQUALITY] `src/api/tasks/calibration.py:687-800` |
| `src/api/routers/analitica.py` | Patrón de `ia.py` (prefijo propio, montado con `/api/v1`) [AQUALITY] `src/api/routers/ia.py:18`, `src/api/main.py:133` |
| Reglas operativas nuevas | `escenario='operacion'` se excluye del dictamen y del aval [AQUALITY] `src/api/services/normativo.py:168-170`, `src/api/services/auditoria/servicio.py:35-40`, `src/api/services/aval_reglas.py:39-48` |

### G-E1-20 · F14 Pronóstico por red y organización

- **Servicio** `analitica/pronostico.py` [ESTIMACIÓN]: `preparar_series(db, red_id, dias)` llama a `series_horarias(db, red_id, "caudal", dias)` y arma el `DataFrame` (`unique_id = "<red_id>:<nodo_id>"`, `ds`, `y`); `validar(df)` ejecuta `StatsForecast(models=[SeasonalNaive(24), SeasonalNaive(168), MSTL([24,168])], freq="h", n_jobs=1).cross_validation(h=24, df=df, n_windows=7, step_size=24)` y, aparte, `MLForecast` con LightGBM (`random_state` fijo, `n_jobs=1`) con la misma validación; `metricas(cv, train_df)` usa `utilsforecast.losses` (MAE, sMAPE 0–1, WAPE, MASE con `seasonality=168`); `pronosticar(df)` reajusta el mejor modelo y devuelve 24 h. Parámetros, firmas y costo: `G-ANA-04`…`G-ANA-06`, [EJECUTADO](evidencia/ana/12_firmas_api.out.txt).
- **Elección del modelo publicado:** el de menor MAE medio en el periodo reservado. Si ninguno supera el MAE de `SeasonalNaive(168)`, se publica el pronóstico de la línea base con `supera_base=false` y la pantalla lo dice (`G-ANA-04`).
- **AutoETS no entra** en la validación diaria (2,05 s por `forecast` y no superó a la base en el spike, [EJECUTADO](evidencia/ana/01_statsforecast.out.txt); `G-ANA-06`).
- **Historia mínima:** 28 días de caudal por serie [ESTIMACIÓN, `G-ANA-06`]. Hoy el repo exige 336 h para "pronóstico disponible" ([AQUALITY] `src/api/services/telemetria_ia.py:30-33`); E1 sube `MIN_HORAS_PRONOSTICO` a 672 h para que `GET /api/v1/ia/estado` y el pronóstico digan lo mismo.
- **Persistencia:** una fila en `pronostico_corridas` por serie y corrida (métricas del modelo y de la base, `supera_base`, ventana de datos, versiones de paquetes, `task_id`) y 24 filas en `predicciones_demanda` con `corrida_id`. No se guarda ningún modelo en disco (`G-ANA-03` punto 5). Flujo probado de punta a punta con el código real del repo: lectura en contexto de la organización A (red A 1.440 h, red B vacía), validación cruzada de 2,9 s para una serie sintética de 60 días, corrida guardada con `supera_base=True` y 24 predicciones con `corrida_id` [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), puntos 1–2.
- **Sector:** solo cuando el sector tiene un único `nodo_entrada` con sensor de caudal (`G-ANA-03` punto 2). Sectores con varias entradas quedan fuera hasta que exista la lista de entradas y salidas [ESTIMACIÓN].
- **Sin `libgomp1`:** si el despliegue no lo acepta, `requirements-sim.txt` no lleva `lightgbm` y mlforecast usa `sklearn.ensemble.HistGradientBoostingRegressor`, cuya rueda trae su propio `libgomp` ([EJECUTADO](evidencia/ana/10_slim_sin_lightgbm.out.txt)). La columna `modelo` de la corrida dice cuál se usó.

### G-E1-21 · F15 Residuo, CUSUM y caudal mínimo nocturno

- **Servicio** `analitica/deteccion.py` [ESTIMACIÓN]: `mnf_por_noche(series, ventana, zona)` (referencia `mnf()` en [EJECUTADO](evidencia/ana/04_mnf_cusum.py)); `residuo_diario(db, red_id, dias)` reutiliza el emparejamiento por `date_bin('1 hour', …)` de [AQUALITY] `src/api/tasks/telemetry_tasks.py:112-125`; `linea_base_robusta(x)` (mediana y 1,4826·MAD); `cusum(z, k, h)` (referencia `cusum()` en [EJECUTADO](evidencia/ana/04_mnf_cusum.py)).
- **Parámetros desde `auditoria_reglas`**, nunca del código: `CUSUM_K` (0,5 σ), `CUSUM_H` (5 σ), `MNF_VENTANA` (2–5 h local), `MNF_HORAS_MIN` (2 h). Si una regla falta o está inactiva, la tarea no evalúa y deja el motivo en el resultado de la tarea, como hace `_umbral` [AQUALITY] `src/api/services/normativo.py:133-136` [ESTIMACIÓN].
- **Persistencia:** una fila por noche y serie en `caudal_minimo_nocturno` (idempotente con `ON CONFLICT … DO UPDATE`, probado con dos pasadas sobre 60 noches [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 5); cada evaluación CUSUM en `detecciones_anomalias` con `metodo`, `parametros` y `evidencia` nuevos.
- **Alerta:** al cruzar `h`, una fila en `alertas` con `origen='analitica'` y `tipo` `caudal_nocturno_alto` o `residuo_persistente`; `detalle` (JSONB) guarda serie, método, `k`, `h`, `μ₀`, `σ₀`, ventana de referencia, primera fecha sobre `h`, códigos de regla y versión del código (`G-ANA-08`). `organizacion_id` lo completa el disparador existente (probado: la alerta de la red de la organización A quedó con `organizacion_id=2`, el de A en el spike) [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 5. Una alerta abierta por red, serie y tipo: no se duplica mientras siga abierta [ESTIMACIÓN].
- **Desviación de telemetría:** el 15 % fijo de [AQUALITY] `src/api/tasks/telemetry_tasks.py:130-136` pasa a leer `DESVIACION_TELEMETRIA_PCT` (`criterio_operativo`).
- **STUMPY** queda en el perfil `ml` sin cambios de concepto (`G-ANA-12`).

### G-E1-22 · F16 Calibración de rugosidad por grupos

- **Servicio** `analitica/rugosidad.py` [ESTIMACIÓN]: `agrupar_tuberias(wn, db, red_id)` por material, década de instalación y clase de diámetro (solo diámetro si faltan los otros), excluyendo válvulas y tuberías ficticias; `sensibilidad(wn, grupos, mediciones)`; `ajustar(wn, grupos, ajuste, reservados, limites)` con `scipy.optimize.minimize(method="Powell", bounds=…)` y `EpanetSimulator`; todo según `G-ANA-09`.
- **Solo Hazen-Williams** en la primera versión: si `wn.options.hydraulic.headloss != "H-W"` la tarea termina con un mensaje claro (`G-ANA-09` punto 3). Net3 es H-W (97 de 117 tuberías con C = 130; resto `{110: 1, 140: 4, 141: 12, 199: 3}`) [EJECUTADO](evidencia/ana/17_net3_rugosidades.out.txt).
- **Límites** desde `auditoria_reglas`: `RUGOSIDAD_FACTOR` (0,5–1,3) y `RUGOSIDAD_C_HW` (40–150), `criterio_tecnico`, pendientes de confirmar por el ingeniero.
- **Secuencial:** se dispara sobre una calibración de demanda ya terminada (`calibracion_base_id`) y genera **otra** fila de `calibraciones` con `tipo='rugosidad'`. La fila copia `periodo_mes` y `periodo_ano` de la base, porque son `NOT NULL` sin valor por defecto ([EJECUTADO](evidencia/ana/21_catalogo_restricciones.out.txt); copiar los de la base es [ESTIMACIÓN]).
- **Validación y estados:** reutiliza `_validar_y_guardar` y `calcular_mae_vs_mediciones` [AQUALITY] `src/api/tasks/calibration.py:508-543`, `:546-675`, con un cambio: calcula el MAE en el subconjunto de **ajuste** y en el **reservado**, y guarda el reservado en `mae_reservados`/`pares_reservados`. El estado sigue las reglas actuales (`pendiente_aprobacion` o `pechoso`, que es el valor literal del CHECK [AQUALITY] `alembic/sql/0001_esquema_base.sql:497`). Un candidato que no mejora queda `pechoso` y **se muestra igual** (Hecho cuando 3).
- **Grupos:** una fila por grupo en `calibracion_grupos_rugosidad` con `n_tuberias`, `factor`, `identificable`, límites aplicados y `sensibilidad_m`. Un grupo con sensibilidad menor que el ruido del manómetro queda `identificable=false` y conserva `factor=1` [ESTIMACIÓN]. En el spike, G1 (≤ 8") tuvo 0,027 m por −10 % de C (`H-ANA-10`). Probado como `aquality_rls` con los grupos del spike 03: la organización 1 ve 0 grupos de la red de la organización del spike [EJECUTADO](evidencia/ana/16_calibraciones_rugosidad.out.txt).
- **Aprobación:** `POST /api/v1/calibracion/{id}/aprobar` sin cambios de contrato respecto a E0 (con contraseña). Aprobar un candidato de rugosidad promueve su `.inp` igual que uno de demanda [AQUALITY] `src/api/tasks/calibration.py:687-800`.

### G-E1-23 · Balance IPUF, umbrales e indicadores técnicos

- **Servicio** `analitica/balance_ipuf.py` [ESTIMACIÓN]: `registrar(db, entrada, usuario_id)` inserta una fila de agregados (nunca filas por suscriptor; `R-PRI-03`); `consultar(db, red_id, periodo_inicio, periodo_fin, sector_id=None) -> list[ResultadoBalanceIpuf]` lee la tabla. **Este es el servicio que envuelve `calcular_balance_ipuf` de E2** (`G-E1-26`).
- **Fórmula:** `calcular_ipuf(...)` existe como función que devuelve `None` y `formula_version=None` hasta que se transcriba el texto oficial; el CHECK de la tabla impide guardar un `ipuf` sin `formula_version` [EJECUTADO](evidencia/ana/migraciones_e1/0029_e1_balance_ipuf.py). Cuando se transcriba, una migración posterior siembra `IPUF_REF_GRANDES` e `IPUF_REF_PEQUENOS` como `normativa` **con artículo** (`ck_auditoria_reglas_normativa_articulo`, [AQUALITY] `alembic/versions/0007_reglas_tipo_fuente.py:214-217`). Sembrarlas ahora no es posible sin inventar el artículo (corregido en `10-TRANSVERSAL.md` (parte 4), `G-ANA-10`).
- **Correcciones sin borrar:** una fila nueva con `reemplaza_id`; `aquality_rls` solo tiene SELECT e INSERT sobre la tabla (probado: DELETE rechazado antes y después de volver a ejecutar `aq_otorgar_rls()`) [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 3.
- **Umbrales a `auditoria_reglas`** (reglas operativas, pendientes de revisión del ingeniero): `IANC_TECNICO_CRITICO` 30 %, `IANC_TECNICO_ELEVADO` 20 %, `PERDIDAS_REALES_TECNICO` 15 %, `DESVIACION_TELEMETRIA_PCT` 15 %. Lugares que dejan de usar números fijos: [AQUALITY] `src/api/tasks/balance_tasks.py:91`, `src/api/services/panel_general.py:67-75`, `src/api/tasks/telemetry_tasks.py:136`, `frontend/aquality-web/src/features/balance/BalanceDashboard.tsx:15` (el frontend recibe el umbral en la respuesta de `/api/v1/balance/ianc`) [ESTIMACIÓN].
- **Rótulos:** el IANC de hoy es "indicador técnico del modelo (simulado)", nunca "alerta SSPD" ([AQUALITY] `src/api/services/balance_hidrico.py:50`; `R-MER-03.06`). El "CMN" de [AQUALITY] `src/api/tasks/balance_tasks.py:96-111` es el mínimo de la demanda **simulada**: la recomendación con el 1500 fijo de [AQUALITY] `src/api/services/panel_general.py:77-80` se retira y el valor se muestra como "demanda mínima simulada"; el MNF medido es el de `G-E1-21`. No se siembra regla para el 1500: no tiene fuente ni unidad declarada [ESTIMACIÓN].

### G-E1-24 · Cola y aislamiento por organización

- **Cola: `simulacion_batch`**, como dice `R-ARQ-02` ([AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:671`). **No se usa `ml`**: esa cola solo la consume `worker-ml` (imagen con PyTorch, perfil `ml`, [AQUALITY] `docker-compose.prod.yml:366-384`) y además recibe `api.tasks.ai_tasks.*`, que importan neuralforecast/STUMPY ([AQUALITY] `src/core/celery_app.py:97`). Un worker de la imagen `api` no puede atenderla, y usar `worker-ml` contradice "sin PyTorch" (Hecho cuando 1) y `R-SOB-01`. `simulacion_batch` la atiende `worker-sim` (imagen `api`, `concurrency=1`, `cpu_shares: 256`, 4 GB) [AQUALITY] `docker-compose.prod.yml:296-318`, así que no hace falta otra cola ni otro servicio, y la prueba `test_cada_cola_tiene_un_worker_en_produccion` sigue pasando sin cambios [AQUALITY] `tests/test_f03_celery_robusto.py:105-117`. La calibración de rugosidad sigue la ruta existente `api.tasks.calibration.*` → `simulacion_interactiva` [AQUALITY] `src/core/celery_app.py:93`.
- **Aislamiento:** la tarea del beat (modo sistema) solo lista redes activas con su `organizacion_id`; por cada una abre `with rls.contexto(rls.de_organizacion(org)):`, abre **una sesión nueva dentro del contexto** (el contexto se aplica al empezar cada transacción, [AQUALITY] `src/api/core/rls.py:170-175`) y encola la tarea hija con `encolar`. La señal `before_task_publish` copia el contexto a las cabeceras y `TareaRastreada` ejecuta la hija en él ([AQUALITY] `src/core/tareas.py:264-291`). Precedente del patrón: [AQUALITY] `src/api/routers/visitas.py:321`. Probado con dos organizaciones: lectura vacía de la red ajena, inserción en la red ajena rechazada por la política, la organización B ve 0 corridas y 0 balances, y sin contexto se ve 0 [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), puntos 1 y 4.
- **Unidad de ajuste = una red.** LightGBM es global sobre las series que recibe; nunca recibe series de dos redes (`G-ANA-03` punto 4).

### G-E1-25 · N-HiTS fuera del camino principal

- `entrenar-nhits` sale de `TAREAS_BEAT_ML` [AQUALITY] `src/core/celery_app.py:219-228`; `detectar-anomalias-stumpy` se queda.
- `GET /api/v1/kpis/prediccion_demanda` pasa de `async def` que importa `neuralforecast` (503 en la imagen `api`, [AQUALITY] `src/api/routers/kpis.py:54-55`, `:94-103`) a `def` síncrono que **lee** la última corrida de cada nodo pedido (`G-E1-06`). Conserva la forma de `RespuestaPrediccion` [AQUALITY] `src/api/routers/kpis.py:43-51` para no romper a sus consumidores (`frontend/aquality-web/src/hooks/useForecast.ts:62`, `features/mapa/NodeChartsCarousel.tsx:71`, pruebas en `tests/test_ia.py`, `test_fase7.py`, `test_fase6.py`, `test_f05_ia_honesta.py`).
- `src/api/tasks/ai_tasks.py:entrenar_nhits` y las rutas `/app/ia/modelos`, `/app/ia/datasets` quedan solo para el perfil `ml`; si alguien quiere comparar N-HiTS, se mide contra la misma base y solo se activa si mejora (`R-SOB-01`).

### G-E1-26 · Contrato para E2 (`series_telemetria` y `calcular_balance_ipuf`)

| Herramienta de E2 | Servicio de E1 que envuelve | Qué devuelve |
|---|---|---|
| `series_telemetria` | `telemetria_ia.series_horarias` y `estado_telemetria` (ya existen) y, nuevo, `analitica.pronostico.ultima_corrida(db, red_id, serie_id)` | Agregados por sensor y, si se pide, la última corrida con sus métricas y `supera_base` |
| `calcular_balance_ipuf` | `analitica.balance_ipuf.consultar(db, red_id, periodo_inicio, periodo_fin, sector_id=None)` | Lista de `ResultadoBalanceIpuf` (`ipuf=None` mientras no haya fórmula) |

Las herramientas **leen** tablas de E1; no recalculan (`G-ANA-13`). Firmas [ESTIMACIÓN]; los esquemas base están probados en [EJECUTADO](evidencia/ana/11_esquemas_e1.out.txt). Cierra la dependencia que E2 marca abierta en `05-E2-HERRAMIENTAS-MCP.md` (`G-E2-02`, fila E1/ANA).

### G-E1-27 · Banco con BattLeDIM/L-Town

- **CI normal:** solo datos sintéticos generados con semilla dentro de la prueba y rotulados "DATOS SINTÉTICOS DE PRUEBA" (`G-ANA-11`, decisión 2).
- **Banco BattLeDIM:** trabajo manual de CI (`workflow_dispatch`) que hoy **no existe** en el repositorio (el `on:` de [AQUALITY] `.github/workflows/ci.yml:10-14` solo tiene `pull_request` y `push`). Baja `2019_SCADA.xlsx` y la red de L-Town del registro oficial, verifica sus sumas, los guarda en la caché del runner y nunca en el repo ni en una imagen. Licencia, nombres de archivo y sumas **[NO VERIFICADO]** (Zenodo bloqueado en esta sesión, `G-ANA-11`). Hasta verificarlos, el banco no se ejecuta.

## G-E1-04 · Archivos a crear y a modificar

**Crear** [ESTIMACIÓN]:

| Archivo | Contenido |
|---|---|
| `alembic/versions/0026_e1_pronostico.py` … `0029_e1_balance_ipuf.py` | Las cuatro migraciones de `G-E1-05`; texto de partida en [EJECUTADO](evidencia/ana/migraciones_e1/) |
| `src/api/services/analitica/__init__.py`, `pronostico.py`, `deteccion.py`, `rugosidad.py`, `balance_ipuf.py`, `reglas.py` | Servicios deterministas (`G-E1-20`…`G-E1-23`); `reglas.py` lee los códigos de `auditoria_reglas` vía `ServicioNormativo` |
| `src/api/tasks/analitica_tasks.py` | `programar_analitica` (beat), `pronosticar_red`, `detectar_red` (`G-E1-07`) |
| `src/api/routers/analitica.py` | Endpoints de `G-E1-06` |
| `src/api/schemas/analitica.py` | Esquemas de [EJECUTADO](evidencia/ana/11_esquemas_e1.py) con los ajustes de `G-E1-06` |
| `tests/test_e1_pronostico.py`, `test_e1_deteccion.py`, `test_e1_rugosidad.py`, `test_e1_balance_ipuf.py`, `test_e1_aislamiento.py`, `test_e1_migraciones.py` | `G-E1-13` |
| `frontend/aquality-web/src/features/analitica/` (`CaudalNocturnoPanel.tsx`, `BalanceIpufPanel.tsx`), `src/hooks/useAnalitica.ts` | `G-E1-08` |
| `.github/workflows/banco-battledim.yml` | Trabajo manual de `G-E1-27`, desactivado hasta verificar licencia y sumas |
| `docs/verificaciones/E1_analitica.md` | Informe con las métricas **medidas** que pide "Cómo se verifica" de `R-ETA-01` |

**Modificar:**

| Archivo | Cambio |
|---|---|
| `requirements-sim.txt` | Cinco rangos (`statsforecast>=2.1.1,<2.2`, `mlforecast>=1.1.0,<1.2`, `utilsforecast>=0.2.17,<0.3`, `lightgbm>=4.7.0,<5`, `holidays>=0.109,<0.110`). Van como rangos, no con `==`, porque `test_requirements_son_origen_y_no_exactos` lo exige [AQUALITY] `tests/test_f26_plataforma.py:56-67`. Resueltos con el script del repo dan exactamente las versiones fijadas, 109 paquetes, sin mover ni quitar ninguno existente y sin numba ni torch [EJECUTADO](evidencia/ana/19_lock_rangos_sim.out.txt) |
| `requirements-api.lock`, `requirements-worker-ml.lock`, `requirements-dev.lock` | Regenerados con `scripts/bloquear_dependencias.sh` [AQUALITY] `scripts/bloquear_dependencias.sh:41-46`. Solo el de `api` se probó [EJECUTADO](evidencia/ana/19_lock_rangos_sim.out.txt); los otros dos [ESTIMACIÓN] |
| `requirements-ml.txt` | Sin cambios: `utilsforecast` ya entra por `requirements-sim.txt` y el lock de `worker-ml` se resuelve con el de `api` como restricción [AQUALITY] `scripts/bloquear_dependencias.sh:44-45` |
| `Dockerfile.prod` | Etapa `api`: `apt-get install --no-install-recommends libgomp1` y comentario actualizado ([AQUALITY] `Dockerfile.prod:42-53`). **[NO VERIFICADO]**: `deb.debian.org` bloqueado en esta sesión (`G-ANA-02.2` punto 4) |
| `src/core/config.py` | `analitica_habilitada: bool = False` junto a `ml_habilitado` [AQUALITY] `src/core/config.py:28-30` |
| `src/core/celery_app.py` | `api.tasks.analitica_tasks` en `include` (L114-133); ruta `"api.tasks.analitica_tasks.*": {"queue": QUEUE_SIM_BATCH}` (L82-107); límites en `LIMITES` (L39-73); `TAREAS_BEAT_ANALITICA` condicionado a `settings.analitica_habilitada` y sumado a `TAREAS_SISTEMA` (L219-235); `entrenar-nhits` fuera de `TAREAS_BEAT_ML` |
| `src/api/tasks/calibration.py` | Tarea `run_rugosidad_pipeline` y MAE de ajuste y reservado (`G-E1-22`) |
| `src/api/services/calibracion.py` | `encolar_rugosidad` con el mismo patrón que `encolar_pipeline` [AQUALITY] `src/api/services/calibracion.py:124-177`; historial y detalle con `tipo`, base y grupos |
| `src/api/routers/calibration.py` | `POST /{calibracion_id}/rugosidad` y `GET /{calibracion_id}/grupos` (`G-E1-06`) |
| `src/api/routers/kpis.py` | `prediccion_demanda` síncrono que lee tablas (`G-E1-25`) |
| `src/api/main.py` | `app.include_router(analitica_router, prefix="/api/v1")` junto a `ia_router` [AQUALITY] `src/api/main.py:133` |
| `src/api/services/telemetria_ia.py` | `MIN_HORAS_PRONOSTICO` 336 → 672 [AQUALITY] `src/api/services/telemetria_ia.py:30-33` |
| `src/api/tasks/balance_tasks.py`, `src/api/services/panel_general.py`, `src/api/services/balance_hidrico.py`, `src/api/tasks/telemetry_tasks.py` | Umbrales desde reglas y rótulos (`G-E1-23`) |
| `src/api/routers/alertas.py` | Añadir `analitica` al patrón de `origen` [AQUALITY] `src/api/routers/alertas.py:36-40` |
| `src/api/services/visitas.py` | `analitica` en la lista de orígenes (L249) y rótulos de los dos tipos nuevos (L739) [ESTIMACIÓN: confirmar con el dueño de F12 si las alertas de analítica deben sugerir visitas] |
| `tests/test_f01_despliegue.py` | `IA` pasa a `{"torch", "neuralforecast", "stumpy"}` y se añade una prueba que exige statsforecast y mlforecast en `requirements-sim.txt` [AQUALITY] `tests/test_f01_despliegue.py:56-60` (`H-ANA-11`) |
| `tests/test_ia.py`, `tests/test_f05_ia_honesta.py`, `tests/test_fase6.py`, `tests/test_fase7.py` | Ajustar las pruebas del endpoint de predicción al nuevo comportamiento (lee tablas; sin 503) |
| Frontend (`G-E1-08`) | `features/nhits/*`, `features/calibracion/CalibracionPanel.tsx`, `features/balance/BalanceDashboard.tsx`, mapas de rótulos de alertas |
| `.github/workflows/ci.yml` | Paso de importación en la imagen `api` (`G-E1-10`) |
| `docker-compose.prod.yml`, `.env.example` | `ANALITICA_HABILITADA` (`G-E1-09`) |

## G-E1-05 · Modelo de datos: tablas, índices, RLS y migraciones

Cuatro migraciones, una por función, cada una con `downgrade` completo. Formato del repositorio: copyright, docstring con fase y `R-…`, `from __future__ import annotations`, `revision`/`down_revision`, SQL en `op.execute` (como [AQUALITY] `alembic/versions/0019_impacto_incremental_empalme.py:57-70` para las reglas). El texto completo, ejecutado, está en [EJECUTADO](evidencia/ana/migraciones_e1/).

| Marcador | Nombre propuesto (revisión ≤ 32 caracteres) | Contenido |
|---|---|---|
| `0026` | `0026_e1_pronostico` | Tabla `pronostico_corridas` (red, sector, serie, `tipo_serie`, `fuente_datos` con CHECK `='telemetria'`, modelo y base, horizonte, ventanas, `metricas_modelo`/`metricas_base` JSONB, `supera_base`, `n_observaciones`, `datos_desde`/`datos_hasta` con CHECK de orden, `versiones` JSONB, `task_id`); índice `(red_id, serie_id, creado_en DESC)`; `predicciones_demanda.corrida_id` con FK `ON DELETE CASCADE` e índice; fila en `aq_permisos_rls` = `{SELECT,INSERT}`; RLS + política `aq_aislamiento` por `red_id` |
| `0027` | `0027_e1_deteccion_mnf` | `detecciones_anomalias` + `metodo` (CHECK `cusum_residuo`, `cusum_mnf`, `matrix_profile`), `parametros`, `evidencia`; tabla `caudal_minimo_nocturno` con `UNIQUE (red_id, serie_id, noche)` y RLS; CHECKs de `alertas` rehechos con `origen='analitica'` y tipos `caudal_nocturno_alto`, `residuo_persistente`; reglas `CUSUM_K`, `CUSUM_H`, `MNF_VENTANA`, `MNF_HORAS_MIN`, `DESVIACION_TELEMETRIA_PCT` |
| `0028` | `0028_e1_rugosidad` | `calibraciones` + `tipo` (`demanda` por defecto, CHECK `demanda`/`rugosidad`), `calibracion_base_id` (solo si `tipo='rugosidad'`, CHECK), `mae_reservados`, `pares_reservados`; tabla `calibracion_grupos_rugosidad` con `UNIQUE (calibracion_id, grupo)` y RLS; reglas `RUGOSIDAD_FACTOR`, `RUGOSIDAD_C_HW` |
| `0029` | `0029_e1_balance_ipuf` | Tabla `balance_ipuf` (agregados; `fuente_entrada` CHECK `='macromedicion'`; `ipuf` solo con `formula_version`; `reemplaza_id`; `cargado_por`), índice `(red_id, periodo_inicio DESC)`, `aq_permisos_rls` = `{SELECT,INSERT}`, RLS; reglas `IANC_TECNICO_CRITICO`, `IANC_TECNICO_ELEVADO`, `PERDIDAS_REALES_TECNICO`. **Sin** `IPUF_REF_*` (`G-E1-23`) |

`down_revision` de `0026` = última migración de E0 (`0025_vistas_bi` en la numeración de la evidencia de E0). La revisión más larga de E1 tiene 21 caracteres con los números de la evidencia [EJECUTADO](evidencia/ana/15_downgrade_upgrade.out.txt).

**Reglas nuevas (10):** todas con `escenario='operacion'`, `estado_confirmacion='pendiente_revision_ingeniero'`, `tipo_fuente` `criterio_tecnico` (o `criterio_operativo` para la desviación de telemetría) y `justificacion`, que el CHECK `ck_auditoria_reglas_criterio_justificado` exige. Las reglas operativas no entran en el dictamen ni en el aval ([AQUALITY] `src/api/services/normativo.py:168-170`), así que no dejan la instalación "sin aval" (`R-ETA-00`). Listadas en [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 6.

**Verificado con la cadena real (E0 0021–0025 + E1):**

- Permisos de `aquality_rls` antes y después de volver a ejecutar `aq_otorgar_rls()`: `pronostico_corridas` y `balance_ipuf` = `INSERT,SELECT`; `UPDATE pronostico_corridas` y `DELETE balance_ipuf` rechazados con `InsufficientPrivilege` las dos veces; `caudal_minimo_nocturno` y `calibracion_grupos_rugosidad` conservan los cuatro permisos (se actualizan por diseño) [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 3.
- Invariante de `test_toda_tabla_con_datos_de_organizacion_tiene_rls` ([AQUALITY] `tests/test_f13_organizaciones.py:321-342`): 68 tablas, ninguna sin RLS ni sin política [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 6.
- CHECKs de `calibraciones`: una inserción al estilo actual queda `tipo='demanda'`; `demanda` con base y un `tipo` desconocido se rechazan [EJECUTADO](evidencia/ana/16_calibraciones_rugosidad.out.txt).
- `alembic downgrade 0025_vistas_bi` deja 0 tablas, 0 reglas y 0 columnas de E1 y `aq_permisos_rls` como lo dejó E0; `alembic upgrade head` vuelve [EJECUTADO](evidencia/ana/15_downgrade_upgrade.out.txt).
- `python -m scripts.comparar_esquemas`: la cadena legada estampada y actualizada es idéntica a `upgrade head` con E0 + E1 (rc=0) [EJECUTADO](evidencia/ana/20_comparar_esquemas_e1.out.txt).
- Pruebas existentes del repo sobre bases con y sin E1: mismos 22 fallos y 72 aprobadas en los dos casos; ningún fallo nombra un objeto de E1. Los fallos son del entorno del spike (sin STUMPY ni worker, base `--solo-esquema` sin la red de ejemplo) o de E0 sin sus parches de código [EJECUTADO](evidencia/ana/18_pytest_esquema_e1.out.txt).

**Nota de diseño (riesgo `G-E1-15` #6):** borrar una red como `aquality_rls` borra en cascada sus corridas, predicciones, balances y noches, aunque el rol no tenga DELETE sobre esas tablas (los FK `ON DELETE CASCADE` no piden el permiso al rol) [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 7.

`SI R-DEC-04 = TimescaleDB`: `telemetria_promedios` pasaría a hypertable en E4 y `series_horarias` seguiría siendo la única puerta de lectura de E1; las tablas de E1 no se convierten (son pequeñas). [ESTIMACIÓN]

`SI R-DEC-04 = pg_partman`: igual; E1 no particiona sus tablas. [ESTIMACIÓN]

## G-E1-06 · Contratos de API: endpoints y esquemas Pydantic

Todos con `response_model`, roles con `require_role` como hoy, RLS por la sesión del usuario. Diseño [ESTIMACIÓN]; los esquemas base se instancian y validan en [EJECUTADO](evidencia/ana/11_esquemas_e1.out.txt).

| Método y ruta | Roles | Respuesta | Qué hace |
|---|---|---|---|
| `GET /api/v1/analitica/pronostico?red_id=&serie_id=` | admin, gerencia, ingeniero, operador | `RespuestaPronostico` | Última corrida por serie con puntos, métricas del modelo y de la base y `supera_base`. Sin telemetría suficiente: `sin_telemetria=true` y el mensaje de F5 |
| `GET /api/v1/analitica/pronostico/corridas?red_id=&serie_id=&limite=` | admin, gerencia, ingeniero | `list[PronosticoSerie]` sin puntos | Historial de métricas por corrida |
| `POST /api/v1/analitica/pronostico/ejecutar?red_id=` | admin, ingeniero | 202 `{task_id}` | Encola `pronosticar_red` para una red (fuera del beat). 409 si `ANALITICA_HABILITADA=false` |
| `GET /api/v1/analitica/caudal-nocturno?red_id=&serie_id=&dias=` | admin, gerencia, ingeniero, operador | `RespuestaCaudalNocturno` (noches, `S_t`, `h`, `k`, `μ₀`, `σ₀`) | Serie de MNF y estado del CUSUM |
| `GET /api/v1/analitica/detecciones?red_id=&metodo=` | admin, gerencia, ingeniero, operador | `list[DeteccionResiduo]` | Evaluaciones CUSUM guardadas |
| `POST /api/v1/analitica/balance-ipuf` | admin, ingeniero | 201 `ResultadoBalanceIpuf` | Registra agregados de un periodo (`EntradaBalanceIpuf`, `extra="forbid"`) |
| `GET /api/v1/analitica/balance-ipuf?red_id=&desde=&hasta=` | admin, gerencia, ingeniero | `list[ResultadoBalanceIpuf]` | Lectura; `ipuf=null` y nota mientras no haya fórmula |
| `POST /api/v1/calibracion/{calibracion_id}/rugosidad` | admin, ingeniero | 202 `{task_id, calibracion_id}` | Crea el candidato de rugosidad sobre una calibración de demanda terminada. 409 si la base no es `tipo='demanda'` o no terminó |
| `GET /api/v1/calibracion/{calibracion_id}/grupos` | admin, gerencia, ingeniero | `ResultadoRugosidad` | Grupos, factores, identificabilidad y MAE (ajuste y reservados) del activo, de la base y del candidato |
| `GET /api/v1/kpis/prediccion_demanda` (existe) | los de hoy | `RespuestaPrediccion` + `modelo`, `supera_base`, `metricas` opcionales | `def` síncrono que lee tablas. `modelo_entrenado` = hay corrida; `fecha_entrenamiento` = `creado_en` de la corrida. `demanda_normalizada` = valor ÷ máximo del pronóstico de ese nodo [ESTIMACIÓN: confirmar en `ForecastPanel.tsx` para qué se usa] |

**Ajustes sobre los esquemas del spike** [ESTIMACIÓN]: `GrupoRugosidad.identificable: bool` (la tabla ya lo tiene); `ResultadoRugosidad.mae_reservados_base` y `pares_reservados`; `MetricasPronostico.wape`; todos con `model_config = ConfigDict(extra="forbid")` en la entrada. `ResultadoBalanceIpuf.ipuf_referencia` y `regla_referencia` quedan `None` hasta que existan las reglas `IPUF_REF_*`.

## G-E1-07 · Tareas Celery y colas

| Tarea | Cola (por `TASK_ROUTES`) | Modo | Límite (blando, duro) s | Programación |
|---|---|---|---|---|
| `api.tasks.analitica_tasks.programar_analitica` | `simulacion_batch` | Sistema (en `TAREAS_SISTEMA`) | por defecto (270, 300) | Beat diario 05:40 America/Bogota, después de la ventana nocturna y de `particiones-mensuales` (02:20) y `telemetria-limpieza-raw` (03:00) [AQUALITY] `src/core/celery_app.py:189-195` [ESTIMACIÓN: hora] |
| `api.tasks.analitica_tasks.pronosticar_red` | `simulacion_batch` | Contexto de la organización (cabeceras) | (570, 600) [ESTIMACIÓN: ≈ 3–7 s por serie en el spike, holgura para unas 80 series] | Hija de la anterior o `POST …/pronostico/ejecutar` |
| `api.tasks.analitica_tasks.detectar_red` | `simulacion_batch` | Contexto de la organización | por defecto | Hija de la anterior |
| `api.tasks.calibration.run_rugosidad_pipeline` | `simulacion_interactiva` | Contexto del usuario | (570, 600) [ESTIMACIÓN: 144 simulaciones de Net3 en 3,1 s, [EJECUTADO](evidencia/ana/03_wntr_rugosidad_grupos.out.txt); redes reales sin medir] | `POST /calibracion/{id}/rugosidad` |

- Todas se encolan con `core.tareas.encolar(db, nombre, tipo=…, referencia_id=red_id o calibracion_id, red_id=…)`, que registra en `tareas_async` antes de enviar ([AQUALITY] `src/core/tareas.py:112-148`). `tareas_async` no tiene CHECK sobre `tipo` ([EJECUTADO](evidencia/ana/21_catalogo_restricciones.out.txt)), así que `tipo='analitica'` no necesita migración.
- `TAREAS_BEAT_ANALITICA` se añade al beat solo con `settings.analitica_habilitada`, igual que `TAREAS_BEAT_ML` ([AQUALITY] `src/core/celery_app.py:230-231`), pero se suma **siempre** a `TAREAS_SISTEMA` (L235) para que la tarea del beat corra en modo sistema aunque se encole a mano.
- **Efecto lateral:** el `visibility_timeout` del broker es `2 × límite máximo + 600` ([AQUALITY] `src/core/celery_app.py:136`, `:161`). Con un límite de 600 s pasa de 1.200 a 1.800 s. Un mensaje de un worker muerto tarda más en reentregarse.
- Las beat no llevan `queue` en `options`, como exige [AQUALITY] `tests/test_f03_celery_robusto.py:99-103`.
- `worker-sim` tiene `concurrency=1`: la analítica comparte turno con la simulación horaria y el Monte Carlo de confianza. A las 05:40 no hay usuarios, y por red son segundos o pocos minutos [ESTIMACIÓN].

`SI R-DEC-05 = servidor del operador`: la analítica corre en el mismo `worker-sim` del compose del operador; sin Internet no necesita nada (`R-PRI-04`; festivos en el paquete `holidays`, [EJECUTADO](evidencia/ana/02_mlforecast_lgbm.out.txt)). [ESTIMACIÓN]

`SI R-DEC-05 = nube`: igual; si el proveedor limita CPU, el `cpu_shares: 256` de `worker-sim` puede alargar las corridas y conviene mirar la duración en `tareas_async` antes de subir el límite. [ESTIMACIÓN]

## G-E1-08 · Pantallas del frontend

Todas [ESTIMACIÓN]. Ruta base `frontend/aquality-web/src/`.

| Pantalla | Cambio |
|---|---|
| `/nhits` (`features/nhits/ForecastPanel.tsx`, `ForecastChart.tsx`, `hooks/useForecast.ts`) | Título "Pronóstico de caudal". Muestra modelo, base, MAE, sMAPE (×100, "0–100 %"), MASE y WAPE del periodo reservado, y el aviso "el modelo no supera al ingenuo semanal" cuando `supera_base=false`. Sin telemetría: el mensaje de F5 que ya existe. Se puede renombrar la ruta más adelante; E1 no la mueve para no romper enlaces |
| `/telemetria` o `/stumpy` → nuevo `features/analitica/CaudalNocturnoPanel.tsx` | MNF por noche con su tendencia, `S_t` del CUSUM con la línea `h` y la primera fecha de alarma; enlace a la alerta |
| `/calibracion` (`features/calibracion/CalibracionPanel.tsx`) | Texto que dice que la calibración de demanda solo escala demandas (`R-CON-16`; hoy no menciona rugosidad, `H-ANA-05`); botón "Calibrar rugosidad sobre este candidato"; tabla de grupos (n.º de tuberías, factor, identificable, sensibilidad); tres MAE (activo, demanda, rugosidad) en ajuste y reservados, también cuando el candidato no mejora |
| `/balance` (`features/balance/BalanceDashboard.tsx`, nuevo `features/analitica/BalanceIpufPanel.tsx`) | IANC rotulado "indicador técnico del modelo (simulado)"; se quita `LIMITE_IANC_PCT = 30` (L15) y el umbral llega de la API; formulario de agregados (volumen de entrada por macromedición, volumen facturado, número de suscriptores, periodo) y tabla con "IPUF: fórmula pendiente de confirmar contra el texto oficial" en lugar de un número |
| Mapas de rótulos de alertas | `analitica` como origen y los dos tipos nuevos en `hooks/useAlertasActivas.ts:40,56`, `features/overview/components/EventTape.tsx:16`, `AlarmQueue.tsx:17`, `features/mapa/MapAlarmPanel.tsx:23`, `hooks/useAnomalias.ts`, `features/stumpy/AnomalyTable.tsx:62` |

## G-E1-09 · Configuración y variables de entorno (sin secretos)

| Variable | Dónde | Valor por defecto | Para qué |
|---|---|---|---|
| `ANALITICA_HABILITADA` | `src/core/config.py` (`analitica_habilitada: bool = False`), bloque de entorno de [AQUALITY] `docker-compose.prod.yml:44-56` (`${ANALITICA_HABILITADA:-false}`), `.env.example` junto a `ML_HABILITADO` ([AQUALITY] `.env.example:153-155`) | `false` | Programa las tareas del beat de E1 y habilita `POST …/pronostico/ejecutar`. Queda en `false` hasta `R-COMP-01` (`G-E1-02`) |

Nada más va en variables: ventana nocturna, `k`, `h`, límites de rugosidad y umbrales viven en `auditoria_reglas` (`G-E1-05`), y horizonte (24 h), ventanas (7) y estacionalidades (24, 168) son constantes del servicio con su fuente en `G-ANA-04`…`G-ANA-06`. Ninguna variable lleva secretos ni identificadores de modelos (`R-PRI-06`).

## G-E1-10 · Cambios en Compose y en CI

**Compose** [ESTIMACIÓN]:

- `docker-compose.prod.yml`: solo `ANALITICA_HABILITADA` en el bloque de entorno. **No** cambian servicios ni colas: `worker-sim` ya consume `simulacion_batch` y `worker-sim-interactivo` `simulacion_interactiva`.
- `docker-compose.yml` (desarrollo): igual; el worker `aq_celery_wntr` ya consume `simulacion_batch` ([AQUALITY] `docker-compose.yml:157-162`).

**Imagen** [ESTIMACIÓN]: `libgomp1` en la etapa `api` de `Dockerfile.prod` (o la alternativa con scikit-learn de `G-E1-20`). Tamaño: +≈276 MB de paquetes ([EJECUTADO](evidencia/ana/07_tamano_delta.out.txt)). **El CI rechaza una imagen `api` de 1 GB o más** ([AQUALITY] `.github/workflows/ci.yml:475-477`); el tamaño actual de la imagen no se midió en esta sesión [NO VERIFICADO] (riesgo `G-E1-15` #3).

**CI** [ESTIMACIÓN]:

- `backend-tests`: sin cambios de pasos. Instala `requirements-dev.lock`, que tras regenerarlo trae statsforecast y mlforecast, y el worker del CI ya consume `simulacion_batch` y `simulacion_interactiva` ([AQUALITY] `.github/workflows/ci.yml:128-130`). `comparar_esquemas` (L110) e `inicializar_plataforma` (L118) cubren las migraciones.
- `docker-validation`: después de construir, un paso `docker run --rm aquality/api:ci-<sha> python -c "import statsforecast, mlforecast, lightgbm, holidays"` y otro que comprueba que `import torch` falla en esa imagen (Hecho cuando 1).
- Nuevo `.github/workflows/banco-battledim.yml` con `workflow_dispatch` (`G-E1-27`). Hoy no hay ningún `workflow_dispatch` en el repo.

`SI R-DEC-05 = servidor del operador`: el paquete de instalación de E6 lleva la imagen `api` ya con `libgomp1`; el operador no instala nada del sistema. [ESTIMACIÓN]

## G-E1-11 · Seguridad (IEC 62443)

**Zonas y conductos.** Todo E1 vive en la zona de Aquality (niveles 4–5, diagrama `R-ARQ-02.02`). No añade conductos: lee telemetría ya ingerida (`telemetria_promedios`) y escribe en tablas propias, alertas y candidatos de calibración. No hay ninguna ruta hacia la OT ni escritura de consignas (`R-AUT-04`). El banco BattLeDIM corre solo en el runner de CI, fuera del producto.

**SL objetivo**: lo fija el análisis de E0/DES. Este documento no fija un SL [NO VERIFICADO]; aquí solo se mapean controles.

| Requisito fundamental | Control en E1 | Evidencia |
|---|---|---|
| FR1 Identificación y autenticación | Endpoints con la sesión JWT y `require_role` existentes; aprobar el candidato de rugosidad exige contraseña (E0.1) | `G-E0-36` |
| FR2 Control de uso | Lectura para operador/gerencia; ejecutar, registrar balance y calibrar solo admin/ingeniero; aprobar sigue en admin/ingeniero con reautenticación (`R-PRI-02`) | [AQUALITY] `src/api/routers/calibration.py:181-192` |
| FR3 Integridad del sistema | `pronostico_corridas` y `balance_ipuf` de solo inserción para `aquality_rls`, también tras `aq_otorgar_rls()`; correcciones con `reemplaza_id`; CHECKs de `fuente_datos='telemetria'`, `fuente_entrada='macromedicion'` y `ipuf` solo con `formula_version`; versiones de paquetes guardadas por corrida | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), puntos 3–4 |
| FR4 Confidencialidad de los datos | RLS por `red_id` en las cuatro tablas nuevas; ajuste por red dentro del contexto de su organización; balance solo con agregados y conteos (`R-PRI-03`) | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), puntos 1, 4 y 6 |
| FR5 Flujo de datos restringido | Sin conductos nuevos; ningún paquete descarga datos o modelos en ejecución (`R-PRI-04`) | `G-ANA-01` |
| FR6 Respuesta oportuna a eventos | Alertas de analítica con evidencia completa en `detalle`; cierre humano (`R-AUT-02.07`) | `G-E1-21` |
| FR7 Disponibilidad de recursos | Límites de tiempo por tarea; `worker-sim` con `cpu_shares` bajo y 4 GB; memoria medida de 208–223 MB por proceso en los spikes | [EJECUTADO](evidencia/ana/01_statsforecast.out.txt), [EJECUTADO](evidencia/ana/02_mlforecast_lgbm.out.txt) |

Además: `R-PRI-01` (toda cifra sale de `src/api/services/analitica/`; ningún modelo de lenguaje interviene), `R-PRI-05` (sin métrica no medida: `supera_base` explícito, `ipuf=NULL` sin fórmula), `R-PRI-06` (sin secretos ni identificadores de modelos; ningún dato de OSM).

## G-E1-12 · Observabilidad (lo que ya existe)

- **Tareas:** `tareas_async` con estado, progreso y duración, como hoy; `informar(self, …)` en la calibración de rugosidad igual que en la de demanda [AQUALITY] `src/api/tasks/calibration.py:223`.
- **Logs:** structlog del repo; cada corrida registra red, n.º de series, duración y `supera_base`, sin valores de las series.
- **Datos:** `pronostico_corridas.versiones` y `metricas_*` permiten ver la deriva del error por serie sin herramienta nueva. Un tablero de Grafana, si se quiere, consulta esas tablas en modo lectura [ESTIMACIÓN].
- No se añade exportador de métricas ni trazas.

## G-E1-13 · Plan de pruebas

**Datos:** series sintéticas generadas con semilla dentro de cada prueba y rotuladas "DATOS SINTÉTICOS DE PRUEBA"; red **Net3** de WNTR 1.5.0 (Revised BSD, [DOC: https://raw.githubusercontent.com/USEPA/WNTR/1.5.0/LICENSE.md , consultado 2026-12-12]); organizaciones y redes sintéticas creadas por las fixtures. **Sin datos de clientes. Sin BattLeDIM ni LeakDB en el CI normal** (licencia [NO VERIFICADO], `G-ANA-11`).

| Archivo | Qué prueba | Criterio |
|---|---|---|
| `tests/test_e1_pronostico.py` | Con telemetría sintética de 60 días: la corrida guarda métricas del modelo y de `SeasonalNaive(168)` del periodo reservado (7 × 24 h) y `supera_base`; con una serie sin patrón el modelo publicado es la base y `supera_base=false`; con < 28 días, `sin_telemetria`; `fuente_datos` distinto de `telemetria` rechazado. Basado en [EJECUTADO](evidencia/ana/14_e1_flujo_rls.py) | 1 |
| `tests/test_f01_despliegue.py` (modificada) | torch, neuralforecast y stumpy fuera de core+sim; statsforecast y mlforecast dentro | 1 |
| `tests/test_e1_deteccion.py` | Fuga sintética de 2 L/s sobre 40 L/s: CUSUM del residuo diario alarma en ≤ 5 días y CUSUM del MNF en ≤ 25 días; 0 falsas alarmas en 365 noches de control; idempotencia de `caudal_minimo_nocturno`; alerta con `origen='analitica'` y `detalle` completo; sin reglas activas no evalúa. Umbrales de la prueba [ESTIMACIÓN] a partir de [EJECUTADO](evidencia/ana/04_mnf_cusum.out.txt) (2,4 y 17,4 días) | 2 |
| `tests/test_e1_rugosidad.py` | Net3 con mediciones sintéticas (12 nudos, 8 de ajuste y 4 reservados): el candidato de rugosidad guarda MAE de ajuste y reservados de activo, base y candidato, factores dentro de límites y `identificable`; un candidato que no mejora queda `pechoso` y aparece en `GET …/grupos`; red no H-W rechazada; CHECKs de `calibraciones`. Basado en [EJECUTADO](evidencia/ana/03_wntr_rugosidad_grupos.py) y [EJECUTADO](evidencia/ana/16_calibraciones_rugosidad.sql) | 3 |
| `tests/test_e1_balance_ipuf.py` | Entrada con campo extra o `fuente_entrada` distinta rechazada (422); la tabla no tiene columnas de datos personales (lista de columnas contra una lista de nombres prohibidos, como `campos_prohibidos_en_esquema` de E2); `ipuf` es `NULL` sin `formula_version`; DELETE y UPDATE rechazados como `aquality_rls`; corrección con `reemplaza_id` | 4 |
| `tests/test_e1_aislamiento.py` | Dos organizaciones con redes y series sintéticas: `programar_analitica` encola una hija por red con el contexto de su organización; la hija de A no lee ni escribe datos de B; el `DataFrame` que llega a `cross_validation` solo tiene `unique_id` de su red; B ve 0 corridas, noches, grupos y balances de A. Basado en [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), puntos 1 y 4 | 5 |
| `tests/test_e1_migraciones.py` | Permisos de `aquality_rls` tras `aq_otorgar_rls()` (punto 3 de la evidencia 14); `downgrade` a la última de E0 y `upgrade head` (evidencia 15) | — |
| `test_toda_tabla_con_datos_de_organizacion_tiene_rls` (existente) | Debe seguir pasando con las cuatro tablas nuevas [AQUALITY] `tests/test_f13_organizaciones.py:321` | 5 |
| `test_cada_cola_tiene_un_worker_en_produccion` (existente) | Debe seguir pasando sin cambios (E1 no crea colas) [AQUALITY] `tests/test_f03_celery_robusto.py:105` | — |
| Vitest | `ForecastPanel` con `supera_base=false` muestra el aviso; `BalanceIpufPanel` sin `ipuf` muestra "fórmula pendiente"; mapas de rótulos con `analitica` | 1, 4 |

`make test-backend` sigue comprobando que `red_activa.inp` no cambia [AQUALITY] `Makefile:20-23`: ninguna prueba de rugosidad aprueba un candidato sobre el modelo activo.

## G-E1-14 · Criterios "Hecho cuando"

Los objetivos de `make` existen en [AQUALITY] `Makefile:18-51`. Los archivos de prueba son los que crea E1.

| # | Criterio (`R-ETA-01`, [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:819`) | Comando que lo verifica |
|---|---|---|
| 1 | El pronóstico corre en la imagen de simulación sin PyTorch y muestra su error real en un periodo reservado frente a un ingenuo estacional | `python -m pytest tests/test_e1_pronostico.py tests/test_f01_despliegue.py -q`; en `docker-validation`, el paso de importación de `G-E1-10`; en el piloto, la cifra medida va al informe `docs/verificaciones/E1_analitica.md` |
| 2 | Una fuga simulada en un banco de pruebas se detecta; en producción solo datos reales | `python -m pytest tests/test_e1_deteccion.py -q` (telemetría sintética **de test**); el banco BattLeDIM queda para el trabajo manual cuando se verifique su licencia (`G-E1-27`) |
| 3 | El candidato de rugosidad se compara con la calibración solo de demanda y se reporta aunque no mejore | `python -m pytest tests/test_e1_rugosidad.py -q`; sobre la campaña real, el informe de verificación |
| 4 | El balance calcula el IPUF sin datos personales | `python -m pytest tests/test_e1_balance_ipuf.py -q`. **Parcial**: la prueba cubre "sin datos personales" y el cálculo con `NULL`; el número llega con la fórmula transcrita |
| 5 | Ningún dato de una organización entra al modelo de otra | `python -m pytest tests/test_e1_aislamiento.py tests/test_f13_organizaciones.py -q` |
| — | Suite, lint y compose sin regresiones | `make test-backend`, `make lint`, `make test-frontend`, `make compose-config` |
| — | Migraciones coherentes y reversibles | `python -m scripts.comparar_esquemas --url-admin <url>` (paso de CI [AQUALITY] `.github/workflows/ci.yml:110`); `alembic downgrade <última de E0> && alembic upgrade head` |
| — | E2E y humo | `frontend/aquality-web/e2e/contenedor.sh`; `make humo` contra el despliegue del piloto |

`make test-frontend` y `e2e/contenedor.sh` no se ejecutaron en esta sesión: el entorno tiene Node 22.23.5 y el frontend exige `>=24 <25` ([AQUALITY] `frontend/aquality-web/package.json:57`) [NO VERIFICADO].

## G-E1-15 · Riesgos

| # | Riesgo | Efecto | Mitigación |
|---|---|---|---|
| 1 | La fórmula del IPUF no se transcribe (sitios CRA/SSPD) | Hecho cuando 4 queda parcial; E1 no puede decir "calcula el IPUF" | Tabla y pantalla listas con `ipuf=NULL`; la transcripción y su migración de reglas son una tarea con dueño (ingeniero o asesor regulatorio) |
| 2 | Series cortas o con huecos en el piloto | Sin pronóstico ni MNF | `sin_telemetria` explícito; 28 días mínimos; nada se rellena con datos sintéticos (`R-PRI-05`) |
| 3 | La imagen `api` supera 1 GB con +≈276 MB | Falla `docker-validation` | Medir antes del primer commit de dependencias; si no cabe, alternativa sin LightGBM (−9,7 MB) no basta: pyarrow pesa 171 MB y viene con statsforecast ([EJECUTADO](evidencia/ana/07_tamano_delta.out.txt)). Entonces hay que decidir con el usuario subir el límite del CI |
| 4 | `libgomp1` no aceptado o no instalable | `import mlforecast` falla con LightGBM instalado | Alternativa `HistGradientBoostingRegressor` probada ([EJECUTADO](evidencia/ana/10_slim_sin_lightgbm.out.txt)) |
| 5 | Grupos de rugosidad no identificables con demanda normal (`H-ANA-10`) | El candidato no mejora | Se reporta igual (Hecho cuando 3); proponer prueba de hidrante en F17 |
| 6 | Borrar una red borra en cascada la evidencia de solo inserción | Se pierde el historial de corridas y balances de esa red | Documentado; si se quiere conservar, cambiar los FK a `ON DELETE RESTRICT` y archivar antes de borrar una red (decisión del usuario) |
| 7 | Macromedición inexistente en el operador piloto | Sin balance IPUF | `fuente_entrada` solo admite `macromedicion`; la pantalla lo dice |
| 8 | Confusión entre IANC simulado e IPUF regulatorio | Mensaje regulatorio falso | Rótulos de `G-E1-23` y retiro de "alerta SSPD" |
| 9 | `worker-sim` con `concurrency=1` se satura en redes con muchas series | Retrasos de la simulación horaria | Beat a las 05:40; límite por tarea; mirar duraciones en `tareas_async` |
| 10 | Licencia de BattLeDIM/LeakDB distinta de CC BY 4.0 | El banco no puede correr | CI normal con sintéticos; banco manual desactivado hasta verificar |

## G-E1-16 · Orden de commits sugerido

Estilo del repositorio `tipo(ámbito): descripción en español`.

1. `build(deps): statsforecast, mlforecast, LightGBM y holidays en la imagen api (E1, F14)` — `requirements-sim.txt`, locks, `Dockerfile.prod`, `tests/test_f01_despliegue.py`.
2. `feat(db): corridas de pronóstico con su error medido (0026)`.
3. `feat(analitica): pronóstico por red con línea base ingenua estacional (F14)` — servicio, tarea, `celery_app`, `config`, pruebas.
4. `feat(api): endpoints de pronóstico y prediccion_demanda como lectura de tabla` — router, `kpis.py`, pruebas existentes ajustadas.
5. `chore(ia): N-HiTS fuera del beat principal (R-SOB-01)`.
6. `feat(db): caudal mínimo nocturno, CUSUM y alertas de analítica (0027)`.
7. `feat(analitica): residuo modelo–medición y caudal mínimo nocturno con CUSUM (F15)`.
8. `feat(db): calibración de rugosidad por grupos (0028)`.
9. `feat(calibracion): candidato de rugosidad por grupos con WNTR (F16)`.
10. `feat(db): balance IPUF con agregados y umbrales del IANC en reglas (0029)`.
11. `feat(balance): carga de agregados IPUF y rótulos de indicadores técnicos`.
12. `feat(frontend): pronóstico con su error, caudal nocturno, rugosidad y balance IPUF`.
13. `ci: importación de la analítica en la imagen api y banco BattLeDIM manual`.
14. `docs(verificaciones): informe de E1 con las métricas medidas`.

## G-E1-17 · Esfuerzo `[ESTIMACIÓN]`

Semanas-persona de código y pruebas, sin el tiempo del operador ni la transcripción de la fórmula del IPUF.

| Bloque | Semanas-persona |
|---|---|
| Dependencias, imagen, locks y `test_f01` | 0,3 |
| Migraciones y pruebas de RLS/permisos (texto ya ejecutado) | 0,4 |
| F14 pronóstico: servicio, tarea, endpoints, retiro de N-HiTS | 1,0 |
| F15 MNF, residuo, CUSUM, alertas y mapas de rótulos | 0,9 |
| F16 rugosidad: servicio, tarea, validación con reservados, endpoints | 1,0 |
| Balance IPUF (sin fórmula), umbrales a reglas y rótulos | 0,6 |
| Frontend (cuatro pantallas) | 0,8 |
| CI, banco manual e informe de verificación | 0,4 |
| Revisión e integración | 0,4 |
| **Total** | **5,8 (rango 5,0–6,5)** |

Comparado con `R-ETA-07` (E1 = 4–6 semanas-persona, [AQUALITY] `docs/horizonte/AQUALITY_ROADMAP.md:887`): queda en la mitad alta del rango y puede pasarlo en hasta 0,5 semanas si la imagen `api` no cabe en 1 GB o si la fórmula del IPUF llega durante E1 y hay que implementarla (≈ 0,3 más). Las migraciones y el flujo RLS ya probados reducen el riesgo de la parte de datos.

---

## Hallazgos para 11-HALLAZGOS

Se mantienen los de `10-TRANSVERSAL.md` (parte 4) (`H-ANA-01`…`H-ANA-12`). Nuevos o precisados en E1:

| ID | Hallazgo | Fuente | Efecto |
|---|---|---|---|
| H-E1-01 | La cola `ml` no sirve para la analítica de E1: solo la consume `worker-ml` (PyTorch, perfil `ml`) y también recibe `ai_tasks.*`. Se usa `simulacion_batch`, como dice `R-ARQ-02` | [AQUALITY] `src/core/celery_app.py:97`; `docker-compose.prod.yml:366-384`; `docs/horizonte/AQUALITY_ROADMAP.md:671` | Contradice la sugerencia del coordinador (`ml`); `G-E1-24`. `10-TRANSVERSAL.md` (parte 4) corregido |
| H-E1-02 | `IPUF_REF_GRANDES`/`IPUF_REF_PEQUENOS` no pueden sembrarse como `normativa` sin `articulo` (CHECK `ck_auditoria_reglas_normativa_articulo`) | [AQUALITY] `alembic/versions/0007_reglas_tipo_fuente.py:214-217`; [EJECUTADO](evidencia/ana/21_catalogo_restricciones.out.txt) | No se siembran; `10-TRANSVERSAL.md` (parte 4) (`G-ANA-10`) corregido |
| H-E1-03 | Hecho cuando 4 ("el balance calcula el IPUF") no puede cumplirse completo sin la fórmula oficial | `G-ANA-10` | Criterio parcial; tarea de transcripción con dueño |
| H-E1-04 | Borrar una red como `aquality_rls` borra en cascada filas de tablas donde el rol no tiene DELETE | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt), punto 7 | Riesgo 6; decisión del usuario sobre `RESTRICT` |
| H-E1-05 | `calibraciones.periodo_mes`/`periodo_ano` son `NOT NULL`: el candidato de rugosidad los copia de su base | [EJECUTADO](evidencia/ana/21_catalogo_restricciones.out.txt) | `G-E1-22` |
| H-E1-06 | `test_requirements_son_origen_y_no_exactos` prohíbe `==` en `requirements-sim.txt`: los paquetes de E1 van con rangos (y resuelven a las mismas versiones) | [AQUALITY] `tests/test_f26_plataforma.py:56-67`; [EJECUTADO](evidencia/ana/19_lock_rangos_sim.out.txt) | El archivo `08_requirements-analitica.txt` de `10-TRANSVERSAL.md` (parte 4) usaba `==`; no se copia tal cual |
| H-E1-07 | El CI rechaza una imagen `api` ≥ 1 GB; los paquetes de E1 suman ≈276 MB y el tamaño actual de la imagen no se midió | [AQUALITY] `.github/workflows/ci.yml:475-477` | Riesgo 3 |
| H-E1-08 | No hay `workflow_dispatch` en el repo: el banco BattLeDIM necesita un flujo nuevo | [AQUALITY] `.github/workflows/ci.yml:10-14` | `G-E1-27` |
| H-E1-09 | Lugares que filtran o rotulan `origen`/`tipo` de alertas y deben aceptar `analitica` y los tipos nuevos | [AQUALITY] `src/api/routers/alertas.py:38`; `src/api/services/visitas.py:249`, `:739`; seis archivos del frontend en `G-E1-08` | `G-E1-04`, `G-E1-08` |
| H-E1-10 | Subir el límite de una tarea a 600 s sube el `visibility_timeout` del broker de 1.200 a 1.800 s | [AQUALITY] `src/core/celery_app.py:136`, `:161` | `G-E1-07` |
| H-E1-11 | El estado de calibración se escribe `pechoso` en CHECK, tarea, servicio y frontend; `schemas/calibracion.py:28` comenta `sospechoso` | [AQUALITY] `alembic/sql/0001_esquema_base.sql:497`; `src/api/schemas/calibracion.py:28` | E1 no lo cambia (cambiarlo exige migración); solo se señala |
| H-E1-12 | `holidays` no figura en `02-VERSIONES.md` (sí en `10-TRANSVERSAL.md` (parte 4), fijado a 0.109 por `H-ANA-01`) | `02-VERSIONES.md:87-93` | Añadirlo a `02-VERSIONES.md` (lo decide el coordinador) |
| H-E1-13 | Correcciones a `10-TRANSVERSAL.md` (parte 4): tiempos de WNTR (0,017 s y 3,1 s, no 0,016 y 2,5), `cross_validation` 20,2 s y memoria 223 MB, fugue 0.9.8/0.9.9 por marcadores, 276 MB medidos con holidays 0.110, conteo de C de Net3 verificado, cola, `IPUF_REF_*` | Evidencias 01, 03, 07, 08, 17 | Aplicadas en `10-TRANSVERSAL.md` (parte 4) |

**Contradicciones con el roadmap o los contratos:**

- `R-ETA-01` "imagen de simulación": no existe como imagen aparte; es la imagen `api` (`H-ANA-03`).
- `R-ETA-01` "Cómo se verifica: pruebas automáticas con BattLeDIM/LeakDB": la licencia no se pudo verificar; el CI normal usa telemetría sintética **de test** (que el propio Hecho cuando 2 admite) y BattLeDIM pasa a un trabajo manual.
- `R-ETA-01` Hecho cuando 4: parcial sin la fórmula del IPUF.
- Brief común (cola `ml` para la analítica pesada): no aplica; justificado en `G-E1-24`.

**[NO VERIFICADO], con causa:**

- `libgomp1` instalado en `python:3.14-slim-trixie` y `import mlforecast, lightgbm` en esa imagen (`deb.debian.org` bloqueado).
- Tamaño de la imagen `api` con E1 frente al límite de 1 GB del CI (no se construyó la imagen).
- Fórmula y gradualidad del IPUF (CRA/SSPD bloqueados).
- Licencia, nombres de archivo y sumas de BattLeDIM y LeakDB (Zenodo bloqueado).
- `make test-frontend` y `e2e/contenedor.sh` (Node 22 en el entorno; el frontend pide Node 24).
- Locks de `worker-ml` y `dev` regenerados con E1 (solo se resolvió el de `api`).
- SL objetivo de IEC 62443 (lo fija E0/DES).
- Valores `k`, `h`, ventana nocturna, límites de C y del factor, umbrales del IANC: criterio técnico pendiente del ingeniero civil (quedan como reglas `pendiente_revision_ingeniero`).

## Versiones usadas

| Paquete | Versión exacta | Licencia verificada y dónde | Fuente |
|---|---|---|---|
| CPython | 3.14.6 (venv de los spikes) | PSF | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt) |
| statsforecast | 2.1.1 | Apache-2.0, LICENSE del tag `v2.1.1` | `G-ANA-02.1`; [EJECUTADO](evidencia/ana/19_lock_rangos_sim.out.txt) |
| mlforecast | 1.1.0 | Apache-2.0, LICENSE del tag `v1.1.0` | `G-ANA-02.1`; lock de evidencia 19 |
| utilsforecast | 0.2.17 | Apache-2.0, metadatos PyPI | `G-ANA-02.1`; lock de evidencia 19 |
| lightgbm | 4.7.0 | MIT, LICENSE del tag `v4.7.0` | `G-ANA-02.1`; lock de evidencia 19 |
| holidays | 0.109 | MIT, metadatos del paquete | `G-ANA-02.1`, `H-ANA-01`; lock de evidencia 19. **No figura en `02-VERSIONES.md`** (H-E1-12) |
| pyarrow / fugue | 26.0.1 / 0.9.9 (en Python < 3.15) | Apache-2.0, metadatos del paquete | lock de evidencia 19 |
| wntr | 1.5.0 | Revised BSD, LICENSE.md del tag `1.5.0` | [AQUALITY] `requirements-sim.txt:12`; [EJECUTADO](evidencia/ana/17_net3_rugosidades.out.txt) |
| scipy / pandas / numpy | 1.18.1 / 2.3.3 / 2.5.5 | BSD-3-Clause, `requirements-api.lock` | ya en el repo; sin cambios en el lock de evidencia 19 |
| pydantic | 2.14.4 | MIT, `requirements-api.lock` | [EJECUTADO](evidencia/ana/11_esquemas_e1.out.txt) |
| SQLAlchemy / psycopg | 2.1.9 / 3.3.9 | MIT / LGPL-3.0 (declarada en `THIRD_PARTY_NOTICES.md`, `02-VERSIONES.md:116`) | [EJECUTADO](evidencia/ana/14_e1_flujo_rls.out.txt) |
| alembic | 1.20.1 | MIT, `02-VERSIONES.md:129` | [EJECUTADO](evidencia/ana/15_downgrade_upgrade.out.txt), [EJECUTADO](evidencia/ana/20_comparar_esquemas_e1.out.txt) |
| pytest / httpx | 9.2.0 / 0.29.0 | MIT / BSD-3-Clause, `02-VERSIONES.md:174-176` | [EJECUTADO](evidencia/ana/18_pytest_esquema_e1.out.txt) |
| uv | 0.11.32 | — (herramienta de resolución, no se distribuye) | [EJECUTADO](evidencia/ana/19_lock_rangos_sim.out.txt) |
| PostgreSQL + PostGIS | 18.6 + 3.6 (`postgis/postgis:18-3.6`) | PostgreSQL / GPL-2.0 (PostGIS, servicio aparte, ya en el repo) | [EJECUTADO](evidencia/ana/15_downgrade_upgrade.out.txt) |
| Valkey | 9.0.8 (`valkey/valkey:9.0.8-alpine`) | BSD-3-Clause, `02-VERSIONES.md:64` | [EJECUTADO](evidencia/ana/18_pytest_esquema_e1.out.txt) |
