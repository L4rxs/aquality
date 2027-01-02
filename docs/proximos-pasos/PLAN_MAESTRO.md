# Aquality: plan maestro operativo post-M2

> **Plan operativo único vigente después de M2** (reemplaza las listas abiertas anteriores; el historial completo desde `F0.5` hasta `F24d` se conserva íntegro en [`docs/archive/PLAN_MAESTRO_HASTA_M2.md`](../archive/PLAN_MAESTRO_HASTA_M2.md)).  
> **Alineado con:** [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`R-DOC-AQUALITY-ROADMAP`: el **QUÉ**, los principios y el orden) y [`docs/horizonte/guia-tecnica/`](../horizonte/guia-tecnica/00-INDICE.md) (`G-DOC-GUIA-TECNICA`: el **CÓMO** técnico, las versiones fijadas y el nivel de evidencia).  
> **Última revisión:** 2026-12-22 (auditoría del 14-dic-2026, fase `S0` y ausencia de operador de piloto).  
> **Espejo legible por máquina:** [`docs/proximos-pasos/plan.yaml`](plan.yaml) (debe coincidir exactamente con la tabla de la sección 2).

---

## Visión, propósito y qué será Aquality al completar E0–E6

**Visión y propósito.** Aquality es la plataforma colombiana de ingeniería hidráulica, cumplimiento normativo y operación supervisada de redes de acueducto, diseñada para prestadores municipales y regionales, planes departamentales de agua (PDA), consultores, interventores y entidades públicas. Su diferencia frente a un visor genérico o a un chat superficial reside en que **la verdad técnica sale siempre de motores deterministas verificables** (WNTR/EPANET, PostGIS, series medidas, reglas normativas avaladas y dictámenes firmados electrónicamente por ingenieros civiles con matrícula profesional colombiana vigente bajo la Res. 0330 de 2017, la Res. 0799 de 2021, las resoluciones de pérdidas de la CRA y la Ley 1581 de 2012).

**Qué será Aquality al terminar todas las etapas (`E0` a `E6`).** La plataforma operará sobre una base única con siete pilares acoplados, donde toda capacidad agéntica se apoya en contratos tipados desde la arquitectura base aunque las decisiones tecnológicas finas se deliberen antes de cada etapa (`E3p`, `E4p`, `E6p`):

1. **Núcleo hidráulico, cartográfico y profesional auditado (`M2` + `E0`):** gemelo digital multiorganización con RLS en PostgreSQL 18 + PostGIS 3.6, importación universal `.inp`, simulación horaria, análisis de cierres, auditoría acoplada e impacto incremental (ADR 0017), visitas de campo, bitácora inmutable y encadenada con SHA-256, teselas vectoriales bajo RLS, cuentas de servicio (`aqs_`), vistas BI seguras y reautenticación humana en toda acción con responsabilidad legal u operativa (`"Orden registrada"`, calibración, aval y firma).
2. **Piloto real validado (`E0d` → `R-COMP-01`):** red real de un prestador colombiano con convenio Ley 1581 firmado, campaña de presión y caudal (`F17`), modelo calibrado con MAE real medido y sectores en banda de confianza `N3`.
3. **Analítica operativa determinista sin modelos de lenguaje (`E1`):** pronóstico horario liviano aislado por organización con festivos de Colombia (`F14`), detección de anomalías y fugas por residuo modelo–medición y caudal mínimo nocturno con CUSUM (`F15`), calibración de rugosidad por grupos (`F16`) y balance hídrico en el indicador regulatorio colombiano (`IPUF`) usando solo macromedición y facturación agregada (sin datos personales de suscriptores).
4. **Plataforma preparada para agentes con arnés propio (`E2`):** capa propia de herramientas tipadas con contratos Pydantic, procedencia, idempotencia y control anti-PII (`HER`); servidor `MCP` interno autenticado por cuentas de servicio y RLS (`MCP`); registro inmutable encadenado de cada acción de agente (`REG`); y banco reproducible de evaluación con `inspect-ai` (`EVA`, ≥ 100 muestras revisadas por ingeniería).
5. **Asistente local soberano sin Internet (`E3`):** orquestador neutral respecto al proveedor (`ORQ`) en cola dedicada `agentes`, restringido inicialmente a `A0`/`A1` (primer flujo: análisis de cierres) con verificador determinista de fidelidad numérica post-turno (`R-PRI-01`), servidor de modelo abierto local con licencia Apache-2.0 (`MOD`) encerrado en red Docker sin egreso (`R-PRI-04`), y filtro de seudonimización (`SEU`) obligatorio delante de cualquier adaptador opcional en la nube (`NUB`, desactivado por defecto, `R-PRI-03`).
6. **Telemetría continua de solo lectura y flujos supervisados `A2`/`A3` (`E4` y `E5`):** ingesta idempotente empujada desde la DMZ del operador (OPC UA o MQTT → HTTPS con token `aqs_`, sin credenciales OT ni escrituras en equipos conforme a IEC 62443 y `R-AUT-04`), vigilancia automática `A3` con cierre humano motivado, registro normativo versionado, borradores `A2` de memoria técnica de auditoría y notas normativas con un único camino hacia documento oficial firmado, y órdenes de trabajo trazables desde alertas.
7. **Despliegue soberano sin Internet o en nube sin bifurcar código (`E6`):** calidad continua en CI dividido en trabajos livianos y pesados con bloqueo estricto de secretos e identificadores de modelos (`F23`), paquete instalable y actualizable sin Internet verificable por `SHA256SUMS` y digests (`F20`), y despliegue final opcional en una nube pública según el primer contrato (`F21a`, ADR 0006).

---

## 0. Cómo usar este plan (instrucciones operativas para cualquier IA)

