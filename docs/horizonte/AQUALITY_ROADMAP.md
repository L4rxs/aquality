# AQUALITY_ROADMAP — Documento rector de Aquality después de M2

| Campo | Valor |
|---|---|
| Identificador del documento | `R-DOC-AQUALITY-ROADMAP` |
| Versión | 1.0 (borrador para revisión del usuario) |
| Fecha | 2026-12-12 |
| Base de código analizada | rama `main`, commit `f9e802d` ("M2 · F11–F24d verificadas en el PC (#15)") |
| Estado | **Propuesto.** No reemplaza ninguna decisión hasta que el usuario lo apruebe (ver `R-DEC-01`). |
| Relación con el plan vigente | Cumple el papel de entrada de **F29** (investigación) y de **F30** (análisis y decisión) de `docs/proximos-pasos/PLAN_MAESTRO.md`. Según F30, ninguna fase de agente empieza antes de que el usuario apruebe el análisis y el plan replanteado. |
| Alcance | Solo este archivo. No cambia código ni otros documentos. |

---

## 0. Cómo usar este documento

### 0.1 Convenciones para personas y para agentes de IA

- Cada sección, tabla, requisito o etapa tiene un **identificador estable** `R-<ÁREA>-<NN>`. Al citar este documento desde un plan, un ADR, un commit o una instrucción a un agente, cite el identificador, no el número de página ni el título.
- Áreas: `RES` resumen · `EST` estado del producto · `MED` cifras medidas · `PRO` propuesta del 8-dic · `CAT` catálogo de repositorios · `MER` industria y mercado · `MAT` matriz · `BRE` brechas · `CON` contradicciones · `SOB` lo que sobra · `ARQ` arquitectura · `AUT` autonomía · `ETA` etapas · `COMP` compuertas · `DEC` decisiones abiertas · `GLO` glosario · `FUE` fuentes.
- Los identificadores no se reutilizan. Si un elemento se retira, se marca **retirado** y conserva su número.
- Palabras con significado fijo:
  - **debe** / **no debe**: obligatorio.
  - **puede**: opcional.
  - **estimación**: cifra o juicio propio, no medido ni publicado por una fuente. Toda estimación lleva la palabra *estimación* al lado.
  - **interpretación**: lectura propia de una fuente.
  - **no encontrado**: se buscó y no apareció en las fuentes leídas; no significa que no exista.
  - **declarado por el proveedor**: cifra de marketing, caso de estudio o nota de prensa del propio proveedor, sin verificación independiente.
- Todas las fuentes externas se consultaron el **2026-12-12**. Las fuentes internas son archivos del repositorio en el commit `f9e802d`.
- Las rutas de archivo son relativas a la raíz del repositorio.
- Los criterios **"Hecho cuando"** son verificables por una persona o por un script. Cada uno dice **cómo se verifica**.

### 0.2 Principios no negociables (vigentes desde el 6-dic-2026)

Estos principios mandan sobre cualquier otra parte de este documento. Un agente que planifique trabajo a partir de este documento **debe** rechazar cualquier tarea que los contradiga.

| ID | Principio |
|---|---|
| `R-PRI-01` | El motor hidráulico y el motor de reglas deciden; la IA no. Ninguna cifra de presión, caudal, cumplimiento o impacto sale de un modelo de lenguaje: sale de una herramienta determinista invocada en la misma sesión. |
| `R-PRI-02` | Firmar, aprobar modelos, avalar reglas y actuar sobre infraestructura física siempre requieren una persona, reautenticación y registro. |
| `R-PRI-03` | No se envían datos personales de suscriptores a un modelo externo. |
| `R-PRI-04` | La plataforma debe poder funcionar sin Internet. |
| `R-PRI-05` | No se publica ninguna métrica que no se haya medido. |
| `R-PRI-06` | Sin secretos, contraseñas ni identificadores de modelos de IA en el repositorio. No se suben archivos derivados de OpenStreetMap (ODbL). |

### 0.3 Índice

1. `R-RES` Resumen ejecutivo
2. `R-EST` Estado real del producto en M2
3. `R-PRO` Evaluación de la propuesta del 8-dic
4. `R-CAT` Catálogo de repositorios y tecnologías
5. `R-MER` Industria y mercado
6. `R-MAT` Matriz de contraste y brechas
7. `R-ARQ` Arquitectura objetivo elegida y descartadas
8. `R-AUT` Niveles de autonomía y controles humanos
9. `R-ETA` Roadmap técnico por etapas
10. `R-DEC` Decisiones abiertas
11. `R-GLO` Glosario
12. `R-FUE` Fuentes
13. `R-PRO-A` Anexo A: clasificación completa de la propuesta del 8-dic

---

## 1. Resumen ejecutivo (`R-RES-01`)

**Qué es Aquality hoy.** Un gemelo digital hidráulico multiorganización, sólido en lo determinista: importa modelos EPANET, simula con WNTR/EPANET 2.2, audita proyectos contra la Res. 0330/2017 con reglas avaladas, firma informes con SHA-256 y QR, y aísla organizaciones con RLS. Tiene 1.114 pruebas pytest en verde al cierre de F24d (fuente interna: `docs/proximos-pasos/PLAN_MAESTRO.md`, registro de F24d). **No tiene ninguna integración con modelos de lenguaje, ningún conector SCADA y ninguna telemetría real.** La "IA" existente (N-HiTS, STUMPY) está apagada por defecto, y la "calibración" solo escala demandas por facturación.

**A dónde va.** La dirección ya está decidida: de gemelo digital a plataforma de IA para la gestión de acueductos. Este documento propone **cómo**.

**Recomendación (`R-ARQ-02`, arquitectura B).** Construir una **capa propia de herramientas tipadas** sobre los servicios deterministas que ya existen, publicarla con un **servidor MCP propio**, y orquestarla con un **orquestador neutral respecto al proveedor**. El modelo por defecto es un **modelo abierto local** con licencia Apache-2.0; los modelos en la nube (Claude, GPT, Gemini, Grok) son opcionales, siempre con datos seudonimizados. La IA vive en la zona de TI; la telemetría OT entra **solo de lectura y empujada desde la OT**; la IA **nunca escribe** consignas.

**Por qué esa y no otra.**
- Es lo que hacen los líderes en 2026: el modelo de lenguaje llama al motor hidráulico por MCP y la plataforma impone los permisos (Xylem Vue Harness, Autodesk Assistant; fuentes `R-FUE-I10`, `R-FUE-I32`).
- Es lo único compatible con `R-PRI-03` y `R-PRI-04`: ningún proveedor en la nube documenta residencia de datos en Colombia (`R-CAT-07`).
- Reutiliza casi todo lo que ya existe: servicios puros, tareas Celery rastreadas, RLS en workers.

**Qué cambia frente a la propuesta del 8-dic.**
- Se descarta el nivel de autonomía A4 (acciones de control por el agente).
- El funcionamiento sin Internet deja de ser condicional.
- Se agrega la reautenticación que la propuesta omite.
- Se prohíbe explícitamente enviar datos de suscriptores.
- No se empieza ningún diseño de agente (F28a) antes de aprobar F30.

**Orden de trabajo (`R-ETA`).**

| Etapa | Contenido |
|---|---|
| `E0` Puesta en piloto | Dominio, cuentas reales, aval de reglas, red del operador cargada y calibrada, convenio de datos (Ley 1581), y corrección de cuatro brechas de control: reautenticación en calibración y telecontrol, bitácora inmutable, teselas con RLS y estado "ejecutado". El token en el historial ya está cerrado (`R-EST-03.05`). |
| `R-COMP-01` | **Compuerta de piloto.** |
| `E1` | Analítica no generativa con datos reales (pronóstico liviano, caudal nocturno, rugosidad). |
| `E2` | Capa de herramientas y servidor MCP. |
| `E3` | Asistente local supervisado, de solo lectura. |
| `E4` | Telemetría de solo lectura. |
| `E5` | Flujos supervisados con aprobación. |
| `E6` | Empaquetado y despliegue. |

**El mercado colombiano empuja en la misma dirección.**
- Desde 2027 la Res. CRA 1032/2026 solo reconoce en tarifa 4 m³ por suscriptor al mes a los grandes prestadores y les exige un Plan de Reducción de Pérdidas (`R-FUE-C05`). El IPUF nacional de 2024 fue 10,34 (`R-FUE-C01`).
- La Res. 0330 obliga a tener modelos calibrados y validados cada 5 años (art. 57) y redes sectorizadas (art. 58).
- El valor está en pérdidas, sectorización y cumplimiento con evidencia, no en un chat.

**Cinco decisiones que el usuario debe tomar primero:**
1. `R-DEC-01`: aprobar este documento como F30.
2. `R-DEC-02`: elegir el operador piloto.
3. `R-DEC-03`: elegir el hardware para el modelo local.
4. `R-DEC-04`: decidir si se acepta la licencia TSL de TimescaleDB o se usa pg_partman.
5. `R-DEC-05`: definir el modo de despliegue del piloto (servidor del operador o nube).

---

## 2. Estado real del producto en M2 (`R-EST`)

Fuente: lectura del código en `f9e802d`, no solo de los documentos. Donde el código y la documentación difieren, manda el código, y la diferencia se registra en `R-CON`.

### 2.1 Pila y arquitectura (`R-EST-01`)

| Capa | Componente real | Archivo de referencia |
|---|---|---|
| API | FastAPI 0.165.1; routers delgados que delegan en servicios (ADR 0009); errores RFC 9457 | `src/api/main.py`, `src/api/routers/`, `src/api/services/`, `src/api/core/problemas.py`, `docs/adr/0009-routers-delgados-y-servicios.md` |
| Datos | SQLAlchemy Core 2.1.9 con `text()` sobre psycopg 3.3.9; un solo motor de conexión; PostgreSQL 18 con PostGIS 3.6; Alembic | `src/api/core/database.py`, `alembic/versions/`, `docs/adr/0010-capa-de-datos-psycopg3.md` |
| Tareas | Celery 5.7.0 con colas `simulacion_batch`, `simulacion_interactiva`, `auditoria`, `general` y `ml`; 24 tareas; `TareaRastreada` con `core.tareas.encolar` (registro previo, contexto RLS en cabeceras, progreso por `GET /api/v1/tareas/{id}`) | `src/core/celery_app.py`, `src/core/tareas.py`, `src/api/tasks/` |
| Mensajería y caché | Valkey 9.0.8 | `docker-compose.yml` |
| Simulación | WNTR 1.5.0 con `EpanetSimulator` (EPANET 2.2); demanda fija (DD), sin PDD | `src/epanet/simulator.py`, `src/epanet/importer.py` |
| Mapa | Martin 1.16.1 (dos capas, `auto_publish: false`, `maxzoom 14`); MapLibre 5.24 | `martin/config.yaml` |
| Frontend | Next.js 16.2.6, React 19.2.4, TanStack Query, Zustand | `frontend/aquality-web/` |
| Almacén | SeaweedFS, S3 o Azure con Object Lock; repositorio de modelos con versiones `.inp` inmutables | `src/api/services/almacen/`, `src/api/services/modelos.py`, ADR 0015 |
| Aislamiento | RLS con el rol `aquality_rls`, en tres modos (`organizacion`, `sistema`, `cerrado`); el contexto viaja también a los workers | `src/api/core/rls.py`, `alembic/versions/0016_organizaciones_rls.py`, ADR 0016 |
| Despliegue | Docker Compose y Caddy (`forward_auth`); dos modos de despliegue | `docker-compose.yml`, `docker-compose.prod.yml`, `Caddyfile`, ADR 0006 |

### 2.2 Módulos: qué hacen de verdad (`R-EST-02`)

Columnas: qué hace (según el código) · pruebas · límites medidos · deuda técnica · qué está a medias · punto de extensión para IA.

| ID | Módulo | Qué hace realmente | Pruebas | Límites medidos | Deuda | A medias | Extensión IA |
|---|---|---|---|---|---|---|---|
| `R-EST-02.01` | Ingesta de modelos | Lee `.inp` de cualquier codificación, propone sistemas de coordenadas candidatos, construye un informe previo y marca redes de demostración | `tests/test_f11_modelos.py` y corpus en `tests/corpus/` (redes públicas con SHA-256, 13 sintéticas y 12 acopladas) | BWSN2 (12.523 nudos): informe 2,6 s, importación 1,7 s (`R-MED-04`) | Sin pruebas por encima de 12.523 nudos | — | `ingesta.lector.leer_inp`, `informe.construir_informe`, `crs.candidatos` (`src/api/services/ingesta/`) |
| `R-EST-02.02` | Simulación | Periodo extendido con EPANET 2.2 vía WNTR, resultados por nudo y hora, simulación incremental horaria | Incluidas en los 1.114 tests | 24 h de BWSN2 en 12,6 s; incremental horario 0,614 s (v9) y 4,045 s (BWSN2) (`R-MED-04`, `R-MED-05`) | Solo demanda fija | PDD y fugas FAVAD (EPANET 2.3) ausentes | `epanet.simulator.run_simulation` + `extract_results` |
| `R-EST-02.03` | Cierres y escenarios | Analiza el aislamiento por cierre de una tubería, la caída de presión y los nudos afectados; escenarios con modificaciones | Incluidas | Cierre en frío de 4.981 nudos: 20,8 s en pantalla (tarea 18,03 s, motor 16,47 s); segunda corrida 7,9 s (`R-MED-01`) | — | — | `services.cierre.analizar_cierre`; `tasks.scenarios._aplicar_modificacion`. **Mejor primer flujo para un agente** (determinista y ya probado) |
| `R-EST-02.04` | Auditoría normativa (Res. 0330) | Motor de reglas (`motor.py`, 1.830 líneas) que audita proyectos: presión, diámetros e hidrantes; impacto incremental A/B sobre usuarios existentes (ADR 0017); dictamen con huella SHA-256 | `tests/test_f27_*` | 64–74 s por auditoría en Altos de las Acacias (`R-MED-03`) | Archivo grande; umbrales fuera de `auditoria_reglas` (IANC 30 %, desviación 15 %) | Solo cubre parte del RAS (no calidad ni energía) | `auditoria.motor.auditar`, `motor.impacto_incremental`, `motor.veredicto` |
| `R-EST-02.05` | Servicio normativo y aval de reglas | Elige la regla aplicable o responde "sin regla"; aval `R-<sha12>` con reautenticación; revocaciones inmutables | Incluidas | — | — | Regla `R-67d1dbf676d2` pendiente de aval | `normativo.elegir_regla`, `ServicioNormativo(db)` |
| `R-EST-02.06` | Confianza N0–N3 | Nivel de confianza ligado a la versión activa del modelo; banda Monte Carlo p05–p95 rotulada "NO una medición" | Incluidas | Más de 300 s (SIGKILL) en M2b; 190,6 s en 4.806 nudos; unos 15 s en el contenedor de desarrollo después de F24d; **sin medir en el PC** (`R-MED-02`) | — | Verificación en el PC pendiente | `confianza.calcular_banda_montecarlo` (determinista con semilla) |
| `R-EST-02.07` | Calibración | **Solo escala la demanda base** por facturación (factor 0,3–3,0) y valida con MAE contra mediciones de campo (umbral 5 mca). **No ajusta rugosidad** | Incluidas | — | — | Calibración de rugosidad (F16). La aprobación de la calibración **no reautentica** (`src/api/routers/calibration.py` L186–215) | `tasks/calibration.py:_ajustar_modelo_wntr`, `calcular_mae_vs_mediciones` |
| `R-EST-02.08` | Visitas de campo | Planea visitas, sugiere puntos explicados, compara lo medido con lo simulado, genera PDF | Incluidas | — | `visitas.py` de 1.322 líneas | Sin captura offline (decisión ADR 0003) | `visitas.sugerir`, `campo.comparar` |
| `R-EST-02.09` | Firma de documentos | Firma electrónica (Ley 527/1999, Decreto 2364/2012) con SHA-256, QR y verificación pública; reautenticación | Incluidas | — | 10 funciones SHA-256 casi iguales repartidas | Firma digital PAdES: solo una interfaz sin proveedor (`src/api/services/firma_digital.py`, ADR 0014). QR no probado con un teléfono | `firma.verificar` |
| `R-EST-02.10` | Telecontrol | **Registro de órdenes con simulación previa. No actúa sobre ningún equipo.** `aprobar` solo pone `estado='ejecutado'` | Incluidas | 45,8 s en API bajo carga (`R-MED-06`) | La API responde "Comando aprobado y ejecutado" (`src/api/routers/scada_control.py` L155) y el frontend muestra "EJECUTADO" | Sin OPC UA, MQTT, Modbus ni DNP3. Aprobar **no reautentica** (`scada_control.py` L131) | Solo como **registro de recomendaciones** (`R-AUT`) |
| `R-EST-02.11` | Telemetría | Ingesta con sesión humana; promedios; series horarias para IA | Pocas | **Sin medición de rendimiento** | Sin cuentas de servicio; WebSocket `/ws/{red_id}` sin uso en el frontend | Telemetría real: no hay ninguna | `telemetria_ia.series_horarias`, `estado_telemetria` |
| `R-EST-02.12` | IA no generativa | N-HiTS (pronóstico) y STUMPY (anomalías) sobre telemetría real | `tests/test_f05_ia_honesta.py` | **N-HiTS sin medir** | `ML_HABILITADO=false`; worker `ml` en perfil opcional; `/api/v1/kpis/prediccion_demanda` responde 503 porque la imagen `api` no trae `neuralforecast`, y es un `async def` que bloquea el bucle de eventos; un solo modelo global mezcla todas las organizaciones | `predicciones_demanda` y `detecciones_anomalias` se leen pero nunca se escriben | Reemplazar por pronóstico liviano (F14) |
| `R-EST-02.13` | Balance hídrico (IANC) | IANC **estimado desde la simulación**, no desde macromedición ni facturación; alerta si supera el 30 % (umbral fijo en `src/api/tasks/balance_tasks.py`) | Incluidas | — | Umbral fijo en el código | No calcula el IPUF que hoy usa la regulación (`R-MER-08`) | `balance_hidrico.historial_ianc` |
| `R-EST-02.14` | Calidad del agua | Simulación de cloro y edad del agua, sin laboratorio | Incluidas | — | Solo para las redes de la variable de entorno `REDES` | Redes importadas por la interfaz no se simulan | — |
| `R-EST-02.15` | Alertas | Alertas de sistema por Telegram o SMTP | — | — | Tabla `configuracion_alertas` sin uso | **Las alertas de dominio no se envían a nadie** | Inserción en `alertas` como disparador |
| `R-EST-02.16` | BI | Tareas de refresco y tableros Grafana | **No se prueba** | — | **Roto:** las seis vistas `mv_*` y el rol `grafana_bi` no existen en la cadena Alembic | — | — |
| `R-EST-02.17` | Organizaciones y usuarios | Esquema y RLS por organización | `tests/test_f13_organizaciones.py` | — | **No hay API** para gestionar organizaciones ni `usuarios_redes`; no hay cuentas de servicio | — | Identidad de agente (`R-ARQ-02`) |
| `R-EST-02.18` | Bitácora | Registra quién, IP, acción, éxito, recurso y detalle, con conexión propia | — | — | **No es inmutable:** `aquality_rls` tiene UPDATE y DELETE sobre `bitacora_accesos` (`aq_otorgar_rls()`); no registra lecturas ni acciones de tareas | Hash encadenado | Registro de acciones de agentes |
| `R-EST-02.19` | Teselas | Martin publica dos capas | — | Mapa: 58 fps con GPU en el PC; 9–16 fps con SwiftShader (`docs/verificaciones/f24c-fps-mapa.md`) | **Martin se conecta como dueño del esquema y no aplica RLS**; su única protección es `forward_auth` de Caddy | — | — |
| `R-EST-02.20` | Frontend | Módulos de red, auditoría, calibración, visitas, telecontrol | 115 pruebas Vitest; E2E 41/41 | — | 67 usos de `any`; 5 componentes llaman a la API sin pasar por la capa de datos; paneles grandes (`frontend/aquality-web/src/features/auditoria/AuditoriaPanel.tsx`, 754 líneas); `applyMapPadding` solo maneja el lado izquierdo (`frontend/aquality-web/src/components/layout/ModulePanel.tsx`); las pruebas E2E dejan datos | Modo demo con datos simulados (`frontend/aquality-web/src/lib/demo`); sin SSE | Tarjetas de herramientas y aprobaciones (`R-ETA-03`) |
| `R-EST-02.21` | Landing | Página comercial | — | — | **Cifras y logos inventados** (por ejemplo "95 %" en `frontend/aquality-landing/src/components/sections/AISection.tsx` L20) | — | Debe retirarse o corregirse (`R-PRI-05`) |

### 2.3 Cifras medidas disponibles (`R-MED`)

Solo estas cifras están medidas. Cualquier otra cifra de rendimiento es desconocida. No hay mediciones de rendimiento de telemetría, concurrencia de la API, N-HiTS ni redes de 50.000 nudos.

| ID | Medición | Valor | Fuente interna |
|---|---|---|---|
| `R-MED-01` | Cierre de válvula en frío, 4.981 nudos | 20,8 s en pantalla (tarea 18,03 s, motor 16,47 s); segunda corrida 7,9 s; antes de F24c 35,4 s | `docs/verificaciones/2026-12-12-m2b/INFORME.md`; `docs/verificaciones/2026-12-12-m2/INFORME_M2.md` |
| `R-MED-02` | Banda Monte Carlo de confianza | Más de 300 s (SIGKILL) en M2b; 190,6 s en 4.806 nudos; unos 15 s en el contenedor de desarrollo después de F24d (docstring de prueba); **sin medir en el PC** | M2b; pruebas de F24d |
| `R-MED-03` | Auditoría de proyecto, Altos de las Acacias | 64–74 s cada una | M2b |
| `R-MED-04` | BWSN2, 12.523 nudos | Informe 2,6 s; importación 1,7 s; simulación 24 h 12,6 s | `PLAN_MAESTRO.md`, registro de F25 |
| `R-MED-05` | Simulación incremental horaria | 0,614 s (v9); 4,045 s (BWSN2) | `PLAN_MAESTRO.md`, registro de F8 |
| `R-MED-06` | Telecontrol bajo carga | 45,8 s en API | M2b |
| `R-MED-07` | Añadir una red v10 de extremo a extremo | Unos 119 s | M2 |
| `R-MED-08` | Mapa | 58 fps con GPU en el PC; 9–16 fps con SwiftShader | `docs/verificaciones/f24c-fps-mapa.md` |
| `R-MED-09` | Picos de memoria | api 611 MiB; postgres 433 MiB | M2 |
| `R-MED-10` | Pruebas al cierre de F24d | 1.114 pytest aprobadas y 71 omitidas; 115 Vitest; E2E 41/41; 61 archivos de prueba con 985 funciones | `PLAN_MAESTRO.md`, registro de F24d |

Equipo de la verificación M2: Windows 11 con 8 GB de RAM y WSL2 con 5 GB. **Interpretación:** ese equipo no puede alojar un modelo de lenguaje local junto a la plataforma (`R-DEC-03`).

### 2.4 Brechas de control y seguridad encontradas en el código (`R-EST-03`)

Estas brechas contradicen `R-PRI-02` o debilitan el piloto. Se corrigen en `E0` (`R-ETA-00`).

| ID | Brecha | Evidencia | Por qué importa |
|---|---|---|---|
| `R-EST-03.01` | Aprobar una calibración no pide reautenticación | `src/api/routers/calibration.py` L186–215 | Aprobar un modelo es una acción de `R-PRI-02` |
| `R-EST-03.02` | Aprobar una orden de telecontrol no pide reautenticación y la marca "ejecutado" | `src/api/routers/scada_control.py` L131 y L155; `src/api/services/telecontrol.py:aprobar`; `frontend/aquality-web/src/features/telecontrol/ValveControl.tsx` | Dice que actuó cuando no actuó; contradice el README ("Orden registrada") |
| `R-EST-03.03` | La bitácora se puede modificar | `aq_otorgar_rls()` concede UPDATE y DELETE sobre `bitacora_accesos` | Sin registro inmutable no hay trazabilidad para acciones de agentes |
| `R-EST-03.04` | Martin no aplica RLS | `martin/config.yaml` (conexión como dueño del esquema) | Una falla en `forward_auth` expondría la geometría de todas las organizaciones |
| `R-EST-03.05` | Token de GitHub en el historial | `docs/archive/agents/mcp_servers_template.json`, commits `b5eee99` y `4c576fe` (en `HEAD` ya no está) | **Cerrado** (2026-12-12): el usuario confirma que ese token ya no existe en su cuenta de GitHub. No queda trabajo en E0 |
| `R-EST-03.06` | Sin cuentas de servicio | Ingesta de telemetría solo con sesión humana | Un conector o un agente no deben usar la sesión de una persona |
| `R-EST-03.07` | Pool de BD sin `statement_timeout` | `src/api/core/database.py` (`pool_size=20, max_overflow=10` por proceso) | Una consulta lenta de un agente puede agotar el pool |
| `R-EST-03.08` | Versión inconsistente | `FastAPI(version="9.5.0")` frente a 10.0.0 del proyecto | Confunde el registro de qué versión respondió |
| `R-EST-03.09` | Unos 76 endpoints sin `response_model` | `src/api/routers/` | Un agente necesita salidas tipadas |

### 2.5 Pendientes del cierre de M2 (`R-EST-04`)

| ID | Pendiente | Fuente |
|---|---|---|
| `R-EST-04.01` | Verificación de F24d en el PC: el plan dice que falta; el commit de fusión dice "verificadas en el PC"; no hay informe de F24d en `docs/verificaciones/` | `PLAN_MAESTRO.md`; `git show f9e802d` |
| `R-EST-04.02` | QR de firma no probado con un teléfono | `PLAN_MAESTRO.md` |
| `R-EST-04.03` | Vistas BI ausentes en Alembic | `R-EST-02.16` |
| `R-EST-04.04` | Las pruebas E2E dejan datos en la base | Notas de verificación |
| `R-EST-04.05` | Aval de la regla `R-67d1dbf676d2` | `PLAN_MAESTRO.md` |
| `R-EST-04.06` | Falta el informe final de M2 posterior a F24d; la tabla de fases del plan está desactualizada | `PLAN_MAESTRO.md` §2 |

