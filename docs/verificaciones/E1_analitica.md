# E1 · Analítica hidráulica y cierre del hito M4

Fecha: 30 de diciembre de 2026. Rama `HorizonF16` (cierra E1 y el hito M4). Banco de pruebas en la nube: 4 CPU y 15 GB, Python 3.14.10, PostgreSQL 18 + PostGIS 3.6, Valkey 9.0.8, Node 24. **Todas las pruebas usan datos sintéticos o redes públicas:** todavía no hay operador real ni telemetría o facturación de campo.

Cómo actualizar a esta fase: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md), sección 14. Migración `0029_ipuf_balance`.

## Alcance cerrado de la etapa E1

| Fase | Qué entrega | Migración | PR / informe |
| --- | --- | --- | --- |
| `E1a` | Pronóstico horario liviano de demanda por organización (`statsforecast` y `mlforecast`), comparación contra método simple y retiro de PyTorch de la imagen `api` | `0026_forecast_runs` | PR #38 |
| `E1b` | Caudal mínimo nocturno (2 a 5 a. m., hora de Colombia) y diferencia diaria frente al modelo evaluados con CUSUM unilateral | `0027_leak_detection` | PR #39 · [`2026-12-29-e1b-posibles-fugas.md`](2026-12-29-e1b-posibles-fugas.md) |
| `E1c` | Calibración de rugosidad Hazen-Williams por grupos, separación por punto de medición y aviso cuando una demanda uniforme explica lo mismo | `0028_roughness_calibration` | PR #40 · [`2026-12-29-e1c-rugosidad.md`](2026-12-29-e1c-rugosidad.md) |
| `E1c2` | Balance IPUF agregado sin datos personales, umbrales del IANC en reglas, pantallas y avisos de analítica, rótulo de demostración en Grafana y flujo manual desactivado de BattLeDIM | `0029_ipuf_balance` | Esta entrega |

## Decisiones técnicas de E1c2

| Decisión | Por qué |
| --- | --- |
| `ipuf` y `formula_version` se guardan siempre en `NULL` | La fórmula oficial del IPUF (CRA) no está confirmada contra el texto oficial con un ingeniero. La pantalla muestra «IPUF: fórmula pendiente de confirmar contra el texto oficial», la base impide guardar un `ipuf` sin `formula_version` y no se sembró ninguna regla `IPUF_REF_*` |
| `ipuf_balances` solo permite `SELECT` e `INSERT`, y se corrige con `replaces_id` | Conserva la trazabilidad sin borrar evidencia ni guardar filas por suscriptor o datos personales. `inflow_source` solo admite `macromedicion` y una llave foránea compuesta `(replaces_id, network_id)` impide cruzar redes incluso en modo sistema |
| El IANC no se calcula con el modelo: queda `NULL` («Sin datos») y solo se muestra con `nrw_source = 'macromedicion'` | EPANET conserva la masa: lo que entra es igual a lo que sale, con fugas o sin ellas. Restar los dos da siempre 0 %, y un 0 % le diría a un acueducto que no pierde agua. Los valores viejos se conservan sin mostrarse |
| No hay dos balances IPUF vigentes del mismo periodo y sector, tampoco al corregir; un periodo que quedó libre se puede volver a registrar | Se comprueba en `ipuf_balance.record()` dentro de la transacción que bloquea la red. Se quitó el índice único sobre las filas iniciales, porque impedía volver a registrar un periodo para siempre |
| Las cifras se revisan antes de guardar y lo ambiguo («12.5») se rechaza | Los registros no se borran, y «12.500» se guardaba como 12,5 m³ |
| Tres reglas nuevas en `audit_rules` en lugar de umbrales fijos (`30`, `20`, `15`) | `IANC_TECNICO_CRITICO` (30 %), `IANC_TECNICO_ELEVADO` (20 %) y `PERDIDAS_REALES_TECNICO` (15 %) quedan pendientes de revisión del ingeniero. La pantalla y las recomendaciones leen el umbral desde la API; si una regla se desactiva, no se usa respaldo fijo |
| Se quitó el umbral `1500` de `overview.py` y los rótulos de SSPD | El `1500` no tenía fuente y el IANC no salía de macromedidores. Se rotula «umbral técnico» y nunca «alerta SSPD» ni «límite de la SSPD» |
| «Demanda mínima simulada» separada del caudal nocturno medido | El valor que antes aparecía como «CMN» en el balance sale de la simulación; el caudal mínimo nocturno medido con sensores pertenece a `E1b` (`NightFlowPanel.tsx`) |
| `alerta_sspd` y `alerta_tecnica` se traducen a `technical_alert` solo en `src/api/core/stored_json.py` | Permite seguir leyendo JSON histórico ya guardado sin reescribir registros previos |
| `aq_grant_bi()` añade únicamente lectura de `networks.is_demo` para `grafana_bi` | Así los cinco tableros de Grafana marcan las redes sintéticas como `[DEMOSTRACIÓN]` con el mínimo permiso posible; `downgrade()` restaura la función exacta de `0025_bi_views` |
| Flujo de BattLeDIM (`.github/workflows/battledim-benchmark.yml`) manual y desactivado | Solo tiene `workflow_dispatch`, acciones fijadas por SHA y `ZENODO_VERIFIED: "false"`: no descarga ni sube datos ni inventa sumas SHA-256 hasta confirmar licencia y archivos en Zenodo (`4017659`) |