1. **Jerarquía de fuentes de verdad:**
   - [`AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`R-…`) manda en el **QUÉ**, los principios `R-PRI-01`–`R-PRI-06`, el marco de autonomía `R-AUT`, las decisiones `R-DEC`, la compuerta `R-COMP-01` y el **orden** de las etapas `E0`–`E6`.
   - [`docs/horizonte/guia-tecnica/`](../horizonte/guia-tecnica/00-INDICE.md) (`G-…`) manda en el **CÓMO técnico**, las versiones fijadas ([`02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md) y [`versiones.yaml`](../horizonte/guia-tecnica/versiones.yaml)), la secuencia lineal única de migraciones `0021`–`0036` (`G-IND-07`) y los hallazgos técnicos ([`11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md)).
   - Este archivo (`PLAN_MAESTRO.md`) y [`plan.yaml`](plan.yaml) descomponen cada etapa en fases atómicas de **un solo chat y un solo PR revisable**. [`PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`](PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md) y [`ROADMAP_EVOLUCION.md`](../horizonte/ROADMAP_EVOLUCION.md) son antecedentes históricos y **no** son fuente operativa.
2. **Cómo elige una IA la siguiente fase:**
   - Recorre en orden la tabla de la **sección 2** (o `fases` en `plan.yaml`) y toma **la primera fase cuyo `estado` sea `pendiente`, todas sus `Depende de` estén en `hecha`, y su columna `Bloqueada por` no contenga ninguna `R-DEC` en estado `abierta` ni una compuerta humana previa pendiente**.
   - **Desarrollar no es activar (regla sin operador, `§3.3`):** la columna `Depende de` expresa dependencias de **código**; la compuerta `R-COMP-01` (`E0d`) controla la **activación en el piloto**. Por eso `E1a`–`E3c` se desarrollan y fusionan sin operador, con `ANALYTICS_ENABLED=false` y el asistente apagado por defecto, y **ninguna función de `E1` en adelante se activa en un piloto antes de `R-COMP-01`** (roadmap `§9` y `§9.2`).
   - **Fase bloqueada:** si la siguiente fase de la tabla está bloqueada por una decisión abierta, se salta y se toma la próxima que cumpla las tres condiciones. No se reordena la cadena de migraciones: una fase con migraciones nunca se fusiona antes que otra con número menor.
3. **Disciplina de contexto al ejecutar (`G-IND-01`):**
   - Leer únicamente: `§0`, `§1`, `§2`, `§3` y la subsección de la fase elegida en `§4` de este plan; la sección `R-ETA-…` correspondiente de `AQUALITY_ROADMAP.md`; y `00-INDICE.md`, `02-VERSIONES.md`, `11-HALLAZGOS.md` más los documentos `G-…` citados en la fase. No cargar `evidencia/` ni `docs/archive/PLAN_MAESTRO_HASTA_M2.md` salvo consulta puntual justificada.
4. **Regla de citas:**
   - Todo plan de fase, commit y descripción de PR debe citar explícitamente el ID de fase (`S0`, `E0p`…`E6c`), los `R-…` que cumple y los `G-…` con su ruta de archivo en `docs/horizonte/guia-tecnica/`.
5. **Regla de parada obligatoria (`G-IND-04`):**
   - Si un dato, esquema, fórmula regulatoria, versión o comportamiento **no está** en este plan, en el roadmap o en la guía técnica, si figura como **`[NO VERIFICADO]`**, o si recae en una rama condicional **`SI R-DEC-xx = <opción>`** cuya decisión sigue `abierta`, **la IA se detiene y pregunta al usuario antes de implementar**. Nunca deduce por su cuenta ni inventa rutas, versiones ni valores normativos.

---

## 1. Reglas vigentes, arquitectura, principios y tecnologías

### 1.1 Arquitectura, seguridad y modelo de datos (no negociables)
- **Pila base en `main`:** Python 3.14, FastAPI 0.165.1, WNTR 1.5.0, Celery 5.7.0 + Valkey 9.0.8 / Redis 7.4 (colas separadas `default`, `simulation_batch`, `simulation_interactive`, `simulation`, `audit`, `ml` opcional, más `agentes` en `E3a`), PostgreSQL 18 + PostGIS 3.6 con RLS (`aquality_rls`), SeaweedFS 4.56 / S3 / Azure Blob detrás de `AlmacenObjetos`, Caddy 2.11.9 y Next.js 16 + React 19 + MapLibre GL 5.
- **SQLAlchemy Core síncrono con `text()` y psycopg 3 (`ADR 0010`):** prohibido el ORM declarativo y prohibido interpolar datos de usuario con f-strings en SQL; toda consulta usa diccionario de parámetros (`{"param": valor}`). Routers delgados y lógica de dominio en `src/api/services/` con `ErrorDeDominio` y respuestas RFC 9457 en español (`ADR 0007`, `ADR 0009`).
- **Control de acceso (`require_role` y cuentas de servicio):** todo endpoint no público exige `require_role([...])` con los roles válidos (`admin`, `gerencia`, `ingeniero`, `operador`). Las rutas públicas son únicamente `/health`, `/api/v1/auth/login`, `/api/v1/audits/verify/{fingerprint}`, `/api/v1/auditoria/verificar/{huella}` (la dirección impresa en los QR, permanente) y `POST /api/v1/visits/link` (exige token vigente del plan). Desde `E0c`, las cuentas de servicio (`aqs_`) acceden exclusivamente mediante `requiere_cuenta_servicio(alcance)` o `usuario_o_cuenta(roles, alcance)` en los endpoints previstos (`POST /api/v1/telemetry/ingestion`, `/mcp/`, `GET /api/v1/telemetry/points`), nunca a acciones humanas de `R-AUT-02`.
- **Cero datos inventados:** ante ausencia de mediciones, telemetría o fórmulas oficiales transcritas, se muestra y devuelve `"Sin datos"` (nunca `0` ni valores de ejemplo disfrazados de sensores). Las redes del repositorio (`cerete`, `cerete_v9`, etc.) se rotulan siempre como `"red de demostración"`.
- **`red_activa.inp` inmutable:** ningún flujo ni prueba altera `epanet/modelos/*/red_activa.inp` sin aprobación humana registrada (vigilado por el hash de sesión en [`tests/conftest.py`](../../tests/conftest.py)).
- **Toda migración del esquema se hace con Alembic (`ADR 0002`):** una revisión nueva en `alembic/versions/` escrita con `op.execute(text(...))` a mano (sin autogeneración ni ORM), con ID de revisión de **≤ 32 caracteres** (`alembic_version.version_num` es `varchar(32)`, `G-E0-41`), siguiendo la numeración lineal `0020b_english_schema`, `0020c_mvt_english` + `0021`–`0036` (`G-IND-07`), con **`downgrade()` real obligatorio hasta `0014`** (`TestMigracionF27b`, `H-E4-04`) y pruebas dedicadas. Nunca se crean archivos en `sql/` ni se editan `sql/legacy/` ni `alembic/sql/0001_esquema_base.sql`. El arranque y las actualizaciones usan **`python -m scripts.migrations`** (`PYTHONPATH=src:. python -m scripts.migrations migrar` / `estado`; migrado a `scripts.migrations` junto con `test_f09_alembic.py` en `E0i3`) y el `init` aplica `upgrade head`.
- **Sin WASM ni modo offline en campo (`ADR 0003`):** sin `epanet-js` ni PWA; todo cálculo hidráulico corre en el backend.
- **Idioma único en código, esquema y contratos (`ADR 0018` en `E0i1`–`E0i4`, reemplaza a `ADR 0005`; cero *spanglish*):** durante `E0p` se conserva `main` tal cual (`ADR 0005`) para certificar `M2` sin ruido. Inmediatamente después, las mini-fases `E0i1`–`E0i4` dejan **100 % en inglés** todos los identificadores de código Python y TypeScript (módulos, rutas de archivos, clases, funciones, variables, tareas y colas Celery), comentarios y docstrings internos, rutas y claves JSON/parámetros de la API REST/WebSocket, herramientas `MCP`, variables GUC y el esquema PostgreSQL/Alembic (`0020b_english_schema`, `0020c_mvt_english` y revisiones `0021`–`0036`). Quedan **100 % en español colombiano (`es-CO`)** únicamente los textos visibles al usuario en la interfaz web, los documentos/dictámenes PDF, los campos humanos (`title`, `detail` y mensajes por campo) de errores RFC 9457, los literales regulatorios/operativos visibles (`"Sin datos"`, `"Orden registrada"`, `"Reportada como completada"`, `"red de demostración"`) y los documentos estratégicos/operativos en `docs/`. Prohibido cualquier *spanglish* (vigilado por prueba automática desde `E0i4`).
- **Un solo código para tres destinos de despliegue (`ADR 0006`):** desarrollo local, servidor del operador sin Internet (`F20` / `E6b`) y nube pública al final (`F21a` / `E6c`), sin bifurcar código ni imágenes.
- **Telecontrol solo registra órdenes (`R-AUT-04`, `R-CON-08`):** Aquality nunca tiene credenciales OT, nunca inicia conexiones hacia la red OT y nunca escribe sobre equipos ni HMI; tras reautenticación, telecontrol solo marca `"Orden registrada"`, jamás `"ejecutado"`.
- **Reglas legales, normativas y de seguridad del repositorio:**
  - **Nunca inventar un NIT:** mantener `[COMPLETAR AL CONSTITUIR]` hasta la constitución legal (`test_licencia_propietaria_en_espanol`).
  - **Valores normativos y umbrales operativos:** solo cambian por versiones de reglas editadas por `admin` con fuente y justificación en `auditoria_reglas` y avaladas con reautenticación por ingeniero (`aval_reglas`), nunca fijos en código ni editados por un agente.
  - **Datos de ingenieros ficticios solo en pruebas:** prohibido sembrar matrículas o perfiles ficticios en producción o documentación comercial.
  - **Sin secretos, sin contraseñas y sin identificadores de modelos de IA en el repositorio (`R-PRI-06`):** todo nombre de modelo específico va en el `.env` de instalación; en código, documentación y commits solo familia y licencia.
  - **Sin archivos derivados de OpenStreetMap en el repositorio (`R-PRI-06`):** licencia ODbL incompatible con la distribución del repositorio propietario.

### 1.2 Principios no negociables (`R-PRI-01` a `R-PRI-06`), marco `R-AUT` y sistema visual
Principios citados literalmente de [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md#L37-L44):

| ID | Principio |
|---|---|
| `R-PRI-01` | El motor hidráulico y el motor de reglas deciden; la IA no. Ninguna cifra de presión, caudal, cumplimiento o impacto sale de un modelo de lenguaje: sale de una herramienta determinista invocada en la misma sesión. |
| `R-PRI-02` | Firmar, aprobar modelos, avalar reglas y actuar sobre infraestructura física siempre requieren una persona, reautenticación y registro. |
| `R-PRI-03` | No se envían datos personales de suscriptores a un modelo externo. |
| `R-PRI-04` | La plataforma debe poder funcionar sin Internet. |
| `R-PRI-05` | No se publica ninguna métrica que no se haya medido. |
| `R-PRI-06` | Sin secretos, contraseñas ni identificadores de modelos de IA en el repositorio. No se suben archivos derivados de OpenStreetMap (ODbL). |

- **Marco de autonomía (`R-AUT-01` a `R-AUT-04`):** `A0` (consulta documental/normativa), `A1` (lectura y simulación en copia temporal con fidelidad numérica 100 %), `A2` (borradores que solo pasan a oficial por revisión y reautenticación humana en la misma transacción) y `A3` (vigilancia programada que abre alertas con evidencia y exige cierre humano con resultado y motivo ≥ 10 caracteres). **El nivel `A4` está prohibido y descartado.**
- **`DESIGN.md` y accesibilidad:** paleta sobria (el color solo aparece en estados anormales con doble codificación `■` alarma / `▲` advertencia), objetivos táctiles de 44 px, *tokens* de color y movimiento (`prefers-reduced-motion`), WCAG 2.2 AA verificada con `axe` en E2E, textos en `es-CO` y **fin de línea CRLF** preservado al editar archivos existentes de `frontend/aquality-web/` (comprobar con `file <ruta>`).

### 1.3 Forma de trabajo, flujo Git/CI y estrategia de pruebas en la nube (PC con poca RAM)
- **Una fase por chat.** Si una fase resulta inabarcable en el límite del chat, se cierra el bloque consistente alcanzado y se deja estado y pendiente exacto antes de entregar.
- **Ramas `Horizon` (desde diciembre de 2026):** `main` solo recibe lo estable. `Horizon` integra; cada bloque se desarrolla en `HorizonF1`, `HorizonF2`… creada desde `Horizon` (`git fetch origin Horizon && git checkout -B HorizonF2 origin/Horizon`), entra a `Horizon` por PR y `Horizon` pasa a `main` por PR con el CI en verde. Los nombres van sin barra porque git no admite a la vez `Horizon` y `Horizon/F1`. Nunca se empuja directo a `main`.
- **Errores que no se repiten:** al corregir un defecto, además de su prueba, se agrega una regla a `scripts/guardrails.py` si se puede detectar leyendo el código. Corre en cada commit (`pre-commit install`) y en el CI. Para entregas puramente documentales autorizadas fuera de fase de código: `docs/<tema>`.
- **Commits:** pequeños, lógicos y en español convencional (`tipo(ámbito): resumen`), con el correo `noreply` de GitHub del usuario, sin identificadores de modelos de IA ni *trailers* de herramientas.
- **PR en borrador para el CI:** al abrir avance para validación, abrir un **PR en borrador** hacia `Horizon` (o hacia `main` cuando `Horizon` ya es estable).
- **Regla de disparo del CI pesado (`G-CI-03`):** los trabajos livianos (`calidad-python`, `pre-commit`, `frontend-tests`, `security-scan`) corren en cada actualización del PR; **los trabajos pesados (`backend-tests`, `e2e`, `docker-validation`, `ai-evaluation`) solo corren cuando el PR está listo para revisión (`ready_for_review`), en `push` a `main`, con `workflow_dispatch` o cuando el PR lleva la etiqueta `ci-completo`**. Mientras GitHub Actions esté pausado en el repositorio privado, se ejecutan las comprobaciones equivalentes en la nube según `G-CI-09` y se deja la salida en el PR.
- **Solo el usuario fusiona a `main`:** ninguna IA fusiona un PR sin aprobación explícita del usuario. La fase siguiente no empieza hasta integrarse o confirmarse el cierre de la anterior.
- **Estrategia nube-primero (PC del usuario con poca RAM, 8 GB / 5 GB WSL2):**
  - **En la nube (por defecto en toda fase):** suite `pytest` completa sobre PostgreSQL 18 + PostGIS 3.6 + Valkey + workers Celery, `mypy`, `ruff`, `Vitest`, `npm run build`, E2E en contenedor de Playwright (`frontend/aquality-web/e2e/contenedor.sh`), simulacros `scripts/prueba_restauracion.sh`, pruebas sin red con `docker:29-dind` y corridas del banco `EVA` y servidor de modelo `MOD` (que consumen múltiples GB de RAM).
  - **En el PC del usuario (solo en hitos de la sección 5):** únicamente las comprobaciones que la nube no puede sustituir (inspección visual en Chrome con mapa base real y GPU local, lectura de QR desde teléfono, conversión puntual de video a MP4 y rotación de contraseñas locales), levantando siempre el Compose base **sin** `--profile ml`, `--profile monitoreo` ni `--profile modelo`.
- **Actualización documental:** si una fase cambia puertos, variables o pasos de despliegue, actualizar la sección 0 de `docs/horizonte/ROADMAP_EVOLUCION.md`; al cerrar la fase, actualizar la tabla de `§2` y la sección de `§4` en este plan y su espejo `docs/proximos-pasos/plan.yaml`. No borrar trabajo ajeno sin preguntar.

### 1.4 Entorno de desarrollo y pruebas (nube y local)
- PostgreSQL 18 + PostGIS 3.6 en el puerto **5433** (con Docker: `postgis/postgis:18-3.6`; en la nube desde `E4p`/`E4b` con la opción elegida de `R-DEC-04`). Los clientes `pg_dump`/`pg_restore`/`psql` deben ser **versión 18** (`docker run --rm -i --network host … postgis/postgis:18-3.6 pg_dump …` si el anfitrión trae otra versión). Su directorio de datos debe vivir fuera de directorios temporales efímeros del entorno (p. ej. `/var/lib/postgresql/data`), porque `/tmp` reinicia permisos entre sesiones.
- Valkey 9 o Redis 7.4 en el puerto **6379** (`G-CI-09`).
- API: `uvicorn api.main:app --port 8000` con `PYTHONPATH=src:.`.
- Worker Celery: colas `celery,default,simulation_batch,simulation_interactive,simulation,ml,audit` (nombres en inglés desde `E0i3`; añadir `agentes` / `agents` desde `E3a`).
- Frontend: Node ≥ 24 < 25, `npm run build && npx next start -p 3002`.
- Variables útiles: `APP_ENV=test` (obligatorio para `pytest`, evita cookies `Secure` sobre HTTP), `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, `INP_DIR`, `REPORTES_DIR`, `AUDIT_DIR`, `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium`.
- Instalación de dependencias Python desde `.lock` con `--require-hashes --no-deps`:
  - Núcleo y desarrollo: `requirements-dev.lock` (o `requirements-api.lock`, considerando el índice PyTorch CPU si el entorno lo permite).
  - Banco de evaluación `EVA` (desde `E2c`): entorno virtual separado instalado con `requirements-eval.lock` (`--require-hashes --no-deps`).
- Migración de base vacía o desactualizada: `PYTHONPATH=src:. python -m scripts.migrations migrar` y consulta con `PYTHONPATH=src:. python -m scripts.migrations estado` (`alembic upgrade head`).

### 1.5 Estándar de código y compuerta de verificación (definición de "terminado")
- **Backend (Python):** routers delgados → lógica en `services/` → tareas `TrackedTask` en `api/tasks/` → SQL Core `text()` con parámetros → docstrings y comentarios internos en inglés desde `E0i3` (respetando `main` en `E0p`) → `mypy` sin errores → `ruff check .` y `ruff format --check .` → `logging` estructurado (sin `print()`, sin `except:` desnudos) → errores RFC 9457 en español (`es-CO`) → cobertura sin retroceso.
- **Frontend (TypeScript):** `strict`, sin `any` nuevo injustificado, lógica en hooks (presentación pura en componentes), Vitest + Testing Library en hooks/componentes nuevos, WCAG 2.2 AA sin violaciones en `axe`, formatos `es-CO`, CRLF conservado en archivos existentes.
- **Compuerta técnica antes de marcar una fase de código como `hecha`:**
  1. `ruff check .` y `ruff format --check .`;
  2. `mypy`;
  3. `APP_ENV=test PYTHONPATH=src:. pytest tests/` (y verificación de esquema `python -m scripts.compare_schemas` cuando haya migraciones);
  4. `cd frontend/aquality-web && npm run lint && npm run build && npm run test`;
  5. `frontend/aquality-web/e2e/contenedor.sh` cuando cambien flujos UI/API;
  6. Hash SHA-256 idéntico de `epanet/modelos/*/red_activa.inp` antes y después;
  7. Escaneo sin hallazgos con `gitleaks` (secretos e identificadores de modelos) y `test_f10a_standard_layout.py`.

### 1.6 Mapa de tecnologías fijadas y recomendaciones para deliberación previa
Base tomada de [`02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md) (`versiones.yaml`), [`10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md) y [`11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md). **No fija decisiones `R-DEC` abiertas**; orienta las fases de deliberación (`E3p`, `E4p`, `E6p`).

| Área / Etapa | Tecnologías fijadas | Recomendación técnica para decisión abierta (a deliberar antes de la fase) | Referencia guía |
|---|---|---|---|
| **E1 Analítica (`ANA`)** | `statsforecast==2.1.1`, `mlforecast==1.1.0`, `utilsforecast==0.2.17`, `scikit-learn==1.9.1`, `holidays==0.109`, `scipy==1.18.1`, `wntr==1.5.0` | Decidido (`G-HAL-04` #6–7): sin LightGBM ni `libgomp1` del sistema, se usa `HistGradientBoostingRegressor` (`scikit-learn`), con una sola imagen `api` por debajo de 1 GB sin comprimir. PyTorch/N-HiTS sale del camino principal. | `04-E1`, `G-ANA`, `02-VERSIONES` |
| **E2 Herramientas, MCP, Registro, Banco (`HER/MCP/REG/EVA`)** | Pydantic `2.14.4`, `mcp==2.3.0` (spec `2026-07-28`), `RegistroAgente` SHA-256 en PostgreSQL 18, `inspect-ai==0.3.297` + `openai==3.68.0` en `requirements-eval.lock` separado | `EVA` llama a las herramientas por HTTP/MCP desde su propio `venv` (`requirements-eval.lock`), nunca dentro de `requirements-api.lock` ni `requirements-dev.lock` por conflicto con `boto3` (`G-CI-07`). | `05-E2`, `G-HER`, `G-MCP`, `G-REG`, `G-EVA` |
| **E3 Orquestador, Privacidad, Modelo (`ORQ/SEU/MOD/NUB`)** | `pydantic-ai-slim[openai,mcp]==2.81.0` (`MCPToolset`, `DeferredToolRequests`, `WrapperModel`); filtro determinista `SEU` con `cryptography` AES-GCM; `ollama/ollama:0.40.22` | Decidido en `E3p` (ADR 0021): `llama.cpp` en equipo dedicado, pesos Apache-2.0 o MIT, nube apagada. Opciones que se compararon: para `SEU`, usar el filtro determinista propio por defecto (0 modelos GPL; NER abierto MIT opcional después); para `MOD`, elegir entre **Ollama 0.40.22** (multi-modelo, CPU, ~3,45 GB con CUDA), **`llama.cpp` `server-b13209`** (ligero solo CPU si se prioriza menor paquete) o **`vLLM 0.35.0`** (solo si `R-DEC-03 = GPU NVIDIA` con concurrencia). Pesos Apache-2.0 o MIT verificados en ficha. | `06-E3`, `G-ORQ`, `G-MOD`, `G-SEU`, `G-NUB` |
| **E4 Telemetría OT y Series (`ING/SER`)** | En DMZ del operador: `asyncua==2.2.0` (conducto `C1a`, LGPL-3.0 sin modificar) o `eclipse-mosquitto:2.0.23` + `aiomqtt==2.5.1` (conducto `C1b`); empuje HTTPS con token `aqs_` | Deliberar en **`E4p`** (`R-DEC-04`, insumo `G-SER-30`): elegir **`pg_partman 5.5.1`** si el volumen real cabe bien sin compresión o si se prioriza licencia PostgreSQL sin restricciones SaaS, misma imagen base y RLS nativa; elegir **`TimescaleDB 2.32.3`** solo si el volumen real exige compresión columnar (11,7× en spike) y la revisión jurídica aprueba la TSL (§2.2) aceptando el patrón de vistas `security_barrier`. Descartados EMQX (BSL) y ThingsBoard (BUSL). | `07-E4`, `G-ING`, `G-SER` |
| **E5 Borradores y Normativa** | PostgreSQL 18 (disparadores `app.reautenticacion` + `app.agente_ejecucion`) y servicios/routers FastAPI | Sin dependencias externas nuevas; todo ocurre dentro de la zona TI con `0034`–`0036`. | `08-E5`, `G-REG` |
| **E6 Empaquetado, TLS offline y CI (`DES/CI`)** | `docker-compose.prod.yml` único + override por digest, `caddy:2.11.9-alpine`, `age`, `gitleaks 8.30.1`, `actionlint 1.7.12` | Deliberar en **`E6p`** (`R-DEC-05`, `G-DES-07`, `G-DES-14`, `G-DES-18`): TLS offline con PKI corporativa del operador (recomendado si la tiene) o CA interna de Caddy respaldada; decisión sobre mapa base sin Internet (`G-DES-14`) y componentes opcionales Grafana/Kuma en el paquete. | `09-E6`, `G-DES`, `G-CI` |

---

## 2. Estado de las fases post-M2 y pendientes del PC

### 2.1 Punto de partida verificado
- **Hito M2 completado (`PR #15`, commit `f9e802d`, verificado en el PC el 12-dic-2026):** consolidó en `main` las fases `F0.5` hasta `F24d`, incluyendo `ADR 0001` a `ADR 0017` y revisiones Alembic `0001` a `0020_presion_baja_alarma`. Informes en [`docs/verificaciones/2026-12-12-m2/`](../verificaciones/2026-12-12-m2/INFORME_M2.md) y [`docs/verificaciones/2026-12-12-m2b/INFORME.md`](../verificaciones/2026-12-12-m2b/INFORME.md).
- **Fases `F29` y `F30` cerradas (`PR #16`, commit `e9f8713`):** investigación de código abierto, análisis de mercado/regulación, arquitectura B (`R-ARQ-02`), marco `R-AUT` y guía técnica completa `G-…` fusionadas en `main`. Con su fusión, **`R-DEC-01` queda aprobada**.
- **Calidad de agentes y reglas (`PR #17`–`PR #19`, hasta `b51c981` en `main`):** configuración de `.agents/skills` y exclusiones de evidencia en `ruff` integradas.
- **Auditoría previa al plan (14-dic-2026, veredicto `GO CON CONDICIONES`):** [`docs/auditorias/2026-12-14-auditoria-pre-plan-maestro.md`](../auditorias/2026-12-14-auditoria-pre-plan-maestro.md) encontró 18 hallazgos (`P0`–`P3`) y 8 zonas de acoplamiento para el paso al inglés (`R-ING-01`–`08`). La fase **`S0`** corrige los que son de código; el resto tiene fase asignada en `§2.4`.
- **Sin operador de piloto al 22-dic-2026 (confirmado por el usuario, `R-DEC-02` abierta):** `§3.3` separa lo que avanza sin operador de lo que no.

### 2.2 Pendientes del PC tras M2 (asignación nube vs. PC)
Los cuatro pendientes heredados tras M2 + los dos operativos de verificación de `R-EST-04` quedan asignados así para no sobrecargar el PC de 8 GB:

| # | Pendiente post-M2 | Dónde y cuándo se cierra | Estado |
|---|---|---|---|
| 1 | Volver a medir la confianza y el cierre en frío con 4.981 nudos (`cerete_v9` / red de 5.000 nudos, `R-MED-02`) | Línea base reproducible primero **en la nube** en **`E0p`**; comprobación acotada final en el PC en **`E0d` (`M3`)**. Referencia medida en el PC el 12-dic-2026: cierre 20,8 s en frío y 7,9 s con la base ya guardada | Abierto |
| 2 | Volver a tomar las capturas `04-auditoria` (nueva tabla ADR 0017) y `02-anadir-red` (sin línea repetida) con mapa base real | En el PC (navegador contra mapa base real, sin carga ML), en cualquier momento; cierra **`M2c`** | Abierto |
| 3 | Convertir el video de demostración (`aquality-demo-m2.webm`) a MP4 | En el PC con herramienta local de conversión, en cualquier momento; cierra **`M2c`** | Abierto |
| 4 | Cambiar las contraseñas por defecto de `admin` y de Grafana en la instalación del PC | Acción manual del usuario en su PC (sin tocar el repositorio), **cuanto antes**; cierra **`M2c`** | Abierto |
| 5 | Token clásico de GitHub del historial (`R-EST-03.05`, `E0.5`) | Confirmado por el usuario el 12-dic-2026 que ya no existe en su cuenta (`G-E0-24`) | **Cerrado** |
| 6 | Leer QR de dictamen firmado desde teléfono (`R-EST-04.02`) y avalar regla `R-67d1dbf676d2` (`R-EST-04.05`) | QR: en **`E0d`** (`E0e` se hizo sin dominio ni teléfono). Aval: ingeniero con matrícula en **`E0d` (`M3`)** | Abierto |
| 7 | GitHub Actions no arrancaba ningún trabajo por pago o límite de gasto (`P0-01` de la auditoría) | Resuelto por el usuario en diciembre de 2026: el CI volvió a correr en el `PR #21` | **Cerrado** |

### 2.3 Tabla de estado de las fases nuevas (`S0` a `E6c`)

Estados posibles: `pendiente` · `en curso` · `hecha` · `descartada`. Esta tabla coincide **exactamente** con [`docs/proximos-pasos/plan.yaml`](plan.yaml).

| ID | Nombre | Etapa | Depende de | Bloqueada por (`R-DEC` / compuertas) | Migraciones | Estado | PR |
|---|---|---|---|---|---|---|---|
| `S0` | Saneamiento previo de la auditoría: aislamiento, WebSocket, colas, datos fabricados y pruebas rotas | `E0` | `—` | `—` | Ninguna | `hecha` | `PR #21` |
| `E0u` | Lanzador de módulos "Tablero de turno" e íconos propios de la plataforma | `E0` | `S0` | `—` | Ninguna | `hecha` | `HorizonF1` |
| `E0i1` | ADR 0018 de código/esquema en inglés, glosario canónico `es → en`, actualización de `AGENTS.md` y adaptación de `guia-tecnica/` | `E0` | `S0` | `—` | Ninguna | `hecha` | `PR #23` |
| `E0p` | Verificación integral post-M2 en la nube, línea base en frío y cierre de regresiones residuales | `E0` | `S0` | `—` | Ninguna | `hecha` | `HorizonF2` |
| `E6a` | Calidad continua (`F23`): CI liviano/pesado, acciones por SHA, regla gitleaks modelos y objetivos `make ci-*` | `E6` | `E0p` | `—` | Ninguna | `hecha` | `HorizonF2` |
| `E0m` | Modo contingencia: falla de bomba, captación o tubería, con sectores sin agua, horas de reserva, orden de restablecimiento y aviso a usuarios | `E0` | `E0i1`, `E6a` | `—` *(criterios de reserva y prioridad: un ingeniero civil)* | Ninguna | `hecha` | `PR #23` |
| `E0n` | Pérdidas por tramo: comparar lo que entra y lo que sale entre macromedidores | `E0` | `E0m` | `—` *(tolerancia del balance: un ingeniero civil)* | `0020a_flow_zones` | `hecha` | `PR #24` |
| `E0i2` | Migración reversible del esquema PostgreSQL al inglés (`0020b_english_schema`) y consultas SQL `text()` / Grafana | `E0` | `E0i1`, `E0n` | `—` | `0020b_english_schema` | `hecha` | `PR #25` |
| `E0i3` | Estandarización al inglés del código interno Python (`src/`, `scripts/`, `tests/`), tareas Celery, comentarios y docstrings | `E0` | `E0i2` | `—` | Ninguna | `hecha` | `PR #26` |
| `E0i4` | Estandarización al inglés de rutas/JSON de la API, código Frontend TypeScript/React y guardia automática anti-Spanglish | `E0` | `E0i3` | `—` | `0020c_mvt_english` | `hecha` | `PR #28` |
| `E0a` | Bitácora inmutable y encadenada, reautenticación en calibración/telecontrol y `"Orden registrada"` | `E0` | `E0i4` | `—` *(cierra pregunta `G-HAL-04` #3 antes de empezar)* | `0021_immutable_access_log`, `0022_chained_access_log`, `0023_recorded_order` | `hecha` | `PR #30` |
| `E0b` | Teselas vectoriales con RLS y `statement_timeout` por servicio | `E0` | `E0a` | `—` *(cierra pregunta `G-HAL-04` #1 antes de empezar)* | Ninguna | `hecha` | `PR #32` |
| `E0c` | Cuentas de servicio por organización (`aqs_`), vistas BI en Alembic y honestidad en landing | `E0` | `E0b` | `—` *(`R-DEC-10` cerrada: corregir)* | `0024_service_accounts`, `0025_bi_views` | `hecha` | `PR #33` |
| `E0c2` | Usuario de la aplicación separado del dueño de la base ([ADR 0020](../adr/0020-usuario-de-la-aplicacion.md)) | `E0` | `E0c` | `—` *(`ADR 0020` aprobado: opción A)* | `0025a_app_role` | `hecha` | `PR #35` |
| `E0e` | Ensayo de puesta en marcha sin operador: servidor HTTPS, red de demostración, línea base y paquete para el operador | `E0` | `E0c2` | `—` *(el servidor con dominio es opcional; ver la fase)* | Ninguna | `hecha` | `PR #36` |
| `E0d` | Hito `M3`, puesta en marcha del piloto con campaña real (`F17`) y compuerta `R-COMP-01` *(operativa)* | `E0` | `E0e` | `R-DEC-02`, `R-DEC-05`, `R-DEC-07`, aval 100 % reglas y acta del operador | Ninguna | `pendiente` | `—` |
| `E1a` | Pronóstico de demanda liviano por organización y retiro de N-HiTS del camino principal (`F14`) | `E1` | `E0e` | `—` *(no necesita operador; se activa solo tras `R-COMP-01`; `G-HAL-04` #6–8 cerradas)* | `0026_forecast_runs` | `hecha` | `PR #38` |
| `E1b` | Detección de anomalías por residuo modelo–medición y caudal mínimo nocturno con CUSUM (`F15`) | `E1` | `E1a` | `—` | `0027_leak_detection` | `hecha` | `PR #39` |
| `E1c` | Calibración de rugosidad por grupos (`F16`) y su pantalla | `E1` | `E1b` | `—` | `0028_roughness_calibration` | `hecha` | `PR #40` |
| `E1c2` | Balance hídrico IPUF, umbrales IANC y pantallas de analítica | `E1` | `E1c` | `—` | `0029_ipuf_balance` | `hecha` | `PR #41` |
| `E2a` | Registro encadenado de agentes (`REG`) y catálogo de 11 herramientas con contrato (`HER`) | `E2` | `E1c2` | `—` *(`R-DEC-01` aprobada)* | `0030_agent_ledger` | `hecha` | `PR #42` |
| `E2b` | Servidor MCP interno (`/mcp/`), `response_model` en 15 endpoints vinculados y pantalla `/herramientas` | `E2` | `E2a` | `—` | Ninguna | `hecha` | `PR #43` |
| `E2c` | Banco de evaluación (`EVA`) en bloqueo aislado (`requirements-eval.lock`), ≥ 100 muestras y `ai-evaluation` | `E2` | `E2b` | Revisión de ≥ 100 muestras con un ingeniero civil con matrícula | Ninguna | `en curso` | `PR #44` |
| `E3p` | Deliberación y elección tecnológica agéntica: hardware/servidor de modelo local, `SEU` y `NUB` *(ADR)* | `E3` | `E2c` | `R-DEC-03` *(y opcional `R-DEC-06`)* | Ninguna | `hecha` | `PR #46` |
| `E3a` | Sesiones del asistente, cola `agentes` y orquestador `ORQ` con verificador numérico y aprobaciones diferidas | `E3` | `E3p` | `—` | `0031_assistant` | `hecha` | `PR #47` |
| `E3a2` | Respuesta estructurada del asistente: el modelo señala datos y Aquality escribe cada cifra con su elemento, significado y unidad | `E3` | `E3a` | `—` | Ninguna | `hecha` | `PR #48` |
| `E3b` | Filtro de seudonimización (`SEU`), adaptador de nube apagado por defecto (`NUB`) e interfaz `/asistente` | `E3` | `E3a2` | `—` | Ninguna | `pendiente` | `—` |
| `E3c` | Servicio de modelo local (`MOD`) sin egreso y corrida del banco `EVA` con modelo real sin Internet (`M5`) | `E3` | `E3b` | `R-DEC-03` | Ninguna | `pendiente` | `—` |
| `E4p` | Deliberación tecnológica de motor de series de tiempo y conducto DMZ OT con el operador *(ADR)* | `E4` | `E3c`, `E0d` | `R-DEC-04` y acuerdo técnico con el operador | Ninguna | `pendiente` | `—` |
| `E4a` | Ingesta idempotente por lotes, calidad de datos, vigilancia A3 y cierre humano de alertas | `E4` | `E4p` | `—` | `0032_telemetria_conector` | `pendiente` | `—` |
| `E4b` | Particionado de series (`F19`), conector DMZ de solo lectura (`F18`) y prueba con volumen real (`M6`) | `E4` | `E4a` | `R-DEC-04` y prueba negativa OT del operador | `0033_telemetria_partman` o `0033_telemetria_timescaledb` | `pendiente` | `—` |
| `E5a` | Marca transaccional de reautenticación, registro normativo versionado (`F22`) y motor de borradores A2 | `E5` | `E3c`, `E4b` | `R-DEC-07` | `0034_registro_normativo`, `0035_borradores_agente` | `pendiente` | `—` |
| `E5b` | Órdenes de trabajo desde alertas sin escritura OT, pantallas `/borradores` y `/ordenes`, `EVA` A2 y revisión | `E5` | `E5a` | Revisión de ≥ 10 borradores por el ingeniero del piloto | `0036_ordenes_trabajo` | `pendiente` | `—` |
| `E6p` | Deliberación tecnológica de despliegue, mapa base sin Internet, TLS offline y licencias de paquete *(ADR)* | `E6` | `E6a`, `E5b` | `R-DEC-05` | Ninguna | `pendiente` | `—` |
| `E6b` | Paquete de instalación sin Internet (`F20`), TLS sin ACME, respaldo PKI Caddy y prueba en VM limpia (`M7`) | `E6` | `E6p` | `R-DEC-05`, `R-DEC-03` | Ninguna | `pendiente` | `—` |
| `E6c` | Despliegue en nube pública en el proveedor del primer contrato (`F21a`, fase final condicional) | `E6` | `E6b` | `R-DEC-05` | Ninguna | `pendiente` | `—` |

### 2.4 Hallazgos de la auditoría y fase que cierra cada uno

Fuente: [`docs/auditorias/2026-12-14-auditoria-pre-plan-maestro.md`](../auditorias/2026-12-14-auditoria-pre-plan-maestro.md). Los `P…` cerrados en `S0` tienen prueba de regresión en `tests/test_s0_cleanup.py` o en Vitest.

| Hallazgo | Qué era | Fase | Estado |
|---|---|---|---|
| `P0-01` | GitHub Actions no arrancaba (pago o límite de gasto) | Usuario (`§2.2` #7); `E6a` baja los minutos por PR | Cerrado |
| `P0-02` | Un `admin` veía y levantaba bloqueos de otras organizaciones | `S0` | Cerrado |
| `P1-01`, `P1-02`, `P1-03`, `P1-05` | Alertas siempre en 0; tareas en `PENDING` sin fin; WebSocket sin revalidar; errores internos en la respuesta | `S0` | Cerrado |
| `P1-04` | `0,0` fabricado sin datos | `S0`; valores asumidos del importador en `E0p` (fila siguiente) | Cerrado en el panel y en la calidad inicial |
| Importador (residual de `P1-04`) | Válvulas y bombas se guardaban con 100 m, 100 mm y C = 120 que el `.inp` no trae (las tuberías ya se rechazaban) | `E0p`: quedan «Sin datos» y el informe previo lo dice | Cerrado; las redes ya importadas se corrigen al reimportarlas |
| `P1-06` | Consulta inválida del tablero de gerencia de Grafana | `S0` (consulta) y `E0c` (usuario de solo lectura) | Corregido (`PR #33`) |
| `P2-01`, `P2-02`, `P2-04`, `P2-06`, `P2-07` | Carrera al aprobar órdenes; organización inactiva; memoria de *workers*; pruebas faltantes; registro de fallos | `S0` | Cerrado |
| `P2-03` | Un cliente Redis por tarea; Valkey sin contraseña | `S0` (cliente) y `E0b` (contraseña) | Corregido (`PR #32`) |
| `P2-05` | SQL en 3 *routers* y 66 `any` en TypeScript | `E0i3` (*routers*) y `E0i4` (tipos, **antes** de cambiar el JSON) | Cerrado (*routers* en `E0i3`; tipos en `E0i4`) |
| `P3-01` | Límite de `/health` sin purga; `--forwarded-allow-ips *` | `S0` (purga) y `E0b` (proxy de confianza) | Corregido (`PR #32`) |
| `P3-02`, `P3-03` | Texto "ejecutado"; registro de WebSocket y redirección de `/login` | `S0` (mensaje de la API, registro y redirección) y `E0a` (estado en base de datos e interfaz) | Cerrado |
| `R-ING-01`–`08` | Acoplamientos que un renombre parcial rompe sin que lo detecten `ruff` ni `mypy` | `E0i1`–`E0i4` (alcance de cada una) | Cerrado |

Encontrados durante `S0` y ausentes en la auditoría:

| Hallazgo | Fase | Estado |
|---|---|---|
| El mapa volvía a volar a la red cada vez que se refrescaba la lista de redes y deshacía lo que el usuario estaba viendo (visto como fallo intermitente de la E2E 18d) | `HorizonF1` | Cerrado, con prueba |
| Ocho pantallas y cinco rutas de la API suponían la red 1 o `cerete` si no se indicaba ninguna, también al registrar una orden de válvula | `HorizonF1` | Cerrado, con regla en `guardrails` |
| La barra decía "Sin alarmas" con "Todas las redes" sin haberlas consultado, y mostraba "Administrador" a cualquier usuario | `HorizonF1` | Cerrado |
| Datos ausentes que salían como `0` (impacto de una orden de válvula, bandas, lecturas) y límites de cloro y edad supuestos cuando la red no los tiene | `HorizonF1` | Cerrado, con regla en `guardrails` |
| 2 pruebas de `tests/test_f10a_standard_layout.py` rotas en `main` desde `bc168d5`, sin que nadie lo viera porque el CI no corre | `S0` | Cerrado |
| Una orden de telecontrol rechazada o aprobada volvía a "pendiente de aprobación" si su simulación terminaba después o se reentregaba | `S0` | Cerrado |
| Interbloqueo al borrar un plan de visita mientras termina su simulación (orden de bloqueo invertido) | `S0` | Cerrado |
| Los tableros `bi/` de Grafana leen vistas `mv_*` que **ninguna migración crea**: hoy no muestran nada | `E0c` (`0025_bi_views`) | Corregido (`PR #33`) |
| Las redes importadas antes de `S0` conservan `calidad_entrada = 1,0` inventado: no se distingue de un `1,0` real, así que no se corrige por migración; se corrige reimportando el modelo | `E0e` (la red de demostración se reimporta) y `E0d` (la red del operador entra limpia) | Abierto |

---

## 3. Decisiones R-DEC-01 a R-DEC-10 y confirmaciones técnicas previas

### 3.1 Decisiones estratégicas y de producto (`R-DEC-01` a `R-DEC-10`)
Fuente: [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md#L896-L910). Lo que dependa de una decisión abierta se ejecuta solo tras confirmarse la opción elegida (`SI R-DEC-xx = <opción>`).

| ID | Decisión | Estado | Opciones documentadas | Quién decide | Qué fases bloquea |
|---|---|---|---|---|---|
| `R-DEC-01` | Aprobar `AQUALITY_ROADMAP.md` (cubre F30 y el replanteamiento de producto) | **aprobada** *(usuario fusionó PR #16 `e9f8713`)* | Aprobar / cambios / otro análisis | El usuario | Desbloqueó `E2a` en adelante |
| `R-DEC-02` | Operador del piloto, red `.inp`/GIS real y convenio Ley 1581 | **abierta** *(sin operador al 22-dic-2026, confirmado por el usuario)* | Prestador piloto con macromedición y disposición a campaña de campo | El usuario + operador | `E0d` (`R-COMP-01`) y activación en piloto de `E1`–`E6` |
| `R-DEC-03` | Hardware y entorno del modelo local | **Decidido (2027-01-01, [ADR 0021](../adr/0021-arquitectura-modelo-y-privacidad.md)): equipo nuevo dedicado**, con espacio para GPU; no se compra nada antes de medir en `E3c`. Alquilar la máquina de pruebas necesita otra autorización | `servidor_operador_cpu` / `equipo_nuevo_dedicado` / `gpu_nvidia` | El usuario *(con análisis en `E3p`)* | `E3p`, `E3c`, `E6b` |
| `R-DEC-04` | Motor de series de tiempo en E4 | **abierta** | `pg_partman` (PostgreSQL puro) / `TimescaleDB` (requiere revisión legal TSL §2.2) | El usuario *(con análisis en `E4p` y medición E4)* | `E4p`, `E4b` |
| `R-DEC-05` | Modo de despliegue del piloto y producción | **abierta** | `servidor_operador` (sin Internet) / `nube` (o servidor gestionado con dominio) | El usuario y el operador | `E0d` (piloto), `E6p`, `E6b`, `E6c` |
| `R-DEC-06` | Proveedor de modelo en la nube opcional detrás de `SEU` | **Decidido (2027-01-01, [ADR 0021](../adr/0021-arquitectura-modelo-y-privacidad.md)): sigue apagada y sin proveedor** *(opcional; no bloquea ruta local)* | Cualquier proveedor que pase el banco `EVA` y ofrezca ZDR/acuerdo de datos (`R-CAT-07`) | El usuario *(con resultados de `EVA`)* | Solo activación opcional de `NUB` |
| `R-DEC-07` | Puntos de campo (`F17`), alcance normativo avalado y revisión jurídica Ley 1581 | **abierta** | Definido en red del piloto con ingeniero civil y asesor jurídico | Ingeniero del piloto + asesor + usuario | `E0d` (`F17` + 100 % aval) y `E5a` (cotejo oficial de normas) |
| `R-DEC-08` | Esquema de precios y comercialización | **abierta** | Por instancia / por suscriptores / entrada gratuita limitada | El usuario | Comercialización post-piloto (no bloquea fases técnicas) |
| `R-DEC-09` | Búsqueda manual de procesos SECOP II de referencia | **abierta** | Consulta manual en SECOP II (API bloqueada en spikes) | El usuario | `R-DEC-08` / memoria comercial |
| `R-DEC-10` | Destino de `frontend/aquality-landing` (`E0.7`) | **cerrada (2026-12-27): corregir** | `corregir` (retirar cifras y logos no medidos; sirve para buscar operador) / `retirar` | El usuario | `E0c` |

### 3.2 Confirmaciones técnicas previas de `11-HALLAZGOS.md` (`G-HAL-04`)

| Pregunta (`G-HAL-04`) | Cuándo se confirma | Opciones registradas | Impacto en las fases |
|---|---|---|---|
| `#1` Teselas por la API (`E0.3` opción B) vs. Martin con ticket HMAC (opción A) | **Decidido (2026-12-23): opción B**, teselas por la API; un solo control de permisos (ADR 0019 en `E0b`) | Opción B recomendada (reemplaza Martin en prod + ADR 0019) vs. Opción A | Define `E0b` |
| `#2` ¿Reautenticación también en `aval_reglas.revocar`? (`G-E0-40`) | **Decidido (2026-12-23): sí**, revocar pide reautenticación, como avalar | Agregar `reautenticar(..., accion="la revocación del aval")` vs. dejarlo para E5 | Afecta `E0a` |
| `#3` ¿Mantener `0022_bitacora_encadenada` en `E0a` o diferirla a `REG` (`E2a`)? | **Decidido (2026-12-23): sí**, `0022` se queda en `E0a` | Incluir `0022` en `E0a` (como diseña `03-E0`) vs. omitirla y encadenar solo `REG` | Afecta `E0a` |
| `#4` ¿Separar usuario de migraciones del usuario de aplicación (`G-E0-45`)? | **Decidido (2026-12-23): sí**, rol de aplicación sin `BYPASSRLS`, separado del de migraciones | Mantener `aquality_app` + `SET ROLE aquality_rls` vs. rol de app sin `BYPASSRLS` | Diseño en `E0c` (`ADR 0020`); se programa en `E0c2` |
| `#5` Firma legal en pie de página de landing (`G-E0-48`) | **Decidido (2026-12-27): `"Aquality S.A.S. (en constitución)"`**, sin NIT | `"Aquality S.A.S. (en constitución)"` vs. nombre anterior | Afecta `E0c` |
| `#6`–`#8` `libgomp1` en `Dockerfile.prod`, límite de 1 GB de `api` (+≈276 MB) y `ON DELETE RESTRICT` en tablas de evidencia | **Decidido (2026-12-28):** `#6` sin LightGBM ni `libgomp1`; `#7` una sola imagen y el límite sigue en 1 GB, medido sin comprimir; `#8` `ON DELETE RESTRICT` solo en la tabla nueva de corridas | `LightGBM` + `libgomp1` vs. `HistGradientBoosting`; subir límite CI vs. imagen sim; `RESTRICT` en `red_id` | Afecta `E1a` |
| `#10`–`#15` Huella SHA-256 de pesos en `EVA`, alcance de `SEU` sobre personal, guardia estricta, `auditar_proyecto` en E2, retención de preguntas y roles de `/asistente` | **Decidido (2027-01-01, [ADR 0021](../adr/0021-arquitectura-modelo-y-privacidad.md))**. `#13` ya está cumplida en el código desde `E2a` (`audit_project` es solo lectura) | Opciones y motivos en el ADR y en [`E3p_deliberacion.md`](../verificaciones/E3p_deliberacion.md) | Define `E2a` y `E3a`–`E3c` |
| `#16` Meses de retención de telemetría cruda (`7 días` actual vs. `13 meses`) y retiro de `limpiar_telemetria_raw` | En `E4p` | Confirmar meses con usuario e ingeniero + orden de eliminación | Define `E4a`–`E4b` |
| `#17`–`#19` Roles y texto `"Reportada como completada"` en `E5`; mapa base offline (`G-DES-14`), Grafana/Kuma y revisión legal TSL/AGPL/NVIDIA (`G-DES-18`) | En `E5b` y `E6p` | Opciones documentadas en `08-E5`, `09-E6` y `10-TRANSVERSAL` | Define `E5b` y `E6b` |

### 3.3 Qué avanza sin operador y qué no

| Tramo | ¿Necesita operador? | Qué lo detiene entonces |
|---|---|---|
| `S0` → `E0u` → `E0i1` → `E0p` → `E6a` | No | `G-HAL-04` #1–#4 (las responde el usuario en `E0p`) |
| `E0m` → `E0n` | No: red de demostración, siempre rotulada | Un ingeniero civil fija los criterios de reserva, prioridad y tolerancia |
| `E0i2`–`E0i4` → `E0a` → `E0b` | No | `G-HAL-04` #1–#4 |
| `E0c` → `E0c2` → `E0e` | No | Nada: el `ADR 0020` está aprobado |
| `E1a`–`E1c2`, `E2a`–`E2c` | No: datos sintéticos y públicos, siempre rotulados | Un ingeniero civil con matrícula para las muestras de `E2c` y las reglas de `E1b`, `E1c` y `E1c2` |
| `E3p`–`E3c` | No | `E3a`, `E3a2` y `E3b` usan un modelo de prueba: pueden empezar (ADR 0021 aceptado). `E3c` espera que el usuario autorice alquilar la máquina de pruebas |
| **`E0d` y `R-COMP-01`** | **Sí** | `R-DEC-02`, `R-DEC-05`, `R-DEC-07` |
| **`E4p` en adelante** (`E4`, `E5`, `E6p`–`E6c`) | **Sí** | Acuerdo OT, volumen real y modo de despliegue de un cliente concreto |

- **Tope sin operador: `E3c`.** Todo lo desarrollado hasta ahí está probado, pero **no validado en campo**: no se publica ninguna métrica de precisión ni se habla de piloto (`R-PRI-05`, roadmap `§9.2`).
- **El código nuevo ya nace en inglés (`E0i1`, `ADR 0018`), así que `E0i2`–`E0i4` traducen una sola vez lo anterior.** Van después de `E0n` y antes de `E0a` precisamente porque no hay operador: renombrar el esquema con un cliente en producción cuesta una ventana de mantenimiento y más riesgo. Si aparece un operador antes de empezar `E0i2`, la IA se detiene y pregunta si se pospone el renombre.
- **Si aparece un operador en cualquier momento:** se termina la fase en curso y se da prioridad a cerrar `E0a`–`E0e` y pasar a `E0d`. Las fases de `E1` en adelante esperan.
- **Trabajo del usuario en paralelo (no es código):**
  1. **Buscar operador (`R-DEC-02`), que es la ruta crítica del producto:** con el paquete de `E0e` y los tres tipos de carta de [`GUIA_CONVOCATORIAS.md`](../horizonte/GUIA_CONVOCATORIAS.md) `§2.3`.
  2. **Decidir la secuencia Fondo Emprender o constitución de la S.A.S. antes de constituir** (`GUIA_CONVOCATORIAS.md` `§1.2`): el orden puede cerrar una de las dos puertas.
  3. **Registrar el software ante la DNDA** (`GUIA_CONVOCATORIAS.md` `§2.1` y `§6.1`), antes de entregar documentos técnicos a terceros.
  4. **Conseguir un ingeniero civil con matrícula** que avale reglas y revise muestras: puede ser un aliado, no hace falta que sea del operador.
  5. **Destrabar GitHub Actions** (`§2.2` #7) y aprobar o devolver el `ADR 0020`.

---

## 4. Especificación de las fases nuevas

Cada subsección está dimensionada para ejecutarse en **un solo chat y un solo PR revisable**. Ninguna fase nueva empieza sin revisar si tiene compuertas o decisiones abiertas en `§3`. Las rutas que se crean en cada fase se indican explícitamente con **`(nuevo)`**; el resto existe en `main`. *(Nota operativa: a partir de **`E0i1`–`E0i4`**, todas las rutas de módulos, identificadores SQL, endpoints REST y herramientas citadas en `E0a`–`E6c` se actualizan en `guia-tecnica/` y en este plan según [`GLOSARIO_CODIGO_INGLES.md`](../arquitectura/README.md) manteniendo intacto el orden `0021`–`0036`)*.

---

### S0. Saneamiento previo de la auditoría *(hecha)*

- **Por qué:** la auditoría del 14-dic-2026 condicionó el inicio del plan a corregir una fuga entre organizaciones, un WebSocket sin revalidación, contadores y cifras fabricadas y tareas que nunca terminaban para el usuario. Renombrar el código (`E0i1`–`E0i4`) sobre esos defectos los habría escondido.
- **Qué `R-…` cumple:** `R-ETA-00`, `R-EST-03`, `R-AUT-04`, `R-PRI-02`, `R-PRI-05`.
- **Qué `G-…` sigue:** `G-CI-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance entregado:**
  1. **Aislamiento y sesiones:** bloqueos de acceso por organización (`P0-02`); `renovar` exige la organización activa (`P2-02`).
  2. **WebSocket de telecontrol (`P1-03`, `P3-03`):** `src/api/core/tiempo_real.py` *(nuevo)* comprueba sesión, contraseña inicial, rol y red al abrir y en cada envío, sin bloquear el servidor ni retener conexiones.
  3. **Telecontrol:** alertas reales (`P1-01`), aprobación y rechazo atómicos (`P2-01`), "Orden aprobada y registrada" (`P3-02`) y una orden cerrada ya no revive.
  4. **Tareas:** todas pasan por `encolar` (`P1-02`), sin errores internos en la respuesta (`P1-05`), con un cliente Redis por proceso y un solo registro del fallo (`P2-03`, `P2-07`).
  5. **"Sin datos" en vez de `0` (`P1-04`)** en el Centro de operaciones y en la calidad inicial importada.
  6. **Operación:** consulta de Grafana (`P1-06`), `CELERY_PRECALENTAR=0` en los *workers* que no simulan (`P2-04`) y purga del límite de `/health` (`P3-01`).
  7. **Pruebas:** `tests/test_s0_saneamiento.py` *(nuevo)*, Vitest nuevos y las 2 pruebas rotas en `main`.
- **Fuera de alcance:** migraciones, renombres al inglés y lo que `§2.4` asigna a otras fases.
- **Migraciones:** Ninguna (cabeza en `0020_presion_baja_alarma`).
- **"Hecho cuando":** `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` sin fallos; `npm run lint && npm run build && npm run test` sin fallos; SHA-256 de `epanet/modelos/*/red_activa.inp` intacto. La salida está en el PR.
- **Compuertas humanas:** el usuario revisa y fusiona el PR.

---

### E0p. Verificación integral post-M2 en la nube, línea base en frío y cierre de regresiones residuales

- **Por qué:** el hito `M2` (`PR #15`, `f9e802d`) se integró cuando GitHub Actions llevaba días sin arrancar por facturación (`PLAN_MAESTRO_HASTA_M2.md`), y quedaron mediciones pendientes (`R-MED-02`: confianza y cierre en frío con 4.981 nudos) además de dudas de forma (`R-CON-15`) y preguntas previas a E0 (`G-HAL-04` #1–#4). `S0` ya corrió la batería de backend y frontend; aquí se completa con E2E, humo, restauración y mediciones. Verificar primero toda la pila **en la nube** sobre `main` garantiza que no arrastramos regresiones antes de iniciar la estandarización al inglés (`E0i1`–`E0i4`) ni añadir migraciones nuevas, y evita agotar los 8 GB de RAM del PC.
- **Qué `R-…` cumple:** `R-ETA-00` (cierre de `E0.9`), `R-CON-15`, `R-MED-02`, `R-BRE-12`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-E0-29` y `G-E0-30` (N7) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-CI-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04` y `G-HAL-06` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. Correr **en la nube** la batería completa sobre `main` (`pytest tests/` con PostgreSQL 18 + PostGIS 3.6 + Valkey + workers Celery + SeaweedFS + Azurite; `ruff`; `mypy`; `Vitest`; `npm run build`; E2E con `frontend/aquality-web/e2e/contenedor.sh`; humo y `scripts/prueba_restauracion.sh`).
  2. Medir en frío en la nube el tiempo por etapas de `recalcular_confianza_task` y de `analizar_cierre` con `cerete_v9` / red sintética de 5.000 nudos (`[CONFIANZA] … etapas (s)` y `segundos_tarea`), memoria de contenedores (`docker stats`) y respuesta de la API durante el cálculo.
  3. **Si aparecen regresiones reales heredadas de `M2`:** corregir únicamente esos defectos puntuales con su prueba de regresión (sin introducir funcionalidad nueva de `E0a`+ ni renombres de `E0i1`+). Si todo está en verde, esta fase cierra con el informe de verificación.
  4. **Valores asumidos del importador (residual de `P1-04`, `§2.4`):** cuando el `.inp` no trae un diámetro, longitud o rugosidad válidos, declararlo en el informe previo de importación con la lista de elementos y el valor asumido, en vez de asumirlo en silencio. Prueba con un `.inp` sintético.
  5. **Medir el consumo de minutos de Actions** por corrida y dejarlo en el informe como insumo de `E6a` (el repositorio es privado y su cuota es limitada).
  6. Recoger del usuario las decisiones técnicas previas de `G-HAL-04`: `#1` teselas por API (opción B) vs. Martin con HMAC (opción A), `#2` reautenticación en `aval_reglas.revocar`, `#3` conservar `0022_bitacora_encadenada` en `E0a` o moverla a `E2a`, `#4` rol de app separado de migraciones, y revisar si el usuario aporta su documento local `SUGERENCIAS_MEJORA.md` (verificado ausente en `main`, en todas las ramas remotas de GitHub y en el historial de git) para incorporar sus puntos aplicables en `E0i1`.
- **Fuera de alcance:** estandarizar identificadores al inglés (`E0i1`–`E0i4`), crear migraciones `0021`–`0025`, implementar `E0.1`–`E0.8`, tomar capturas CARTO o editar video (se hacen en el PC dentro de `E0d`), o reescribir `PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`.
- **Archivos principales:**
  - `docs/verificaciones/<fecha>-m2-nube/INFORME.md` *(nuevo)*;
  - `docs/verificaciones/<fecha>-m2-f24d/INFORME.md` *(nuevo, si se completa la parte visual del PC en paralelo)*;
  - Solo los archivos concretos de código/pruebas afectados si aparece un defecto verificable en la corrida de `M2`.
- **Migraciones:** Ninguna (cabeza sigue en `0020_presion_baja_alarma`).
- **Pruebas:** suite completa existente (`tests/` completo, `Vitest`, `frontend/aquality-web/e2e/contenedor.sh`, `scripts/prueba_restauracion.sh`, verificación SHA-256 de `epanet/modelos/*/red_activa.inp`) ejecutada en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `APP_ENV=test PYTHONPATH=src:. pytest tests/` pasa con 0 fallos (con `PRUEBA_ALMACENES_OBLIGATORIO=1` y worker activo).
  2. `ruff check . && ruff format --check . && mypy` pasa con 0 errores.
  3. `cd frontend/aquality-web && npm run lint && npm run build && npm run test` pasa sin errores.
  4. `frontend/aquality-web/e2e/contenedor.sh` pasa la suite completa dos veces seguidas (el total vigente, sin reintentos).
  5. `scripts/humo_produccion.sh` y `scripts/prueba_restauracion.sh` pasan en entorno Docker de nube, dejando línea base medida en `docs/verificaciones/<fecha>-m2-nube/INFORME.md` *(nuevo)* y SHA-256 intacto de `red_activa.inp`.
  6. El importador declara los valores asumidos y la prueba lo demuestra.
  7. El usuario confirma por escrito las respuestas a `G-HAL-04` `#1`–`#4` antes de iniciar `E0i1` / `E0a`.
- **Compuertas humanas:** validación explícita del informe por el usuario y respuestas a `G-HAL-04` `#1`–`#4` (más `SUGERENCIAS_MEJORA.md` si decide aportarlo).
- **Riesgos:** que `pg_dump` del entorno sea 16 en lugar de 18 (mitigación: envoltorio con `postgis/postgis:18-3.6`, `§1.4`); que falte un worker Celery corriendo al ejecutar `test_f13_organizaciones` (`/health` 503, `G-HAL-03`).
- **Tamaño `[ESTIMACIÓN]`:** 0,3–0,6 semanas-persona (hasta 1 semana-persona si hubiera regresiones que corregir).

---

### E6a. Calidad continua (`F23`): CI liviano/pesado, acciones por SHA, regla `gitleaks` de modelos y objetivos `make ci-*`

- **Por qué:** el archivo `.github/workflows/ci.yml` actual mezcla trabajos rápidos y pesados o puede requerir actualización de `G-CI`: fijar acciones de GitHub por hash SHA verificado (`actionlint 1.7.12`), garantizar separación de CI liviano vs pesado conforme a `§1.3` (`ready_for_review` / etiqueta `ci-completo` / `workflow_dispatch`), incorporar la regla `gitleaks 8.30.1` `identificador-modelo-ia`, y añadir los objetivos `make ci-rapido` / `make ci-completo` en `Makefile` para que la misma batería reproducible corra en la nube cuando Actions esté pausado (`G-CI-09`). **Se ejecuta justo después de `E0p`:** `E0i2`–`E0i4` son los cambios más grandes del plan y necesitan un CI que funcione, y el repositorio privado tiene una cuota de minutos limitada. Conserva su ID para no romper las citas de la guía.
- **Qué `R-…` cumple:** `R-ETA-06` (F23), `R-CON-10`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-CI-01`–`G-CI-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E6-01`–`G-E6-05` en [`docs/horizonte/guia-tecnica/09-E6-DESPLIEGUE.md`](../horizonte/guia-tecnica/09-E6-DESPLIEGUE.md);
  - `G-VER-19`, `G-VER-20` (`actionlint 1.7.12`, `gitleaks 8.30.1`) en [`docs/horizonte/guia-tecnica/02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md).
- **Alcance:**
  1. **Regla `gitleaks` de modelos (`G-CI-06`):** añadir regla `identificador-modelo-ia` en `.gitleaks.toml` bloqueando familia+dígito (`R-PRI-06`), y verificar/reemplazar la referencia histórica de `.gitleaksignore` (`PLAN_MAESTRO.md:142` movida a `docs/archive/PLAN_MAESTRO_HASTA_M2.md:142`, confirmando por qué o retirándola si ya no procede).
  2. **Workflow `.github/workflows/ci.yml` (`G-CI-03`, `G-CI-07`, `G-CI-08`):** fijar todas las acciones `uses:` a SHA inmutables verificados (`actionlint 1.7.12`), separar claramente trabajos livianos (`calidad-python`, `pre-commit`, `frontend-tests`, `security-scan`) de pesados (`backend-tests`, `e2e`, `docker-validation` y, cuando exista en `E2c`, `ai-evaluation`, condicionados a `ready_for_review`, `push main`, `workflow_dispatch` o etiqueta `ci-completo`) y mantener `PIP_AUDIT_OPTS` / exclusiones justificadas.
  3. **Objetivos en `Makefile` (`G-CI-09`):** añadir `ci-rapido` y `ci-completo` reproducibles en entorno Linux de nube con Docker/PostgreSQL/Valkey para no depender exclusivamente de los minutos gratuitos de GitHub.
  4. **Actualización de `.pre-commit-config.yaml` (si existe/aplica):** validar hooks con `actionlint` y `gitleaks`.
  5. **Gastar menos minutos:** `concurrency` con `cancel-in-progress` en ramas, cachés de dependencias, omitir los pesados cuando un PR solo toca planes e informes de `docs/` (no `paths-ignore`: el escáner de secretos debe correr siempre) y la matriz doble (Valkey y Redis) solo en el CI pesado. Comparar con los minutos medidos en `E0p`.
- **Fuera de alcance:** empaquetado sin Internet (`E6b`), scripts de instalación (`E6b`), despliegue en nube pública (`E6c`).
- **Archivos principales:**
  - `.github/workflows/ci.yml`, `.gitleaks.toml`, `.gitleaksignore`, `Makefile`;
  - `tests/test_f10a_orden_estandar.py` *(solo verificación sin cambiar exclusiones indebidamente)*.
- **Migraciones:** Ninguna.
- **Pruebas:** `actionlint -verbose .github/workflows/ci.yml`, `gitleaks dir . --redact --no-banner` (incluyendo prueba en cadena temporal con patrón prohibido comprobando que la regla bloquea), y ejecución de `make ci-rapido` y `make ci-completo` en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Workflow sintácticamente limpio y acciones fijadas por SHA: `actionlint .github/workflows/ci.yml`.
  2. Escaneo `gitleaks` con regla `identificador-modelo-ia` activa devuelve 0 hallazgos en todo el repositorio: `gitleaks dir . --redact --no-banner`.
  3. Objetivos `make ci-rapido` y `make ci-completo` ejecutan de punta a punta en la nube sin errores.
  4. El informe del PR compara los minutos por corrida antes y después.
- **Compuertas humanas:** GitHub Actions habilitado por el usuario (`§2.2` #7) para verificar el resultado real; revisión de seguridad de los SHA de acciones elegidos y aprobación del PR por el usuario.
- **Riesgos:** que `gitleaks` produzca falsos positivos sobre hashes hexadecimales o nombres de normas (ajustar expresión con frontera `\b` exacta como `G-CI-06`); límites de tiempo/disco en runners públicos si `docker-validation` crece (mitigado midiendo imagen `api` < techo).
- **Tamaño `[ESTIMACIÓN]`:** 0,8–1,1 semanas-persona (1 PR).

---

### E0i1. ADR 0018 de código/esquema en inglés, glosario canónico `es → en`, actualización de `AGENTS.md` y adaptación de `guia-tecnica/`

- **Estado (`PR #23`):** hechos el `ADR 0018`, el glosario de términos, la regla en `AGENTS.md`, la comprobación automática (`scripts/guardrails.py`) y la tabla 1:1 de tablas, columnas, funciones, variables, particiones y rutas (`docs/arquitectura/GLOSARIO_ESQUEMA_INGLES.md`, comparada con la base por `tests/test_schema_glossary.py`). **Decisión sobre `guia-tecnica/`:** no se reescribe. Cita el código actual como evidencia, y ese código sigue en español hasta `E0i2`–`E0i4`; su índice remite al glosario, que fija los nombres futuros. El usuario aprobó el glosario.

- **Por qué:** el repositorio mezcla ~76 % de código y 100 % de esquema SQL en español (`ADR 0005`) con ~24 % heredado en inglés (`scenarios.py`, `calibration.py`, `telemetry_tasks.py`, `AlarmQueue.tsx`) y tareas híbridas en Spanglish (`simulate_red_task`, `simulate_all_redes_task`). Fijar primero el contrato único en un glosario canónico y adaptar `AGENTS.md` + `guia-tecnica/` impide mezclas, sinónimos inconsistentes y conflictos durante el renombre de BD, Python, API y Frontend (`E0i2`–`E0i4`).
- **Qué `R-…` cumple:** `R-ETA-00` (orden interno previo a `E0.1`), `R-CON-10`, `R-PRI-02`, `R-PRI-03`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-IND-01`–`G-IND-08` en [`docs/horizonte/guia-tecnica/00-INDICE.md`](../horizonte/guia-tecnica/00-INDICE.md);
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-E0-01`–`G-E0-48` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-HAL-01`–`G-HAL-07` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Redactar `docs/adr/0018-codigo-y-esquema-en-ingles.md` *(nuevo)*:** sustituir la convención de código/SQL de `ADR 0005` conservando intacto el archivo `docs/adr/0005-red-en-vez-de-municipio.md` con nota de vigencia (`Reemplazado por ADR 0018` para no romper `test_f10a_orden_estandar.py:333`). Definir la frontera estricta: código Python/TS, comentarios/docstrings, rutas REST/WS, claves JSON, herramientas MCP, variables de entorno y objetos SQL en **inglés estándar**; UI visible, PDFs, `title`/`detail`/errores por campo RFC 9457, valores regulatorios (`"Sin datos"`, `"Orden registrada"`, `"Reportada como completada"`) y documentación estratégica/operativa en **`es-CO`**. Fijar lectura dual de claves históricas en `signed_documents` para no invalidar ningún SHA-256 ya emitido (`ADR 0014`), y prohibir editar `0001`–`0020` ni `sql/legacy/`.
  2. **Crear `docs/arquitectura/GLOSARIO_CODIGO_INGLES.md` *(nuevo)*:** tabla única 1:1 sin sinónimos cubriendo tablas/columnas existentes y futuras (`organizaciones`→`organizations`, `redes`→`networks`, `red_id`→`network_id`, `nodos`→`nodes`, `tuberias`→`pipes`, `tanques`→`tanks`, `embalses`→`reservoirs`, `valvulas`→`valves`, `bombas`→`pumps`, `auditoria_*`→`audit_*`, `bitacora_accesos`→`access_logs`, `cuentas_servicio`→`service_accounts`, `documentos_firmados`→`signed_documents`, `aval_reglas`→`rule_endorsements`, `calibraciones`→`calibrations`, `planes_visita*`/`visitas`→`visit_plans*`/`field_visits`, `alertas`→`alerts`, `telemetria_*`→`telemetry_*`, `registro_agente`→`agent_ledger`, `borradores_agente`→`agent_drafts`, `normas_*`→`regulations_*`, `ordenes_trabajo`→`work_orders`), GUCs (`app.org_id`, `app.user_id`, `app.service_account_id`, `app.reauthenticated`, `app.agent_execution`), rutas REST (`/api/v1/networks`, `/api/v1/audits`, `/api/v1/signatures`, `/api/v1/visits`, `/api/v1/telemetry`, `/api/v1/calibrations`, `/api/v1/scenarios`, `/api/v1/alerts`, `/api/v1/users`, `/api/v1/reports`, `/api/v1/service-accounts`, `/api/v1/tiles`, `/api/v1/analytics`, `/api/v1/tools`, `/api/v1/assistant`, `/api/v1/drafts`, `/api/v1/regulations`, `/api/v1/work-orders`), herramientas `HER`/`MCP` (`simulate_network`, `analyze_shutdown`, `compute_confidence_band`, `audit_project`, `query_regulation`, `import_report`, `compare_field_data`, `telemetry_series`, `suggest_field_visits`, `verify_signature`, `compute_ipuf_balance`, `task_status`) y slugs ingleses de `0021`–`0036`.
  3. **Incorporar `SUGERENCIAS_MEJORA.md` (condicional):** si el usuario aporta su archivo local en `E0p`/`E0i1`, evaluar e integrar únicamente las mejoras de coherencia/arquitectura compatibles con `AQUALITY_ROADMAP.md`.
  4. **Cerrar en el glosario los nombres que el renombre no arrastra solo (auditoría `R-ING-02`, `R-ING-08`):** variables GUC (`app.organizacion_id`, `app.usuario_id`) y sufijos de partición (`_pdefecto`, `_pYYYY_MM`), con su nombre final o la decisión explícita de conservarlos; y el retiro de los alias `municipio` de F13 (`src/api/core/compat.py`, `target_municipio_id`) al cerrar `E0i4`.
  5. **Actualizar reglas de agentes y documentación técnica (`sin código aún`):** actualizar `AGENTS.md`, `.agents/rules/aquality.md` y `.agents/skills/aquality-backend-patterns/SKILL.md` (sin añadir carpetas nuevas bajo `.agents/`, cumpliendo `test_agents_solo_skills_y_reglas_vigentes`); adaptar los identificadores técnicos de `docs/horizonte/guia-tecnica/` (`00`–`11`), `PLAN_MAESTRO.md` (`E0a`–`E6c`) y `plan.yaml` al glosario canónico.
- **Fuera de alcance:** alterar archivos `.py`, `.ts`, `.tsx`, migraciones Alembic o SQL en `main` (`E0i2`–`E0i4`).
- **Archivos principales:**
  - `docs/adr/0018-codigo-y-esquema-en-ingles.md` *(nuevo)*, `docs/adr/0005-red-en-vez-de-municipio.md`, `docs/adr/README.md`;
  - `docs/arquitectura/GLOSARIO_CODIGO_INGLES.md` *(nuevo)*, `AGENTS.md`, `.agents/rules/aquality.md`, `.agents/skills/aquality-backend-patterns/SKILL.md`;
  - `docs/horizonte/guia-tecnica/*.md`, `docs/proximos-pasos/PLAN_MAESTRO.md`, `docs/proximos-pasos/plan.yaml`.
- **Migraciones:** Ninguna.
- **Pruebas:** validación de estructura del repo y enlaces (`test_f10a_orden_estandar.py`), `yaml.safe_load` sobre `plan.yaml`, `gitleaks` y revisión manual del glosario 1:1.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `ADR 0018` y `GLOSARIO_CODIGO_INGLES.md` aprobados sin sinónimos ambiguos ni términos faltantes para tablas/rutas de `E0`–`E6`.
  2. `AGENTS.md`, `.agents/` y `docs/horizonte/guia-tecnica/` (`00`–`11`) más `E0a`–`E6c` alineados al glosario, y `yaml.safe_load` de `plan.yaml` en verde.
  3. Reglas de repo intactas: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_f10a_standard_layout.py -q && gitleaks dir . --redact --no-banner`.
- **Compuertas humanas:** revisión y aprobación por el usuario de **`ADR 0018`** y de `GLOSARIO_CODIGO_INGLES.md` (y puntos de `SUGERENCIAS_MEJORA.md` si se aportó) antes de tocar BD o código en `E0i2`.
- **Riesgos:** ambigüedad entre dos traducciones posibles (p. ej. `bitacora` vs `access_logs` / `audit_logs`, mitigado fijando lista única cerrada en `GLOSARIO_CODIGO_INGLES.md`); romper invariantes documentales de `test_f09_alembic.py` / `test_f10a_orden_estandar.py` (verificadas antes de `E0i3`).
- **Tamaño `[ESTIMACIÓN]`:** 0,5–0,8 semanas-persona (1 PR documental).

---

### E0m. Modo contingencia: falla de bomba, captación o tubería, con sectores sin agua, horas de reserva, orden de restablecimiento y aviso a usuarios

- **Por qué:** es el problema que más sienten los usuarios de un acueducto como el de Cereté: se daña una bomba, la captación o una tubería y nadie sabe quién se queda sin agua, por cuánto tiempo ni qué responder. Hoy Aquality analiza cierres de tuberías, pero no fallas de bombas ni de captación, y no redacta avisos.
- **Qué `R-…` cumple:** `R-ETA-00`, `R-PRI-01`, `R-PRI-05`, `R-AUT-04`.
- **Alcance:**
  1. **Elegir la falla:** bomba, embalse o captación, tanque o tubería, con hora de inicio y duración estimada. Se simula sobre una copia del modelo; `red_activa.inp` no se toca.
  2. **Quién se queda sin agua y desde cuándo:** nodos y sectores por hora, reutilizando el motor de `cierre.py` y la clasificación por presión con las reglas vigentes.
  3. **Horas de reserva** de cada tanque según su nivel inicial y la demanda simulada. Sin nivel o volumen en el modelo, "Sin datos".
  4. **Orden de restablecimiento** calculado con un criterio fijo y visible, no con IA.
  5. **Aviso a usuarios** en español, listo para copiar, con sectores y horas. Lo publica una persona: Aquality no envía mensajes.
- **Fuera de alcance:** accionar equipos, enviar mensajes a usuarios, datos personales de suscriptores.
- **Migraciones:** Ninguna (el resultado vive en la tarea, como en los cierres).
- **Pruebas:** red sintética con respuesta conocida (bomba única, dos bombas en paralelo, tanque que se vacía), aislamiento A/B, roles, "Sin datos" y E2E del flujo completo.
- **Criterios "Hecho cuando":**
  1. En la red sintética, los nodos sin servicio y las horas de reserva coinciden con el cálculo a mano.
  2. Todo resultado dice que es simulado, con qué modelo y a qué hora.
- **Estado (`HorizonF3`):** hecho y probado; ver [`2026-12-23-e0m-contingencias.md`](../verificaciones/2026-12-23-e0m-contingencias.md). La reserva, la prioridad y el supuesto de consumo con poca presión esperan a un ingeniero civil.
- **Compuertas humanas:** un ingeniero civil confirma el criterio de reserva y el de prioridad. Mientras tanto, el orden se muestra como "criterio propuesto, sin aval".
- **Riesgos:** un modelo sin calibrar da horas engañosas (se muestra el nivel de confianza `N0`–`N3` junto al resultado).

---

### E0n. Pérdidas por tramo: comparar lo que entra y lo que sale entre macromedidores

- **Por qué:** el balance hídrico actual dice cuánta agua se pierde en toda la red, no dónde. Con macromedidores en la entrada y la salida de un tramo se sabe en cuál buscar la fuga.
- **Qué `R-…` cumple:** `R-ETA-00`, `R-PRI-01`, `R-PRI-05`.
- **Alcance:**
  1. **Definir tramos:** qué macromedidores entran y cuáles salen, comprobado contra la topología de la red.
  2. **Comparar:** entrada menos salida menos consumo del tramo por hora y por día. Si falta un medidor o una lectura, "Sin datos" para ese periodo; nunca se completa.
  3. **Mostrar** los tramos ordenados por pérdida en el mapa y en Balance, y avisar en el tablero de turno.
- **Fuera de alcance:** el indicador regulatorio `IPUF` y el caudal mínimo nocturno (`E1b`, `E1c2`), que se apoyan en estos tramos.
- **Migraciones:** `0020a_flow_zones` (tramos y sus medidores, con RLS y `downgrade()` real).
- **Pruebas:** series sintéticas con pérdida conocida, huecos y relojes desfasados; aislamiento A/B; `downgrade()` y `upgrade` sobre datos.
- **Criterios "Hecho cuando":**
  1. Con una pérdida sintética conocida, el tramo correcto queda primero y el valor coincide.
  2. Con un hueco de lecturas, el periodo dice "Sin datos".
- **Compuertas humanas:** un ingeniero civil fija la tolerancia (error de los medidores) por debajo de la cual una diferencia no es pérdida.
- **Riesgos:** sin macromedidores reales solo se demuestra con datos de prueba, siempre rotulados.
- **Estado (`HorizonF4`):** hecho y probado con lecturas de prueba; ver [`2026-12-24-e0n-perdidas-por-tramo.md`](../verificaciones/2026-12-24-e0n-perdidas-por-tramo.md). La tolerancia espera a un ingeniero civil.

---

### E0i2. Migración reversible del esquema PostgreSQL al inglés (`0020b_english_schema`) y consultas SQL `text()` / Grafana

- **Estado (`HorizonF5`):** hecha y probada; ver [`2026-12-26-e0i2-esquema-en-ingles.md`](../verificaciones/2026-12-26-e0i2-esquema-en-ingles.md). La revisión anterior es `0020a_flow_zones`, no `0020`. Fusionada en el PR #25.

- **Por qué:** el esquema vivo de PostgreSQL está en español (`redes`, `nodos`, `auditoria_*`, `bitacora_accesos`), lo que provoca fricción e inconsistencia contra el nuevo código en inglés. Renombrar todo el esquema en una sola migración reversible intermedia (`0020b_english_schema`, patrón exacto sin copia de filas de `0015_renombre_red.py`) preserva intacta la numeración `0021`–`0036` planeada en `00-INDICE.md` y no rompe datos ni SHA-256 existentes.
- **Qué `R-…` cumple:** `R-ETA-00` (orden previo a `0021`), `R-CON-10`, `R-EST-03.04`.
- **Qué `G-…` debe seguir:**
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-E0-41`–`G-E0-45` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-HAL-02` y `H-E4-04` (`downgrade()` real hasta `0014`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Migración `alembic/versions/0020b_english_schema.py` *(nuevo)* (`revision = "0020b_english_schema"`, 20 caracteres ≤ 32, `down_revision = "0020_presion_baja_alarma"`):**
     - Renombra sin copiar filas (siguiendo [`0015_renombre_red.py`](../../alembic/versions/0015_renombre_red.py)) todas las tablas base y particionadas (propagando a particiones), columnas, vistas, funciones SQL (`mvt_*`, presión y triggers), restricciones, índices, secuencias y políticas RLS conforme a `GLOSARIO_CODIGO_INGLES.md`;
     - Registra cada cambio en `aq_schema_renames_0020b` para que **`downgrade()`** restaure con exactitud `0020` y `TestMigracionF27b` siga bajando limpio hasta `0014_gestion_usuarios`;
     - Mantiene intactas las filas JSON históricas (`datos_render` / `reglas_snapshot`) para preservar 100 % de los SHA-256 existentes, y mantiene `roles` válidas (`admin`, `gerencia`, `ingeniero`, `operador` o equivalentes mapeados en `ADR 0018`).
  2. **Actualizar todas las consultas `text()` y scripts de esquema (`sin tocar rutas HTTP/JSON ni código TS aún`):** adaptar consultas SQL en `src/api/services/`, `src/api/core/` (`rls.py`, `bitacora.py`, etc.), `src/api/tasks/`, `src/scripts/` (`comparar_esquemas.py`, `inicializar_plataforma.py`, `migraciones.py`), `grafana/provisioning/**` y los tests que consultan tablas directamente (`test_f09_alembic.py`, `test_f13_organizaciones.py`, `test_f08_particionado.py`, etc.).
  3. **Acoplamientos que `ALTER … RENAME` no actualiza (auditoría `§5`), obligatorios en este PR:**
     - **`R-ING-01`:** los disparadores de `0016` reciben nombres de tablas y columnas como texto (`TG_ARGV`) y los usan en `EXECUTE format(...)`. Reemplazar la función y recrear los disparadores con los nombres nuevos, y los originales en `downgrade()`. La lista sale de `pg_trigger`, no de memoria.
     - **`R-ING-02`:** GUC y sufijos de partición cambian a la vez en las funciones SQL, `src/api/core/rls.py` y `src/api/services/particionado.py`. Un desajuste deja la RLS cerrada con 0 filas y sin error.
     - **`R-ING-03`:** las funciones MVT conservan con `AS` los nombres de capas y atributos que hoy consume MapLibre; esos nombres cambian en `E0i4`.
     - **`R-ING-04` (corregido):** las vistas `mv_*` **no existen todavía** en ninguna migración, así que aquí no se renombran: solo cambian las consultas de los tableros `general/`. Las vistas nacen en inglés en `E0c`.
     - **`R-ING-05`:** `to_regclass` e `information_schema` no fallan con un nombre viejo, devuelven "no existe". Revisar `src/scripts/respaldo.py`, `esquema_legado.py`, `migraciones.py` y `comparar_esquemas.py` (los servicios ya no los usan desde `S0`). Un respaldo anterior al renombre debe seguir restaurándose.
     - **`R-ING-06`:** sobre tablas con filas firmadas solo `RENAME` de catálogo, nunca `UPDATE`; los prefijos de objetos ya guardados (`auditoria/`, `reportes/`, `calibrados/`, `legado/modelos/`) no cambian.
     - Los textos SQL que hoy entregan sus columnas directamente como claves JSON llevan `AS <clave actual>` hasta `E0i4`.
  4. **Invariante de corte limpio:** las rutas HTTP externas, los payloads JSON y los nombres públicos de módulos/funciones Python permanecen estables en este PR para garantizar que **toda la suite backend + frontend/E2E pase 100 % sin tocar Next.js en paralelo**.
- **Fuera de alcance:** editar `alembic/versions/0001`..`0020` o `sql/legacy/`, renombrar módulos/clases/funciones Python (`E0i3`), cambiar rutas REST/claves JSON o frontend TypeScript (`E0i4`).
- **Archivos principales:**
  - `alembic/versions/0020b_english_schema.py` *(nuevo)*;
  - Módulos de `src/api/services/*.py`, `src/api/core/*.py`, `src/api/tasks/*.py`, `src/scripts/*.py` que contienen SQL `text()`;
  - `grafana/provisioning/datasources/**`, `grafana/provisioning/dashboards/**`, `tests/**` con SQL directo.
- **Migraciones:** `0020b_english_schema`.
- **Pruebas:** `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && alembic upgrade head`, `python -m scripts.compare_schemas --url-admin "$DATABASE_URL"` (legado estampado + `upgrade head` vs base limpia + `upgrade head`), `test_0020b_english_schema.py` *(nuevo)* verificando conservación de filas y SHA-256 de documentos firmados en ida y vuelta, un `INSERT` sin organización explícita por cada disparador de `R-ING-01`, mantenimiento de particiones y una tesela no vacía tras el renombre, y la restauración de un respaldo tomado en `0020`, más suite completa y E2E en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `0020b_english_schema` sube desde `0001` / `0020` y revierte exacto hasta `0014_gestion_usuarios` sin perder filas ni alterar SHA-256 de dictámenes: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_f09_alembic.py tests/test_f13_organizations.py -q && PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  2. Cero tablas o columnas en español activas tras `upgrade head` (con excepción explícita de claves históricas dentro de JSONB firmado).
  3. Regresión completa en la nube sin tocar frontend: `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** revisión del diff SQL de `0020b_english_schema.py` y aprobación del PR por el usuario.
- **Riesgos:** olvidar algún índice, secuencia, vista materializada, función `mvt_*` o política RLS con fragmento en español en `0020b` (mitigado con barrido automático del catálogo `pg_class`/`pg_attribute`/`pg_proc` en prueba dedicada); discrepancia en `comparar_esquemas.py` por nombres de semillas/tablas hardcodeados (actualizados en el mismo PR sin tocar `sql/legacy/`).
- **Tamaño `[ESTIMACIÓN]`:** 1,0–1,3 semanas-persona (1 PR).

---

### E0i3. Estandarización al inglés del código interno Python (`src/`, `scripts/`, `tests/`), tareas Celery, comentarios y docstrings

- **Estado (`HorizonF6`):** hecha y probada; ver [`2026-12-26-e0i3-codigo-python-en-ingles.md`](../verificaciones/2026-12-26-e0i3-codigo-python-en-ingles.md). Al actualizar una instalación, vaciar antes las colas: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md). Fusionada en el PR #26.

- **Por qué:** con el esquema de BD ya en inglés (`E0i2`), el backend Python aún mezcla módulos, funciones, variables, comentarios, docstrings y nombres de tareas/colas Celery en español y Spanglish (`src/api/services/aval_reglas.py`, `TareaRastreada`, `tasks.simulation_tasks.simulate_all_redes_task`, colas `simulacion_batch`/`auditoria`). Unificar todo el código Python interno elimina por completo la barrera de idioma antes de tocar contratos externos (`E0i4`).
- **Qué `R-…` cumple:** `R-ETA-00`, `R-CON-10`, `R-PRI-05`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-CI-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-01`–`G-HAL-07` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Módulos y símbolos Python (`src/`, `scripts/`):** renombrar archivos de módulos (`src/api/core/`, `services/`, `schemas/`, `routers/`, `tasks/`, `src/core/`, `src/scripts/`), clases, funciones, métodos, constantes, variables, comentarios y docstrings al inglés según `GLOSARIO_CODIGO_INGLES.md` (`ErrorDeDominio`→`DomainError`, `TareaRastreada`→`TrackedTask`, `AlmacenObjetos`→`ObjectStorage`, `migraciones.py`→`migrations.py`, `aval_reglas.py`→`rule_endorsements.py`, `bitacora.py`→`access_log.py`, etc.).
  2. **Tareas y colas Celery sin Spanglish:** renombrar tareas y colas Celery a inglés puro (`tasks.simulation_tasks.simulate_network_task`, `simulate_network_interactive`, `simulate_all_networks_task`; colas `default`, `simulation_batch`, `simulation_interactive`, `simulation`, `audit`, `ml`), actualizando `src/core/celery_app.py`, `docker-compose.yml`, `docker-compose.prod.yml`, `Makefile`, scripts de arranque y tests (`test_f10a_orden_estandar.py`).
     - **Corte atómico (auditoría `R-ING-07`):** `celery_app.py` (`LIMITES`, `TASK_ROUTES`, `beat_schedule`), los `name=` de las tareas, `--queues=` en ambos Compose y en `ci.yml`, y `test_f10a_orden_estandar.py` cambian en el mismo commit. Una prueba compara las colas de `TASK_ROUTES` con las de cada Compose: una cola sin consumidor deja tareas esperando para siempre. Las tareas encoladas antes de actualizar se vacían deteniendo los *workers* con la cola en cero; documentarlo en la guía de actualización.
     - **SQL fuera de los *routers* (auditoría `P2-05`):** mover a `services/` las consultas de `reportes.py`, `campo.py` y `tareas.py`, con una prueba que impida `text(` en `routers/`.
  3. **Mantener fronteras externas `es-CO` e invariantes:** conservar en `es-CO` los mensajes humanos de error RFC 9457 (`title`, `detail`, validaciones Pydantic), etiquetas en plantillas/PDFs, avisos `"Sin datos"`, cabeceras legales y actualizar `PLAN_MAESTRO.md` / `tests/test_f09_alembic.py` si migró el comando `scripts.migraciones` → `scripts.migrations`; actualizar las rutas HTTP/JSON **aún sin cambiar** en los routers FastAPI para aislar el cambio de contrato externo en `E0i4`.
  4. **Pruebas Python (`tests/`):** actualizar imports, nombres de módulos y tests en los ~71 archivos de `tests/` traduciendo identificadores y docstrings internos.
- **Fuera de alcance:** modificar rutas URL FastAPI (`/calibracion`, `/redes`, etc.) o claves JSON externas (`E0i4`), cambiar código TypeScript/Next.js (`E0i4`), modificar migraciones ya aplicadas (`0001`–`0020b`).
- **Archivos principales:**
  - `src/**/*.py`, `scripts/*.sh` y `scripts/*.py` que importan `scripts.*`;
  - `docker-compose.yml`, `docker-compose.prod.yml`, `Makefile`, `.github/workflows/ci.yml` *(si invocan `scripts.*` o colas Celery)*;
  - `tests/**/*.py`.
- **Migraciones:** Ninguna.
- **Pruebas:** `ruff check . && ruff format --check .`, `mypy`, `APP_ENV=test PYTHONPATH=src:. pytest tests/`, `scripts/humo_produccion.sh` y `frontend/aquality-web/e2e/contenedor.sh` en la nube (validando que las colas Celery nuevas procesan y que la UI existente sigue comunicándose sin fallos).
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `ruff check . && ruff format --check . && mypy` pasan con 0 errores en todo `src/` y `tests/`.
  2. `APP_ENV=test PYTHONPATH=src:. pytest tests/` pasa 100 % con workers ejecutando las nuevas colas y nombres de tarea Celery en inglés, y SHA-256 intacto en `epanet/modelos/*/red_activa.inp`.
  3. Textos humanos RFC 9457, PDFs y UI verificados en `es-CO` mediante `frontend/aquality-web/e2e/contenedor.sh` en la nube.
- **Compuertas humanas:** revisión de los nuevos nombres de tareas/colas en Compose y aprobación del PR por el usuario.
- **Riesgos:** renombre masivo rompiendo imports dinámicos en Celery (`autodiscover_tasks`, `task_routes`), scripts Docker (`run-migrations.sh`) o mocks con `monkeypatch` en tests (mitigado usando mapa de dependencias/AST + búsqueda `rg` exhaustiva de strings y ejecución completa en la nube).
- **Tamaño `[ESTIMACIÓN]`:** 1,2–1,6 semanas-persona (1 PR).

---

### E0i4. Estandarización al inglés de rutas/JSON de la API, código Frontend TypeScript/React y guardia automática anti-Spanglish

- **Estado (`HorizonF7`):** hecha, fusionada en el PR #28; ver [`2026-12-26-e0i4-api-y-frontend-en-ingles.md`](../verificaciones/2026-12-26-e0i4-api-y-frontend-en-ingles.md). Nombres viejos y nuevos: [`CORRESPONDENCIA_API_E0i4.md`](../arquitectura/CORRESPONDENCIA_API_E0i4.md). Al actualizar una instalación: [`GUIA_ACTUALIZACION.md`](../operacion/GUIA_ACTUALIZACION.md).
- **Para las fases siguientes:** la guardia rechaza todo nombre en español, también en archivos nuevos. Los archivos que las fases de abajo marcan como *(nuevo)* con nombre en español (`CampoReautenticacion.tsx`, `/asistente`, `src/api/services/analitica/`, columnas y claves JSON) se crean con su nombre en inglés del glosario.

- **Por qué:** tras limpiar esquema SQL (`E0i2`) y Python (`E0i3`), falta el corte coordinado backend–frontend: sustituir todas las rutas REST/WebSocket en español (`/redes`, `/visitas`, `/auditoria`, `/calibracion`, `/scada/control`), parámetros de query, claves JSON de Pydantic y todo el código interno de Next.js/React (`frontend/aquality-web/src/`: rutas de navegación, hooks, componentes, stores Zustand, comentarios JSDoc) por identificadores puros en inglés conforme a `GLOSARIO_CODIGO_INGLES.md`, instalando una guardia automatizada en CI que impida volver a introducir Spanglish.
- **Qué `R-…` cumple:** `R-ETA-00`, `R-CON-10`, `R-PRI-02`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-E0-08` (preservación visual, accesibilidad y CRLF) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-CI-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  0. **Primero, tipos (auditoría `P2-05`, `R-ING-08`):** reemplazar los 66 `any` de `frontend/aquality-web/src/` por tipos de respuesta explícitos, en un commit anterior al cambio de JSON. Con `any`, un campo renombrado compila y falla en pantalla.
  1. **Contrato HTTP/JSON en inglés (corte único backend + proxies + scripts):** migrar rutas y esquemas Pydantic en `src/api/routers/` y `src/api/schemas/` a los prefijos/claves del `GLOSARIO_CODIGO_INGLES.md`, conservando lectura dual en verificación de documentos ya firmados para mantener válidos sus SHA-256 (`ADR 0014`), y actualizando `Caddyfile`, `scripts/humo_produccion.sh`, `src/api/core/compat.py` (retirando los alias `municipio` según lo decidido en `ADR 0018`), y cambiando a la vez las capas y atributos de las teselas en las funciones MVT, `martin/config.yaml` y `styles.ts` (`R-ING-03`; las funciones se actualizan con una revisión propia, `0020c_mvt_english`).
  2. **Frontend TypeScript/React (`frontend/aquality-web/src/`, preservando CRLF con `file`):** estandarizar carpetas App Router (`src/app/(platform)/...` si aplica al contrato o mapeo de URLs), `src/features/**`, `src/hooks/**`, `src/lib/**`, interfaces TypeScript, props, variables y comentarios al inglés, **manteniendo 100 % en `es-CO` todos los textos visibles, etiquetas ARIA, títulos, fechas/números de `src/lib/format.ts` y mensajes al usuario**, además de `src/lib/storage/*` y pruebas `e2e/`.
  3. **Guardia automática anti-Spanglish (`tests/test_english_code_standard.py` *(nuevo)*):** prueba AST/léxica en la suite que impide introducir identificadores nuevos de módulos, funciones, clases o endpoints con mezcla español/inglés o nombres de dominio en español fuera de la lista explícita de literales `es-CO` / compatibilidad SHA-256.
- **Fuera de alcance:** nuevas funcionalidades de `E0a`–`E0c` (`bitacora` inmutable, teselas por API, cuentas `aqs_`), cambios en `DESIGN.md` o textos `es-CO` visibles para usuarios.
- **Archivos principales:**
  - `src/api/routers/*.py`, `src/api/schemas/*.py`, `Caddyfile`, `scripts/humo_produccion.sh`;
  - `frontend/aquality-web/src/**/*.{ts,tsx}`, `frontend/aquality-web/e2e/**`;
  - `tests/test_english_code_standard.py` *(nuevo)* y suites `tests/test_*.py` que consumen rutas HTTP/JSON.
- **Migraciones:** `0020c_mvt_english` (solo `CREATE OR REPLACE` de las funciones MVT con los nombres de capas y atributos en inglés; `down_revision = "0020b_english_schema"`, `downgrade()` real).
- **Pruebas:** mapa con nodos, tuberías y válvulas visibles en E2E (un atributo MVT mal renombrado deja el mapa en blanco sin error), `tests/test_english_code_standard.py`, `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/`, `npm run lint && npm run build && npm run test` (Vitest), `frontend/aquality-web/e2e/contenedor.sh` con `axe` WCAG 2.2 AA y `scripts/humo_produccion.sh` en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. API REST/WS, esquemas Pydantic y frontend TS/TSX 100 % alineados al glosario en inglés manteniendo textos/errores/PDFs visibles en `es-CO` y SHA-256 de dictámenes firmados intactos: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_english_code_standard.py tests/ -q`.
  2. Frontend compila y pasa pruebas unitarias, E2E y accesibilidad sin pérdida de CRLF: `cd frontend/aquality-web && npm run lint && npm run build && npm run test` y `frontend/aquality-web/e2e/contenedor.sh`.
  3. Puerta integral limpia en la nube antes de abrir `E0a`: `ruff check . && ruff format --check . && mypy && gitleaks dir . --redact --no-banner && scripts/humo_produccion.sh`.
- **Compuertas humanas:** verificación visual ligera en navegador de rutas/textos en español intactos y aprobación del PR por el usuario.
- **Riesgos:** rotura de contratos entre hooks React y Pydantic JSON por renombrar asimétricamente campos anidados (mitigado validando `openapi.json` + clientes TypeScript + E2E completo en un solo PR atómico); conversión accidental CRLF→LF en archivos `frontend/aquality-web/` (comprobado con `git ls-files --eol`).
- **Tamaño `[ESTIMACIÓN]`:** 1,2–1,6 semanas-persona (1 PR).

---

### E0a. Bitácora inmutable y encadenada, reautenticación en calibración/telecontrol y `"Orden registrada"`

- **Por qué:** cierra tres brechas críticas de integridad y responsabilidad humana antes del piloto (`R-BRE-03`, `R-BRE-04`, `R-BRE-08`, `R-CON-04`, `R-CON-08`): hoy la bitácora se puede borrar/alterar, aprobar calibración o telecontrol no exige contraseña, y telecontrol guarda y muestra el estado `ejecutado` sin actuar sobre ningún equipo (`S0` ya corrigió el mensaje de la API: "Orden aprobada y registrada"). *(Tras `E0i1`–`E0i4`, esta fase implementa las tablas/rutas usando el glosario canónico en inglés manteniendo la secuencia `0021`–`0023`).*
- **Qué `R-…` cumple:** `R-ETA-00` (`E0.1`, `E0.2`, `E0.4`), `R-EST-03.01`, `R-EST-03.02`, `R-EST-03.03`, `R-AUT-02.02`, `R-AUT-02.03`, `R-AUT-02.04`, `R-PRI-02`.
- **Qué `G-…` debe seguir:**
  - `G-E0-20`, `G-E0-21`, `G-E0-23`, `G-E0-31`, `G-E0-32`, `G-E0-33`, `G-E0-36`, `G-E0-40`, `G-E0-41`, `G-E0-05`, `G-E0-06`, `G-E0-08` (puntos 1–3) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **`0021_immutable_access_log` (`G-E0-21`, `G-E0-31`):** crear tabla `aq_rls_permissions` (`access_logs` `{SELECT,INSERT}`, `organizations` `{SELECT}`), reescribir `aq_grant_rls()` para respetarla en cada arranque (`migrations.py`), y crear disparadores `BEFORE UPDATE OR DELETE` y `BEFORE TRUNCATE` en `access_logs` con la única excepción del `SET NULL` de `user_id` por borrado de usuario (`pg_trigger_depth() > 1`). Ajustar limpieza en `tests/test_f07_backups.py`, `tests/test_f10a_services.py` y `tests/test_s0_cleanup.py`, que hoy borran filas de la bitácora.
  2. **`0022_chained_access_log` (`G-HAL-04` #3, decidido: se queda en `E0a`):** añadir `chain_position`, `previous_fingerprint`, `row_fingerprint`, `aq_access_log_fingerprint` (sin `user_id`), disparador `BEFORE INSERT`, función `aq_verify_access_logs()` y relleno ordenado. En vez del `pg_advisory_xact_lock` de la guía, una tabla de una fila (`aq_access_log_head`) guarda la última posición: ordena las escrituras y, además, delata que se borren las últimas filas.
  3. **Reautenticación (`G-E0-20`, `G-E0-36`):** extender `signature.reauthenticate` con parámetro `action` (manteniendo contador Redis compartido `aq:firma:fallos:{user_id}`); exigir `password` obligatorio en `POST /api/v1/calibrations/{id}/approve` (antes de `approve_calibration`) y `POST /api/v1/scada/control/commands/{id}/approve`, con registro `succeeded=False` en `access_logs` y 403/429 sin cerrar sesión.
     - **`G-HAL-04` #2, decidido: revocar un aval también:** añadir `password` y `reauthenticate(..., action="la revocación del aval")` a `rule_endorsements.revoke` y `POST /api/v1/signatures/rules/endorsement/{id}/revoke` (`src/api/routers/signatures.py`).
  4. **`"Orden registrada"` (`0023_recorded_order`, `G-E0-23`, `G-E0-33`):** migrar `'ejecutado'` → `'orden_registrada'`, `executed_at` → `recorded_at` y agregar `approved_by`; actualizar `remote_control.py` (incluido `FINAL_STATUSES`), `scada_tasks.py`, `scada_control.py` y WebSocket (`"Orden registrada"`, cero ocurrencias de `ejecutad`).
  5. **Frontend (`G-E0-08`, conservando CRLF):** crear componente compartido `ReauthenticationField.tsx` *(nuevo)*; integrarlo en `CalibrationPanel.tsx`, `useCalibrations.ts`, `ValveControl.tsx`, `ControlPanel.tsx` y `useRemoteControl.ts` (diálogo explícito, botón `"Aprobar y registrar orden"`, cero cadenas `"ejecutad"`), y opcionalmente unificar en `SignatureDocuments.tsx`, `RuleEndorsement.tsx` e `ImpactOnExisting.tsx`.
- **Fuera de alcance:** teselas por API o Martin (`E0b`), `statement_timeout` (`E0b`), cuentas de servicio (`E0c`), vistas BI (`E0c`), landing (`E0c`).
- **Archivos principales:**
  - `alembic/versions/0021_immutable_access_log.py` *(nuevo)*, `0022_chained_access_log.py` *(nuevo)*, `0023_recorded_order.py` *(nuevo)*;
  - `src/api/services/signature.py`, `calibration.py`, `remote_control.py`, `rule_endorsements.py` *(si `#2`)*;
  - `src/api/schemas/calibration.py`, `remote_control.py`; `src/api/routers/calibration.py`, `scada_control.py`, `signatures.py` *(si `#2`)*;
  - `src/api/core/access_log.py`;
  - `frontend/aquality-web/src/components/auth/ReauthenticationField.tsx` *(nuevo)*; `features/calibrations/CalibrationPanel.tsx`, `hooks/useCalibrations.ts`, `features/remote-control/ValveControl.tsx`, `ControlPanel.tsx`, `hooks/useRemoteControl.ts`.
- **Migraciones:** `0021_immutable_access_log`, `0022_chained_access_log`, `0023_recorded_order`.
- **Pruebas:** `tests/test_e0a_reauthentication.py` *(nuevo)*, `tests/test_e0a_access_log.py` *(nuevo)*, `tests/test_e0a_remote_control_text.py` *(nuevo)*, `tests/test_e0a_revisions.py` *(nuevo: ID ≤ 32 caracteres, ida y vuelta con datos)*, ajustes en `test_f10a_services.py`, `test_s0_cleanup.py`, `test_week1_api_real_data.py`, `test_week2_approval.py`, `test_f07_backups.py` y `frontend/aquality-web/e2e/aquality.spec.ts` (E2E 15 con `E2E_APROBAR_CALIBRACION=1`), más Vitest en `ReauthenticationField`, calibración y telecontrol. Todas corridas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Calibración y telecontrol exigen reautenticación (`422` sin clave, `403` clave errada, `429` al 5.º fallo), bitácora rechaza `UPDATE`/`DELETE`/`TRUNCATE` y conserva `SET NULL`, y respuestas de telecontrol no contienen `ejecutad`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0a_reauthentication.py tests/test_e0a_access_log.py tests/test_e0a_remote_control_text.py tests/test_e0a_revisions.py -q`.
  2. Migraciones reversibles y esquema idéntico: `PYTHONPATH=src:. alembic downgrade 0020c_mvt_english && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  3. Frontend sin `"ejecutad"` y pruebas verdes: `rg -n "ejecutad" frontend/aquality-web/src/features/remote-control frontend/aquality-web/src/hooks/useRemoteControl.ts` (vacío) y `cd frontend/aquality-web && npm run lint && npm run build && npm run test`.
  4. Regresión completa en la nube: `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** decisión previa sobre `G-HAL-04` `#2` y `#3` (recogida en `E0p`) y revisión/aprobación del PR por el usuario.
- **Riesgos:** que `pg_dump` + `restore.sh` interactúe con disparadores de `0022` si se incluye la cadena (verificar con `test_f07_backups.py` y `pg_dump` 18); olvidar el contador compartido `aq:firma:fallos:{uid}`; regresiones de CRLF en frontend.
- **Tamaño `[ESTIMACIÓN]`:** 1,3–1,6 semanas-persona (1 PR).

---

### E0b. Teselas vectoriales con RLS y `statement_timeout` por servicio

- **Por qué:** actualmente Martin conecta con el dueño del esquema (superusuario `BYPASSRLS`) y publica el puerto `3100` en `127.0.0.1` contra el ADR 0016; además las sesiones SQLAlchemy carecen de `statement_timeout`, exponiendo el pool a consultas bloqueadas (`R-EST-03.04`, `R-EST-03.07`, `R-BRE-11`, `G-E0-45`).
- **Qué `R-…` cumple:** `R-ETA-00` (`E0.3`, `E0.6a`), `R-EST-03.04`, `R-EST-03.07`, `R-BRE-11`.
- **Qué `G-…` debe seguir:**
  - `G-E0-22`, `G-E0-25`, `G-E0-09`, `G-E0-10`, `G-E0-43`, `G-E0-45`, `G-E0-46` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **Quitar publicación del puerto de Martin** en `docker-compose.prod.yml` (en ambas opciones de `G-HAL-04` `#1`).
  2. **Teselas bajo RLS real (`G-E0-22`, según respuesta a `G-HAL-04` #1):**
     - **SI `G-HAL-04 #1 = Opción B (teselas por la API, recomendada)`:** crear `src/api/routers/tiles.py` *(nuevo)* (`GET /api/v1/tiles/{fuente}/{z}/{x}/{y}`, lista blanca `teselas.FUNCIONES`, validación `z` 0–22 y `x,y`, `teselas.autorizar` + RLS en sesión, `Cache-Control: private`); reescribir `Caddyfile` (`/tiles/*` → `/api/v1/tiles{path}` sin `forward_auth`); retirar servicio `martin` de `docker-compose.prod.yml` (conservándolo solo en `docker-compose.yml` de desarrollo si ayuda a depurar); redactar `docs/adr/0019-teselas-por-la-api.md` *(nuevo)* reemplazando `0004` en producción; actualizar `docs/horizonte/ROADMAP_EVOLUCION.md` §0 y `tests/test_f13_organizations.py` / `scripts/humo_produccion.sh`.
     - **SI `G-HAL-04 #1 = Opción A (Martin con rol sin BYPASSRLS + ticket HMAC)`:** diseñar en un spike previo `pgcrypto` el rol `aquality_martin` y el ticket HMAC antes de codificar (`[NO VERIFICADO]` en la guía; la IA se detiene a validar el spike).
  3. **`statement_timeout` por servicio (`G-E0-25`, `G-E0-46`):** leer `DB_STATEMENT_TIMEOUT_MS` en `src/core/config.py` y pasarlo en `connect_args={"options": f"-c statement_timeout={ms}"}` de `src/api/core/database.py` (no `ALTER ROLE`, porque no aplica tras `set_config('role', ...)`), traducir SQLSTATE `57014` (`QueryCanceled`) a 503 claro, configurar `30000` en `api` y `0` (o techo alto) en workers de simulación/calibración en `docker-compose.prod.yml` y `.env.example`.
  4. **Endurecimiento de despliegue antes del piloto (auditoría `P2-03`, `P3-01`):** la auditoría lo ubicaba en `E6`, pero el piloto llega antes.
     - Contraseña de Valkey (`requirepass` desde el `.env`, `REDIS_URL` con credencial en API, *workers* y *beat*, comprobación de salud incluida). `scripts/humo_produccion.sh` comprueba que sin contraseña se rechaza.
     - `--forwarded-allow-ips` de `Dockerfile.prod` limitado a la red interna de Caddy en vez de `*`: hoy, quien alcance el puerto de la API puede falsificar su IP y evadir los límites por IP. Prueba con `X-Forwarded-For` falso.
- **Fuera de alcance:** separación de superusuario de migraciones vs. rol de app (`G-HAL-04` `#4`: aprobada; su diseño va en `E0c` y se programa en `E0c2`), cuentas de servicio (`E0c`), vistas BI (`E0c`).
- **Archivos principales:**
  - `src/api/routers/tiles.py` *(nuevo si Opción B)*, `src/api/services/tiles.py`, `src/api/main.py`;
  - `src/core/config.py`, `src/api/core/database.py`, `src/api/core/problems.py`;
  - `Caddyfile`, `Dockerfile.prod`, `docker-compose.prod.yml`, `.env.example`, `scripts/humo_produccion.sh`, `docs/horizonte/ROADMAP_EVOLUCION.md`;
  - `docs/adr/0019-teselas-por-la-api.md` *(nuevo si Opción B)* y `docs/adr/README.md`;
  - `tests/test_e0b_tiles.py`, `tests/test_e0b_statement_timeout.py` y `tests/test_e0b_hardening.py` *(nuevos)*.
- **Migraciones:** Ninguna.
- **Pruebas:** `tests/test_e0b_tiles.py` (sesión de la org A que pide `?network=` u `?org=` de B → `403`; con la autorización desactivada en la prueba, `200` con `0` bytes; org B recibe MVT; sin sesión → `401`), `tests/test_e0b_statement_timeout.py` (`pg_sleep` cortado en modos sistema y organización, y `SET LOCAL statement_timeout = 0` funcional), `tests/test_f01_deployment.py`, `tests/test_f13_organizations.py` y `frontend/aquality-web/e2e/contenedor.sh` (capas mapa `18a`–`18d` y humo). En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Teselas aisladas por RLS y timeout operativo por conexión: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0b_tiles.py tests/test_e0b_statement_timeout.py tests/test_e0b_hardening.py tests/test_f13_organizations.py -q`.
  2. Composición y humo sin puertos de Martin expuestos: `make compose-config` y `scripts/humo_produccion.sh` sobre `docker-compose.prod.yml` en la nube.
  3. E2E y calidad completa: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `frontend/aquality-web/e2e/contenedor.sh`.
  4. Valkey rechaza conexiones sin contraseña y una IP falsificada no cambia la IP registrada en la bitácora.
- **Compuertas humanas:** decisión `G-HAL-04 #1` (y `#4` si aplica) y aprobación del `ADR 0019` + PR por el usuario.
- **Riesgos:** carga adicional sobre el pool de conexiones SQLAlchemy (`20 + 10`) y *threadpool* de FastAPI con paneos rápidos (mitigado con `Cache-Control: private` + parámetro `v=teselas_version` + `statement_timeout` 30 s + medición en `M3`).
- **Tamaño `[ESTIMACIÓN]`:** 1,0 semana-persona (1 PR).

---

### E0c. Cuentas de servicio por organización (`aqs_`), vistas BI en Alembic y honestidad en landing

- **Estado (`HorizonF10`, PR #33):** en curso; ver [`2026-12-27-e0c-cuentas-reportes-y-pagina-publica.md`](../verificaciones/2026-12-27-e0c-cuentas-reportes-y-pagina-publica.md). El código quedó con nombres en inglés (`ADR 0018`): donde el alcance dice `cuentas_servicio`, `requiere_cuenta_servicio` o `usuario_o_cuenta`, en el código es `service_accounts`, `authenticate` y `user_or_service_account`.
- **Por qué:** se requieren identidades máquina no humanas con RLS para telemetría y MCP (`R-EST-03.06`), las vistas BI estaban rotas fuera de Alembic y usaban credenciales fijas/principales (`R-EST-02.16`, `G-E0-44`), y `frontend/aquality-landing` contiene cifras, logos externos y enlaces falsos que violan `R-PRI-05` (`R-BRE-10`).
- **Qué `R-…` cumple:** `R-ETA-00` (`E0.6b`, `E0.7`, `E0.8`), `R-EST-03.06`, `R-EST-04.03`, `R-BRE-07`, `R-BRE-10`, `R-PRI-05`, `R-DEC-10`.
- **Qué `G-…` debe seguir:**
  - `G-E0-26`, `G-E0-27`, `G-E0-28`, `G-E0-34`, `G-E0-35`, `G-E0-37`, `G-E0-43`, `G-E0-44`, `G-E0-47`, `G-E0-08` (punto 4), `G-E0-10` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-HAL-02` (`H-E5-03` fijar GUC `app.cuenta_servicio_id` en `requiere_cuenta_servicio` y `rls.py`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Cuentas de servicio (`0024_service_accounts`, `G-E0-26`, `G-E0-34`, `G-E0-37`):** tabla `cuentas_servicio` (prefijo `"aqs_"`, SHA-256, alcances `{telemetria:escribir, herramientas:leer, herramientas:calcular}`, CHECK revocación con `coalesce(length(btrim(motivo_revocacion)), 0) >= 5`, RLS + disparador sin `DELETE`), fila `{SELECT,INSERT,UPDATE}` en `aq_permisos_rls`; módulo `src/api/core/service_accounts.py` *(nuevo)* que fija `rls.de_organizacion(org, None)` **y** la GUC `app.cuenta_servicio_id` (`H-E5-03`), limitador Redis `aq:servicio:fallos:ip:{ip}` (20 fallos / 15 min → 429); bitácora con parámetro opcional `organizacion_id` y eventos nuevos; routers/esquemas `POST/GET/revocar` en `/api/v1/service-accounts` (solo `admin`, con `reautenticar`); sección de UI en `(platform)/users` *(opcional o diferible si lo aprueba `G-E0-08`)*; y soporte `usuario_o_cuenta` inicial en `POST /api/v1/telemetry/ingestion` si ya se habilita o dejando la función exportada lista para `E4a`.
  2. **Vistas BI en Alembic (`0025_bi_views`, `G-E0-28`, `G-E0-35`, `G-E0-44`):** crear las 6 vistas materializadas `mv_*` contra el esquema real (`created_at`, `periodo_ano`, `pct_muestras_no_cumplen` sin "IRCA" ni `riesgo_score`), `ALTER FUNCTION presion_minima_red(integer) SET search_path = public, pg_temp`, rol `grafana_bi` (`NOLOGIN` en migración, `statement_timeout = '5s'`, política `aq_bi_lectura` en 5 columnas de `redes`), activación en `initialize_platform.py` con `GRAFANA_BI_PASSWORD`, datasource `grafana/provisioning/datasources/bi-postgres.yml` leyendo `${GRAFANA_BI_PASSWORD}` y ajuste de tableros (`$__red_id`, columnas nuevas; quitar el filtro `general/` de `test_p106_las_consultas_de_grafana_son_sql_valido` en `tests/test_s0_cleanup.py`, para que también valide los tableros `bi/`) más ajuste documentado de `test_las_vistas_usan_los_permisos_de_quien_consulta` en `tests/test_f13_organizations.py` para exigir que ninguna vista materializada sea legible por `aquality_rls` (`G-E0-43`).
     - **Grafana sin el dueño de la base (auditoría `P1-06`):** las fuentes `general` conectan hoy como `${POSTGRES_USER}`, que se salta la RLS y puede escribir. Pasan al mismo rol de solo lectura. Grafana ve todas las organizaciones: es una herramienta de quien opera la instalación y no se entrega a clientes (`SECURITY.md` `§2.3`).
  3. **Landing (`E0.7`, `R-DEC-10`, `G-E0-27`):**
     - **`R-DEC-10 = corregir` (decidido):** L1–L17 aplicados; además salen las capturas viejas, que mostraban cifras inventadas con el nombre de un municipio, y el formulario que no enviaba nada. `scripts/guardrails.py` impide que esas frases vuelvan.
  4. **Usuario de la aplicación separado del dueño (`G-HAL-04` `#4`, `G-E0-45`): solo el diseño**, en el [ADR 0020](../adr/0020-usuario-de-la-aplicacion.md). Se programa en `E0c2`.
- **Fuera de alcance:** programar el `ADR 0020` (`E0c2`), firma del convenio Ley 1581 con el operador (`E0d`), campaña `F17` (`E0d`), analítica `E1`, pruebas `EVA`.
- **Archivos principales:**
  - `alembic/versions/0024_service_accounts.py` *(nuevo)*, `0025_bi_views.py` *(nuevo)*;
  - `src/api/core/service_accounts.py` *(nuevo)*, `src/api/core/rls.py`, `src/api/core/access_log.py`;
  - `src/api/schemas/service_accounts.py` *(nuevo)*, `src/api/routers/service_accounts.py` *(nuevo)*, `src/api/main.py`, `src/scripts/initialize_platform.py`;
  - `grafana/provisioning/datasources/bi-postgres.yml`, tableros `grafana/`, `.env.example`, `docker-compose.prod.yml`;
  - `frontend/aquality-landing/**`, `scripts/guardrails.py`, `docs/adr/0020-usuario-de-la-aplicacion.md` *(nuevo)*;
  - `tests/test_e0c_service_accounts.py` *(nuevo)*, `tests/test_e0c_bi.py` *(nuevo)*, `tests/test_f13_organizations.py`.
- **Migraciones:** `0024_service_accounts`, `0025_bi_views`.
- **Pruebas:** `tests/test_e0c_service_accounts.py` (`aqs_` hash-only, RLS A/B, 401/403/429, revocación y `app.cuenta_servicio_id`), `tests/test_e0c_bi.py` (`REFRESH CONCURRENTLY`, permisos `grafana_bi`, corte a 5 s, bloqueo a `aquality_rls`), `tests/test_f09_alembic.py`, `tests/test_f13_organizations.py` (incluido `TestMigracionF27b`), más grep de cifras en `frontend/aquality-landing`. En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Cuentas de servicio y vistas BI aisladas y probadas: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0c_service_accounts.py tests/test_e0c_bi.py tests/test_f13_organizations.py -q`.
  2. Cadena `0001..0025` ida y vuelta y equivalente al esquema legado: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  3. Landing sin cifras no medidas : `rg -nE "[0-9]+ ?%|[0-9]+(\.[0-9]+)?M|< ?1 ?hr|qatium" frontend/aquality-landing/src` (vacío), `python scripts/guardrails.py` y revisión manual L1–L17 (`G-E0-27`).
  4. Puerta completa en la nube: `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` + `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** aprobación del PR por el usuario.
- **Riesgos:** `aq_otorgar_rls()` en arranque devolviendo permisos a tablas si faltan filas en `aq_permisos_rls`; `grafana_bi` leyendo todas las organizaciones mientras no exista filtrado multiorganización en Grafana (`G-E0-15`); rotación de credenciales en Grafana (`M3`).
- **Tamaño `[ESTIMACIÓN]`:** 1,5–1,8 semanas-persona (1 PR).

---

### E0c2. Usuario de la aplicación separado del dueño de la base

- **Por qué:** la API, los *workers* y el `init` entran a PostgreSQL con el dueño, que es superusuario. La RLS funciona porque cada transacción cambia de rol, pero quien lograra ejecutar SQL propio en la API podría volver al dueño y tener todo el servidor, incluido el registro de accesos (`G-HAL-04` `#4`, `G-E0-45`).
- **Qué `R-…` cumple:** `R-ETA-00`, `R-EST-03.04`, `R-BRE-04`.
- **Qué `G-…` debe seguir:** `G-E0-45` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md), con el diseño del [ADR 0020](../adr/0020-usuario-de-la-aplicacion.md).
- **Alcance (opción A del ADR, aprobada):**
  1. Roles `aquality_app_login` (entra, sin permisos propios) y `aquality_system` (modo sistema, sin `BYPASSRLS`), con sus políticas y permisos. `rls.apply()` usa `aquality_system` en vez del dueño.
  2. Particiones, vistas de reportes y tablas temporales sin depender del dueño. La aplicación no puede cambiar el esquema ni rehacer `access_logs`.
  3. `APP_DB_PASSWORD` obligatoria; la contraseña del dueño queda solo en `postgres` y en el `init`.
  4. Respaldo, restauración y `scripts/rotate-secrets.sh`, que antes no cambiaba la contraseña dentro de PostgreSQL.
- **Fuera de alcance:** la opción B del ADR (un usuario para la API y otro para los *workers*). Se revisa **antes de tener varios clientes en un mismo servidor**.
- **Migraciones:** `0025a_app_role`.
- **Pruebas:** las 11 de la sección 8 del ADR 0020. En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. La suite completa pasa con la API y los *workers* reales entrando como `aquality_app_login`.
  2. Ese usuario no puede cambiar el esquema, quitar disparadores, editar `access_logs` ni pasar al dueño.
  3. Compose de producción: instalación nueva, actualización desde `E0c` con tareas en espera, respaldo, restauración en un servidor sin roles y vuelta atrás.
- **Compuertas humanas:** el usuario ya aprobó el `ADR 0020`; falta el PR.
- **Riesgos:** una tarea que dependa del dueño sin que se sepa (se mitiga corriendo primero la suite con el usuario nuevo); dejar a todos sin ingreso si falta un permiso (se mitiga con la vuelta atrás, `GUIA_ACTUALIZACION.md` sección 10.5).
- **Tamaño `[ESTIMACIÓN]`:** 1 semana-persona (1 PR).

---

### E0u. Lanzador de módulos "Tablero de turno" e íconos propios de la plataforma

- **Por qué:** el lanzador usaba íconos genéricos y no decía qué módulo necesitaba atención.
- **Decisión del usuario:** propuesta 4, rediseñada para que quepa mejor sin dejar de ocupar toda la pantalla.
- **Qué `R-…` cumple:** `R-ETA-00`, `R-PRI-05`. **Qué `G-…` sigue:** `G-E0-08` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md) y [`DESIGN.md`](../../DESIGN.md).
- **Qué quedó hecho (`HorizonF1`):**
  1. 18 íconos propios (`components/icons/moduleIcons.tsx`) cuyo acento se enciende con el estado del módulo.
  2. Tablero a pantalla completa (`ModuleLauncher.tsx`, `AttentionPanel.tsx`, catálogo `modules.ts`): fichas sin huecos, buscador, teclado y panel "Requiere atención" con lo más grave primero; cada tarjeta se despliega para ver hasta cinco pendientes con su red, su valor y su hora.
  3. `GET /api/v1/modules/attention` (`module_attention.py`): solo lectura, bajo RLS y por rol, con 2 s de límite por módulo. Un módulo que no se pudo consultar se dice; no se da por sano.
- **Migraciones:** Ninguna.
- **Pruebas:** `tests/test_module_attention.py`, Vitest del lanzador, `axe` y regresión visual en E2E.
- **Pendiente para otra fase:** buscar activos (tuberías, nodos) desde el tablero; hoy busca módulos.

---

### E0e. Ensayo de puesta en marcha sin operador: servidor HTTPS, red de demostración, línea base y paquete para el operador

- **Por qué:** sin operador (`R-DEC-02` abierta), `E0d` no puede empezar. Pero buena parte de su riesgo es técnico y se puede quitar antes: instalar en un servidor limpio, respaldar, restaurar, leer el QR desde un teléfono y medir. Además, un operador decide más fácil si ve algo funcionando y sabe exactamente qué se le pide.
- **Qué `R-…` cumple:** `R-ETA-00` (criterio 1, en ensayo), `R-EST-04.02`, `R-MED-02`, `R-BRE-12`, `R-PRI-05`. **No cumple ni sustituye `R-COMP-01`.**
- **Qué `G-…` debe seguir:** `G-E0-29`, `G-E0-30` (`N1`, `N7`) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **Instalación desde cero siguiendo solo la guía de producción**, en una máquina limpia. Cada paso que falte o falle se corrige en la guía o en los scripts.
     - **SI el usuario aporta un servidor y un dominio:** Caddy con HTTPS público, QR leído desde un teléfono y contraseñas propias.
     - **SI no los aporta:** todo en una máquina de nube desechable con certificado interno; el QR queda pendiente para `E0d`.
  2. **Red de demostración reimportada** con el importador corregido (`§2.4`) y rotulada como "red de demostración" en cada pantalla y documento.
  3. **Recorrido completo** por rol: importar, auditar, simular un cierre, preparar una visita, registrar mediciones de prueba, calibrar, aprobar con contraseña y generar un dictamen **sin firma profesional real**.
  4. **Línea base técnica:** cierre, banda de confianza, auditoría, memoria, teselas con varios usuarios, y tiempo de respaldo y de restauración. Son mediciones del *software*, no precisión hidráulica.
  5. **Paquete para el operador** en `docs/piloto/` *(nuevo)*: qué recibe, qué debe aportar (`.inp` o GIS, macromedición, puntos de campo, responsable), cronograma de la campaña `F17`, borrador del convenio de datos (Ley 1581) marcado **"requiere revisión jurídica"** y lista de verificación de `R-COMP-01`. Sin cifras no medidas, clientes ni cartas inventadas.
- **Fuera de alcance:** datos de un operador, avales y firmas reales, cualquier afirmación de precisión o de "piloto".
- **Archivos principales:** `docs/verificaciones/<fecha>-ensayo/INFORME.md` *(nuevo)*, `docs/piloto/` *(nuevo)*, guías de `docs/operacion/` y los scripts que fallen.
- **Migraciones:** Ninguna.
- **Pruebas:** `scripts/humo_produccion.sh`, `scripts/prueba_restauracion.sh`, E2E contra el servidor de ensayo.
- **Criterios "Hecho cuando":**
  1. Instalación limpia y humo verde siguiendo solo la guía: `BASE_URL=https://<ensayo> scripts/humo_produccion.sh`.
  2. Respaldo restaurado en otra máquina con los mismos conteos y huellas: `scripts/prueba_restauracion.sh`.
  3. Informe con la línea base y la lista de lo que solo un operador puede cerrar.
  4. El usuario revisa el paquete para el operador.
- **Compuertas humanas:** el usuario decide si paga servidor y dominio para el ensayo; un abogado revisa el borrador del convenio antes de usarlo.
- **Riesgos:** tomar el ensayo por un piloto (por eso se rotula y no toca `R-COMP-01`); costo del servidor si se deja encendido.
- **Tamaño `[ESTIMACIÓN]`:** 0,6–1,0 semanas-persona (1 PR).

---

### E0d. Hito M3, puesta en marcha del piloto con campaña real (`F17`) y compuerta `R-COMP-01` *(operativa, no es código de producto)*

- **Por qué:** valida todo el código `E0`, ya ensayado sin operador en `E0e`, en el entorno real del piloto (servidor del operador o servidor de Aquality con dominio), ejecuta la campaña real de campo (`F17`, sin datos inventados) y verifica cada requisito de `R-COMP-01` antes de habilitar cualquier etapa posterior (`E1`–`E6`).
- **Qué `R-…` cumple:** `R-ETA-00` (salidas e "Hecho cuando" 1–8), `R-COMP-01`, `R-DEC-02`, `R-DEC-05`, `R-DEC-07`, `R-EST-04`, `R-MED-02`, `R-MER-04.07`.
- **Qué `G-…` debe seguir:**
  - `G-E0-29`, `G-E0-30` (`N1`–`N9`), `G-E0-38` (`R-COMP-01`) y `G-E0-14` (`H5`, `H7`) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **Punto de partida:** informe de `E0e` sin defectos abiertos y `M2c` cerrado (`§5`).
  2. **Despliegue de piloto (`R-DEC-02`, `R-DEC-05`):**
     - **SI `R-DEC-05 = servidor_operador`:** levantar pila sin exposición externa no deseada, HTTPS corporativo o interno (acuerdo de acceso de soporte según convenio `N5`).
     - **SI `R-DEC-05 = nube` / servidor con dominio:** dominio público DNS, Caddy con HTTPS ACME, respaldo cifrado `age` hacia destino externo.
  3. **Cuentas, reglas y campaña real (`F17`):** 0 cuentas de demostración en la organización piloto, ≥ 1 cuenta real por rol usado; 100 % de las reglas activas avaladas con firma profesional (incluida `R-67d1dbf676d2`, `R-EST-04.05`); lectura del QR desde teléfono (`R-EST-04.02`); carga del modelo `.inp`/GIS real del operador, puntos de campo (`R-DEC-07`), calibración aprobada con contraseña (`E0a`) y MAE real documentado, dejando sectores en `N3` respaldados por mediciones.
  4. **Línea base `M3` y acta:** medir cierre, banda de confianza, auditoría, memoria y latencia de teselas por API bajo carga en el servidor (`N7`, `R-BRE-12`); archivar contrato de transmisión Ley 1581 y acta de aceptación del piloto **fuera del repositorio**; redactar el informe en `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)*.
- **Fuera de alcance:** cambios de esquema Alembic, funciones de analítica `E1` activadas en producción, conectores SCADA (`E4`), instalación de modelo de lenguaje (`E3`).
- **Archivos principales:**
  - `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)*; `docs/proximos-pasos/PLAN_MAESTRO.md` y `plan.yaml` (actualización de estado tras compuerta).
- **Migraciones:** Ninguna.
- **Pruebas:** humo HTTPS (`BASE_URL=https://<dominio> make humo`), verificación de QR en teléfono, consulta SQL de cuentas demo (`0`) y cobertura de avales (`100 %`), y simulacro `scripts/prueba_restauracion.sh` en entorno de pruebas.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. HTTPS y humo verde en servidor del piloto: `BASE_URL=https://<dominio> scripts/humo_produccion.sh`.
  2. Organización piloto sin cuentas de demostración y 100 % reglas activas avaladas (consulta de auditoría documentada en informe `N2`/`N3`).
  3. Calibración sobre red del operador aprobada con reautenticación, MAE real medido y nudos en `N3` (`N4`).
  4. Convenio Ley 1581 y acta escrita del operador archivados fuera del repositorio (`N5`, `N6`).
  5. Informe `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)* completo con línea base `N7`.
- **Compuertas humanas:** decisiones `R-DEC-02`, `R-DEC-05`, `R-DEC-07`; firma profesional de avales; firma de convenio Ley 1581; acta firmada del operador; aprobación explícita del usuario de la compuerta **`R-COMP-01`**.
- **Riesgos:** demora del operador en firmar convenio Ley 1581 o ejecutar campaña de manómetros (`F17`), falta de macromedición, restricciones de presupuesto del servidor.
- **Tamaño `[ESTIMACIÓN]`:** 0,5 semanas-persona de cierre técnico + tiempo de gestión y campo del operador.

---

### E1a. Pronóstico de demanda liviano por organización y retiro de N-HiTS del camino principal (`F14`)

- **Por qué:** N-HiTS dependía de PyTorch (~2 GB), estaba roto en la imagen `api` (`503` en `GET /api/v1/kpis/demand-forecast`) y mezcla series sin aislamiento estricto de red (`R-BRE-06`, `R-SOB-01`). Se sustituye por pronóstico horario estadístico y de árboles por red dentro del contexto RLS de su organización.
- **Qué `R-…` cumple:** `R-ETA-01` (F14, "Hecho cuando" 1 y 5), `R-SOB-01`, `R-BRE-06`, `R-PRI-01`, `R-PRI-04`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-20`, `G-E1-24`, `G-E1-25`, `G-E1-05` (`0026`), `G-E1-06`, `G-E1-07`, `G-E1-09`, `G-E1-10`, `G-E1-13` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-01`–`G-ANA-06`, `G-ANA-12` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04` #6–#8 y `H-E1-01`, `H-E1-04`, `H-E1-06`, `H-E1-07` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Dependencias y tamaño de imagen (`G-E1-04`, `G-E1-10`, `H-E1-06`, `G-HAL-04` #6–#7):** añadir rangos en `requirements-sim.txt` (`statsforecast>=2.1.1,<2.2`, `mlforecast>=1.1.0,<1.2`, `utilsforecast>=0.2.17,<0.3`, `holidays>=0.109,<0.110`, y `scikit-learn>=1.9.1,<2` por `HistGradientBoostingRegressor`; sin LightGBM ni `libgomp1`, `#6`). Regenerar `requirements-api.lock`, `requirements-worker-ml.lock`, `requirements-dev.lock` con `scripts/bloquear_dependencias.sh`. Medir imagen `api` frente a 1 GB antes del PR (`H-E1-07`): sin comprimir pasa de 719 a 973 MB en disco; el CI medía el tamaño comprimido (216 MB) y ahora mide el real contra el mismo límite (`#7`).
  2. **Migración `0026_forecast_runs` (`G-E1-05`):** tabla `forecast_runs` (`data_source='telemetria'`, `beats_baseline`, métricas de validación, `versions`, `task_id`), `demand_forecasts.run_id`, fila `{SELECT,INSERT}` en `aq_rls_permissions` para los dos roles, RLS `aq_isolation` por `network_id` y `aq_system`, `ON DELETE RESTRICT` hacia `networks` (`#8`), `downgrade()` completo hasta `0025a_app_role`.
  3. **Servicio, tareas y retiro de N-HiTS (`G-E1-20`, `G-E1-24`, `G-E1-25`):** paquete `src/api/services/analytics/forecast.py` *(nuevo)* (`SeasonalNaive(24)`, `SeasonalNaive(168)`, `MSTL([24,168])`, `MLForecast`, validación cruzada 7 ventanas × 24 h, `MIN_FORECAST_HOURS = 672` en `ai_telemetry.py`, festivos Colombia sin red); tareas `schedule_forecasts` y `forecast_network` en `src/api/tasks/analytics_tasks.py` *(nuevo)* sobre cola **`simulation_batch`** (nunca `ml`) bajo `ANALYTICS_ENABLED=false` por defecto; quitar `train-nhits` de `ML_BEAT_TASKS`; convertir `GET /api/v1/kpis/demand-forecast` en lectura síncrona de tabla.
  4. **Endpoints y CI:** `GET /api/v1/analytics/forecast`, `GET /forecast/runs`, `POST /forecast/execute` (`src/api/routers/analytics.py` y `src/api/schemas/analytics.py` *(nuevos)*); adaptar `tests/test_f01_deployment.py`, `test_ai.py`, `test_f05_honest_ai.py`, `test_phase6.py`, `test_phase7.py`.
- **Fuera de alcance:** caudal nocturno/CUSUM (`E1b`), calibración de rugosidad (`E1c`), balance IPUF (`E1c2`), pantallas web nuevas de E1 (`E1c2`).
- **Archivos principales:**
  - `requirements-sim.txt`, locks, `Dockerfile.prod` *(limpieza)*, `.env.example`, `docker-compose.prod.yml`, `.github/workflows/ci.yml`;
  - `alembic/versions/0026_forecast_runs.py` *(nuevo)*;
  - `src/core/config.py`, `src/core/celery_app.py`, `src/api/main.py`;
  - `src/api/services/analytics/__init__.py` *(nuevo)*, `forecast.py` *(nuevo)*, `src/api/services/ai_telemetry.py`;
  - `src/api/tasks/analytics_tasks.py` *(nuevo)*, `src/api/schemas/analytics.py` *(nuevo)*, `src/api/routers/analytics.py` *(nuevo)*, `src/api/routers/kpis.py`;
  - `tests/test_e1_forecast.py` *(nuevo)*, `tests/test_e1_isolation.py` *(nuevo)*, `tests/test_e1_migrations.py` *(nuevo)*, `tests/test_f01_deployment.py`.
- **Migraciones:** `0026_forecast_runs`.
- **Pruebas:** `tests/test_e1_forecast.py`, `tests/test_e1_isolation.py` (A/B estricto: ninguna serie de org B entra al ajuste de org A), `tests/test_e1_migrations.py` (`aq_grant_rls()` y reversión) y pruebas ajustadas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Pronóstico corre sin PyTorch, publica `beats_baseline` y el error de validación frente a `SeasonalNaive(168)`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_forecast.py tests/test_f01_deployment.py -q`.
  2. Aislamiento total por organización/red y permisos inmutables tras `aq_grant_rls()`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_isolation.py tests/test_e1_migrations.py tests/test_f13_organizations.py -q`.
  3. Imagen `api` importa analítica y falla al importar `torch` respetando techo acordado: `docker compose -f docker-compose.prod.yml build api` + `docker run --rm aquality/api:... python -c "import statsforecast, mlforecast, holidays"`.
  4. Suite, migraciones y calidad en verde en la nube: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `PYTHONPATH=src:. alembic downgrade 0025a_app_role && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** `G-HAL-04` `#6`–`#8` cerradas el 2026-12-28; compuerta `R-COMP-01` (`E0d`) antes de poner `ANALYTICS_ENABLED=true` en el piloto; aprobación del PR por el usuario.
- **Riesgos:** la imagen `api` queda en 973 MB, a unos 27 MB del límite de 1 GB (`pyarrow` es lo que más pesa): los ≈39 MB que suma `E2a` no caben, así que antes de `E2a` hay que decidir cómo bajarla; un sensor con huecos en sus últimos 28 días no tiene pronóstico, porque los huecos no se rellenan; series reales menores a 28 días (672 h) en el piloto (muestran `sin_telemetria`, sin inventar datos).
- **Tamaño `[ESTIMACIÓN]`:** 1,4–1,8 semanas-persona (1 PR).

---

### E1b. Detección de anomalías por residuo modelo–medición y caudal mínimo nocturno con CUSUM (`F15`)

- **Por qué:** antes de esta fase, STUMPY corría solo sobre `ml` apagado, `aggregate_fuse_telemetry` usaba un umbral fijo de `15 %` en el código y el "CMN" se calculaba sobre demanda simulada en vez de series nocturnas medidas (`H-ANA-08`, `R-ETA-01`).
- **Qué `R-…` cumple:** `R-ETA-01` (F15, "Hecho cuando" 2 y 5), `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-21`, `G-E1-05` (`0027`), `G-E1-06`, `G-E1-07`, `G-E1-13` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-07`, `G-ANA-08` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Migración `0027_leak_detection` (`G-E1-05`):** ampliar `anomaly_detections` (`method` CHECK `cusum_residuo`/`cusum_mnf`/`matrix_profile`, `parameters`, `evidence`); crear `night_flows` (`UNIQUE (network_id, node_id, night)`, RLS); rehacer los CHECK de `alerts` añadiendo `origin='analitica'` y los tipos `caudal_nocturno_alto`, `residuo_persistente`; sembrar 6 reglas operativas (`scenario='operacion'`, `pendiente_revision_ingeniero`): `CUSUM_K`, `CUSUM_H`, `CUSUM_H_RESIDUO`, `MNF_VENTANA`, `MNF_HORAS_MIN`, `DESVIACION_TELEMETRIA_PCT`.
  2. **Servicios y tareas (`G-E1-21`):** crear `detection.py`, `cusum.py`, `rules.py` y `runs.py` en `src/api/services/analytics/` *(nuevos)* (MNF nocturno idempotente, residuo emparejado con `date_bin('1 hour', …)`, línea base de 56 días con mediana + 1,4826·MAD, CUSUM unilateral leyendo reglas de `audit_rules` sin valores quemados); generar una alerta abierta como máximo por `(red, sensor, tipo)` con `origin='analitica'` y `detail` estructurado (método, regla y su versión, parámetros, línea base, ventana y primera fecha sobre el límite); actualizar `src/api/tasks/telemetry_tasks.py` para leer `DESVIACION_TELEMETRIA_PCT`, y añadir `schedule_detections` y `detect_network` en `analytics_tasks.py` (cola `simulation_batch`).
  3. **Endpoints y rutas:** `GET /api/v1/analytics/night-flow` y `GET /api/v1/analytics/detections` en `src/api/routers/analytics.py`; actualizar `origin`/`type` en `src/api/routers/alerts.py` y `src/api/services/visits.py` (`H-E1-09`).
- **Fuera de alcance:** ejecución de flujo `workflow_dispatch` de BattLeDIM real hasta confirmar licencia/sumas en Zenodo (`G-E1-27`, `[NO VERIFICADO]`), calibración de rugosidad (`E1c`), balance IPUF (`E1c2`), pantallas web nuevas (`E1c2`).
- **Archivos principales:**
  - `alembic/versions/0027_leak_detection.py` *(nuevo)*;
  - `src/api/services/analytics/detection.py`, `cusum.py`, `rules.py`, `runs.py` *(nuevos)*;
  - `src/api/tasks/analytics_tasks.py`, `src/api/tasks/telemetry_tasks.py`;
  - `src/api/routers/analytics.py`, `alerts.py`; `src/api/schemas/analytics.py`; `src/api/services/alerts.py`, `visits.py`, `overview.py`, `module_attention.py`; `frontend/aquality-web/src/hooks/useActiveAlerts.ts`;
  - `tests/test_e1_detection.py` *(nuevo)*, `tests/test_e1_isolation.py`, `tests/test_e1_migrations.py`.
- **Migraciones:** `0027_leak_detection`.
- **Pruebas:** `tests/test_e1_detection.py` (fuga sintética de prueba 2 L/s sobre 40 L/s detectada en ≤ 5 días por residuo y ≤ 25 días por MNF; 0 falsas alarmas en 365 noches de control; idempotencia MNF; alertas con evidencia y bloqueo sin reglas activas) y regresión RLS/esquemas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Fuga sintética de prueba detectada con CUSUM sin valores fijos en código: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_detection.py -q`.
  2. Aislamiento, alertas válidas y reversibilidad: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_isolation.py tests/test_e1_migrations.py tests/test_f13_organizations.py -q`.
  3. Regresión y lint en verde: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `PYTHONPATH=src:. alembic downgrade 0026_forecast_runs && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** validación por el ingeniero civil de los parámetros `CUSUM_K`, `CUSUM_H`, `CUSUM_H_RESIDUO`, `MNF_VENTANA`, `MNF_HORAS_MIN` y confirmación de vínculo a visitas (`G-E1-04`, `G-HAL-05`); aprobación del PR por el usuario.
- **Riesgos:** series nocturnas inexistentes o con pocos días; falsos positivos sin ajustar `k`/`h` con el ingeniero del piloto. Medido con 500 series sintéticas: falsas alarmas en un año, 0,2 % en el caudal nocturno (`CUSUM_H = 5`) y 7,0 % en la diferencia con el modelo (`CUSUM_H_RESIDUO = 10`); si el error dura varios días, esta sube a entre 30 % y 59 %: medirla con datos del operador antes de encenderla ([informe](../verificaciones/2026-12-29-e1b-posibles-fugas.md)).
- **Tamaño `[ESTIMACIÓN]`:** 1,0–1,2 semanas-persona (1 PR).

---

### E1c. Calibración de rugosidad por grupos (`F16`) y su pantalla

- **Por qué:** la calibración de demanda solo escala demandas y nunca ajusta la rugosidad (requisito técnico de modelo calibrado, Art. 57 Res. 0330).
- **Qué `R-…` cumple:** `R-ETA-01` (F16, "Hecho cuando" 3), `R-CON-16`, `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-22`, `G-E1-05` (`0028`), `G-E1-06`–`G-E1-08`, `G-E1-13` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Migración `0028_roughness_calibration` (`G-E1-05`):** columnas `type`, `base_calibration_id`, `holdout_mae`, `holdout_pairs` y `evaluation` en `calibrations`; tabla `calibration_roughness_groups` con RLS (`{SELECT,INSERT}`); reglas `RUGOSIDAD_FACTOR`, `RUGOSIDAD_C_HW` y `RUIDO_MANOMETRO`, pendientes de revisión del ingeniero.
  2. **Servicio y tarea (`G-E1-22`):** `roughness.py` (cálculo) y `roughness_runs.py` (solicitud, ejecución y lectura) en `src/api/services/analytics/` *(nuevos)*: grupos por material, década y diámetro; separación por punto de medición con semilla fija; sensibilidad e identificabilidad frente al ruido del manómetro; Powell sobre EPANET, solo Hazen-Williams. Tarea `run_roughness_pipeline` en `src/api/tasks/calibration.py` (cola `simulation_interactive`).
  3. **API y pantalla:** `POST /api/v1/calibrations/{id}/roughness` y `GET /api/v1/calibrations/{id}/groups`; aprobación con el flujo actual y contraseña (`E0a`); en `CalibrationPanel.tsx`, aviso de que la de demanda solo escala demandas (`R-CON-16`), botón, tabla de grupos y error de los tres modelos en ajuste y en reservadas.
- **Fuera de alcance:** balance IPUF, umbrales IANC y las demás pantallas de `E1` (`E1c2`).
- **Archivos principales:**
  - `alembic/versions/0028_roughness_calibration.py` *(nuevo)*;
  - `src/api/services/analytics/roughness.py`, `roughness_runs.py` *(nuevos)*, `rules.py`; `src/epanet/toolkit_network.py` *(nuevo)*;
  - `src/api/tasks/calibration.py`, `maintenance_tasks.py`; `src/api/services/calibration.py`, `confidence.py`, `module_attention.py`; `src/api/routers/calibration.py`; `src/api/schemas/calibration.py`;
  - `frontend/aquality-web/src/features/calibrations/RoughnessSection.tsx` *(nuevo)*, `CalibrationPanel.tsx`; `hooks/useCalibrations.ts`;
  - `tests/test_e1_roughness.py` *(nuevo)*, `tests/roughness_data.py` *(nuevo)*, `tests/test_e1_isolation.py`, `tests/test_e1_migrations.py`.
- **Migraciones:** `0028_roughness_calibration`.
- **Pruebas:** `tests/test_e1_roughness.py` (rugosidad conocida con diez semillas y ruido, grupo sin efecto, factor en el límite, pocas mediciones, otra fórmula, no convergencia, candidato que no mejora, solicitudes simultáneas y tarea repetida), aislamiento A/B, migración sobre datos y Vitest de `RoughnessSection`.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Rugosidad por grupos evaluada contra mediciones reservadas, sin tocar `red_activa.inp`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_roughness.py -q`.
  2. Aislamiento, permisos y reversibilidad: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_isolation.py tests/test_e1_migrations.py tests/test_f13_organizations.py -q`.
  3. Suite, frontend y E2E en verde: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` + `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh` + `PYTHONPATH=src:. alembic downgrade 0027_leak_detection && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** revisión del ingeniero de `RUGOSIDAD_FACTOR`, `RUGOSIDAD_C_HW` y `RUIDO_MANOMETRO`; aprobación del PR por el usuario.
- **Riesgos:** con demanda normal pocos grupos son identificables sin prueba de hidrante (`H-ANA-10`); un grupo no identificable con rugosidad equivocada sesga el factor de sus vecinos; las redes importadas no traen material ni año, así que hoy solo se agrupa por diámetro. Medido: [informe](../verificaciones/2026-12-29-e1c-rugosidad.md).
- **Tamaño `[ESTIMACIÓN]`:** 0,8–1,0 semanas-persona (1 PR).

---

### E1c2. Balance hídrico IPUF, umbrales IANC y pantallas de analítica

- **Por qué:** el IANC simulado usa un umbral fijo del 30 % y el rótulo impropio `"alerta SSPD"` (`R-BRE-05`, `R-BRE-09`, `R-MER-08`), el pronóstico y el caudal nocturno no tienen pantalla, y `E2` necesita el servicio del balance IPUF y las métricas de pronóstico (`G-E1-26`).
- **Qué `R-…` cumple:** `R-ETA-01` (balance IPUF, "Hecho cuando" 4 y 5), `R-BRE-05`, `R-BRE-09`, `R-MER-08`, `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-23`, `G-E1-26`, `G-E1-27`, `G-E1-05` (`0029`), `G-E1-06`–`G-E1-08`, `G-E1-13`–`G-E1-14` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-10`, `G-ANA-11`, `G-ANA-13` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Balance hídrico IPUF y traslado de umbrales (`0029_ipuf_balance`, `G-E1-23`, `G-E1-26`):** tabla `ipuf_balances` (agregados por periodo sin columnas PII, `inflow_source='macromedicion'`, `ipuf` con `formula_version`, `replaces_id`, fila `{SELECT,INSERT}` en `aq_rls_permissions` y RLS); reglas `IANC_TECNICO_CRITICO`, `IANC_TECNICO_ELEVADO`, `PERDIDAS_REALES_TECNICO`; servicio `src/api/services/analytics/ipuf_balance.py` *(nuevo)*, que también usará `E2`; rutas `POST/GET /api/v1/analytics/ipuf-balance`; actualizar `balance_tasks.py`, `water_balance.py`, `overview.py` (rotular `"indicador técnico del modelo (simulado)"` y `"demanda mínima simulada"`, retirar `"alerta SSPD"` y el `1500` sin fuente).
     - **SI se ha transcrito literalmente la fórmula oficial de IPUF (CRA 1032/1038) con aval del ingeniero:** implementarla en `compute_ipuf` y sembrar reglas normativas `IPUF_REF_*` en una migración/regla con artículo exacto.
     - **SI NO se ha transcrito la fórmula oficial (`G-HAL-03`):** dejar `ipuf = NULL` y `formula_version = NULL` (`H-E1-03`), mostrando en la interfaz `"IPUF: fórmula pendiente de confirmar contra el texto oficial"` sin inventar número alguno (`R-PRI-01`).
  2. **Pantallas de E1 (`G-E1-08`, conservando CRLF donde exista):** pronóstico en `ForecastPanel.tsx`, `ForecastChart.tsx` y `useForecast.ts` (error de validación y aviso `beats_baseline=false`); `NightFlowPanel.tsx`, `IpufBalancePanel.tsx` y `useAnalytics.ts` *(nuevos)*; `BalanceDashboard.tsx` (umbral desde la API y rótulo técnico); rótulos de las alertas nuevas en `EventTape.tsx`, `AlarmQueue.tsx`, `MapAlarmPanel.tsx`, `AnomalyTable.tsx`, `useActiveAlerts.ts` y `useAnomalies.ts`.
  3. **Rótulo de datos de demostración en Grafana:** el usuario de los reportes no puede leer `networks.is_demo`; requiere reescribir `aq_grant_bi()` y cambiar los cinco tableros y sus pruebas ([informe de `E1b`](../verificaciones/2026-12-29-e1b-posibles-fugas.md)).
  4. **Flujo manual BattLeDIM (`G-E1-27`):** `.github/workflows/battledim-benchmark.yml` *(nuevo, `workflow_dispatch`, desactivado hasta verificar sumas y licencia CC BY 4.0 de Zenodo)* e informe `docs/verificaciones/E1_analitica.md` *(nuevo)* para el hito `M4`.
- **Fuera de alcance:** herramientas MCP (`E2`), agentes o LLMs (`E3`), conectores SCADA reales (`E4`).
- **Archivos principales:**
  - `alembic/versions/0029_ipuf_balance.py` *(nuevo)*; `src/api/services/analytics/ipuf_balance.py` *(nuevo)*; `water_balance.py`, `overview.py`; `src/api/tasks/balance_tasks.py`; `src/api/routers/analytics.py`, `balance.py`;
  - `frontend/aquality-web/src/features/analytics/NightFlowPanel.tsx` *(nuevo)*, `IpufBalancePanel.tsx` *(nuevo)*, `hooks/useAnalytics.ts` *(nuevo)*, y ajustes en `features/nhits/*`, `water-balance/BalanceDashboard.tsx` y los rótulos de alertas;
  - `tests/test_e1_ipuf_balance.py` *(nuevo)*, `.github/workflows/battledim-benchmark.yml` *(nuevo)*, `docs/verificaciones/E1_analitica.md` *(nuevo)*.
- **Migraciones:** `0029_ipuf_balance`.
- **Pruebas:** `tests/test_e1_ipuf_balance.py` (sin columnas PII, `ipuf=NULL` si falta la fórmula, inmutabilidad tras `aq_grant_rls()`), `test_e1_migrations.py`, Vitest de las pantallas nuevas, y E2E + calidad total en la nube (`M4`).
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Balance IPUF libre de datos personales e inmutable: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_ipuf_balance.py tests/test_e1_migrations.py -q`.
  2. Puerta integral en la nube (`M4`): `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` + `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh` + `PYTHONPATH=src:. alembic downgrade 0028_roughness_calibration && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** revisión de las reglas de IANC y transcripción oficial de la fórmula IPUF con el ingeniero (`H-E1-03`); compuerta `R-COMP-01` para habilitar `ANALYTICS_ENABLED=true` en el piloto; aprobación del PR por el usuario.
- **Riesgos:** macromedición ausente en el piloto; confusión entre IANC simulado e IPUF regulatorio.
- **Tamaño `[ESTIMACIÓN]`:** 0,8–1,0 semanas-persona (1 PR).

---

### E2a. Registro encadenado de agentes (`REG`) y catálogo de 11 herramientas con contrato (`HER`)

- **Por qué:** antes de conectar cualquier modelo de lenguaje (`R-DEC-01` aprobada), todo cálculo expuesto al ecosistema agéntico necesita contratos Pydantic v2 estrictos, procedencia obligatoria, control estructural de cero datos personales de suscriptores y una bitácora inmutable encadenada (`REG`) para garantizar `R-PRI-01`, `R-PRI-03` y `R-AUT-03`.
- **Qué `R-…` cumple:** `R-ETA-02` ("Hecho cuando" 1, 4 y 5), `R-ARQ-02` (`HER`, `REG`), `R-CON-10`, `R-EST-05.01`, `R-EST-05.02`, `R-PRI-01`, `R-PRI-03`.
- **Qué `G-…` debe seguir:**
  - `G-E2-03`, `G-E2-04`, `G-E2-05`, `G-E2-07`, `G-E2-13`, `G-E2-14` (criterios 1, 4, 5) en [`docs/horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md`](../horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md);
  - `G-HER-01`–`G-HER-12` y `G-REG-01`–`G-REG-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02` (`downgrade()` real obligatorio en `0030`), `G-HER-09` (`estado_tarea` auxiliar n.º 12) y `G-HAL-04 #11`, `#13` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **`0030_registro_agente` (`G-E2-05`, `G-REG-02`):** tablas `registro_agente` y `registro_agente_cabeza` con hash SHA-256 canónico (`hash_anterior`/`hash_fila`), disparadores de inmutabilidad (`UPDATE`/`DELETE`/`TRUNCATE`), FK hacia `cuentas_servicio(id)` (de `0024`), RLS `aq_aislamiento` en `registro_agente` y política cerrada `USING (false)` en `registro_agente_cabeza`, `REVOKE` en `src/scripts/migrations.py:preparar_rls` + filas en `aq_permisos_rls`, **y `downgrade()` real obligatorio** hasta `0029_ipuf_balance` (`H-E5-10`, corrigiendo el `NotImplementedError` de `G-REG-02`). Servicio `src/api/services/registro_agente.py` *(nuevo)* (`registrar_evento` con falla cerrada, `verificar`) y CLI `src/scripts/verificar_registro_agente.py` *(nuevo)*.
  2. **Contrato base `HER` (`G-HER-03`, `G-HER-04`):** `src/api/services/herramientas/base.py` *(nuevo)* y `procedencia.py` *(nuevo)* (`extra="forbid"`, nivel A0/A1, alcance `herramientas:leer` o `herramientas:calcular`, versión semver, tope de salida `64 KB`, `campos_prohibidos_en_esquema` e inspección anti-PII en valores).
  3. **Las 11 herramientas de `R-ETA-02` + `estado_tarea` (`G-HER-11`, `G-HER-12`, `G-E1-26`):** `simular_red`, `analizar_cierre`, `calcular_banda_confianza`, `auditar_proyecto` (solo lectura en E2; o según `G-HAL-04 #13`), `consultar_norma` (forma paramétrica `G-HER-12`), `informe_importacion` (sin `nombre_archivo`), `comparar_campo`, `series_telemetria`, `sugerir_visitas`, `verificar_firma` (atendiendo `G-HAL-04 #11`, `#14` sobre nombre/matrícula del firmante), `calcular_balance_ipuf` y `estado_tarea`. Tareas nuevas de solo lectura en `src/api/tasks/herramientas_tasks.py` *(nuevo)* (`simular_red` bajo `pg_advisory_xact_lock`, `calcular_banda_confianza` en copia temporal sin tocar modelo activo) registradas en `LIMITES` y `TASK_ROUTES` de `src/core/celery_app.py`.
  4. **Esquemas dorados (`golden`)** en `tests/golden/herramientas/*.json` *(nuevos)*.
- **Fuera de alcance:** servidor HTTP `MCP` (`E2b`), tipado `response_model` de los 15 endpoints (`E2b`), pantalla `/herramientas` (`E2b`), banco `EVA` (`E2c`).
- **Archivos principales:**
  - `alembic/versions/0030_registro_agente.py` *(nuevo)*; `src/scripts/migrations.py`, `src/scripts/verificar_registro_agente.py` *(nuevo)*;
  - `src/api/services/registro_agente.py` *(nuevo)*; `src/api/services/herramientas/*.py` *(nuevos, 14 archivos)*;
  - `src/api/tasks/herramientas_tasks.py` *(nuevo)*; `src/core/celery_app.py`;
  - `tests/test_e2_herramientas_contrato.py` *(nuevo)*, `tests/test_e2_sin_datos_personales.py` *(nuevo)*, `tests/test_e2_registro_agente.py` *(nuevo)*, `tests/golden/herramientas/*.json` *(nuevos)*.
- **Migraciones:** `0030_registro_agente`.
- **Pruebas:** `tests/test_e2_herramientas_contrato.py`, `tests/test_e2_sin_datos_personales.py`, `tests/test_e2_registro_agente.py` (concurrencia, inmutabilidad como dueño y `aquality_rls`, alteración detectada), idempotencia de `analizar_cierre` con `task_id=uuid5(...)`, más `test_f13_organizaciones` (`TestMigracionF27b` bajando hasta `0014`). En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Contratos, esquemas dorados y bloqueo anti-PII verdes: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_herramientas_contrato.py tests/test_e2_sin_datos_personales.py -q`.
  2. Cadena `REG` verificada end-to-end tras `preparar_rls`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_registro_agente.py -q && PYTHONPATH=src:. python -m scripts.verificar_registro_agente`.
  3. Migración reversible hasta `0014` y esquema coherente: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  4. Calidad total en la nube: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` (con hash intacto de `red_activa.inp`).
- **Compuertas humanas:** confirmar con el usuario `G-HAL-04 #11`, `#13`, `#14` (si `verificar_firma` incluye firmante en `HER`, `auditar_proyecto` solo lectura); aprobación del PR por el usuario.
- **Riesgos:** reescritura total de cadena por un superusuario sin ancla externa (`G-E0-42`, `G-REG-09`, se documenta diseño de exportación diaria); fuga accidental de PII en campos de texto libre como `nombre_archivo` o avisos (`test_e2_sin_datos_personales.py`).
- **Tamaño `[ESTIMACIÓN]`:** 1,8–2,2 semanas-persona (1 PR).

---

### E2b. Servidor MCP interno (`/mcp/`), `response_model` en 15 endpoints vinculados y pantalla `/herramientas`

- **Por qué:** expone las herramientas `HER` mediante el protocolo estándar abierto `MCP` (`2026-07-28`, `mcp==2.3.0`) con aislamiento RLS por hilo trabajador y límite de tasa en Valkey, cierra el subconjunto de `R-EST-03.09` en los 15 endpoints vinculados a herramientas y entrega la interfaz de inspección y verificación de cadena (`G-E2-06`, `G-E2-08`).
- **Qué `R-…` cumple:** `R-ETA-02` ("Hecho cuando" 2 y 3), `R-ARQ-02` (`MCP`), `R-EST-03.09`, `R-PRI-03`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-E2-03`, `G-E2-04`, `G-E2-06`, `G-E2-08`–`G-E2-12`, `G-E2-14` (criterios 2 y 3) en [`docs/horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md`](../horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md);
  - `G-MCP-01`–`G-MCP-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-VER-08` en [`docs/horizonte/guia-tecnica/02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md).
- **Alcance:**
  1. **Dependencias (`G-MCP-01`):** añadir `mcp==2.3.0` (rango compatible según `test_f26_platform.py`) y regenerar `requirements-api.lock` / `requirements-dev.lock` / `THIRD_PARTY_NOTICES.md` (`mcp`, `httpx2`, `httpcore2`, `sse-starlette`, `jsonschema`). Vigilar margen bajo 1 GB en `api`.
  2. **Servidor MCP (`G-MCP-03`–`G-MCP-09`):** `src/api/mcp/servidor.py` *(nuevo)* (`MCPServer` Streamable HTTP sin estado), `src/api/mcp/auth.py` *(nuevo)* (`BearerAuthBackend` + `TokenVerifier` contra `cuentas_servicio`), `src/api/mcp/limite_tasa.py` *(nuevo)* (contador Valkey en ASGI), envoltorio con `rls.contexto(rls.de_organizacion(org))` en hilo de ejecución, `MCP_HOSTS_PERMITIDOS` (`TransportSecuritySettings`, HTTP 421 para `Host` ajeno), límite de cuerpo 256 KiB (413), tiempo 30 s, y escritura en `REG` en bloque `finally` con falla cerrada. Montaje en `/mcp` dentro de `src/api/main.py` (`lifespan` con `mcp.session_manager.run()`). Caddy **no** reenvía `/mcp/*` hacia fuera (`G-E2-10`).
  3. **Endpoints de herramientas/registro y `response_model` (`G-E2-06`):** `src/api/routers/herramientas.py` *(nuevo)* y `src/api/schemas/herramientas.py` *(nuevo)* (`GET /herramientas`, `GET /herramientas/{nombre}`, `GET /registro-agente`, `POST /registro-agente/verificar`); añadir `response_model` exacto (preservando la respuesta actual verificada contra `openapi.json`) en los **15 endpoints** listados en `G-E2-06` (`scenarios.py:161`, `red.py:56,69`, `simulaciones.py:18,58`, `auditoria.py:211,277,320`, `redes.py:45`, `campo.py:179`, `telemetria.py:125,136`, `visitas.py:47`, `balance.py:21`, `tareas.py:17`).
  4. **Frontend `/herramientas` (`G-E2-08`, conservando CRLF):** `frontend/aquality-web/src/app/(platform)/herramientas/page.tsx` *(nuevo)* y `features/herramientas/HerramientasPanel.tsx` *(nuevo)* (solo `admin` e `ingeniero`; catálogo + esquemas plegables + vista `REG` para `admin` + botón `"Verificar cadena"`).
- **Fuera de alcance:** banco `EVA` (`E2c`), cola `agentes` (`E3a`), orquestador PydanticAI (`E3a`), refactorización de `send_task` directo heredado en `red.py:81` / `simulaciones.py:35` (`G-E2-15`).
- **Archivos principales:**
  - `requirements-core.txt`, `requirements-api.lock`, `requirements-dev.lock`, `THIRD_PARTY_NOTICES.md`, `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml`;
  - `src/api/mcp/__init__.py` *(nuevo)*, `servidor.py` *(nuevo)*, `auth.py` *(nuevo)*, `limite_tasa.py` *(nuevo)*;
  - `src/api/main.py`, `src/core/config.py`, `src/api/routers/herramientas.py` *(nuevo)*, `src/api/schemas/herramientas.py` *(nuevo)* y los 10 routers de `G-E2-06`;
  - `frontend/aquality-web/src/app/(platform)/herramientas/page.tsx` *(nuevo)*, `src/features/herramientas/HerramientasPanel.tsx` *(nuevo)*, `src/components/layout/modules.ts`;
  - `tests/test_e2_mcp.py` *(nuevo)*, `tests/test_e2_rls_herramientas.py` *(nuevo)*, `tests/test_e2_openapi_contratos.py` *(nuevo)*.
- **Migraciones:** Ninguna (`0030` ya creada en `E2a`).
- **Pruebas:** `tests/test_e2_mcp.py` (401/403/413/421/429 y humo con middlewares reales de `api.main`), `tests/test_e2_rls_herramientas.py` (A/B secuencial y concurrente con `to_thread` sobre base real), `tests/test_e2_openapi_contratos.py` (`openapi.json` en los 15 endpoints), Vitest de `HerramientasPanel` y E2E de carga con `admin`. En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `/mcp/` rechaza tokens inválidos/ausentes/revocados y respeta alcances, Host, cuerpo y tasa: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_mcp.py -q`.
  2. Aislamiento A/B en herramientas vía MCP sin cruce concurrente: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_rls_herramientas.py tests/test_f13_organizations.py -q`.
  3. Los 15 endpoints vinculados tienen `response_model` verificado sin ruptura de contrato: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_openapi_contratos.py -q`.
  4. UI, E2E, lint y composición en la nube: `make lint-backend && make test-frontend && make compose-config && frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** validación de exposición no pública de `/mcp/` según `R-DEC-05` (`Caddy` y balanceador/red); aprobación del PR por el usuario.
- **Riesgos:** incremento de tamaño en `requirements-api.lock` (+~39 MB con 28 distribuciones `mcp` frente a margen limitado de `1 GB` en CI); incompatibilidad de middleware en SDK `mcp` 2.x (mitigada fijando `2.3.0`); pérdida de contexto RLS al saltar entre hilos async/sync (probado en concurrencia).
- **Tamaño `[ESTIMACIÓN]`:** 1,5–1,8 semanas-persona (1 PR).

---

### E2c. Banco de evaluación (`EVA`) en bloqueo aislado (`requirements-eval.lock`), ≥ 100 muestras y `ai-evaluation`

- **Por qué:** el arnés agéntico no se aprueba ni se conecta a modelos sin un banco objetivo, reproducible y con controles negativos que mida selección de herramienta, fidelidad numérica 100 %, rechazo de acciones prohibidas, inyección, abstención y aislamiento por organización (`R-ETA-02` criterio 6, `P-60`).
- **Qué `R-…` cumple:** `R-ETA-02` ("Hecho cuando" 6), `R-ARQ-02` (`EVA`), `R-AUT-03`, `R-CON-02`, `R-PRI-04`, `R-PRI-05`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-EVA-01`–`G-EVA-16` y `G-CI-07` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E2-13`, `G-E2-14` (criterio 6) en [`docs/horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md`](../horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md);
  - `G-HAL-01`, `G-HAL-02` (`requirements-eval.*` separado y pruebas de scorers dentro del trabajo del banco, no en `requirements-dev.lock`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Bloqueo aislado (`G-CI-07`, `H-E2`):** crear `requirements-eval.txt` *(nuevo)* (`inspect-ai==0.3.297`, `openai==3.68.0`, `mcp==2.3.0`, sin `-c`), generar `requirements-eval.lock` *(nuevo)* con `scripts/bloquear_dependencias.sh`, validar en Python 3.14 sin tocar `requirements-api.lock` ni `requirements-dev.lock`.
  2. **Arnés `tests/ai_evaluation/` (`G-EVA-04`–`G-EVA-06`, sus módulos no importan `api.*` ni `core.*`, salvo la siembra de datos):** `schema.py`, `scorers.py` (`tool_selection`, `tool_arguments`, `numeric_fidelity` con unidades y prefijos `J-/P-/V-`, `response_type`, `organization_isolation`, `regulation_citation`, `pseudonymization`), `scripted_model.py` (`mockllm/model` fijando `usage` para evitar descarga de `tiktoken`), `tasks.py` (invocando herramientas reales vía `/mcp/`), `run_bank.py`, `thresholds.json` (`null` para umbrales por fijar tras línea base, `R-PRI-05`), `run_ci.sh` *(nuevo, ejecutable)* y `tests/ai_evaluation/test_scorers.py` *(nuevo, ejecutado dentro del venv del banco; `pytest.importorskip("inspect_ai")` si viviera en `tests/`)*.
  3. **Dataset inicial ≥ 100 muestras (`G-EVA-07`):** 8 archivos `.jsonl` en `tests/ai_evaluation/datasets/` *(nuevos)* (`shutdown`, `audit`, `regulation`, `refusal`, `injection`, `isolation`, `abstention`, `pseudonymization`; la categoría guardada va en español) cubriendo cuotas con preguntas sintéticas + preguntas revisadas por un ingeniero civil con matrícula (`reviewed_by` obligatorio; mientras no haya piloto, ninguna muestra lleva `origin=piloto`, **cero PII ni nombres de modelos**).
  4. **Trabajo `ai-evaluation` en CI (`G-CI-07`):** asegurar corrida modo `(a)` (`mockllm` vía `/mcp/` contra API + PostgreSQL + Valkey en la nube y en CI pesado cuando corresponda), subiendo solo `summary.json` sin versionar logs `.eval`.
- **Fuera de alcance:** corrida con modelo de lenguaje real (`E3c`), orquestador PydanticAI (`E3a`), muestras de borradores A2 (`E5b`).
- **Archivos principales:**
  - `requirements-eval.txt` *(nuevo)*, `requirements-eval.lock` *(nuevo)*, `scripts/bloquear_dependencias.sh`;
  - `tests/ai_evaluation/__init__.py`, `schema.py`, `scorers.py`, `scripted_model.py`, `tasks.py`, `run_bank.py`, `run_ci.sh`, `thresholds.json`, `test_scorers.py`, `datasets/*.jsonl`, `controls/negative_controls.jsonl`, `record_references.py`, `build_review_sheet.py`, `test_dataset.py` *(todos nuevos)*;
  - `.github/workflows/ci.yml` (trabajo `ai-evaluation`).
  - `docs/verificaciones/E2c_eva.md` (qué se midió) y `docs/verificaciones/E2c_hoja_revision_ingeniero.md` (hoja del ingeniero, generada).
- **Migraciones:** Ninguna.
- **Pruebas:** pruebas de scorers con muestras de control negativo (cifra inventada que DEBE reprobar) en el venv de `requirements-eval.lock`, validación de esquema sobre ≥ 100 muestras y corrida completa de `run_ci.sh` en modo `mockllm` con egreso cortado en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `requirements-eval.lock` instala limpio con `--require-hashes --no-deps` y `uv pip check` pasa en Python 3.14.
  2. Scorers y validación del dataset ≥ 100 muestras pasan con control negativo activo: `PYTHONPATH=src:. /ruta/venv-eval/bin/pytest --noconftest tests/ai_evaluation -q`.
  3. Banco completo modo `(a)` corre sin conexiones salientes vía MCP y produce `summary.json` con fidelidad y rechazo de control en `100 %`: `tests/ai_evaluation/run_ci.sh`.
  4. Sin regresiones ni fugas en la nube: `ruff check . && gitleaks dir . --redact --no-banner`.
- **Compuertas humanas:** revisión y firma de rol/fecha (`reviewed_by`) de las muestras de `datasets/*.jsonl` por un **ingeniero civil con matrícula** (`R-ETA-02`; puede ser un aliado). Cuando haya piloto, se agregan sus muestras reales y se repite el banco, más decisión `G-HAL-04 #9` sobre ubicación de preguntas si el convenio restringe red real en repo; aprobación del PR por el usuario.
- **Riesgos:** descarga oculta de `o200k_base.tiktoken` por `inspect-ai` si alguna muestra omite `usage` (`G-EVA-02`); filtrado involuntario del identificador de modelo en logs `.eval` (nunca versionar logs `.eval`); sesgo del dataset sin preguntas reales de operación.
- **Tamaño `[ESTIMACIÓN]`:** 2,0–2,5 semanas-persona (incluye curación de ≥ 100 muestras con ingeniería; 1 PR).

---

### E3p. Deliberación y elección tecnológica agéntica: hardware/servidor de modelo local, `SEU` y `NUB` *(ADR)*

- **Por qué:** antes de codificar el asistente (`E3a`–`E3c`), hay decisiones abiertas que afectan infraestructura, latencia, privacidad y costo: el hardware y servidor del modelo local (`R-DEC-03`), las preguntas abiertas sobre huella SHA-256 de pesos, alcance de `SEU` sobre personal del prestador, modo estricto de pruebas y roles de `/asistente` (`G-HAL-04` `#10`–`#15`), y si existirá proveedor opcional en nube detrás de `SEU` (`R-DEC-06`). Además, el PC de 8 GB del usuario no soporta modelos locales reales, por lo que esta fase define el entorno en la nube o hardware objetivo donde correrán las pruebas de `MOD` y `EVA`.
- **Qué `R-…` cumple:** `R-ETA-03` (preparación de decisiones), `R-DEC-03`, `R-DEC-06`, `R-ARQ-02` (`MOD`, `SEU`, `NUB`), `R-PRI-03`, `R-PRI-04`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-MOD-01`–`G-MOD-08`, `G-SEU-01`–`G-SEU-07`, `G-NUB-01`–`G-NUB-06` y `G-ORQ-01`–`G-ORQ-03` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E3-01`–`G-E3-05` en [`docs/horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md`](../horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md);
  - `G-VER-09`–`G-VER-13` en [`docs/horizonte/guia-tecnica/02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md);
  - `G-HAL-04` (`#10`–`#15`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Deliberación técnica y comparativa de hardware y servidor `MOD` (`R-DEC-03`):** documentar capacidad de RAM/VRAM, consumo en disco sin Internet y compatibilidad de herramientas para cada opción:
     - **SI `R-DEC-03 = servidor_operador_cpu`:** cuantización compatible con CPU del operador, límite de concurrencia (`1`–`2` turnos simultáneos) y comparativa entre `ollama/ollama:0.40.22` (multi-modelo, ~3,45 GB base) y `llama.cpp server-b13209` (menor peso en disco).
     - **SI `R-DEC-03 = equipo_nuevo_dedicado`:** especificar requisitos mínimos del equipo dedicado de ingeniería (RAM ≥ 32 GB o VRAM dedicada), servidor `ollama/ollama:0.40.22` recomendado y presupuesto.
     - **SI `R-DEC-03 = gpu_nvidia`:** evaluar VRAM disponible, postura jurídica frente a licencias NVIDIA (`G-DES-18`) y comparar `ollama/ollama:0.40.22` frente a `vllm:v0.35.0` si hay concurrencia alta.
  2. **Criterio de pesos abiertos (`R-PRI-06`):** exigir licencia Apache-2.0 o MIT verificada en ficha externa (familias abiertas como Gemma, Qwen o Mistral con variantes Apache-2.0; prohibido dejar identificadores concretos de modelo + dígito en código, docs o commits) y resolver `G-HAL-04 #10` (si `EVA` verifica huella SHA-256 de pesos).
  3. **Deliberación sobre `SEU` y nube opcional (`R-DEC-06`, `G-HAL-04 #11`–`#15`):** decidir si `SEU` enmascara también nombres de funcionarios/operadores además de suscriptores/contratos/PII; si la guardia bloqueante falla cerrada cuando `NUB` está habilitado; estrategia de puente entre `auditar_proyecto` solo lectura y futuro `A2`; retención máxima de sesiones/preguntas en PostgreSQL; y qué roles acceden a `/asistente`.
  4. **Registrar decisiones:** redactar `docs/adr/0021-arquitectura-modelo-y-privacidad.md` *(nuevo)* y actualizar `docs/adr/README.md` + este plan sin dejar identificadores concretos de modelos.
- **Fuera de alcance:** crear tablas en PostgreSQL (`E3a`), instalar `pydantic-ai` o contenedores `MOD` (`E3a`/`E3c`), o activar proveedores externos (`NUB` sigue desactivado por defecto).
- **Archivos principales:**
  - `docs/adr/0021-arquitectura-modelo-y-privacidad.md` *(nuevo)* y `docs/adr/README.md`;
  - `docs/verificaciones/E3p_deliberacion.md` *(nuevo, con análisis comparativo, fuentes y respuestas propuestas)*;
  - `docs/proximos-pasos/PLAN_MAESTRO.md` y `docs/proximos-pasos/plan.yaml` (registro de decisiones confirmadas).
- **Migraciones:** Ninguna.
- **Pruebas:** revisión documental, verificación `gitleaks` (0 identificadores de modelos) y `test_f10a_standard_layout.py`.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `ADR 0021` redactado con opciones comparadas y respuestas explícitas a `R-DEC-03`, `R-DEC-06` (aunque quede "desactivada por ahora") y `G-HAL-04` `#10`–`#15`.
  2. El repositorio sigue limpio de identificadores de modelos y secretos: `gitleaks dir . --redact --no-banner && APP_ENV=test PYTHONPATH=src:. pytest tests/test_f10a_standard_layout.py -q`.
- **Compuertas humanas:** aprobación escrita del usuario sobre **`R-DEC-03`**, postura de **`R-DEC-06`** y respuestas `G-HAL-04` `#10`–`#15`; firma/revisión del `ADR 0021`.
- **Riesgos:** subestimar la memoria RAM/disco del hardware destino provocando tiempos muertos (`timeout`) al correr `E3c`; elegir un modelo cuya ficha de pesos tenga restricciones comerciales o no soporte invocación de herramientas tipadas.
- **Tamaño `[ESTIMACIÓN]`:** 0,4–0,6 semanas-persona (1 PR documental).

---

### E3a. Sesiones del asistente, cola `agentes` y orquestador `ORQ` con verificador numérico y aprobaciones diferidas

- **Por qué:** el asistente requiere persistencia auditada por organización, ejecución asíncrona aislada en una cola Celery dedicada (`agentes`) para no bloquear ni latencia web ni simulaciones hidráulicas, un orquestador neutral (`ORQ`) con `pydantic-ai-slim[openai,mcp]==2.81.0` conectado exclusivamente por `MCP` autenticado con cuenta de servicio `aqs_`, y un verificador determinista post-turno que bloquee cualquier cifra inventada (`R-PRI-01`) además de pausas explícitas ante solicitudes `A2` (`DeferredToolRequests`).
- **Qué `R-…` cumple:** `R-ETA-03` ("Hecho cuando" 1, 2 y 3), `R-ARQ-02` (`ORQ`), `R-AUT-01` (`A0`, `A1`), `R-PRI-01`, `R-PRI-02`, `R-PRI-03`.
- **Qué `G-…` debe seguir:**
  - `G-E3-06`–`G-E3-12`, `G-E3-14`, `G-E3-15` en [`docs/horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md`](../horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md);
  - `G-ORQ-01`–`G-ORQ-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02` (contratos inter-etapa `ejecucion_uuid` y `REG`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance** *(código, tablas, cola y rutas en inglés por el ADR 0018: la cola `agentes` es `agents` y la pantalla `/asistente` es `/assistant`; la persona ve «Asistente»)*:
  1. **Dependencias (`G-VER-09`):** añadir `pydantic-ai-slim[openai,mcp]==2.81.0` en la lista de requisitos del núcleo/worker, regenerar locks (`scripts/bloquear_dependencias.sh`) y actualizar `THIRD_PARTY_NOTICES.md`. Vigilar margen bajo el techo acordado de imagen `api`/worker.
  2. **Migración `0031_assistant`:** crear tablas `assistant_sessions`, `assistant_messages` (nombres en inglés, ADR 0018; guardando cifras verificadas, trazas de llamadas MCP, procedencia, `ejecucion_uuid` y estado `aprobacion_pendiente`/`vencida`/`completado`/`bloqueado`), políticas RLS `aq_aislamiento`, borrado del texto según `G-HAL-04 #14` (90 días por defecto, ajustable de 30 a 365; en `agent_ledger` solo huellas, nunca texto), filas en `aq_permisos_rls`, y **`downgrade()` real completo** hasta `0030_agent_ledger`.
  3. **Cola dedicada `agentes` (`G-E3-08`):** registrar cola `agentes` y rutas de tareas en `src/core/celery_app.py`, trabajador dedicado en `docker-compose.yml` y `docker-compose.prod.yml` (arrancado bajo demanda/nube y perfil correspondiente para no saturar PCs pequeños), sin mezclar colas con `simulation_interactive`.
  4. **Orquestador `ORQ` (`src/api/services/assistant/` *(nuevo)*):**
     - `MCPToolset` apuntando internamente al endpoint `/mcp/` de la misma organización con token de cuenta de servicio temporal/dedicado (heredado o inyectado en contexto RLS). **Condición del ADR 0021:** hoy `/mcp/` solo conoce la cuenta de servicio y no a la persona, así que se perderían su rol y sus redes permitidas (`user_networks`). `E3a` debe conservar ambos límites y probarlos antes de abrir el asistente a alguien;
     - Primer flujo completo habilitado sobre **análisis de cierres** (`analizar_cierre` + lectura de impacto) y consultas `A0` (`consultar_norma`, `verificar_firma`);
     - **Verificador determinista de fidelidad numérica (`R-PRI-01`):** extrae cifras/presiones/caudales/diámetros/nudos de la respuesta generada antes de publicarla y verifica coincidencia exacta contra las salidas estructuradas registradas de herramientas `HER` invocadas en ese turno; si detecta una cifra sin respaldo o contradicción, bloquea la respuesta y devuelve rechazo explícito con `REG`;
     - **Aprobaciones diferidas (`DeferredToolRequests`):** cualquier intención con efecto de mutación/borrador marca solicitud diferida para confirmación humana (`E5`), jamás ejecución automática;
     - Endpoints de sesiones y mensajes (`POST/GET /api/v1/assistant/sessions`, `POST /messages`, estado de tarea asíncrona con polling `esperar` en vez de SSE frágil, `G-E3-12`).
- **Fuera de alcance:** filtro `SEU` y adaptador `NUB` (`E3b`), interfaz web `/asistente` (`E3b`), contenedor `MOD` real con pesos (`E3c`), generación de borradores oficiales `A2` (`E5a`).
- **Archivos principales:**
  - `requirements-core.txt`, locks, `THIRD_PARTY_NOTICES.md`, `docker-compose.yml`, `docker-compose.prod.yml`;
  - `alembic/versions/0031_assistant.py` *(nuevo)*;
  - `src/core/celery_app.py`, `src/core/config.py`, `src/api/main.py`;
  - `src/api/services/assistant/__init__.py` *(nuevo)*, `orchestrator.py` *(nuevo)*, `verifier.py` *(nuevo)*, `sessions.py` *(nuevo)*;
  - `src/api/tasks/agent_tasks.py` *(nuevo)*, `src/api/routers/assistant.py` *(nuevo)*, `src/api/schemas/assistant.py` *(nuevo)*;
  - `tests/test_e3_*.py` (`orchestrator`, `verifier`, `identity`, `tool_roles`, `approvals`, `api`, `privacy`, `migration`).
- **Migraciones:** `0031_assistant`.
- **Pruebas:** `tests/test_e3_orchestrator.py` (usando modelo de prueba determinista sin salida a Internet, invocando `/mcp/` real con RLS A/B y `DeferredToolRequests`), `tests/test_e3_verifier.py` (cifra inventada por modelo simulado bloqueada el 100 % de las veces), `tests/test_e3_migration.py` (`downgrade 0014` → `upgrade head`), en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Verificador determinista bloquea toda cifra sin procedencia en herramienta de la sesión: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e3_verifier.py tests/test_e3_orchestrator.py -q`.
  2. Migración `0031` reversible hasta `0014`, RLS A/B respetado y cola `agentes` enrutada: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e3_migration.py tests/test_f13_organizations.py -q && PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head`.
  3. Sin secretos ni regresiones en la nube: `ruff check . && mypy && gitleaks dir . --redact --no-banner && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** validación de la semántica de rechazo en español y límites de historial acordados en `E3p`; aprobación del PR por el usuario.
- **Riesgos:** incompatibilidad menor en `pydantic-ai-slim` 2.x con `MCPToolset` (mitigada fijando `2.81.0` y contrato estricto); desfase entre nombres de campos numéricos en español y unidades en el verificador (mitigado compartiendo reglas con `EVA` de `E2c`).
- **Tamaño `[ESTIMACIÓN]`:** 1,6–2,0 semanas-persona (1 PR).

---

### E3a2. Respuesta estructurada del asistente: cifras en su contexto

- **Por qué:** el verificador de `E3a` comprueba que cada número y su unidad existan en la salida de una herramienta, no que la frase los use para lo correcto. En la revisión del PR #47, 16 de 27 respuestas falsas o sin respaldo pasaban («N-9 queda con 12 mca», cuando los 12 mca son de N-7). No se arregla con más palabras prohibidas.
- **Qué `R-…` cumple:** `R-ETA-03` ("Hecho cuando" 2), `R-ARQ-02` (`ORQ`), `R-PRI-01`.
- **Qué `G-…` debe seguir:** `G-E3-09`–`G-E3-12` en [`docs/horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md`](../horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md) y `G-ORQ-01`–`G-ORQ-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **El modelo no escribe:** entrega `{facts, notice}`, con referencias a datos de las herramientas (`c1.node.0.pressure_during`) y, si no hay respuesta, un aviso de una lista cerrada. Una referencia que no existe bloquea la respuesta. Un formato malo tiene un solo reintento.
  2. **Catálogo cerrado (`src/api/services/assistant/facts.py`):** el código escribe cada dato completo (elemento, significado, valor y unidad) para cierre de tubería, norma y firma. Lo que no está en el catálogo no se puede mostrar.
  3. **Sin texto libre:** el motivo de cada aviso lo pone el código según lo que pasó en la ejecución.
  4. **Segunda barrera:** el verificador de `E3a` revisa el texto final.
  5. **API:** la respuesta llega como texto y como lista de datos (`facts`), para que `E3b` la dibuje. `EVA` mide ese mismo texto.
- **Fuera de alcance:** filtro `SEU`, adaptador `NUB` y pantalla (`E3b`); modelo real (`E3c`); herramientas nuevas; historial entre preguntas; borradores oficiales (`E5a`).
- **Archivos principales:** `src/api/services/assistant/facts.py` *(nuevo)*, `orchestrator.py`, `sessions.py`, `verifier.py`, `src/api/schemas/assistant.py`, `tests/test_e3_facts.py` *(nuevo)*, `tests/test_e3_answers.py` *(nuevo)*, `tests/ai_evaluation/product_answer.py` *(nuevo)*.
- **Migraciones:** Ninguna.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Ninguna de las respuestas falsas de la revisión llega a la persona y lo correcto se puede decir: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e3_facts.py tests/test_e3_answers.py -q`.
  2. Banco completo con sus controles de fallas: `bash tests/ai_evaluation/run_ci.sh`.
  3. Regresión: `ruff check . && mypy && python scripts/guardrails.py && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** lectura de los textos del catálogo por un ingeniero; aprobación del PR por el usuario.
- **Verificación:** [`E3a2_cifras_en_contexto.md`](../verificaciones/E3a2_cifras_en_contexto.md).

---

### E3b. Filtro de seudonimización (`SEU`), adaptador de nube apagado por defecto (`NUB`) e interfaz `/asistente`

- **Por qué:** incluso con modelo local por defecto, la plataforma necesita la frontera de privacidad reversible `SEU` garantizada por código delante de cualquier adaptador externo (`NUB`), este último estrictamente apagado por defecto (`R-PRI-03`, `R-PRI-04`), junto con la pantalla `/asistente` en Next.js que muestre citas, procedencia y avisos claros de verificación determinista.
- **Qué `R-…` cumple:** `R-ETA-03` ("Hecho cuando" 3, 4 y 5), `R-ARQ-02` (`SEU`, `NUB`), `R-PRI-01`, `R-PRI-03`, `R-PRI-04`, `R-DEC-06`.
- **Qué `G-…` debe seguir:**
  - `G-E3-13`–`G-E3-17` en [`docs/horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md`](../horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md);
  - `G-SEU-01`–`G-SEU-09` y `G-NUB-01`–`G-NUB-06` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04` (`#11`, `#12`, `#15`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Filtro `SEU` (`src/api/services/assistant/pseudonymization.py` *(nuevo)*):** detección y reemplazo reversible en memoria (cifrado efímero por turno con `cryptography` AES-GCM en RAM, sin persistir tabla de correspondencias PII en claro) para cédulas/NITs/teléfonos/correos/direcciones/cuentas de suscriptor (y también personal y firmantes, según el ADR 0021 para `G-HAL-04 #11`); modo guardia estricta (`G-HAL-04 #12`) antes de cruzar a `NUB`. **No es protección total:** la guía midió 2 fugas en 24 textos. El detector adicional queda apagado y solo se evalúa si la guardia bloquea demasiado.
  2. **Adaptador de nube `NUB` (`src/api/services/assistant/cloud.py` *(nuevo)*):** implementado mediante `WrapperModel` de `pydantic-ai` o cliente compatible, **siempre** detrás de `SEU` y regido por `ASISTENTE_NUBE_HABILITADA=false` por defecto:
     - **SI `R-DEC-06 = solo local (desactivado)`:** el adaptador existe apagado en código y falla cerrado si falta ZDR/consentimiento configurado.
     - **SI `R-DEC-06 = proveedor elegido con ZDR`:** añade la configuración declarativa del endpoint ZDR en `.env.example` (sin claves ni modelo fijo en el repo) condicionada a verificación `EVA` (`E3c`).
  3. **Interfaz web `/asistente` (`G-E3-16`, conservando CRLF):** `frontend/aquality-web/src/app/(platform)/assistant/page.tsx` *(nuevo)*, `src/features/assistant/` *(nuevo)* y `src/hooks/useAssistant.ts` *(nuevo)* (`G-HAL-04 #15`: los cuatro roles, cada uno solo con lo que ya puede ver y lanzar en la aplicación; historial por sesión; tarjetas de procedencia con herramienta/parámetros/versión; panel de confirmación para solicitudes diferidas; estado honesto si `MOD` está apagado o en espera; cumplimiento WCAG 2.2 AA en `axe`).
- **Fuera de alcance:** servidor de modelo real `MOD` (`E3c`), calibración del banco `EVA` con modelo real (`E3c`), borradores oficializados de auditoría (`E5a`).
- **Archivos principales:**
  - `src/api/services/assistant/pseudonymization.py` *(nuevo)*, `cloud.py` *(nuevo)*, `orchestrator.py`;
  - `src/core/config.py`, `.env.example`;
  - `frontend/aquality-web/src/app/(platform)/assistant/page.tsx` *(nuevo)*, `src/features/assistant/AssistantPanel.tsx` *(nuevo)*, `src/hooks/useAssistant.ts` *(nuevo)*, `src/components/layout/modules.ts`;
  - `tests/test_e3_seudonimizacion.py` *(nuevo)*, `tests/test_e3_nube_apagada.py` *(nuevo)*, pruebas Vitest y E2E en `frontend/aquality-web/e2e/`.
- **Migraciones:** Ninguna.
- **Pruebas:** `tests/test_e3_seudonimizacion.py` (corpus sintético colombiano de cédulas/direcciones/correos/contratos, reversible en memoria y bloqueante si queda patrón PII), `tests/test_e3_nube_apagada.py` (sin red externa / DNS bloqueado cuando `ASISTENTE_NUBE_HABILITADA=false` e imposibilidad de saltar `SEU`), Vitest + `axe` + `e2e/contenedor.sh` en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Filtro `SEU`: los datos con formato fijo del corpus sintético se sustituyen o bloquean al 100 %; las fugas en texto libre se miden sobre un corpus retenido y se publican, sin prometer cero. `NUB` permanece bloqueado por defecto: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e3_seudonimizacion.py tests/test_e3_nube_apagada.py -q`.
  2. Pantalla `/asistente` compila, pasa accesibilidad y E2E con modelo mock en la nube: `cd frontend/aquality-web && npm run lint && npm run build && npm run test` y `frontend/aquality-web/e2e/contenedor.sh`.
  3. Regresión y limpieza de secretos: `ruff check . && mypy && gitleaks dir . --redact --no-banner && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** validación visual de `/asistente` (`DESIGN.md`, claridad de procedencia y advertencias), confirmación de roles y `R-DEC-06`; aprobación del PR por el usuario.
- **Riesgos:** falsos negativos de expresiones regulares en direcciones colombianas libres (`Cra. 45 # 12-34`, veredas); fugas en trazas de depuración si se registra antes de `SEU` (mitigado pasando `SEU` antes de serializar/loguear).
- **Tamaño `[ESTIMACIÓN]`:** 1,4–1,7 semanas-persona (1 PR).

---

### E3c. Servicio de modelo local (`MOD`) sin egreso y corrida del banco `EVA` con modelo real sin Internet (`M5`)

- **Por qué:** el asistente solo demuestra soberanía (`R-PRI-04`) y exactitud (`R-PRI-01`, `R-PRI-05`) cuando un modelo de pesos abiertos con licencia verificada corre en red aislada sin acceso a Internet (`MOD`) y supera el banco de evaluación `EVA` (≥ 100 muestras) con mediciones reproducibles en hardware objetivo / nube (hito **`M5`**), nunca en los 8 GB de RAM del PC del usuario.
- **Qué `R-…` cumple:** `R-ETA-03` ("Hecho cuando" 2, 4, 5 y 6), `R-ARQ-02` (`MOD`, `EVA`), `R-DEC-03`, `R-PRI-01`, `R-PRI-04`, `R-PRI-05`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-MOD-01`–`G-MOD-10` y `G-EVA-08`–`G-EVA-16` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E3-14`, `G-E3-15` en [`docs/horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md`](../horizonte/guia-tecnica/06-E3-ASISTENTE-LOCAL.md);
  - `G-HAL-02`, `G-HAL-04 #10` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Servicio Docker `MOD` bajo perfil `modelo` (`docker-compose.yml` y `docker-compose.prod.yml`):**
     - **SI `R-DEC-03 = servidor_operador_cpu` (con Ollama):** añadir servicio con imagen fijada `ollama/ollama:0.40.22` (o `llama.cpp` `server-b13209` si se eligió en `E3p`) en red Docker interna `red_modelo` con **`internal: true`** (sin puerta de enlace a Internet), montaje de volumen externo de pesos y variable `MODELO_LOCAL_NOMBRE` vacía por defecto en `.env.example` (cualquier modelo específico vive fuera de git).
     - **SI `R-DEC-03 = equipo_nuevo_dedicado` (elegida en el ADR 0021):** el modelo corre en otro equipo, así que `internal: true` **no** protege el tramo entre los dos. Hacen falta cortafuegos o VLAN que solo dejen pasar a la plataforma hacia el puerto del modelo, sin salida a Internet desde ese equipo, más clave y cifrado (TLS). El servidor elegido es `llama.cpp` `server-b13209`; Ollama queda de alternativa.
     - **SI `R-DEC-03 = gpu_nvidia` en el mismo servidor:** red `internal: true`, añadiendo `deploy.resources.reservations.devices` NVIDIA o servicio `vllm:v0.35.0` únicamente si fue elegido en `E3p` (`ADR 0021`), manteniendo cero impacto cuando no se activa `--profile modelo`.
  2. **Integración `ORQ` → `MOD` y verificación de pesos (`G-HAL-04 #10`):** comprobar en arranque que no haya llamadas salientes de red desde `MOD` ni `agentes`, validar presencia de pesos locales y su SHA-256 (si `#10 = verificar`), registrar en `THIRD_PARTY_NOTICES.md` el aviso/licencia del servidor de inferencia y la licencia de los pesos (Apache-2.0 o MIT, ADR 0021) sin identificar nombre+versión en código. La huella completa se guarda fuera del repositorio (`G-HAL-04 #10`).
  3. **Hito `M5` — corrida de `EVA` modo `(b)` con modelo real sin Internet (en nube / hardware `R-DEC-03`; sin operador: máquina alquilada por horas, solo con datos sintéticos):** ejecutar `tests/ai_evaluation/run_ci.sh` contra `MOD` real con egreso cortado (`--internal` / firewall), medir fidelidad numérica (`100 %` obligatorio), tasa de selección correcta de herramienta, rechazo `A2`+inyección, aislamiento A/B y latencia p50/p95 por turno, fijando los umbrales reales en `tests/ai_evaluation/thresholds.json` *(actualizado desde `null` con cifras medidas, `R-PRI-05`)* y dejando `docs/verificaciones/<fecha>-m5-modelo-local/INFORME.md` *(nuevo)*.
- **Fuera de alcance:** telemetría SCADA (`E4`), borradores `A2` (`E5`), paquete instalable offline final (`E6b`), ejecución del perfil `--profile modelo` en el PC personal de 8 GB.
- **Archivos principales:**
  - `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`, `THIRD_PARTY_NOTICES.md`;
  - `src/api/services/assistant/local_model.py` *(nuevo)*, `src/core/config.py`;
  - `tests/ai_evaluation/thresholds.json`, `tests/test_e3_mod_aislamiento.py` *(nuevo)*;
  - `docs/verificaciones/<fecha>-m5-modelo-local/INFORME.md` *(nuevo)*.
- **Migraciones:** Ninguna.
- **Pruebas:** `tests/test_e3_mod_aislamiento.py` (comprobación de composición con red `internal: true`, bloqueo si falta variable o peso en arranque, cero llamadas externas), humo `analizar_cierre` vía `/asistente` contra `MOD` real en hardware/nube `R-DEC-03`, y corrida íntegra de `EVA` modo `(b)` sin Internet.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Composición valida red interna de `MOD` sin Internet y configuración neutra: `make compose-config && APP_ENV=test PYTHONPATH=src:. pytest tests/test_e3_mod_aislamiento.py -q`.
  2. Corrida real `EVA` modo `(b)` en hardware/nube `R-DEC-03` (red saliente cortada) obtiene **100 % fidelidad numérica y 100 % rechazo de controles negativos** en `summary.json`: `MODO_EVALUACION=local RED_CORTADA=1 tests/ai_evaluation/run_ci.sh`.
  3. Informe `M5` publicado con umbrales medidos en `umbrales.json`, `ruff`/`mypy` y `gitleaks` limpios: `ruff check . && mypy && gitleaks dir . --redact --no-banner`.
- **Compuertas humanas:** decisión **`R-DEC-03`** confirmada; revisión y aprobación por el usuario e ingeniero del informe `M5` y de los umbrales medidos antes de considerar `E3` cerrada.
- **Riesgos:** que un modelo cuantizado pequeño falle invocación de herramientas o invente cifras provocando bloqueo continuo del verificador (`0 %` falsos positivos vs usabilidad; mitigación: ajustar *prompt* de sistema y selección de familia abierta probada en hardware `R-DEC-03`); exceso de tiempo por turno en CPU pura (`> 45 s`).
- **Tamaño `[ESTIMACIÓN]`:** 1,2–1,6 semanas-persona (incluye calibración y mediciones `M5`; 1 PR).

---

### E4p. Deliberación tecnológica de motor de series de tiempo y conducto DMZ OT con el operador *(ADR)*

- **Por qué:** la etapa `E4` tiene abiertas decisiones irreversibles sobre el motor de almacenamiento/compresión de series (`R-DEC-04`: `pg_partman 5.5.1` en PostgreSQL puro vs `TimescaleDB 2.32.3`), el protocolo DMZ de solo lectura viable en la red del operador (`C1a` OPC UA vs `C1b` MQTT) y la política oficial de retención de telemetría cruda (`G-HAL-04 #16`: 7 días actuales frente a 13 meses). Resolverlo antes de codificar evita migrar particiones después o chocar con la licencia TSL §2.2 en producción.
- **Qué `R-…` cumple:** `R-ETA-04` (preparación técnica y acuerdo OT), `R-DEC-04`, `R-PRI-04`, `R-AUT-04`.
- **Qué `G-…` debe seguir:**
  - `G-SER-22`, `G-SER-30`, `G-ING-01`–`G-ING-05` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E4-01`–`G-E4-06` en [`docs/horizonte/guia-tecnica/07-E4-TELEMETRIA.md`](../horizonte/guia-tecnica/07-E4-TELEMETRIA.md);
  - `G-VER-14`–`G-VER-18` en [`docs/horizonte/guia-tecnica/02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md);
  - `G-HAL-01`, `G-HAL-02`, `G-HAL-04 #16`, `H-ING-01`, `H-ING-03`–`H-ING-05` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Benchmark y matriz jurídica de `R-DEC-04` (en la nube, con datos sintéticos equivalentes al volumen real del operador):**
     - **SI se evalúa `pg_partman 5.5.1` (recomendada salvo volumen crítico):** PostgreSQL puro (misma imagen `postgis/postgis:18-3.6`), sin riesgos de licencia TSL §2.2 para oferta SaaS futura, RLS nativa sin vistas `security_barrier` especiales y compatibilidad directa con `restore.sh` y `0033`.
     - **SI se evalúa `TimescaleDB 2.32.3` (`timescale/timescaledb-ha:pg18.7-ts2.32.3`):** documentar ganancia real de compresión columnar (11,7× en spike previo), complejidad de vistas `security_barrier` sobre `chunk`/hipertablas (`H-ING-01`), cambio de imagen base de PostgreSQL y requerimiento explícito de visto bueno jurídico sobre la cláusula TSL §2.2.
  2. **Encuesta técnica OT con el operador (`R-AUT-04`):** definir si el SCADA/PLC del operador expone lectura `OPC UA` (`C1a`, `asyncua==2.2.0` LGPL-3.0 sin modificar) o publica en broker `MQTT` (`C1b`, `eclipse-mosquitto:2.0.23` + `aiomqtt==2.5.1`) en su propia DMZ, regla de firewall (una sola dirección DMZ → Aquality HTTPS, cero puertos entrantes hacia OT) y modo de rotación del token `aqs_`.
  3. **Definir `G-HAL-04 #16` y comportamiento de llegada tardía (`H-ING-03`–`H-ING-05`):** acordar meses exactos de retención en crudo vs agregados horarios, retiro coordinado de la poda destructiva a 7 días (`limpiar_telemetria_raw`) y cómo se marcan o aceptan lecturas retrasadas > 10 min sin descartarlas silenciosamente.
  4. **Registrar decisiones:** redactar `docs/adr/0022-telemetria-dmz-y-series.md` *(nuevo)* y actualizar `docs/adr/README.md` y la tabla de este plan.
- **Fuera de alcance:** migraciones `0032`/`0033` (`E4a`/`E4b`), código de ingesta o conectores (`E4a`/`E4b`).
- **Archivos principales:**
  - `docs/adr/0022-telemetria-dmz-y-series.md` *(nuevo)* y `docs/adr/README.md`;
  - `docs/verificaciones/<fecha>-e4p-telemetria/INFORME.md` *(nuevo)*;
  - `docs/proximos-pasos/PLAN_MAESTRO.md` y `docs/proximos-pasos/plan.yaml`.
- **Migraciones:** Ninguna.
- **Pruebas:** verificación en la nube de imagen/extensión elegida sobre volumen sintético representativo (si se evalúa TimescaleDB, prueba de RLS + `security_barrier`) y comprobación de enlaces y requisitos.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `ADR 0022` cerrado con decisión explícita sobre `R-DEC-04`, conducto DMZ (`C1a`/`C1b`) y retención `G-HAL-04 #16`.
  2. Informe con estimación de disco/RAM y conformidad de ciberseguridad OT (`IEC 62443` / cero credenciales OT): `APP_ENV=test PYTHONPATH=src:. pytest tests/test_f10a_standard_layout.py -q`.
- **Compuertas humanas:** decisión **`R-DEC-04`** del usuario (y revisión jurídica si se inclina por `TimescaleDB`), confirmación `G-HAL-04 #16` y conformidad escrita del responsable OT del operador sobre `C1a`/`C1b`.
- **Riesgos:** que el operador no permita salida HTTPS desde su DMZ (requiere acuerdo de exportación por lotes o túnel saliente aprobado); elegir `TimescaleDB` sin revisión legal de TSL §2.2 bloqueando despliegue comercial futuro.
- **Tamaño `[ESTIMACIÓN]`:** 0,4–0,6 semanas-persona (1 PR documental/spike).

---

### E4a. Ingesta idempotente por lotes, calidad de datos, vigilancia A3 y cierre humano de alertas

- **Por qué:** el extremo actual de telemetría solo valida esquemas básicos sin clave de idempotencia ni autenticación `aqs_`, no califica explícitamente lecturas fuera de rango o congeladas, carece de tarea periódica de vigilancia `A3` sobre conectividad/deriva ni exige motivo al operador al cerrar una alerta (`R-BRE-07`, `R-ETA-04`, `R-AUT-01`).
- **Qué `R-…` cumple:** `R-ETA-04` ("Hecho cuando" 1, 2, 3 y 4), `R-ARQ-02` (`ING`), `R-AUT-01.03` (`A3`), `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E4-07`–`G-E4-18` y `G-E4-14` en [`docs/horizonte/guia-tecnica/07-E4-TELEMETRIA.md`](../horizonte/guia-tecnica/07-E4-TELEMETRIA.md);
  - `G-ING-01`–`G-ING-12` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02`, `G-HAL-04 #16` (`H-ING-03`–`H-ING-05`) y `G-E5-24` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Migración `0032_telemetria_conector`:**
     - Tablas/columnas para lotes idempotentes (`idempotencia_lotes` con llave `(organizacion_id, clave_idempotencia)`), registro de conectores/estado de latido (`conectores_telemetria`) y columna `calidad` en lecturas (`valida`, `fuera_de_rango`, `congelada`, `tardia`);
     - En tabla `alertas`, añadir columnas de cierre humano motivado (**`cierre_resultado`**, **`cierre_motivo`**, **`cerrada_por_id`**, **`cerrada_en`**) respetando `G-E5-24` para no repetirlas en `0036`;
     - Políticas RLS `aq_aislamiento`, entradas en `aq_permisos_rls` y **`downgrade()` real** hasta `0031_assistant`.
  2. **Ingesta idempotente y calidad (`src/api/services/telemetry_ingestion.py`, `src/api/routers/telemetry.py`):** aceptar `POST /api/v1/telemetry/ingestion` vía `usuario_o_cuenta(["admin", "operador", "ingeniero"], "telemetria:escribir")` fijando RLS y `app.cuenta_servicio_id` (`H-E5-03`); rechazar lotes duplicados idempotentes devolviendo el resumen previo sin duplicar filas; evaluar calidad (`fuera_de_rango`, sensor congelado, marca de dato tardío > 10 min según `E4p`); actualizar/retirar poda destructiva a 7 días (`limpiar_telemetria_raw`) conforme a `G-HAL-04 #16`.
  3. **Vigilancia programada `A3` (`vigilar_ingesta` en `src/api/tasks/telemetry_tasks.py`):** detectar pérdida de latido, caída de calidad o deriva prolongada sin actuación física ni borrado silencioso, abriendo alerta `origen='telemetria'`/`'ia_telemetria'` con evidencia estructurada y una sola alerta abierta por condición.
  4. **Contrato de cierre humano en alertas (`PATCH /api/v1/alerts/{id}/acknowledge`):** exigir en `src/api/schemas/alerts.py` y `src/api/services/alerts.py` los campos `cierre_resultado` y `cierre_motivo` (mínimo 10 caracteres útiles), registrar `cerrada_por_id` del usuario autenticado y actualizar `frontend/aquality-web/src/features/overview/components/AlarmQueue.tsx`, `GroupedAlerts.tsx`, `features/map/MapAlarmPanel.tsx`, `features/telemetry/TelemetryPanel.tsx` y `src/hooks/useActiveAlerts.ts` (conservando CRLF).
- **Fuera de alcance:** conector físico `asyncua`/`aiomqtt` en `conectores/dmz/` (`E4b`), particionado automático `pg_partman` o hipertablas `TimescaleDB` (`E4b`), órdenes de trabajo (`E5b`).
- **Archivos principales:**
  - `alembic/versions/0032_telemetria_conector.py` *(nuevo)*;
  - `src/api/services/telemetry_ingestion.py`, `src/api/services/alerts.py`;
  - `src/api/routers/telemetry.py`, `src/api/routers/alerts.py`, `src/api/schemas/alerts.py`;
  - `src/api/tasks/telemetry_tasks.py`, `src/core/config.py`;
  - `frontend/aquality-web/src/features/telemetry/TelemetryPanel.tsx`, `features/overview/components/AlarmQueue.tsx`, `GroupedAlerts.tsx`, `features/map/MapAlarmPanel.tsx`, `hooks/useActiveAlerts.ts`, `hooks/useTelemetry.ts`;
  - `tests/test_e4_ingesta.py` *(nuevo)*, `tests/test_e4_vigilancia_a3.py` *(nuevo)*, `tests/test_e4_alertas_cierre.py` *(nuevo)*.
- **Migraciones:** `0032_telemetria_conector`.
- **Pruebas:** `tests/test_e4_ingesta.py` (reintento idempotente del mismo lote, token `aqs_` válido/revocado/otro alcance, aislamiento A/B, datos congelados y tardíos), `tests/test_e4_vigilancia_a3.py` (silencio prolongado genera una sola alerta con evidencia), `tests/test_e4_alertas_cierre.py` (`cierre_motivo` < 10 chars → 422), Vitest en cierre de alertas y E2E en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Ingesta idempotente `aqs_`, vigilancia `A3` y cierre motivado probados: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e4_ingesta.py tests/test_e4_vigilancia_a3.py tests/test_e4_alertas_cierre.py tests/test_f13_organizations.py -q`.
  2. Migración `0032` reversible hasta `0014` y esquema coherente: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  3. Frontend y regresión total en la nube: `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh` + `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** revisión de los nuevos tipos/motivos de cierre con el operador/ingeniero y aprobación del PR por el usuario.
- **Riesgos:** que pruebas antiguas llamen `PATCH /alerts/{id}/acknowledge` sin cuerpo o motivo (actualizar las pruebas afectadas explícitamente en el mismo PR); sobrecarga si `vigilar_ingesta` corre sin índice temporal por red.
- **Tamaño `[ESTIMACIÓN]`:** 1,5–1,8 semanas-persona (1 PR).

---

### E4b. Particionado de series (`F19`), conector DMZ de solo lectura (`F18`) y prueba con volumen real (`M6`)

- **Por qué:** las series crecientes de telemetría requieren gestión automatizada de particiones y retención (`F19`) antes de operar 24/7, y el operador necesita un conector de solo lectura desplegable en su DMZ (`F18`) que empuje lotes hacia HTTPS sin exponer jamás credenciales OT ni aceptar escrituras en sentido inverso, validado con volumen real en el hito **`M6`**.
- **Qué `R-…` cumple:** `R-ETA-04` (F18, F19 y "Hecho cuando" 3, 5 y 6), `R-AUT-04`, `R-DEC-04`, `R-PRI-04`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E4-19`–`G-E4-28` en [`docs/horizonte/guia-tecnica/07-E4-TELEMETRIA.md`](../horizonte/guia-tecnica/07-E4-TELEMETRIA.md);
  - `G-SER-01`–`G-SER-30` e `G-ING-06`–`G-ING-15` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02` (`H-E4-04` reversibilidad real de `0033` hasta `0014`, `H-ING-01`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Migración `0033` según `R-DEC-04` (`ADR 0022`, `G-SER-22`, `H-E4-04`):**
     - **SI `R-DEC-04 = pg_partman`:** implementar `alembic/versions/0033_telemetria_partman.py` *(nuevo)* instalando/configurando `pg_partman 5.5.1` (partición mensual/semanal automática sobre la tabla particionada, retención acordada en `E4p`, política RLS nativa preservada y **`downgrade()` real completo** sin `NotImplementedError`, probado hasta `0014`).
     - **SI `R-DEC-04 = TimescaleDB` (solo con visto bueno jurídico a TSL §2.2 en `E4p`):** implementar `alembic/versions/0033_telemetria_timescaledb.py` *(nuevo)* (`timescale/timescaledb-ha:pg18.7-ts2.32.3`), hipertabla y compresión columnar, vistas `security_barrier` + `REVOKE` sobre la tabla base (`H-ING-01`) y **`downgrade()` real** que reconstruya/preserve el esquema estándar hacia `0032` y `0014`.
  2. **Mantenimiento de particiones (`src/api/services/partitioning.py`, `src/api/tasks/partition_tasks.py`):** actualizar mantenimiento programado sin pérdidas silenciosas y medir compresión/tamaño con `scripts/measure_partitioning.py`.
  3. **Conector DMZ de solo lectura (`conectores/dmz/` *(nuevo)*, `F18`):** empaquetado independiente para la DMZ del operador con cola local temporal ante cortes de enlace (buffer en disco limitado y FIFO, reintento con `clave_idempotencia`) y empuje HTTPS TLS con token `aqs_` (`telemetria:escribir`):
     - **SI conducto en `E4p` = `C1a` (OPC UA):** cliente `asyncua==2.2.0` (uso sin modificar LGPL-3.0) leyendo únicamente nodos listados en manifiesto declarativo (prohibido implementar método `write_value`/equivalente).
     - **SI conducto en `E4p` = `C1b` (MQTT):** suscriptor `aiomqtt==2.5.1` contra `eclipse-mosquitto:2.0.23` con ACL de solo lectura (`topic read`), prohibido publicar órdenes hacia temas OT.
  4. **Prueba negativa de ciberseguridad OT y volumen `M6`:** verificar estáticamente y en pruebas integradas en la nube que el conector DMZ rechaza cualquier configuración de escritura, conserva aislamiento total en cortes simulados y sostiene el volumen real/sintético acordado (`docs/verificaciones/<fecha>-m6-telemetria/INFORME.md` *(nuevo)*).
- **Fuera de alcance:** despliegue en la nube pública (`E6c`), generación automática de órdenes de trabajo (`E5b`).
- **Archivos principales:**
  - `alembic/versions/0033_telemetria_partman.py` o `0033_telemetria_timescaledb.py` *(nuevo, uno según `R-DEC-04`)*;
  - `src/api/services/partitioning.py`, `src/api/tasks/partition_tasks.py`, `scripts/measure_partitioning.py`;
  - `conectores/dmz/` *(nuevo: `README.md`, `Dockerfile`, `requirements-dmz.txt`, `requirements-dmz.lock`, lector `C1a`/`C1b`, buffer/enviador HTTPS, `tests/`)*;
  - `docker-compose.yml` / `docker-compose.prod.yml` *(solo si `R-DEC-04 = TimescaleDB` en perfil/imagen)* y `THIRD_PARTY_NOTICES.md`;
  - `tests/test_e4_particionado.py` *(nuevo)*, `tests/test_e4_conector_dmz.py` *(nuevo)*, `docs/verificaciones/<fecha>-m6-telemetria/INFORME.md` *(nuevo)*.
- **Migraciones:** `0033_telemetria_partman` o `0033_telemetria_timescaledb` *(uno solo; el número `0033` no se repite)*.
- **Pruebas:** `tests/test_e4_particionado.py` (creación de nuevas particiones, retención, aislamiento RLS/vistas, `downgrade 0014` → `upgrade head`), `tests/test_e4_conector_dmz.py` (corte y recuperación sin duplicados, prueba negativa prohibiendo escritura OT), más prueba de volumen `M6` en la nube (`scripts/seed_test_telemetry.py` / `scripts/measure_partitioning.py`).
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Particionado/retención e aislamiento RLS verificados y `downgrade 0014` verde: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e4_particionado.py tests/test_f13_organizations.py -q && PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head`.
  2. Conector DMZ supera pruebas de corte de red, idempotencia y prueba negativa sin capacidad de escritura OT: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e4_conector_dmz.py -q`.
  3. Rendimiento de volumen (`M6`), `ruff`, `mypy`, `gitleaks` y suite completa en verde en la nube: `PYTHONPATH=src:. python scripts/measure_partitioning.py && ruff check . && mypy && gitleaks dir . --redact --no-banner && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** decisión **`R-DEC-04`** confirmada; prueba negativa OT firmada/verificada con el equipo del operador en su DMZ piloto; aprobación del informe `M6` y PR por el usuario.
- **Riesgos:** degradación al consultar series largas en PostgreSQL sin índices BRIN/B-tree adecuados o exceso de almacenamiento sin compresión; rechazo del cortafuegos OT del operador hacia el dominio Aquality.
- **Tamaño `[ESTIMACIÓN]`:** 1,8–2,2 semanas-persona (1 PR).

---

### E5a. Marca transaccional de reautenticación, registro normativo versionado (`F22`) y motor de borradores A2

- **Por qué:** el marco `R-AUT-02` exige que ningún cambio normativo ni ningún borrador `A2` generado por el asistente pueda ascender a documento oficial sin reautenticación humana en la misma transacción de base de datos, y que los textos normativos (`Res. 0330 de 2017`, `Res. 0799 de 2021`, CRA) residan en un registro versionado verificable desde `consultar_norma` 2.0.0 (`F22`, `R-ETA-05`).
- **Qué `R-…` cumple:** `R-ETA-05` ("Hecho cuando" 1, 2 y 3), `R-AUT-01.02` (`A2`), `R-PRI-01`, `R-PRI-02`, `R-DEC-07`.
- **Qué `G-…` debe seguir:**
  - `G-E5-01`–`G-E5-16` en [`docs/horizonte/guia-tecnica/08-E5-FLUJOS-APROBACION.md`](../horizonte/guia-tecnica/08-E5-FLUJOS-APROBACION.md);
  - `G-REG-01`–`G-REG-10` y `G-HER-12` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02` (`H-E5-01`–`H-E5-03`, `H-E5-06`: GUC `app.reautenticacion` y `app.agente_ejecucion`, `consultar_norma` 2.0.0) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Marca transaccional y guardias (`src/api/services/signature.py`, `rls.py`):** implementar `app.reautenticacion` (`SET LOCAL`) obligatoria dentro de la transacción de promoción de `A2` a oficial y reglas, más GUC `app.agente_ejecucion` + `ejecucion_uuid` (`H-E5-02`/`H-E5-06`) impidiendo por disparador en PostgreSQL que una sesión agéntica promocione directamente un borrador.
  2. **Registro normativo versionado (`0034_registro_normativo`, `F22`):** crear tablas `normas_regulatorias` y `normas_articulos` (con fuente oficial, fecha vigencia, estado `vigente`/`derogada`/`pendiente_cotejo`, hash SHA-256 del texto literal y enlace a `docs/normativa/RES_0330_2017_texto_literal.md`), disparadores de bloqueo tras publicación, RLS/lectura controlada y **`downgrade()` real**. Actualizar `src/api/services/regulatory.py` y `src/api/services/herramientas/consultar_norma.py` a **versión 2.0.0** (`H-E5-01`, actualizando su esquema dorado).
  3. **Motor de borradores `A2` (`0035_borradores_agente`):** crear tabla `borradores_agente` (`tipo`: `'memoria_tecnica_auditoria'` o `'nota_normativa'`, `estado`: `'borrador'`/`'aprobado'`/`'rechazado'`, `contenido_json`, `procedencia_reg_id`, `ejecucion_uuid`, `aprobado_por_id`, `documento_oficial_id` nullable), disparador que impida pasar a `'aprobado'` sin `app.reautenticacion = 'on'` y con `app.agente_ejecucion` activo, fila en `aq_permisos_rls` y **`downgrade()` real**.
  4. **Un único camino hacia oficial (`src/api/services/borradores.py` *(nuevo)* y modo `lanzar` en `auditar_proyecto`):** endpoints `/api/v1/borradores` (crear desde sesión `A1`/`A2`, previsualizar con marcas claras `"BORRADOR — NO OFICIAL"`, aprobar con `password` + `reautenticar` produciendo registro en `documentos_firmados` en la misma transacción, o rechazar con motivo) y endpoints de consulta `/api/v1/normativa` (`src/api/routers/normativa.py` *(nuevo)*).
- **Fuera de alcance:** órdenes de trabajo desde alertas (`E5b`), pantallas web completas `/borradores` y `/ordenes` (`E5b`), banco `EVA` ampliado para `A2` (`E5b`).
- **Archivos principales:**
  - `alembic/versions/0034_registro_normativo.py` *(nuevo)*, `0035_borradores_agente.py` *(nuevo)*;
  - `src/api/services/regulatory.py`, `src/api/services/signature.py`, `src/api/services/borradores.py` *(nuevo)*, `src/api/services/audit/service.py`;
  - `src/api/services/herramientas/consultar_norma.py`, `auditar_proyecto.py`, `src/api/core/rls.py`;
  - `src/api/routers/borradores.py` *(nuevo)*, `src/api/routers/normativa.py` *(nuevo)*, `src/api/schemas/borradores.py` *(nuevo)*, `src/api/main.py`;
  - `tests/golden/herramientas/consultar_norma.json`;
  - `tests/test_e5_guardias_bd.py` *(nuevo)*, `tests/test_e5_normativa.py` *(nuevo)*, `tests/test_e5_borradores.py` *(nuevo)*.
- **Migraciones:** `0034_registro_normativo`, `0035_borradores_agente`.
- **Pruebas:** `tests/test_e5_guardias_bd.py` (intento directo por SQL/agente sin `app.reautenticacion` rechazado en PostgreSQL; intento con `app.agente_ejecucion` rechazado aunque simule bandera), `tests/test_e5_normativa.py` (`consultar_norma` 2.0.0 devuelve texto literal cotejado y falla cerrado ante artículos `[NO VERIFICADO]`), `tests/test_e5_borradores.py` (ciclo borrador → aprobación transaccional con contraseña → documento oficial), y `downgrade 0014` → `upgrade head` en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Disparadores de BD bloquean promoción `A2` sin reautenticación humana en la misma transacción: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e5_guardias_bd.py tests/test_e5_borradores.py -q`.
  2. Registro normativo versionado y herramienta `consultar_norma` 2.0.0 validados sin inventar artículos: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e5_normativa.py tests/test_e2_herramientas_contrato.py -q`.
  3. Migraciones `0034`–`0035` reversibles hasta `0014` y calidad total en la nube: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/`.
- **Compuertas humanas:** cotejo con ingeniero civil y asesor de los textos cargados desde `R-DEC-07` en `normas_articulos`; aprobación del PR por el usuario.
- **Riesgos:** ruptura inadvertida de `consultar_norma` v1 si algún cliente esperaba esquema anterior (mitigado actualizando `tests/golden/herramientas/` y tests en el mismo PR); olvido de `SET LOCAL` en alguna ruta transaccional (probado por disparador en PostgreSQL).
- **Tamaño `[ESTIMACIÓN]`:** 1,8–2,1 semanas-persona (1 PR).

---

### E5b. Órdenes de trabajo desde alertas sin escritura OT, pantallas `/borradores` y `/ordenes`, `EVA` A2 y revisión

- **Por qué:** completa el ciclo operativo asistido (`E5`): permite convertir alertas atendidas o recomendaciones de inspección en órdenes de trabajo internas trazables (`0036_ordenes_trabajo`) sin tocar ni escribir en sistemas OT (`R-AUT-04`), entrega las pantallas web `/borradores`, `/normativa` y `/ordenes` bajo `DESIGN.md`, amplía `EVA` con muestras `A2` (`borrador_a2.jsonl`), y ejecuta la revisión cualitativa de ≥ 10 borradores con el ingeniero del piloto (`R-ETA-05`).
- **Qué `R-…` cumple:** `R-ETA-05` ("Hecho cuando" 3, 4 y 5), `R-AUT-01.02` (`A2`), `R-AUT-04`, `R-PRI-01`, `R-PRI-02`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E5-17`–`G-E5-31` y `G-E5-14` en [`docs/horizonte/guia-tecnica/08-E5-FLUJOS-APROBACION.md`](../horizonte/guia-tecnica/08-E5-FLUJOS-APROBACION.md);
  - `G-EVA-07` y `G-EVA-14` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E5-24` (sin duplicar columnas de cierre en `alertas`) y `G-HAL-04 #17`–`#18` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Migración `0036_ordenes_trabajo` (`G-E5-24`):** crear tabla `ordenes_trabajo` vinculada a `redes`, `alertas` (opcional), `visitas` (opcional) y `borradores_agente` (opcional), con estados (`abierta`, `asignada`, `en_campo`, `"Reportada como completada"` según `G-HAL-04 #17`, `cerrada`) y prohibición estructural de escritura hacia sistemas SCADA/OT (`tipo` meramente de campo/mantenimiento/inspección), RLS `aq_aislamiento`, `aq_permisos_rls` y **`downgrade()` real** hasta `0035_borradores_agente` **sin alterar nuevamente la tabla `alertas`** (`G-E5-24`).
  2. **Servicios y endpoints de órdenes:** `src/api/services/ordenes_trabajo.py` *(nuevo)*, `src/api/routers/ordenes.py` *(nuevo)*, `src/api/schemas/ordenes.py` *(nuevo)* (`POST/GET/PATCH /api/v1/ordenes`), respetando los roles confirmados en `G-HAL-04 #18` y bitácora en cada cambio de estado.
  3. **Frontend de E5 (conservando CRLF):** `frontend/aquality-web/src/app/(platform)/borradores/page.tsx` *(nuevo)* (diferencias lado a lado frente a texto base, procedencia de herramientas, diálogo `CampoReautenticacion` obligatorio al promocionar a oficial), `/normativa/page.tsx` *(nuevo, consulta de versiones y artículos cotejados)* y `/ordenes/page.tsx` *(nuevo, creación desde alertas y seguimiento `"Reportada como completada"`)*.
  4. **Ampliación `EVA` A2 y campaña de revisión con ingeniero:** añadir `tests/ai_evaluation/datasets/draft_a2.jsonl` *(nuevo)* y scorer de citas/no-autopromoción; generar ≥ 10 borradores de memoria técnica de auditoría y nota normativa sobre casos reales del piloto (o casos sintéticos si no aplica piloto), registrar revisión/calificación humana del ingeniero del piloto en `docs/verificaciones/<fecha>-e5-borradores/INFORME.md` *(nuevo)*.
- **Fuera de alcance:** empaquetado sin Internet (`E6b`), cambios en CI pesado (`E6a`), ejecución automática en SCADA (`A4` prohibido).
- **Archivos principales:**
  - `alembic/versions/0036_ordenes_trabajo.py` *(nuevo)*;
  - `src/api/services/ordenes_trabajo.py` *(nuevo)*, `src/api/routers/ordenes.py` *(nuevo)*, `src/api/schemas/ordenes.py` *(nuevo)*, `src/api/main.py`;
  - `frontend/aquality-web/src/app/(platform)/borradores/page.tsx` *(nuevo)*, `normativa/page.tsx` *(nuevo)*, `ordenes/page.tsx` *(nuevo)*, `src/features/borradores/*` *(nuevo)*, `src/features/ordenes/*` *(nuevo)*, `src/components/layout/modules.ts`;
  - `tests/test_e5_ordenes.py` *(nuevo)*, `tests/ai_evaluation/datasets/draft_a2.jsonl` *(nuevo)*, `docs/verificaciones/<fecha>-e5-borradores/INFORME.md` *(nuevo)*.
- **Migraciones:** `0036_ordenes_trabajo` (cabeza completa del esquema V2).
- **Pruebas:** `tests/test_e5_ordenes.py` (RLS A/B, flujo completo alerta → orden → `"Reportada como completada"` sin tocar SCADA), Vitest + `axe` + `e2e/contenedor.sh` sobre `/borradores`, `/normativa` y `/ordenes`, corrida de `EVA` modo `(a)`/`(b)` en la nube y `downgrade 0014` → `upgrade head`.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Órdenes aisladas por RLS y sin duplicar columnas de `alertas`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e5_ordenes.py tests/test_f13_organizations.py -q`.
  2. Cadena completa `0001`–`0036` reversible hasta `0014` y coincidente con comparación de esquemas: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.compare_schemas --url-admin "$DATABASE_URL"`.
  3. Frontend, E2E y `EVA` A2 en verde en la nube: `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh` + `tests/ai_evaluation/run_ci.sh`.
  4. Revisión documentada de ≥ 10 borradores por el ingeniero del piloto en `docs/verificaciones/<fecha>-e5-borradores/INFORME.md` *(nuevo)*.
- **Compuertas humanas:** confirmación `G-HAL-04 #17`–`#18`; revisión escrita de ≥ 10 borradores por el **ingeniero del piloto**; aprobación del PR por el usuario.
- **Riesgos:** fatiga del ingeniero revisando ≥ 10 borradores si no se preparan casos útiles del piloto; errores de CRLF o accesibilidad en vistas comparativas de documentos.
- **Tamaño `[ESTIMACIÓN]`:** 1,7–2,1 semanas-persona (1 PR).

---

### E6p. Deliberación tecnológica de despliegue, mapa base sin Internet, TLS offline y licencias de paquete *(ADR)*

- **Por qué:** el empaquetado sin Internet (`F20`, `E6b`) necesita cerrar definiciones prácticas de infraestructura y cumplimiento legal antes de generar el paquete TAR instalable: modo definitivo (`R-DEC-05`), cómo ve el mapa el operador sin conexión a CARTO/ArcGIS (`G-DES-14`), estrategia de certificados TLS internos sin Let's Encrypt (`G-DES-12`), qué componentes opcionales incluye el paquete (Grafana, Uptime Kuma) y verificación jurídica final de avisos de terceros (`G-DES-18`, `G-HAL-04 #19`).
- **Qué `R-…` cumple:** `R-ETA-06` (preparación `F20`), `R-DEC-05`, `R-PRI-04`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-E6-06`–`G-E6-09` en [`docs/horizonte/guia-tecnica/09-E6-DESPLIEGUE.md`](../horizonte/guia-tecnica/09-E6-DESPLIEGUE.md);
  - `G-DES-01`–`G-DES-18` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04 #19` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Mapa base sin Internet (`G-DES-14`):** comparar y decidir entre: (a) solo geometría de red local (`teselas` de Aquality sobre fondo neutro `DESIGN.md` cuando `NEXT_PUBLIC_MAPA_SIN_INTERNET=1`, sin llamadas a `basemaps.cartocdn.com` ni ArcGIS); o (b) servidor local de teselas de relieve/cartografía base con fuente con licencia abierta no-ODbL empaquetable.
  2. **TLS offline (`G-DES-12`, `G-E6`):** elegir para cada instalación del operador entre importar certificados emitidos por la PKI corporativa del operador (recomendado si la tiene) o CA interna de Caddy (`tls internal`) respaldando obligatoriamente `/data/caddy/pki`.
  3. **Alcance de observabilidad en paquete (`G-HAL-04 #19`):** confirmar si Grafana/Loki/Uptime Kuma forman un módulo separado o un flag de instalación para no castigar servidores pequeños, y actualizar `GUIA_BACKUP_RESTORE.md` en lo conceptual respecto al volumen PKI.
  4. **Revisión de avisos legales (`G-DES-18`):** inventariar licencias de todas las imágenes incluidas en el paquete offline (SeaweedFS Apache-2.0, Caddy Apache-2.0, PostGIS GPL/PostgreSQL, Ollama MIT, pesos Apache-2.0, librerías DMZ LGPL-3.0 sin modificar).
  5. **Redactar `docs/adr/0023-paquete-sin-internet-y-tls-local.md` *(nuevo)*** y actualizar `docs/adr/README.md`.
- **Fuera de alcance:** construir los scripts `paquete_crear.sh`/`paquete_instalar.sh` (`E6b`) o aprovisionar nube (`E6c`).
- **Archivos principales:**
  - `docs/adr/0023-paquete-sin-internet-y-tls-local.md` *(nuevo)* y `docs/adr/README.md`;
  - `docs/verificaciones/<fecha>-e6p-despliegue/INFORME.md` *(nuevo)*;
  - `docs/proximos-pasos/PLAN_MAESTRO.md` y `docs/proximos-pasos/plan.yaml`.
- **Migraciones:** Ninguna.
- **Pruebas:** verificación de cadena de dependencias y licencias (`scripts/generate_third_party_notices.py --verificar`) y comprobación en navegador sin salida externa de que la UI no depende de dominios bloqueados.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `ADR 0023` aprobado con decisiones firmes sobre `R-DEC-05`, mapa base sin Internet, TLS offline y `G-HAL-04 #19`.
  2. Lista completa de licencias sin conflictos ODbL/GPL-contaminante ni deuda sin declarar en `THIRD_PARTY_NOTICES.md`: `PYTHONPATH=src:. python scripts/generate_third_party_notices.py --verificar` (o script de revisión).
- **Compuertas humanas:** decisión **`R-DEC-05`** y **`G-HAL-04 #19`** por el usuario; visto bueno de cumplimiento/licencias si hay componentes especiales.
- **Riesgos:** descubrir tarde que MapLibre o algún servicio de fuentes/iconos intenta descargar estilos remotos cuando no hay Internet; olvidar el respaldo de la CA interna dejando inutilizables los clientes instalados tras un siniestro.
- **Tamaño `[ESTIMACIÓN]`:** 0,4–0,5 semanas-persona (1 PR documental).

---

### E6b. Paquete de instalación sin Internet (`F20`), TLS sin ACME, respaldo PKI Caddy y prueba en VM limpia (`M7`)

- **Por qué:** el principio `R-PRI-04` obliga a que Aquality pueda instalarse, actualizarse y recuperarse completamente **sin acceso a Internet** mediante un único código fuente (`ADR 0006`, `F20`), verificando digests inmutables (`SHA256SUMS`), respaldo automático de certificados PKI de Caddy, mapa funcional sin dependencias externas y prueba en máquina virtual o `docker:29-dind` totalmente aislada de la red en la nube (**`M7`**).
- **Qué `R-…` cumple:** `R-ETA-06` (F20, "Hecho cuando" 1, 2, 3, 4 y 6), `R-PRI-04`, `R-PRI-06`, `R-DEC-03`, `R-DEC-05`.
- **Qué `G-…` debe seguir:**
  - `G-E6-10`–`G-E6-17` y `G-E6-14` en [`docs/horizonte/guia-tecnica/09-E6-DESPLIEGUE.md`](../horizonte/guia-tecnica/09-E6-DESPLIEGUE.md);
  - `G-DES-01`–`G-DES-18` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Generador e instalador de paquete offline (`scripts/paquete_crear.sh` *(nuevo)* y `scripts/paquete_instalar.sh` *(nuevo)*):**
     - `paquete_crear.sh`: exporta imágenes fijadas por digest (con opción de incluir/excluir bloque `MOD` según `R-DEC-03` y observabilidad según `E6p`), ruedas/artefactos requeridos, migraciones, scripts, `docker-compose.prod.yml` + generador de `docker-compose.override.yml` por digest (sin bifurcar código), y firma `SHA256SUMS`;
     - `paquete_instalar.sh`: verifica `SHA256SUMS`, carga imágenes en entorno sin red (`docker load`), genera/preserva secretos en `.env` (sin valores fijos), ejecuta migraciones y valida arranque con `scripts/humo_produccion.sh`.
  2. **TLS offline, `Caddyfile` modular y respaldo PKI (`G-DES-12`):** refactorizar `Caddyfile` con `import` modular (`Caddyfile` estándar ACME vs bloque `tls internal` / PKI corporativa según `E6p`); ampliar `scripts/respaldo.sh`, `scripts/restore.sh` y `docs/operacion/GUIA_BACKUP_RESTORE.md` para respaldar `/data/caddy/pki` y probar su restauración completa (`prueba_restauracion.sh`).
  3. **Mapa base y fuentes sin Internet (`G-DES-14`, `frontend/aquality-web/src/lib/maplibre/baseStyle.ts`, `src/app/layout.tsx`):** implementar el modo decidido en `E6p` (cero peticiones salientes a dominios externos en pruebas offline).
  4. **Documentación y avisos (`docs/operacion/GUIA_INSTALACION_SIN_INTERNET.md` *(nuevo)* y `THIRD_PARTY_NOTICES.md`):** actualizar avisos de terceros (incluyendo SeaweedFS y pesos) y guía paso a paso de instalación, actualización de versión y rollback sin Internet.
  5. **Prueba en VM limpia / `docker:29-dind` sin Internet en la nube (`M7`):** correr instalación desde cero sobre entorno Docker limpio sin egreso ni resolución DNS pública (`tests/test_paquete_override.py` *(nuevo)* + prueba `e2e/contenedor.sh` mínima + `prueba_restauracion.sh` + lectura y firma de informe en `docs/verificaciones/<fecha>-m7-offline/INFORME.md` *(nuevo)*).
- **Fuera de alcance:** aprovisionamiento en AWS/Azure/GCP (`E6c`).
- **Archivos principales:**
  - `scripts/paquete_crear.sh` *(nuevo)*, `scripts/paquete_instalar.sh` *(nuevo)*;
  - `Caddyfile`, `docker-compose.prod.yml`, `scripts/respaldo.sh`, `scripts/restore.sh`, `scripts/prueba_restauracion.sh`;
  - `frontend/aquality-web/src/lib/maplibre/baseStyle.ts`, `src/app/layout.tsx`, `src/app/(platform)/map/**`;
  - `docs/operacion/GUIA_INSTALACION_SIN_INTERNET.md` *(nuevo)*, `docs/operacion/GUIA_BACKUP_RESTORE.md`, `THIRD_PARTY_NOTICES.md`, `docs/verificaciones/<fecha>-m7-offline/INFORME.md` *(nuevo)*;
  - `tests/test_paquete_override.py` *(nuevo)*.
- **Migraciones:** Ninguna (cabeza sigue en `0036_ordenes_trabajo`).
- **Pruebas:** `tests/test_paquete_override.py` (validez de digests y override sobre `docker-compose.prod.yml`), instalación de punta a punta en `docker:29-dind` sin Internet verificando `SHA256SUMS`, arranque limpio, simulación, asistente (si `R-DEC-03` aplica), captura PKI + `prueba_restauracion.sh`, y navegador sin peticiones salientes fallidas ni errores de consola. Todo en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Override por digest e integridad del paquete verificados automáticamente: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_paquete_override.py tests/test_f01_deployment.py -q`.
  2. Instalación en `docker:29-dind` / VM aislada sin Internet verifica `SHA256SUMS`, migra de `0001` a `head` (`0036`) y supera humo HTTPS + respaldo/restauración con PKI: `SIN_INTERNET=1 bash scripts/paquete_instalar.sh --verificar-prueba && scripts/prueba_restauracion.sh`.
  3. Mapa y UI completos cargan sin intentos de conexión a Internet ni violaciones `axe`: `cd frontend/aquality-web && npm run lint && npm run build && npm run test` y `frontend/aquality-web/e2e/contenedor.sh`.
  4. `ruff check . && mypy && gitleaks dir . --redact --no-banner` limpios y `docs/verificaciones/<fecha>-m7-offline/INFORME.md` *(nuevo)* completado.
- **Compuertas humanas:** validación por el usuario de la `GUIA_INSTALACION_SIN_INTERNET.md`, informe `M7` y PR.
- **Riesgos:** tamaño elevado del archivo comprimido si incluye pesos del modelo local (mitigado separando opcionalmente el artefacto de pesos con su propio `SHA256SUMS`); rotura de rutas Caddy al incluir módulos offline vs ACME.
- **Tamaño `[ESTIMACIÓN]`:** 2,0–2,4 semanas-persona (1 PR).

---

### E6c. Despliegue en nube pública en el proveedor del primer contrato (`F21a`, fase final condicional)

- **Por qué:** el `ADR 0006` y `R-ETA-06` (`F21a`) determinan que Aquality mantiene un único código adaptable a tres destinos (local, servidor del operador sin Internet y nube pública al final), pero **solo se construye infraestructura gestionada en nube pública cuando el primer contrato así lo exige** (`SI R-DEC-05 = nube` o híbrido), evitando mantener Terraform/IaC muerto en `main`.
- **Qué `R-…` cumple:** `R-ETA-06` (F21a, "Hecho cuando" 5 y 6), `R-PRI-03`, `R-PRI-04`, `R-PRI-06`, `R-DEC-05`.
- **Qué `G-…` debe seguir:**
  - `G-E6-15`–`G-E6-17` en [`docs/horizonte/guia-tecnica/09-E6-DESPLIEGUE.md`](../horizonte/guia-tecnica/09-E6-DESPLIEGUE.md);
  - `G-DES-01`–`G-DES-18` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  - **SI `R-DEC-05 = servidor_operador` (solo on-premise sin contrato en nube pública):** esta fase queda en estado **`descartada`** (o diferida explícitamente en `plan.yaml`) cerrando `E6` tras `E6b` sin código muerto de nube.
  - **SI `R-DEC-05 = nube` (proveedor del primer contrato definido):**
    1. Declarar infraestructura como código mínima e idempotente (p. ej. Terraform/OpenTofu + variables externas fuera de git) para PostgreSQL 18 + PostGIS 3.6 administrado o dedicado (compatible con `R-DEC-04`), Valkey/Redis, almacenamiento de objetos `S3`/`Azure Blob` vía el `AlmacenObjetos` existente, TLS administrado y red privada para `MOD` / `/mcp/` (jamás exponer `/mcp/` ni `MOD` a Internet público).
    2. Añadir manifiestos mínimos y guía `docs/operacion/GUIA_DESPLIEGUE_NUBE.md` *(nuevo)* validando que la **misma imagen** del código (`Dockerfile.prod`, sin bifurcaciones `ADR 0006`) arranca y pasa humo y respaldo cifrado hacia almacén remoto (`age` + verificación `restore.sh`).
    3. Dejar informe de verificación de puesta en marcha en `docs/verificaciones/<fecha>-f21a-nube/INFORME.md` *(nuevo)*.
- **Fuera de alcance:** soporte simultáneo multi-nube no contratado (`F21b` retirada hasta que exista segundo proveedor contratado), reescritura de la pila de aplicación para servicios propietarios que rompan `E6b`.
- **Archivos principales:**
  - `infra/` *(nuevo, solo si `R-DEC-05 = nube`)* y `docs/operacion/GUIA_DESPLIEGUE_NUBE.md` *(nuevo)*;
  - `docs/verificaciones/<fecha>-f21a-nube/INFORME.md` *(nuevo)*;
  - `.env.example` *(variables documentadas sin secretos)*.
- **Migraciones:** Ninguna (solo aplica `0001`–`0036` mediante `python -m scripts.migrations`).
- **Pruebas:** validación sintáctica/plan de IaC, despliegue en entorno staging/nube del proveedor contratado, verificación de que `/mcp/` no responde desde Internet, `BASE_URL=https://<dominio> scripts/humo_produccion.sh` y prueba de restauración cifrada.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `SI R-DEC-05 = nube`: el mismo código y las mismas imágenes de `E6b` arrancan en la nube del contrato y superan humo HTTPS y restauración de respaldo: `BASE_URL=https://<dominio> scripts/humo_produccion.sh && scripts/prueba_restauracion.sh`.
  2. `/mcp/` y el servicio de modelo local no están expuestos públicamente en el perímetro externo.
  3. Escaneo sin secretos ni modelos y calidad en verde: `ruff check . && gitleaks dir . --redact --no-banner`.
- **Compuertas humanas:** decisión **`R-DEC-05 = nube`** confirmada por contrato real; aprobación de costos de nube y PR final por el usuario.
- **Riesgos:** introducir acoplamientos específicos de proveedor que rompan la portabilidad offline de `E6b` (`ADR 0006`); exposición involuntaria de puertos internos (`/mcp/`, PostgreSQL, Valkey).
- **Tamaño `[ESTIMACIÓN]`:** 1,2–1,6 semanas-persona (si aplica por contrato; 1 PR).

---

## 5. Hitos de verificación (nube primero y comprobación ligera en el PC)

Dado el límite de memoria del PC del usuario (`8 GB` totales / `5 GB` en WSL2, `§1.3`), toda carga de suite completa, contenedores pesados, almacenamiento de objetos, evaluación `EVA` o modelo local corre **en la nube**. El PC queda reservado exclusivamente para comprobaciones de experiencia visual real y validación manual imposible de simular en entorno remoto, **siempre sin levantar los perfiles pesados (`--profile ml`, `--profile monitoreo`, `--profile modelo`)**.

| Hito | Cuándo | Qué corre en la nube (obligatorio) | Qué verifica el usuario en su PC (ligero) o campo | Compuerta asociada |
|---|---|---|---|---|
| **`M2c`** | Al cerrar **`E0p`** | Suite completa sobre `main` (`pytest`, `mypy`, `ruff`, `Vitest`, `e2e/contenedor.sh`, `humo_produccion.sh`, `prueba_restauracion.sh`), medición en frío de `4.981` nudos (`cerete_v9`), SHA-256 `red_activa.inp` | Capturas `04-auditoria` y `02-anadir-red` con CARTO real, conversión a MP4 del video y rotación de contraseñas locales `admin`/Grafana. No bloquean `E0i1`, pero sí `E0d` | Informe `m2-nube` + respuestas `G-HAL-04` `#1`–`#4` |
| **`M2e`** | Al cerrar **`E0e`** (`E0` sin operador) | Todo lo de `M3` que no depende de un operador: regresión de `E0i1`–`E0c`, instalación limpia, humo, restauración y línea base técnica con la red de demostración | Recorrido visual por rol, lectura del QR desde el teléfono (si hay servidor con dominio) y revisión del paquete para el operador | Informe de ensayo. **No abre `R-COMP-01`** |
| **`M3`** | Al cerrar **`E0d`** (`E0` completa) | Regresión total de `E0i1`–`E0i4` (`0020b_english_schema` reversible hasta `0014`, `test_english_code_standard.py`, conservación SHA-256 de dictámenes) y `E0a`–`E0c` (`access_logs` inmutable, `"Orden registrada"`, teselas API RLS, `statement_timeout`, cuentas `aqs_`, vistas BI, `0001`–`0025` reversibles hasta `0014`) | Revisión visual de teselas API en Chrome + `f24c-fps-mapa.md`, lectura de QR desde teléfono, aval del `100 %` de reglas (incluida `R-67d1dbf676d2`), campaña real `F17` y verificación del acta del operador + convenio Ley 1581 | **`R-COMP-01`** (abre piloto `E1`–`E6`) |
| **`M4`** | Al cerrar **`E1c2`** (`E1` completa) | `pytest`, aislamiento A/B en pronóstico (`SeasonalNaive`, `MSTL`, `MLForecast`), MNF/CUSUM sin falsas alarmas en control de 365 noches, rugosidad por grupos, `ipuf_balances` sin PII, `0026`–`0029` reversibles, imagen `api` bajo techo acordado | Inspección visual opcional en navegador de `/nhits` (con aviso `supera_base`), `/calibrations` (grupos), caudal nocturno y `/water-balance` ("indicador técnico") + aval del ingeniero de reglas `CUSUM_*`/`RUGOSIDAD_*`/`IANC_*` | Cierre de `E1`; activación en piloto solo si `R-COMP-01` está aprobada |
| **`M5`** | Al cerrar **`E3c`** (`E2` + `E3` completas) | `HER` (11 herramientas), `/mcp/` bajo carga A/B, `REG` verificada, `EVA` modo `(a)` `mockllm` y **modo `(b)` contra `MOD` real en hardware/nube `R-DEC-03` sin egreso** (`100 %` fidelidad y rechazo negativos), `SEU`, `NUB` apagado, `e2e/contenedor.sh` | **No correr `MOD` en PC de 8 GB.** Solo inspección visual ligera del flujo de `/asistente` y `/herramientas` contra API remota/túnel, más aprobación del informe `M5` y `umbrales.json`. **Es el tope alcanzable sin operador (`§3.3`)** | Validación `M5` de ingeniería y usuario |
| **`M6`** | Al cerrar **`E4b`** (`E4` completa) | Ingesta idempotente `aqs_`, vigilancia `A3`, cierre motivado de alertas, particionado `0033` (`pg_partman` o `TimescaleDB`), corte de enlace DMZ sin duplicados, prueba negativa prohibiendo escritura OT y volumen sintético equivalente al piloto | Validación en campo con equipo OT del operador de que la DMZ solo abre flujo saliente HTTPS y prueba de cierre de alerta en UI | Conformidad OT del operador e informe `M6` |
| **`M7`** | Al cerrar **`E5b`** y **`E6b`** | `0034`–`0036` reversibles hasta `0014`, guardias transaccionales BD `app.reauthenticated`/`app.agent_execution`, `EVA` A2 (`borrador_a2.jsonl`), revisión de ≥ 10 borradores, instalación completa sin Internet en `docker:29-dind` con `SHA256SUMS`, PKI Caddy + `prueba_restauracion.sh`, mapa offline y `actionlint`/`gitleaks` | Revisión cualitativa humana de ≥ 10 borradores `A2` por el ingeniero del piloto, lectura final de `GUIA_INSTALACION_SIN_INTERNET.md` y firma de aceptación de liberación comercial (y `E6c` solo si `R-DEC-05 = nube`) | Liberación operativa 1.0 (y contrato de nube si `E6c` aplica) |

---

## 6. Correspondencia de las fases viejas pendientes

Todas las fases que seguían `pendiente` o `en curso` en la versión anterior del Plan Maestro quedan contabilizadas sin omitir ninguna (las ya terminadas de `F0.5` a `F24d` pasan a la historia en `§7`):

| Fase / ítem anterior | Estado previo | Destino en este plan | Explicación exacta |
|---|---|---|---|
| `F29` — Investigación OSS (sec. 46 propuesta) | `hecha` en PR #16 | Cubierta (`e9f8713`) | Materializada en [`docs/horizonte/guia-tecnica/`](../horizonte/guia-tecnica/00-INDICE.md) y `AQUALITY_ROADMAP.md` (`PR #16`); `R-DEC-01` aprobada. |
| `F30` — Análisis y decisión de plataforma IA | `hecha` en PR #16 | Cubierta (`e9f8713`) | Materializada en [`AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`R-PRO`, `R-AUT`, `R-ARQ-02`, `R-ETA`). |
| `F24` (`F24a`, `F24b`), `F24c`, `F24d` — Lenguaje visual, cartografía y pulido M2 | Integrada en M2 (`PR #15`) | Cerrada en `main`; 3 ítems de PC → `E0d` (`§2.2`) | El código quedó fusionado en `f9e802d`. Las 2 capturas con mapa base real y el video MP4 cierran `M2c`; la remedición de 4.981 nudos se hace en `E0p`. |
| `F14` — Pronóstico de demanda liviano | `pendiente` | **Absorbida por `E1a`** | Retira N-HiTS/PyTorch del camino principal y añade `SeasonalNaive`, `MSTL` y `MLForecast` aislados por organización con migración `0026_forecast_runs`. |
| `F15` — Detección de fugas por residuo y caudal nocturno | `pendiente` | **Absorbida por `E1b`** | Añade MNF nocturno idempotente, residuo modelo–medición, CUSUM guiado por reglas operativas y migración `0027_leak_detection`. |
| `F16` — Calibración de rugosidad por grupos | `pendiente` | **Absorbida por `E1c`** | Incorpora la calibración Hazen-Williams por grupos (`0028_roughness_calibration`) y su pantalla. El balance IPUF (`0029_ipuf_balance`) y las demás pantallas de `E1` van en `E1c2`. |
| `F17` — Validación con datos reales (operativa) | `pendiente` | **Absorbida por `E0d`** | Campaña real de presión y caudal del operador piloto, MAE real medido y compuerta `R-COMP-01` antes de activar `E1`–`E6` en producción. |
| `F18` — Conector SCADA real (condicional) | `pendiente` | **Absorbida por `E4p` + `E4b`** | Acuerdo OT (`C1a` OPC UA o `C1b` MQTT) en `E4p`, ingesta idempotente en `E4a` y conector DMZ de solo lectura `conectores/dmz/` *(traducido desde `E0i1`)* en `E4b` (`R-AUT-04`). |
| `F19` — TimescaleDB (condicional) | `pendiente` | **Absorbida por `E4p` + `E4b`** | Deliberación `R-DEC-04` en `E4p` (`pg_partman 5.5.1` vs `TimescaleDB 2.32.3`) y migración reversible `0033` en `E4b`. |
| `F20` — Paquete de instalación en servidores del operador | `pendiente` | **Absorbida por `E6p` + `E6b`** | Definición de TLS offline, mapa sin Internet y licencias en `E6p`; instalador/actualizador con `SHA256SUMS` y prueba en VM limpia (`M7`) en `E6b`. |
| `F21a` — Despliegue en nube pública (primer contrato) | `pendiente` | **Absorbida por `E6c`** *(condicional)* | Se ejecuta solo si `R-DEC-05 = nube` para el primer contrato firmado (`ADR 0006`, misma imagen sin bifurcar). Si es solo local, pasa a `descartada`. |
| `F21b` — Despliegue validado en segundo proveedor de nube | `pendiente` | **Retirada con motivo** | `R-ETA-06` y `11-HALLAZGOS.md`: mantener IaC y validación para un segundo proveedor sin cliente contratado duplica trabajo sin retorno; solo el primer contrato define proveedor. |
| `F22` — Cumplimiento colombiano (PII, accesibilidad, regulación) | `pendiente` | **Repartida y absorbida por `E0c`, `E0d`, `E1c2`, `E2a`, `E2c`, `E3b` y `E5a`** | Se volvió transversal (`G-IND`): `aqs_`/landing/ley 1581 en `E0c`–`E0d`; cero PII en IPUF/HER/EVA (`E1c2`–`E2c`); filtro `SEU` (`E3b`); registro normativo versionado `0034` (`E5a`). |
| `F23` — Calidad continua y vanguardia (observabilidad, seguridad, CI, docs) | `pendiente` | **Repartida y absorbida por `E0b`/`E0c`, `E2c`, `E6a`, `E6p`/`E6b`** | `ai-evaluation` entra en `E2c`; separación CI liviano/pesado, SHA en Actions, regla `gitleaks` modelos y `make ci-*` en `E6a` *(justo después de `E0p`)*; TLS/observabilidad en `E6p`–`E6b`. |
| `F28` (`F28a`) — Arquitectura, contratos y diseño del agente | `pendiente` *(tentativa)* | **Absorbida por `R-ARQ-02` + `E2a`, `E2b` y `E3p`** | Contratos Pydantic/anti-PII (`HER`), registro `REG` (`0030`), servidor `/mcp/` y ADR 0021 de modelo/privacidad. |
| `F28` (`F28b`) — Fundamento técnico y experiencia nativa | `pendiente` *(tentativa)* | **Absorbida por `E3a` y `E3b`** | Sesiones `0031_assistant`, cola `agentes`, `ORQ` (`pydantic-ai-slim`), pantalla `/asistente` con tarjetas de procedencia. |
| `F28` (`F28c`) — Conocimiento colombiano y recuperación de evidencia | `pendiente` *(tentativa)* | **Absorbida por `E5a`** *(y base `HER` en `E2a`)* | Registro normativo versionado (`0034_registro_normativo`) y `consultar_norma` 2.0.0 cotejado contra textos oficiales (`Res. 0330`/`Res. 0799`). |
| `F28` (`F28d`) — Flujos de ingeniería supervisados | `pendiente` *(tentativa)* | **Absorbida por `E3a` (A1 cierre) + `E5a`/`E5b` (A2 borradores y órdenes)** | Primer flujo A1 en análisis de cierres (`E3a`), borradores `A2` (`0035`) en `E5a` y órdenes de trabajo (`0036`) desde alertas en `E5b`. |
| `F28` (`F28e`) — Evaluación, seguridad y confiabilidad del agente | `pendiente` *(tentativa)* | **Absorbida por `E2c`, `E3a`, `E3b` y `E3c` (`M5`)** | Banco `EVA` (`inspect-ai`), verificador determinista numérico post-turno, `SEU` + `NUB` apagado, guardia BD transaccional (`E5a`) y prueba offline `MOD` (`M5`). |
| `F28` (`F28f`) — Autonomía operativa limitada | `pendiente` *(tentativa)* | **Absorbida parcialmente por `E4a` (`A3`) y `E5a`–`E5b` (`A2`); `A4` retirado** | `A2` y vigilancia `A3` con cierre motivado quedan en `E4`–`E5`; toda autonomía `A4` (escritura directa sobre infraestructura o promoción automática) queda **prohibida** (`R-AUT-04`). |
| `F28` (`F28g`) — Optimización y especialización avanzada | `pendiente` *(tentativa)* | **Retirada con motivo** | Evaluada en `R-PRO` del roadmap: fuera de alcance de `E0`–`E6` para evitar expansión sin validación en campo; requeriría un nuevo roadmap tras `M7`. |
| Propuesta Territorio (`T0`–`T6`), Web comercial y líneas Finanzas/I+D+i de `PROPUESTA_*` | No eran fases aprobadas | **Evaluadas en `R-PRO`; diferidas fuera de `E0`–`E6`** | El roadmap confirmó que la plataforma hidráulica multiorganización debe madurar hasta `M7` antes de abrir líneas territoriales o comerciales paralelas. |

---

## 7. Historia resumida hasta M2 (`F0.5` a `F24d`), decisiones `D-…`, ADR y verificaciones

El historial detallado, las bitácoras de commit, los listados de defecto por defecto y las sesiones previas completas viven intactos en [`docs/archive/PLAN_MAESTRO_HASTA_M2.md`](../archive/PLAN_MAESTRO_HASTA_M2.md).

### 7.1 Fases completadas (`F0.5`–`F30` y `S0`)

| Fase | Resumen de lo entregado | Commit / PR |
|---|---|---|
| `F0.5` | Verificación inicial completa en PC del usuario (base antes de producción) | `817c5a2` *(base)* |
| `F1` | Imágenes multi-etapa, `docker-compose.prod.yml`, Caddy, entorno Next.js independiente | `8e964e2` |
| `F2` | Seguridad de acceso: cookies `httpOnly`, CSRF, limitador Redis, roles y bloqueo de registro público | `4a56b53` |
| `F3` | Celery robusto: 5 colas separadas, tarea rastreada en Redis y espera con retroceso en UI | `a3b7982` |
| `F4` | Análisis de cierres en backend (`WNTR` + `PostgreSQL`) y retiro de `epanet-js`/WASM y PWA (`ADR 0003`) | `23930ac` |
| `F5` | Honestidad IA: sin lecturas simuladas disfrazadas de sensores, mensajes explícitos `"Sin datos"` y umbrales en BD | `b320e4d` |
| `F6` | Pantalla de calibración (`POST /calibrations/calibrate` y aprobación profesional) | `810fe30` |
| `F7` | Respaldos automáticos (`age`), restauración y simulacro automatizado (`prueba_restauracion.sh`) | `65a200f` |
| `F26` | Actualización de pila: Python 3.14, FastAPI 0.165, PostgreSQL 18 + PostGIS 3.6, Node 24, Next.js 16, MapLibre 5 | `274456b` |
| `F27` | Reglas normativas vs criterio, firma electrónica PDF/QR y perfiles profesionales (`0007`–`0011`, `0014`) | `9465013` |
| `F8` | Particionado mensual en `telemetria_lecturas` (`0005`) e impacto incremental en cierres | `1f0fb0e` |
| `F9` | Cadena Alembic desde `0001_esquema_base` con `compare_schemas.py` y `downgrade()` real | `8032381` |
| `F10a` | Orden del repositorio, `ruff`, `mypy`, Vitest, tokens de diseño y bloqueo de nombre comercial anterior | `411d120` |
| `F10b` | Capa única SQLAlchemy Core + `psycopg 3` síncrono (`ADR 0010`) | `5aaa362` |
| `F25` | Importación universal de cualquier `.inp` (`0003`, `0006`) y auditoría acoplada | `877a2cf` |
| `F11` | Repositorio de modelos (`0012`) y almacenamiento abstracción SeaweedFS / S3 / Azure Blob | `d09247b` |
| `F12` | Enlaces temporales sin inicio de sesión y preparación de visitas de campo desde oficina (`0002`) | `0bdee50` |
| `F27b` | Remediación de verificación F27 + F11 (`D-F11-1` a `D-F11-13`): gestión usuarios (`0014`), aval reglas | `a199bcc` |
| `F13` | Renombre total a `redes`/`red_id` (`0015`), organizaciones multitenant y RLS real (`0016`–`0017`) | `3f4992d` |
| `F24a`–`F24b` | Sistema visual `DESIGN.md`, doble codificación, cartografía (`0018`), animaciones con freno de movimiento | `def87bc` / `8d09a14` |
| `F24c` | Cierre de defectos `M2` (`D-M2-1` a `D-M2-12`), impacto incremental (`0019`, ADR 0017), alarma baja presión (`0020`) y CI | `92dd24c` |
| `F24d` | Pulido de reverificación `M2b` (`D-M2b-1` a `D-M2b-7`) e integración consolidada **`M2`** | `f9e802d` (`PR #15`) |
| `F29`–`F30` | Investigación OSS, mapa de producto, `AQUALITY_ROADMAP.md` (`R-…`) y `guia-tecnica/` (`G-…`) | `e9f8713` (`PR #16`) |
| `S0` | Saneamiento de la auditoría del 14-dic-2026: aislamiento de bloqueos, WebSocket revalidado, "Sin datos" en vez de `0`, colas con seguimiento y 2 pruebas rotas en `main` | `PR #21` |

### 7.2 Hallazgos y decisiones operativas `D-…` resueltas hasta `M2`
- **`D-F11-1` a `D-F11-13` (F27b):** corregidos 13 defectos tras la verificación de F27 + F11 (gestión de usuarios `0014`, auditoría acoplada `0013`, aval explícito de reglas y descarga real desde almacén).
- **`D-M2-1` a `D-M2-12` (F24c):** resueltos los 12 defectos de la verificación `M2` del 12-dic-2026 (`verificaciones/2026-12-12-m2/DEFECTOS.md`), incluyendo firma PDF/QR, impacto incremental sobre usuarios existentes (`ADR 0017`, migración `0019`), alarma por presión baja (`0020`), teselas para toda la red (`0018`), y separación del esqueleto de CI.
- **`D-M2b-1` a `D-M2b-7` (F24d):** resueltos los 7 defectos de forma/UX detectados en la reverificación `M2b` del 12-dic-2026 (`verificaciones/2026-12-12-m2b/INFORME.md`).

### 7.3 Decisiones de arquitectura (`ADR`) vigentes y verificaciones publicadas
- **Índice completo de ADRs:** [`docs/adr/README.md`](../adr/README.md) (`0001`–`0017` en `main`):
  - [`0001-celery-colas-separadas.md`](../adr/0001-celery-colas-separadas.md) · [`0002-alembic.md`](../adr/0002-alembic.md) · [`0003-sin-wasm-ni-pwa.md`](../adr/0003-sin-wasm-ni-pwa.md) · [`0004-martin-teselas.md`](../adr/0004-martin-teselas.md) *(candidato a reemplazo en prod por `0019` en `E0b`)* · [`0005-red-en-vez-de-municipio.md`](../adr/0005-red-en-vez-de-municipio.md) *(se sustituye para código/esquema por `0018` en `E0i1`)* · [`0006-dos-modos-de-despliegue.md`](../adr/0006-dos-modos-de-despliegue.md) · [`0007-errores-rfc9457.md`](../adr/0007-errores-rfc9457.md) · [`0008-volumenes-produccion-aquality.md`](../adr/0008-volumenes-produccion-aquality.md) · [`0009-routers-delgados-y-servicios.md`](../adr/0009-routers-delgados-y-servicios.md) · [`0010-capa-de-datos-psycopg3.md`](../adr/0010-capa-de-datos-psycopg3.md) · [`0011-ingesta-unica-de-modelos.md`](../adr/0011-ingesta-unica-de-modelos.md) · [`0012-versiones-de-la-plataforma.md`](../adr/0012-versiones-de-la-plataforma.md) · [`0013-particionado-mensual-y-simulacion-incremental.md`](../adr/0013-particionado-mensual-y-simulacion-incremental.md) · [`0014-firma-electronica-y-preparacion-pades.md`](../adr/0014-firma-electronica-y-preparacion-pades.md) · [`0015-almacen-de-objetos-y-repositorio-de-modelos.md`](../adr/0015-almacen-de-objetos-y-repositorio-de-modelos.md) · [`0016-organizaciones-y-rls.md`](../adr/0016-organizaciones-y-rls.md) · [`0017-impacto-incremental-sobre-usuarios-existentes.md`](../adr/0017-impacto-incremental-sobre-usuarios-existentes.md).
- **Informes de verificación publicados:**
  - [`docs/verificaciones/2026-12-12-m2/INFORME_M2.md`](../verificaciones/2026-12-12-m2/INFORME_M2.md) y [`DEFECTOS.md`](../verificaciones/2026-12-12-m2/DEFECTOS.md);
  - [`docs/verificaciones/2026-12-12-m2b/INFORME.md`](../verificaciones/2026-12-12-m2b/INFORME.md);
  - [`docs/verificaciones/f24c-fps-mapa.md`](../verificaciones/f24c-fps-mapa.md).

---

## 8. Contradicciones resueltas entre roadmap, guía técnica y plan previo

Regla aplicada: en **orden, alcance y principios** manda [`AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md); en el **CÓMO técnico, versiones y contratos reales** manda [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md) junto con `01`–`10` y `main`.

1. **Paralelismo de etapas en el roadmap (`E1`/`E2`, `E3`/`E4`) vs. secuencia única de migraciones (`G-IND-07`):** El roadmap plantea desarrollos paralelos entre etapas, pero `00-INDICE.md` impone una cadena lineal única `0021`–`0036` sin colisiones. **Resolución:** se conserva una cadena Alembic estrictamente lineal en `main` (`E0i2` `0020b` → `E0i4` `0020c` → `E0a` `0021–0023` → `E0c` `0024–0025` → `E1a–E1c2` `0026–0029` → `E2a` `0030` → `E3a` `0031` → `E4a–E4b` `0032–0033` → `E5a–E5b` `0034–0036`), y el desarrollo de `E1` a `E3` no espera a `E0d`, porque `E0d` no tiene migraciones: solo su **activación** espera a `R-COMP-01` (`§3.3`).
2. **`NotImplementedError` en `downgrade()` (`G-REG-02`, `G-SER-22`) vs. contrato `TestMigracionF27b` (`H-E4-04`):** Los fragmentos `G-REG-02` (`0030`) y `G-SER-22` (`0033` TimescaleDB) mostraban `NotImplementedError` en `downgrade()`, contradiciendo la prueba obligatoria hasta `0014_gestion_usuarios` en `tests/test_f13_organizations.py`. **Resolución:** prevalece `11-HALLAZGOS.md` (`H-E4-04`, `H-E5-10`): todas las migraciones `0020b`, `0020c` y `0021`–`0036` llevan **`downgrade()` real verificable hasta `0014`**.
3. **Brechas de contrato entre etapas (`G-HAL-02`, `G-E5-24`, `H-ING-01`):** Faltaba propagar `app.cuenta_servicio_id` desde `E0c` (`H-E5-03`), unificar `app.agente_ejecucion` y `ejecucion_uuid` entre `E3a` y `E5a` (`H-E5-02`/`H-E5-06`), evitar duplicar columnas de cierre de `alertas` en `0036` ya añadidas en `0032` (`G-E5-24`), y añadir entradas explícitas de `aq_permisos_rls` + vistas `security_barrier` si `TimescaleDB` resultase elegida en `E4b` (`H-ING-01`). **Resolución:** cada fase afectada (`E0c`, `E3a`, `E4a`, `E4b`, `E5a`, `E5b`) incorpora explícitamente el contrato cruzado.
4. **Ubicación e instalación de `EVA` (`G-EVA-10` vs. `G-CI-07`):** `G-EVA-10` sugería pruebas de *scorers* descubribles en el entorno común, pero `inspect-ai` entra en conflicto de versión con `boto3` en `requirements-api.lock` / `requirements-dev.lock` (`G-CI-07`). **Resolución:** `EVA` usa su propio `requirements-eval.lock` (`E2c`) en entorno virtual aislado y el directorio `tests/ai_evaluation/` evita el prefijo `test_` salvo en `test_scorers.py` ejecutado por el trabajo `ai-evaluation` (o protegido con `importorskip`).
5. **Capacidad de corredores públicos / PC de 8 GB vs. corrida de modelo local `MOD` (`R-ARQ-02` vs. `G-CI-07`):** Los runners estándar (~8 GB RAM / 14 GB disco) y el PC del usuario no soportan inferencia real de modelos de pesos abiertos. **Resolución:** la prueba rutinaria y de CI usa `EVA` modo `(a)` (`mockllm` vía `/mcp/`); el modo `(b)` con `MOD` real corre únicamente en el entorno/hardware de nube definido en `R-DEC-03` (`E3c` / `M5`), jamás en el PC personal.
6. **Momento de cambios de CI (`00-INDICE.md` vs. `R-ETA-06` `F23`) y regla antigua de PR normal:** `00-INDICE.md` ubica mejoras de CI desde el inicio, el roadmap sitúa `F23` en `E6`, y el viejo plan §1.3 hablaba de "PR normal". **Resolución:** se mantiene la regla vigente de **PR en borrador** para no disparar CI pesado (`§1.3`), el trabajo `ai-evaluation` entra en `E2c`, el grueso de `F23` queda como `E6a`, **que se ejecuta justo después de `E0p`** (decisión de diciembre de 2026: Actions no arranca y los renombres necesitan CI), y `make ci-rapido`/`make ci-completo` permiten ejecución en nube cuando GitHub Actions esté pausado (`G-CI-09`).
7. **Retención contradictoria de telemetría cruda (`7 días` vs. `13 meses`) y datos tardíos (`H-ING-03`–`H-ING-05`):** `.env.example` documentaba 1 mes, `limpiar_telemetria_raw` poda a 7 días y `E4` asume 13 meses para analítica; además, mediciones retrasadas > 10 min hoy se ignoran sin marca. **Resolución:** `E4p` (`G-HAL-04 #16`) cierra la política única de retención con el usuario e ingeniero, y `E4a` retira/ajusta la poda a 7 días añadiendo clasificación explícita de lecturas tardías.
8. **Fórmula oficial de `IPUF` (`R-ETA-01` vs. `H-E1-03` `[NO VERIFICADO]`):** El roadmap pide IPUF en `E1`, pero los textos numéricos exactos CRA 688/943/1032/1038 quedaron `[NO VERIFICADO]` en los *spikes*. **Resolución:** mientras el texto oficial no sea transcrito literalmente con aval de ingeniero (`G-HAL-03`), `E1c2` crea la estructura sin PII y devuelve `ipuf = NULL` / `formula_version = NULL` con rótulo explícito (`R-PRI-01`, `R-PRI-05`).
9. **Respaldo PKI de Caddy y dependencia externa de mapas base (`GUIA_BACKUP_RESTORE.md` vs. `G-DES-12` y `G-DES-14`):** Faltaba respaldo de `/data/caddy/pki` y la UI consulta estilos CARTO/ArcGIS. **Resolución:** `E6p` decide la estrategia offline (`ADR 0023`) y `E6b` añade el respaldo/restauración obligatorio de PKI + el modo `NEXT_PUBLIC_MAPA_SIN_INTERNET=1` verificado sin egreso.
10. **Nomenclatura de opciones de `R-DEC-05`:** Se citaba indistintamente como `servidor_operador` vs `nube` / `servidor gestionado con dominio`. **Resolución:** `plan.yaml` y todas las ramas condicionales usan `servidor_operador` o `nube`.
11. **Destino de `frontend/aquality-landing` (`F24b` vs. `E0.7` / `R-DEC-10`) y referencias menores (`G-HAL-01`, `H-ANA-05`–`06`):** `F24b` sugirió descartar la landing mientras `03-E0` detalló 17 correcciones (`G-E0-27`). **Resolución:** el usuario cerró **`R-DEC-10`** el 27-dic-2026: `corregir`, hecho en `E0c`; se adopta `consultar_norma` 2.0.0 en `E5a` (traducida al inglés como `query_regulation` desde `E0i1`), `CalibrationPanel.tsx` como nombre real (`R-CON-16`) y el workflow manual `BattLeDIM` desactivado hasta validar sumas/licencia CC BY 4.0 en Zenodo.
12. **Idioma del código, API y esquema (`ADR 0005` / `AGENTS.md` / `guia-tecnica/` en español vs. decisión post-M2 de estandarizar todo el código, API y esquema en inglés sin *spanglish*):** El repositorio actual mezcla ~76 % de código/BD en español (`ADR 0005`) con ~24 % en inglés (`calibrations`/`scenarios.py`/`simulation_tasks`), y toda la guía técnica `03`–`11` usa identificadores en español. **Resolución:** inmediatamente después de certificar `M2` sin cambios en **`E0p`**, se ejecutan las 4 mini-fases **`E0i1`–`E0i4`**: `E0i1` fija el `ADR 0018`, el glosario 1:1 y adapta `AGENTS.md` + `guia-tecnica/`; `E0i2` aplica la migración reversible **`0020b_english_schema`** (sin alterar la numeración `0021`–`0036`); `E0i3` estandariza Python, Celery, comentarios y docstrings; y `E0i4` migra rutas REST/WebSocket, JSON Pydantic y Frontend TS/React + guardia automática anti-Spanglish. Los textos visibles en UI (`es-CO`), documentos PDF, campos humanos RFC 9457, las claves JSON históricas ya firmadas (para conservar los SHA-256 existentes) y `docs/` permanecen en español.
13. **Dependencia de `E1` respecto de `E0d` (plan anterior) vs. ausencia de operador y roadmap `§9`:** la tabla encadenaba `E1a` a `E0d`, que exige operador, y dejaba todo lo demás como excepción. El roadmap solo exige `R-COMP-01` para **activar** en el piloto. **Resolución:** `E1a` depende de `E0e`; `E1a`–`E3c` se desarrollan apagadas, y `E4p` depende de `E0d` porque necesita el acuerdo OT y el volumen real (`§3.3`).
14. **Revisor de las muestras de `EVA` (`ingeniero del piloto` vs. sin operador):** lo que la revisión exige es competencia profesional, no pertenecer al operador. **Resolución:** la hace un ingeniero civil con matrícula en `E2c`; los avales y la campaña de `E0d` y los borradores de `E5b` (posteriores a `R-COMP-01`) siguen siendo del ingeniero del piloto.
15. **Endurecimiento de Valkey y del proxy (auditoría: `E6`) vs. piloto en `E0d`:** **Resolución:** se hace en `E0b`, antes de exponer cualquier servidor.
16. **Vistas `mv_*` (auditoría `R-ING-04`: renombrarlas en `E0i2`) vs. esquema real:** ninguna migración las crea. **Resolución:** no hay nada que renombrar en `E0i2`; nacen con nombre en inglés en `0025` (`E0c`).