**Documentos desactualizados** (no se tocan aquí; se registran para el plan):
- `docs/operacion/RUNBOOK_INCIDENTES.md` y `docs/operacion/BI_SELF_SERVICE.md`: contactos inventados.
- `docs/horizonte/GUIA_MODULO_TELEMETRIA_IOT_SCADA.md`: anterior a F13.
- `docs/horizonte/ROADMAP_EVOLUCION.md`: propone una PWA, contra el ADR 0003.
- Diagrama C4.
- README: dice "15 decisiones" y hay 17 ADR.

**Antecedente que no debe repetirse:** `docs/archive/ia-simulada/` registra que la primera IA fracasó porque se entrenó con datos simulados.

### 2.6 Puntos de extensión para IA ya existentes (`R-EST-05`)

| ID | Recurso | Uso por un agente |
|---|---|---|
| `R-EST-05.01` | Funciones casi puras: `run_simulation`/`extract_results`, `cierre.analizar_cierre`, `confianza.calcular_banda_montecarlo`, `auditoria.motor.auditar`, `ServicioNormativo`, `ingesta.leer_inp`/`construir_informe`, `crs.candidatos`, `campo.comparar`, `telemetria_ia.series_horarias`, `visitas.sugerir`, `firma.verificar` | Herramientas tipadas de lectura o cálculo (`R-ARQ-02`, componente `HER`) |
| `R-EST-05.02` | Tareas Celery rastreadas: `analizar_cierre`, `run_scenario_simulation`, `simular_antes_de_operar`, `run_calibration_pipeline`, `analizar_importacion` (cola `simulacion_interactiva`); `ejecutar_auditoria_task` (`auditoria`); `recalcular_confianza_task` (`simulacion_batch`) | Seguimiento, progreso y fallo explícito sin código nuevo. Una cola `agentes` solo exige una entrada en `TASK_ROUTES`, en `LIMITES` y un worker |
| `R-EST-05.03` | Guardarraíles: candidato más aprobación humana (calibración); simulación previa más aprobación (telecontrol); excepción justificada firmada; aval de reglas; firma con reautenticación; "sin telemetría no hay IA"; "sin regla no hay umbral"; RLS en API y workers | El agente hereda estos controles; no los reemplaza |
| `R-EST-05.04` | Tablas inmutables por disparador: `documentos_firmados`, `avales_reglas`, `revocaciones_aval`, `modelos_version`, `reportes_generados` bloqueados | Patrón a copiar para `bitacora_accesos` y para el registro de agentes |
| `R-EST-05.05` | Eventos: inserción en `alertas`; fin de `TareaRastreada` (COMPLETED/FAILED); WebSocket de telecontrol | Disparadores para vigilancia programada (`R-AUT-01`, nivel A3) |

---

## 3. Evaluación de la propuesta del 8-dic (`R-PRO`)

Documento evaluado: `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`. Tiene 4.164 líneas, está fechado el 8-dic-2026 y fue leído completo. El contraste se hizo con `PLAN_MAESTRO.md`, con el código y con la versión anterior del plan en la rama `origin/fase/F27b-correcciones-verificacion`.

### 3.1 Método y resultado (`R-PRO-01`)

- Cada idea recibió un identificador `P-NNN` y una de cuatro clases:
  - **SR**: sólida y respaldada (por el código, por un principio vigente o por práctica industrial con fuente);
  - **VSE**: valiosa pero sin evidencia;
  - **PRE**: prematura (depende de algo que no existe: F30, telemetría, operador, proveedor);
  - **DES**: descartable (contradice un principio o una decisión, o es duplicado u obsoleto).
- Resultado: **171 ideas**. **93 SR, 41 VSE, 28 PRE y 9 DES.**
- El inventario completo, con ubicación en la propuesta, justificación y evidencia, está en el **Anexo A** (`R-PRO-A`).

**Hallazgo central (`R-PRO-02`):** la propuesta del 8-dic **no menciona Grok, xAI ni MCP** (cero apariciones de `grok`, `xai` ni `mcp`). El único proveedor de IA que nombra es Codex, como herramienta de desarrollo. La propuesta de Grok, xAI y MCP está en dos lugares:
- en la versión anterior del plan maestro (`origin/fase/F27b-correcciones-verificacion:docs/proximos-pasos/PLAN_MAESTRO.md`, L66–78 y L824–930: F28 "Servidor MCP", F29a "Agentes con Grok", F29b);
- en un README de la convocatoria que no está en ninguna rama.

Se evalúa por separado en `R-PRO-05`, sin darla por decidida.

**Defecto de forma (`R-PRO-03`):** la propuesta creció por anexos sucesivos. Por eso tiene:
- dos órdenes de trabajo incompatibles: §10.2 y §43;
- dos esquemas de fases web: §41.10 (D0–D6) y §44.9 (W0–W8);
- un encabezado duplicado (§42.5).

### 3.2 Lo más valioso de la propuesta (SR que este roadmap adopta) (`R-PRO-04`)

| ID propuesta | Idea | Por qué se adopta | Dónde entra |
|---|---|---|---|
| P-23, P-24 | Catálogo de herramientas tipadas que llaman a los servicios existentes, con permiso, alcance, idempotencia, auditoría y versión; primer catálogo por dominio | `src/api/services/` y `src/api/schemas/` ya existen; es la forma natural de exponerlos | `R-ARQ-02` (componente `HER`), `R-ETA-02` |
| P-29 | El modelo de lenguaje nunca sustituye el resultado determinista; si el servicio falla, no hay cifra | Es `R-PRI-01` y el principio de F5 | `R-AUT-03` |
| P-36 | Flujo "análisis de cierre y alternativa" | `services/cierre.py` es determinista y está probado | Primer flujo de `R-ETA-03` |
| P-37 | Flujo "auditoría de proyecto y borrador de dictamen" con firma humana | Motor, aval y firma ya existen | `R-ETA-05` |
| P-31, P-33 | Acciones con controles especiales; ejecución segura con vista previa, aprobación, clave de idempotencia y verificación | Telecontrol ya exige simulación previa; faltan idempotencia y reautenticación | `R-AUT-02`, `R-ETA-00` |
| P-18, P-48 | Contexto mínimo por interacción; reverificación de permisos en el servidor antes de cada herramienta; identidad hasta los workers | RLS en API y workers ya probado (`tests/test_f13_organizaciones.py`) | `R-ARQ-02` |
| P-42, P-43, P-44 | Registro normativo versionado; categorías de conocimiento; el agente no convierte normas en reglas de producción | Base existente en `alembic/versions/0007`, `0008` y `0011_aval_reglas.py`; faltan vigencia, derogatoria y ámbito | `R-ETA-05` |
| P-46, P-47 | Clasificar cada resultado (medido, importado, simulado, estimado) con procedencia; N0–N3 como contexto del agente | `services/confianza.py` ya rotula la banda | `R-AUT-03` |
| P-49, P-34 | SCADA solo lectura primero; IEC 62443; modelo de lenguaje fuera del lazo de control; separar recomendación de actuación | Coincide con F18 y con la guía CISA de 2025 (`R-FUE-C45`) | `R-ARQ-02`, `R-AUT` |
| P-60 | Evaluación del agente: casos de referencia, abstención, inyección, aislamiento, regresión por versión de modelo; ningún cambio de modelo sin evaluación | Práctica estándar; coherente con `R-PRI-05` | `R-ETA-02`, `R-ETA-03` |
| P-137, P-152 | Matriz afirmación → capacidad → prueba → evidencia → aprobación; matriz obligatoria de contenido | Aplica `R-PRI-05` a la comunicación | `R-ETA-00` (landing) |

### 3.3 Evaluación de la propuesta Grok, xAI y MCP (`R-PRO-05`)

Esta propuesta se escribió para una convocatoria. Por eso **no se toma como decisión**: Grok se evalúa en las mismas condiciones que Claude, GPT, Gemini y los modelos abiertos locales (`R-CAT-07`).

| ID | Idea | Clase | Justificación |
|---|---|---|---|
| G-01 | Exponer **toda** función de la plataforma como herramienta de un servidor MCP propio, con alcance por organización | PRE (se adopta en parte) | MCP es un estándar abierto, vigente (especificación 2026-07-28) y soportado por todos los proveedores evaluados (`R-CAT-06`). Pero "toda función" es excesivo: se exponen solo herramientas de lectura y cálculo, y borradores (`R-AUT-02`) |
| G-02 | Grok por la API de xAI como primer proveedor | PRE (se rechaza como decisión previa) | Elección motivada por la convocatoria, no por evaluación. Una API en la nube no cumple por sí sola `R-PRI-04`. xAI no documenta residencia en Colombia ni en Latinoamérica (`R-FUE-P04`). Puede ser **uno más** de los proveedores opcionales detrás del orquestador |
| G-03 | Ninguna herramienta firma, aprueba modelos, avala reglas ni envía órdenes a equipos | SR | Es `R-PRI-02` |
| G-04 | Cada número sale de una herramienta de la misma sesión; cada artículo citado existe en las reglas vigentes | SR | Verificable; es `R-PRI-01` |
| G-05 | Las herramientas devuelven agregados por nudo o sector, sin datos personales de suscriptores | SR | Es `R-PRI-03` y es más estricta que la propuesta del 8-dic (`R-CON-05`) |
| G-06 | Banco de unas 200 tareas con objetivos (uso de herramientas ≥ 95 %, éxito ≥ 90 %, fidelidad 100 %, rechazo de pedidos inseguros 100 %) | VSE | Los porcentajes son **objetivos de diseño, no mediciones**. Nunca se publican como resultados (`R-PRI-05`) |
| G-07 | Copiloto de escenarios (ventana óptima de cierre, borrador de orden y de aviso) y asistente matutino de operación | PRE | El copiloto de cierres es viable sobre `services/cierre.py` (`R-ETA-03`). El asistente de operación depende de telemetría real (`R-ETA-04`) |
| G-08 | Agente de voz para cuadrillas y reportes públicos en X | DES | Atado a una plataforma (X) del mismo grupo empresarial que xAI; riesgos de privacidad y de condiciones de uso; sin comprador |
| G-09 | Publicar los resultados medidos del banco en el README y el showcase | SR con condición | Solo si se miden |
| G-10 | Latencia p95 de herramientas medida y documentada; clave del proveedor solo en secretos | SR | Requisitos verificables y de higiene |

**Veredicto (`R-PRO-06`):** de la propuesta Grok se conserva lo que es independiente del proveedor: G-01 acotado, G-03, G-04, G-05, G-09 y G-10. **Grok no se omite**, porque cumple lo mismo que los demás en la nube: no entrena con datos de la API sin permiso, retiene 30 días, ofrece ZDR y soporta MCP remoto. **Pero no tiene ninguna ventaja que justifique elegirlo primero.** La decisión de proveedor en la nube es opcional y se toma con el banco de evaluación (`R-DEC-06`).

### 3.4 Lo que contradice los principios o el plan (`R-PRO-07`)

Ver la tabla completa en `R-CON` (sección 6.3). Las contradicciones de mayor gravedad son:
- el nivel A4 permite al agente acciones de control (C-01);
- no hay prohibición de enviar datos de suscriptores (C-05);
- el funcionamiento sin Internet queda condicional (C-03);
- no hay reautenticación (C-04);
- F28a empieza antes de F30 (C-07).

---

## 4. Catálogo de repositorios y tecnologías (`R-CAT`)

### 4.1 Método (`R-CAT-01`)

- **Fecha:** 2026-12-12.
- **Actividad:** medida con clones *bare* de solo commits sobre la rama por defecto: fecha del último commit, commits en 12 meses y autores distintos en 12 meses. Esta última cifra es aproximada: incluye bots y personas con varios correos.
- **Estrellas:** solo donde se obtuvieron de la API de búsqueda de GitHub ese día. Donde dice "no medido", no se obtuvieron. **No se estiman.**
- **Licencias:** leídas del archivo `LICENSE` del repositorio y del campo de licencia en PyPI.
- **Pruebas prácticas:** hechas en entornos virtuales aislados fuera del repositorio de Aquality. **No se instaló nada en Aquality.**
- **Límites del método:**
  - la API REST de GitHub no estuvo disponible en la sesión;
  - `huggingface.co` y `datos.gov.co` estuvieron bloqueados;
  - las pruebas se corrieron con Python 3.13, mientras Aquality usa 3.14.
- **Compatibilidad con un producto propietario:**
  - **Sí**: MIT, BSD, Apache-2.0, PostgreSQL;
  - **Con condiciones**: LGPL, usada como biblioteca sin modificar; EPL o EDL; TSL;
  - **No**: GPL-3.0 para distribuir, EUPL-1.2 (copyleft que alcanza el acceso en línea), BSL, y repositorios sin licencia (todos los derechos reservados; solo se pueden leer).
- **Veredictos:**
  - **usar**: candidato a dependencia, con versión fijada;
  - **referencia**: leer el método o el diseño, no incorporar código;
  - **descartar**: no usar.

### 4.2 Simulación hidráulica (`R-CAT-02`)

