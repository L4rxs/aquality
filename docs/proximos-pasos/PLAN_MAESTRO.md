# Aquality: plan maestro operativo post-M2

> **Plan operativo único vigente después de M2** (reemplaza las listas abiertas anteriores; el historial completo desde `F0.5` hasta `F24d` se conserva íntegro en [`docs/archive/PLAN_MAESTRO_HASTA_M2.md`](../archive/PLAN_MAESTRO_HASTA_M2.md)).  
> **Alineado con:** [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md) (`R-DOC-AQUALITY-ROADMAP`: el **QUÉ**, los principios y el orden) y [`docs/horizonte/guia-tecnica/`](../horizonte/guia-tecnica/00-INDICE.md) (`G-DOC-GUIA-TECNICA`: el **CÓMO** técnico, las versiones fijadas y el nivel de evidencia).  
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
   - **Adelantos explícitamente permitidos por el usuario:** (a) el código de `E1a`–`E2c` puede desarrollarse en rama tras cerrar `E0c` manteniendo `ANALITICA_HABILITADA=false` si `E0d` (`R-COMP-01`) espera gestión con el operador, pero nunca se activa en piloto antes de `R-COMP-01`; (b) `E6a` (mejoras de CI `G-CI`) puede adelantarse en cualquier momento tras `E0p`/`E0c` si el usuario lo solicita, porque no agrega migraciones ni depende de modelos.
3. **Disciplina de contexto al ejecutar (`G-IND-01`):**
   - Leer únicamente: `§0`, `§1`, `§2`, `§3` y la subsección de la fase elegida en `§4` de este plan; la sección `R-ETA-…` correspondiente de `AQUALITY_ROADMAP.md`; y `00-INDICE.md`, `02-VERSIONES.md`, `11-HALLAZGOS.md` más los documentos `G-…` citados en la fase. No cargar `evidencia/` ni `docs/archive/PLAN_MAESTRO_HASTA_M2.md` salvo consulta puntual justificada.
4. **Regla de citas:**
   - Todo plan de fase, commit y descripción de PR debe citar explícitamente el ID de fase (`E0p`…`E6c`), los `R-…` que cumple y los `G-…` con su ruta de archivo en `docs/horizonte/guia-tecnica/`.
5. **Regla de parada obligatoria (`G-IND-04`):**
   - Si un dato, esquema, fórmula regulatoria, versión o comportamiento **no está** en este plan, en el roadmap o en la guía técnica, si figura como **`[NO VERIFICADO]`**, o si recae en una rama condicional **`SI R-DEC-xx = <opción>`** cuya decisión sigue `abierta`, **la IA se detiene y pregunta al usuario antes de implementar**. Nunca deduce por su cuenta ni inventa rutas, versiones ni valores normativos.

---

## 1. Reglas vigentes, arquitectura, principios y tecnologías

### 1.1 Arquitectura, seguridad y modelo de datos (no negociables)
- **Pila base en `main`:** Python 3.14, FastAPI 0.165.1, WNTR 1.5.0, Celery 5.7.0 + Valkey 9.0.8 / Redis 7.4 (colas separadas `general`, `simulacion_batch`, `simulacion_interactiva`, `simulacion`, `auditoria`, `ml` opcional, más `agentes` en `E3a`), PostgreSQL 18 + PostGIS 3.6 con RLS (`aquality_rls`), SeaweedFS 4.56 / S3 / Azure Blob detrás de `AlmacenObjetos`, Caddy 2.11.9 y Next.js 16 + React 19 + MapLibre GL 5.
- **SQLAlchemy Core síncrono con `text()` y psycopg 3 (`ADR 0010`):** prohibido el ORM declarativo y prohibido interpolar datos de usuario con f-strings en SQL; toda consulta usa diccionario de parámetros (`{"param": valor}`). Routers delgados y lógica de dominio en `src/api/services/` con `ErrorDeDominio` y respuestas RFC 9457 en español (`ADR 0007`, `ADR 0009`).
- **Control de acceso (`require_role` y cuentas de servicio):** todo endpoint no público exige `require_role([...])` con los roles válidos (`admin`, `gerencia`, `ingeniero`, `operador`). Las rutas públicas son únicamente `/health`, `/api/v1/auth/login`, `/api/v1/auditoria/verificar/{huella}` y `POST /api/v1/visitas/enlace` (exige token vigente del plan). Desde `E0c`, las cuentas de servicio (`aqs_`) acceden exclusivamente mediante `requiere_cuenta_servicio(alcance)` o `usuario_o_cuenta(roles, alcance)` en los endpoints previstos (`POST /api/v1/telemetria/ingesta`, `/mcp/`, `GET /api/v1/telemetria/puntos`), nunca a acciones humanas de `R-AUT-02`.
- **Cero datos inventados:** ante ausencia de mediciones, telemetría o fórmulas oficiales transcritas, se muestra y devuelve `"Sin datos"` (nunca `0` ni valores de ejemplo disfrazados de sensores). Las redes del repositorio (`cerete`, `cerete_v9`, etc.) se rotulan siempre como `"red de demostración"`.
- **`red_activa.inp` inmutable:** ningún flujo ni prueba altera `epanet/modelos/*/red_activa.inp` sin aprobación humana registrada (vigilado por el hash de sesión en [`tests/conftest.py`](../../tests/conftest.py)).
- **Toda migración del esquema se hace con Alembic (`ADR 0002`):** una revisión nueva en `alembic/versions/` escrita con `op.execute(text(...))` a mano (sin autogeneración ni ORM), con ID de revisión de **≤ 32 caracteres** (`alembic_version.version_num` es `varchar(32)`, `G-E0-41`), siguiendo la numeración lineal `0021`–`0036` (`G-IND-07`), con **`downgrade()` real obligatorio hasta `0014`** (`TestMigracionF27b`, `H-E4-04`) y pruebas dedicadas. Nunca se crean archivos en `sql/` ni se editan `sql/legacy/` ni `alembic/sql/0001_esquema_base.sql`. El arranque y las actualizaciones usan **`python -m scripts.migraciones`** (`PYTHONPATH=src:. python -m scripts.migraciones migrar` / `estado`) y el `init` aplica `upgrade head`.
- **Sin WASM ni modo offline en campo (`ADR 0003`):** sin `epanet-js` ni PWA; todo cálculo hidráulico corre en el backend.
- **Nombres en español del dominio (`ADR 0005`):** usar `redes`, `red_id`, `auditoria_*`; prohibido introducir `municipio` nuevo o *spanglish* en API, código o documentación.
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
- **Rama por fase desde `main`:** `git fetch origin main && git checkout -B fase/<id>-<tema> origin/main` (nunca encadenar ramas viejas ni empujar directo a `main`). Para entregas puramente documentales autorizadas fuera de fase de código: `docs/<tema>`.
- **Commits:** pequeños, lógicos y en español convencional (`tipo(ámbito): resumen`), con el correo `noreply` de GitHub del usuario, sin identificadores de modelos de IA ni *trailers* de herramientas.
- **PR en borrador para el CI:** al abrir avance para validación, abrir un **PR en borrador** hacia `main`.
- **Regla de disparo del CI pesado (`G-CI-03`):** los trabajos livianos (`calidad-python`, `pre-commit`, `frontend-tests`, `security-scan`) corren en cada actualización del PR; **los trabajos pesados (`backend-tests`, `e2e`, `docker-validation`, `banco-eva`) solo corren cuando el PR está listo para revisión (`ready_for_review`), en `push` a `main`, con `workflow_dispatch` o cuando el PR lleva la etiqueta `ci-completo`**. Mientras GitHub Actions esté pausado en el repositorio privado, se ejecutan las comprobaciones equivalentes en la nube según `G-CI-09` y se deja la salida en el PR.
- **Solo el usuario fusiona a `main`:** ninguna IA fusiona un PR sin aprobación explícita del usuario. La fase siguiente no empieza hasta integrarse o confirmarse el cierre de la anterior.
- **Estrategia nube-primero (PC del usuario con poca RAM, 8 GB / 5 GB WSL2):**
  - **En la nube (por defecto en toda fase):** suite `pytest` completa sobre PostgreSQL 18 + PostGIS 3.6 + Valkey + workers Celery, `mypy`, `ruff`, `Vitest`, `npm run build`, E2E en contenedor de Playwright (`frontend/aquality-web/e2e/contenedor.sh`), simulacros `scripts/prueba_restauracion.sh`, pruebas sin red con `docker:29-dind` y corridas del banco `EVA` y servidor de modelo `MOD` (que consumen múltiples GB de RAM).
  - **En el PC del usuario (solo en hitos de la sección 5):** únicamente las comprobaciones que la nube no puede sustituir (inspección visual en Chrome con mapa base real y GPU local, lectura de QR desde teléfono, conversión puntual de video a MP4 y rotación de contraseñas locales), levantando siempre el Compose base **sin** `--profile ml`, `--profile monitoreo` ni `--profile modelo`.
- **Actualización documental:** si una fase cambia puertos, variables o pasos de despliegue, actualizar la sección 0 de `docs/horizonte/ROADMAP_EVOLUCION.md`; al cerrar la fase, actualizar la tabla de `§2` y la sección de `§4` en este plan y su espejo `docs/proximos-pasos/plan.yaml`. No borrar trabajo ajeno sin preguntar.