## Resultados medidos en E1c2

| Comprobación | Resultado |
| --- | --- |
| `ruff check .`, `ruff format --check .` (412 archivos), `mypy` (207 archivos), `scripts/guardrails.py` | Sin errores |
| `scripts.compare_schemas` (Alembic frente a cadena legada estampada) | Idénticas |
| Migración `0029_ipuf_balance`: subir, bajar a `0028_roughness_calibration` con datos cargados y volver a subir | Correcto; los datos anteriores no cambian y el permiso `networks.is_demo` de `grafana_bi` pasa de `True` a `False` y vuelve a `True` |
| Pruebas del servidor (`pytest tests/`), 88 de 88 archivos, entrando como `aquality_app_login` con worker Celery, SeaweedFS S3, Azurite, corpus público 28/28, `psql 18`, `pdftotext`, `gitleaks` y Node 24 | **2.024 correctas, 0 fallidas y 2 omitidas** (en 6 lotes secuenciales por el tope de 10 min por comando; las 2 omitidas son `test_f07_backups.py` sin el binario opcional `age` y `test_f24a_cartography.py` porque la red opcional `red_cerete_profesional_v9` no está en la base estándar) |
| Integridad de `epanet/modelos/*/red_activa.inp` | Los 5 archivos `OK` tras toda la suite |
| `frontend/aquality-web`: `npm run lint`, `npm run build` (26/26 páginas), Vitest | Sin errores; **226 de 226** (51 archivos) |
| `frontend/aquality-landing`: `npm run lint`, `npm run build` | Sin errores |
| Pruebas en navegador (`e2e/contenedor.sh --trace off`) sobre `aquality_e2e` | **Corrida 1:** 43/43 en el primer lote y 7/8 en el segundo (`visual.spec.ts` modo claro agotó espera tras `403` puntual en `/api/v1/overview/timeline`); al reintentar solo `visual.spec.ts` pasó **4/4** (42,6 s). **Corrida 2** (misma base): lote 2a **25/25** (5,0 min) y lote 2b **26/26** (5,8 min) → **51 de 51** sin fallos. Accesibilidad `axe-core` WCAG 2.2 AA limpia en las 20 pantallas y el lanzador abierto (oscuro y claro). Sin cambios en capturas de referencia |
| Recorrido real en Chromium con los 4 roles (`admin`, `ingeniero`, `gerencia`, `operador`) en `/overview`, `/nhits`, `/stumpy` (ambas pestañas) y `/water-balance` | Correcto: **0 errores JS** y **0 peticiones repetidas** en 4 s de reposo en las 24 vistas (`23` con `total=0`, y `operador /water-balance` con `total=1` por un único reintento de 403). `ingeniero` creó y corrigió un balance IPUF (`replaces_id`) viendo «Vigente» y «Reemplazado»; `gerencia` solo consultó sin formulario; `operador` vio aviso limpio de permiso denegado; ninguna mención a SSPD |
| Imagen de producción `aquality/api` (`docker-compose.prod.yml`) | En el banco local (`e1c2-local`): **973 MB sin comprimir** (`973.950.976` bytes, bajo el tope de `1.000.000.000` bytes); `docker image inspect` reporta `1.287.132.448` bytes (`1.287 MB` en almacenamiento local overlay2). En el runner de GitHub Actions (`CI`, ejecución `52688767944`): **970 MB sin comprimir** y **300 MB comprimida** (`containerd`). Importa `holidays`, `mlforecast`, `sklearn`, `statsforecast` y `utilsforecast`; no incluye PyTorch (`No module named 'torch'`) |

## Defectos encontrados