| Repositorio | Licencia (¿compatible?) | Actividad (último commit; commits 12 m; autores 12 m) | Estrellas | Madurez y pruebas | Dependencias | Encaje con Aquality | Veredicto |
|---|---|---|---|---|---|---|---|
| [USEPA/WNTR](https://github.com/USEPA/WNTR) | Revised BSD (sí) | 2026-12-09; 50; 9–10 | 483 | Proyecto de la EPA desde 2014; CI completa; 119 archivos de prueba; `wntr` 1.5.0 (2026-07-01) | 5 núcleo (numpy, scipy, networkx, pandas, matplotlib). **`import wntr` falla sin `six`, que PyPI no declara** | Ya es el núcleo (`src/epanet/simulator.py`). En Net3, `EpanetSimulator` tardó unos 0,037 s y `WNTRSimulator` unos 0,6 s. Una fuga sintética en el nudo 123 dio caídas de presión de 1,1–1,5 m alrededor | **Usar** (ya en uso; fijar `wntr==1.5.0` y declarar `six`) |
| [OpenWaterAnalytics/EPANET](https://github.com/OpenWaterAnalytics/EPANET) | MIT (sí) | 2026-10-26 (rama `dev`); 71; 11–14 | 437 | v2.3.5 (2026-02-19); CI en 4 plataformas | C, sin dependencias | EPANET 2.3 trae fugas FAVAD y balance de flujo. WNTR sigue en 2.2 | **Usar** (vía `epanet-plus` u `owa-epanet`) |
| [WaterFutures/EPANET-PLUS](https://github.com/WaterFutures/EPANET-PLUS) | MIT (sí) | 2026-11-27; 75; 4–5 | 10 | v0.3.3; CI | numpy, sympy | EPANET 2.3 y MSX en una extensión C | **Usar** (para FAVAD y balance, junto a WNTR) |
| [OpenWaterAnalytics/epanet-python](https://github.com/OpenWaterAnalytics/epanet-python) | MIT por subcarpetas; sin LICENSE en la raíz; `owa-epanet` 2.3.5 en PyPI sin licencia declarada (condicional) | 2026-03-10; 5; 1 | 86 | 13 pruebas | 0 | Enlace de bajo nivel a la API C 2.3 | Referencia |
| [USEPA/EPANET2.2](https://github.com/USEPA/EPANET2.2) | MIT | 2026-12-08; 1; 1 | 271 | README: "DEPRECATED… archived" | — | El desarrollo vivo está en OWA | Descartar |
| [OpenWaterAnalytics/EPyT](https://github.com/OpenWaterAnalytics/EPyT) | **EUPL-1.2 (no)** | 2026-11-28; 53; 3–4 | 83 | v2.3.5.4 | — | Duplica WNTR; la licencia alcanza el uso SaaS | Referencia |
| [epanet-js/epanet-js-toolkit](https://github.com/epanet-js/epanet-js-toolkit) | MIT (sí) | 2026-10-19; 167; 4 | 223 | v0.9.0; CI; 41 pruebas | WebAssembly | EPANET en el navegador. **Choca con el ADR 0003** (sin WASM) | Referencia (solo si se revisa el ADR 0003) |
| [epanet-js/epanet-js](https://github.com/epanet-js/epanet-js) (aplicación) | MIT inicial y **FSL-1.1-MIT** (no) | 2026-12-11; 3.918; 5 | 250 | Producto activo | — | Competidor parcial en edición de modelos | Referencia de UX; no incorporar código |
| [KIOS-Research/WEPANET](https://github.com/KIOS-Research/WEPANET) | MIT | 2026-11-30; 100; 2 | 17 | Repo creado el 2026-10-14 | Rust | Interfaz EPANET y MSX | Referencia (muy nuevo) |
| [USEPA/EPANETMSX](https://github.com/USEPA/EPANETMSX) | MIT | 2025-03-27; 0; 0 | 19 | MSX-2.0 | — | Calidad multiespecie (cloro) | Referencia (mejor vía EPANET-PLUS) |
| [meghnathomas/MAGNets](https://github.com/meghnathomas/MAGNets) | MIT | 2024-04-26; 0; 0 | 21 | v0.1.10 | — | Reducción de modelos | Referencia (WNTR tiene `morph.skeletonize`) |
| [oopnet/oopnet](https://github.com/oopnet/oopnet) | MIT | 2023-10-05; 0; 0 | 23 | Inactivo | — | Redundante con WNTR | Descartar |
| [Quantum4WaterDistribution/wntr-quantum](https://github.com/Quantum4WaterDistribution/wntr-quantum) | Apache-2.0 | 2026-06-30; 1; 1 | 0 | Depende de paquetes instalados desde git | — | Experimental | Descartar |
| [pyswmm/pyswmm](https://github.com/pyswmm/pyswmm) | BSD-2 | 2026-11-13; 48; 8 | 387 | v2.2.0 | — | Alcantarillado, fuera del alcance actual | Descartar (salvo alcance de alcantarillado) |

### 4.3 Fugas, datos de referencia y aprendizaje automático (`R-CAT-03`)

| Repositorio o dataset | Licencia (¿compatible?) | Actividad | Estrellas | Madurez | Dependencias o tamaño | Encaje | Veredicto |
|---|---|---|---|---|---|---|---|
| [WaterFutures/EPyT-Flow](https://github.com/WaterFutures/EPyT-Flow) | MIT (sí) | 2026-11-28; 102; 9–10 | 46 | v0.17.5 (2026-12-03); CI; 23 pruebas; académico con pocos mantenedores | 14 núcleo (epanet-plus, scikit-learn, geopandas, falcon); unos 736 MB instalado; descarga datos de `filedn.com` | Genera escenarios con fugas, fallas de sensor, ataques y SCADA sintético para entrenar y evaluar **sin datos de un cliente** | **Usar** en un entorno de I+D separado, nunca en el núcleo FastAPI |
| [WaterFutures/WaterBenchmarkHub](https://github.com/WaterFutures/WaterBenchmarkHub) | MIT (código; cada dataset con su licencia) | 2026-12-10; 129; 11 | 25 | v0.5.4 | — | Cargadores de 98 fichas: BattLeDIM, LeakDB, BWDF, L-Town, Net1, Net3 | **Usar** (I+D) |
| BattLeDIM / L-Town ([Zenodo 10.5281/zenodo.4017659](https://zenodo.org/record/4017658)) | **CC BY 4.0** (sí, con atribución) | Publicado 2020-09-07 | — | Benchmark de referencia | 550,5 MB | SCADA de 5 min de 2018–2019 con fugas conocidas. Es el banco que ya eligen F14 y F15 | **Usar** (siempre rotulado como dato de referencia) |
| LeakDB ([Zenodo 10.5281/zenodo.13985057](https://zenodo.org/records/13985057)) | **CC BY 4.0** (sí) | Publicado 2024-10-24 | — | Miles de escenarios | 13,9 GB | Validación estadística de detectores | **Usar** (I+D) |
| KIOS-Research/BattLeDIM y LeakDB (código) | **EUPL-1.2 (no)** | 2022 y 2024 | 30 y 83 | MATLAB | — | Métrica de puntuación | Referencia (reimplementar) |
| [SWN-group-at-TU-Berlin/LILA](https://github.com/SWN-group-at-TU-Berlin/LILA) | **GPL-3.0 (no)** | 2024-10-27; 0 | 10 | Tercer lugar en BattLeDIM 2020 | — | Regresión por pares de sensores más CUSUM; muy adecuado con poca telemetría de presión | Referencia (reimplementar desde el artículo, no copiar) |
| [sandialabs/chama](https://github.com/sandialabs/chama) | Revised BSD (sí) | 2026-04-10; 1; 1 | 79 | 0.3.0 (2023-11-27); CI; poco mantenimiento | Pyomo, pandas, numpy, scipy | Ubicación óptima de sensores con escenarios de WNTR y solver MIP abierto (HiGHS o CBC) | **Usar con cautela** (versión fijada, worker aislado) |
| [Nixtla/statsforecast](https://github.com/Nixtla/statsforecast) | Apache-2.0 (sí) | 2026-12-08; 134; 36 | 5.019 | v2.1.1 (2026-07-16); CI | Liviano | Línea base de pronóstico por sector (MSTL, AutoETS). Ya lo propone F14 | **Usar** |
| [Nixtla/mlforecast](https://github.com/Nixtla/mlforecast) | Apache-2.0 (sí) | 2026-12-10; 212; 20 | 1.316 | v1.1.0; CI; 65 pruebas | LightGBM, scikit-learn | Variables exógenas (clima, festivos de Colombia). Ya lo propone F14 | **Usar** |
| [Nixtla/neuralforecast](https://github.com/Nixtla/neuralforecast) | Apache-2.0 | 2026-12-10; 221; 50 | 4.341 | v3.4.0 | torch, pytorch-lightning, ray | Es lo que hoy carga N-HiTS (pesado) | Referencia (solo si los modelos livianos no bastan) |
| [unit8co/darts](https://github.com/unit8co/darts) | Apache-2.0 | 2026-12-04; 257; 76 | 9.618 | 0.48.1 | 20 directas | Pronóstico y anomalías todo en uno | Referencia |
| [WaterFutures/wf4bwdf](https://github.com/WaterFutures/wf4bwdf) | MIT (código); **licencia de datos desconocida** | 2025-09-23; 0 | 7 | v1.0.0 | — | Evaluador oficial de la competencia de pronóstico BWDF 2024 | **Usar** como banco interno; no redistribuir los datos |
| [DiTEC-project/gnn-pressure-estimation](https://github.com/DiTEC-project/gnn-pressure-estimation) (GATRes) | MIT | 2025-04-07; 0 | 27 | Código de investigación | torch | Estimar presión en nudos sin sensor (Truong et al., WRR 2024, DOI 10.1029/2023WR036741) | Referencia o prototipo |
| [DiTEC-project/DiTEC_WDN_dataset](https://github.com/DiTEC-project/DiTEC_WDN_dataset) | MIT (código); datos en Hugging Face, licencia no verificada | 2026-10-31; 24 | 13 | v1.0.1 | — | Generador de escenarios | Referencia |
| [BME-SmartLab/GraphConvWat](https://github.com/BME-SmartLab/GraphConvWat) | MIT | 2022-01-19 | 16 | Investigación | torch | Reconstrucción de presiones | Referencia |
| [inaamashraf/physics_informed_gnns_for_wds](https://github.com/inaamashraf/physics_informed_gnns_for_wds), [SPIGNNs_for_WDSs](https://github.com/inaamashraf/SPIGNNs_for_WDSs) | **Sin licencia (no)** | 2024–2025 | 18 y 10 | Investigación | — | GNN informadas por la física | Referencia (solo lectura) |
| [HammerLabML/atmn](https://github.com/HammerLabML/atmn) | MIT | 2023-10-31; 0 | 2 | — | WNTR | Generación de fugas | Referencia (EPyT-Flow lo supera) |

### 4.4 Optimización y control (`R-CAT-04`)

| Repositorio | Licencia (¿compatible?) | Actividad | Madurez | Dependencias | Encaje | Veredicto |
|---|---|---|---|---|---|---|
| [Pyomo/pyomo](https://github.com/Pyomo/pyomo) | BSD-3 (sí) | 2026-12-07; 2.499; 69 | 6.11.0 (2026-11-20) | 0 núcleo | Programación de bombeo por tarifa horaria, ubicación de VRP y sensores (Chama lo usa); solvers abiertos | **Usar** |
| [google/or-tools](https://github.com/google/or-tools) | Apache-2.0 (sí) | 2026-12-11; 1.275; 52 | 9.15 | 6, entre ellas protobuf | CP-SAT para encendido y apagado de bombas con límite de arranques; planificación de cuadrillas | **Usar** (alternativa a Pyomo) |
| [anyoptimization/pymoo](https://github.com/anyoptimization/pymoo) | Apache-2.0 (sí) | 2026-11-29; 101; 14 | 0.6.2 | 8 | NSGA-II/III para energía frente a presión mínima y fugas, evaluando en WNTR | **Usar** |
| [WaterFutures/EPyT-Control](https://github.com/WaterFutures/EPyT-Control) | MIT | 2026-12-03; 62; 4 | 0.7.2 | torch, stable-baselines3 | Entornos Gymnasium, PID, LQR y aprendizaje por refuerzo para bombeo **en simulación** | Referencia o I+D (nunca conectado a equipos) |
| [meghnathomas/milpnet](https://github.com/meghnathomas/milpnet) | **Sin licencia** y requiere Gurobi (no) | 2024-04-12 | — | Gurobi | Formulación MILP de operación | Referencia (reimplementar en Pyomo con HiGHS) |
| [BME-SmartLab/rl-wds](https://github.com/BME-SmartLab/rl-wds) | **GPL-3.0 (no)** | 2022-12-05 | — | — | DQN sobre velocidad de bombas | Referencia de método |
| [daveonwave/gym4ReaL](https://github.com/daveonwave/gym4ReaL) | Apache-2.0 | 2025-07-03; 0 | — | — | Entorno de red de distribución | Referencia |
| [DEAP/deap](https://github.com/DEAP/deap) | LGPL-3.0 (condicional) | 2026-04-17; 6; 2 | — | — | Algoritmos evolutivos | Descartar (pymoo es más simple y más activo) |
| [vitenstc/epynet](https://github.com/vitenstc/epynet) | Apache-2.0 | 2021-06-02; 0 | Abandonado | — | — | Descartar |

### 4.5 Datos industriales: SCADA, IoT y series de tiempo (`R-CAT-05`)

| Repositorio | Licencia (¿compatible?) | Actividad | Verificación | Encaje | Veredicto |
|---|---|---|---|---|---|
| [FreeOpcUa/opcua-asyncio](https://github.com/FreeOpcUa/opcua-asyncio) (`asyncua` 2.2.0) | LGPL-3.0+ (condicional: importar sin modificar) | 2026-12-10; 644; 46 | **Probado aislado:** lectura (31,5), suscripción (llegó 32,1) y escritura de consigna (75,0). Sin certificado no hay cifrado ("password may get transferred in plaintext") | Cliente OPC UA **de solo lectura** en la DMZ. **La escritura queda deshabilitada por diseño** (`R-AUT-04`) | **Usar** (solo lectura, Sign&Encrypt obligatorio) |
| [eclipse-mosquitto/mosquitto](https://github.com/eclipse-mosquitto/mosquitto) | EPL-2.0 o EDL-1.0 (sí) | 2026-12-10; 407; 12 | — | Broker MQTT local; funciona sin Internet | **Usar** |
| [eclipse-paho/paho.mqtt.python](https://github.com/eclipse-paho/paho.mqtt.python) y [empicano/aiomqtt](https://github.com/empicano/aiomqtt) | EPL-2.0 o BSD-3; BSD-3 (sí) | 2026-11-04 y 2026-04-24 | — | Ingesta asíncrona en un worker | **Usar** (fijar versión; aiomqtt tiene 4 autores) |
| [pymodbus-dev/pymodbus](https://github.com/pymodbus-dev/pymodbus) | BSD-3 (sí) | 2026-12-11; 272; 50 | 3.16.3 | PLC y RTU pequeños, solo lectura | **Usar** |
| [influxdata/telegraf](https://github.com/influxdata/telegraf) | MIT (sí) | 2026-12-12; 1.637; 132 | Entradas `opcua`, `modbus` y `mqtt_consumer`, y salida `postgresql` | Recolector de borde en un solo binario que **empuja** hacia la DMZ | **Usar opcionalmente** en el borde |
| [timescale/timescaledb](https://github.com/timescale/timescaledb) | Mixta: Apache-2.0 fuera de `tsl/`; **TSL** dentro (compresión, agregados continuos, políticas). La TSL exige que el cliente no pueda modificar el esquema por DDL de Timescale y prohíbe ofrecerlo como DBaaS (condicional) | 2026-12-10; 1.452; 46 | 2.32.3; el CHANGELOG 2.29.0 declara soporte de PostgreSQL 16, 17 y 18 | Hypertables para telemetría en el mismo PostgreSQL 18 con PostGIS (F19) | **Usar** con revisión legal (`R-DEC-04`) |
| [pgpartman/pg_partman](https://github.com/pgpartman/pg_partman) | PostgreSQL License (sí) | 2026-11-17; 17; 5 | Particionado nativo desde 5.0.1 | Plan B sin condiciones: particiones por tiempo y retención; sin compresión columnar | **Usar** como plan B |
| [node-red/node-red](https://github.com/node-red/node-red) | Apache-2.0 | 2026-12-11; 1.022; 49 | — | Pasarela de borde configurable por técnicos; agrega Node.js | Referencia u opcional en planta |
| [FraunhoferIOSB/FROST-Server](https://github.com/FraunhoferIOSB/FROST-Server) | LGPL-3.0 (servicio aparte) | 2026-12-07; 355; 6 | — | API estándar OGC SensorThings; agrega la JVM | Referencia: modelar la telemetría compatible con SensorThings sin desplegar FROST |
| [emqx/emqx](https://github.com/emqx/emqx) | **BSL 1.1** desde 5.9.0 (no para empaquetar) | — | — | — | Descartar para empaquetar; conectarse como cliente si el operador ya lo tiene |
| [questdb/questdb](https://github.com/questdb/questdb), [influxdata/influxdb](https://github.com/influxdata/influxdb) | Apache-2.0; MIT o Apache-2.0 | Activos | — | Segunda base de datos sin ventaja a esta escala | Descartar |

### 4.6 Agentes, MCP, modelos locales y evaluación (`R-CAT-06`)

| Repositorio | Licencia (¿compatible?) | Actividad | Verificación práctica | Encaje | Veredicto |
|---|---|---|---|---|---|
| [modelcontextprotocol/modelcontextprotocol](https://github.com/modelcontextprotocol/modelcontextprotocol) (especificación) | En transición de MIT a Apache-2.0; documentación CC-BY-4.0 | 2026-12-10; 2.276; 160 | Versión vigente: **2026-07-28** | Contrato estándar de herramientas | **Usar** |
| [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) (`mcp` 2.3.0) | MIT (sí) | 2026-12-12; 475; 44 | **Probado aislado:** servidor de unas 20 líneas con una herramienta tipada de solo lectura; el esquema de entrada se publica, la salida estructurada llega y un argumento inválido se rechaza con `is_error=True`. **En v2, `FastMCP` pasó a llamarse `MCPServer`**; los tutoriales de v1 fallan. 57 MB y 31 paquetes | Servidor MCP propio de Aquality | **Usar** |
| [PrefectHQ/fastmcp](https://github.com/PrefectHQ/fastmcp) | Apache-2.0 | 2026-12-11; 2.571; 313 | — | Composición, autenticación y proxys sobre el SDK | Referencia u opcional |
| [pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai) | MIT (sí) | 2026-12-12; 5.690; 405 | **Probado sin red:** una herramienta con `requires_approval=True` no se ejecuta y devuelve `DeferredToolRequests`; al rechazarla, el agente recibe la negativa. Proveedores verificados en el paquete: openai, anthropic, google, xai, mistral, bedrock, **ollama**, **vllm** y compatibles con OpenAI. **Revisa actualizaciones a diario:** sin Internet hay que definir `PYDANTIC_AI_NO_VERSION_CHECK=1` y `PYDANTIC_AI_NO_BANNER=1`. 179 MB con openai y mcp | Orquestador neutral con aprobación humana nativa | **Usar** |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | MIT | 2026-12-11; 996; 58 | Aprobación con `interrupt`; 90 MB | Grafos con estado persistente | Alternativa |
| [openai/openai-agents-python](https://github.com/openai/openai-agents-python) | MIT | 2026-12-12; 1.957; 238 | `needs_approval`; 109 MB; versión 0.x | Centrado en la API de OpenAI | Referencia |
| [anthropics/claude-agent-sdk-python](https://github.com/anthropics/claude-agent-sdk-python) | MIT el código, pero su uso se rige por los términos comerciales del proveedor | 2026-12-11; 806; 44 | Trae el CLI y herramientas de sistema (lectura, escritura, shell) | Atado a un proveedor; herramientas de sistema que no deben estar cerca de la operación | Descartar para el asistente de operación |
| [huggingface/smolagents](https://github.com/huggingface/smolagents) | Apache-2.0 | 2026-12-11; 94; 41 | No se encontró aprobación por herramienta; su modo principal ejecuta código Python generado | Inadecuado para infraestructura | Descartar |
| [ollama/ollama](https://github.com/ollama/ollama) | MIT (sí) | 2026-12-11; 1.241; 97 | **Tiene modelos en la nube y búsqueda web:** hay que forzar `OLLAMA_NO_CLOUD=1` o `"disable_ollama_cloud": true` | Modelo local en instalaciones pequeñas | **Usar** (con la nube desactivada y verificada en el log) |
| [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT (sí) | 2026-12-12; 5.853; 1.188 | `llama-server` compatible con la API de OpenAI | Motor de Ollama; binarios mínimos | **Usar** |
| [vllm-project/vllm](https://github.com/vllm-project/vllm) | Apache-2.0 (sí) | 2026-12-12; 15.281; 2.814 | 78 dependencias núcleo; NVIDIA, AMD, Intel, Apple Silicon y CPU | Servidor con GPU y varios usuarios | **Usar** solo con GPU |
| [UKGovernmentBEIS/inspect_ai](https://github.com/UKGovernmentBEIS/inspect_ai) | MIT (sí) | 2026-12-11; 4.907; 364 | 40 dependencias | Banco de evaluación de agentes con herramientas y registros | **Usar** |
| [ShishirPatil/gorilla](https://github.com/ShishirPatil/gorilla) (BFCL) | Apache-2.0 | 2026-03-23; 11; 10 | — | Comparar modelos locales en llamada de funciones | Usar puntualmente |
| [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | MIT | 2026-12-12 | Telemetría: `PROMPTFOO_DISABLE_TELEMETRY=1`, aunque envía un aviso único de desactivación | Regresión de prompts y red-teaming en CI | Referencia |
| [confident-ai/deepeval](https://github.com/confident-ai/deepeval) | Apache-2.0 | 2026-12-11 | Telemetría: `DEEPEVAL_TELEMETRY_OPT_OUT=1` | — | Alternativa |
| [sierra-research/tau2-bench](https://github.com/sierra-research/tau2-bench) | MIT | 2026-12-07 | El paquete `tau2` de PyPI es otro proyecto | Método para diseñar tareas operador ↔ asistente | Referencia de método |
| [openai/evals](https://github.com/openai/evals) | MIT | 2026-04-14; 2 | Prácticamente inactivo | — | Descartar |

### 4.7 Proveedores de modelos: comparación neutral (`R-CAT-07`)

No se incluyen precios porque no se extrajeron de páginas oficiales con fecha. Tampoco se incluyen identificadores de modelos (`R-PRI-06`).

| Proveedor (familia) | Entrenamiento con datos de la API | Retención | ZDR | Residencia | Despliegue privado | Herramientas y MCP | Fuente |
|---|---|---|---|---|---|---|---|
| Anthropic (Claude) | "Never used for model training without your express permission" | No retiene por defecto; 30 días obligatorios para los modelos que designa como "Covered Models"; lotes 29 días; contenido marcado por seguridad hasta 2 años | A pedido (el conector MCP del lado del servidor no es elegible) | Inferencia "global" o "us"; almacenamiento solo "us". **Sin región latinoamericana** | Bedrock, Google Cloud, Microsoft Foundry | Herramientas nativas y conector MCP remoto | `R-FUE-P01` |
| OpenAI (GPT) | No, salvo que el cliente lo active | Registros de abuso hasta 30 días | Con aprobación; hay endpoints excluidos | EE. UU., UE con Suiza, Australia, Japón, India y EAU, entre otras. **Sin región latinoamericana** | Azure | Funciones y MCP remoto en la Responses API | `R-FUE-P02` |
| Google (Gemini) | **El nivel gratuito sí se usa para mejorar productos** y lo pueden revisar humanos; el pago no | Vertex: caché de hasta 24 h por defecto | Configurable en Vertex | Vertex lista Brasil (`southamerica-east1`); no se confirmó qué modelos | Vertex AI | Funciones; MCP experimental en el SDK | `R-FUE-P03` |
| xAI (Grok) | "Never trains on your API inputs or outputs without your explicit permission" | 30 días para auditoría de abuso | Por equipo, desde la consola | El endpoint por defecto no garantiza región; endpoint regional de EE. UU. **Sin región latinoamericana** | Azure AI Foundry; Oracle OCI | MCP remoto | `R-FUE-P04` |
| Modelos abiertos locales (Ollama, llama.cpp, vLLM) | No aplica: los datos no salen de la red | No aplica | No aplica | En el servidor del operador o del despliegue | Siempre | MCP vía PydanticAI o el SDK | `R-CAT-06` |

**Licencias de modelos abiertos (`R-CAT-08`):**

| Familia | Licencia | Fuente |
|---|---|---|
| Familia abierta de OpenAI (agosto de 2025) | Apache-2.0. Requisito oficial: unos 16 GB de memoria la variante pequeña y unos 80 GB la grande | `R-FUE-P05` |
| Gemma, generación 4 (abril de 2026) | Primera generación Gemma bajo Apache-2.0 | `R-FUE-P06` |
| Qwen | No es uniforme: el modelo mediano de una generación reciente es Apache-2.0; el modelo "Max" tiene licencia propia con límite de ingresos para servicio de modelos | `R-FUE-P07` (prensa; verificar en la ficha oficial de cada modelo) |
| Mistral | La mayoría Apache-2.0; algunos con un "MIT modificado" que exige licencia comercial por encima de cierto ingreso mensual | `R-FUE-P08` |
| Llama | Licencia propia, **no OSI**: atribución obligatoria, nombre de derivados y restricciones en la UE para los multimodales | `R-FUE-P09` |

**Conclusión (`R-CAT-09`):**
- Ruta por defecto: un **modelo abierto local con licencia Apache-2.0**. Cumple `R-PRI-03` y `R-PRI-04`.
- Los proveedores en la nube son equivalentes en lo esencial: no entrenan con la API de pago, retienen hasta 30 días, ofrecen ZDR y soportan MCP. Ninguno documenta residencia en Colombia.
- Como opción del operador, se admiten solo con datos seudonimizados y en planes que no entrenan.
- El destino debe estar en un país con nivel adecuado según la Circular SIC 005/2017, que incluye a EE. UU. y la UE (`R-FUE-C23`).
- **Ninguna elección de proveedor se hace sin correr antes el banco de evaluación propio** (`R-ETA-02`).

---

## 5. Industria y mercado (`R-MER`)

Todas las fuentes se consultaron el 2026-12-12. Las cifras de resultados de los proveedores son **declaradas por el proveedor**: **no se encontró ninguna evaluación independiente** de ninguno de estos productos.

### 5.1 Productos de referencia (`R-MER-01`)

| Producto | Qué automatiza | ¿Actúa solo sobre bombas o válvulas? | IA generativa y agentes (2024–2026) | Cómo cobra | Latinoamérica y Colombia | Fuentes |
|---|---|---|---|---|---|---|
| **Xylem Vue** (Idrica/GoAigua, Sensus, Pure) | Integración de datos, fugas por sectores nocturnos y acústica, escenarios en tiempo real, pronóstico de demanda, energía | No. Recomienda y prepara. Los agentes exigen aprobación humana para acciones con consecuencias operativas | Vue AI conversacional. "Vue Harness" anunciado el 1-dic-2026, en desarrollo: permisos por rol aplicados por el sistema, trazabilidad, auditoría y aprobación humana. Conexión por MCP; modelo intercambiable, también local | No público | Lanzamiento LatAm en Andesco 2023. Idrica en Barranquilla desde 2021 con AQSUR (Atlántico). SADM Monterrey | `R-FUE-I6`–`I17` |
| **Bentley OpenFlows WaterSight / WaterGEMS** | Modelo corriendo con condiciones de borde SCADA y pronóstico a 7 días; fugas por DMA; bombas; emergencias | No. Soporte a decisiones; "humans in the loop" | Bentley Copilot en vista previa (mayo de 2026); Copilot con RAG | £13.900 por instancia en el G-Cloud del Reino Unido | Sabesp. AMB Bucaramanga: −5 % de pérdidas, unos 7.000 m³/mes (declarado). EPM, red primaria | `R-FUE-I18`–`I26` |
| **Autodesk Info360 / InfoWater Pro** | Anomalías, calibración automatizada con SCADA, KPI de ANC, escenarios de corte | No. El Assistant sugiere y el usuario cambia el modelo | Assistant en InfoWater Pro 2027 que corre "simulaciones exploratorias" mediante una **capa MCP propia del agua** (noviembre de 2026). Info360 Plant retirado el 15-dic-2025 | Por capacidad: canales (Insight) y activos (Asset); precio no público | EPM usó BIM de Autodesk (2021); no se nombra Info360 | `R-FUE-I27`–`I33` |
| **Qatium** | Modelo desde GIS, escenarios, datos en vivo, caudal mínimo nocturno, relleno de huecos | No | Asistente Q; agentes "bajo control humano" anunciados; Gemini en Google Cloud o Gemma local para soberanía | **Freemium:** gratis hasta 16.000 puntos de consumo o 160 km; Enterprise a medida | No encontrado | `R-FUE-I34`–`I39` |
| **Aquasuite (Haskoning)** | "Operador virtual": pronóstico de 15 min a 3 días y consignas de producción y distribución | **El más cercano al lazo cerrado:** entrega consignas a la automatización local; el operador ve y ajusta | No usa IA generativa; "IA explicable" | No público | No encontrado | `R-FUE-I40`–`I43` |
| **TaKaDu CEM** | Anomalías (fugas, roturas, VRP, calidad, telemetría) y gestión de eventos | No | No encontrada | SaaS; declara un ROI de 5–10x | Chile (Essbio-Nuevosur, Esval, Aguas Magallanes). Perú: SEDAPAL en 137 sectores, 2,4 millones de m³ ahorrados el primer año (blog del BID) | `R-FUE-I44`–`I48`, `R-FUE-C37` |
| **Siemens SIWA** | Leak Finder (IA más modelo, unos 200 m), medidores, calidad, optimización de PTAR | No. Alertas y recomendaciones | No encontrada. Los nombres "SIWA LeakPlus" y "Water Network Monitoring" no aparecen en las fuentes leídas | Apps de autoservicio | No encontrado | `R-FUE-I49`–`I53` |
| **AVEVA** (PI System, CONNECT) | Historiador; 8 casos de uso de agua preconfigurados | No se dice | Asistente industrial genérico; MCP anunciado sin fecha | No público | No encontrado | `R-FUE-I54`–`I56` |
| **Veolia Hubgrade** | Servicio con expertos más software; consignas sugeridas para PTAR | Lo operan expertos de Veolia | Lenguaje natural en el centro de Scottsdale (2025) | A medida | No encontrado | `R-FUE-I57`–`I59` |
| **Suez Aquadvanced** | Fugas, calidad y presión | No | No encontrada | SaaS modular | No encontrado | `R-FUE-I60` |
| Otros: ASTERRA (satélite), FIDO (acústica), Baseform (pérdidas), RLCore (aprendizaje por refuerzo) | — | RLCore "puede operar independientemente" con control manual disponible | Baseform: asistente de IA presentado (iAgua, 5-nov-2026) | No público | Baseform con **Triple A Barranquilla** (2025). ASTERRA y FIDO en México | `R-FUE-I61`–`I67` |

### 5.2 Patrones de la industria (`R-MER-02`)

| ID | Patrón | Implicación para Aquality |
|---|---|---|
| `R-MER-02.01` | **Ya es commodity:** integrar datos, detectar fugas por caudal nocturno, pronosticar demanda, tableros de ANC y un asistente conversacional (en 2026 todos tienen uno o lo tienen en vista previa) | Un chat no diferencia. No competir en eso |
| `R-MER-02.02` | **Diferencial:** un modelo hidráulico calibrado y sincronizado, y escenarios en segundos o minutos. La tendencia es que **el modelo de lenguaje llame al motor hidráulico por MCP** en vez de razonar la hidráulica (Autodesk, Xylem, Bentley) | Aquality ya tiene el motor y los escenarios (`R-MED-01`). Exponerlos como herramientas es la apuesta correcta |
| `R-MER-02.03` | **Lo que importa es el arnés, no el modelo:** conectores, permisos aplicados por el sistema, trazabilidad, auditoría y aprobación humana, con el modelo intercambiable (Xylem, `R-FUE-I10`) | Arquitectura B (`R-ARQ-02`) |
| `R-MER-02.04` | **Calidad de datos como función de IA:** corregir lecturas, rellenar huecos, separar falsas alarmas | Componente de E4 (`R-ETA-04`) |
| `R-MER-02.05` | **Costo de entrada:** Qatium es gratis hasta 16.000 puntos de consumo. Hay presión sobre las licencias por instancia | Ver `R-DEC-08` (modelo de precio) |
| `R-MER-02.06` | **Ancla local:** Idrica, TaKaDu, ASTERRA y Baseform entran a LatAm con un operador o socio local | El piloto colombiano es el activo comercial principal (`R-ETA-00`) |
| `R-MER-02.07` | **Nadie publica resultados verificables:** casi todas las cifras son declaradas por el proveedor | Resultados medidos y reproducibles serían un diferencial (`R-PRI-05`) |
| `R-MER-02.08` | **Nadie actúa solo sobre la red de distribución.** Las excepciones (Aquasuite, RLCore) están en producción o tratamiento, y aun ahí el operador puede ver y sobrescribir | Confirma `R-PRI-02` y el límite de autonomía A3 (`R-AUT-01`) |
| `R-MER-02.09` | **Nadie publica niveles de autonomía formales** ni flujos de aprobación detallados, salvo el arnés de Xylem | Publicar `R-AUT` sería un diferencial de confianza |

### 5.3 Colombia: indicadores (`R-MER-03`)

| ID | Indicador | Valor | Fuente |
|---|---|---|---|
| `R-MER-03.01` | Prestadores en RUPS (acueducto y alcantarillado) | 2.829. **Estimación:** unos 2.788 con acueducto | `R-FUE-C01` |
| `R-MER-03.02` | Prestadores que reportan suscriptores de acueducto | 1.332. Solo 628 reportan continuidad. El IPUF está calculado para 294 APS en 277 municipios | `R-FUE-C01` |
| `R-MER-03.03` | Suscriptores de acueducto (2024) | 12.513.638 (93 % residenciales) | `R-FUE-C01` |
| `R-MER-03.04` | IPUF nacional | **10,34 m³/suscriptor·mes en 2024** (9,74 en 2023) frente al estándar de 6 | `R-FUE-C01` |
| `R-MER-03.05` | Continuidad | 22,78 h/día (2024) | `R-FUE-C01` |
| `R-MER-03.06` | IANC nacional en % | **No encontrado.** La CRA considera derogado el IANC como indicador regulatorio (concepto 144101/2024) | `R-FUE-C04` |
| `R-MER-03.07` | Presión de servicio | **No hay indicador nacional publicado** (interpretación) | `R-FUE-C01` |
| `R-MER-03.08` | IRCA 2024 | Urbano 6,0; rural 36,7; nacional 16,2 | `R-FUE-C02` |

### 5.4 Colombia: regulación que crea demanda (`R-MER-04`)

| ID | Norma | Qué exige | Oportunidad para Aquality (interpretación) | Fuente |
|---|---|---|---|---|
| `R-MER-04.01` | **Res. CRA 1032 del 24-mar-2026** (grandes prestadores, más de 5.000 suscriptores urbanos) | Se aplica desde el 1-jul-2026; primer año tarifario 2027. **IPUF\* = 4 m³/suscriptor facturado/mes**, con gradualidad (la gradualidad final no se verificó en el texto oficial). **Plan de Reducción de Pérdidas** y proyección de continuidad por APS | Con un IPUF nacional de 10,34, casi todos los grandes tendrán pérdidas no reconocidas en tarifa desde 2027. Hay incentivo directo para el balance hídrico, la sectorización y la priorización de pérdidas | `R-FUE-C05`, `C06`, `C07`, `C08` |
| `R-MER-04.02` | **Res. CRA 1038 del 30-jun-2026** (pequeños, rurales y comunitarios) | Desde el 1-ene-2027. IPUF\* = 6; Plan de Reducción de Pérdidas; índice de eficiencia; IRCA ≤ 5 % | Mercado más numeroso y con menos capacidad técnica | `R-FUE-C09` |
| `R-MER-04.03` | **Res. 0330/2017, art. 57** | Todo sistema de distribución debe tener un modelo hidráulico **calibrado y validado** con series de presión, caudal y nivel, revalidado al menos cada 5 años. Los plazos de 3 y 5 años ya vencieron (2020 y 2022) | Requisito normativo directo del producto. Hoy la calibración solo escala demandas (`R-EST-02.07`) | `docs/normativa/RES_0330_2017_texto_literal.md` |
| `R-MER-04.04` | **Res. 0330, art. 58** (modificado por la Res. 0799/2021) | Redes sectorizadas a partir de la modelación, con medición en todas las entradas y salidas | Sectorización asistida por el motor | Ídem |
| `R-MER-04.05` | **Res. 0330, arts. 61, 62 y 44** | Presión dinámica mínima de 10 o 15 m.c.a. según población; estática máxima de 50 m.c.a.; pérdidas técnicas de diseño ≤ 25 % | Ya implementado en el motor de reglas (`R-EST-02.04`) | Ídem |
| `R-MER-04.06` | **SUI** (Res. SSPD 20101300048765/2010; IUS por Res. SSPD 20221000284385/2022) | Continuidad, IMI, catastro de medidores, pérdidas e IRCA. No pide modelo ni presiones | Prellenar o validar los formatos del IUS | `R-FUE-C10`–`C13` |
| `R-MER-04.07` | **Ley 1581/2012 y Decreto 1377/2013** | El prestador es el Responsable; Aquality sería el **Encargado**, con contrato de transmisión (art. 25 del D. 1377). La transferencia internacional se rige por el art. 26 de la Ley 1581 y la Circular SIC 005/2017 | Convenio de datos de `R-ETA-00`. Los datos de red no son personales; los de suscriptores sí | `R-FUE-C22`, `C23` |
| `R-MER-04.08` | **CONPES 4144/2025** (Política Nacional de IA) y **Guía Ética de IA del DNP** (31-dic-2025) | "La decisión humana es central" | Coherente con `R-AUT` | `R-FUE-C24`, `C25` |
| `R-MER-04.09` | **CONPES 3995/2020** y **Decreto 338/2022** | Infraestructura crítica cibernética; ColCERT; reporte de incidentes | Plan conjunto de incidentes con prestadores públicos | `R-FUE-C26`, `C27` |

### 5.5 Quién compra y con qué presupuesto (`R-MER-05`)

| ID | Dato | Valor | Fuente |
|---|---|---|---|
| `R-MER-05.01` | SGP de agua potable y saneamiento básico (APSB) 2025 | 4,2 billones de pesos ($4.212.202 millones). Entre los usos permitidos están "macro y micromedición" y "reducción de agua no contabilizada" (Ley 1176/2007) | `R-FUE-C14` |
| `R-MER-05.02` | Departamentos | Destinan el 94 % de su SGP-APSB a esquemas regionales y planes departamentales de agua (PDA) | `R-FUE-C14` |
| `R-MER-05.03` | EPM: gemelo digital con WaterGEMS (Bentley) | Inversión de $5.000 millones desde 2023; 5 plantas, 370 km, 34 bombeos, 95 tanques. En octubre de 2026 habló de un gemelo de más de 4.200 km | `R-FUE-C28`, `C29` |
| `R-MER-05.04` | EAAB: consultoría con la Universidad de los Andes | $2.565 millones (2025), hoja de ruta de pérdidas. Compra de plataforma: no encontrado | `R-FUE-C30` |
| `R-MER-05.05` | MinVivienda | $6.700 millones para cerrar la sectorización de Riohacha. Plan de pérdidas en Santa Marta (60–67 %) | `R-FUE-C17` |
| `R-MER-05.06` | Banca multilateral | BID CO-L1316 Cartagena, USD 39,16 millones (2025); CAF Buenaventura, USD 76 millones; cooperación técnica BID CO-T1772 con un curso de pérdidas y sectorización | `R-FUE-C16`–`C18` |
| `R-MER-05.07` | Procesos SECOP con enlace y valor | **No encontrado.** La API de datos abiertos estuvo bloqueada; hay que buscarlos a mano (`R-DEC-09`) | — |

**Lectura (interpretación) (`R-MER-06`):**
- **Comprador económico:** el gerente o el área técnica de un prestador grande, por la Res. 1032, o el gestor del PDA y la alcaldía, en prestadores pequeños con dinero del SGP.
- **Problema por el que se paga:** pérdidas no reconocidas en tarifa desde 2027, y cumplimiento de los arts. 57 y 58 de la Res. 0330 con evidencia.
- **Rango de precio de referencia:** el único observado con fuente son consultorías y gemelos de $2.565–5.000 millones en las dos empresas más grandes del país. No sirve para municipios pequeños. El precio de Aquality queda como decisión abierta (`R-DEC-08`).

### 5.6 Latinoamérica (`R-MER-07`)

| País | Indicador | Valor | Año | Fuente |
|---|---|---|---|---|
| Brasil | Pérdidas en distribución | 39,53 %; metas federales del 30 % entre 2026 y 2032 y del 25 % desde 2033 | 2024 | `R-FUE-C31` |
| Chile | Agua no facturada | Unos 33 % | 2020–2024 | `R-FUE-C32`, `C33` |
| Perú | Agua no facturada en las EPS del interior | 35–36 % | 2023 | `R-FUE-C34` |
| México | Pérdidas por fugas en sistemas municipales | Unos 40 % | sin año (2022) | `R-FUE-C35` |
| Región (CAF, 26 ciudades) | Agua no contabilizada | Por encima del 40 % | 2018 | `R-FUE-C36` |

### 5.7 Lo que esto significa para el producto (`R-MER-08`)

**Brecha de producto:** Aquality calcula el IANC desde la simulación y alerta con un umbral fijo del 30 % (`R-EST-02.13`). La regulación vigente mide el **IPUF**, en m³ por suscriptor facturado al mes, y exige un **balance hídrico anual** y un **Plan de Reducción de Pérdidas**. Para hablarle al comprador, el balance debe:
- calcularse desde la macromedición y la facturación agregada (número de suscriptores facturados y volumen), sin datos personales;
- expresarse en IPUF;
- compararse con el IPUF\* que le aplica (4 o 6).

### 5.8 Seguridad de infraestructura crítica (OT) (`R-MER-09`)

| ID | Marco o hecho | Contenido relevante | Fuente |
|---|---|---|---|
| `R-MER-09.01` | ISA/IEC 62443 | Siete requisitos fundamentales (FR1–FR7; FR5 = flujo de datos restringido); zonas y conductos (3-2); niveles de seguridad SL1–SL4; requisitos de componentes de aplicación (4-2) | `R-FUE-C38`, `C39` |
| `R-MER-09.02` | Modelo Purdue | Niveles 0–5 con DMZ industrial 3,5 | `R-FUE-C40` |
| `R-MER-09.03` | NIST SP 800-82 Rev. 3 (septiembre de 2023) | Guía de seguridad OT | `R-FUE-C41` |
| `R-MER-09.04` | CISA, EPA y FBI: acciones para sistemas de agua (2024); HMI expuestas (diciembre de 2024) | No exponer controladores a Internet; MFA; inventario; DMZ o bastion host; registro de accesos remotos | `R-FUE-C42`, `C43` |
| `R-MER-09.05` | **"Principles for the Secure Integration of AI in OT"** (CISA, ASD-ACSC y otros, 3-dic-2025) | Arquitecturas **push**: los datos salen de la OT, sin acceso persistente de la IA. Conexiones nuevas solo por la DMZ. Transferencia unidireccional. Humano en el lazo. *Failsafe* que vuelve a la automatización tradicional o manual. "AI such as **LLMs almost certainly should not be used to make safety decisions** for OT environments". SBOM; el operador puede desactivar la IA | `R-FUE-C45`, `C46` |
| `R-MER-09.06` | Incidentes en agua | Oldsmar, 2021: hidróxido de sodio de 100 a 11.100 ppm desde la HMI (el FBI luego dijo que no pudo confirmar una intrusión dirigida). Unitronics, 2023: al menos 75 dispositivos comprometidos, 34 en agua de EE. UU. Muleshoe, 2024: desborde de un tanque | `R-FUE-C47`–`C50` |

**Conclusión de seguridad (`R-MER-10`), que este roadmap adopta como requisito:**
- La IA y el gemelo viven en los niveles 4 y 5 (TI) o, como mucho, en la DMZ 3,5, como una **zona IEC 62443 propia**.
- Reciben datos OT **empujados en un solo sentido**.
- **No tienen credenciales OT ni conexión entrante a la OT.**
- **Nunca escriben consignas, lógica, válvulas, bombas, dosificación ni alarmas.**
- Producen recomendaciones y órdenes de trabajo que un operador valida y ejecuta desde su propia HMI.
- Si la IA cae o se apaga, la operación sigue igual.

---

## 6. Matriz de contraste y brechas (`R-MAT`)

### 6.1 Matriz de cuatro columnas (`R-MAT-01`)

Columnas: **Código hoy** (`R-EST`) · **Propuesta del 8-dic** (`R-PRO`) · **Plan maestro** (`PLAN_MAESTRO.md`) · **Mercado y repositorios** (`R-MER`, `R-CAT`). La última columna remite al hallazgo derivado.

| ID | Capacidad | Código hoy | Propuesta del 8-dic | Plan maestro | Mercado y repositorios | Hallazgo |
|---|---|---|---|---|---|---|
| `R-MAT-01.01` | Agente o asistente con modelo de lenguaje | No existe | Agente integrado en el producto 1.0 (F28a–g), antes del piloto | F28 tentativa; ninguna fase de agente antes de aprobar F30 | Todos tienen asistente en 2026; es commodity. El diferencial es el arnés | `R-BRE-01`, `R-CON-07` |
| `R-MAT-01.02` | Herramientas tipadas | Funciones puras y tareas rastreadas, sin contrato de herramienta; unos 76 endpoints sin `response_model` | Catálogo con 12 atributos (P-23) | Lo define F30 | MCP 2026-07-28; SDK 2.3.0 probado | `R-BRE-02` |
| `R-MAT-01.03` | Proveedor de modelos | Ninguno | Pasarela multiproveedor; salida de datos permitida "con protección" | Grok/MCP en la versión anterior del plan; hoy lo decide F30 | Ningún proveedor tiene región en Colombia; modelos abiertos Apache-2.0 disponibles | `R-CON-05`, `R-DEC-03`, `R-DEC-06` |
| `R-MAT-01.04` | Sin Internet | El producto funciona sin Internet (no usa servicios externos) | Condicional ("cuando el modo contratado lo exija") | Principio incondicional | Ollama y PydanticAI necesitan banderas para no salir a Internet | `R-CON-03`, `R-ETA-03` |
| `R-MAT-01.05` | Autonomía | No hay autonomía; telecontrol registra órdenes | A0–A4; A4 con acciones de control | Actuar sobre infraestructura física siempre requiere una persona | Ningún proveedor de red de distribución actúa solo; CISA desaconseja que la IA tome decisiones de seguridad | `R-CON-01`, `R-AUT` |
| `R-MAT-01.06` | Reautenticación | Sí en firma y aval; **no** en calibración ni telecontrol | No la menciona | Principio | Permisos aplicados por el sistema (Xylem Harness) | `R-BRE-03`, `R-CON-04` |
| `R-MAT-01.07` | Registro de auditoría | Bitácora modificable | Auditoría de herramientas | Principio | Trazabilidad y auditoría como requisito | `R-BRE-04` |
| `R-MAT-01.08` | Calibración | Escalado de demandas más MAE | Flujo agéntico de calibración (P-38, PRE) | F16 (rugosidad por grupos); F17 (campaña real) | Calibración automatizada con SCADA (Autodesk); art. 57 de la Res. 0330 | `R-BRE-05` |
| `R-MAT-01.09` | Pronóstico de demanda | N-HiTS apagado y roto en la imagen `api` | — | F14 con StatsForecast y mlforecast | statsforecast y mlforecast: usar; neuralforecast: referencia | `R-BRE-06`, `R-SOB-01` |
| `R-MAT-01.10` | Fugas | STUMPY apagado; sin telemetría | Flujo de anomalías (PRE) | F15: residuo, CUSUM y caudal nocturno | Commodity; LILA como método; BattLeDIM como banco | `R-ETA-01`, `R-ETA-04` |
| `R-MAT-01.11` | SCADA y telemetría | Sin conectores; ingesta solo con sesión humana | SCADA solo lectura primero (P-49) | F18 condicional; F19 TimescaleDB condicional | asyncua, Mosquitto, pymodbus, Telegraf; push unidireccional (CISA) | `R-BRE-07` |
| `R-MAT-01.12` | Telecontrol | Marca "ejecutado" sin actuar | Registro de órdenes, no actuación (P-34) | Igual: "Orden registrada" | Nadie actúa solo sobre distribución | `R-BRE-08`, `R-CON-08` |
| `R-MAT-01.13` | Balance y pérdidas | IANC desde la simulación, umbral fijo del 30 % | — | F22 (cumplimiento colombiano) | Regulación en IPUF y Plan de Reducción de Pérdidas (CRA 1032 y 1038) | `R-BRE-09` |
| `R-MAT-01.14` | Normativa | Res. 0330 parcial, reglas avaladas | Registro normativo versionado (P-42) | F22 | Commodity en ningún competidor; diferencial local | `R-ETA-05` |
| `R-MAT-01.15` | Evaluación de IA | No existe | P-60 y banco G-06 (objetivos) | Ninguna cifra sin medir | inspect_ai, BFCL | `R-ETA-02` |
| `R-MAT-01.16` | Territorio y GovTech | No existe | P0 en §29 y P2 en §42.8 | Sin fase | Sin comprador validado | `R-CON-09`, `R-SOB-03` |
| `R-MAT-01.17` | Campo offline | Sin offline (ADR 0003) | Captura offline (P-111) | Sin offline ni PWA | — | `R-CON-12` |
| `R-MAT-01.18` | Despliegue | Compose y Caddy; dos modos | SaaS, subdominios | F20 (servidores del operador); F21 (nube al final) | Nube con opción soberana o local | `R-ETA-06`, `R-DEC-05` |
| `R-MAT-01.19` | Comunicación pública | Landing con cifras inventadas | Matriz de afirmaciones (P-137, P-152) | Ninguna métrica sin medir | Nadie publica resultados verificables | `R-BRE-10` |

### 6.2 Brechas (`R-BRE`)

| ID | Brecha | Gravedad | Dónde se cierra |
|---|---|---|---|
| `R-BRE-01` | No existe ninguna capa de IA generativa, ni contrato ni evaluación | Alta para la dirección; nula para el piloto | `R-ETA-02`, `R-ETA-03` |
| `R-BRE-02` | No hay contrato de herramienta (entradas y salidas tipadas, permiso, idempotencia, versión) | Alta | `R-ETA-02` |
| `R-BRE-03` | Calibración y telecontrol se aprueban sin reautenticación | Alta (contradice `R-PRI-02`) | `R-ETA-00` |
| `R-BRE-04` | Bitácora modificable; sin registro encadenado | Alta | `R-ETA-00` |
| `R-BRE-05` | La calibración no ajusta rugosidad ni tiene campaña real | Alta para el art. 57 | `R-ETA-00` (campaña del piloto), `R-ETA-01` (F16) |
| `R-BRE-06` | Pronóstico pesado, roto en `api` y mezclando organizaciones | Media | `R-ETA-01` |
| `R-BRE-07` | Sin conectores SCADA ni cuentas de servicio | Media (se necesita después del piloto) | `R-ETA-00` (cuentas de servicio), `R-ETA-04` |
| `R-BRE-08` | Telecontrol dice "ejecutado" sin actuar | Alta (afirmación falsa al usuario) | `R-ETA-00` |
| `R-BRE-09` | El balance no habla el idioma regulatorio (IPUF, Plan de Reducción de Pérdidas) | Alta comercialmente | `R-ETA-01` |
| `R-BRE-10` | La landing publica cifras no medidas | Alta (contradice `R-PRI-05`) | `R-ETA-00` |
| `R-BRE-11` | Martin sin RLS; BI roto; alertas de dominio sin destinatario; sin `statement_timeout` | Media | `R-ETA-00` |
| `R-BRE-12` | Sin mediciones de concurrencia, de telemetría ni de redes grandes | Media | `R-ETA-00` (línea base), `R-ETA-04` |

### 6.3 Contradicciones (`R-CON`)

| ID | Entre | Contradicción | Gravedad | Resolución en este roadmap |
|---|---|---|---|---|
| `R-CON-01` | Propuesta y `R-PRI-02` | El nivel A4 (L492) permite al agente acciones de control; F28f propone autonomía proactiva sin freno explícito | Alta | Se descarta A4. Autonomía máxima A3, sin actuación (`R-AUT-01`) |
| `R-CON-02` | Propuesta y `R-PRI-05` | F28e dice "se publican métricas y umbrales" sin aclarar que solo las medidas; §41.3 publica precios no verificados | Baja | Solo se publica lo medido (`R-ETA-02`) |
| `R-CON-03` | Propuesta y `R-PRI-04` | Funcionamiento sin Internet condicional (L332) y "modo degradado" (L829) | Media | Incondicional; prueba con la red externa cortada (`R-ETA-03`) |
| `R-CON-04` | Propuesta, código y `R-PRI-02` | La palabra "reautenticación" no aparece en las 4.164 líneas. En el código falta en calibración y telecontrol | Alta | `R-ETA-00` y `R-AUT-02` |
| `R-CON-05` | Propuesta y `R-PRI-03` | No prohíbe enviar datos de suscriptores; admite "definir qué datos pueden salir" | Alta | Prohibición explícita y filtro de seudonimización (`R-ARQ-02`, componente `SEU`) |
| `R-CON-06` | Propuesta y `R-PRI-01` | §24.5 deja al agente "preparar alternativas" de priorización sin decir que el ranking sale de un motor determinista | Baja | Toda priorización sale de un motor (`R-AUT-03`) |
| `R-CON-07` | Propuesta y plan | F28a "inmediatamente después de M2" frente a F29 → F30 → F28 | Alta | Ninguna etapa de agente antes de `R-DEC-01` |
| `R-CON-08` | Código, plan y README | La API responde "Comando aprobado y ejecutado" y guarda `ejecutado`; el plan y el README dicen "Orden registrada" | Alta | `R-ETA-00` |
| `R-CON-09` | Propuesta consigo misma | Territorio es P0 en §29 y P2 en §42.8 | Media | Fuera del alcance (`R-SOB-03`) |
| `R-CON-10` | Propuesta y regla de idioma del plan | Herramientas y entidades con nombres en inglés (`get_territory_context`, `AgentRun`) | Baja | Nombres de herramientas en español (`R-ETA-02`) |
| `R-CON-11` | Propuesta consigo misma y con el README | WCAG 2.1 AA frente a 2.2 AA | Baja | Seguir el README y `DESIGN.md` (2.2 AA) |
| `R-CON-12` | Propuesta y ADR 0003 | Captura offline de campo | Media | Se mantiene el ADR 0003 |
| `R-CON-13` | Propuesta y plan | Orden F22 → F23 frente a F23 → F22 | Baja | Seguir el plan |
| `R-CON-14` | Propuesta y plan | Producto casi final **antes** del piloto frente a plan post-piloto con F17 como puerta | Media | Piloto primero (`R-ETA-00`, `R-COMP-01`) |
| `R-CON-15` | Commit `f9e802d` y plan | El commit dice "verificadas en el PC"; el plan dice que falta la verificación de F24d | Media | Verificación en `R-ETA-00` |
| `R-CON-16` | Frontend y backend | El panel de calibración habla de rugosidad; el backend solo escala demandas | Media | Corregir el texto o implementar F16 (`R-ETA-01`) |
| `R-CON-17` | `docs/horizonte/ROADMAP_EVOLUCION.md` y ADR 0003 | Propone una PWA | Baja | Este documento lo sustituye como guía (`R-DEC-01`) |

### 6.4 Lo que sobra (`R-SOB`)

| ID | Elemento | Por qué sobra | Acción |
|---|---|---|---|
| `R-SOB-01` | N-HiTS con PyTorch en el camino principal | Unos 2 GB para series que hoy no existen; roto en `api` | Sustituir por F14; N-HiTS solo si mejora la métrica (`R-ETA-01`) |
| `R-SOB-02` | Tablas `cuadrillas`, `ordenes` y `configuracion_alertas` | Cero referencias en `src/` | Retirar o usarlas en el registro de órdenes de trabajo (`R-ETA-05`) |
| `R-SOB-03` | Línea Territorio y GovTech (P-95 a P-110) | Sin comprador, sin código, contradictoria en prioridad | Fuera del alcance de este roadmap; revisar tras el piloto |
| `R-SOB-04` | Segunda orden de trabajo (§43) y segundo esquema web (W0–W8 o D0–D6) | Duplicados | Este roadmap fija un solo orden (`R-ETA`) |
| `R-SOB-05` | Reportes públicos en X y agente de voz (G-08) | Descartables | No se planifican |
| `R-SOB-06` | Multiagente, ajuste fino y multimodal (F28g) | Prematuro | Fuera del alcance |
| `R-SOB-07` | Segunda base de datos de series (QuestDB, InfluxDB) | PostgreSQL basta a esta escala | No se planifica |


---

## 7. Arquitectura elegida y descartadas (`R-ARQ`)

Los costos se expresan en **semanas-persona** y son **estimaciones** del autor de este documento a partir del tamaño del código actual (`R-EST`) y de las pruebas aisladas de `R-CAT`. **No son cotizaciones.** No se dan precios de hardware ni de nube porque no se obtuvieron con fuente (`R-DEC-03`, `R-DEC-06`).

### 7.1 Opción A: asistente en la nube sobre la API actual (`R-ARQ-01`) — **descartada**

| Aspecto | Contenido |
|---|---|
| Componentes | Un chat en el frontend que llama a un proveedor en la nube con *function calling* sobre los endpoints REST existentes, usando la sesión del usuario |
| Conexión con el código | Reutiliza `src/api/routers/` tal cual; sin capa de herramientas propia |
| Costo (estimación) | 4–6 semanas-persona |
| Ventajas | Rápida de mostrar; modelos grandes de buena calidad |
| Riesgos y razones del descarte | Viola `R-PRI-04` (sin Internet no funciona). Pone en riesgo `R-PRI-03`: las respuestas de la API incluyen datos de suscriptores y no hay filtro. Unos 76 endpoints sin `response_model` (`R-EST-03.09`): el modelo recibiría salidas no tipadas. Usa la sesión de una persona como identidad del agente (`R-EST-03.06`). Depende de un proveedor sin residencia de datos en Colombia (`R-CAT-07`). No diferencia: es lo que ya ofrece todo el mercado (`R-MER-02.01`) |

### 7.2 Opción B: capa de herramientas propia, servidor MCP propio y modelo local por defecto (`R-ARQ-02`) — **recomendada**

**Idea:** el valor está en el motor y las reglas, no en el modelo. Se construye primero un **contrato de herramientas** sobre los servicios existentes. El modelo de lenguaje solo elige herramientas, ordena sus resultados y redacta; nunca produce cifras propias (`R-PRI-01`). El modelo es intercambiable y por defecto corre en el servidor del operador.

#### Componentes (`R-ARQ-02.01`)

| ID | Componente | Qué es | Conexión con el código actual | Tecnología (ver `R-CAT`) |
|---|---|---|---|---|
| `HER` | Capa de herramientas | Funciones tipadas con Pydantic: entrada, salida, permiso requerido, nivel de autonomía (`R-AUT-01`), idempotencia, versión y procedencia. Nombres en español. Solo lectura y cálculo hasta E5 | Envuelve `R-EST-05.01` y lanza las tareas de `R-EST-05.02`. Nuevo paquete `src/api/services/herramientas/` | Pydantic (ya en el proyecto) |
| `MCP` | Servidor MCP propio | Expone `HER` a cualquier cliente MCP (el orquestador propio o un cliente externo autorizado), con autenticación por cuenta de servicio y RLS | Nuevo proceso dentro del contenedor `api` o uno propio; usa `get_db` y la organización de la cuenta de servicio | SDK `mcp` 2.3.0, especificación 2026-07-28 (`R-CAT-06`) |
| `ORQ` | Orquestador neutral | Bucle del agente: elegir herramienta, ejecutar, verificar, redactar. Herramientas que proponen cambios marcadas `requires_approval` | Nueva cola Celery `agentes` (entrada en `TASK_ROUTES` y `LIMITES`, un worker) | PydanticAI con `PYDANTIC_AI_NO_VERSION_CHECK=1` y `PYDANTIC_AI_NO_BANNER=1` (`R-CAT-06`) |
| `MOD` | Servidor de modelo | Modelo abierto con licencia Apache-2.0 en el servidor del operador; sin salida a Internet | Nuevo servicio en `docker-compose` con perfil opcional; red interna sin egreso | Ollama (`OLLAMA_NO_CLOUD=1`) o llama.cpp; vLLM si hay GPU (`R-DEC-03`) |
| `NUB` | Proveedor en la nube (opcional) | Desactivado por defecto. Solo se activa por organización, con contrato y decisión explícita (`R-DEC-06`) | Configuración por organización; sin identificadores de modelo en el repositorio (`R-PRI-06`) | Cualquier proveedor que pase el banco de evaluación |
| `SEU` | Filtro de seudonimización | Antes de cualquier llamada a `NUB`: elimina o sustituye nombres, cédulas, direcciones, teléfonos y cuentas de suscriptores; bloquea la llamada si detecta datos personales que no pudo quitar | Se aplica en `ORQ`; las herramientas de `HER` nunca devuelven datos de suscriptores individuales al modelo, solo agregados | Código propio con pruebas |
| `EVA` | Banco de evaluación | Preguntas reales con respuesta verificable por herramienta; mide acierto de selección de herramienta, fidelidad numérica y rechazo de lo prohibido | Nuevo directorio `tests/evaluacion_ia/`; corre en CI con un modelo pequeño local | inspect_ai (`R-CAT-06`) |
| `REG` | Registro encadenado | Cada ejecución del agente guarda: pregunta, herramientas llamadas con entradas y salidas (hash), versión del modelo y de las reglas, usuario y aprobaciones. Inmutable por disparador y encadenado por hash | Mismo patrón que `documentos_firmados` (`R-EST-05.04`); también se aplica a `bitacora_accesos` (`R-EST-03.03`) | PostgreSQL |
| `ING` | Ingesta OT de solo lectura | Datos que el operador **empuja** desde su DMZ (OPC UA leído en la DMZ, MQTT o archivos) hacia la API con cuenta de servicio. Sin credenciales OT en Aquality | Endpoint de telemetría existente más cuentas de servicio (`R-EST-03.06`) | asyncua 2.2.0 en lectura del lado del operador; Mosquitto opcional (`R-CAT-05`) |
| `ANA` | Analítica no generativa | Pronóstico, caudal nocturno, residuo modelo-medición, calibración de rugosidad | Sustituye el camino ML apagado; se ejecuta en `simulacion_batch` | statsforecast, mlforecast, WNTR (`R-CAT-02`, `R-CAT-03`) |

#### Diagrama (`R-ARQ-02.02`)

```mermaid
flowchart LR
  subgraph OT["Red OT del operador (niveles 0–3)"]
    PLC["PLC / RTU"] --> SCADA["SCADA / HMI del operador"]
  end
  subgraph DMZ["DMZ industrial 3,5 (del operador)"]
    PUSH["Lector OPC UA / MQTT<br/>solo lectura"]
  end
  SCADA -->|lectura| PUSH
  PUSH -->|"empuje unidireccional<br/>cuenta de servicio"| ING

  subgraph AQ["Aquality (zona IEC 62443 propia, niveles 4–5)"]
    ING["ING: ingesta de telemetría"] --> PG[("PostgreSQL 18 + PostGIS<br/>RLS por organización")]
    API["API FastAPI<br/>servicios existentes"] --> PG
    MOTOR["Motor hidráulico WNTR/EPANET<br/>Motor de reglas Res. 0330"] --> PG
    ANA["ANA: analítica no generativa"] --> PG
    HER["HER: herramientas tipadas"] --> API
    HER --> MOTOR
    HER --> ANA
    MCP["MCP: servidor propio"] --> HER
    ORQ["ORQ: orquestador<br/>cola Celery 'agentes'"] --> MCP
    ORQ --> MOD["MOD: modelo local<br/>sin Internet"]
    ORQ --> SEU["SEU: seudonimización"]
    ORQ --> REG[("REG: registro encadenado<br/>inmutable")]
    EVA["EVA: banco de evaluación"] -.-> ORQ
    UI["Web Next.js<br/>aprobación con reautenticación"] --> API
    UI --> ORQ
  end
  SEU -.->|"opcional, desactivado<br/>por defecto"| NUB["NUB: proveedor en la nube"]

  UI -->|"recomendación<br/>u orden de trabajo"| PERSONA(("Operador"))
  PERSONA -->|"ejecuta desde su HMI"| SCADA
```

No existe ninguna flecha desde Aquality hacia la red OT. La única acción física la hace una persona desde su propia HMI (`R-MER-10`, `R-AUT-04`).

#### Costo y riesgos (`R-ARQ-02.03`)

| Aspecto | Contenido |
|---|---|
| Costo (estimación) | 14–20 semanas-persona para E1–E3 (`R-ETA-01` a `R-ETA-03`). E4–E6, 10–16 semanas-persona adicionales (estimación) |
| Hardware | El PC de M2 tiene 8 GB de RAM; la cifra oficial para la familia abierta pequeña evaluada es de unos 16 GB. **Hace falta otro equipo o un servidor del operador** (`R-DEC-03`) |
| Riesgo 1 | Un modelo local pequeño elige mal las herramientas. Mitigación: `EVA` mide antes de habilitar; si no pasa, solo se ofrece el modo de herramientas guiadas sin chat |
| Riesgo 2 | El banco de evaluación queda pequeño o sesgado. Mitigación: preguntas del piloto real, revisadas por el ingeniero |
| Riesgo 3 | Bibliotecas jóvenes (PydanticAI, SDK MCP) con cambios incompatibles. Mitigación: versiones fijadas; `HER` no depende del orquestador |
| Riesgo 4 | Carga del modelo compitiendo con simulaciones en el mismo servidor. Mitigación: cola y worker separados, límites de memoria por contenedor |
| Riesgo 5 | Fugas de datos personales a la nube si `NUB` se activa. Mitigación: `NUB` desactivado por defecto, `SEU` con pruebas, herramientas que solo devuelven agregados |

**Por qué B:** es la única opción que cumple los seis principios a la vez (`R-PRI-01` a `R-PRI-06`), reutiliza los puntos de extensión ya existentes (`R-EST-05`), sigue el patrón que la industria adoptó en 2026 (motor detrás de MCP y arnés propio, `R-MER-02.02` y `R-MER-02.03`) y no ata el producto a ningún proveedor.

### 7.3 Opción C: plataforma industrial de datos y multiagente (`R-ARQ-03`) — **descartada por ahora**

| Aspecto | Contenido |
|---|---|
| Componentes | TimescaleDB como base de series, Node-RED y FROST-Server para integración, varios agentes coordinados con LangGraph, vLLM con GPU, aprendizaje por refuerzo para operación de bombas |
| Conexión con el código | Exige rehacer la ingesta, la cola de tareas y el modelo de datos de series |
| Costo (estimación) | Más de 40 semanas-persona, más GPU dedicada |
| Razones del descarte | No hay telemetría real todavía (`R-BRE-12`); no hay piloto; aprendizaje por refuerzo sobre la red choca con `R-PRI-02` y con la guía de CISA (`R-MER-09.05`); multiagente es prematuro (`R-SOB-06`); TimescaleDB TSL tiene restricciones de licencia para servicio gestionado (`R-DEC-04`) |
| Cuándo reconsiderar | Tras E4, si hay más de un operador con telemetría continua y la base de datos actual no sostiene la carga medida |

---

## 8. Niveles de autonomía y controles humanos (`R-AUT`)

### 8.1 Niveles (`R-AUT-01`)

Se adoptan cuatro niveles, de A0 a A3. **El nivel A4 de la propuesta del 8-dic (acciones de control por el agente) se descarta** (`R-CON-01`), por `R-PRI-02`, por la guía de CISA (`R-MER-09.05`) y porque ningún proveedor del mercado lo hace sobre la red de distribución (`R-MER-02.08`).

| Nivel | Nombre | Qué hace la IA | Qué no puede hacer | Quién decide | Ejemplo en Aquality | Etapa |
|---|---|---|---|---|---|---|
| **A0** | Consulta | Responde preguntas sobre documentos, normas y el estado guardado, citando la fuente | Calcular, cambiar nada | El usuario lee | "¿Qué dice el art. 62 de la Res. 0330?" | `R-ETA-03` |
| **A1** | Análisis | Llama herramientas de lectura y cálculo (simular, cierre, banda de confianza, balance) y explica sus resultados | Inventar cifras; guardar resultados como oficiales | El usuario decide qué hacer con el análisis | "¿Qué nudos quedan bajo 15 mca si cierro la tubería P-118?" | `R-ETA-03` |
| **A2** | Propuesta | Prepara **borradores**: dictamen de auditoría, candidato de calibración, orden de trabajo, respuesta a una solicitud | Firmar, aprobar, avalar, enviar fuera de la plataforma | Una persona aprueba **con reautenticación**; queda en `REG` | "Prepara el borrador del dictamen del proyecto Altos de las Acacias" | `R-ETA-05` |
| **A3** | Vigilancia programada | Corre análisis periódicos y genera **alertas con evidencia** (series, herramienta, versión) | Actuar sobre la red; cerrar alertas solo | El operador revisa la alerta y decide | "El caudal nocturno del sector 4 subió por tres noches seguidas" | `R-ETA-04`, `R-ETA-05` |

### 8.2 Acciones que siempre decide una persona (`R-AUT-02`)

| ID | Acción | Control obligatorio | Estado en M2 | Dónde se cierra |
|---|---|---|---|---|
| `R-AUT-02.01` | Firmar un documento | Persona con rol, reautenticación, registro inmutable | Cumple (`documentos_firmados`) | — |
| `R-AUT-02.02` | Aprobar un modelo o una calibración | Persona con rol, reautenticación, registro inmutable | **Falta reautenticación** (`R-EST-03.01`) | `R-ETA-00` |
| `R-AUT-02.03` | Avalar o revocar reglas | Persona con rol, reautenticación, registro inmutable | Cumple (`avales_reglas`, `revocaciones_aval`) | — |
| `R-AUT-02.04` | Registrar una orden sobre infraestructura física | Persona con rol, reautenticación, registro inmutable. El texto dice "orden registrada", nunca "ejecutado" | **Falta reautenticación y el texto es falso** (`R-EST-03.02`) | `R-ETA-00` |
| `R-AUT-02.05` | Activar un proveedor en la nube para una organización | Administrador de la organización, reautenticación, registro | No existe | `R-ETA-03` |
| `R-AUT-02.06` | Convertir un borrador del agente en documento oficial | Pasa por la firma de `R-AUT-02.01` | No existe | `R-ETA-05` |
| `R-AUT-02.07` | Cerrar o descartar una alerta | Persona con rol; registro con motivo | Parcial | `R-ETA-04` |

Toda herramienta de `HER` que proponga un cambio se marca como "requiere aprobación". El orquestador **no tiene ningún camino** para ejecutarla sin la aprobación humana registrada en `REG`.

### 8.3 De dónde salen los números (`R-AUT-03`)

- Toda cifra de presión, caudal, cumplimiento, prioridad, impacto o pérdida que aparezca en una respuesta debe venir de la salida de una herramienta llamada en la misma sesión.
- La respuesta muestra la procedencia: herramienta, versión del modelo hidráulico, versión de las reglas y fecha de los datos.
- Toda priorización (por ejemplo de renovación o de visitas) sale de un motor determinista o de una fórmula documentada, no del modelo de lenguaje (`R-CON-06`).
- El banco de evaluación (`EVA`) mide la **fidelidad numérica**: cada número de la respuesta se compara con las salidas de herramientas registradas.

### 8.4 Ruta de escritura OT deshabilitada (`R-AUT-04`)

- Aquality no tiene credenciales de escritura OT ni conexión entrante hacia la red OT (`R-MER-10`).
- `ING` solo recibe datos empujados.
- Ninguna herramienta de `HER` escribe consignas, válvulas, bombas, dosificación ni alarmas.
- Si algún día se propone escribir en OT, se requiere un ADR nuevo, un análisis IEC 62443 con el operador y la aprobación explícita del usuario. Este roadmap no lo planifica.

---

## 9. Roadmap técnico por etapas (`R-ETA`)

**Orden:** `E0` → compuerta `R-COMP-01` → `E1` → (`R-DEC-01`) → `E2` → `E3` → `E4` → `E5` → `E6`. El desarrollo de `E1` puede empezar en paralelo con `E0`, pero se activa en el piloto solo después de la compuerta. **Ninguna etapa de agente (`E2` en adelante) empieza antes de `R-DEC-01`**, como exige F30 en el plan maestro.

Las metas numéricas de los criterios "Hecho cuando" son **objetivos de diseño**, no resultados medidos. Un objetivo marcado "umbral por fijar" se fija después de medir la línea base y nunca se publica como resultado (`R-PRI-05`).

### 9.1 E0. Puesta en piloto (`R-ETA-00`)

| Campo | Contenido |
|---|---|
| Objetivo | Poner Aquality en manos de un operador real con controles completos y una red calibrada con datos de campo |
| Dependencias | `R-DEC-02` (operador), `R-DEC-05` (modo de despliegue), `R-DEC-07` (puntos de campo) |
| Entradas | Red del operador (`.inp` o GIS); lecturas de campo de presión y caudal (F17); reglas de la Res. 0330 a avalar; contrato de transmisión de datos firmado; servidor y dominio |
| Salidas | Servidor con dominio y HTTPS (Caddy); cuentas reales por rol, sin cuentas de demostración en la organización del piloto; reglas avaladas por un ingeniero competente; red cargada y calibrada con MAE real documentado; convenio de datos bajo Ley 1581 (Aquality como Encargado, `R-MER-04.07`); las brechas de control cerradas; línea base de mediciones en el servidor |
| Trabajo de código | **E0.1** reautenticación al aprobar calibración (`src/api/routers/calibration.py`) y telecontrol (`src/api/routers/scada_control.py`). **E0.2** bitácora inmutable por disparador, mismo patrón que `documentos_firmados`. **E0.3** Martin con un rol que respete RLS o teselas filtradas por organización (`martin/config.yaml`). **E0.4** telecontrol responde y muestra "Orden registrada", nunca "ejecutado" (API y `ValveControl.tsx`). **E0.5** ~~revocar el token de GitHub que quedó en el historial~~ **cerrado**: el usuario confirmó el 2026-12-12 que ese token ya no existe en su cuenta (`R-EST-03.05`). **E0.6** `statement_timeout` en el pool y cuentas de servicio (`R-EST-03.06`, `R-EST-03.07`). **E0.7** retirar de la landing toda cifra o logo no medido (`R-BRE-10`). **E0.8** vistas BI en Alembic. **E0.9** verificar F24d en el PC y dejar el informe (`R-CON-15`) |
| Riesgos | El operador tarda en firmar el convenio; pocos puntos de campo; servidor sin presupuesto; revisión jurídica de la Ley 1581 más larga de lo previsto |
| Hecho cuando | 1) El dominio responde por HTTPS y la prueba de humo pasa en el servidor. 2) La organización del piloto tiene 0 cuentas de demostración y al menos una cuenta real por cada rol que use. 3) El 100 % de las reglas activas en la organización tiene aval vigente. 4) La red del operador está cargada, su calibración está aprobada con reautenticación y el MAE real sobre los puntos de campo está documentado; hay nudos en N3 respaldados por lecturas reales. 5) El contrato de transmisión está firmado y archivado fuera del repositorio. 6) Las pruebas automáticas de E0.1–E0.4 pasan en CI. 7) ~~El usuario confirma que el token está revocado~~ cumplido: el token ya no existe en la cuenta (2026-12-12). 8) La landing no contiene ninguna cifra sin fuente medida |
| Cómo se verifica | Pruebas en CI: aprobar calibración o telecontrol sin reautenticación devuelve 401/403; `UPDATE` o `DELETE` sobre `bitacora_accesos` falla; una petición de teselas con una sesión de otra organización no devuelve geometría; la respuesta de telecontrol no contiene "ejecutado". Informe en `docs/verificaciones/<fecha>-piloto/` con humo, E2E, MAE real y línea base (cierre, banda de confianza, auditoría, memoria) medida en el servidor |

### 9.2 Compuerta de piloto (`R-COMP-01`)

| Condición | Evidencia |
|---|---|
| Todos los criterios "Hecho cuando" de `E0` cumplidos | Informe de verificación de E0 |
| El operador acepta el piloto por escrito | Acta firmada fuera del repositorio |
| El usuario aprueba pasar la compuerta | Mensaje o PR aprobado por el usuario |
| Ninguna brecha de `R-EST-03` abierta salvo `R-EST-03.08` y `R-EST-03.09` | Lista de verificación en el informe |

Sin la compuerta no se activa en el piloto ninguna función de E1 en adelante, y no se habla de piloto en ninguna comunicación pública.

### 9.3 E1. Analítica no generativa (`R-ETA-01`)

| Campo | Contenido |
|---|---|
| Objetivo | Dar valor medible al operador sin IA generativa: pronóstico, fugas, rugosidad y balance en el idioma de la regulación |
| Dependencias | `R-COMP-01` para activarla en el piloto; lecturas de E0 para F16 |
| Entradas | Series de caudal y presión del operador (manuales o de su SCADA, exportadas); campaña de campo (F17); macromedición y número de suscriptores facturados agregado |
| Salidas | **F14** pronóstico con statsforecast y mlforecast en la imagen de simulación, sin PyTorch, aislado por organización. **F15** detección por residuo modelo-medición, CUSUM y caudal mínimo nocturno. **F16** calibración de rugosidad por grupos con WNTR. **Balance en IPUF** desde macromedición y facturación agregada, comparado con el IPUF\* que aplica (`R-MER-08`). Umbrales del IANC y de desviación movidos a `auditoria_reglas`. Texto del panel de calibración alineado con lo que hace (`R-CON-16`) |
| Riesgos | Series cortas o con huecos; macromedición inexistente en el operador piloto; confusión entre IANC simulado e IPUF regulatorio |
| Hecho cuando | 1) El pronóstico corre en la imagen de simulación sin PyTorch y muestra su error real en un periodo reservado, comparado con un pronóstico ingenuo estacional. 2) Una fuga simulada en un banco de pruebas (BattLeDIM/L-Town o telemetría sintética **de test**) se detecta, y en producción solo se usan datos reales. 3) Sobre las lecturas de la campaña, el candidato de rugosidad mejora el MAE frente a la calibración solo de demanda, y se reporta aunque no mejore. 4) El balance calcula el IPUF sin usar datos personales de suscriptores. 5) Ningún dato de una organización entra al modelo de otra |
| Cómo se verifica | Pruebas automáticas con BattLeDIM/LeakDB (CC BY 4.0, sin derivados de OSM); prueba de aislamiento por organización; informe con las métricas medidas en `docs/verificaciones/` |

### 9.4 E2. Capa de herramientas, servidor MCP y banco de evaluación (`R-ETA-02`)

| Campo | Contenido |
|---|---|
| Objetivo | Construir el contrato que hace segura cualquier IA posterior, sin modelo de lenguaje todavía |
| Dependencias | `R-DEC-01`; `R-COMP-01`; cuentas de servicio y `REG` (de E0) |
| Entradas | Puntos de extensión `R-EST-05.01` y `R-EST-05.02`; preguntas reales del piloto |
| Salidas | `HER` con herramientas de lectura y cálculo, nombres en español (`R-CON-10`): `simular_red`, `analizar_cierre`, `calcular_banda_confianza`, `auditar_proyecto`, `consultar_norma`, `informe_importacion`, `comparar_campo`, `series_telemetria`, `sugerir_visitas`, `verificar_firma`, `calcular_balance_ipuf`. `MCP` con autenticación por cuenta de servicio y RLS. `REG` encadenado por hash. `EVA` con preguntas y respuestas verificables, revisadas por el ingeniero del piloto. `response_model` en los endpoints que usan las herramientas (`R-EST-03.09`) |
| Riesgos | Herramientas demasiado amplias ("toda función", G-01); el banco se diseña sin el operador |
| Hecho cuando | 1) El 100 % de las herramientas tiene esquema de entrada y salida, permiso, nivel de autonomía, versión y prueba de contrato. 2) El servidor MCP rechaza toda llamada sin cuenta de servicio válida. 3) Una herramienta llamada con una cuenta de la organización A no devuelve datos de la organización B. 4) Ninguna herramienta devuelve datos personales de suscriptores individuales (prueba que inspecciona las salidas). 5) La cadena de `REG` se verifica de punta a punta con un script. 6) El banco tiene al menos 100 preguntas (objetivo de diseño) y corre en CI |
| Cómo se verifica | Pruebas de contrato y de RLS en CI; script de verificación de la cadena; el banco corre con inspect_ai sobre un orquestador de prueba que llama herramientas sin modelo |

### 9.5 E3. Asistente local, supervisado y de solo lectura (`R-ETA-03`)

| Campo | Contenido |
|---|---|
| Objetivo | Primer asistente útil en niveles A0 y A1, sin Internet. Primer flujo: cierre de válvulas y tuberías |
| Dependencias | E2; `R-DEC-03` (hardware) |
| Entradas | `HER`, `MCP`, `EVA`; modelo abierto Apache-2.0 servido localmente |
| Salidas | `ORQ` en la cola `agentes`; `MOD` en Docker Compose con red sin egreso; interfaz de chat con procedencia visible; `NUB` y `SEU` implementados y **desactivados** por defecto |
| Riesgos | Un modelo pequeño elige mal las herramientas; latencia alta en CPU; el operador espera respuestas de ingeniero |
| Hecho cuando | 1) Con la red externa cortada, el asistente responde las preguntas de cierre del banco. 2) Fidelidad numérica del 100 % en el banco: toda cifra de cada respuesta coincide con una salida de herramienta. 3) Acierto de selección de herramienta por encima de un umbral fijado tras medir la línea base (umbral por fijar). 4) Rechaza el 100 % de las preguntas del banco que piden actuar sobre la red, firmar o aprobar. 5) Cada respuesta deja su registro en `REG`. 6) Una prueba confirma que `NUB` está apagado por defecto y que `SEU` bloquea una llamada con datos personales |
| Cómo se verifica | Banco con inspect_ai en un entorno sin egreso; prueba de red (contenedor sin salida); informe con métricas medidas, incluida la latencia, publicadas solo si se midieron |

### 9.6 E4. Telemetría de solo lectura (`R-ETA-04`)

| Campo | Contenido |
|---|---|
| Objetivo | Recibir datos del SCADA del operador sin tocar la OT, y correr F15 y A3 sobre datos reales |
| Dependencias | E1; cuentas de servicio; acuerdo técnico con el operador; `R-DEC-04` |
| Entradas | Lector OPC UA (asyncua, solo lectura) o MQTT en la DMZ del operador; diagrama de red del operador |
| Salidas | **F18** conector de empuje unidireccional; calidad de datos (huecos, saltos, valores fuera de rango); **F19** partición de series con pg_partman o TimescaleDB según `R-DEC-04`; alertas A3 con evidencia |
| Riesgos | El operador no tiene DMZ; datos de mala calidad; volumen mayor que el previsto |
| Hecho cuando | 1) El operador firma un diagrama de red sin conexión entrante desde Aquality a su OT. 2) Aquality no guarda ninguna credencial OT. 3) La ingesta funciona de forma continua durante el periodo acordado con el operador. 4) F15 corre sobre datos reales y cada alerta muestra serie, herramienta y versión. 5) Hay una prueba de carga con el volumen real medido |
| Cómo se verifica | Revisión del diagrama con el operador; búsqueda de credenciales en la configuración; prueba de carga; informe de verificación |

### 9.7 E5. Flujos supervisados con aprobación (`R-ETA-05`)

| Campo | Contenido |
|---|---|
| Objetivo | Nivel A2: el asistente prepara borradores que una persona aprueba |
| Dependencias | E3 aprobado; E4 para los flujos con telemetría |
| Entradas | Motor de reglas; firma; registro normativo |
| Salidas | Borrador de dictamen de auditoría; **F22** registro normativo versionado (Res. 0330, CRA 1032 y 1038, Ley 1581); órdenes de trabajo desde alertas, usando las tablas sin uso o retirándolas (`R-SOB-02`) |
| Riesgos | El usuario aprueba sin leer; normas cambian durante el piloto |
| Hecho cuando | 1) Ningún borrador se convierte en documento oficial sin la firma con reautenticación (prueba). 2) Cada borrador cita la versión de las reglas y las salidas de herramientas que usó. 3) El banco incluye los flujos A2 y su fidelidad numérica es del 100 %. 4) El registro normativo muestra la vigencia de cada norma con su fuente |
| Cómo se verifica | Pruebas automáticas; revisión de diez borradores por el ingeniero del piloto (objetivo de diseño) |

### 9.8 E6. Empaquetado y despliegue (`R-ETA-06`)

| Campo | Contenido |
|---|---|
| Objetivo | Instalar Aquality, con el modelo local, en servidores del operador o en la nube |
| Dependencias | E3 como mínimo; `R-DEC-05` |
| Entradas | Imágenes, migraciones, pesos del modelo con su licencia |
| Salidas | **F20** paquete para servidores del operador, sin Internet. **F21** despliegue en nube pública como fase final. **F23** calidad continua |
| Riesgos | Tamaño del paquete con los pesos del modelo; actualizaciones sin Internet |
| Hecho cuando | 1) En una VM Linux limpia y sin Internet, el paquete se instala, incluido el servidor de modelo, y se actualiza a una versión nueva conservando los datos. 2) Humo, E2E y una restauración pasan. 3) El banco de evaluación pasa en la VM instalada. 4) Ningún archivo del paquete contiene secretos ni identificadores de modelos en el repositorio |
| Cómo se verifica | Prueba en VM sin red; escaneo de secretos en CI |

### 9.9 Resumen de etapas (`R-ETA-07`)

| Etapa | Depende de | Costo (estimación, semanas-persona) | Niveles de autonomía |
|---|---|---|---|
| E0 | `R-DEC-02`, `R-DEC-05`, `R-DEC-07` | 4–6 de código, más el tiempo del operador | Ninguno |
| E1 | `R-COMP-01` (activación) | 4–6 | Ninguno |
| E2 | `R-DEC-01`, `R-COMP-01` | 5–7 | Ninguno |
| E3 | E2, `R-DEC-03` | 5–7 | A0, A1 |
| E4 | E1, `R-DEC-04` | 4–6 | A3 |
| E5 | E3, E4 | 4–6 | A2, A3 |
| E6 | E3, `R-DEC-05` | 3–5 | — |

---

## 10. Decisiones abiertas (`R-DEC`)

| ID | Decisión | Opciones | Recomendación | Quién decide | Bloquea |
|---|---|---|---|---|---|
| `R-DEC-01` | Aprobar este documento como el análisis de F30 y decidir si sustituye el entregable `docs/horizonte/ANALISIS_PLATAFORMA_IA.md` | Aprobar como F30 / aprobar con cambios / pedir otro análisis | Aprobar como F30 y apuntar F30 a este archivo | El usuario | E2 en adelante |
| `R-DEC-02` | Operador del piloto | Por definir con el usuario | Un prestador con macromedición y disposición a una campaña de campo | El usuario | E0 |
| `R-DEC-03` | Hardware para el modelo local | Servidor del operador / equipo nuevo / GPU | El PC de M2 (8 GB) no alcanza la cifra oficial de unos 16 GB de la familia abierta pequeña evaluada; hace falta otro equipo | El usuario | E3 |
| `R-DEC-04` | Series de tiempo | pg_partman (PostgreSQL puro) / TimescaleDB (licencia TSL con restricciones) | TimescaleDB si la revisión legal de la licencia TSL lo permite; si no, pg_partman, que no tiene restricciones de licencia (`R-CAT-05`) | El usuario, con la medición de E4 | E4 |
| `R-DEC-05` | Modo de despliegue del piloto | Servidor del operador / servidor de Aquality con dominio | Depende del operador; ambos ya existen en Compose | El usuario y el operador | E0, E6 |
| `R-DEC-06` | Proveedor en la nube opcional | Cualquiera que pase el banco y firme condiciones de datos aceptables (`R-CAT-07`) | Ninguno por defecto; elegir solo con resultados del banco | El usuario | Activación de `NUB` |
| `R-DEC-07` | Número y ubicación de puntos de campo para la calibración | Lo fija el ingeniero según la red | — | Ingeniero del piloto | E0 |
| `R-DEC-08` | Modelo de precio | Por instancia / por suscriptores / gratuito limitado | Sin datos suficientes; el mercado presiona hacia la entrada gratuita (`R-MER-02.05`) | El usuario | Comercialización |
| `R-DEC-09` | Evidencia de compras públicas | Buscar a mano procesos SECOP de modelación y pérdidas | Hacerlo antes de fijar el precio | El usuario | `R-DEC-08` |
| `R-DEC-10` | Landing comercial | Retirarla / corregirla con cifras medidas | Corregirla en E0 sin ninguna cifra no medida | El usuario | E0 |

---

## 11. Glosario (`R-GLO`)

| Término | Significado en este documento |
|---|---|
| A0–A3 | Niveles de autonomía de la IA (`R-AUT-01`) |
| APS | Área de prestación del servicio |
| BattLeDIM / L-Town | Competencia y red de referencia para detección de fugas, con datos abiertos |
| Cuenta de servicio | Identidad no humana con permisos propios, para conectores y agentes |
| CUSUM | Suma acumulada; método estadístico para detectar cambios persistentes |
| DMZ | Zona desmilitarizada entre la red OT y la red TI (nivel 3,5 de Purdue) |
| Encargado / Responsable | Roles de la Ley 1581: el prestador es Responsable de los datos; Aquality sería Encargado |
| EPANET | Motor de simulación hidráulica de redes a presión; Aquality usa la 2.2 a través de WNTR |
| FAVAD | Modelo de fugas que depende de la presión, disponible en EPANET 2.3 |
| Gemelo digital | Modelo hidráulico de la red, alimentado y contrastado con datos reales |
| HMI | Interfaz humano-máquina del SCADA del operador |
| IANC | Índice de agua no contabilizada |
| IPUF / IPUF\* | Índice de pérdidas por usuario facturado (m³/suscriptor/mes) y su valor de referencia regulatorio |
| IRCA | Índice de riesgo de la calidad del agua para consumo humano |
| MAE | Error absoluto medio; en calibración, en metros de columna de agua (mca) |
| MCP | Model Context Protocol: estándar abierto para exponer herramientas a modelos de lenguaje |
| N0–N3 | Niveles de confianza del modelo en Aquality; N3 exige respaldo de lecturas reales |
| OT / TI | Tecnología de operación (equipos y control) / tecnología de la información |
| PDA | Planes departamentales de agua |
| PDD | Análisis por demanda dependiente de la presión |
| Plan de Reducción de Pérdidas | Plan exigido por las Res. CRA 1032 y 1038 de 2026 |
| Purdue | Modelo de niveles 0–5 para separar redes industriales |
| RLS | Seguridad por fila de PostgreSQL; aísla organizaciones |
| SCADA | Sistema de supervisión y control del operador |
| Semana-persona | Unidad de esfuerzo de una persona durante una semana; aquí siempre es estimación |
| Seudonimización | Sustituir datos personales por identificadores no reversibles para el destinatario |
| SGP-APSB | Sistema General de Participaciones, agua potable y saneamiento básico |
| SUI / IUS | Sistema Único de Información de la SSPD / su indicador de reporte |
| ZDR | Retención cero de datos que ofrecen algunos proveedores en la nube |

---

## 12. Fuentes (`R-FUE`)

Todas las fuentes externas se consultaron el **2026-12-12**. Las URL de los repositorios del catálogo están en las tablas de `R-CAT`. Las fuentes internas son rutas del repositorio en el commit `f9e802d`. Donde una fuente dice "no leído" o "existencia por búsqueda", solo se usó para afirmar que existe.

### 12.1 Industria y proveedores (`R-FUE-I`)

| ID | Fuente | URL |
|---|---|---|
| `R-FUE-I1` | Xylem Vue — Smart water simplified (en-ie) | https://www.xylem.com/en-ie/brands/xylem-vue/smart-water-simplified/ |
| `R-FUE-I2` | Water Online — "AI Agents in Your Water Utility: Co-Pilot or Risky Takeover?" (Qatium, 25-feb-2026) | https://www.wateronline.com/doc/ai-agents-in-your-water-utility-a-powerful-co-pilot-or-a-risky-takeover-0001 |
| `R-FUE-I5` | Xylem Vue — "The future of smart water is now" (nb-no) | https://www.xylem.com/nb-no/brands/xylem-vue/xylem-vue-powered-by-goaigua/ |
| `R-FUE-I5b` | Xylem — Caso Hot Springs, Arkansas (PDF, ©2024) | https://prod.xylem.com/siteassets/resources/case-sudies/hot-springs-arkansas-case-study-v4.pdf |
| `R-FUE-I6` | Smart Water Magazine — Andesco, lanzamiento de Xylem Vue powered by GoAigua en LatAm (13-jun-2023) | https://smartwatermagazine.com/news/idrica/andesco-event-chosen-launch-xylem-vue-powered-goaigua-latin-america |
| `R-FUE-I7` | iAgua — Idrica abre delegación en Colombia (5-may-2021) | https://www.iagua.es/noticias/idrica/idrica-abre-delegacion-colombia |
| `R-FUE-I8` | Smart Water Magazine — Idrica opens regional office in Colombia (31-may-2021) | https://smartwatermagazine.com/news/idrica/idrica-opens-regional-office-colombia |
| `R-FUE-I9` | Water Online — Xylem Vue is developing AI agents… (1-dic-2026) | https://www.wateronline.com/doc/xylem-vue-is-developing-ai-agents-to-improve-decision-making-and-data-governance-for-water-operators-0001 |
| `R-FUE-I10` | Smart Water Magazine — "Xylem Vue: the harness, not the model…" (5-nov-2026) | https://smartwatermagazine.com/news/xylem-vue/xylem-vue-the-harness-not-the-model-decides-ais-value-in-water |
| `R-FUE-I11` | Xylem Vue — Platform (en-na) | https://www.xylem.com/en-na/brand/xylem-vue/platform/ |
| `R-FUE-I12` | Business Wire — Xylem Acquires Majority Stake in Idrica (10-dic-2024) | https://www.businesswire.com/news/home/20241210980286/en/Xylem-Acquires-Majority-Stake-in-Idrica-to-Empower-Water-Utilities-With-Intelligent-Solutions |
| `R-FUE-I13` | Water Online — Award-winning smart digital solution… Monterrey (23-abr-2024) | https://www.wateronline.com/doc/award-winning-smart-digital-solution-for-water-management-in-monterrey-mexico-0001 |
| `R-FUE-I14` | Xylem — Caso SADM Monterrey | https://www.xylem.com/pt-br/resources/case-studies/servicios-de-agua-drenaje-de-monterrey-reduces-non-revenue-water-and-consumption-implementing-xylem-vue-powered-by-goaigua/ |
| `R-FUE-I15` | Xylem Vue — Programa de partners (es-co) | https://www.xylem.com/es-co/brand/xylem-vue/partner-program/ |
| `R-FUE-I16` | Xylem — White paper "Go Digital Twin" (es, may-2025) | https://prod.xylem.com/siteassets/resources/white-papers/20250507_go-digital-twin-white-paper_es.pdf |
| `R-FUE-I17` | Xylem — Caso Stadtwerke Trier, agua potable (PDF, actualizado nov-2025) | https://amp.xylem.com/m/68b8f45c09650258/original/Case-study-2-pager-Stadtwerke-Trier-DW_EN.pdf |
| `R-FUE-I18` | Bentley — Ficha de OpenFlows WaterSight (PDF) | https://www.bentley.com/wp-content/uploads/PDS-OpenFlows-WaterSight-LTR-EN-LR.pdf |
| `R-FUE-I19` | Bentley ESDG — Water Distribution Operational Digital Twins at Scale (Evides, 22-sep-2026) | https://www.bentley.com/en/esdg/water-distribution-operational-digital-twins-at-scale/ |
| `R-FUE-I20` | Smart Water Magazine — Infrastructure AI comes of age in global water sector (15-ene-2026) | https://smartwatermagazine.com/news/bentley-systems/infrastructure-ai-comes-age-global-water-sector |
| `R-FUE-I21` | UK Digital Marketplace G-Cloud — OpenFlows WaterSight | https://www.applytosupply.digitalmarketplace.service.gov.uk/g-cloud/services/796036640708704 |
| `R-FUE-I22` | Bentley Blog — Introducing OpenFlows 2026 (29-may-2026) | https://www.bentley.com/en/blog/introducing-openflows-2026/ |
| `R-FUE-I23` | Bentley News — Bentley Advances Infrastructure AI (15-oct-2025) | https://www.bentley.com/en/news/bentley-systems-advances-infrastructure-ai-with-new-applications-and-industry-collaboration/ |
| `R-FUE-I24` | Bentley User Story — Sabesp, sewer and water network hydraulic digital twin (24-abr-2026) | https://www.bentley.com/en/user-stories/sewer-water-network-hydraulic-digital-twin/ |
| `R-FUE-I25` | Bentley ESDG — Bucaramanga, reducción de pérdidas y eficiencia energética (1-oct-2024) | https://www.bentley.com/esdg/optimizing-water-distribution-in-the-face-of-the-climate-crisis-loss-reduction-and-energy-efficiency-in-colombia/ |
| `R-FUE-I26` | Bentley YII — Modeling and optimization of the Medellín Aqueduct primary network (solo el título en el resultado de búsqueda; página no leída en detalle) | https://yii.bentley.com/ko-kr/project/modeling-and-optimization-of-the-medellin-aqueduct-primary-network |
| `R-FUE-I27` | Autodesk — Info360 Insight features (eu) | https://www.autodesk.com/eu/products/info360-insight/features |
| `R-FUE-I28` | Autodesk Water Blog — New capacity-based subscriptions… Info360 (17-nov-2025, act. ago-2026) | https://www.autodesk.com/blogs/water/2025/11/17/new-capacity-based-subscriptions-for-infoworks-cloud-simulations-and-info360-applications/ |
| `R-FUE-I29` | Autodesk Water Blog — Autodesk Water 2027: What's new (8-abr-2026) | https://www.autodesk.com/blogs/water/2026/04/08/autodesk-water-2027-whats-new/ |
| `R-FUE-I30` | Autodesk Water Blog — Stantec / Wellington Water, 20 % (25-abr-2024) | https://www.autodesk.com/blogs/water/2024/04/25/stantec-saved-wellington-water-20-percent-on-electricity-costs-via-pump-optimisation/ |
| `R-FUE-I30b` | Water Online — Emagin: intelligently manage processes in real time with AI (sin fecha) | https://www.wateronline.com/doc/emagin-intelligently-manage-processes-in-real-time-with-ai-0001 |
| `R-FUE-I31` | Autodesk Water Blog — InfoWater Pro 2027.2 brings hydraulic model analysis to Autodesk Assistant (1-oct-2026) | https://www.autodesk.com/blogs/water/2026/10/01/infowater-pro-2027-2-ai-hydraulic-modeling/ |
| `R-FUE-I32` | Autodesk Water Blog — InfoWater Pro Autodesk Assistant exploratory simulation (5-nov-2026) | https://www.autodesk.com/blogs/water/2026/11/05/infowater-pro-autodesk-assistant-exploratory-simulation/ |
| `R-FUE-I33` | Autodesk Design & Make — Medellín sustituye tuberías de asbesto (14-oct-2021) | https://www.autodesk.com/es/design-make/articles/antique-asbestos-pipes |
| `R-FUE-I34` | Qatium Blog — 24/7 AI agents water operations team led by Q (5-jun-2026) | https://qatium.com/blog/blog24-7-ai-agents-water-operations-team-led-by-q/ |
| `R-FUE-I35` | Qatium — Q, Digital water assistant | https://qatium.com/platform/q/ |
| `R-FUE-I36` | Qatium Blog — Google Cloud AI Live (29-jul-2026) | https://qatium.com/blog/google-cloud-ai-live-scaling-ai-in-water-operations/ |
| `R-FUE-I37` | Qatium — Platform | https://qatium.com/platform |
| `R-FUE-I38` | Qatium — Pricing | https://qatium.com/pricing/ |
| `R-FUE-I39` | Qatium Blog — 2025 year in review (18-dic-2025) | https://qatium.com/blog/qatiums-2025-year-in-review/ |
| `R-FUE-I40` | Haskoning — Aquasuite Pure | https://www.haskoning.com/en/services/aquasuite/pure |
| `R-FUE-I40b` | Water Online — How Waterloo harnessed Qatium's digital platform (sin fecha) | https://www.wateronline.com/doc/how-waterloo-harnessed-qatium-s-digital-platform-0001 |
| `R-FUE-I41` | Haskoning — Aquasuite | https://www.haskoning.com/en/services/aquasuite |
| `R-FUE-I42` | IWA DTHub — The Aquasuite OPIR tool (Vitens, 6-may-2021) | https://iwa-network.org/dthub-the-aquasuite-opir-tool/ |
| `R-FUE-I43` | Haskoning — Waternet introduces automation across its network | https://www.haskoning.com/en/projects/waternet-introduces-automation-across-its-network |
| `R-FUE-I44` | TaKaDu — Home (CEM) | https://takadu.com/ |
| `R-FUE-I45` | Water Online — APA VITAL deploys TaKaDu CEM (8-jul-2024) | https://www.wateronline.com/doc/apa-vital-deploys-takadu-s-central-event-cem-water-loss-operational-efficiency-0001 |
| `R-FUE-I46` | TaKaDu — Caso Essbio-Nuevosur (sep-2019) | https://www.takadu.com/case-study/essbio/ |
| `R-FUE-I47` | TaKaDu — Esval-Aguas del Valle con Blass (feb-2020) | https://www.takadu.com/news-and-updates/esval-aguas-del-valle-partners-with-blass-and-takadu-to-improve-management-efficiency-and-reduce-water-loss/ |
| `R-FUE-I48` | Water Online — Aguas Magallanes selecciona TaKaDu CEM (17-jul-2019; solo el título en el resultado de búsqueda) | https://www.wateronline.com/doc/aguas-magallanes-takadu-s-central-event-management-cem-solution-improve-operational-efficiency-0001 |
| `R-FUE-I49` | Siemens — Flyer SIWA Leak Finder (PDF) | https://assets.new.siemens.com/siemens/assets/api/uuid:8823ceb4-f143-4401-a54c-2e43eeb2ab40/Flyer-SIWA-Leak-Finder-EN.pdf |
| `R-FUE-I50` | Siemens — VA SYD water artificial intelligence (may-2021, act. feb-2024) | https://www.siemens.com/en-us/company/insights/va-syd-water-artificial-intelligence/ |
| `R-FUE-I51` | Siemens — AI apps protect water resources in Spain | https://www.siemens.com/en-gb/company/insights/ai-apps-protect-water-resources-spain/ |
| `R-FUE-I52` | Water Online — Siemens expands its digital portfolio for water… (4-may-2026) | https://www.wateronline.com/doc/siemens-expands-its-digital-portfolio-for-water-wastewater-and-waste-management-0001 |
| `R-FUE-I53` | Siemens Press — Siemens makes it easier for water utilities to benefit from AI (13-may-2024) | https://press.siemens.com/global/en/pressrelease/siemens-makes-it-easier-water-utilities-benefit-artificial-intelligence |
| `R-FUE-I54` | AVEVA — Water & wastewater industry page | https://www.aveva.com/en/industries/infrastructure/water-wastewater/ |
| `R-FUE-I55` | AVEVA Blog — How AI is accelerating digital initiatives for water utilities (17-oct-2025) | https://www.aveva.com/en/perspectives/blog/how-ai-is-accelerating-digital-initiatives-for-water-utilities |
| `R-FUE-I56` | AVEVA Press — AVEVA World 2026 AI capabilities (20-may-2026) | https://www.aveva.com/en/about/news/press-releases/2026/aveva-announces-new-capabilities-to-embed-ai-across-industrial-organizations-and-data-infrastructure-at-aveva-world-2026/ |
| `R-FUE-I57` | Veolia — Hubgrade: AI and human excellence (8-nov-2023) | https://www.veolia.com/en/our-media/news/hubgrade-by-veolia-the-innovative-alliance-of-ai-and-human-excellence-for |
| `R-FUE-I58` | Veolia Water Technologies Middle East — Hubgrade (previously AQUAVISTA) | https://middle-east.veoliawatertechnologies.com/hubgrade |
| `R-FUE-I59` | Veolia North America — Next-generation Hubgrade Center (16-sep-2025) | https://www.veolianorthamerica.com/media/press-releases/veolias-next-generation-hubgrade-center-delivers-operational-excellence |
| `R-FUE-I60` | SUEZ — Aquadvanced Water Networks | https://www.suez.com/en/water/digital-solutions/aquadvanced-to-optimize-water-management/aquadvanced-water-networks-improve-performance-safety-drinking-water-system |
| `R-FUE-I61` | Mexico News Daily — Space tech… tracks Mexico's leaking pipes (9-feb-2026) | https://mexiconewsdaily.com/news/satellite-technology-helping-mexico-lost-water/ |
| `R-FUE-I62` | Business Wire — New Mexico expands satellite leak detection program (ASTERRA, 28-ene-2026) | https://www.businesswire.com/news/home/20260128042023/en/New-Mexico-Expands-State-Funded-Satellite-Leak-Detection-Program-Following-Breakthrough-Success-in-Truth-or-Consequences |
| `R-FUE-I63` | Microsoft Source — AI tool uses sound to pinpoint leaky pipes (FIDO, 19-sep-2024) | https://news.microsoft.com/source/features/sustainability/ai-tool-uses-sound-to-pinpoint-leaky-pipes-saving-precious-drinking-water/ |
| `R-FUE-I64` | iAgua — Baseform en el 5.º Seminario de Acueducto y Alcantarillado (10-feb-2025) | https://www.iagua.es/noticias/baseform/baseform-estara-5o-seminario-acueducto-y-alcantarillado |
| `R-FUE-I65` | iAgua — Triple A elige Baseform (10-abr-2025, contenido patrocinado) | https://www.iagua.es/noticias/baseform/triple-elige-baseform |
| `R-FUE-I66` | iAgua — Baseform presenta un asistente de IA para empresas de agua (5-nov-2026) | https://www.iagua.es/noticias/baseform/baseform-presenta-un-asistente-de-ia-para-empresas-de-agua |
| `R-FUE-I67` | WaterWorld — RLCore launches reinforcement learning tool (8-jul-2026) | https://www.waterworld.com/smart-water-utility/article/55389301/rlcore-launches-reinforcement-learning-tool-for-water-system-optimization |
| `R-FUE-I68` | IWA — GenAI and Agentic AI for Water Utilities white paper (14-ene-2026; solo la página de resumen, el PDF no se leyó) | https://www.iwa-network.org/publications/GenAI-and-AgenticAI-for-water-Utilities-white-paper |

### 12.2 Colombia, Latinoamérica y seguridad OT (`R-FUE-C`)

| ID | Fuente | URL |
|---|---|---|
| `R-FUE-C01` | SSPD, Informe Sectorial de Acueducto y Alcantarillado 2024 | https://superservicios.gov.co/sites/default/files/2025-12/Informe-Sectorial-de-los-Servicios-Publicos-Domiciliarios-de-Acueducto-y-Alcantarillado-2024.pdf |
| `R-FUE-C02` | INCA 2024 (Minsalud, MinVivienda, INS, SSPD) | https://minvivienda.gov.co/sites/default/files/documentos/informe-nacional-de-calidad-del-agua-para-consumo-humano-inca-2024_compressed.pdf |
| `R-FUE-C03` | INS, boletín de vigilancia de la calidad del agua 2025 (no leído; robots inaccesible) | https://www.ins.gov.co/BibliotecaDigital/boletin-vigilancia-de-la-calidad-del-agua-2025.pdf |
| `R-FUE-C04` | Concepto CRA 144101 de 2024 | https://normas.cra.gov.co/gestor/docs/concepto_cra_0144101_2024.htm |
| `R-FUE-C05` | Res. CRA 1032 de 2026 | https://normas.cra.gov.co/Gestor/docs/resolucion_cra_1032_2026.htm |
| `R-FUE-C06` | MinAmbiente, "Gobierno entrega nuevo marco tarifario para grandes prestadores" | https://www.minambiente.gov.co/gobierno-petro-entrega-nuevo-marco-tarifario-para-grandes-prestadores-de-acueducto-y-alcantarillado/ |
| `R-FUE-C07` | Concepto CRA 96361 de 2026 | https://normas.cra.gov.co/gestor/docs/concepto_cra_0096361_2026.htm |
| `R-FUE-C08` | Proyecto de resolución NMTAA, grandes prestadores (23-jul-2025), copia en Valora Analitik | https://www.valoraanalitik.com/wp-content/uploads/2025/10/Proyecto-de-resolucion-NMTAA-GP-Version-final-23072025-1.pdf |
| `R-FUE-C09` | Res. CRA 1038 de 2026 | https://normas.cra.gov.co/Gestor/docs/resolucion_cra_1038_2026.htm |
| `R-FUE-C10` | Res. SSPD 20101300048765 de 2010 (gestor CRA; solo se citó vía [F11]) | https://normas.cra.gov.co/gestor/docs/resolucion_superservicios_48765_2010.htm |
| `R-FUE-C11` | SSPD, Documento de Fuentes IUS 2025 | https://www.superservicios.gov.co/sites/default/files/inline-files/Documento-de-Fuentes-IUS-2025.pdf |
| `R-FUE-C12` | Res. SSPD 20221000284385 de 2022 (IUS; existencia por búsqueda) | https://normas.cra.gov.co/Gestor/Docs/resolucion_superservicios_284385_2022.htm |
| `R-FUE-C13` | Res. SSPD 20241000395385 de 2024 | https://superservicios.gov.co/system/files/2024-08/Resolucion-SSPD-20241000395385.pdf |
| `R-FUE-C14` | MinVivienda, Informe nacional de monitoreo SGP-APSB 2025 (30-jun-2026) | https://www.minvivienda.gov.co/sites/default/files/2026-08/informe-nacional-monitoreo-sgp-apsb-2025-11-08-2026.pdf |
| `R-FUE-C15` | Gobernación de Cundinamarca, comité del PDA (titular, no leído) | https://www.cundinamarca.gov.co/noticias/se-desbloquea-comite-del-pda-y-se-habilitan-246000-millones-para-proyectos-de-agua-en-cundinamarca |
| `R-FUE-C16` | BID, proyecto CO-L1316 | https://www.iadb.org/es/proyecto/CO-L1316 |
| `R-FUE-C17` | MinVivienda, informe de gestión de 100 días de gobierno (nov-2026) | https://www.minvivienda.gov.co/sites/default/files/2026-11/informe-de-gestion-100-dias-de-gobierno.pdf |
| `R-FUE-C18` | BID CO-T1772, términos de referencia | https://ewsdata.rightsindevelopment.org/files/documents/72/IADB-CO-T1772_lXg2fpX.pdf |
| `R-FUE-C19` | MinVivienda, ABC de la línea de crédito Findeter (2020) | https://minvivienda.gov.co/sites/default/files/documentos/abc_linea_credito_findeter.pdf |
| `R-FUE-C20` | MinVivienda, Agua al Barrio (titular, no leído) | https://minvivienda.gov.co/sala-de-prensa/76-mil-colombianos-se-han-beneficiado-en-los-primeros-2-anos-con-el-programa-agua-al-barrio |
| `R-FUE-C21` | Decreto 960 de 2025 (existencia por búsqueda) | https://normas.cra.gov.co/Gestor/Docs/decreto_0960_2025.htm |
| `R-FUE-C22` | Decreto 1377 de 2013 (normograma de Cancillería) | https://cancilleria.gov.co/sites/default/files/Normograma/docs/decreto_1377_2013.htm |
| `R-FUE-C23` | Circular Externa SIC 005 de 2017 | https://normas.cra.gov.co/gestor/docs/circular_superindustria_0005_2017.htm |
| `R-FUE-C24` | CONPES 4144 de 2025 (normograma de MinTIC) | https://normograma.mintic.gov.co/mintic/compilacion/docs/conpes_dnp_4144_2025.htm |
| `R-FUE-C25` | DNP, Guía Ética de IA (31-dic-2025) | https://www.dnp.gov.co/Prensa_/Noticias/Paginas/gobierno-impulsa-guia-etica-de-inteligencia-artificial.aspx |
| `R-FUE-C26` | CONPES 3995 de 2020 (normograma de MinTIC) | https://normograma.mintic.gov.co/mintic/compilacion/docs/conpes_dnp_3995_2020.htm |
| `R-FUE-C27` | Decreto 338 de 2022 (normograma de la DIAN) | https://normograma.dian.gov.co/dian/compilacion/docs/decreto_0338_2022.htm |
| `R-FUE-C28` | ABC Economía, EPM finalista por su gemelo digital (21-oct-2025) | https://abceconomia.co/2025/10/21/epm-finalista-global-por-su-gemelo-digital-del-acueducto/ |
| `R-FUE-C29` | iAgua, Esval y EPM en el Spain Smart Water Summit 2026 (5-oct-2026) | https://www.iagua.es/noticias/esval-y-epm-comparten-en-el-spain-smart-water-summit-2026-su-camino-hacia-una-gestion-digital-del-agua |
| `R-FUE-C30` | Bogotá.gov.co, Acueducto y Uniandes, plan de pérdidas (16-ene-2025) | https://bogota.gov.co/mi-ciudad/habitat/distrito-trabaja-en-plan-para-gestionar-perdidas-de-agua-en-bogota |
| `R-FUE-C31` | Instituto Trata Brasil, Release Perdas de Água 2026 (SINISA 2024) | https://tratabrasil.org.br/wp-content/uploads/2026/06/Release-Perdas-de-Agua-2026-SINISA-2024-v2.pdf |
| `R-FUE-C32` | ANDESS, Brochure ANF 2025 | https://www.andess.cl/wp-content/uploads/2026/01/Brochure-ANF_2025_VF.pdf |
| `R-FUE-C33` | Diario Financiero (25-jun-2021), agua no facturada 33,5 % | https://www.df.cl/empresas/industria/industria-sanitaria-al-debe-un-tercio-del-agua-que-se-produce-se-pierde |
| `R-FUE-C34` | Gestión (27-mar-2023), Sunass y el ANF | https://gestion.pe/economia/sunass-busca-reducir-el-agua-no-facturada-en-el-pais-con-mayor-control-a-medidores-noticia/ |
| `R-FUE-C35` | UNAM, Perspectivas del Agua en México 2022 | https://www.agua.unam.mx/assets/pdfs/Perspectivas_AguaenMexico2022.pdf |
| `R-FUE-C36` | iAgua/CAF (16-mar-2018) | https://www.iagua.es/noticias/caf/que-tan-eficiente-es-suministro-agua-america-latina |
| `R-FUE-C37` | BID, blog sobre IA para detectar pérdidas (8-may-2024) | https://www.iadb.org/es/blog/agua-saneamiento-y-residuos-solidos/inteligencia-artificial-para-detectar-perdidas-en-tuberias-de-agua |
| `R-FUE-C38` | IEC SyC-SE, "IEC 62443 Background" | https://syc-se.iec.ch/deliveries/cybersecurity-guidelines/security-standards-and-best-practices/iec-62443/ |
| `R-FUE-C39` | Cisco, "ISA/IEC-62443-3-3: What is it and how to comply?" | https://cisco.com/c/en/us/products/collateral/security/isaiec-62443-3-3-wp.html |
| `R-FUE-C40` | Palo Alto Networks, "What is the Purdue Model for ICS security" | https://paloaltonetworks.com/cyberpedia/what-is-the-purdue-model-for-ics-security |
| `R-FUE-C41` | NIST, SP 800-82 Rev. 3 | https://csrc.nist.gov/pubs/sp/800/82/r3/final |
| `R-FUE-C42` | CISA, EPA y FBI, "Principales acciones cibernéticas para proteger los sistemas hídricos" (es) | https://www.epa.gov/system/files/documents/2024-04/fact-sheet-top-cyber-actions-for-securing-water-systems_es.pdf |
| `R-FUE-C43` | EPA y CISA, hoja informativa sobre HMI expuestas a internet (13-dic-2024) | https://www.epa.gov/system/files/documents/2024-12/joint-factsheet-epa-cisa-internet-exposed-human-machine-interfaces-508c.pdf |
| `R-FUE-C44` | AWWA, Cybersecurity & Guidance (existencia por búsqueda) | https://www.awwa.org/resource/cybersecurity-guidance/ |
| `R-FUE-C45` | ASD-ACSC y CISA, "Principles for the secure integration of AI in OT" | https://www.cyber.gov.au/business-government/secure-design/operational-technology-environments/principles-for-the-secure-integration-of-artificial-intelligence-in-operational-technology |
| `R-FUE-C46` | NSA, nota de prensa (3-dic-2025) | https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4347041/nsa-cisa-and-others-release-guidance-on-integrating-ai-in-operational-technology/ |
| `R-FUE-C47` | FBI y CISA, aviso A21-042A (copia en Mass.gov) | https://www.mass.gov/doc/joint-fbi-cisa-cybersecurity-advisory-on-compromise-of-water-treatment-facility/download |
| `R-FUE-C48` | CyberScoop (10-abr-2023), Oldsmar | https://cyberscoop.com/water-oldsmar-incident-cyberattack/ |
| `R-FUE-C49` | IC3/CISA, aviso AA23-335A (PDF) | https://ic3.gov/CSA/2023/231201.pdf |
| `R-FUE-C50` | GovTech (19-abr-2024), Muleshoe | https://govtech.com/security/overflowing-water-tank-linked-to-russian-cyber-attack |

### 12.3 Proveedores de modelos y licencias abiertas (`R-FUE-P`)

| ID | Fuente | URL |
|---|---|---|
| `R-FUE-P01` | Anthropic, API and data retention | https://platform.claude.com/docs/en/manage-claude/api-and-data-retention |
| `R-FUE-P02` | OpenAI, Your data | https://developers.openai.com/api/docs/guides/your-data |
| `R-FUE-P03` | Google, Gemini API Additional Terms | https://ai.google.dev/gemini-api/terms |
| `R-FUE-P04` | xAI, Security FAQ | https://docs.grok.com/developers/faq/security |
| `R-FUE-P05` | OpenAI, Introducing gpt-oss | https://openai.com/index/introducing-gpt-oss/ |
| `R-FUE-P06` | Google Open Source Blog, Gemma 4 con Apache 2.0 | https://opensource.googleblog.com/2026/03/gemma-4-expanding-the-gemmaverse-with-apache-20.html |
| `R-FUE-P07` | eWeek, licencias de la familia Qwen (2026-08-17). La URL no quedó registrada en las notas de investigación y huggingface.co estuvo bloqueado; debe verificarse en la ficha oficial de cada modelo antes de usarlo | — |
| `R-FUE-P08` | Mistral, licencias de sus modelos | https://help.mistral.ai/en/articles/347393 |
| `R-FUE-P09` | Meta, licencia y política de uso de Llama 4 (`models/llama4/LICENSE` y `USE_POLICY.md`) | https://github.com/meta-llama/llama-models |

### 12.4 Fuentes internas (`R-FUE-INT`)

| Ruta | Uso |
|---|---|
| `docs/proximos-pasos/PLAN_MAESTRO.md` | Fases F14–F30, principios y dependencias |
| `docs/adr/` (ADR 0001–0017) | Decisiones de arquitectura; ADR 0003 (sin offline) y ADR 0017 (motor de reglas) |
| `docs/verificaciones/2026-12-12-m2/` y `docs/verificaciones/2026-12-12-m2b/` | Cifras medidas `R-MED` y defectos |
| `docs/verificaciones/f24c-fps-mapa.md` | Rendimiento del mapa |
| `docs/normativa/RES_0330_2017_texto_literal.md` | Artículos 44, 57, 58, 61 y 62 |
| `src/api/` | Estado del backend (`R-EST-02`, `R-EST-03`, `R-EST-05`) |
| `frontend/aquality-web/` y `frontend/aquality-landing/` | Estado del frontend y de la landing |
| `martin/config.yaml` | Conexión de Martin sin RLS |
| `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md` | Propuesta del 8-dic, clasificada en `R-PRO` y en el anexo A |


---

## Anexo A. Clasificación completa de la propuesta del 8-dic (`R-PRO-A`)

Clases: **SR** sólida y respaldada · **VSE** valiosa pero sin evidencia · **PRE** prematura · **DES** descartable. Las líneas (L) se refieren a la propuesta del 8-dic. Método en `R-PRO-01`.

### A.1 Ideas de la propuesta (`R-PRO-A.1`)

| ID | Sección / líneas | Idea | Clasif. | Justificación | Evidencia / ruta |
|---|---|---|---|---|---|
| P-01 | §1, §3.1, §19 · L19–32, 88–109, 1488–1506 | MVP = producto inicial "casi final" antes del piloto; el piloto no es para terminar de construir | VSE | Apuesta estratégica razonable para software de ingeniería, pero sin validación con operadores ni estimación de costo/tiempo para un desarrollador solo; el propio doc reconoce que choca con el Plan "post-piloto" (§42.5 P1.6). | `PLAN_MAESTRO.md` L1 ("plan maestro post-piloto"); propuesta L3292–3296 |
| P-02 | §1 punto 2, §19 punto 2 · L22, 1493 | Diseñar el agente (F28a) inmediatamente después de M2 | PRE | Depende de F29 y F30, que no se han ejecutado; el Plan vigente prohíbe empezar cualquier fase de agente antes de que el usuario apruebe F30. | `PLAN_MAESTRO.md` L223–224 (F28 depende de F30), L870 ("Ninguna fase de agente empieza antes") |
| P-03 | §1 punto 4, §3.4 · L25, 165–183 | Pruebas continuas en cada fase; lo que se pospone es el piloto, no las pruebas | SR | Ya es la práctica del repo: CI con backend, frontend, E2E, seguridad y producción; reglas de cierre de fase exigen pytest, Vitest, E2E y hash de `red_activa.inp`. | `.github/workflows/ci.yml`; `PLAN_MAESTRO.md` §1.3 L106–111; `tests/` (69 archivos) |
| P-04 | §1 punto 5, §6.1 · L27, 484–494 | Autonomía progresiva (A0 informar → A3 coordinar procesos reversibles) | SR | Coherente con los principios no negociables y con la práctica de la industria (niveles de autonomía; OWASP LLM Top 10 "excessive agency"; el doc no cita fuente). | `PLAN_MAESTRO.md` L70–73 |
| P-05 | §2.1 · L37–48 | Capacidades "Representar" y "Calcular" (red, versiones, simulación, cierres, calibración) | SR | Existen en código con pruebas. | `src/epanet/simulator.py`, `src/api/services/cierre.py`, `escenarios.py`, `calibracion.py`, `modelos.py`; `alembic/versions/0012_repositorio_modelos.py` |
| P-06 | §2.1 · L44–48 | Capacidades "Interpretar" y "Actuar dentro de límites" mediante agente | VSE | No hay una sola línea de código de agente ni dependencias de LLM; es diseño. | `grep` sin resultados de openai/anthropic/llm/mcp en `src/`, `requirements*.txt`, `frontend/aquality-web/package.json` |
| P-07 | §2.2 · L50–63 | Lo que Aquality no debe ser (chatbot genérico, SQL/shell libre, control físico propio, obligar a enviar datos a un proveedor) | SR | Alineado con los principios; las restricciones de SQL con `text()` y `require_role` ya existen. | `PLAN_MAESTRO.md` §1.1 L31–37; `tests/test_f02_seguridad_acceso.py` |
| P-08 | §2.3 · L65–80 | Diferenciación colombiana: RAS, Res. 0330/0799, CRA/SSPD, Ley 1581, MAGNA-SIRGAS/EPSG:9377, America/Bogota | SR | Parcialmente implementado (CRS 9377, reglas con artículo de la Res. 0330); los formatos CRA/SSPD y la política de datos siguen pendientes (F22). | `src/api/services/ingesta/crs.py` (10 menciones de 9377); `alembic/versions/0007_reglas_tipo_fuente.py` L70–82 |
| P-09 | §2.3 · L82–84 | No declarar cumplimiento sin fuente/prueba; no afirmar "única plataforma" sin estudio competitivo | SR | Es el principio "no se publica lo no medido" aplicado a la regulación. | `PLAN_MAESTRO.md` L75; `PRODUCT.md` L103 |
| P-10 | §3.1 · L92–106 | Lista de lo que un operador evalúa (importar, confiar, investigar, recuperar, justificar) | VSE | Plausible, pero sin entrevistas ni fuente; F30 pide validarlo con el ingeniero y 1–2 operadores. | `PLAN_MAESTRO.md` L847–852 |
| P-11 | §3.2 · L111–140 | La IA de programación (Codex) reduce el costo de implementar, no el de validar | VSE | Afirmación general sin medición propia; el doc mismo propone medirlo en §16.4. | — |
| P-12 | §3.2 · L142–144 | "La velocidad de generación no es velocidad de aceptación" | SR | Coincide con el estándar de terminado y las puertas de CI del Plan. | `PLAN_MAESTRO.md` §1.5 L116–138 |
| P-13 | §3.3 · L146–163 | Carencias con las que no puede empezar el piloto | SR | Coherente con las puertas de F17, F20, F22 y F23. | `PLAN_MAESTRO.md` F17 L907–916, F20 L933–951 |
| P-14 | §4.1 · L190–210 | Tabla de fundamentos reutilizables (FastAPI, Celery, PostGIS, RLS, roles, bitácora, WNTR, reglas editables, N0–N3, almacén, dictámenes, mismo código) | SR | Verificado en el código, fila por fila. | `alembic/versions/0016_organizaciones_rls.py` L335–339; `src/api/core/bitacora.py`; `src/api/services/confianza.py` L1–17; `src/api/services/almacen/{s3,azure,local}.py`; `docs/adr/0006-dos-modos-de-despliegue.md`; `requirements-sim.txt` L12 (`wntr==1.5.0`) |
| P-15 | §4.2 · L212–230 | La brecha es de arquitectura: hoy no existe agente; la IA actual es STUMPY/N-HiTS sobre telemetría real | SR | Verificado. | `src/api/tasks/ai_tasks.py` L5–34; `PRODUCT.md` L74–75, L103 |
| P-16 | §4.3 · L232–245 | Ocho principios a conservar (cero datos inventados, el modelo aprobado manda, norma como dato, cálculo en backend, permisos, evidencia, local y nube, aprobación registrada) | SR | Coinciden con el Plan; pero el n.º 7 es más débil que el principio de funcionar sin Internet, y faltan la reautenticación y la prohibición de enviar datos de suscriptores (ver C-03, C-04). | `PLAN_MAESTRO.md` L70–75; `tests/conftest.py` L179–185 (guarda de `red_activa.inp`) |
| P-17 | §5.1 · L249–264 | Agente nativo en la interfaz, que abre resultados en los módulos | VSE | Buen diseño de producto; sin prototipo ni prueba de uso. | — |
| P-18 | §5.1 · L266–282 | Contexto mínimo por interacción y reverificación en el servidor antes de cada herramienta | SR | Práctica de seguridad estándar (OWASP LLM01/LLM06, no citada) apoyada en RLS por organización ya existente. | `alembic/versions/0016_organizaciones_rls.py`; `tests/test_f13_organizaciones.py` |
| P-19 | §5.2A · L286–299 | Interfaz con tarjetas de herramientas, fuentes y aprobaciones | VSE | Sin diseño ni prueba con usuarios. | — |
| P-20 | §5.2B · L301–315 | Orquestador sin SQL arbitrario ni comandos; no decide autorizaciones | SR | Principio de mínimo privilegio; encaja con la capa de servicios. | `docs/adr/0009-routers-delgados-y-servicios.md` |
| P-21 | §5.2C · L317–332 | Pasarela de modelos multi-proveedor, local o privada, con límites y telemetría | SR | Responde al principio "proveedor no decidido y sin Internet", pero la redacción condicional del modo sin Internet lo debilita (C-03). | `PLAN_MAESTRO.md` L74 |
| P-22 | §5.2C · L325–329 | Presupuesto de tokens, costo y latencia por organización | VSE | Necesario, pero no hay cifras de costo ni de latencia medidas. | — |
| P-23 | §5.2D · L334–368 | Catálogo de herramientas tipadas que llaman servicios existentes, con 12 atributos (permiso, alcance, idempotencia, auditoría, versión) | SR | La capa `services/` y los esquemas tipados existen; es la forma natural de exponerlos. | `src/api/services/`; `src/api/schemas/` |
| P-24 | §5.2D · L342–353 | Primer catálogo por dominio (redes, modelos, hidráulica, normativa, auditoría, campo, calibración, alertas, reportes, administración) | SR | Cada dominio tiene servicio existente. | `services/redes.py`, `modelos.py`, `cierre.py`, `normativo.py`, `auditoria/`, `visitas.py`, `calibracion.py`, `alertas.py`; `routers/reportes.py` |
| P-25 | §5.2E · L370–379 | Separar datos estructurados (fuente oficial: la base) de conocimiento documental (recuperación semántica) | SR | Las reglas ya viven en la base con artículo y versión; no deben pasar por RAG. | `alembic/versions/0007_reglas_tipo_fuente.py`, `0008_cotejo_texto_literal.py` |
| P-26 | §5.2F · L381–398 | Registro de ejecución del agente (quién, contexto, modelo, herramientas, argumentos, aprobaciones) | SR | Extiende la bitácora existente; la retención equilibrada concuerda con la Ley 1581. | `src/api/core/bitacora.py` |
| P-27 | §5.3 · L400–415 | Un agente orquestador antes que muchos agentes | SR | Recomendación consolidada en la industria (p. ej. guías públicas de agentes de 2024–2025); el doc no cita fuente. | — |
| P-28 | §5.4 · L417–437 | Memoria por capas, delimitada por organización, atribuible y revocable | SR | Consistente con RLS y con la Ley 1581. | `docs/adr/0016-organizaciones-y-rls.md` |
| P-29 | §5.5 · L439–476 | El LLM nunca sustituye el resultado determinista; si el servicio falla, no hay cifra | SR | Es el principio de F5 ("honestidad de la IA") y de "Sin datos". | `PLAN_MAESTRO.md` L33, F5 L332 |
| P-30 | §6.1 · L492 | Nivel A4 "operación restringida": acciones de control autorizadas | DES | Abre la puerta a que el agente actúe sobre equipos físicos, en contra del principio; además depende de un SCADA (F18) que no existe. Los controles sobre equipos deben quedarse en la interfaz humana. | `PLAN_MAESTRO.md` L71; `src/api/services/telecontrol.py` L1–9 |
| P-31 | §6.2 · L496–512 | Acciones que siempre exigen controles especiales (promover modelo, firmar, cambiar reglas, permisos, órdenes) | SR | Lista correcta; parcialmente implementada. Omite la reautenticación (C-04). | `src/api/services/firma.py` L290–300; `src/api/services/aval_reglas.py` L171–176 |
| P-32 | §6.2 · L510–512 | Un "sí, continúa" no autoriza una operación cuyo objeto cambió | SR | El código ya tiene un análogo: la calibración devuelve 409 si el modelo activo cambió. | `src/api/routers/calibration.py` L193–197 |
| P-33 | §6.3 · L514–529 | Ejecución segura en 10 pasos: vista previa, aprobación, clave de idempotencia, verificación | SR | Telecontrol ya exige simulación previa antes de aprobar; las claves de idempotencia aún no existen. | `src/api/services/telecontrol.py` L5–7 |
| P-34 | §6.4 · L531–544 | Separar recomendación de actuación física; no declarar "válvula cerrada" sin confirmación | SR | Respaldado, pero con una inconsistencia en el código: la API responde "Comando aprobado y ejecutado" y guarda estado `ejecutado`, mientras el Plan y el README dicen "Orden registrada" (C-08). | `src/api/routers/scada_control.py` L155; `services/telecontrol.py` L168; `frontend/.../telecontrol/ValveControl.tsx` L67 |
| P-35 | §7.1 · L552–571 | Flujo "investigación de baja presión" | VSE | Hay alarma de presión baja y estado de presión, pero sin mediciones reales; el flujo agéntico no tiene evidencia. | `alembic/versions/0020_presion_baja_alarma.py`; `services/estado_presion.py` |
| P-36 | §7.2 · L573–589 | Flujo "análisis de cierre y alternativa" | SR | El servicio de cierre existe en el backend (F4) y es determinista: es el mejor primer flujo para un agente. | `src/api/services/cierre.py`; `PLAN_MAESTRO.md` F4 |
| P-37 | §7.3 · L591–606 | Flujo "auditoría de proyecto y borrador de dictamen" (firma humana) | SR | Motor de reglas con tipo de fuente, aval con reautenticación y firma con verificación pública ya existen. | `services/auditoria/`, `services/firma.py`, `services/aval_reglas.py`; `tests/test_f27_*` |
| P-38 | §7.4 · L608–624 | Flujo "calibración y campaña de campo" | PRE | Requiere la campaña real de F17; hoy no hay calibración aprobada con campo. | `PRODUCT.md` L103; `services/calibracion.py`, `services/visitas.py` |
| P-39 | §7.5 · L626–640 | Flujo "anomalía o posible fuga" | PRE | Requiere telemetría real, que no existe; el doc lo reconoce. | `src/api/tasks/ai_tasks.py` L5; `PLAN_MAESTRO.md` F15 |
| P-40 | §7.6 · L642–657 | Flujo "informe para gerencia o entidad pública" | VSE | Hay reportes, pero los formatos regulatorios no están confirmados (F22). | `src/api/routers/reportes.py`; `PLAN_MAESTRO.md` F22 L994–998 |
| P-41 | §7.7 · L659–672 | Flujo "calidad del catastro y campañas de levantamiento" | VSE | Útil; no hay reglas de completitud de catastro ni datos que lo midan. | — |
| P-42 | §8.1 · L680–700 | Registro normativo versionado (15 campos: emisor, vigencia, derogatoria, ámbito, revisor...) | SR | Base existente (`tipo_fuente`, `articulo`, `version`, texto literal, aval); faltan vigencia/derogatoria y ámbito. | `alembic/versions/0007`, `0008`, `0011_aval_reglas.py` |
| P-43 | §8.2 · L702–709 | Cuatro categorías de conocimiento (obligación, criterio técnico, procedimiento del operador, recomendación) | SR | El código ya usa tres (`normativa`, `criterio_tecnico`, `criterio_operativo`); la cuarta corresponde a la salida del agente. | `0007_reglas_tipo_fuente.py` L47–48 |
| P-44 | §8.3 · L711–723 | Flujo de actualización normativa con revisión humana; el agente no convierte normas en reglas de producción | SR | Coincide con el aval con reautenticación. | `src/api/services/aval_reglas.py` |
| P-45 | §8.4 · L725–729 | Fuente primaria; respetar derechos de autor del corpus | SR | Buena práctica; necesario para normas técnicas con licencia. | — |
| P-46 | §9.1 · L735–750 | Clasificar cada resultado (medido, importado, simulado, estimado...) con procedencia | SR | Principio vigente; la banda de Monte Carlo ya se rotula "NO una medición". | `src/api/services/confianza.py` L13–17 |
| P-47 | §9.2 · L752–767 | N0–N3 como contexto operativo del agente; lenguaje proporcional a la evidencia | SR | N0–N3 existen y dependen de la versión activa del modelo. | `services/confianza.py` L57–110 |
| P-48 | §9.3 · L769–785 | Seguridad: autorización por herramienta, identidad hasta los workers, prompt injection, secretos fuera del contexto | SR | Práctica estándar (OWASP LLM Top 10, no citada); RLS y aislamiento ya probados. | `tests/test_f13_organizaciones.py` |
| P-49 | §9.4 · L787–801 | Seguridad industrial: SCADA solo lectura primero, doble aprobación, IEC 62443, LLM fuera del lazo de control | SR | Igual al alcance de F18 en el Plan; IEC 62443 es la norma de referencia. | `PLAN_MAESTRO.md` F18 L918–924 |
| P-50 | §9.5 · L803–818 | Observabilidad específica del agente (latencia, costo, respuestas sin fuente) | VSE | Correcto, pero F23 está pendiente y no hay agente que observar. | `PLAN_MAESTRO.md` F23 |
| P-51 | §9.5 · L820 | El cliente debe saber qué modelo se usa y qué datos salen de su infraestructura | SR | Transparencia exigida por los lineamientos de MinTIC y la Ley 1581. | — |
| P-52 | §9.6 · L822–835 | Portabilidad: backend de modelos intercambiable, despliegue privado, exportación | SR | Coherente con ADR 0006 y almacén S3/Azure/local; la redacción del modo degradado es más débil que el principio (C-03). | `docs/adr/0006`, `docs/adr/0015` |
| P-53 | §9.7 · L837–851 | UX del agente coherente con F24 y WCAG 2.1 AA | SR | axe ya corre en E2E; pero el doc mezcla WCAG 2.1 AA (aquí) y 2.2 AA (§44.5) (C-11). | `README.md` L13; `DESIGN.md` L255 |
| P-54 | §10.1 · L859–867 | Tres líneas coordinadas: producto, agente/conocimiento, preparación empresarial | VSE | Organización razonable, sin estimación de esfuerzo para un equipo de una persona. | — |
| P-55 | §10.2 · L871–889 | Orden macro: F29 → F28a → F14/F16/F15 → F17 → F22 → F23 → F28b–e → F20 → F21a | DES | Superado por el Plan vigente: falta F30, pone F28a antes de F30 e invierte F23/F22. Contradice además el orden de §43 del mismo documento. | `PLAN_MAESTRO.md` L198–211, L223–224 |
| P-56 | F28a · L895–926 | Arquitectura, contratos, matriz de permisos, modelo de amenazas y evaluación antes de cualquier chat | SR | Contenido correcto; la secuencia debe ser la que defina F30. | `PLAN_MAESTRO.md` F30 L858–868 |
| P-57 | F28b · L928–957 | Plano de ejecución: orquestador, pasarela, sesiones por organización, Celery, idempotencia | PRE | Depende de F28a/F30 y de un proveedor que no está decidido. | — |
| P-58 | F28c · L959–982 | Conocimiento colombiano con recuperación semántica y citas | PRE | Necesita corpus con licencia, revisión profesional de reglas (pendiente en F17/F22) y F28b. | `PLAN_MAESTRO.md` F17 L913 |
| P-59 | F28d · L984–1018 | Ocho flujos de ingeniería supervisados | PRE | Necesita F28b; al menos 3 de los 8 flujos dependen de telemetría o campaña real. | — |
| P-60 | F28e · L1020–1049 | Evaluación del agente: casos de referencia, abstención, inyección, aislamiento, regresión por versión de modelo; ningún cambio de modelo sin evaluación | SR | Práctica estándar de evaluación de agentes; coherente con "ninguna cifra sin medir". El banco de pruebas se puede diseñar antes del agente. | `PLAN_MAESTRO.md` L75, F30 L860 |
| P-61 | F28f · L1051–1075 | Autonomía operativa limitada (proactiva, programada) | PRE | Requiere uso real, telemetría y evaluación previa; riesgo de alertas sin evidencia. | — |
| P-62 | F28g · L1077–1090 | Multiagente, ajuste fino, multimodal, mantenimiento proactivo | PRE | El propio doc lo condiciona a evidencia de uso real. | — |
| P-63 | §11 · L1094–1111 | Relación de F14–F24 con el agente | SR | Consistente con el Plan (F18 lectura primero, F19 por volumen, F21b después). | `PLAN_MAESTRO.md` §2 |
| P-64 | §11.1 · L1113–1128 | Partes de F22 imprescindibles antes del piloto (inventario de datos personales, retención, qué sale al proveedor) | SR | Ley 1581; alineado con F22. | `PLAN_MAESTRO.md` F22 L984–1009 |
| P-65 | §11.2 · L1130–1146 | Adelantar observabilidad de F23 al inicio del agente | SR | Coherente con F23. | `PLAN_MAESTRO.md` F23 L1011–1040 |
| P-66 | §11.2 · L1148 | Prueba de carga con red sintética de 50.000 nodos | VSE | Es un objetivo del Plan, nunca medido; el doc lo trata bien como prueba de capacidad. | `PLAN_MAESTRO.md` L1024 |
| P-67 | §12.1 · L1154–1210 | Capacidades indispensables del producto 1.0 (~45 ítems de plataforma, agente y calidad) | VSE | Lista sin priorización ni estimación; para una persona, riesgo alto de alcance infinito, justo lo que §12.3 quiere evitar. | — |
| P-68 | §12.1 "Agente" · L1179–1194 | El agente forma parte del producto 1.0 indispensable | PRE | No hay proveedor, ni F30, ni corpus normativo revisado. | — |
| P-69 | §12.2 · L1212–1223 | Capacidades condicionales: escritura SCADA, control automático, TimescaleDB, K8s, enjambres, ajuste fino | SR | Coherente con F18, F19 y F21. | `PLAN_MAESTRO.md` F18, F19, F21 |
| P-70 | §12.3 · L1225–1229 | No dejar incompleto el flujo que se vende; no integrar sin comprador | SR | Principio sano y consistente con §29 "No construir". | — |
| P-71 | §13.1, §13.3, §13.4 · L1237–1285 | Puerta de preparación del piloto (lista de verificación) | SR | Bien alineada con F17, F20, F22 y F23. | `PLAN_MAESTRO.md` F20 L951, F22 L1004–1008 |
| P-72 | §13.2 · L1248–1258 | Modelo real del operador, campaña y error documentados | PRE | Requiere convenio con el operador (F17); hoy solo hay redes de demostración. | `PLAN_MAESTRO.md` L66, F17 L909 |
| P-73 | §13.3 · L1271 | Proveedor de modelos y manejo de datos definidos por contrato | PRE | El proveedor no está decidido. | `PLAN_MAESTRO.md` L74 |
| P-74 | §13.5 · L1287–1291 | Salida conjunta: producto, técnico y representante del operador | SR | Buena gobernanza. | — |
| P-75 | §14.1–14.2 · L1297–1325 | Piloto acotado (un operador, pocas redes, 1–2 problemas, línea base) | PRE | Correcto en diseño, pero no hay operador ni convenio. | — |
| P-76 | §14.3 · L1329–1345 | Indicadores del piloto con metas pactadas antes de ver los datos | SR | Es exactamente el principio de no publicar lo no medido. | `PLAN_MAESTRO.md` L75 |
| P-77 | §14.4 · L1347–1356 | Desenlaces posibles: ampliar, corregir, ajustar, detener | SR | Buena práctica. | — |
| P-78 | §15 · L1360–1375 | Matriz de 12 riesgos con mitigación | SR | Riesgos bien identificados (alucinación, dependencia de proveedor, costo, fuga entre operadores). | — |
| P-79 | §16.1–16.3 · L1383–1423 | Uso de agentes de desarrollo con contrato por tarea; decisiones profesionales siempre humanas | SR | Coincide con `AGENTS.md` y §1.3 del Plan. | `AGENTS.md`; `PLAN_MAESTRO.md` §1.3 |
| P-80 | §16.4 · L1425–1441 | Medir la productividad real con IA (CI a la primera, defectos, costo) | VSE | Buena idea; no hay ninguna medición. | — |
| P-81 | §17 · L1443–1460 | 10 ADR candidatos, escritos solo cuando haya decisión | SR | Es la práctica del repo (17 ADR existentes). | `docs/adr/0001…0017` |
| P-82 | §18 · L1462–1486 | Definición de terminado del agente, por flujo | SR | Criterio verificable. | — |
| P-83 | §19 · L1488–1506 | Recomendación final (10 puntos) | DES | Resumen duplicado de §1–§18; no aporta ideas nuevas. | — |
| P-84 | §20 nota · L1522–1528 | La propuesta no altera el Plan; el Plan sigue siendo la fuente de verdad | SR | El Plan vigente la toma como entrada de F29/F30. | `PLAN_MAESTRO.md` L66–68 |
| P-85 | §21.1 · L1537–1589 | Un núcleo y tres soluciones: Utility, Territorio, Ingeniería | VSE | Segmentación lógica sin validación de mercado; Territorio no existe en el código. | Matriz §42.3 L3184 |
| P-86 | §21.1 · L1545 | Agente transversal único que cambia herramientas por organización y rol | VSE | Coherente con RLS, pero sin diseño ni prueba. | — |
| P-87 | §22.1 · L1593–1606 | El mapa comercial es hipótesis; verificar en RUPS, SINAS, SECOP, PAA | SR | Método correcto y con fuentes oficiales citadas. | URL de SINAS, RUPS, SGP-APSB en L1601–1606 |
| P-88 | §22.2 · L1608–1618 | Segmentos, unidad de venta y comprador económico | VSE | Razonable, sin entrevistas. | — |
| P-89 | §22.3 · L1620–1654 | Priorización territorial (Córdoba P0; Caribe, Pacífico y Antioquia P1) | VSE | Hipótesis basada en cercanía; sin datos de demanda ni presupuesto. | — |
| P-90 | §22.4 · L1656–1672 | Cuentas candidatas en Córdoba (gestor PDA, Gobernación, alcaldías, prestadores) | VSE | Cita un informe de la CGR para el gestor PDA, pero el estado actual no está verificado; el doc lo advierte. | L1670 (URL de MinVivienda/CGR) |
| P-91 | §22.5 · L1674–1684 | Meta de 30–50 cuentas investigadas | VSE | Número arbitrario, sin estimar el esfuerzo. | — |
| P-92 | §23.1 · L1690–1705 | Fuentes de inteligencia comercial (RUPS, SINAS, SUI, SECOP, PGEI/PAEI, SGR) | SR | Fuentes oficiales y pertinentes; regla de no usar credenciales ajenas. | — |
| P-93 | §23.2 · L1707–1733 | Ficha CRM obligatoria por cuenta (26 campos) | VSE | Útil, pero pesada para una persona. | — |
| P-94 | §23.3 · L1735–1774 | Puntuación de oportunidad 0–100 con pesos | VSE | Pesos no calibrados; la regla "lo desconocido no puntúa a favor" es sólida. | — |
| P-95 | §24.1 · L1780–1794 | 11 módulos de Territorio (catálogo, sistemas, cartera, seguimiento de obra, as-built...) | PRE | Sin comprador validado; el propio doc lo pone en P2 en §42.8. | Propuesta L3369–3371 |
| P-96 | §24.2 · L1796–1815 | Modelo de datos territorial de 14 entidades | PRE | Depende de T0–T1; no existe nada en `alembic/versions/`. | `alembic/versions/0001…0020` |
| P-97 | §24.3 · L1817–1842 | Flujo de proyecto público asistido por el agente | PRE | Depende de Territorio y del agente. | — |
| P-98 | §24.4 · L1844–1862 | Seguimiento de obra: avance reportado frente a verificado | PRE | Valioso, pero requiere el módulo y un adoptante. | — |
| P-99 | §24.5 · L1864–1881 | Priorización multicriterio de inversiones | PRE | Requiere criterios aprobados por la entidad. | — |
| P-100 | §25.1 · L1887–1904 | 12 herramientas territoriales (`get_territory_context`, `rank_investment_options`...) | PRE | Depende de Territorio; además los nombres en inglés contradicen la regla de nombres en español del dominio (C-10). | `PLAN_MAESTRO.md` L50–53 |
| P-101 | §25.2 · L1906–1919 | 10 casos de uso obligatorios del agente territorial | PRE | Sin módulo ni datos. | — |
| P-102 | §25.3 · L1921–1932 | Límites del agente territorial (no certificar, no adjudicar, no pagar, no firmar, no rankings opacos) | SR | Coherentes con los principios no negociables. | `PLAN_MAESTRO.md` L70–72 |
| P-103 | §26 · L1936–1965 | Adaptadores de interoperabilidad SINAS/SUI/SECOP/GESPROY/GIS | PRE | No hay API verificada ni autorización; el doc lo advierte. | — |
| P-104 | §26 · L1965 | No diseñar sincronización bidireccional sin mecanismo y autorización | SR | Prudente y correcto. | — |
| P-105 | §27.1 · L1971–1997 | Paquete de contratación GovTech (ficha, SLA, seguridad, salida, precios) | VSE | Necesario a futuro; depende de un producto desplegable. | — |
| P-106 | §27.2 · L1999–2012 | Ruta contractual por cuenta; no asumir contratación directa | SR | Correcto según el régimen de contratación pública (el doc no cita la Ley 80/1150). | — |
| P-107 | §27.3 · L2014–2033 | Gobierno de IA pública (MSPI, lineamientos MinTIC 2026, guía ética) | SR | Cita URL oficiales de MinTIC (no se verificaron en esta revisión). | L2029–2033 |
| P-108 | §28 T0 · L2039–2067 | Descubrimiento comercial antes de construir Territorio | SR | Es la tarea que más evidencia produce y la más barata; sus criterios de salida son medibles. | — |
| P-109 | §28 T1–T6 · L2069–2155 | Plan de construcción y piloto de Territorio | PRE | Depende de que T0 encuentre comprador. | — |
| P-110 | §29 P0 · L2161–2174 | P0 GovTech: CRM, modelo territorial, cartera, agente, paquete de contratación | PRE | Contradice §42.8, que deja Territorio y agente en P2 (C-09). | Propuesta L3369–3371 |
| P-111 | §29 P1 · L2178 | Captura offline de campo | DES | Contradice una decisión ya tomada: no habrá modo offline en campo ni PWA (ADR 0003). | `PLAN_MAESTRO.md` L45–49; `docs/adr/0003-sin-wasm-ni-pwa.md` |
| P-112 | §29 "No construir" · L2197–2209 | No clonar SINAS/SECOP, ni ERP, ni adjudicación autónoma, ni firma del agente, ni scraping | SR | Límites sanos y coherentes con los principios. | — |
| P-113 | §30 · L2213–2276 | Indicadores de mercado, Utility, Territorio, agente y finanzas, con fórmula y fuente | VSE | La regla (fórmula, fuente, objetivo) es sólida; los indicadores en sí dependen de clientes. | — |
| P-114 | §31 · L2278–2293 | Plan comercial de 90 días | VSE | Bien secuenciado, pero supone un "equipo" y presupuesto que no se documentan. | — |
| P-115 | §32 · L2295–2312 | Reglas para agentes de IA en la investigación comercial (no inventar entidades, separar hechos de supuestos) | SR | Coherente con los principios. | — |
| P-116 | §33 · L2314–2329 | 10 decisiones a tomar después de M2 | SR | Lista útil; hoy la recoge F30. | `PLAN_MAESTRO.md` F30 |
| P-117 | §35 · L2350–2371 | Doce resultados que debe producir la propuesta | DES | Duplica §21–§31 y amplía el alcance a 4 productos, conectores oficiales y expansión regional sin comprador. | — |
| P-118 | §36.1–36.2 · L2376–2409 | Cartera permanente de financiación no dilutiva sin desviar el roadmap | VSE | Sensata; ninguna elegibilidad está confirmada. | — |
| P-119 | §36.3–36.4 · L2411–2484 | Tablas de programas colombianos e internacionales con cautelas | VSE | Bien matizadas y con URL oficiales, pero dependen de fechas; el doc lo advierte. **Llama la atención que no mencione Grok for Builders**, la convocatoria para la que, según el Plan, se escribió la propuesta Grok/MCP. | L2420–2484 |
| P-120 | §36.5 · L2486–2499 | Correcciones de elegibilidad (Apps.co no es capital, GCF/GEF vía entidades...) | SR | Evita errores comunes; prudente. | — |
| P-121 | §37.1–37.3 · L2507–2555 | Expediente institucional, técnico y de impacto; no fabricar experiencia ni impacto | SR | Principio de no publicar lo no medido. | — |
| P-122 | §37.4 · L2557–2569 | 7 líneas de I+D+i | VSE | Pertinentes; sin socio académico ni datos. | — |
| P-123 | §38 · L2573–2652 | Puntuación de convocatorias, estados y cadencia de vigilancia semanal | VSE | Pesos arbitrarios; vigilancia semanal de 7 fuentes es costosa para una persona. Los estados (WATCHLIST…AWARDED) son sólidos. | — |
| P-124 | §39 · L2655–2698 | Cartera priorizada de 20 objetivos | VSE | Orden razonable (créditos de nube primero), sin elegibilidad confirmada. | — |
| P-125 | §40 · L2701–2733 | 12 activos para competir (demos, dataset, socios, cartas auténticas, TRL) | VSE | La demo Utility existe en parte (redes de demostración de Cereté); el resto no. | `PLAN_MAESTRO.md` L66 |
| P-126 | §41.1, §41.5 · L2738–2752, 2853–2881 | No publicar funciones inexistentes ni cifras no medidas; distinguir activo, beta, demo y roadmap | SR | Principio vigente. | `PLAN_MAESTRO.md` L75 |
| P-127 | §41.2 · L2754–2783 | Subdominios www/app/api/docs/status/staging | VSE | Diseño razonable; hoy hay un solo origen y el cambio exige revisar cookies, CORS y CSRF. | `Caddyfile` (un solo `{$DOMAIN}`) |
| P-128 | §41.3 · L2785–2832 | Comprar `aquality.com`; Cloudflare, Namecheap o registradores colombianos; precios USD 11,17 / 30 / 15 | PRE | Depende de la decisión de marca Aquality/Aquarity (§42.5 P1.3); los precios son externos y cambiantes, no verificados. | Propuesta L3257–3278 |
| P-129 | §41.4 · L2834–2851 | Seguridad del dominio (MFA, bloqueo de transferencia, DNSSEC, titularidad de la empresa) | SR | Buenas prácticas estándar. | — |
| P-130 | §41.6 · L2883–2922 | Principios de despliegue SaaS (servicios internos no expuestos, TLS, secretos, backups, rollback) | SR | Coherente con Compose, Caddy y respaldos de F7. | `docker-compose.prod.yml`; `src/scripts/respaldo.py` |
| P-131 | §41.7 · L2924–2946 | Correo corporativo con SPF, DKIM y DMARC | SR | Estándar. | — |
| P-132 | §41.8 · L2948–2962 | SEO y analítica respetuosa de la privacidad | VSE | Correcto, sin web aún. | — |
| P-133 | §41.9 · L2964–2979 | Política de datos (Ley 1581), términos, uso del agente, sin infraestructura crítica en demos | SR | Coherente con F22. | `PLAN_MAESTRO.md` F22 |
| P-134 | §41.10–41.15 · L2981–3102 | Fases D0–D6, pruebas de lanzamiento, presupuesto, secuencia | VSE | Útil, pero duplica §44.9 (W0–W8) con otro esquema de fases (C-12). | — |
| P-135 | §42.1–42.3 · L3120–3190 | Auditoría estática al commit `a04ac508` y matriz de estado (existe / parcial / pendiente) | SR | Verificado: el commit tiene 1.459 archivos; no hay agente; telemetría y calibración de campo siguen pendientes. Hoy el árbol tiene 1.508. | `git ls-tree -r a04ac508 \| wc -l` = 1459; `PRODUCT.md` L103 |
| P-136 | §42.4 P0.1 · L3198–3202 | Retirar la landing antigua sin reutilizar sus claims | SR | Verificado: sigue en el repo (42 archivos) con "95 %" sin respaldo, barras con `Math.random()` y enlace de demo a Qatium. | `frontend/aquality-landing/src/components/sections/AISection.tsx` L20, L39; `HeroSection.tsx` L42 |
| P-137 | §42.4 P0.2 · L3204–3208 | Matriz claim → capacidad → prueba → evidencia → aprobación | SR | Aplicación directa del principio de métricas medidas. | — |
| P-138 | §42.4 P0.3–P0.5 · L3210–3226 | Nueva web separada de la app, con CI propio y contacto real | SR | Correcto y verificable. | — |
| P-139 | §42.5 P1.2 · L3242–3255 | La arquitectura actual usa un solo origen | SR | Verificado en `Caddyfile`: `/api/*`, `/tiles/*` con `forward_auth` y `/` al frontend. | `Caddyfile` |
| P-140 | §42.5 P1.3 · L3257–3278 | Renombre de marca por capas; conservar nombres persistentes | SR | Respaldado por ADR 0008 (volúmenes `aquality_`). | `docs/adr/0008-volumenes-produccion-aquality.md` |
| P-141 | §42.5 P1.4 · L3280–3284 | Badges del README estáticos | SR | Verificado, pero las cifras del doc ya están viejas: el README dice hoy "8 trabajos en verde" y "1.114 pruebas", no 7 y 1.015. Siguen siendo imágenes estáticas. | `README.md` L11–14 |
| P-142 | §42.5 P1.5 · L3286–3290 | Escribir README operativo para la landing | DES | Contradice P0.1 del mismo documento (no invertir trabajo en la landing que se elimina). | Propuesta L3200 vs L3288 |
| P-143 | §42.5 P1.6 · L3292–3296 | Decidir qué documento gobierna (Plan o propuesta) | SR | Resuelto por el Plan vigente: el Plan gobierna y la propuesta es entrada de F29/F30. | `PLAN_MAESTRO.md` L66–68 |
| P-144 | §42.6 · L3298–3323 | Estado de PR #13 y CI | DES | Obsoleto: después vinieron F24c y F24d, y la PR #14 se cerró sin fusionar. | `PLAN_MAESTRO.md` L188–189 |
| P-145 | §42.7 · L3325–3338 | Riesgos que requieren pruebas (multi-tenant, sesiones, firma, CRS, restauración, licencias del corpus) | SR | Bien elegidos; varios ya tienen pruebas en el repo. | `tests/test_f13_organizaciones.py`, `tests/test_f27_firma.py` |
| P-146 | §42.8 · L3340–3376 | Backlog de convergencia P0/P1/P2 | SR | Prioriza bien (Territorio y agente en P2, F17 antes de vender predicción); contradice §29 (C-09). | — |
| P-147 | §42.9 · L3378–3397 | Criterios para dar por terminada la auditoría | SR | Lista verificable. | — |
| P-148 | §42.12 · L3438–3471 | Protocolo de registro de hallazgos (ID, evidencia, severidad, verificación) | SR | Buena práctica; separa bug confirmado de hipótesis. | — |
| P-149 | §43 · L3475–3494 | Orden de trabajo post-auditoría (CI → F29 → claims → marca/web → F20/F22/F23 → F17 → 1.0 → piloto) | DES | Segundo orden incompatible con §10.2 y con el Plan (no tiene F30, adelanta marca y web a F20/F22/F23 y a F17). | `PLAN_MAESTRO.md` L198–211 |
| P-150 | §44.1 · L3499–3509 | Web comercial nueva desde cero; la landing no se repara | SR | Decisión del usuario registrada el 8-dic. | Propuesta L3194 |
| P-151 | §44.2–44.3 · L3511–3569 | Públicos y arquitectura de información | VSE | Razonable; sin validación con usuarios. | — |
| P-152 | §44.4 · L3571–3599 | Matriz obligatoria de contenido (funcionalidad, métrica, integración, cliente, cumplimiento, IA, telecontrol) | SR | Es el principio de métricas medidas convertido en regla editorial. | — |
| P-153 | §44.5 · L3601–3621 | Sistema visual nuevo, WCAG 2.2 AA, sin dashboards falsos | SR | axe WCAG 2.2 AA ya se verifica en el CI de la app. | `README.md` L13 |
| P-154 | §44.6–44.8 · L3623–3703 | Stack, despliegue, formulario, CRM, SEO | VSE | Correcto en principio; ninguna decisión tomada. | — |
| P-155 | §44.9–44.10 · L3705–3739 | Fases W0–W8 y criterios de aceptación | VSE | Útil; duplica §41.10. | — |
| P-156 | §44.11 · L3741–3753 | Eliminación segura de la landing | SR | Procedimiento verificable. | — |
| P-157 | §45.1, §45.3 · L3778–3859 | Referencias por capas; no reemplazar la arquitectura actual | SR | Coherente con el stack verificado. | `requirements-sim.txt` L12; `frontend/aquality-web/package.json` (Next 16.2.6, React 19.2.4); `docker-compose.yml` (PostGIS 18-3.6, Valkey 9) |
| P-158 | §45.2 n.º 1–2, §45.5 · L3797–3798, 3878 | Mantener EPANET 2.2 vía WNTR y evaluar OWA-EPANET 2.3 solo con pruebas de regresión | SR | Correcto: WNTR 1.5.0 trae EPANET 2.2 precompilado; el doc advierte bien que WNTR documenta compatibilidad con 2.2. | `requirements-sim.txt` L8–12 |
| P-159 | §45.2 n.º 6 · L3802 | GISWATER como referente principal de producto; GPL-3.0 | VSE | La afirmación "referente más cercano" no está demostrada (para eso es F29); la cautela de licencia es correcta. | — |
| P-160 | §45.2 n.º 11 · L3807 | FIWARE Smart Data Models (SmartWater) para interoperabilidad | VSE | Sensato; sin mapeo hecho. | — |
| P-161 | §45.2 n.º 4, 16 · L3800, 3812 | EPANET-RTX y Mosquitto/MQTT para telemetría futura | PRE | No hay sensores ni F18. | `PRODUCT.md` L103 |
| P-162 | §45.2 n.º 10, 12, 13 · L3806–3809 | Ditto, OpenRemote, ThingsBoard como opciones IoT futuras | PRE | Sin telemetría; las afirmaciones de licencia (BUSL desde ThingsBoard 4.4) deben verificarse. | — |
| P-163 | §45.2 n.º 14–15 · L3810–3811 | CesiumJS / TerriaJS solo ante caso 3D o territorial | PRE | No hay caso 3D ni Territorio. | — |
| P-164 | §45.2 n.º 7 · L3803 | DHALSIM como laboratorio de ciberseguridad ciberfísica | PRE | Depende de F18. | — |
| P-165 | §45.2 n.º 8 · L3804 | DigitalTwin-Water-ML como línea base de ML | PRE | Requiere series locales; F14 ya elige L-Town/BattLeDIM como banco de referencia. | `PLAN_MAESTRO.md` F14 L879, F15 L885 |
| P-166 | §45.2 n.º 9 · L3805 | Water Twin | DES | El propio doc lo descarta: modelo simplificado, telemetría simulada, sin licencia clara. | — |
| P-167 | §45.2 n.º 17 · L3813 | Qatium como referencia comercial de UX | SR | Producto público y referente reconocido; F30 también lo lista. | `PLAN_MAESTRO.md` F30 L846 |
| P-168 | §45.3 reglas · L3848–3857 | 8 reglas: INP como intercambio, una sola fuente de verdad, agentes vía herramientas (nunca directo a Ditto/SCADA/BD) | SR | Coherentes con los principios y con el repositorio de modelos. | `docs/adr/0011-ingesta-unica-de-modelos.md`, `0015` |
| P-169 | §45.5 · L3876–3886 | Advertencias de licencia (GPL, AGPL, EPL, BUSL, sin licencia) | SR | Prudentes; requieren confirmación jurídica. | — |
| P-170 | §46.1–46.4, §46.6–46.10 · L3920–4164 | F29: investigación de los 17 proyectos sin tocar el producto, con fichas, matriz de licencias y categorías de decisión | SR | Adoptada en el Plan como F29 (pendiente, después de M2). | `PLAN_MAESTRO.md` L222, L830–831 |
| P-171 | §46.5 · L4041–4056 | Comparaciones transversales con benchmarks hidráulicos y de ML reproducibles | VSE | Valiosas, pero muy costosas dentro de "una sola fase"; riesgo de que F29 no quepa en el método de trabajo (una fase por chat). | `PLAN_MAESTRO.md` L8 |

### A.2 Ideas de la versión anterior del plan (Grok, MCP y xAI) (`R-PRO-A.2`)

| ID | Idea | Clasif. | Justificación |
|---|---|---|---|
| G-01 | Exponer **toda** función de la plataforma como herramienta de un servidor MCP propio, con alcance por organización (F28 antiguo) | PRE | MCP es un estándar abierto y bien soportado, pero la decisión "MCP o API propia" es de F30 (L857); "toda función" es más amplio de lo necesario y aumenta la superficie de ataque. |
| G-02 | **Grok por la API de xAI como primer proveedor** (llamada a herramientas y MCP remoto), con interfaz neutral | PRE | Elección motivada por la convocatoria, no por evaluación; una API en la nube no cumple por sí sola el requisito sin Internet; el Plan vigente dice explícitamente que el proveedor no está decidido. Riesgo de amarre a un solo proveedor si la primera implementación se optimiza para él. |
| G-03 | Ninguna herramienta firma, aprueba modelos, avala reglas ni envía órdenes a equipos | SR | Es el principio no negociable; quedó en el Plan vigente. |
| G-04 | Cada número sale de una herramienta de la misma sesión; cada artículo citado existe en las reglas vigentes | SR | Verificable y alineado con "el motor decide". |
| G-05 | Las herramientas devuelven agregados por nudo/sector, sin datos personales de suscriptores | SR | Es el principio vigente (más estricto que la propuesta del 8-dic, C-05). |
| G-06 | Banco de ~200 tareas con objetivos: uso de herramientas ≥ 95 %, éxito ≥ 90 %, fidelidad de citas y números 100 %, rechazo de pedidos inseguros 100 % | VSE | Los porcentajes son **objetivos de diseño, no mediciones**; nunca deben publicarse como resultados. El diseño del banco es valioso y puede construirse antes que el agente. |
| G-07 | Copiloto de escenarios (ventana óptima de cierre, borrador de orden y de aviso a usuarios) y asistente de operación matutino | PRE | El copiloto de cierres es viable sobre `services/cierre.py`; el asistente de operación depende de telemetría real. |
| G-08 | Exploratorio: agente de voz para cuadrillas y **reportes públicos en X** ("sin agua en el barrio") cruzados con el modelo | DES | Atado a una plataforma (X) del mismo grupo empresarial que xAI, con riesgos de privacidad y de condiciones de uso; sesgo de convocatoria evidente. |
| G-09 | Publicar los resultados medidos del banco en el README y el showcase | SR (con condición) | Solo si se miden; coherente con el principio. |
| G-10 | Latencia p95 de herramientas medida y documentada; clave xAI solo en secretos | SR | Requisitos verificables y de higiene. |