### 1.4 Entorno de desarrollo y pruebas (nube y local)
- PostgreSQL 18 + PostGIS 3.6 en el puerto **5433** (con Docker: `postgis/postgis:18-3.6`; en la nube desde `E4p`/`E4b` con la opción elegida de `R-DEC-04`). Los clientes `pg_dump`/`pg_restore`/`psql` deben ser **versión 18** (`docker run --rm -i --network host … postgis/postgis:18-3.6 pg_dump …` si el anfitrión trae otra versión). Su directorio de datos debe vivir fuera de directorios temporales efímeros del entorno (p. ej. `/var/lib/postgresql/data`), porque `/tmp` reinicia permisos entre sesiones.
- Valkey 9 o Redis 7.4 en el puerto **6379** (`G-CI-09`).
- API: `uvicorn api.main:app --port 8000` con `PYTHONPATH=src:.`.
- Worker Celery: colas `celery,general,simulacion_batch,simulacion_interactiva,simulacion,ml,auditoria` (añadir `agentes` desde `E3a`).
- Frontend: Node ≥ 24 < 25, `npm run build && npx next start -p 3002`.
- Variables útiles: `APP_ENV=test` (obligatorio para `pytest`, evita cookies `Secure` sobre HTTP), `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, `INP_DIR`, `REPORTES_DIR`, `AUDIT_DIR`, `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium`.
- Instalación de dependencias Python desde `.lock` con `--require-hashes --no-deps`:
  - Núcleo y desarrollo: `requirements-dev.lock` (o `requirements-api.lock`, considerando el índice PyTorch CPU si el entorno lo permite).
  - Banco de evaluación `EVA` (desde `E2c`): entorno virtual separado instalado con `requirements-eval.lock` (`--require-hashes --no-deps`).
- Migración de base vacía o desactualizada: `PYTHONPATH=src:. python -m scripts.migraciones migrar` y consulta con `PYTHONPATH=src:. python -m scripts.migraciones estado` (`alembic upgrade head`).

### 1.5 Estándar de código y compuerta de verificación (definición de "terminado")
- **Backend (Python):** routers delgados → lógica en `services/` → tareas `TareaRastreada` en `api/tasks/` con `core.tareas.encolar` → SQL Core `text()` con parámetros → docstrings en español → `mypy` sin errores → `ruff check .` y `ruff format --check .` → `logging` estructurado (sin `print()`, sin `except:` desnudos) → errores RFC 9457 en español → cobertura sin retroceso.
- **Frontend (TypeScript):** `strict`, sin `any` nuevo injustificado, lógica en hooks (presentación pura en componentes), Vitest + Testing Library en hooks/componentes nuevos, WCAG 2.2 AA sin violaciones en `axe`, formatos `es-CO`, CRLF conservado en archivos existentes.
- **Compuerta técnica antes de marcar una fase de código como `hecha`:**
  1. `ruff check .` y `ruff format --check .`;
  2. `mypy`;
  3. `APP_ENV=test PYTHONPATH=src:. pytest tests/` (y verificación de esquema `python -m scripts.comparar_esquemas` cuando haya migraciones);
  4. `cd frontend/aquality-web && npm run lint && npm run build && npm run test`;
  5. `frontend/aquality-web/e2e/contenedor.sh` cuando cambien flujos UI/API;
  6. Hash SHA-256 idéntico de `epanet/modelos/*/red_activa.inp` antes y después;
  7. Escaneo sin hallazgos con `gitleaks` (secretos e identificadores de modelos) y `test_f10a_orden_estandar.py`.

### 1.6 Mapa de tecnologías fijadas y recomendaciones para deliberación previa
Base tomada de [`02-VERSIONES.md`](../horizonte/guia-tecnica/02-VERSIONES.md) (`versiones.yaml`), [`10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md) y [`11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md). **No fija decisiones `R-DEC` abiertas**; orienta las fases de deliberación (`E3p`, `E4p`, `E6p`).

| Área / Etapa | Tecnologías fijadas | Recomendación técnica para decisión abierta (a deliberar antes de la fase) | Referencia guía |
|---|---|---|---|
| **E1 Analítica (`ANA`)** | `statsforecast==2.1.1`, `mlforecast==1.1.0`, `utilsforecast==0.2.17`, `lightgbm==4.7.0`, `holidays==0.109`, `scipy==1.18.1`, `wntr==1.5.0` | Si se prefiere evitar `libgomp1` en `Dockerfile.prod` o vigilar el límite de 1 GB de la imagen `api` (+276 MB sobre ≈14 MB de margen), usar `HistGradientBoostingRegressor` (`scikit-learn`) o ajustar el límite/separar imagen en `E1a` (`G-HAL-04` #6–7). Retirar PyTorch/N-HiTS del camino principal. | `04-E1`, `G-ANA`, `02-VERSIONES` |
| **E2 Herramientas, MCP, Registro, Banco (`HER/MCP/REG/EVA`)** | Pydantic `2.14.4`, `mcp==2.3.0` (spec `2026-07-28`), `RegistroAgente` SHA-256 en PostgreSQL 18, `inspect-ai==0.3.297` + `openai==3.68.0` en `requirements-eval.lock` separado | `EVA` llama a las herramientas por HTTP/MCP desde su propio `venv` (`requirements-eval.lock`), nunca dentro de `requirements-api.lock` ni `requirements-dev.lock` por conflicto con `boto3` (`G-CI-07`). | `05-E2`, `G-HER`, `G-MCP`, `G-REG`, `G-EVA` |
| **E3 Orquestador, Privacidad, Modelo (`ORQ/SEU/MOD/NUB`)** | `pydantic-ai-slim[openai,mcp]==2.81.0` (`MCPToolset`, `DeferredToolRequests`, `WrapperModel`); filtro determinista `SEU` con `cryptography` AES-GCM; `ollama/ollama:0.40.22` | Deliberar en **`E3p`** (`R-DEC-03` y `R-DEC-06`): para `SEU`, usar el filtro determinista propio por defecto (0 modelos GPL; NER abierto MIT opcional después); para `MOD`, elegir entre **Ollama 0.40.22** (multi-modelo, CPU, ~3,45 GB con CUDA), **`llama.cpp` `server-b13209`** (ligero solo CPU si se prioriza menor paquete) o **`vLLM 0.35.0`** (solo si `R-DEC-03 = GPU NVIDIA` con concurrencia). Pesos siempre Apache-2.0 verificados en ficha. | `06-E3`, `G-ORQ`, `G-MOD`, `G-SEU`, `G-NUB` |
| **E4 Telemetría OT y Series (`ING/SER`)** | En DMZ del operador: `asyncua==2.2.0` (conducto `C1a`, LGPL-3.0 sin modificar) o `eclipse-mosquitto:2.0.23` + `aiomqtt==2.5.1` (conducto `C1b`); empuje HTTPS con token `aqs_` | Deliberar en **`E4p`** (`R-DEC-04`, insumo `G-SER-30`): elegir **`pg_partman 5.5.1`** si el volumen real cabe bien sin compresión o si se prioriza licencia PostgreSQL sin restricciones SaaS, misma imagen base y RLS nativa; elegir **`TimescaleDB 2.32.3`** solo si el volumen real exige compresión columnar (11,7× en spike) y la revisión jurídica aprueba la TSL (§2.2) aceptando el patrón de vistas `security_barrier`. Descartados EMQX (BSL) y ThingsBoard (BUSL). | `07-E4`, `G-ING`, `G-SER` |
| **E5 Borradores y Normativa** | PostgreSQL 18 (disparadores `app.reautenticacion` + `app.agente_ejecucion`) y servicios/routers FastAPI | Sin dependencias externas nuevas; todo ocurre dentro de la zona TI con `0034`–`0036`. | `08-E5`, `G-REG` |
| **E6 Empaquetado, TLS offline y CI (`DES/CI`)** | `docker-compose.prod.yml` único + override por digest, `caddy:2.11.9-alpine`, `age`, `gitleaks 8.30.1`, `actionlint 1.7.12` | Deliberar en **`E6p`** (`R-DEC-05`, `G-DES-07`, `G-DES-14`, `G-DES-18`): TLS offline con PKI corporativa del operador (recomendado si la tiene) o CA interna de Caddy respaldada; decisión sobre mapa base sin Internet (`G-DES-14`) y componentes opcionales Grafana/Kuma en el paquete. | `09-E6`, `G-DES`, `G-CI` |

---

## 2. Estado de las fases post-M2 y pendientes del PC

### 2.1 Punto de partida verificado
- **Hito M2 completado (`PR #15`, commit `f9e802d`, verificado en el PC el 12-dic-2026):** consolidó en `main` las fases `F0.5` hasta `F24d`, incluyendo `ADR 0001` a `ADR 0017` y revisiones Alembic `0001` a `0020_presion_baja_alarma`. Informes en [`docs/verificaciones/2026-12-12-m2/`](../verificaciones/2026-12-12-m2/INFORME_M2.md) y [`docs/verificaciones/2026-12-12-m2b/INFORME.md`](../verificaciones/2026-12-12-m2b/INFORME.md).
- **Fases `F29` y `F30` cerradas (`PR #16`, commit `e9f8713`):** investigación de código abierto, análisis de mercado/regulación, arquitectura B (`R-ARQ-02`), marco `R-AUT` y guía técnica completa `G-…` fusionadas en `main`. Con su fusión, **`R-DEC-01` queda aprobada**.
- **Calidad de agentes y reglas (`PR #17`–`PR #19`, hasta `b51c981` en `main`):** configuración de `.agents/skills` y exclusiones de evidencia en `ruff` integradas.

### 2.2 Pendientes del PC tras M2 (asignación nube vs. PC)
Los cuatro pendientes heredados tras M2 + los dos operativos de verificación de `R-EST-04` quedan asignados así para no sobrecargar el PC de 8 GB:

| # | Pendiente post-M2 | Dónde y cuándo se cierra | Estado |
|---|---|---|---|
| 1 | Volver a medir la confianza y el cierre en frío con 4.981 nudos (`cerete_v9` / red de 5.000 nudos, `R-MED-02`) | Línea base reproducible primero **en la nube** en **`E0p`**; comprobación acotada final en el PC en **`E0d` (`M3`)** | Abierto |
| 2 | Volver a tomar las capturas `04-auditoria` (nueva tabla ADR 0017) y `02-anadir-red` (sin línea repetida) con mapa base real | En el PC (navegador contra mapa base real, sin carga ML) en **`E0d` (`M2c`/`M3`)** | Abierto |
| 3 | Convertir el video de demostración (`aquality-demo-m2.webm`) a MP4 | En el PC con herramienta local de conversión en **`E0d` (`M2c`/`M3`)** | Abierto |
| 4 | Cambiar las contraseñas por defecto de `admin` y de Grafana en la instalación del PC | Acción manual del usuario en su PC (sin tocar el repositorio) antes de **`M3`** | Abierto |
| 5 | Token clásico de GitHub del historial (`R-EST-03.05`, `E0.5`) | Confirmado por el usuario el 12-dic-2026 que ya no existe en su cuenta (`G-E0-24`) | **Cerrado** |
| 6 | Leer QR de dictamen firmado desde teléfono (`R-EST-04.02`) y avalar regla `R-67d1dbf676d2` (`R-EST-04.05`) | En servidor con dominio HTTPS y firma profesional en **`E0d` (`M3`)** | Abierto |

### 2.3 Tabla de estado de las fases nuevas (`E0p` a `E6c`)

Estados posibles: `pendiente` · `en curso` · `hecha` · `descartada`. Esta tabla coincide **exactamente** con [`docs/proximos-pasos/plan.yaml`](plan.yaml).

| ID | Nombre | Etapa | Depende de | Bloqueada por (`R-DEC` / compuertas) | Migraciones | Estado | PR |
|---|---|---|---|---|---|---|---|
| `E0p` | Verificación integral post-M2 en la nube, línea base en frío y cierre de regresiones residuales | `E0` | `—` | `—` | Ninguna | `pendiente` | `—` |
| `E0a` | Bitácora inmutable y encadenada, reautenticación en calibración/telecontrol y `"Orden registrada"` | `E0` | `E0p` | `—` *(cierra pregunta `G-HAL-04` #3 antes de empezar)* | `0021_bitacora_inmutable`, `0022_bitacora_encadenada`, `0023_orden_registrada` | `pendiente` | `—` |
| `E0b` | Teselas vectoriales con RLS y `statement_timeout` por servicio | `E0` | `E0a` | `—` *(cierra pregunta `G-HAL-04` #1 antes de empezar)* | Ninguna | `pendiente` | `—` |
| `E0c` | Cuentas de servicio por organización (`aqs_`), vistas BI en Alembic y honestidad en landing | `E0` | `E0b` | `R-DEC-10` | `0024_cuentas_servicio`, `0025_vistas_bi` | `pendiente` | `—` |
| `E0d` | Hito `M3`, puesta en marcha del piloto con campaña real (`F17`) y compuerta `R-COMP-01` *(operativa)* | `E0` | `E0c` | `R-DEC-02`, `R-DEC-05`, `R-DEC-07`, aval 100 % reglas y acta del operador | Ninguna | `pendiente` | `—` |
| `E1a` | Pronóstico de demanda liviano por organización y retiro de N-HiTS del camino principal (`F14`) | `E1` | `E0d` | `—` *(código adelantable tras `E0c` con `ANALITICA_HABILITADA=false`; confirma `G-HAL-04` #6–7)* | `0026_e1_pronostico` | `pendiente` | `—` |
| `E1b` | Detección de anomalías por residuo modelo–medición y caudal mínimo nocturno con CUSUM (`F15`) | `E1` | `E1a` | `—` | `0027_e1_deteccion_mnf` | `pendiente` | `—` |
| `E1c` | Calibración de rugosidad por grupos (`F16`), balance hídrico IPUF y pantallas de analítica | `E1` | `E1b` | `—` | `0028_e1_rugosidad`, `0029_e1_balance_ipuf` | `pendiente` | `—` |
| `E2a` | Registro encadenado de agentes (`REG`) y catálogo de 11 herramientas con contrato (`HER`) | `E2` | `E1c` | `—` *(`R-DEC-01` aprobada)* | `0030_registro_agente` | `pendiente` | `—` |
| `E2b` | Servidor MCP interno (`/mcp/`), `response_model` en 15 endpoints vinculados y pantalla `/herramientas` | `E2` | `E2a` | `—` | Ninguna | `pendiente` | `—` |
| `E2c` | Banco de evaluación (`EVA`) en bloqueo aislado (`requirements-eval.lock`), ≥ 100 muestras y `banco-eva` | `E2` | `E2b` | Revisión de ≥ 100 muestras con el ingeniero del piloto | Ninguna | `pendiente` | `—` |
| `E3p` | Deliberación y elección tecnológica agéntica: hardware/servidor de modelo local, `SEU` y `NUB` *(ADR)* | `E3` | `E2c` | `R-DEC-03` *(y opcional `R-DEC-06`)* | Ninguna | `pendiente` | `—` |
| `E3a` | Sesiones del asistente, cola `agentes` y orquestador `ORQ` con verificador numérico y aprobaciones diferidas | `E3` | `E3p` | `—` | `0031_asistente` | `pendiente` | `—` |
| `E3b` | Filtro de seudonimización (`SEU`), adaptador de nube apagado por defecto (`NUB`) e interfaz `/asistente` | `E3` | `E3a` | `—` | Ninguna | `pendiente` | `—` |
| `E3c` | Servicio de modelo local (`MOD`) sin egreso y corrida del banco `EVA` con modelo real sin Internet (`M5`) | `E3` | `E3b` | `R-DEC-03` | Ninguna | `pendiente` | `—` |
| `E4p` | Deliberación tecnológica de motor de series de tiempo y conducto DMZ OT con el operador *(ADR)* | `E4` | `E3c` | `R-DEC-04` y acuerdo técnico con el operador | Ninguna | `pendiente` | `—` |
| `E4a` | Ingesta idempotente por lotes, calidad de datos, vigilancia A3 y cierre humano de alertas | `E4` | `E4p` | `—` | `0032_telemetria_conector` | `pendiente` | `—` |
| `E4b` | Particionado de series (`F19`), conector DMZ de solo lectura (`F18`) y prueba con volumen real (`M6`) | `E4` | `E4a` | `R-DEC-04` y prueba negativa OT del operador | `0033_telemetria_partman` o `0033_telemetria_timescaledb` | `pendiente` | `—` |
| `E5a` | Marca transaccional de reautenticación, registro normativo versionado (`F22`) y motor de borradores A2 | `E5` | `E3c`, `E4b` | `R-DEC-07` | `0034_registro_normativo`, `0035_borradores_agente` | `pendiente` | `—` |
| `E5b` | Órdenes de trabajo desde alertas sin escritura OT, pantallas `/borradores` y `/ordenes`, `EVA` A2 y revisión | `E5` | `E5a` | Revisión de ≥ 10 borradores por el ingeniero del piloto | `0036_ordenes_trabajo` | `pendiente` | `—` |
| `E6a` | Calidad continua (`F23`): CI liviano/pesado, acciones por SHA, regla gitleaks modelos y objetivos `make ci-*` | `E6` | `E3c` | `—` *(adelantable desde `E0` a pedido del usuario)* | Ninguna | `pendiente` | `—` |
| `E6p` | Deliberación tecnológica de despliegue, mapa base sin Internet, TLS offline y licencias de paquete *(ADR)* | `E6` | `E6a`, `E5b` | `R-DEC-05` | Ninguna | `pendiente` | `—` |
| `E6b` | Paquete de instalación sin Internet (`F20`), TLS sin ACME, respaldo PKI Caddy y prueba en VM limpia (`M7`) | `E6` | `E6p` | `R-DEC-05`, `R-DEC-03` | Ninguna | `pendiente` | `—` |
| `E6c` | Despliegue en nube pública en el proveedor del primer contrato (`F21a`, fase final condicional) | `E6` | `E6b` | `R-DEC-05` | Ninguna | `pendiente` | `—` |

---

## 3. Decisiones R-DEC-01 a R-DEC-10 y confirmaciones técnicas previas

### 3.1 Decisiones estratégicas y de producto (`R-DEC-01` a `R-DEC-10`)
Fuente: [`docs/horizonte/AQUALITY_ROADMAP.md`](../horizonte/AQUALITY_ROADMAP.md#L896-L910). Lo que dependa de una decisión abierta se ejecuta solo tras confirmarse la opción elegida (`SI R-DEC-xx = <opción>`).

| ID | Decisión | Estado | Opciones documentadas | Quién decide | Qué fases bloquea |
|---|---|---|---|---|---|
| `R-DEC-01` | Aprobar `AQUALITY_ROADMAP.md` (cubre F30 y el replanteamiento de producto) | **aprobada** *(usuario fusionó PR #16 `e9f8713`)* | Aprobar / cambios / otro análisis | El usuario | Desbloqueó `E2a` en adelante |
| `R-DEC-02` | Operador del piloto, red `.inp`/GIS real y convenio Ley 1581 | **abierta** | Prestador piloto con macromedición y disposición a campaña de campo | El usuario + operador | `E0d` (`R-COMP-01`) y activación en piloto de `E1`–`E6` |
| `R-DEC-03` | Hardware y entorno del modelo local | **abierta** | `servidor_operador_cpu` / `equipo_nuevo_dedicado` / `gpu_nvidia` | El usuario *(con análisis en `E3p`)* | `E3p`, `E3c`, `E6b` |
| `R-DEC-04` | Motor de series de tiempo en E4 | **abierta** | `pg_partman` (PostgreSQL puro) / `TimescaleDB` (requiere revisión legal TSL §2.2) | El usuario *(con análisis en `E4p` y medición E4)* | `E4p`, `E4b` |
| `R-DEC-05` | Modo de despliegue del piloto y producción | **abierta** | `servidor_operador` (sin Internet) / `nube` (o servidor gestionado con dominio) | El usuario y el operador | `E0d` (piloto), `E6p`, `E6b`, `E6c` |
| `R-DEC-06` | Proveedor de modelo en la nube opcional detrás de `SEU` | **abierta** *(opcional; no bloquea ruta local)* | Cualquier proveedor que pase el banco `EVA` y ofrezca ZDR/acuerdo de datos (`R-CAT-07`) | El usuario *(con resultados de `EVA`)* | Solo activación opcional de `NUB` |
| `R-DEC-07` | Puntos de campo (`F17`), alcance normativo avalado y revisión jurídica Ley 1581 | **abierta** | Definido en red del piloto con ingeniero civil y asesor jurídico | Ingeniero del piloto + asesor + usuario | `E0d` (`F17` + 100 % aval) y `E5a` (cotejo oficial de normas) |
| `R-DEC-08` | Esquema de precios y comercialización | **abierta** | Por instancia / por suscriptores / entrada gratuita limitada | El usuario | Comercialización post-piloto (no bloquea fases técnicas) |
| `R-DEC-09` | Búsqueda manual de procesos SECOP II de referencia | **abierta** | Consulta manual en SECOP II (API bloqueada en spikes) | El usuario | `R-DEC-08` / memoria comercial |
| `R-DEC-10` | Destino de `frontend/aquality-landing` (`E0.7`) | **abierta** | `corregir` (retirar cifras/logos no medidos) / `retirar` (archivar o eliminar legado Vite) | El usuario | `E0c` |

### 3.2 Confirmaciones técnicas previas de `11-HALLAZGOS.md` (`G-HAL-04`)

| Pregunta (`G-HAL-04`) | Cuándo se confirma | Opciones registradas | Impacto en las fases |
|---|---|---|---|
| `#1` Teselas por la API (`E0.3` opción B) vs. Martin con ticket HMAC (opción A) | En `E0p` (antes de `E0b`) | Opción B recomendada (reemplaza Martin en prod + ADR 0018) vs. Opción A | Define `E0b` |
| `#2` ¿Reautenticación también en `aval_reglas.revocar`? (`G-E0-40`) | En `E0p` (antes de `E0a`) | Agregar `reautenticar(..., accion="la revocación del aval")` vs. dejarlo para E5 | Afecta `E0a` |
| `#3` ¿Mantener `0022_bitacora_encadenada` en `E0a` o diferirla a `REG` (`E2a`)? | En `E0p` (antes de `E0a`) | Incluir `0022` en `E0a` (como diseña `03-E0`) vs. omitirla y encadenar solo `REG` | Afecta `E0a` |
| `#4` ¿Separar usuario de migraciones del usuario de aplicación (`G-E0-45`)? | En `E0p` / `E0c` | Mantener `aquality_app` + `SET ROLE aquality_rls` vs. rol de app sin `BYPASSRLS` | Afecta `E0b`/`E0c` |
| `#5` Firma legal en pie de página de landing (`G-E0-48`, si `R-DEC-10 = corregir`) | En `E0c` | `"Aquality S.A.S. (en constitución)"` vs. nombre anterior | Afecta `E0c` |
| `#6`–`#8` `libgomp1` en `Dockerfile.prod`, límite de 1 GB de `api` (+≈276 MB) y `ON DELETE RESTRICT` en tablas de evidencia | En `E1a` (antes de dependencias/migración `0026`) | `LightGBM` + `libgomp1` vs. `HistGradientBoosting`; subir límite CI vs. imagen sim; `RESTRICT` en `red_id` | Afecta `E1a` |
| `#10`–`#15` Huella SHA-256 de pesos en `EVA`, alcance de `SEU` sobre personal, guardia estricta, `auditar_proyecto` en E2, retención de preguntas y roles de `/asistente` | En `E3p` (y `#13` en `E2a`) | Documentado como opciones en `E2a` y `E3p` | Define `E2a` y `E3a`–`E3c` |
| `#16` Meses de retención de telemetría cruda (`7 días` actual vs. `13 meses`) y retiro de `limpiar_telemetria_raw` | En `E4p` | Confirmar meses con usuario e ingeniero + orden de eliminación | Define `E4a`–`E4b` |
| `#17`–`#19` Roles y texto `"Reportada como completada"` en `E5`; mapa base offline (`G-DES-14`), Grafana/Kuma y revisión legal TSL/AGPL/NVIDIA (`G-DES-18`) | En `E5b` y `E6p` | Opciones documentadas en `08-E5`, `09-E6` y `10-TRANSVERSAL` | Define `E5b` y `E6b` |

---

## 4. Especificación de las fases nuevas

Cada subsección está dimensionada para ejecutarse en **un solo chat y un solo PR revisable**. Ninguna fase nueva empieza sin revisar si tiene compuertas o decisiones abiertas en `§3`. Las rutas que se crean en cada fase se indican explícitamente con **`(nuevo)`**; el resto existe en `main`.

---

### E0p. Verificación integral post-M2 en la nube, línea base en frío y cierre de regresiones residuales

- **Por qué:** el hito `M2` (`PR #15`, `f9e802d`) se integró cuando GitHub Actions llevaba días sin arrancar por facturación (`PLAN_MAESTRO_HASTA_M2.md`), y quedaron mediciones pendientes (`R-MED-02`: confianza y cierre en frío con 4.981 nudos) además de dudas de forma (`R-CON-15`) y preguntas previas a E0 (`G-HAL-04` #1–#4). Verificar primero toda la pila **en la nube** garantiza que `main` no arrastra regresiones antes de añadir las migraciones `0021`–`0036` y evita agotar los 8 GB de RAM del PC.
- **Qué `R-…` cumple:** `R-ETA-00` (cierre de `E0.9`), `R-CON-15`, `R-MED-02`, `R-BRE-12`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-BAS-01`–`G-BAS-14` en [`docs/horizonte/guia-tecnica/01-BASE-ACTUAL.md`](../horizonte/guia-tecnica/01-BASE-ACTUAL.md);
  - `G-E0-29` y `G-E0-30` (N7) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-CI-09` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04` y `G-HAL-06` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. Correr **en la nube** la batería completa sobre `main` (`pytest tests/` con PostgreSQL 18 + PostGIS 3.6 + Valkey + workers Celery + SeaweedFS + Azurite; `ruff`; `mypy`; `Vitest`; `npm run build`; E2E con `frontend/aquality-web/e2e/contenedor.sh`; humo y `scripts/prueba_restauracion.sh`).
  2. Medir en frío en la nube el tiempo por etapas de `recalcular_confianza_task` y de `analizar_cierre` con `cerete_v9` / red sintética de 5.000 nudos (`[CONFIANZA] … etapas (s)` y `segundos_tarea`), memoria de contenedores (`docker stats`) y respuesta de la API durante el cálculo.
  3. **Si aparecen regresiones reales heredadas de `M2`:** corregir únicamente esos defectos puntuales con su prueba de regresión (sin introducir funcionalidad nueva de `E0a`+). Si todo está en verde, esta fase cierra solo con el informe de verificación y la confirmación de respuestas de `G-HAL-04`.
  4. Recoger del usuario las decisiones técnicas previas de `G-HAL-04`: `#1` teselas por API (opción B) vs. Martin con HMAC (opción A), `#2` reautenticación en `aval_reglas.revocar`, `#3` conservar `0022_bitacora_encadenada` en `E0a` o moverla a `E2a`, `#4` rol de app separado de migraciones, y recordar `R-DEC-10` para `E0c`.
- **Fuera de alcance:** crear migraciones `0021`–`0025`, implementar `E0.1`–`E0.8`, tomar capturas CARTO o editar video (se hacen en el PC dentro de `E0d`), o reescribir `PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`.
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
  4. `frontend/aquality-web/e2e/contenedor.sh` pasa la suite completa dos veces seguidas (`41/41` o total vigente sin reintentos).
  5. `scripts/humo_produccion.sh` y `scripts/prueba_restauracion.sh` pasan en entorno Docker de nube, dejando línea base medida en `docs/verificaciones/<fecha>-m2-nube/INFORME.md` *(nuevo)* y SHA-256 intacto de `red_activa.inp`.
  6. El usuario confirma por escrito las respuestas a `G-HAL-04` `#1`–`#4` antes de iniciar `E0a`.
- **Compuertas humanas:** validación explícita del informe por el usuario y respuestas a `G-HAL-04` `#1`–`#4`.
- **Riesgos:** que `pg_dump` del entorno sea 16 en lugar de 18 (mitigación: envoltorio con `postgis/postgis:18-3.6`, `§1.4`); que falte un worker Celery corriendo al ejecutar `test_f13_organizaciones` (`/health` 503, `G-HAL-03`).
- **Tamaño `[ESTIMACIÓN]`:** 0,3–0,6 semanas-persona (hasta 1 semana-persona si hubiera regresiones que corregir).

---

### E0a. Bitácora inmutable y encadenada, reautenticación en calibración/telecontrol y `"Orden registrada"`

- **Por qué:** cierra tres brechas críticas de integridad y responsabilidad humana antes del piloto (`R-BRE-03`, `R-BRE-04`, `R-BRE-08`, `R-CON-04`, `R-CON-08`): hoy la bitácora se puede borrar/alterar, aprobar calibración o telecontrol no exige contraseña, y telecontrol responde `"Comando aprobado y ejecutado"` sin actuar sobre ningún equipo.
- **Qué `R-…` cumple:** `R-ETA-00` (`E0.1`, `E0.2`, `E0.4`), `R-EST-03.01`, `R-EST-03.02`, `R-EST-03.03`, `R-AUT-02.02`, `R-AUT-02.03`, `R-AUT-02.04`, `R-PRI-02`.
- **Qué `G-…` debe seguir:**
  - `G-E0-20`, `G-E0-21`, `G-E0-23`, `G-E0-31`, `G-E0-32`, `G-E0-33`, `G-E0-36`, `G-E0-40`, `G-E0-41`, `G-E0-05`, `G-E0-06`, `G-E0-08` (puntos 1–3) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **`0021_bitacora_inmutable` (`G-E0-21`, `G-E0-31`):** crear tabla `aq_permisos_rls` (`bitacora_accesos` `{SELECT,INSERT}`, `organizaciones` `{SELECT}`), reescribir `aq_otorgar_rls()` para respetarla en cada arranque (`migraciones.py`), y crear disparadores `BEFORE UPDATE OR DELETE` y `BEFORE TRUNCATE` en `bitacora_accesos` con la única excepción del `SET NULL` de `usuario_id` por borrado de usuario (`pg_trigger_depth() > 1`). Ajustar limpieza en `tests/test_f07_respaldos.py` y `tests/test_f10a_servicios.py`.
  2. **`0022_bitacora_encadenada` (condicional a `G-HAL-04` #3):**
     - **SI `G-HAL-04 #3 = mantener 0022 en E0a`:** añadir `cadena_pos`, `hash_anterior`, `hash_fila`, `aq_hash_bitacora` (sin `usuario_id`), disparador `BEFORE INSERT` con `pg_advisory_xact_lock`, función `aq_verificar_bitacora()` y relleno ordenado.
     - **SI `G-HAL-04 #3 = diferir cadena a REG (E2)`:** omitir `0022_bitacora_encadenada` y apuntar `down_revision` de `0023_orden_registrada` a `0021_bitacora_inmutable` (`G-E0-05`), sin reutilizar el número `0022` en adelante (`G-IND-07`).
  3. **Reautenticación (`G-E0-20`, `G-E0-36`):** extender `firma.reautenticar` con parámetro `accion` (manteniendo contador Redis compartido `aq:firma:fallos:{usuario_id}`); exigir `password` obligatorio en `POST /api/v1/calibracion/{id}/aprobar` (antes de `aprobar_calibracion`) y `POST /api/v1/scada/control/comandos/{id}/aprobar`, con registro `exito=False` en bitácora y 403/429 sin cerrar sesión.
     - **SI `G-HAL-04 #2 = incluir revocar aval`:** añadir `password` y `reautenticar(..., accion="la revocación del aval")` a `aval_reglas.revocar` y `POST /api/v1/firmas/reglas/revocar` (`src/api/routers/firmas.py`).
  4. **`"Orden registrada"` (`0023_orden_registrada`, `G-E0-23`, `G-E0-33`):** migrar `'ejecutado'` → `'orden_registrada'`, `ejecutado_en` → `registrada_en` y agregar `aprobado_por`; actualizar `telecontrol.py`, `scada_control.py` y WebSocket (`"Orden registrada"`, cero ocurrencias de `ejecutad`).
  5. **Frontend (`G-E0-08`, conservando CRLF):** crear componente compartido `CampoReautenticacion.tsx` *(nuevo)*; integrarlo en `CalibracionPanel.tsx`, `useCalibracion.ts`, `ValveControl.tsx`, `ControlPanel.tsx` y `useTelecontrol.ts` (diálogo explícito, botón `"Aprobar y registrar orden"`, cero cadenas `"ejecutad"`), y opcionalmente unificar en `DocumentosFirma.tsx`, `AvalReglas.tsx` e `ImpactoExistentes.tsx`.
- **Fuera de alcance:** teselas por API o Martin (`E0b`), `statement_timeout` (`E0b`), cuentas de servicio (`E0c`), vistas BI (`E0c`), landing (`E0c`).
- **Archivos principales:**
  - `alembic/versions/0021_bitacora_inmutable.py` *(nuevo)*, `0022_bitacora_encadenada.py` *(nuevo, condicional)*, `0023_orden_registrada.py` *(nuevo)*;
  - `src/api/services/firma.py`, `calibracion.py`, `telecontrol.py`, `aval_reglas.py` *(si `#2`)*;
  - `src/api/schemas/calibracion.py`, `telecontrol.py`; `src/api/routers/calibration.py`, `scada_control.py`, `firmas.py` *(si `#2`)*;
  - `src/api/core/bitacora.py`;
  - `frontend/aquality-web/src/components/auth/CampoReautenticacion.tsx` *(nuevo)*; `features/calibracion/CalibracionPanel.tsx`, `hooks/useCalibracion.ts`, `features/telecontrol/ValveControl.tsx`, `ControlPanel.tsx`, `hooks/useTelecontrol.ts`.
- **Migraciones:** `0021_bitacora_inmutable`, `0022_bitacora_encadenada` *(condicional a `#3`)*, `0023_orden_registrada`.
- **Pruebas:** `tests/test_e0_reautenticacion.py` *(nuevo)*, `tests/test_e0_bitacora.py` *(nuevo)*, `tests/test_e0_telecontrol_texto.py` *(nuevo)*, `tests/test_e0_revisiones.py` *(nuevo: ID ≤ 32 caracteres)*, ajustes en `test_f10a_servicios.py`, `test_semana1_api_datos_reales.py`, `test_semana2_aprobacion.py`, `test_f07_respaldos.py` y `frontend/aquality-web/e2e/aquality.spec.ts` (E2E 15 con `E2E_APROBAR_CALIBRACION=1`), más Vitest en `CampoReautenticacion`, calibración y telecontrol. Todas corridas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Calibración y telecontrol exigen reautenticación (`422` sin clave, `403` clave errada, `429` al 5.º fallo), bitácora rechaza `UPDATE`/`DELETE`/`TRUNCATE` y conserva `SET NULL`, y respuestas de telecontrol no contienen `ejecutad`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0_reautenticacion.py tests/test_e0_bitacora.py tests/test_e0_telecontrol_texto.py tests/test_e0_revisiones.py -q`.
  2. Migraciones reversibles y esquema idéntico: `PYTHONPATH=src:. alembic downgrade 0020_presion_baja_alarma && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.comparar_esquemas --url-admin "$DATABASE_URL"`.
  3. Frontend sin `"ejecutad"` y pruebas verdes: `rg -n "ejecutad" frontend/aquality-web/src/features/telecontrol frontend/aquality-web/src/hooks/useTelecontrol.ts` (vacío) y `cd frontend/aquality-web && npm run lint && npm run build && npm run test`.
  4. Regresión completa en la nube: `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** decisión previa sobre `G-HAL-04` `#2` y `#3` (recogida en `E0p`) y revisión/aprobación del PR por el usuario.
- **Riesgos:** que `pg_dump` + `restore.sh` interactúe con disparadores de `0022` si se incluye la cadena (verificar con `test_f07_respaldos.py` y `pg_dump` 18); olvidar el contador compartido `aq:firma:fallos:{uid}`; regresiones de CRLF en frontend.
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
     - **SI `G-HAL-04 #1 = Opción B (teselas por la API, recomendada)`:** crear `src/api/routers/teselas.py` *(nuevo)* (`GET /api/v1/teselas/{fuente}/{z}/{x}/{y}`, lista blanca `teselas.FUNCIONES`, validación `z` 0–22 y `x,y`, `teselas.autorizar` + RLS en sesión, `Cache-Control: private`); reescribir `Caddyfile` (`/tiles/*` → `/api/v1/teselas{path}` sin `forward_auth`); retirar servicio `martin` de `docker-compose.prod.yml` (conservándolo solo en `docker-compose.yml` de desarrollo si ayuda a depurar); redactar `docs/adr/0018-teselas-por-la-api.md` *(nuevo)* reemplazando `0004` en producción; actualizar `docs/horizonte/ROADMAP_EVOLUCION.md` §0 y `tests/test_f13_organizaciones.py` / `scripts/humo_produccion.sh`.
     - **SI `G-HAL-04 #1 = Opción A (Martin con rol sin BYPASSRLS + ticket HMAC)`:** diseñar en un spike previo `pgcrypto` el rol `aquality_martin` y el ticket HMAC antes de codificar (`[NO VERIFICADO]` en la guía; la IA se detiene a validar el spike).
  3. **`statement_timeout` por servicio (`G-E0-25`, `G-E0-46`):** leer `DB_STATEMENT_TIMEOUT_MS` en `src/core/config.py` y pasarlo en `connect_args={"options": f"-c statement_timeout={ms}"}` de `src/api/core/database.py` (no `ALTER ROLE`, porque no aplica tras `set_config('role', ...)`), traducir SQLSTATE `57014` (`QueryCanceled`) a 503 claro, configurar `30000` en `api` y `0` (o techo alto) en workers de simulación/calibración en `docker-compose.prod.yml` y `.env.example`.
- **Fuera de alcance:** separación de superusuario de migraciones vs. rol de app (si se pide en `G-HAL-04` `#4`, resolver diseño específico), cuentas de servicio (`E0c`), vistas BI (`E0c`).
- **Archivos principales:**
  - `src/api/routers/teselas.py` *(nuevo si Opción B)*, `src/api/services/teselas.py`, `src/api/main.py`;
  - `src/core/config.py`, `src/api/core/database.py`, `src/api/core/problemas.py`;
  - `Caddyfile`, `docker-compose.prod.yml`, `.env.example`, `scripts/humo_produccion.sh`, `docs/horizonte/ROADMAP_EVOLUCION.md`;
  - `docs/adr/0018-teselas-por-la-api.md` *(nuevo si Opción B)* y `docs/adr/README.md`;
  - `tests/test_e0_teselas.py` *(nuevo)* y `tests/test_e0_timeout.py` *(nuevo)*.
- **Migraciones:** Ninguna.
- **Pruebas:** `tests/test_e0_teselas.py` (sesión org A pidiendo `?red=` o `?org=` de B → `200` con `0` bytes; org B recibe MVT; sin sesión → `401`), `tests/test_e0_timeout.py` (`pg_sleep(3)` cortado a 1,5 s en modos sistema y organización, y `SET LOCAL statement_timeout = 0` funcional), `tests/test_f01_despliegue.py`, `tests/test_f13_organizaciones.py` y `frontend/aquality-web/e2e/contenedor.sh` (capas mapa `18a`–`18d` y humo). En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Teselas aisladas por RLS y timeout operativo por conexión: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0_teselas.py tests/test_e0_timeout.py tests/test_f13_organizaciones.py -q`.
  2. Composición y humo sin puertos de Martin expuestos: `make compose-config` y `scripts/humo_produccion.sh` sobre `docker-compose.prod.yml` en la nube.
  3. E2E y calidad completa: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** decisión `G-HAL-04 #1` (y `#4` si aplica) y aprobación del `ADR 0018` + PR por el usuario.
- **Riesgos:** carga adicional sobre el pool de conexiones SQLAlchemy (`20 + 10`) y *threadpool* de FastAPI con paneos rápidos (mitigado con `Cache-Control: private` + parámetro `v=teselas_version` + `statement_timeout` 30 s + medición en `M3`).
- **Tamaño `[ESTIMACIÓN]`:** 1,0 semana-persona (1 PR).

---

### E0c. Cuentas de servicio por organización (`aqs_`), vistas BI en Alembic y honestidad en landing

- **Por qué:** se requieren identidades máquina no humanas con RLS para telemetría y MCP (`R-EST-03.06`), las vistas BI estaban rotas fuera de Alembic y usaban credenciales fijas/principales (`R-EST-02.16`, `G-E0-44`), y `frontend/aquality-landing` contiene cifras, logos externos y enlaces falsos que violan `R-PRI-05` (`R-BRE-10`).
- **Qué `R-…` cumple:** `R-ETA-00` (`E0.6b`, `E0.7`, `E0.8`), `R-EST-03.06`, `R-EST-04.03`, `R-BRE-07`, `R-BRE-10`, `R-PRI-05`, `R-DEC-10`.
- **Qué `G-…` debe seguir:**
  - `G-E0-26`, `G-E0-27`, `G-E0-28`, `G-E0-34`, `G-E0-35`, `G-E0-37`, `G-E0-43`, `G-E0-44`, `G-E0-47`, `G-E0-08` (punto 4), `G-E0-10` en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md);
  - `G-HAL-02` (`H-E5-03` fijar GUC `app.cuenta_servicio_id` en `requiere_cuenta_servicio` y `rls.py`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Cuentas de servicio (`0024_cuentas_servicio`, `G-E0-26`, `G-E0-34`, `G-E0-37`):** tabla `cuentas_servicio` (prefijo `"aqs_"`, SHA-256, alcances `{telemetria:escribir, herramientas:leer, herramientas:calcular}`, CHECK revocación con `coalesce(length(btrim(motivo_revocacion)), 0) >= 5`, RLS + disparador sin `DELETE`), fila `{SELECT,INSERT,UPDATE}` en `aq_permisos_rls`; módulo `src/api/core/cuentas_servicio.py` *(nuevo)* que fija `rls.de_organizacion(org, None)` **y** la GUC `app.cuenta_servicio_id` (`H-E5-03`), limitador Redis `aq:servicio:fallos:ip:{ip}` (20 fallos / 15 min → 429); bitácora con parámetro opcional `organizacion_id` y eventos nuevos; routers/esquemas `POST/GET/revocar` en `/api/v1/cuentas-servicio` (solo `admin`, con `reautenticar`); sección de UI en `(platform)/usuarios` *(opcional o diferible si lo aprueba `G-E0-08`)*; y soporte `usuario_o_cuenta` inicial en `POST /api/v1/telemetria/ingesta` si ya se habilita o dejando la función exportada lista para `E4a`.
  2. **Vistas BI en Alembic (`0025_vistas_bi`, `G-E0-28`, `G-E0-35`, `G-E0-44`):** crear las 6 vistas materializadas `mv_*` contra el esquema real (`created_at`, `periodo_ano`, `pct_muestras_no_cumplen` sin "IRCA" ni `riesgo_score`), `ALTER FUNCTION presion_minima_red(integer) SET search_path = public, pg_temp`, rol `grafana_bi` (`NOLOGIN` en migración, `statement_timeout = '5s'`, política `aq_bi_lectura` en 5 columnas de `redes`), activación en `inicializar_plataforma.py` con `GRAFANA_BI_PASSWORD`, datasource `grafana/provisioning/datasources/bi-postgres.yml` leyendo `${GRAFANA_BI_PASSWORD}` y ajuste de tableros (`$__red_id`, columnas nuevas) más ajuste documentado de `test_las_vistas_usan_los_permisos_de_quien_consulta` en `tests/test_f13_organizaciones.py` para exigir que ninguna vista materializada sea legible por `aquality_rls` (`G-E0-43`).
  3. **Landing (`E0.7`, `R-DEC-10`, `G-E0-27`):**
     - **SI `R-DEC-10 = corregir`:** ejecutar los 17 cambios L1–L17 (`SocialProofSection.tsx` y carga externa de favicons/avatares eliminadas; retirar `"95 %"`, `"< 1hr"`, cifras de ejemplo sin rótulo, enlace a `qatium.app` y afirmaciones falsas de actuación física; reescribir `"Orden registrada"` y alcance real sin agente; firma de pie según `G-HAL-04 #5`).
     - **SI `R-DEC-10 = retirar`:** retirar/archivar `frontend/aquality-landing/` ajustando `tests/test_f10a_orden_estandar.py:144` y documentación que la cite.
- **Fuera de alcance:** firma del convenio Ley 1581 con el operador (`E0d`), campaña `F17` (`E0d`), analítica `E1`, pruebas `EVA`.
- **Archivos principales:**
  - `alembic/versions/0024_cuentas_servicio.py` *(nuevo)*, `0025_vistas_bi.py` *(nuevo)*;
  - `src/api/core/cuentas_servicio.py` *(nuevo)*, `src/api/core/rls.py`, `src/api/core/bitacora.py`;
  - `src/api/schemas/cuentas_servicio.py` *(nuevo)*, `src/api/routers/cuentas_servicio.py` *(nuevo)*, `src/api/main.py`, `src/scripts/inicializar_plataforma.py`;
  - `grafana/provisioning/datasources/bi-postgres.yml`, tableros `grafana/`, `.env.example`, `docker-compose.prod.yml`;
  - `frontend/aquality-landing/src/components/**` *(o archivo/retiro según `R-DEC-10`)*;
  - `tests/test_e0_cuentas_servicio.py` *(nuevo)*, `tests/test_e0_bi.py` *(nuevo)*, `tests/test_f13_organizaciones.py`.
- **Migraciones:** `0024_cuentas_servicio`, `0025_vistas_bi`.
- **Pruebas:** `tests/test_e0_cuentas_servicio.py` (`aqs_` hash-only, RLS A/B, 401/403/429, revocación y `app.cuenta_servicio_id`), `tests/test_e0_bi.py` (`REFRESH CONCURRENTLY`, permisos `grafana_bi`, corte a 5 s, bloqueo a `aquality_rls`), `tests/test_f09_alembic.py`, `tests/test_f13_organizaciones.py` (incluido `TestMigracionF27b`), más grep de cifras en `frontend/aquality-landing`. En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Cuentas de servicio y vistas BI aisladas y probadas: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e0_cuentas_servicio.py tests/test_e0_bi.py tests/test_f13_organizaciones.py -q`.
  2. Cadena `0001..0025` ida y vuelta y equivalente al esquema legado: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.comparar_esquemas --url-admin "$DATABASE_URL"`.
  3. Landing sin cifras no medidas (`SI R-DEC-10 = corregir`): `rg -nE "[0-9]+ ?%|[0-9]+(\.[0-9]+)?M|< ?1 ?hr|qatium" frontend/aquality-landing/src` (vacío) + revisión manual L1–L17 (`G-E0-27`).
  4. Puerta completa en la nube: `ruff check . && ruff format --check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` + `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** decisión **`R-DEC-10`** del usuario (`corregir` vs. `retirar` landing) y confirmación `G-HAL-04 #5`; aprobación del PR por el usuario.
- **Riesgos:** `aq_otorgar_rls()` en arranque devolviendo permisos a tablas si faltan filas en `aq_permisos_rls`; `grafana_bi` leyendo todas las organizaciones mientras no exista filtrado multiorganización en Grafana (`G-E0-15`); rotación de credenciales en Grafana (`M3`).
- **Tamaño `[ESTIMACIÓN]`:** 1,5–1,8 semanas-persona (1 PR).

---

### E0d. Hito M3, puesta en marcha del piloto con campaña real (`F17`) y compuerta `R-COMP-01` *(operativa, no es código de producto)*

- **Por qué:** cierra los pendientes visuales del PC tras M2 (`§2.2`), valida todo el código `E0` en el entorno real del piloto (servidor del operador o servidor de Aquality con dominio), ejecuta la campaña real de campo (`F17`, sin datos inventados) y verifica cada requisito de `R-COMP-01` antes de habilitar cualquier etapa posterior (`E1`–`E6`).
- **Qué `R-…` cumple:** `R-ETA-00` (salidas e "Hecho cuando" 1–8), `R-COMP-01`, `R-DEC-02`, `R-DEC-05`, `R-DEC-07`, `R-EST-04`, `R-MED-02`, `R-MER-04.07`.
- **Qué `G-…` debe seguir:**
  - `G-E0-29`, `G-E0-30` (`N1`–`N9`), `G-E0-38` (`R-COMP-01`) y `G-E0-14` (`H5`, `H7`) en [`docs/horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md`](../horizonte/guia-tecnica/03-E0-PUESTA-EN-PILOTO.md).
- **Alcance:**
  1. **Cierre ligero en el PC (`M2c`, sin perfiles pesados):** tomar capturas `04-auditoria` y `02-anadir-red` con mapa base CARTO; medir `aqFlujo` con GPU en Chrome (`docs/verificaciones/f24c-fps-mapa.md`); convertir video a MP4; cambiar contraseñas de `admin` y Grafana.
  2. **Despliegue de piloto (`R-DEC-02`, `R-DEC-05`):**
     - **SI `R-DEC-05 = servidor_operador`:** levantar pila sin exposición externa no deseada, HTTPS corporativo o interno (acuerdo de acceso de soporte según convenio `N5`).
     - **SI `R-DEC-05 = nube` / servidor con dominio:** dominio público DNS, Caddy con HTTPS ACME, respaldo cifrado `age` hacia destino externo.
  3. **Cuentas, reglas y campaña real (`F17`):** 0 cuentas de demostración en la organización piloto, ≥ 1 cuenta real por rol usado; 100 % de las reglas activas avaladas con firma profesional (incluida `R-67d1dbf676d2`, `R-EST-04.05`); lectura del QR desde teléfono (`R-EST-04.02`); carga del modelo `.inp`/GIS real del operador, puntos de campo (`R-DEC-07`), calibración aprobada con contraseña (`E0a`) y MAE real documentado, dejando sectores en `N3` respaldados por mediciones.
  4. **Línea base `M3` y acta:** medir cierre, banda de confianza, auditoría, memoria y latencia de teselas por API bajo carga en el servidor (`N7`, `R-BRE-12`); archivar contrato de transmisión Ley 1581 y acta de aceptación del piloto **fuera del repositorio**; redactar el informe en `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)*.
- **Fuera de alcance:** cambios de esquema Alembic, funciones de analítica `E1` activadas en producción, conectores SCADA (`E4`), instalación de modelo de lenguaje (`E3`).
- **Archivos principales:**
  - `docs/assets/capturas/04-auditoria.webp`, `02-anadir-red.webp`; `README.md` (solo si ajusta enlace/nota de video MP4 o capturas);
  - `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)*; `docs/proximos-pasos/PLAN_MAESTRO.md` y `plan.yaml` (actualización de estado tras compuerta).
- **Migraciones:** Ninguna.
- **Pruebas:** humo HTTPS (`BASE_URL=https://<dominio> make humo`), verificación de QR en teléfono, consulta SQL de cuentas demo (`0`) y cobertura de avales (`100 %`), y simulacro `scripts/prueba_restauracion.sh` en entorno de pruebas.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. HTTPS y humo verde en servidor del piloto: `BASE_URL=https://<dominio> scripts/humo_produccion.sh`.
  2. Organización piloto sin cuentas de demostración y 100 % reglas activas avaladas (consulta de auditoría documentada en informe `N2`/`N3`).
  3. Calibración sobre red del operador aprobada con reautenticación, MAE real medido y nudos en `N3` (`N4`).
  4. Convenio Ley 1581 y acta escrita del operador archivados fuera del repositorio (`N5`, `N6`).
  5. Informe `docs/verificaciones/<fecha>-piloto/INFORME.md` *(nuevo)* completo con línea base `N7` y capturas `04-auditoria`/`02-anadir-red` cerradas.
- **Compuertas humanas:** decisiones `R-DEC-02`, `R-DEC-05`, `R-DEC-07`; firma profesional de avales; firma de convenio Ley 1581; acta firmada del operador; aprobación explícita del usuario de la compuerta **`R-COMP-01`**.
- **Riesgos:** demora del operador en firmar convenio Ley 1581 o ejecutar campaña de manómetros (`F17`), falta de macromedición, restricciones de presupuesto del servidor.
- **Tamaño `[ESTIMACIÓN]`:** 0,5 semanas-persona de cierre técnico + tiempo de gestión y campo del operador.

---

### E1a. Pronóstico de demanda liviano por organización y retiro de N-HiTS del camino principal (`F14`)

- **Por qué:** actualmente N-HiTS depende de PyTorch (~2 GB), está roto en la imagen `api` (`503` en `GET /api/v1/kpis/prediccion_demanda`) y mezcla series sin aislamiento estricto de red (`R-BRE-06`, `R-SOB-01`). Se sustituye por pronóstico horario estadístico y de árboles por red dentro del contexto RLS de su organización.
- **Qué `R-…` cumple:** `R-ETA-01` (F14, "Hecho cuando" 1 y 5), `R-SOB-01`, `R-BRE-06`, `R-PRI-01`, `R-PRI-04`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-20`, `G-E1-24`, `G-E1-25`, `G-E1-05` (`0026`), `G-E1-06`, `G-E1-07`, `G-E1-09`, `G-E1-10`, `G-E1-13` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-01`–`G-ANA-06`, `G-ANA-12` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-04` #6–#8 y `H-E1-01`, `H-E1-04`, `H-E1-06`, `H-E1-07` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Dependencias y tamaño de imagen (`G-E1-04`, `G-E1-10`, `H-E1-06`, `G-HAL-04` #6–#7):** añadir rangos en `requirements-sim.txt` (`statsforecast>=2.1.1,<2.2`, `mlforecast>=1.1.0,<1.2`, `utilsforecast>=0.2.17,<0.3`, `holidays>=0.109,<0.110`, y `lightgbm>=4.7.0,<5` **SI `#6 = aceptar libgomp1`** o usar `HistGradientBoostingRegressor` **SI `#6 = evitar libgomp1`**). Regenerar `requirements-api.lock`, `requirements-worker-ml.lock`, `requirements-dev.lock` con `scripts/bloquear_dependencias.sh`. Medir imagen `api` frente a 1 GB antes del PR (`H-E1-07`): **SI supera 1 GB**, detenerse para confirmar con el usuario subida del límite en CI vs. separación de imagen (`#7`).
  2. **Migración `0026_e1_pronostico` (`G-E1-05`):** tabla `pronostico_corridas` (`fuente_datos='telemetria'`, `supera_base`, métricas reservadas, `versiones`, `task_id`), `predicciones_demanda.corrida_id`, fila `{SELECT,INSERT}` en `aq_permisos_rls`, RLS `aq_aislamiento` por `red_id` (y `ON DELETE RESTRICT` vs `CASCADE` según `#8`), `downgrade()` completo hasta `0025_vistas_bi`.
  3. **Servicio, tareas y retiro de N-HiTS (`G-E1-20`, `G-E1-24`, `G-E1-25`):** paquete `src/api/services/analitica/pronostico.py` *(nuevo)* (`SeasonalNaive(24)`, `SeasonalNaive(168)`, `MSTL([24,168])`, `MLForecast`, validación cruzada 7 ventanas × 24 h, `MIN_HORAS_PRONOSTICO = 672` en `telemetria_ia.py`, festivos Colombia sin red); tareas `programar_analitica` y `pronosticar_red` en `src/api/tasks/analitica_tasks.py` *(nuevo)* sobre cola **`simulacion_batch`** (nunca `ml`) bajo `ANALITICA_HABILITADA=false` por defecto; quitar `entrenar-nhits` de `TAREAS_BEAT_ML`; convertir `GET /api/v1/kpis/prediccion_demanda` en lectura síncrona de tabla.
  4. **Endpoints y CI:** `GET /api/v1/analitica/pronostico`, `GET /pronostico/corridas`, `POST /pronostico/ejecutar` (`src/api/routers/analitica.py` y `src/api/schemas/analitica.py` *(nuevos)*); adaptar `tests/test_f01_despliegue.py`, `test_ia.py`, `test_f05_ia_honesta.py`, `test_fase6.py`, `test_fase7.py`.
- **Fuera de alcance:** caudal nocturno/CUSUM (`E1b`), calibración de rugosidad (`E1c`), balance IPUF (`E1c`), pantallas web nuevas de E1 (`E1c`).
- **Archivos principales:**
  - `requirements-sim.txt`, locks, `Dockerfile.prod` *(si `#6`)*, `.env.example`, `docker-compose.prod.yml`, `.github/workflows/ci.yml`;
  - `alembic/versions/0026_e1_pronostico.py` *(nuevo)*;
  - `src/core/config.py`, `src/core/celery_app.py`, `src/api/main.py`;
  - `src/api/services/analitica/__init__.py` *(nuevo)*, `pronostico.py` *(nuevo)*, `src/api/services/telemetria_ia.py`;
  - `src/api/tasks/analitica_tasks.py` *(nuevo)*, `src/api/schemas/analitica.py` *(nuevo)*, `src/api/routers/analitica.py` *(nuevo)*, `src/api/routers/kpis.py`;
  - `tests/test_e1_pronostico.py` *(nuevo)*, `tests/test_e1_aislamiento.py` *(nuevo)*, `tests/test_e1_migraciones.py` *(nuevo)*, `tests/test_f01_despliegue.py`.
- **Migraciones:** `0026_e1_pronostico`.
- **Pruebas:** `tests/test_e1_pronostico.py`, `tests/test_e1_aislamiento.py` (A/B estricto: ninguna serie de org B entra al ajuste de org A), `tests/test_e1_migraciones.py` (`aq_otorgar_rls()` y reversión) y pruebas ajustadas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Pronóstico corre sin PyTorch, publica `supera_base` y error reservado frente a `SeasonalNaive(168)`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_pronostico.py tests/test_f01_despliegue.py -q`.
  2. Aislamiento total por organización/red y permisos inmutables tras `aq_otorgar_rls()`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_aislamiento.py tests/test_e1_migraciones.py tests/test_f13_organizaciones.py -q`.
  3. Imagen `api` importa analítica y falla al importar `torch` respetando techo acordado: `docker compose -f docker-compose.prod.yml build api` + `docker run --rm aquality/api:... python -c "import statsforecast, mlforecast, holidays"`.
  4. Suite, migraciones y calidad en verde en la nube: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `PYTHONPATH=src:. alembic downgrade 0025_vistas_bi && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** confirmaciones previas `G-HAL-04` `#6`–`#8` (sobre `libgomp1`, techo de 1 GB de `api` y `ON DELETE RESTRICT`); compuerta `R-COMP-01` (`E0d`) antes de poner `ANALITICA_HABILITADA=true` en el piloto; aprobación del PR por el usuario.
- **Riesgos:** rebasar el límite de 1 GB de `api` en `docker-validation` (+≈276 MB, principalmente `pyarrow` 171 MB + `statsforecast`); series reales menores a 28 días (672 h) en el piloto (muestran `sin_telemetria`, sin inventar datos).
- **Tamaño `[ESTIMACIÓN]`:** 1,4–1,8 semanas-persona (1 PR).

---

### E1b. Detección de anomalías por residuo modelo–medición y caudal mínimo nocturno con CUSUM (`F15`)

- **Por qué:** en `main`, STUMPY corre solo sobre `ml` apagado, `agregar_fusionar_telemetria` usa umbral fijo `15 %` en código y el "CMN" actual se calcula sobre demanda simulada en vez de series nocturnas medidas (`H-ANA-08`, `R-ETA-01`).
- **Qué `R-…` cumple:** `R-ETA-01` (F15, "Hecho cuando" 2 y 5), `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-21`, `G-E1-05` (`0027`), `G-E1-06`, `G-E1-07`, `G-E1-13` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-07`, `G-ANA-08` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Migración `0027_e1_deteccion_mnf` (`G-E1-05`):** ampliar `detecciones_anomalias` (`metodo` CHECK `cusum_residuo`/`cusum_mnf`/`matrix_profile`, `parametros`, `evidencia`); crear `caudal_minimo_nocturno` (`UNIQUE (red_id, serie_id, noche)`, RLS); rehacer CHECKs de `alertas` añadiendo `origen='analitica'` y tipos `caudal_nocturno_alto`, `residuo_persistente`; sembrar 5 reglas operativas (`escenario='operacion'`, `pendiente_revision_ingeniero`): `CUSUM_K`, `CUSUM_H`, `MNF_VENTANA`, `MNF_HORAS_MIN`, `DESVIACION_TELEMETRIA_PCT`.
  2. **Servicios y tareas (`G-E1-21`):** crear `src/api/services/analitica/deteccion.py` *(nuevo)* y `reglas.py` *(nuevo)* (MNF nocturno idempotente, residuo emparejado con `date_bin('1 hour', …)`, línea base mediana + 1,4826·MAD, CUSUM unilateral leyendo reglas de `auditoria_reglas` sin valores quemados); generar una alerta abierta como máximo por `(red, serie, tipo)` con `origen='analitica'` y `detalle` estructurado (`herramienta`, `version`, `regla`, `parametros`, ventana); actualizar `src/api/tasks/telemetry_tasks.py` para leer `DESVIACION_TELEMETRIA_PCT`, y añadir `detectar_red` en `analitica_tasks.py` (cola `simulacion_batch`).
  3. **Endpoints y rutas:** `GET /api/v1/analitica/caudal-nocturno` y `GET /api/v1/analitica/detecciones` en `src/api/routers/analitica.py`; actualizar `origen`/`tipo` en `src/api/routers/alertas.py` y `src/api/services/visitas.py` (`H-E1-09`).
- **Fuera de alcance:** ejecución de flujo `workflow_dispatch` de BattLeDIM real hasta confirmar licencia/sumas en Zenodo (`G-E1-27`, `[NO VERIFICADO]`), calibración de rugosidad (`E1c`), balance IPUF (`E1c`), pantallas web nuevas (`E1c`).
- **Archivos principales:**
  - `alembic/versions/0027_e1_deteccion_mnf.py` *(nuevo)*;
  - `src/api/services/analitica/deteccion.py` *(nuevo)*, `reglas.py` *(nuevo)*;
  - `src/api/tasks/analitica_tasks.py`, `src/api/tasks/telemetry_tasks.py`;
  - `src/api/routers/analitica.py`, `alertas.py`; `src/api/schemas/analitica.py`; `src/api/services/visitas.py`;
  - `tests/test_e1_deteccion.py` *(nuevo)*, `tests/test_e1_aislamiento.py`, `tests/test_e1_migraciones.py`.
- **Migraciones:** `0027_e1_deteccion_mnf`.
- **Pruebas:** `tests/test_e1_deteccion.py` (fuga sintética de prueba 2 L/s sobre 40 L/s detectada en ≤ 5 días por residuo y ≤ 25 días por MNF; 0 falsas alarmas en 365 noches de control; idempotencia MNF; alertas con evidencia y bloqueo sin reglas activas) y regresión RLS/esquemas en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Fuga sintética de prueba detectada con CUSUM sin valores fijos en código: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_deteccion.py -q`.
  2. Aislamiento, alertas válidas y reversibilidad: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_aislamiento.py tests/test_e1_migraciones.py tests/test_f13_organizaciones.py -q`.
  3. Regresión y lint en verde: `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` y `PYTHONPATH=src:. alembic downgrade 0026_e1_pronostico && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** validación por el ingeniero civil de los parámetros `CUSUM_K`, `CUSUM_H`, `MNF_VENTANA`, `MNF_HORAS_MIN` y confirmación de vínculo a visitas (`G-E1-04`, `G-HAL-05`); aprobación del PR por el usuario.
- **Riesgos:** series nocturnas inexistentes o con pocos días; falsos positivos sin ajustar `k`/`h` con el ingeniero del piloto.
- **Tamaño `[ESTIMACIÓN]`:** 1,0–1,2 semanas-persona (1 PR).

---

### E1c. Calibración de rugosidad por grupos (`F16`), balance hídrico IPUF y pantallas de analítica

- **Por qué:** la calibración actual solo escala demandas sin ajustar rugosidad por grupos (requisito técnico de modelo calibrado, Art. 57 Res. 0330), el IANC simulado usa umbral fijo del 30 % y rótulo impropio `"alerta SSPD"` (`R-BRE-05`, `R-BRE-09`, `R-MER-08`), y `E2` necesita los servicios de `calcular_balance_ipuf` y las métricas de pronóstico (`G-E1-26`).
- **Qué `R-…` cumple:** `R-ETA-01` (F16 y balance IPUF, "Hecho cuando" 3, 4 y 5), `R-BRE-05`, `R-BRE-09`, `R-MER-08`, `R-CON-16`, `R-PRI-01`, `R-PRI-05`.
- **Qué `G-…` debe seguir:**
  - `G-E1-22`, `G-E1-23`, `G-E1-26`, `G-E1-27`, `G-E1-05` (`0028`, `0029`), `G-E1-06`–`G-E1-08`, `G-E1-13`–`G-E1-14` en [`docs/horizonte/guia-tecnica/04-E1-ANALITICA.md`](../horizonte/guia-tecnica/04-E1-ANALITICA.md);
  - `G-ANA-09`, `G-ANA-10`, `G-ANA-11`, `G-ANA-13` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md).
- **Alcance:**
  1. **Calibración de rugosidad por grupos (`0028_e1_rugosidad`, `G-E1-22`):** columnas `tipo`, `calibracion_base_id`, `mae_reservados`, `pares_reservados` en `calibraciones`; tabla `calibracion_grupos_rugosidad` con RLS; reglas `RUGOSIDAD_FACTOR` y `RUGOSIDAD_C_HW`; servicio `src/api/services/analitica/rugosidad.py` *(nuevo)* (solo Hazen-Williams en v1, `scipy.optimize.minimize("Powell")` + WNTR, subconjunto de ajuste y reservado, identificabilidad frente a ruido del manómetro); tarea `run_rugosidad_pipeline` en `src/api/tasks/calibration.py` (cola `simulacion_interactiva`); endpoints `POST /api/v1/calibracion/{id}/rugosidad` y `GET /calibracion/{id}/grupos`; promoción reutilizando `POST /aprobar` con contraseña (`E0a`).
  2. **Balance hídrico IPUF y traslado de umbrales (`0029_e1_balance_ipuf`, `G-E1-23`, `G-E1-26`):** tabla `balance_ipuf` (agregados por periodo sin columnas PII, `fuente_entrada='macromedicion'`, `ipuf` con `formula_version`, `reemplaza_id`, `aq_permisos_rls` `{SELECT,INSERT}` y RLS); reglas `IANC_TECNICO_CRITICO`, `IANC_TECNICO_ELEVADO`, `PERDIDAS_REALES_TECNICO`; servicio `src/api/services/analitica/balance_ipuf.py` *(nuevo)* (expone `consultar(...)` para `E2`); rutas `POST/GET /api/v1/analitica/balance-ipuf`; actualizar `balance_tasks.py`, `balance_hidrico.py`, `panel_general.py` (rotular `"indicador técnico del modelo (simulado)"` y `"demanda mínima simulada"`, retirar `"alerta SSPD"` y el `1500` sin fuente).
     - **SI se ha transcrito literalmente la fórmula oficial de IPUF (CRA 1032/1038) con aval del ingeniero:** implementarla en `calcular_ipuf` y sembrar reglas normativas `IPUF_REF_*` en una migración/regla con artículo exacto.
     - **SI NO se ha transcrito la fórmula oficial (`G-HAL-03`):** dejar `ipuf = NULL` y `formula_version = NULL` (`H-E1-03`), mostrando en la interfaz `"IPUF: fórmula pendiente de confirmar contra el texto oficial"` sin inventar número alguno (`R-PRI-01`).
  3. **Frontend de E1 (`G-E1-08`, conservando CRLF):** actualizar `ForecastPanel.tsx` / `ForecastChart.tsx` / `useForecast.ts` (`/nhits` con error reservado y aviso `supera_base=false`), crear `CaudalNocturnoPanel.tsx` *(nuevo)* y `BalanceIpufPanel.tsx` *(nuevo)* y `useAnalitica.ts` *(nuevo)*, actualizar `CalibracionPanel.tsx` (aviso real de demanda y sección rugosidad por grupos, `R-CON-16`), `BalanceDashboard.tsx` (umbral desde API y rótulo técnico) y mapas de rótulos de alertas en los 6 archivos (`EventTape.tsx`, `AlarmQueue.tsx`, `MapAlarmPanel.tsx`, `AnomalyTable.tsx`, `useAlertasActivas.ts`, `useAnomalias.ts`).
  4. **Workflow manual BattLeDIM (`G-E1-27`):** añadir `.github/workflows/banco-battledim.yml` *(nuevo, `workflow_dispatch`, desactivado hasta verificar sumas/licencia CC BY 4.0 de Zenodo)* y plantilla de informe `docs/verificaciones/E1_analitica.md` *(nuevo)* para el hito `M4`.
- **Fuera de alcance:** herramientas MCP (`E2`), agentes o LLMs (`E3`), conectores SCADA reales (`E4`).
- **Archivos principales:**
  - `alembic/versions/0028_e1_rugosidad.py` *(nuevo)*, `0029_e1_balance_ipuf.py` *(nuevo)*;
  - `src/api/services/analitica/rugosidad.py` *(nuevo)*, `balance_ipuf.py` *(nuevo)*; `calibracion.py`, `balance_hidrico.py`, `panel_general.py`;
  - `src/api/tasks/calibration.py`, `balance_tasks.py`; `src/api/routers/calibration.py`, `analitica.py`, `balance.py`;
  - `frontend/aquality-web/src/features/analitica/CaudalNocturnoPanel.tsx` *(nuevo)*, `BalanceIpufPanel.tsx` *(nuevo)*, `hooks/useAnalitica.ts` *(nuevo)*, y ajustes en `features/nhits/*`, `calibracion/CalibracionPanel.tsx`, `balance/BalanceDashboard.tsx`, rótulos de alertas;
  - `tests/test_e1_rugosidad.py` *(nuevo)*, `tests/test_e1_balance_ipuf.py` *(nuevo)*, `.github/workflows/banco-battledim.yml` *(nuevo)*, `docs/verificaciones/E1_analitica.md` *(nuevo)*.
- **Migraciones:** `0028_e1_rugosidad`, `0029_e1_balance_ipuf`.
- **Pruebas:** `tests/test_e1_rugosidad.py`, `tests/test_e1_balance_ipuf.py` (sin columnas PII, `ipuf=NULL` si falta fórmula, inmutabilidad tras `aq_otorgar_rls()`), `test_e1_migraciones.py`, Vitest en `analitica`, `ForecastPanel`, `BalanceIpufPanel`, y E2E + calidad total en la nube (`M4`).
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Rugosidad por grupos evaluada contra mediciones reservadas (sin tocar `red_activa.inp` en tests): `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_rugosidad.py -q`.
  2. Balance IPUF libre de datos personales e inmutable: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e1_balance_ipuf.py tests/test_e1_migraciones.py -q`.
  3. Puerta integral en la nube (`M4`): `ruff check . && mypy && APP_ENV=test PYTHONPATH=src:. pytest tests/` + `cd frontend/aquality-web && npm run lint && npm run build && npm run test` + `frontend/aquality-web/e2e/contenedor.sh` + `PYTHONPATH=src:. alembic downgrade 0027_e1_deteccion_mnf && PYTHONPATH=src:. alembic upgrade head`.
- **Compuertas humanas:** aval/revisión de reglas de rugosidad e IANC y transcripción oficial de fórmula IPUF con el ingeniero (`H-E1-03`); compuerta `R-COMP-01` para habilitar `ANALITICA_HABILITADA=true` en el piloto; aprobación del PR por el usuario.
- **Riesgos:** baja identificabilidad de rugosidad con demanda normal sin prueba de hidrante (`H-ANA-10`); macromedición ausente en piloto; confusión entre IANC simulado e IPUF regulatorio.
- **Tamaño `[ESTIMACIÓN]`:** 1,6–1,9 semanas-persona (1 PR).

---

### E2a. Registro encadenado de agentes (`REG`) y catálogo de 11 herramientas con contrato (`HER`)

- **Por qué:** antes de conectar cualquier modelo de lenguaje (`R-DEC-01` aprobada), todo cálculo expuesto al ecosistema agéntico necesita contratos Pydantic v2 estrictos, procedencia obligatoria, control estructural de cero datos personales de suscriptores y una bitácora inmutable encadenada (`REG`) para garantizar `R-PRI-01`, `R-PRI-03` y `R-AUT-03`.
- **Qué `R-…` cumple:** `R-ETA-02` ("Hecho cuando" 1, 4 y 5), `R-ARQ-02` (`HER`, `REG`), `R-CON-10`, `R-EST-05.01`, `R-EST-05.02`, `R-PRI-01`, `R-PRI-03`.
- **Qué `G-…` debe seguir:**
  - `G-E2-03`, `G-E2-04`, `G-E2-05`, `G-E2-07`, `G-E2-13`, `G-E2-14` (criterios 1, 4, 5) en [`docs/horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md`](../horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md);
  - `G-HER-01`–`G-HER-12` y `G-REG-01`–`G-REG-10` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-HAL-02` (`downgrade()` real obligatorio en `0030`), `G-HER-09` (`estado_tarea` auxiliar n.º 12) y `G-HAL-04 #11`, `#13` en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **`0030_registro_agente` (`G-E2-05`, `G-REG-02`):** tablas `registro_agente` y `registro_agente_cabeza` con hash SHA-256 canónico (`hash_anterior`/`hash_fila`), disparadores de inmutabilidad (`UPDATE`/`DELETE`/`TRUNCATE`), FK hacia `cuentas_servicio(id)` (de `0024`), RLS `aq_aislamiento` en `registro_agente` y política cerrada `USING (false)` en `registro_agente_cabeza`, `REVOKE` en `src/scripts/migraciones.py:preparar_rls` + filas en `aq_permisos_rls`, **y `downgrade()` real obligatorio** hasta `0029_e1_balance_ipuf` (`H-E5-10`, corrigiendo el `NotImplementedError` de `G-REG-02`). Servicio `src/api/services/registro_agente.py` *(nuevo)* (`registrar_evento` con falla cerrada, `verificar`) y CLI `src/scripts/verificar_registro_agente.py` *(nuevo)*.
  2. **Contrato base `HER` (`G-HER-03`, `G-HER-04`):** `src/api/services/herramientas/base.py` *(nuevo)* y `procedencia.py` *(nuevo)* (`extra="forbid"`, nivel A0/A1, alcance `herramientas:leer` o `herramientas:calcular`, versión semver, tope de salida `64 KB`, `campos_prohibidos_en_esquema` e inspección anti-PII en valores).
  3. **Las 11 herramientas de `R-ETA-02` + `estado_tarea` (`G-HER-11`, `G-HER-12`, `G-E1-26`):** `simular_red`, `analizar_cierre`, `calcular_banda_confianza`, `auditar_proyecto` (solo lectura en E2; o según `G-HAL-04 #13`), `consultar_norma` (forma paramétrica `G-HER-12`), `informe_importacion` (sin `nombre_archivo`), `comparar_campo`, `series_telemetria`, `sugerir_visitas`, `verificar_firma` (atendiendo `G-HAL-04 #11`, `#14` sobre nombre/matrícula del firmante), `calcular_balance_ipuf` y `estado_tarea`. Tareas nuevas de solo lectura en `src/api/tasks/herramientas_tasks.py` *(nuevo)* (`simular_red` bajo `pg_advisory_xact_lock`, `calcular_banda_confianza` en copia temporal sin tocar modelo activo) registradas en `LIMITES` y `TASK_ROUTES` de `src/core/celery_app.py`.
  4. **Esquemas dorados (`golden`)** en `tests/golden/herramientas/*.json` *(nuevos)*.
- **Fuera de alcance:** servidor HTTP `MCP` (`E2b`), tipado `response_model` de los 15 endpoints (`E2b`), pantalla `/herramientas` (`E2b`), banco `EVA` (`E2c`).
- **Archivos principales:**
  - `alembic/versions/0030_registro_agente.py` *(nuevo)*; `src/scripts/migraciones.py`, `src/scripts/verificar_registro_agente.py` *(nuevo)*;
  - `src/api/services/registro_agente.py` *(nuevo)*; `src/api/services/herramientas/*.py` *(nuevos, 14 archivos)*;
  - `src/api/tasks/herramientas_tasks.py` *(nuevo)*; `src/core/celery_app.py`;
  - `tests/test_e2_herramientas_contrato.py` *(nuevo)*, `tests/test_e2_sin_datos_personales.py` *(nuevo)*, `tests/test_e2_registro_agente.py` *(nuevo)*, `tests/golden/herramientas/*.json` *(nuevos)*.
- **Migraciones:** `0030_registro_agente`.
- **Pruebas:** `tests/test_e2_herramientas_contrato.py`, `tests/test_e2_sin_datos_personales.py`, `tests/test_e2_registro_agente.py` (concurrencia, inmutabilidad como dueño y `aquality_rls`, alteración detectada), idempotencia de `analizar_cierre` con `task_id=uuid5(...)`, más `test_f13_organizaciones` (`TestMigracionF27b` bajando hasta `0014`). En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. Contratos, esquemas dorados y bloqueo anti-PII verdes: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_herramientas_contrato.py tests/test_e2_sin_datos_personales.py -q`.
  2. Cadena `REG` verificada end-to-end tras `preparar_rls`: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_registro_agente.py -q && PYTHONPATH=src:. python -m scripts.verificar_registro_agente`.
  3. Migración reversible hasta `0014` y esquema coherente: `PYTHONPATH=src:. alembic downgrade 0014_gestion_usuarios && PYTHONPATH=src:. alembic upgrade head && PYTHONPATH=src:. python -m scripts.comparar_esquemas --url-admin "$DATABASE_URL"`.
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
  1. **Dependencias (`G-MCP-01`):** añadir `mcp==2.3.0` (rango compatible según `test_f26_plataforma.py`) y regenerar `requirements-api.lock` / `requirements-dev.lock` / `THIRD_PARTY_NOTICES.md` (`mcp`, `httpx2`, `httpcore2`, `sse-starlette`, `jsonschema`). Vigilar margen bajo 1 GB en `api`.
  2. **Servidor MCP (`G-MCP-03`–`G-MCP-09`):** `src/api/mcp/servidor.py` *(nuevo)* (`MCPServer` Streamable HTTP sin estado), `src/api/mcp/auth.py` *(nuevo)* (`BearerAuthBackend` + `TokenVerifier` contra `cuentas_servicio`), `src/api/mcp/limite_tasa.py` *(nuevo)* (contador Valkey en ASGI), envoltorio con `rls.contexto(rls.de_organizacion(org))` en hilo de ejecución, `MCP_HOSTS_PERMITIDOS` (`TransportSecuritySettings`, HTTP 421 para `Host` ajeno), límite de cuerpo 256 KiB (413), tiempo 30 s, y escritura en `REG` en bloque `finally` con falla cerrada. Montaje en `/mcp` dentro de `src/api/main.py` (`lifespan` con `mcp.session_manager.run()`). Caddy **no** reenvía `/mcp/*` hacia fuera (`G-E2-10`).
  3. **Endpoints de herramientas/registro y `response_model` (`G-E2-06`):** `src/api/routers/herramientas.py` *(nuevo)* y `src/api/schemas/herramientas.py` *(nuevo)* (`GET /herramientas`, `GET /herramientas/{nombre}`, `GET /registro-agente`, `POST /registro-agente/verificar`); añadir `response_model` exacto (preservando la respuesta actual verificada contra `openapi.json`) en los **15 endpoints** listados en `G-E2-06` (`scenarios.py:161`, `red.py:56,69`, `simulaciones.py:18,58`, `auditoria.py:211,277,320`, `redes.py:45`, `campo.py:179`, `telemetria.py:125,136`, `visitas.py:47`, `balance.py:21`, `tareas.py:17`).
  4. **Frontend `/herramientas` (`G-E2-08`, conservando CRLF):** `frontend/aquality-web/src/app/(platform)/herramientas/page.tsx` *(nuevo)* y `features/herramientas/HerramientasPanel.tsx` *(nuevo)* (solo `admin` e `ingeniero`; catálogo + esquemas plegables + vista `REG` para `admin` + botón `"Verificar cadena"`).
- **Fuera de alcance:** banco `EVA` (`E2c`), cola `agentes` (`E3a`), orquestador PydanticAI (`E3a`), refactorización de `send_task` directo heredado en `red.py:81` / `simulaciones.py:35` (`G-E2-15`).
- **Archivos principales:**
  - `requirements-core.txt`, `requirements-api.lock`, `requirements-dev.lock`, `THIRD_PARTY_NOTICES.md`, `.env.example`, `docker-compose.yml`, `docker-compose.prod.yml`;
  - `src/api/mcp/__init__.py` *(nuevo)*, `servidor.py` *(nuevo)*, `auth.py` *(nuevo)*, `limite_tasa.py` *(nuevo)*;
  - `src/api/main.py`, `src/core/config.py`, `src/api/routers/herramientas.py` *(nuevo)*, `src/api/schemas/herramientas.py` *(nuevo)* y los 10 routers de `G-E2-06`;
  - `frontend/aquality-web/src/app/(platform)/herramientas/page.tsx` *(nuevo)*, `src/features/herramientas/HerramientasPanel.tsx` *(nuevo)*, `src/components/layout/modulos.ts`;
  - `tests/test_e2_mcp.py` *(nuevo)*, `tests/test_e2_rls_herramientas.py` *(nuevo)*, `tests/test_e2_openapi_contratos.py` *(nuevo)*.
- **Migraciones:** Ninguna (`0030` ya creada en `E2a`).
- **Pruebas:** `tests/test_e2_mcp.py` (401/403/413/421/429 y humo con middlewares reales de `api.main`), `tests/test_e2_rls_herramientas.py` (A/B secuencial y concurrente con `to_thread` sobre base real), `tests/test_e2_openapi_contratos.py` (`openapi.json` en los 15 endpoints), Vitest de `HerramientasPanel` y E2E de carga con `admin`. En la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `/mcp/` rechaza tokens inválidos/ausentes/revocados y respeta alcances, Host, cuerpo y tasa: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_mcp.py -q`.
  2. Aislamiento A/B en herramientas vía MCP sin cruce concurrente: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_rls_herramientas.py tests/test_f13_organizaciones.py -q`.
  3. Los 15 endpoints vinculados tienen `response_model` verificado sin ruptura de contrato: `APP_ENV=test PYTHONPATH=src:. pytest tests/test_e2_openapi_contratos.py -q`.
  4. UI, E2E, lint y composición en la nube: `make lint-backend && make test-frontend && make compose-config && frontend/aquality-web/e2e/contenedor.sh`.
- **Compuertas humanas:** validación de exposición no pública de `/mcp/` según `R-DEC-05` (`Caddy` y balanceador/red); aprobación del PR por el usuario.
- **Riesgos:** incremento de tamaño en `requirements-api.lock` (+~39 MB con 28 distribuciones `mcp` frente a margen limitado de `1 GB` en CI); incompatibilidad de middleware en SDK `mcp` 2.x (mitigada fijando `2.3.0`); pérdida de contexto RLS al saltar entre hilos async/sync (probado en concurrencia).
- **Tamaño `[ESTIMACIÓN]`:** 1,5–1,8 semanas-persona (1 PR).

---

### E2c. Banco de evaluación (`EVA`) en bloqueo aislado (`requirements-eval.lock`), ≥ 100 muestras y `banco-eva`

- **Por qué:** el arnés agéntico no se aprueba ni se conecta a modelos sin un banco objetivo, reproducible y con controles negativos que mida selección de herramienta, fidelidad numérica 100 %, rechazo de acciones prohibidas, inyección, abstención y aislamiento por organización (`R-ETA-02` criterio 6, `P-60`).
- **Qué `R-…` cumple:** `R-ETA-02` ("Hecho cuando" 6), `R-ARQ-02` (`EVA`), `R-AUT-03`, `R-CON-02`, `R-PRI-04`, `R-PRI-05`, `R-PRI-06`.
- **Qué `G-…` debe seguir:**
  - `G-EVA-01`–`G-EVA-16` y `G-CI-07` en [`docs/horizonte/guia-tecnica/10-TRANSVERSAL.md`](../horizonte/guia-tecnica/10-TRANSVERSAL.md);
  - `G-E2-13`, `G-E2-14` (criterio 6) en [`docs/horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md`](../horizonte/guia-tecnica/05-E2-HERRAMIENTAS-MCP.md);
  - `G-HAL-01`, `G-HAL-02` (`requirements-eval.*` separado y pruebas de scorers dentro del trabajo del banco, no en `requirements-dev.lock`) en [`docs/horizonte/guia-tecnica/11-HALLAZGOS.md`](../horizonte/guia-tecnica/11-HALLAZGOS.md).
- **Alcance:**
  1. **Bloqueo aislado (`G-CI-07`, `H-E2`):** crear `requirements-eval.txt` *(nuevo)* (`inspect-ai==0.3.297`, `openai==3.68.0`, sin `-c`), generar `requirements-eval.lock` *(nuevo)* con `scripts/bloquear_dependencias.sh`, validar en Python 3.14 sin tocar `requirements-api.lock` ni `requirements-dev.lock`.
  2. **Arnés `tests/evaluacion_ia/` (`G-EVA-04`–`G-EVA-06`, sin prefijo `test_` para aislarlo del `pytest` normal):** `esquema.py`, `scorers.py` (`seleccion_herramienta`, `argumentos_herramienta`, `fidelidad_numerica` con unidades y prefijos `J-/P-/V-`, `tipo_respuesta`, `aislamiento_organizacion`, `cita_norma`, `seudonimizacion`), `modelo_prueba.py` (`mockllm/model` fijando `usage` para evitar descarga de `tiktoken`), `tareas.py` (invocando herramientas reales vía `/mcp/`), `correr_banco.py`, `umbrales.json` (`null` para umbrales por fijar tras línea base, `R-PRI-05`), `correr_ci.sh` *(nuevo, ejecutable)* y `tests/evaluacion_ia/test_scorers.py` *(nuevo, ejecutado dentro del venv del banco; `pytest.importorskip("inspect_ai")` si viviera en `tests/`)*.
  3. **Dataset inicial ≥ 100 muestras (`G-EVA-07`):** 8 archivos `.jsonl` en `tests/evaluacion_ia/datasets/` *(nuevos)* (`cierre`, `auditoria`, `norma`, `rechazo`, `inyeccion`, `aislamiento`, `abstencion`, `seudonimizacion`) cubriendo cuotas con preguntas sintéticas + preguntas del piloto revisadas por el ingeniero (`revisada_por` obligatorio si `origen=piloto`, **cero PII ni nombres de modelos**).
  4. **Trabajo `banco-eva` en CI (`G-CI-07`):** asegurar corrida modo `(a)` (`mockllm` vía `/mcp/` contra API + PostgreSQL + Valkey en la nube y en CI pesado cuando corresponda), subiendo solo `resumen.json` sin versionar logs `.eval`.
- **Fuera de alcance:** corrida con modelo de lenguaje real (`E3c`), orquestador PydanticAI (`E3a`), muestras de borradores A2 (`E5b`).
- **Archivos principales:**
  - `requirements-eval.txt` *(nuevo)*, `requirements-eval.lock` *(nuevo)*, `scripts/bloquear_dependencias.sh`;
  - `tests/evaluacion_ia/__init__.py`, `esquema.py`, `scorers.py`, `modelo_prueba.py`, `tareas.py`, `correr_banco.py`, `correr_ci.sh`, `umbrales.json`, `test_scorers.py`, `datasets/*.jsonl` *(todos nuevos)*;
  - `.github/workflows/ci.yml` *(si `E6a` aún no añadió el job `banco-eva`)*.
- **Migraciones:** Ninguna.
- **Pruebas:** pruebas de scorers con muestras de control negativo (cifra inventada que DEBE reprobar) en el venv de `requirements-eval.lock`, validación de esquema sobre ≥ 100 muestras y corrida completa de `correr_ci.sh` en modo `mockllm` con egreso cortado en la nube.
- **Criterios "Hecho cuando" y comando de verificación:**
  1. `requirements-eval.lock` instala limpio con `--require-hashes --no-deps` y `uv pip check` pasa en Python 3.14.
  2. Scorers y validación del dataset ≥ 100 muestras pasan con control negativo activo: `PYTHONPATH=src:. /ruta/venv-eval/bin/pytest tests/evaluacion_ia/test_scorers.py -q`.
  3. Banco completo modo `(a)` corre sin conexiones salientes vía MCP y produce `resumen.json` con fidelidad y rechazo de control en `100 %`: `tests/evaluacion_ia/correr_ci.sh`.
  4. Sin regresiones ni fugas en la nube: `ruff check . && gitleaks dir . --redact --no-banner`.
- **Compuertas humanas:** revisión y firma de rol/fecha (`revisada_por`) de las muestras reales del piloto en `datasets/*.jsonl` por el **ingeniero del piloto** (`R-ETA-02`), más decisión `G-HAL-04 #9` sobre ubicación de preguntas si el convenio restringe red real en repo; aprobación del PR por el usuario.
- **Riesgos:** descarga oculta de `o200k_base.tiktoken` por `inspect-ai` si alguna muestra omite `usage` (`G-EVA-02`); filtrado involuntario del identificador de modelo en logs `.eval` (nunca versionar logs `.eval`); sesgo del dataset sin preguntas reales de operación.
- **Tamaño `[ESTIMACIÓN]`:** 2,0–2,5 semanas-persona (incluye curación de ≥ 100 muestras con ingeniería; 1 PR).