- **Transiciones CSS activas con movimiento reducido en el lanzador de módulos (corregido tras fallo en CI):** en la segunda corrida de E2E del CI (`corrida-2`), `e2e/modules.spec.ts` (`movimiento reducido: el lanzador abre sin animación`) recibió `2` animaciones en lugar de `0`. La causa era `transition-duration: 0.01ms !important` en `@media (prefers-reduced-motion: reduce)` (`globals.css`), porque una duración mayor que `0s` igual crea objetos `CSSTransition` en Chromium cuando cambia el foco o el acento del ícono en `ModuleTile`. Se cambió a `transition-duration: 0s !important; transition-delay: 0s !important;` (conservando `animation-duration: 0.01ms !important` para `@keyframes` con `forwards`) y se añadió `motion-reduce:transition-none` en `ModuleTile` (`ModuleLauncher.tsx`).
- **Doble conteo del llenado de tanques en `src/api/tasks/balance_tasks.py` (corregido):** la consulta usaba `ABS(rs.demand)` para sumar embalses y tanques. En WNTR un tanque llenándose tiene `rs.demand > 0`, así que ese caudal entrante se sumaba como si fuera suministro adicional a la red. En la red pública sin fugas EPA `Net3` eso inventaba un **IANC simulado de 31,30 %** (`990,06 L/s` frente a `680,14 L/s` consumidos), y también inflaba la entrada en redes con tanques (`cienaga_de_oro`: `160,37` frente a `36,78 L/s`; `sahagun`: `179,69` frente a `38,40 L/s`; `san_carlos`: `42,34` frente a `6,82 L/s`). Ahora usa `-rs.demand`, y exige entrada positiva.
- **El IANC del modelo era siempre 0 % (corregido en la revisión):** sin el error anterior, la resta da 0 en las 5 redes del repositorio, en `Net1` y en `Net3`, incluso con fugas puestas en 40 nudos. Se dejó de calcular.
- **Formulario IPUF (corregido en la revisión):** «12.500» se guardaba como 12,5; corregir un balance con las fechas de otro dejaba dos vigentes; y una cifra enorme respondía con un error 500. Ahora hay formato colombiano con revisión previa, control de periodos también en las correcciones, y un 422 claro. La pantalla avisa si lo facturado supera lo que entró.
- **Fallo puntual en `e2e/visual.spec.ts` modo claro durante la primera pasada (no modificado, transitorio):** apareció un `401` en `/api/v1/auth/refresh` seguido de `403` en `/api/v1/overview/timeline`, agotando el tiempo de espera en `/telemetry`. Pasó `4/4` al reintentar y `26/26` en la segunda pasada completa sobre la misma base.
- **Limitaciones previas que siguen vigentes (de `E1b` y `E1c`):** la calibración de demanda valida con lecturas de ensayo (`samples = -1`); la ficha de tubería desde el mapa muestra «Longitud: Sin dato» porque la tesela no trae ese campo; las redes importadas no traen material ni año de instalación y se agrupan solo por diámetro.

## Lo que no se hizo ni se probó

- **IANC medido:** los umbrales están listos, pero todavía ninguna función llena `nrw_source`; hace falta definirlo con macromedición y facturación reales.
- **Tableros de Grafana:** se probaron las consultas y los permisos, no la pantalla de un Grafana encendido.
- **Periodos traslapados:** dos balances con fechas distintas que se cruzan se aceptan.
- **Datos reales de un operador:** no hay telemetría, macromedición ni facturación real todavía. `ANALYTICS_ENABLED` permanece apagado por defecto.
- **Fórmula oficial del IPUF:** no se implementó ni se dedujo; permanece en `NULL` hasta cotejar el texto oficial CRA.
- **Banco público BattLeDIM (`Zenodo 4017659`):** no se descargó ni se activó el flujo de evaluación.
- **Herramientas MCP, agentes/LLM (`E2`, `E3`) y conexión SCADA/OT (`E4`):** fuera del alcance de `E1`.

## Qué debe revisar el ingeniero civil

- Confirmar el texto oficial vigente de la fórmula del **IPUF** (resoluciones CRA correspondientes) y los valores de referencia `IPUF_REF_*` antes de habilitar el cálculo.
- Revisar y avalar o ajustar las tres reglas técnicas nuevas de `audit_rules`: `IANC_TECNICO_CRITICO` (30 %), `IANC_TECNICO_ELEVADO` (20 %) y `PERDIDAS_REALES_TECNICO` (15 %).
- Completar la revisión pendiente de las reglas iniciales de `E1b` (`CUSUM_K`, `CUSUM_H`, `CUSUM_H_RESIDUO`, ventana y horas mínimas, `DESVIACION_TELEMETRIA_PCT`) y `E1c` (`RUGOSIDAD_FACTOR`, `RUGOSIDAD_C_HW`, `RUIDO_MANOMETRO`).
- Confirmar la licencia y las sumas SHA-256 de BattLeDIM antes de activar `.github/workflows/battledim-benchmark.yml`.
