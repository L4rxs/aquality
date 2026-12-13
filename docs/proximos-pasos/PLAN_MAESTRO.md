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
