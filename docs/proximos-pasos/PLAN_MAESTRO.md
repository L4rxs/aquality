# Aquality: plan maestro post-piloto

> **Para cualquier agente (Claude u otro) que abra un chat nuevo:** este archivo es la fuente de verdad de lo que sigue. Haz esto:
> 1. Lee la sección 1 (reglas) y la tabla de estado de la sección 2.
> 2. Toma **la primera fase en estado `pendiente` cuyas dependencias estén `hecha`**, salvo que el usuario pida otra.
> 3. Trabaja solo en esa fase, en su propia rama.
> 4. Al terminar, actualiza la tabla de estado y el registro de la sección 5 **en este mismo archivo**, y haz commit y push.
>
> Una fase está pensada para caber en un chat. Si no cabe, termínala parcialmente, déjala `en curso` y escribe en el registro qué falta exactamente.

**Origen:** auditoría técnica del 23-nov-2026, hecha después de la Semana 4 (rama `feat/semana4-alistamiento-piloto`, commit `570c8d8`). Calificación de partida por capa:

| Capa | Nota inicial |
|---|---|
| Backend / API | 70 % |
| Motor hidráulico / auditoría | 76 % |
| Base de datos / GIS | 60 % |
| IA / analítica | 30 % |
| Frontend / UX | 68 % |
| Infraestructura / DevOps | 38 % |

**Objetivo de calidad (decisión del usuario, 24-nov-2026):** la plataforma debe quedar como un **estándar de la industria y a la vanguardia**, diseñada para el **mercado colombiano**, y **todo** el código (incluido el heredado de antes de la auditoría) debe tener la misma calidad que el de las fases F1–F12. Ninguna fase se da por terminada si deja código nuevo por debajo de la sección 1.5.

**Meta:** que el código quede listo para instalarse en un servidor propio de un operador (F20) y en una nube con varias alcaldías (F21, fase final), **sin bifurcar el código**. La nota final no depende solo del código: hacen falta datos reales (telemetría, campaña de manómetros, calibración aprobada). Ver la fase F17.

---

## 1. Reglas que aplican a todas las fases

### 1.1 Arquitectura (no negociables)
- **SQLAlchemy Core síncrono con `text()` y parámetros en diccionario.** Nada de ORM declarativo ni de SQL con f-strings que lleven datos del usuario.
- **`require_role([...])` en todo endpoint** que no sea explícitamente público. Los públicos son solo estos: `/health`, `/auth/login`, `/auditoria/verificar/{huella}` y, desde F12, `POST /visitas/enlace` (exige en el cuerpo un token vigente de un plan de visita y solo devuelve ese plan; el token no abre ninguna otra ruta, lo comprueba el test transversal).
  - `/auth/refresh` y `/auth/logout` se autentican con la cookie de *refresh* (el acceso puede estar vencido) y responden 401 sin ella.
  - Los roles válidos son los de la tabla `roles`: `admin`, `gerencia`, `ingeniero` y `operador` (la cuadrilla usa `operador`). El test transversal `tests/test_f02_seguridad_acceso.py` falla si una ruta no exige sesión, no declara `require_role` o usa un rol que no existe.
- **Cero datos inventados.** Sin datos se muestra "Sin datos", nunca 0 ni un valor de ejemplo. Una estimación se rotula como estimación.
- **`DESIGN.md` estricto:**
  - el color solo aparece en estados anormales;
  - doble codificación con forma (■ alarma, ▲ advertencia);
  - objetivos táctiles de 44 px;
  - tokens de color, nunca valores sueltos.
- **`red_activa.inp` solo cambia por una aprobación humana registrada.** Hay un test de sesión en `tests/conftest.py` que lo vigila: no lo desactives.
- **Toda migración del esquema se hace con Alembic** (desde F9): una revisión nueva en `alembic/versions/` (`alembic revision -m "..."`, SQL a mano con `op.execute(text(...))`; no hay modelos ORM ni autogeneración), con su test. Nunca se crea un archivo en `sql/` ni se edita `sql/legacy/` (cadena anterior, congelada) ni `alembic/sql/0001_esquema_base.sql`. Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7). El `init` del compose aplica `upgrade head` en cada arranque.

### 1.2 Decisiones de producto ya tomadas
- **Se elimina el motor WASM (`epanet-js`) y no habrá modo offline en campo (sin PWA).** El modelo de trabajo es este:
  - la **oficina** (un operador o ingeniero) prepara la visita;
  - la cuadrilla sale sabiendo qué medir y dónde;
  - la lectura se registra en línea desde `/campo`, o la transcribe el operador de oficina.
  - Todo cálculo hidráulico vive en el backend (WNTR). Ver F4 y F16.
- **Nombres en español en el dominio:**
  - `municipios` → `redes` y `municipio_id` → `red_id`;
  - las tablas `audit_*` → `auditoria_*`;
  - nada de `network_id` ni de spanglish nuevo.
  - El renombre se hace **una sola vez**, en F13, después de Alembic (F9). **Antes de F13 no introduzcas nombres nuevos con `municipio`**. Si creas algo nuevo, usa `red`; si tocas algo existente, deja el nombre como está hasta F13.
- **Tres destinos de despliegue con las mismas imágenes y el mismo código** (decisión del usuario, 4-dic-2026):
  - **servidor propio de una empresa u operador**, al estilo de InfoWater: con o sin Internet (F20);
  - **nube como servicio (SaaS) en AWS**;
  - **nube como servicio (SaaS) en Azure**, al estilo de Qatium o Info360.

  **El proveedor de nube se decide al final**, cuando la plataforma esté lista (F21). Hasta entonces, todo debe quedar **preparado para los tres**:
  - contenedores sin estado y configuración por variables de entorno;
  - almacenamiento de objetos detrás de una interfaz (S3 y Azure Blob, F11);
  - versiones de PostgreSQL/PostGIS y de Redis que existan **gestionadas en AWS y en Azure** (F26);
  - ninguna pieza que dependa de un servicio exclusivo de un proveedor.
- **Redes de demostración (decisión del usuario, 28-nov-2026):** las redes de Cereté del repositorio (`cerete`, `red_cerete_profesional_v9`) fueron construidas por una IA con información pública y verificadas por el usuario en EPANET, pero **no son el modelo del operador**. Se presentan siempre como "red de demostración", en la interfaz, en los PDF y en el guion. El usuario está construyendo fuera del repositorio una red de demostración más realista (`cerete_demo_v10`), basada en la SSPD (evaluación de UNIAGUAS de 2017), el DANE (manzanas del MGN2018 y proyecciones), OSM y Copernicus GLO-30. Modela el **estado actual aproximado**: 5 sectores, tanques, bombeos, pérdidas de ~66 % y presiones de 8–10 m.c.a., tal como reportó la SSPD. Sus datos derivados de OSM (licencia ODbL) son solo para demostración interna y no se distribuyen como parte del producto.
- **De gemelo digital a plataforma de IA para la gestión de acueductos (dirección decidida por el usuario, 6-dic-2026):** Aquality no será solo un gemelo digital, sino una plataforma de ingeniería y operación de acueductos con un agente de IA nativo que trabaja bajo permisos, evidencia y aprobación humana. **El cómo se decide después de M2**, en F29 y F30. Las entradas son:
  - `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`, la propuesta del usuario del 8-dic-2026: agente integrado F28a–F28g, autonomía progresiva, producto casi final antes del piloto, auditoría del repositorio, web nueva y la investigación F29 de su sección 46;
  - la visión de agentes con Grok y servidor MCP publicada en el README del showcase para Grok for Builders, que es solo una propuesta.

  Lo que ya no se discute:
  - el motor hidráulico y el motor de reglas deciden; el agente consulta, explica, prepara y ejecuta solo lo autorizado;
  - firmar, aprobar un modelo, avalar reglas y actuar sobre equipos físicos siempre exigen a una persona, reautenticación y bitácora;
  - no se envían al modelo datos personales de los suscriptores;
  - el proveedor de modelos no está decidido (Grok, otros o modelos locales) y debe poder funcionar en servidor propio sin Internet;
  - ninguna cifra de evaluación se publica sin haberse medido.
- **Telecontrol** es hoy un registro de órdenes, no una actuación física. Mientras no exista F18, en la interfaz se dice "Orden registrada", nunca "ejecutado en campo".

### 1.3 Forma de trabajo
- **No tocar `main`.**
  - Cada fase va en su rama: `fase/FNN-nombre-corto`.
  - La rama sale de **la rama de la última fase `hecha`** (ver la columna "Rama" de la tabla). La primera sale de `feat/semana4-alistamiento-piloto`.
- **No crear PR** salvo que el usuario lo pida.
- **Integración a `main` (hito M1):** las ramas de fase están encadenadas y `main` no las tiene, así que el CI de GitHub (que corre en PR o en `main`) nunca se ha ejecutado sobre ellas. Al terminar F10a se propone al usuario abrir un PR de la última rama hacia `main`, en borrador, solo para que corra el CI. La fusión la decide siempre el usuario.
- **CI en cada fase (decisión del usuario, 1-dic-2026):** en cada fase se abre un PR en borrador nuevo solo para el CI y se cierra el anterior, sin fusionar. Nunca se fusiona ni se marca como listo para revisión: eso lo decide el usuario. **Vale hasta el hito M2.**
- **Integración anticipada en `main` (decisión del usuario, 5-dic-2026):** para postular el proyecto a un programa de constructores, el usuario pidió llevar a `main` lo último hecho. `main` avanzó por avance rápido (*fast-forward*) hasta la rama de F11 con el README de presentación (logo, banner, lo más destacado, resumen en inglés y estado del proyecto), con el CI en verde. Las capturas de pantalla se agregan después, tomadas en el PC del usuario. **Esto no cambia la forma de trabajo hasta M2:** las fases siguen encadenadas (F27b sale de la rama de F11) y `main` solo vuelve a moverse por PR que fusiona el usuario.
- **Hito M2 — el progreso pasa a `main` (decisión del usuario, 5-dic-2026):** cuando la plataforma esté en estado presentable y funcional, es decir, con **F11, F13, F24a y F24b `hecha`** y la verificación en el PC del usuario posterior a F24b sin defectos altos, el avance se integra en `main` y desde ahí **todo el progreso vive en `main` hasta terminar el plan**.
  - **Antes de M2:**
    - el repositorio ya se llama `aquality` (renombrado por el usuario el 5-dic-2026; GitHub redirige el nombre anterior `bluemetrics`);
    - el README de raíz final de F24b debe estar completo (ver F24, "README de raíz final"), con las capturas reales tomadas en el PC del usuario.
  - **Cómo se hace M2:**
    - el chat que cierre F24b (o uno dedicado) abre un PR **normal, no en borrador**, desde la rama de la última fase `hecha` hacia `main`, con un resumen de todo lo que entra (fases, migraciones, cambios de despliegue y cómo actualizar una instalación);
    - cierra sin fusionar el último PR en borrador del CI, indicando que lo reemplaza;
    - si `main` tiene commits que la rama no tiene, se fusiona `main` en la rama de fase y se resuelve ahí; **nunca** se hace `push --force` ni push directo a `main`;
    - el CI completo debe quedar en verde;
    - **la fusión la hace el usuario en GitHub**; ningún chat fusiona;
    - se propone al usuario proteger `main` (exigir PR y CI en verde, sin force-push) en **Settings → Branches**.
  - **Después de M2 (cambia la forma de trabajo):**
    - cada fase parte de `origin/main` actualizado, no de la rama de la fase anterior: `git fetch origin main && git checkout -B fase/FNN-nombre origin/main`;
    - al cerrar la fase se abre un PR **normal** hacia `main` (ya no en borrador solo para el CI), con el CI en verde, y el usuario lo fusiona;
    - la siguiente fase empieza solo cuando el PR de la anterior esté fusionado;
    - "no tocar `main`" pasa a significar "nunca push directo a `main`: solo por PR que fusiona el usuario";
    - las ramas de fase anteriores a M2 se conservan como historial y no se borran.
- **Commits:**
  - en español, del tipo `tipo(ámbito): resumen`;
  - sin identificadores de modelos de IA;
  - terminan con las líneas de atribución que indique el entorno.
- **Archivos del frontend con fin de línea CRLF:** al editarlos se conserva CRLF. Revisa con `file ruta` antes de editar.
- **Antes de cerrar una fase deben quedar en verde:**
  - `pytest tests/` completo;
  - `npm run lint`, `npm run build` y `npm run test` (Vitest) en `frontend/aquality-web`;
  - los E2E (`npx playwright test --trace off`, con `E2E_USER` y `E2E_PASSWORD` de una cuenta `ingeniero` local; nunca se escriben en el repositorio);
  - el hash de `epanet/modelos/*/red_activa.inp` igual antes y después.
- **Si una fase cambia el despliegue**, actualiza también la sección 0 de `docs/horizonte/ROADMAP_EVOLUCION.md`.
- **No borres trabajo de otros.** Si encuentras cambios sin commit que no son tuyos, pregunta.

### 1.5 Estándar de código (definición de "terminado")
Aplica a todo código nuevo o modificado. El código heredado se lleva a este estándar en F10a, y después cada vez que una fase lo toque (regla del *boy scout*).

**Backend (Python):**
- capas: `routers/` solo reciben, validan y responden; la lógica vive en `services/`, las tareas en `api/tasks/` y el acceso a datos con SQLAlchemy Core `text()`;
- tipos en todas las funciones públicas (`mypy` sin errores en los módulos nuevos o tocados);
- formato y lint con `ruff` (configuración en `pyproject.toml`), sin excepciones nuevas;
- nada de `print()` ni de `except:` / `except Exception: pass`: errores con `logging` estructurado y contexto;
- errores de la API con un formato único (RFC 9457, *problem details*) y mensajes en español;
- docstrings en español en módulos y funciones públicas;
- cada cambio con su test; la cobertura de los módulos tocados no baja.

**Frontend (TypeScript):**
- `strict` ya activo; sin `any` nuevo salvo justificado en un comentario;
- lógica de datos en hooks; componentes de presentación sin llamadas directas a la API;
- tests unitarios (Vitest + Testing Library) para hooks y componentes con lógica, además de los E2E;
- accesibilidad WCAG 2.1 AA verificada con axe en los E2E (ver F22);
- textos en español de Colombia y formatos `es-CO` (`src/lib/format.ts`).

**Repositorio:**
- en la raíz solo lo necesario para construir, probar y desplegar; nada de logs, reportes generados, volcados ni configuraciones de herramientas que no se usan;
- documentación vigente en `docs/` organizada por tema; lo histórico en `docs/archive/`;
- cada decisión de arquitectura importante deja un ADR corto en `docs/adr/`.

### 1.4 Entorno local de pruebas (cloud sin Docker)
- PostgreSQL 18 + PostGIS 3.6 en el puerto **5433** (desde F26; con Docker: `postgis/postgis:18-3.6`). Los clientes `pg_dump`/`pg_restore`/`psql` deben ser de la versión 18: si el sistema trae otra y `apt.postgresql.org` está bloqueado, sirven envoltorios que ejecuten los de la imagen (`docker run --rm -i --network host … postgis/postgis:18-3.6 pg_dump …`).
  - Su directorio de datos debe vivir **fuera** de `/tmp/claude-0` (por ejemplo `/var/lib/postgresql/bmdata`), porque el entorno reinicia los permisos de `/tmp/claude-0` y eso tumba el servidor.
- Valkey 9 o Redis 7.4 en el puerto 6379 (el CI prueba los dos).
- API: `uvicorn api.main:app --port 8000` con `PYTHONPATH=src:.`.
- Worker Celery con las colas `celery,general,simulacion_batch,simulacion_interactiva,simulacion,ml,auditoria`.
- Frontend: `npm run build && npx next start -p 3002`.
- Variables útiles: `DATABASE_URL`, `REDIS_URL`, `SECRET_KEY`, `INP_DIR`, `REPORTES_DIR`, `AUDIT_DIR`.
- `APP_ENV=test` para pytest, como en CI: sin ella las cookies salen `Secure` y los tests de F2 que usan cookies fallan por http.
- Desde F26 las versiones exactas están en los `.lock`; instalar un `requirements-*.txt` suelto puede traer otras versiones (por ejemplo pandas 3.x con `requirements-ml.txt`).
- E2E con un `@playwright/test` distinto del Chromium preinstalado: `PW_CHROMIUM_PATH=/opt/pw-browsers/chromium`.
- Python 3.14, como las imágenes (desde F26). Instalar con `pip install --require-hashes --no-deps -r requirements-dev.lock --extra-index-url https://download.pytorch.org/whl/cpu`; WNTR 1.5.0 se compila (hace falta gcc/g++).
- `requirements-dev.lock` necesita `download.pytorch.org` y `download-r2.pytorch.org` (PyTorch CPU); si están bloqueados, pedir que se permitan en la red del entorno.
- Si la base está vacía o desactualizada:
  - migra con Alembic: `PYTHONPATH=src:. python -m scripts.migraciones migrar` (lo mismo que el `init`: base vacía → `upgrade head`; base anterior a F9 → `stamp` + `upgrade head`) o, con `alembic.ini` en la raíz, `alembic upgrade head`; `python -m scripts.migraciones estado` dice en qué revisión está;
  - importa las redes (`epanet.importer.import_all()`);
  - simula (`epanet.simulator.simulate_all(24)`);
  - recalcula la confianza.

---

## 2. Estado de las fases

Estados posibles: `pendiente` · `en curso` · `hecha` · `descartada`.

| Fase | Tema | Depende de | Estado | Rama | Commit |
|---|---|---|---|---|---|
| F0.5 | Verificación en el PC del usuario (no es código) | F7 | hecha | —, verificación local sin commit | `817c5a2` (verificado) |
| F1 | Producción desplegable (imágenes, compose, configuración del frontend) | — | hecha | `fase/F01-produccion-desplegable` | `8e964e2` |
| F2 | Seguridad de acceso | F1 | hecha | `fase/F02-seguridad-acceso` | `4a56b53` |
| F3 | Celery robusto | F1 | hecha | `fase/F03-celery-robusto` | `a3b7982` |
| F4 | Cierres en el backend y eliminación de WASM/PWA | F3 | hecha | `fase/F04-cierres-backend` | `23930ac` (paso 0: `45f7c52`) |
| F5 | Honestidad de la IA y umbrales únicos | F3 | hecha | `fase/F05-ia-honesta` | `b320e4d` |
| F6 | Pantalla de calibración | F2 | hecha | `fase/F06-calibracion-ui` | `810fe30` (paso 0: `919a4b6`) |
| F7 | Respaldos y restauración | F1 | hecha | `fase/F07-respaldos-restauracion` | `65a200f` |
| F26 | Actualización de la plataforma a versiones recientes y estables (Python 3.14, PostgreSQL/PostGIS, Node 24, etc.) | F25 | hecha | `fase/F26-actualizacion-plataforma` | `274456b` (paso 0: `143c9d5`) |
| F27 | Reglas por tipo de fuente (normativa / criterio) y firma profesional del ingeniero | F26 | hecha | `fase/F27-reglas-y-firma` | `9465013` (cotejo `0b50e2a`, perfil `121eaab`, firma `1638cbe`, aval y PAdES `5df517f`; reglas y paso 0A: `2f5f929`) |
| F8 | Particionado y simulación incremental | F27 (adelantada a F27 a pedido del usuario) | hecha | `fase/F08-particionado` | `1f0fb0e` (docs: `38d298a`; pruebas: `4c29dde`) |
| F9 | Alembic (migraciones versionadas) | F1 | hecha | `fase/F09-alembic` | `8032381` (paso 0: `cae5836`) |
| F10a | Orden del repositorio y estándar de código | F9 | hecha | `fase/F10a-orden-estandar` | `411d120` (paso 0: `f6a64de`) |
| F10b | Capa de datos única (psycopg 3) | F10a | hecha | `fase/F10b-capa-datos` | `5aaa362` |
| F25 | Importación universal de modelos `.inp` (cualquier red de cualquier ciudad) | F10b | hecha | `fase/F25-importacion-universal` | `877a2cf` |
| F11 | Repositorio de modelos y almacenamiento de objetos | F25 | hecha | `fase/F11-repositorio-modelos` | `d09247b` (CI: `d6da84a`; almacén `bda1be6`, ModelStore `4613a11`, respaldo `50f9a48`, N2 `a79124b`, despliegue `81971ca`, descargas y medición `f944e65`, número por red `d5cfd61`) |
| F12 | Preparación de visitas de campo desde la oficina | F4 | hecha | `fase/F12-visitas-campo` | `0bdee50` |
| F27b | Correcciones de la verificación de F27 + F11 en el PC (auditoría de proyectos acoplados, gestión de usuarios y aval) | F11 | hecha | `fase/F27b-correcciones-verificacion` | `a199bcc` (CI: `fbf15b0`; acoplados `ae61f19`, usuarios y aval `805029f`, despliegue `b9b5da8` y `a199bcc`) |
| F13 | Renombre `municipio` → `red`, organizaciones y RLS | F9, F10b, F27b | hecha | `fase/F13-organizaciones-rls` | `3f4992d` (renombre `92b9907`, RLS `51ae9eb`, almacén `901d30e`, D-F11-4 `5f39850`, frontend `a803e43`, Martin, restauración y aislamiento `3f4992d`) |
| F14 | Pronóstico de demanda liviano | F5 | pendiente | | |
| F15 | Detección de fugas por residuo y caudal nocturno | F14 + telemetría real | pendiente | | |
| F16 | Calibración de rugosidad por grupos | F6, F11 | pendiente | | |
| F17 | Validación con datos reales (no es código) | F6, F12 | pendiente | | |
| F18 | Conector SCADA real (condicional) | F13 | pendiente | | |
| F19 | TimescaleDB (condicional) | F8 + telemetría real | pendiente | | |
| F20 | Paquete de instalación en servidores del operador | F9, F11, F13, F22, F23, F24 | pendiente | | |
| F21a | Despliegue en el proveedor de nube elegido al final (AWS o Azure) | F20 | pendiente | | |
| F21b | Despliegue validado en el segundo proveedor de nube | F21a | pendiente | | |
| F22 | Cumplimiento colombiano (datos personales, accesibilidad, regulación del sector) | F13 | pendiente | | |
| F23 | Calidad continua y vanguardia (observabilidad, seguridad de dependencias, carga, documentación) | F10a | pendiente | | |
| F24 | Lenguaje visual, animaciones y cartografía de la red (2 chats: F24a y F24b) | F13 | en curso (F24a hecha; F24b terminada y verificada en local, falta el CI en verde: ver la entrada de F24b) | `fase/F24b-modulos-animaciones` | F24b: `8d09a14` (prototipo `0d57535`, avisos y carga del mapa `0beb1cb`, lanzador `da65d81`, progreso `8f750c8`, sin giradores `f303037`, telemetría de prueba `401dad0`, Vitest `d750d1a`, firma y aval repetibles `70640eb`, `/watermain` con teselas `cd3e74d`, E2E `ced6bc3`, CI E2E `992053a`, marca `541ff51`, contenedor y video `ab2c691`, sesión `7f01b52`, Reportes `72954d9`). F24a: `def87bc` (datos `0da6fcb`, iconos y glifos `cea06ef`, `/mapa` `67fc7e8`, zona de cierre `a007968`, sectores `9f413d0`, encuadre `6cd2c88`, ajustes aprobados `0b951ae`, E2E `f565181`, capas existentes y Vitest `830216f`, pytest `f3b9057`, DESIGN.md y avisos `e793d0c`, accesibilidad `def87bc`) |
| F24c | Correcciones de la verificación en el PC previa a M2 (defectos D-M2-1 a D-M2-12, CI y escáner de secretos) | F24b, verificación en el PC previa a M2 | terminada; reverificada en el PC (M2b, `verificacion/pc-m2b`): sus defectos D-M2b-n se cierran en F24d. La PR #14 se cierra sin fusionar | `fase/F24c-correcciones-m2` | `92dd24c` (plan `e8d137f`, D-M2-1 `1d7dd0b`, D-M2-6 `191cb7a`, D-M2-5 `956d25d` y `9818b76`, D-M2-2 `c4767a4`, D-M2-7 `2c537b9`, D-M2-9 `061f299`, D-M2-3/4 `c5f181b`, D-M2-10 `79ee210`, D-M2-8 `facd03c`, D-M2-11 `4e7c9b9`, confirmaciones `a1c26e8`, CI y secretos `93dabfd`, D-M2-12 `282f814`, E2E `92dd24c`) |
| F24d | Pulido previo a M2 (defectos de la reverificación M2b) | F24c, reverificación en el PC M2b | terminada, verificada en local; CI en la PR en borrador; falta la verificación M2 en el PC (ver la entrada de F24d) | `fase/F24d-pulido-m2` | plan `5b8c77f`, D-M2b-3 `218db91`, D-M2b-1 `ca281a7`, D-M2b-4 `d2a319f`, D-M2b-2 `b6ff1c3`, D-M2b-5 `07301a4`, lanzador `c065318`, D-M2b-7 `8e540f5`, D-M2b-6 `622aea1`, README `56e5216` |
| F29 | Investigación integral de proyectos y tecnologías de código abierto (sección 46 de la propuesta del 8-dic; no es código) | M2 | pendiente | | |
| F30 | Análisis y decisión: de gemelo digital a plataforma de IA para la gestión de acueductos (industria, mercado, arquitectura; consolida la propuesta del 8-dic y F29 y replantea el plan; no es código) | M2, F29 | pendiente | | |
| F28 | Agente Aquality integrado (familia F28a–F28g tentativa de la propuesta del 8-dic; la define F30) | F13, F30 | pendiente | | |

**Orden sugerido:**

| Paso | Fases | Objetivo |
|---|---|---|
| 1 | F1 → F2 → F3 → F7 | Producción segura |
| 1.5 | F0.5 (en el PC del usuario, en paralelo con F4) | Verificar lo que la nube no permite probar |
| 2 | F4 → F5 → F6 → F12 | Exactitud y flujo de trabajo |
| 3 | F9 → F10a → (M1: PR en borrador para el CI ✅) → F10b ✅ → F25 ✅ → F26 ✅ → F27 ✅ → F8 ✅ (adelantada a F27 a pedido del usuario) → F11 ✅ → F27b ✅ → F13 ✅ | Base de datos, orden, importación universal, versiones y escala |
| 3.5 | F24a ✅ → F24b (falta el CI en verde) | Lenguaje visual, animaciones, cartografía y material comercial |
| 3.55 | **F24c** (correcciones de la verificación en el PC previa a M2, sale de `verificacion/pc-m2`) | Cerrar los defectos D-M2-n antes de repetir la verificación y de M2 |
| 3.57 | **F24d** (pulido previo a M2: defectos D-M2b-n de la reverificación en el PC, sale de `verificacion/pc-m2b`) | Cerrar los defectos de la reverificación M2b y dejar el README de raíz como portada antes de M2 |
| 3.6 | Verificación en el PC con capturas → **M2: integración en `main`** (PR normal que fusiona el usuario) | Estado presentable y funcional en `main`; desde aquí, cada fase entra a `main` por PR |
| 3.7 | **F29** (investigación de código abierto) → **F30** (análisis y decisión) → fases que defina F30 (hoy, como propuesta: F28a–F28g) | De gemelo digital a plataforma de IA para la gestión de acueductos |
| 4 | F14 → F16 → F15 | Analítica con datos reales |
| 4.5 | F23 → F22 | Calidad continua y cumplimiento colombiano |
| 5 | F20 → F21a → F21b | Servidor propio y, al final, nube (el proveedor se decide entonces) |

F18 y F19 solo si el negocio lo exige.

**F0.5 se ejecuta en el PC del usuario, no en la nube.** Ese chat no hace commit. Entrega un informe, y el siguiente chat de la nube registra el resultado en la sección 5 y corrige lo que haya fallado antes de su propia fase.

---

## 3. Fases

### F0.5. Verificación en el PC del usuario
**Por qué:** los chats en la nube no pueden descargar PyTorch ni el mapa base de CARTO, y usan imágenes con la CA de su proxy. Hay que ver el despliegue completo en una máquina real antes de las fases que reestructuran la base de datos (F9, F10, F13).

**Entorno:** Windows con WSL2 y Docker Desktop, con Docker y la distribución WSL movidos a un disco externo por el usuario. El proyecto se clona **dentro** de WSL, no en `/mnt/...`.

**Alcance (sin modificar código, sin commit):**
- `docker compose -f docker-compose.prod.yml up -d` con volúmenes nuevos y `scripts/humo_produccion.sh`;
- capturas con Playwright de:
  - `/mapa` con el mapa base real y la capa de confianza;
  - `/auditoria` con los dos ejemplos de `epanet/ejemplos/` y sus hallazgos ■/▲ en el mapa;
  - `/watermain` si F4 ya está hecha;
- perfil `ml`: la imagen `worker-ml` se construye con PyTorch y numpy ≥ 2.2.6, y el worker responde;
- respaldo con una clave `age` **desechable** y `scripts/prueba_restauracion.sh`; opcionalmente, MinIO real;
- informe en `~/aquality-verificacion/INFORME.md` (OK / FALLA / NO PROBADO por paso).

**Hecho cuando:** el informe existe y el siguiente chat de la nube registró sus resultados en la sección 5 y corrigió o planificó cada FALLA.

Cada fase indica: **Objetivo**, **Por qué** (hallazgo de la auditoría), **Alcance**, **Fuera de alcance** y **Hecho cuando**.

### F1. Producción desplegable
**Por qué:** `docker-compose.prod.yml` no levanta hoy una plataforma funcional.

**Alcance:**
- **`Dockerfile.prod:79`:** copia `/frontend-build/dist`, que no existe (Next 16 con `output: "standalone"` genera `.next/standalone`). Hay que quitar la etapa del frontend de la imagen de la API: el frontend ya tiene su propio `frontend/blue360platform/Dockerfile` (hoy `frontend/aquality-web/Dockerfile`).
- **Dependencias separadas:** `requirements-core.txt` (API), `requirements-sim.txt` (WNTR, networkx, pyproj, reportlab), `requirements-ml.txt` (IA) y `requirements-dev.txt` (pytest, httpx). `requirements.txt` queda como agregador para desarrollo.
- **Imágenes:**
  - `api`: sin PyTorch;
  - `worker-sim`: para auditoría, simulación y reportes;
  - `worker-ml`: opcional.
- **Compose de producción:**
  - agregar **Martin**, con la versión fijada (nada de `latest`);
  - el worker ML va con un *profile* `ml`; si no se activa, el *beat* **no** programa tareas de la cola `ml`, para que no se acumulen en Redis;
  - quitar `ghcr.io/tu-org/...` y usar un `IMAGE_REGISTRY` configurable;
  - publicar `frontend-hub` en `127.0.0.1`, detrás de Caddy, como los demás.
- **Conflicto de puertos:** el frontend busca Martin en `localhost:3001`, que en producción es el puerto de uptime-kuma.
- **Configuración del frontend en ejecución:** `NEXT_PUBLIC_*` se fija al compilar. Se reemplaza por un `/config.json` (o un *route handler*) con `apiUrl` y `martinUrl`, de modo que una sola imagen sirva a cualquier cliente.
- **Caddyfile de producción:** rutas `/api` → API, `/tiles` → Martin y `/` → frontend, todo bajo el mismo dominio. Así desaparecen los problemas de CORS.
- **CI:** construir las imágenes de verdad (no solo `--check`) y levantar el compose de producción con un humo (`/health`, login, una tesela de Martin).

**Fuera de alcance:** Kubernetes.

**Hecho cuando:** `docker compose -f docker-compose.prod.yml up -d` en una máquina limpia deja:
- el mapa con teselas;
- el login funcionando;
- una auditoría de `epanet/ejemplos/proyecto_nuevo_epsg9377.inp` en estado APROBADO;
- un reporte generado.

Y la imagen de la API pesa menos de 1 GB.

### F2. Seguridad de acceso
**Por qué:** hay endpoints sin autenticación, el login no tiene límite de intentos y el JWT dura 24 h sin revocación.

**Alcance:**
- **`src/api/routers/nodos.py`:** sus 3 endpoints no tienen autenticación. Confirmar con búsquedas en el frontend, los tests y los scripts que nadie los usa y eliminarlos; si alguno se usa, protegerlo con `require_role`.
- **Rol inexistente:** hay `require_role` que usan `cuadrilla`, que no existe en la tabla `roles` (el real es `operador`); al menos en `red.py`. Corregirlos todos. El test transversal comprueba además que todo rol usado en `require_role` existe en `roles`.
- **Límite de intentos de login** en Redis (no en memoria): contar por IP y por usuario por separado, bloquear a los 10 intentos fallidos, responder 429 con `Retry-After` y mostrar en la pantalla de login un mensaje claro para el 429. Hoy el `RateLimiter` vive en memoria y es por proceso.
- **Tokens:** acceso de 30 min, *refresh* rotativo en cookie httpOnly, revocación en Redis al cerrar sesión o cambiar contraseña. El frontend debe renovar sin cortar la sesión.
- **WebSocket de SCADA:** exige una sesión válida leída de la cookie httpOnly (nunca de la query string, que termina en los logs) y un rol permitido.
- **Teselas de Martin:** `/tiles/` publica sin login todas las tablas con geometría, incluidas `nodos` y `tuberias`. Proteger `/tiles` para que solo un usuario con sesión válida pida teselas (`forward_auth` de Caddy contra un endpoint de la API que valide la cookie) y limitar lo que Martin expone a las vistas de teselas necesarias.
- **Auditoría de accesos:** tabla de inicios de sesión y de acciones sensibles (aprobar calibración, editar reglas, órdenes de telecontrol), con usuario, IP y fecha.
- **Test transversal:** recorre todas las rutas de `app.routes` y falla si alguna no pública responde sin token.

**Hecho cuando:**
- el test transversal está en verde;
- 10 intentos fallidos de login devuelven 429 y bloquean temporalmente;
- un token revocado responde 401;
- `/tiles` y el WebSocket de SCADA sin sesión responden 401.

### F3. Celery robusto
**Por qué:** si un worker muere, la tarea se pierde y su registro queda "ejecutando" para siempre. Además, el límite de tiempo es global (300 s) y la cola de STUMPY está mal cableada: el decorador dice `general`, pero la ruta y el *beat* dicen `ml`.

**Alcance:**
- **Configuración:** `task_acks_late=True`, `task_reject_on_worker_lost=True`, `result_expires`, límites `time_limit`/`soft_time_limit` por tarea y `worker_max_memory_per_child` en los workers de simulación.
- **Base común `TareaRastreada`:** registra el estado en `tareas_async`, `audit_runs` y `calibraciones` y marca `error` si se agota el tiempo o hay una excepción.
- **Limpieza periódica en el *beat*:** marca `error` en los registros que lleven más del doble de su límite en `pendiente` o `ejecutando`.
- **Idempotencia:** un `task_id` repetido no duplica filas.
- **Rutas:** una sola fuente de verdad (`task_routes`) y quitar `queue=` de los decoradores.
- **Métricas:** Flower o un exportador de Prometheus.

**Hecho cuando:** un test que mata el worker a mitad de una auditoría deja el run en `error` dentro del tiempo de limpieza, y la tarea se reintenta o se marca de forma explícita.

### F4. Cierres en el backend y eliminación de WASM/PWA
**Por qué:** el análisis de cierres corre en el navegador con `epanet-js` y corta la red en 1000 nodos y tuberías (`useShutdownAnalysis.ts:43-44`). En v9 (1592 nodos) el resultado sale incompleto sin avisar. Además, se decidió no tener motor offline (sección 1.2).

**Alcance:**
- **Endpoint asíncrono:** `POST /api/v1/escenarios/cierre` (o reutilizar `scenarios.py`, que ya aplica `cerrar_valvula` con `LinkStatus`):
  - recibe una tubería;
  - busca las válvulas de aislamiento con `networkx` en el backend, portando la lógica de `src/lib/watermain/shutdownAnalysis.ts`;
  - simula la red base y la red con el cierre, en la cola `simulacion_interactiva`;
  - devuelve los nodos afectados y críticos, el Δ de presión y la población o los usuarios afectados, si existen.
- **Frontend:** `/watermain` consume ese endpoint, con sondeo o SSE.
- **Eliminar:**
  - `src/lib/watermain/worker.ts` y la dependencia `epanet-js`;
  - `src/lib/epanet/`;
  - `docs/WASM_ENGINE.md`, `docs/PWA_OFFLINE.md` y `scripts/validate-wasm-parity.py` (muévelos a `docs/archive/` con una nota de por qué);
  - las menciones en los README de `src/`.
- **Pruebas:** un test con una red de más de 1000 nodos (v9) que verifica que el análisis cubre todos los nodos.

**Hecho cuando:**
- `grep -r epanet-js frontend/` no devuelve nada;
- "Analizar un cierre" funciona sobre v9 completo;
- el E2E de enlaces sigue en verde.

### F5. Honestidad de la IA y umbrales únicos
**Por qué:**
- N-HiTS y STUMPY se entrenan y detectan sobre `resultados_simulacion`, es decir, salidas del propio modelo, no mediciones.
- STUMPY marca como anómalo lo que supera el percentil 95 de la misma serie, así que siempre habrá "anomalías".
- Hay umbrales fijos repetidos: 10/70 mca en `simulator.check_alertas` y 10 mca en el clasificador de STUMPY.

**Alcance:**
- **IA solo sobre telemetría real.** Si una red no tiene telemetría suficiente, los módulos de IA muestran "Sin datos de sensores: la detección requiere telemetría real" y no generan alertas. Hay que borrar o rotular las alertas históricas que se generaron sobre simulación.
- **`ServicioNormativo`:** un único lector de `audit_rules` (Art. 61 según población, Art. 62), usado por `check_alertas`, por la auditoría y por el clasificador.
- **Tests:** cambiar una regla confirmada cambia las alertas de la siguiente simulación.

**Hecho cuando:**
- no existe ningún umbral de presión fijo fuera de `audit_rules`;
- una red sin telemetría no produce alertas de IA.

### F6. Pantalla de calibración
**Por qué:** la aprobación de un candidato, que es la decisión más importante del sistema, solo se puede hacer desde `/docs`.

**Alcance:**
- vista `/calibracion` para `admin` e `ingeniero`:
  - subir el CSV de facturación;
  - seguir la tarea;
  - comparar el candidato con el modelo activo (MAE antes y después, factores aplicados y limitados, nodos ajustados en el mapa);
  - aprobar con confirmación explícita, con el texto obligatorio cuando el estado es `calibrado_solo_facturacion`;
- historial de versiones del modelo;
- enlace desde la barra superior;
- E2E del flujo completo con un CSV de prueba.
- **Cerrar `/docs` y `/openapi.json`** (hallazgo de F2): cuando la pantalla reemplace el paso 4 de la demo, dejarlos fuera de Caddy en producción o exigir rol `admin`. El test transversal de F2 debe cubrirlos.

**Pendiente para hacer junto con F6** (hallazgo de F2, no es parte del "Hecho cuando"; **hecho en F6**):
- desbloqueo de login para `admin` desde la interfaz, por IP o por usuario, registrado en `bitacora_accesos`;
- que un login correcto reduzca el contador de la IP (hoy solo limpia el del usuario). En una alcaldía varias personas comparten IP detrás de un NAT, y 10 fallos de varias personas bloquean a todas durante 15 min.
- (de F5) llevar a `audit_rules` los umbrales de validación de campo de 2 y 5 mca del frontend.

**Hecho cuando:** el paso 4 del guion de demostración se hace sin `/docs`.

### F7. Respaldos y restauración
**Por qué:** `scripts/backup-to-s3.sh` solo hace `pg_dump`, con el usuario `bmuser` escrito en el script. No respalda los `.inp`, los candidatos, los dictámenes ni los reportes.

**Alcance:**
- respaldo de la base y de los volúmenes `epanet_modelos`, `epanet_calibrados`, `epanet_auditoria` y `reportes_pdf`;
- destino configurable (S3 o MinIO o disco local), con retención y cifrado;
- `scripts/restore.sh` y un procedimiento probado en `docs/operacion/GUIA_BACKUP_RESTORE.md`;
- un job de CI o un script que restaura en un entorno limpio y verifica los hashes de dictámenes y reportes.

**Hecho cuando:** una restauración en una máquina limpia reproduce un dictamen con la misma huella SHA-256 y su verificación pública responde.

**Comportamiento conocido (verificación de F4 en el PC del usuario, registrado en el paso 0 de F6):** tras una restauración, las secuencias de PostgreSQL vuelven al estado del respaldo. Los números de auditoría (`audit_runs.id`, que aparece en el pie del dictamen "Dictamen auditoría N", en `dictamen_runN.pdf` y en el nombre de descarga) y de reporte (`reportes_generados.id`) se **reutilizan** para documentos nuevos distintos de los que se emitieron entre el respaldo y la restauración (y que se perdieron con ella). Un dictamen impreso con el número N y otro nuevo con el mismo N no son el mismo documento; la huella SHA-256 sí los distingue. Solución propuesta (para F11, que ya rehace el almacenamiento de dictámenes y reportes):
- **identificador visible no secuencial** para dictámenes y reportes (UUIDv7 o un prefijo de la huella, por ejemplo `AUD-db22807b`), usado en el PDF, el nombre del archivo y la descarga; el `id` serial queda solo como clave interna;
- `restore.sh` registra en `bitacora_accesos` un evento `restaurado_desde` con el respaldo, su fecha y el último `id` de `audit_runs` y `reportes_generados` que había **antes** de restaurar, y avanza las secuencias por encima de ese valor (`setval`), para que ningún número ya entregado se repita;
- mientras tanto, el procedimiento de la guía 5.1 indica anotar los dictámenes y reportes emitidos después del respaldo elegido, porque se pierden con la restauración.

### F26. Actualización de la plataforma a versiones recientes y estables
**Por qué (revisión del 4-dic-2026):** si estamos reconstruyendo la plataforma, las bases se renuevan **antes** de construir encima (F8, F11, F13…), no al final. Hoy hay piezas fuera de soporte o muy atrasadas:
- Node 20, sin parches desde abril de 2026; además el CI mezcla 20 y 22;
- Grafana 10.2, de 2023;
- Martin 0.8.0, de 2023;
- Python 3.11, que deja de tener soporte en octubre de 2027;
- PostgreSQL 15 + PostGIS 3.3, con soporte hasta noviembre de 2027;
- Debian 12 en las imágenes;
- dependencias de Python con rangos sueltos (FastAPI, Celery, uvicorn, Pydantic, ReportLab, IA);
- el compose de desarrollo aún usa la imagen `gemelo-hidraulico-backend:latest` (nombre viejo y `latest`).

Las fechas de fin de soporte se confirman contra las páginas oficiales de cada proyecto.

**Criterio de versiones:** las más recientes y estables que **funcionen en los tres destinos** (servidor propio, AWS, Azure; ver la sección 1.2). Lo que va dentro de nuestras imágenes Docker se puede llevar a la última estable. Lo que en la nube será un servicio gestionado (PostgreSQL/PostGIS, Redis) debe existir **gestionado en AWS y en Azure**.

**Paso 0 — mejoras de la auditoría detectadas con la red de demostración** (proyecto "Altos de las Acacias" sobre `cerete_demo_v10`, en el PC del usuario):
- **Distancia máxima entre hidrantes** como regla del motor normativo (la investigación de la red cita 300 m según la Res. 0330 de 2017; el ingeniero debe confirmarlo contra el texto), con hallazgo por hidrante faltante. Hoy ni la ingesta ni el motor lo revisan.
- **Discrepancia a resolver con el ingeniero civil:** la investigación de la red cita un caudal de incendio de **10 L/s** en la Res. 0330, pero la regla `INCENDIO_CAUDAL` cargada en la migración 022 ("aprobada por ingeniería") es de **5 L/s**. No se cambia el valor sin su confirmación; se anota en la regla y se avisa en el panel "Reglas normativas".
- **Radio de empalme por defecto:** con 5 m aparecieron 3 empalmes falsos en una red densa, y con 2 m exactamente los declarados. Revisar el valor por defecto y mostrar la distancia de cada candidato.
- **Advertencia de "malla de paso":** si un proyecto con dos o más empalmes queda atravesado por caudal de la red pública (entra por un empalme y sale por otro), el motor lo advierte y sugiere un solo empalme o válvulas de retención.
- **Identificadores de más de 31 caracteres** (límite de EPANET): la ingesta los informa en el informe previo.

**Alcance, en este orden:**
1. **Archivo de bloqueo** de las dependencias de Python con versiones exactas y huellas (uv o pip-tools), una por imagen. Rangos solo en los archivos de origen.
2. **Python 3.14** en las imágenes `api` y de simulación, y en el CI, `pyproject.toml`, ruff y mypy.
   - La revisión del 4-dic-2026 no encontró en el código ningún uso de lo que 3.12–3.14 retiraron. El riesgo está en las dependencias: pandas 2.2.3 no tiene versión para 3.14 (subir a 2.3.x y evitar la 3.0 por sus cambios de comportamiento); WNTR 1.5 debe confirmarse en 3.14 (si no hay versión compilada, compilarla en la etapa de construcción); bcrypt 5 cambió el trato de contraseñas de más de 72 bytes.
   - **Antes de cambiar nada**, comprobar que WNTR, pandas, NumPy, psycopg, pyproj, Pydantic, SQLAlchemy y Celery instalan y pasan los tests en 3.14. Si algo crítico no está listo, decirlo y proponer la versión más alta viable.
   - La imagen `worker-ml` puede quedar temporalmente en 3.13 si PyTorch, neuralforecast o numba no soportan 3.14; F14 la reemplaza por librerías más livianas.
3. **Debian 13** como base de las imágenes Python.
4. **Node 24 LTS** en la imagen del frontend y en todos los jobs del CI.
5. **Martin** a la versión estable actual (su configuración cambió entre versiones): volver a probar las teselas, la configuración de dos vistas y la protección por sesión de F2.
6. **Grafana** 12.x, **Caddy** última 2.x y **Uptime Kuma** 2.x.
7. **Redis / Valkey:** el código debe funcionar sin cambios con **Valkey** (gestionado en AWS) y con **Redis** (gestionado en Azure). El CI prueba ambos y en servidor propio se usa uno con versión exacta.
8. **PostgreSQL + PostGIS:** la versión más alta que ofrezcan **con PostGIS** tanto Amazon RDS como Azure Database for PostgreSQL – Flexible Server (meta: PostgreSQL 18 + PostGIS 3.6; si alguno no la ofrece, la más alta común, probablemente 17), comprobado en la documentación oficial y anotado con la fecha. Probar la **actualización de una base existente con datos** (respaldo F7 → restauración en la versión nueva → Alembic `head`), la restauración de un respaldo viejo y el humo.
9. Corregir la imagen del compose de desarrollo (nombre de marca, sin `latest`).

**Verificación propia de F26:**
- comparación de resultados de simulación antes y después (presiones, caudales y edad del agua en las redes del corpus de F25 y en las de demostración del repositorio) con una **tolerancia definida y documentada**;
- además de todo lo de la sección 1.3: humo, E2E, restauración y CI.

**Hecho cuando:**
- ninguna pieza de la plataforma está fuera de soporte;
- las dependencias están bloqueadas con huellas;
- los resultados de simulación coinciden dentro de la tolerancia;
- una base de la versión anterior se actualiza y se restaura sin pérdida;
- el CI pasa con Valkey y con Redis.

Dependabot o Renovate (en F23) mantiene esto al día después.

### F27. Reglas por tipo de fuente y firma profesional del ingeniero
**Por qué (revisión del 5-dic-2026):**
- La plataforma trataba como "norma" valores que la Res. 0330 de 2017 no fija (velocidades en redes de distribución, presión residual en incendio, edad del agua, caída por empalme), y con ellos podía **rechazar** proyectos.
- Algunos valores normativos estaban mal aplicados: un solo caudal de incendio de 5 L/s cuando la norma lo hace depender de la población, y el diámetro mínimo sin distinguir zona urbana y rural.
- Un dictamen solo tiene valor técnico y legal si lo **firma un ingeniero civil con matrícula profesional**. La plataforma calcula; el ingeniero responsable revisa y firma (decisión del usuario).

**Paso 0 — texto literal de la norma:**
- El usuario extrae en su PC el texto oficial (los sitios de la CRA y de la Alcaldía de Bogotá están bloqueados desde la nube) y lo entrega.
- Se guarda en `docs/normativa/RES_0330_2017_extractos.md`: arts. 43, 44 (K1, K2 y pérdidas), 61, 62, 63 (con la Res. 0799/2021) y 71 (hidrantes), con número de artículo y fecha de modificación.
- Cada regla normativa cita ese texto. Si una cifra del texto difiere de la tabla de abajo, **manda el texto**, y se anota la diferencia.

**Decisiones normativas (5-dic-2026; fuentes: compilaciones de la CRA, el ICBF, el SENA y el SUIT, pendientes de cotejo literal en el paso 0):**

| Regla | Tipo | Valor |
|---|---|---|
| Presión mínima dinámica | Normativa (art. 61) | 10 mca hasta 12.500 hab.; 15 mca por encima |
| Presión estática máxima | Normativa (art. 62) | 50 mca en sistemas nuevos u optimizaciones |
| Diámetro mínimo | Normativa (art. 63, mod. Res. 0799/2021) | **75 mm urbano y 50 mm rural**, según la zona del proyecto (campo nuevo en el proyecto) |
| Distancia entre hidrantes | Normativa (art. 71) | **300 m en zona residencial**. En zona comercial, pública o industrial, el valor del cuerpo de bomberos o, en su defecto, del prestador, ingresado por proyecto |
| Caudal de incendio por hidrante | Normativa (art. 71) | **5 L/s si la población de diseño es menor de 12.500 hab. y 10 L/s si es mayor**, como regla por población, igual que la presión mínima. Reemplaza el valor único de 5 L/s de la migración 022 |
| Hidrantes en uso simultáneo | Normativa (art. 71) | 2 en zona residencial unifamiliar y 3 en zonas densas, multifamiliares, comerciales o industriales, según el umbral de población del texto literal (las copias difieren: 12.500–60.000 o más de 60.000 hab.). **El motor simula N hidrantes a la vez**, no uno solo |
| Dotación neta máxima | Normativa (art. 43) | 140 / 130 / 120 L/hab·día por debajo de 1.000 m, entre 1.000 y 2.000 m y por encima de 2.000 m s. n. m. **Nueva comprobación** de la demanda de diseño del proyecto |
| K1 / K2 | Normativa (parágrafo del art. 44 o 47, según el texto literal) | ≤ 1,3 / 1,6 hasta 12.500 hab.; ≤ 1,2 / 1,5 por encima. Nueva comprobación |
| Pérdidas técnicas de diseño | Normativa (art. 44) | ≤ 25 %. Nueva comprobación |
| Velocidad de lavado contra biopelícula | Normativa (Res. 0799/2021) | Comprobación de que la red **puede alcanzar 1,8 m/s** para lavado. No es un límite de diseño en servicio |
| Velocidad mínima y máxima en servicio | **Criterio técnico** | 0,5 y 3,0 m/s; solo observación |
| Presión residual en incendio | **Criterio técnico** (la norma no la fija) | 10 mca; solo observación |
| Edad máxima del agua | **Criterio técnico** | 72 h; solo observación |
| Caída de presión por empalme | **Criterio técnico** | 2 mca; solo observación. La protección normativa es que ningún usuario existente quede bajo la presión mínima del art. 61 (eso sí rechaza) |
| Caída crítica en escenarios / rechazo de telecontrol | **Criterio operativo** del prestador | 5 / 10 mca |
| Umbrales de validación de campo | **Criterio técnico** de calibración | 2 / 5 mca |

- **Interpretación a definir por el ingeniero firmante:** la norma dice que el caudal de incendio **no es adicional** al caudal máximo horario. El motor sigue sumando el incendio en la hora de máximo consumo (criterio más exigente) y lo declara en el dictamen como interpretación.

**Alcance:**
1. **Tipo de fuente por regla** (`normativa`, `criterio_tecnico`, `criterio_operativo`), con artículo y texto citado si es normativa, o justificación si es criterio.
   - **Solo un incumplimiento normativo puede producir RECHAZADO.** Los criterios producen observaciones.
   - El panel de reglas, los hallazgos y el dictamen muestran el tipo.
   - Migración de Alembic con los valores de la tabla.
2. **Reglas por población y por zona:** caudal de incendio por población, diámetro mínimo por zona urbana o rural, distancia de hidrantes por tipo de zona.
3. **Motor de incendio** con N hidrantes simultáneos, elegidos en la zona más desfavorable según la regla.
4. **Comprobaciones nuevas:** dotación, K1, K2 y pérdidas de diseño declarados en el proyecto (si no se declaran, se piden al cargar el proyecto); capacidad de lavado a 1,8 m/s.
5. **Perfil profesional del ingeniero:**
   - nombre completo, profesión, **número de matrícula profesional** (COPNIA; Ley 842 de 2003) y fecha de expedición;
   - **certificado de vigencia** de la matrícula (PDF) y **firma manuscrita escaneada** (imagen), cargados por el ingeniero;
   - un `admin` valida el perfil antes de que pueda firmar. Si existe una consulta pública confiable de vigencia del COPNIA, se enlaza como ayuda, sin automatizar lo que no sea oficial;
   - fecha de vencimiento del certificado y aviso antes de que venza;
   - estos son datos personales (Ley 1581): consentimiento, finalidad y acceso restringido, enlazado con F22.
6. **Firma de documentos (firma electrónica, Ley 527 de 1999 y Decreto 2364 de 2012):**
   - dictamen de auditoría, reporte regulatorio y, opcionalmente, plan de visita y análisis de cierre;
   - flujo: el documento se genera en estado **"Pendiente de firma"**; el ingeniero lo revisa, acepta una declaración de responsabilidad, **vuelve a autenticarse** (contraseña, y segundo factor cuando exista) y firma;
   - el PDF definitivo muestra nombre, profesión, matrícula, firma, fecha y hora, y la versión del conjunto de reglas aplicado;
   - la **huella SHA-256 incluye los datos del firmante**, y la verificación pública por QR muestra quién firmó y con qué matrícula;
   - firmar, anular o reemplazar queda en `bitacora_accesos`;
   - un documento firmado es inmutable: corregirlo exige anularlo con motivo y emitir uno nuevo.
7. **Aval del conjunto de reglas:** un ingeniero validado avala el conjunto de reglas vigente (versión, fecha, matrícula). Cada dictamen indica qué versión avalada usó. Mientras el conjunto no esté avalado, los dictámenes salen marcados "reglas sin aval profesional".
8. **Preparado para firma digital PAdES** con certificado de una entidad de certificación acreditada por ONAC: el diseño admite agregarla después sin cambiar el flujo.
9. **Nueva auditoría de los ejemplos** (`epanet/ejemplos/` y las redes de demostración) con las reglas nuevas, actualizando tests y guion si cambian veredictos.

**Texto que la plataforma debe mostrar:** "Los cálculos los realiza Aquality con base en el modelo cargado y las reglas configuradas. La responsabilidad técnica del dictamen corresponde al ingeniero que lo firma con su matrícula profesional."

**Hecho cuando:**
- ninguna regla de criterio puede producir RECHAZADO;
- caudal de incendio, diámetro mínimo e hidrantes siguen la población y la zona;
- un ingeniero con perfil validado firma un dictamen, y el PDF y la verificación por QR muestran su nombre y su matrícula;
- un documento firmado no se puede modificar, solo anular y reemplazar;
- los ejemplos se vuelven a auditar y los tests reflejan los nuevos veredictos.

### F8. Particionado y simulación incremental
**Por qué:**
- `resultados_simulacion` no está particionada, y su índice BRIN está comentado (`sql/schema.sql:163`). Con 30 redes se superan los mil millones de filas al año.
- Cada simulación horaria reescribe la ventana de 24 h, es decir, 24 veces más escrituras de las necesarias.
- El `ON CONFLICT` no actualiza `calidad` ni `edad_agua`.

**Alcance:**
- migración de Alembic a particionado mensual por `timestamp`, con creación automática de particiones;
- política de retención configurable;
- la simulación horaria solo inserta las horas nuevas;
- particionar también `telemetria_raw` y `mediciones_campo`;
- prueba de volumen sintética, solo en tests y nunca en datos de producción.

**Hecho cuando:**
- `EXPLAIN` de las consultas de series muestra poda de particiones;
- la escritura horaria baja unas 24 veces.

### F9. Alembic
**Por qué:**
- hay números de migración duplicados (`005`, `010` y `011`, dos veces cada uno);
- el orden se mantiene a mano en `docker-compose.yml` y en `scripts/run-migrations.sh`;
- `schema.sql` vive en paralelo.
- Sin migraciones versionadas no se pueden actualizar con seguridad instalaciones de clientes que estén en versiones distintas.

**Alcance:**
- revisión base de Alembic equivalente al estado actual (de `schema.sql` a la `022`);
- marcar las bases existentes con `alembic stamp`;
- las migraciones se ejecutan como paso de arranque (*init job*) en el compose;
- se retiran los montajes de `docker-entrypoint-initdb.d`;
- `sql/` pasa a `sql/legacy/` con un README;
- en CI, una base nueva con `upgrade head` debe ser idéntica a una base migrada desde la `022` (comparación de esquemas).

**Hecho cuando:** `alembic upgrade head` es el único camino para crear o actualizar el esquema.

### F10a. Orden del repositorio y estándar de código
**Por qué (revisión del 24-nov-2026 sobre `fase/F12-visitas-campo`):** la arquitectura sigue el estándar, pero la organización del código heredado no:
- `archive/` tiene 6.292 archivos versionados; además hay `lightning_logs/` (22), `output/`, `celery/`, `ia/`, `frontend/blue360platform/playwright-report/` y configuraciones de herramientas que no se usan (`.codex`, `.cursor`, `.cursorrules`, `.superpowers`, `opencode.json`, `skills-lock.json`);
- piezas duplicadas: tres `database.py` (`src/core`, `src/db`, `src/api/core`) y dos carpetas de tareas (`src/tasks/`, `src/api/tasks/`); carpetas sin rol claro (`src/orchestrator`, `src/db_helpers`, `src/scripts`, `src/cli.py`);
- routers con lógica de negocio: `scenarios.py` (888 líneas), `calibration.py` (732), `scada_control.py` (627), `red.py` (502), `auth.py` (488);
- sin `LICENSE` ni avisos de licencias de terceros;
- sin configuración de calidad para Python (solo `flake8` en CI): 284 de 421 funciones con tipos, 19 `print()`, 8 `except` vacíos o genéricos, 14 `TODO`;
- sin tests unitarios en el frontend (solo E2E);
- 43 documentos sueltos en `docs/`, muchos de fases antiguas.

**Decisiones del usuario (24-nov-2026):**
- se borran del repositorio `archive/`, `lightning_logs/`, los reportes generados y las configuraciones de herramientas que no son Claude Code (Git conserva el historial);
- `.agents/`:
  - **se conserva `.agents/skills/`**, porque `AGENTS.md` la usa. Las skills de diseño (`impeccable`, `interface-design`, `web-design-guidelines`) quedan como referencia opcional y **no mandan sobre el diseño actual** (ver F24);
  - `personas/`, `workflows/`, `context/` y `mcp_servers_template.json` se mueven a `docs/archive/agents/`;
  - de `rules/` se conserva solo lo que siga vigente y no contradiga este plan (revisar `blue360-rules.md`); el resto va a `docs/archive/agents/`;
  - en el repositorio no existe ninguna skill "ECC": si el usuario la usa, está instalada en su Claude Code local y no se toca;
- **Licencia: Aquality es software propietario y cerrado de la empresa del usuario** (ver el alcance).
- **Volúmenes de producción (28-nov-2026):** se quedan como `aquality_*` (proyecto de compose `aquality`) y **no se migran a `aq_*`**; el prefijo `aq_` queda para los nombres explícitos del compose de desarrollo ([ADR 0008](../adr/0008-volumenes-produccion-aquality.md)).
- **Marca única: "Aquality".** "Blue360" y "BlueMetrics" eran nombres anteriores y desaparecen del producto (ver "Marca única" en el alcance).
- **Empresa aún no constituida:** la licencia usa como titular "Aquality S.A.S. (en constitución)" y deja la razón social definitiva y el NIT como campos marcados `[COMPLETAR AL CONSTITUIR]`. Nunca se inventa un NIT. Mientras la sociedad no exista, los derechos pertenecen a su autor (persona natural fundadora), que los cederá a la sociedad al constituirla; la licencia lo dice así. No se publica contacto: el repositorio es privado.

**Alcance:**
- **Repositorio:** borrar lo anterior; ampliar `.gitignore` para que no vuelva (logs, reportes de Playwright, volcados, `dump.rdb`); dejar en la raíz solo lo necesario.
- **Estructura de `src/`:** una sola carpeta de tareas (`src/api/tasks/`), un solo módulo de base de datos (el de `src/api/core`; los otros dos se eliminan en F10b si dependen de `psycopg2`), y reubicar o eliminar `orchestrator`, `db_helpers`, `scripts` y `cli.py` según su uso real.
- **Capas:** pasar la lógica de los cinco routers más grandes a `services/`, con tests del servicio; los routers solo validan y responden.
- **Herramientas de calidad:** `pyproject.toml` con `ruff` (lint y formato) y `mypy` (estricto en los módulos nuevos y tocados, gradual en el resto); `pre-commit` con ruff, mypy, gitleaks y fin de línea; CI que los exige. Corregir los `print()`, los `except` vacíos y los `TODO` (cada `TODO` se resuelve o se convierte en un ítem del plan).
- **Errores de la API:** un solo formato (RFC 9457) con mensajes en español, conservando los códigos HTTP actuales.
- **Frontend:** configurar Vitest + Testing Library con tests de los hooks principales (`useAuditoria`, `useCierre`, `useVisitas`, `useReportes`, la sesión de F2) y de los componentes con lógica.
- **Licencia propietaria (`LICENSE`), bien redactada, en español:**
  - titularidad exclusiva de la empresa (razón social y NIT que indique el usuario; no inventarlos);
  - todos los derechos reservados;
  - prohibición de copiar, modificar, distribuir, sublicenciar, descompilar o hacer ingeniería inversa, salvo autorización escrita;
  - uso solo bajo contrato de licencia con la empresa;
  - confidencialidad del código y de la documentación;
  - exclusión de garantías y limitación de responsabilidad en lo que permita la ley;
  - jurisdicción colombiana, con referencia a la Ley 23 de 1982 y a la Decisión Andina 351 de 1993 sobre derecho de autor y software.

  Encabezado de propiedad corto en los archivos fuente principales. Anotar como recomendación (no es código): revisión por un abogado y registro del software ante la Dirección Nacional de Derecho de Autor (DNDA).
- **Avisos de terceros:** `THIRD_PARTY_NOTICES.md` generado con las licencias de todas las dependencias (EPANET, WNTR, ReportLab, MapLibre, Next.js, etc.), comprobando que ninguna sea incompatible con un producto cerrado (por ejemplo, GPL o AGPL en el código distribuido).
- **Marca única "Aquality"** (decisión del usuario, 24-nov-2026). Hoy "blue360" aparece en 59 archivos, "bluemetrics" en 188, `bmuser` en 34 y el prefijo `bm_` en 58 (sin contar `archive/`).
  - **Texto visible y documentos:** interfaz, PDF, correos, README, `PRODUCT.md`, `DESIGN.md`, docs, etiquetas de imágenes y comentarios pasan a "Aquality". `PRODUCT.md` además se reescribe para el producto real tras F1–F12: hoy aún describe WASM, "latencia cero" e IA activa.
  - **Identificadores técnicos:**
    - nombre de la app Celery;
    - imágenes (`aquality/api`, `aquality/frontend`);
    - contenedores, redes y volúmenes de los compose (prefijo `aq_`);
    - nombres de paquete npm;
    - valores por defecto de `POSTGRES_DB` y `POSTGRES_USER` (`aquality`, `aquality_app`);
    - el usuario de Grafana (hoy `bmuser` fijo, hallazgo de F7).
  - **Carpetas:** `frontend/blue360platform` → `frontend/aquality-web` y `frontend/bluemetrics-landing` → `frontend/aquality-landing`, actualizando CI, compose, scripts, `AGENTS.md` y este plan.
  - **Instalaciones existentes:** no hay clientes todavía. Los nombres nuevos son los valores por defecto, y los antiguos se siguen aceptando por variable de entorno. `restore.sh` debe poder restaurar un respaldo hecho con los nombres viejos. Documentar en la guía de respaldo cómo migrar una instalación de prueba.
  - **Test** que falle si reaparece "blue360" o "bluemetrics" fuera de `docs/archive/` y de las rutas de compatibilidad documentadas.
- **Repositorio de GitHub:** el usuario lo renombra de `bluemetrics` a `aquality` **antes de lanzar F10a** (Settings → General → Repository name). GitHub redirige el nombre viejo, pero F10a debe actualizar las referencias al nombre del repositorio en CI, docs y este plan, y cada copia local debe actualizar su remoto con `git remote set-url origin …`.
- **README de raíz detallado (primera versión):**
  - logo y marca;
  - qué es la plataforma y para quién;
  - todos los módulos con su propósito;
  - arquitectura (diagrama);
  - requisitos;
  - instalación y despliegue;
  - seguridad;
  - respaldos;
  - normativa colombiana;
  - estructura del repositorio;
  - cómo contribuir internamente;
  - licencia.

  Las **capturas de pantalla finales y el video** se agregan en F24, cuando el lenguaje visual esté terminado.
- **Documentación:**
  - `docs/` reorganizada: `arquitectura/` (diagramas C4 de contexto, contenedores y componentes), `adr/` (decisiones ya tomadas: Celery, Alembic, sin WASM ni PWA, Martin, `red` en vez de `municipio`, dos modos de despliegue), `operacion/` (despliegue, respaldos, runbooks), `piloto/`, `proximos-pasos/` y `archive/`;
  - un `README.md` de raíz actualizado.

**Fuera de alcance:** cambiar comportamiento visible o contratos de la API (salvo el formato de error). Si una limpieza cambia algo visible, se anota y se pregunta.

**Hecho cuando:**
- la raíz y `docs/` siguen la estructura de la sección 1.5;
- `ruff` y `mypy` pasan en CI y en `pre-commit`;
- no quedan routers con lógica de negocio por encima de unas 300 líneas;
- hay tests unitarios del frontend en CI;
- pytest, E2E y humo siguen en verde sin cambios de comportamiento.

### F10b. Capa de datos única (psycopg 3)
**Por qué:**
- `psycopg2` directo convive con el *engine* de SQLAlchemy en `src/epanet/simulator.py`, `src/epanet/importer.py`, `src/core/database.py` y `src/db/database.py`: son dos *pools* y dos modelos de transacción;
- hay 8 `SessionLocal()` abiertos a mano en los routers.

**Alcance:**
- migrar al *engine* SQLAlchemy 2 con el driver **psycopg 3**;
- `COPY` binario para cargas masivas (resultados, importación);
- eliminar `src/db/database.py` (el de `src/core` se eliminó en F10a por no tener uso);
- los routers solo usan `Depends(get_db)` y las tareas usan un *context manager* común.

**Hecho cuando:** `grep -r psycopg2 src/` no devuelve nada y la suite completa queda en verde.

### F25. Importación universal de modelos `.inp`
**Por qué (revisión del 28-nov-2026 sobre `fase/F09-alembic`):** el objetivo es que **cualquier** `.inp` de **cualquier** ciudad funcione sin editarlo a mano, y hoy no es así:
- **"Añadir red" supone coordenadas en grados WGS84** (`src/epanet/importer.py` hace `ST_SetSRID(..., 4326)` sin reproyectar). Un modelo en metros MAGNA-SIRGAS, que es lo habitual en Colombia, queda dibujado en un lugar absurdo. La detección de CRS de la auditoría (`services/auditoria/ingesta.py`) no se usa en el alta de la red operativa.
- La detección solo conoce EPSG:4326, 9377, 3116 y 3115. Faltan los demás orígenes MAGNA-SIRGAS, los modelos con coordenadas locales sin georreferenciar y los `.inp` sin `[COORDINATES]`.
- El archivo se lee como UTF-8 con `errors="ignore"`: un `.inp` en Latin-1 o Windows-1252 (habitual en EPANET para Windows) pierde tildes y eñes en los identificadores.
- No hay pruebas con todas las unidades de caudal de EPANET (LPS, LPM, MLD, CMH, CMD, CFS, GPM, MGD, IMGD, AFD) ni con todas las fórmulas de pérdidas (H-W, D-W, C-M); la simulación fuerza pasos de 1 h aunque el modelo diga otra cosa.
- El frontend limita a 5.000 nodos (`useNodosRed`) y a 1.000 válvulas o bombas (`useTelecontrol`); una ciudad grande los supera.
- Ningún test usa redes distintas de las propias.

**Alcance:**
- **Un solo servicio de ingesta** para "Añadir red" y auditoría:
  - detección de codificación, unidades y CRS;
  - diagnóstico topológico;
  - población (Art. 61);
  - **informe previo y confirmación del usuario antes de activar la red**.
  Incluye las correcciones de nombres de F13 si llegan antes (sufijo en vez de reemplazo).
- **Coordenadas:**
  - todos los orígenes MAGNA-SIRGAS vigentes y WGS84, con elección del usuario si hay ambigüedad;
  - coordenadas locales con georreferenciación asistida (dos o más puntos de control);
  - redes sin coordenadas importables, avisando que no tendrán mapa.
- **Fidelidad del modelo:**
  - identificadores conservados exactamente;
  - todas las unidades y fórmulas;
  - pasos de tiempo, controles, reglas, curvas, válvulas de todos los tipos, emisores y opciones de calidad respetados, o declarados explícitamente cuando no se soporten.
- **Escala:** sin límites de nodos en la interfaz (teselas y paginación); medición de importación, simulación y mapa con redes de 50.000 a 100.000 nodos (enlaza con F23).
- **Corpus de pruebas en CI**, con la licencia de cada red verificada y anotada (si una red no se puede redistribuir, se descarga en CI en vez de versionarla):
  - ejemplos de EPANET (Net1, Net2, Net3) y de WNTR (incluida Net6, unos 3.300 nodos);
  - redes reales anonimizadas de la Universidad de Kentucky (KY1–KY15);
  - L-Town (BattLeDIM 2020) y C-Town (BATADAL);
  - redes del repositorio del Centre for Water Systems de la Universidad de Exeter (por ejemplo Hanoi, Balerma, Modena, Exnet);
  - casos difíciles sintéticos de test: Latin-1, metros MAGNA-SIRGAS, sin coordenadas, GPM, D-W;
  - la red de demostración `cerete_demo_v10` del usuario (EPSG:9377, vértices reales, válvulas y sectores).
- **Marca de "red de demostración":** campo en la red (por ejemplo `es_demostracion`) que la interfaz y los PDF muestran de forma visible. Las redes de Cereté actuales se marcan así.

**Hecho cuando:**
- todo el corpus se importa, se simula, se dibuja en el mapa y se audita sin editar los archivos;
- lo no soportado se informa explícitamente en el informe previo;
- no quedan límites fijos de nodos en el frontend;
- las redes de demostración están rotuladas en la interfaz y en los PDF.

### F11. Repositorio de modelos y almacenamiento de objetos
**Por qué:**
- los `.inp`, los dictámenes y los reportes viven en volúmenes con nombre compartidos por cinco contenedores, lo que obliga a usar un solo servidor;
- la promoción de un candidato no es una escritura atómica;
- la confianza N2 no está ligada a la versión del modelo.

**Alcance:**
- tabla `modelos_version`: red, SHA-256, padre, origen (importación o calibración), aprobador, métricas y fecha;
- `ModelStore` con `activo(red)`, `promover(candidato)` y `versiones(red)`:
  - escritura atómica (temporal y luego `os.replace`) o almacenamiento de objetos;
  - lectura por hash;
- almacenamiento de objetos detrás de una **interfaz propia** (`AlmacenObjetos`) con dos implementaciones:
  - **API S3:** MinIO en servidores propios y S3 en AWS;
  - **Azure Blob Storage**, que no habla S3.

  El proveedor se elige por configuración, sin tocar código (requisito de F20 y F21).
  - Los dictámenes y reportes van con bloqueo de objeto (inmutables).
  - **Fuente del servidor S3 local (hallazgo de F0.5):** la imagen `minio/minio` ya no está en Docker Hub y `quay.io/minio/minio` pide autenticación. Antes de depender de MinIO hay que elegir una fuente confiable (imagen propia construida desde el código fuente con su versión, o un registro con acceso garantizado) o una alternativa compatible con S3 con versión fijada por digest (por ejemplo SeaweedFS o Garage), y probar con ella el bloqueo de objetos.
- **Rendimiento de `/auditoria` (hallazgo de F0.5):** al reabrir un proyecto, los hallazgos tardan unos 5–12 s en dibujarse en el mapa. Medir dónde se va el tiempo (consulta, GeoJSON o MapLibre) y vigilarlo aquí y en F13.
- la confianza N2 y las mediciones referencian `modelo_version_id`; recargar una red invalida su N2;
- eliminar el parche de rutas Windows de `src/api/tasks/calibration.py:28-31`.
- **Números reutilizados tras restaurar (hallazgo de la verificación de F4, ver F7):** dictámenes y reportes con identificador visible no secuencial y evento `restaurado_desde` en `bitacora_accesos` con avance de las secuencias.

**Hecho cuando:**
- dos workers en servidores distintos pueden auditar y simular;
- la aprobación de un candidato es atómica, con su prueba de concurrencia.

### F12. Preparación de visitas de campo desde la oficina
**Por qué:** reemplaza la idea de una app offline. Quien sabe qué medir es la oficina; la cuadrilla ejecuta.

**Alcance:**
- **Vista "Plan de visita":** el operador o ingeniero elige la red y los nodos a medir. El sistema sugiere, según la confianza y la incertidumbre:
  - los nodos en N0/N1 con la banda Monte Carlo más ancha;
  - los puntos críticos de la auditoría o de alertas.
- **Por cada punto:** ubicación, acceso, presión esperada y su banda a la hora prevista de la visita, instrumento requerido y foto de referencia si existe.
- **Salidas:**
  - un PDF u hoja imprimible con mapa y tabla;
  - un enlace en línea para el celular de la cuadrilla, de solo lectura y sin instalar nada.
- **Al volver:** las lecturas se registran en `/campo` contra el plan, por la cuadrilla o transcritas por la oficina. El plan muestra lo cubierto y lo pendiente, y el cambio de confianza resultante.
- **Roles:** `ingeniero` crea planes y `operador` los consulta y registra lecturas.

**Hecho cuando:** un plan de 15 puntos se crea, se imprime y se cierra con sus lecturas, y el resumen de confianza refleja los nodos en N3.

### F27b. Correcciones de la verificación de F27 + F11 en el PC
**Por qué:** la verificación en el PC del usuario (5-dic-2026, registrada en la sección 5) confirmó la firma, el almacén, la actualización F8 → F11, el cierre en menos de 20 s y la importación en 75 s, pero encontró que **la auditoría de proyectos acoplados a una red existente, la función central de la demo, falla o rechaza diseños correctos**:
- ningún proyecto real se puede acoplar, porque todos llevan válvulas en los empalmes;
- las 5 variantes de Altos de las Acacias (auditadas con copias sin válvulas) salieron RECHAZADAS, y 3 de ellas solo por defectos de la plataforma.

Va **antes de F13** para corregir el motor de auditoría antes del gran renombre, y porque es imprescindible para la demo.

**Alcance, en orden de prioridad:**

1. **Auditoría de proyectos acoplados (prioridad 1, todos ALTA):**
   - **D-F11-6 — válvulas en el acople** (`src/api/services/auditoria/motor.py:264` solo admite tuberías):
     - admitir válvulas (TCV, PRV, PSV, FCV, GPV y de corte) con su estado, ajuste y pérdida;
     - si un tipo de elemento no se pudiera acoplar, detectarlo en el informe previo al subir el proyecto, antes de crear el proyecto y confirmar empalmes, nunca al ejecutar la auditoría;
     - prueba con un proyecto que tenga válvulas abiertas y cerradas en los empalmes.
   - **D-F11-7 — art. 71 mal aplicado:**
     - el texto literal (`docs/normativa/RES_0330_2017_texto_literal.md:294`) dice "La distancia máxima **entre hidrantes** debe ser de 300 m para zonas residenciales";
     - la plataforma rechaza por "a 174 m de un hidrante, máximo 150 m";
     - la regla normativa comprueba la **separación entre hidrantes** (≤ 300 m por la red, solo en zona residencial; en otras zonas, el valor que fije el cuerpo de bomberos o el prestador, configurable);
     - una cobertura de 150 m, si se conserva, es `criterio_tecnico` (advertencia, nunca rechazo) y se declara como interpretación en el dictamen.
   - **D-F11-8 — doble conteo de la demanda al acoplar:**
     - la plataforma suma la demanda del proyecto sin descontar la de la zona que ya existe en la red base;
     - eso produce caídas falsas en usuarios existentes (15,03 → 14,84 mca en Z1; 15,24 → 14,91 mca en Z4 con refuerzo);
     - detectar o permitir declarar la demanda existente que el proyecto reemplaza (por ejemplo, los nudos de la red base dentro del polígono del proyecto o en los empalmes), mostrarla en el informe previo y pedir confirmación al usuario.
   - **D-F11-9 — tolerancias del art. 61 con usuarios existentes:**
     - aplicar las tolerancias por área (hasta el 10 % del área con ≥ 12 mca y hasta el 5 % con ≥ 10 mca, con la medida de área ya declarada en F27) también al impacto sobre usuarios existentes;
     - el dictamen explica el cálculo del área afectada.
   - **D-F11-10 — falsos positivos en nudos de empalme:** un nudo detrás de un empalme cerrado por diseño (sin servicio a propósito) no es un incumplimiento; se excluye o se marca como tal.
   - **Prueba de aceptación:** un caso sintético de corpus (no los archivos del usuario, que derivan de OSM) que reproduzca las cinco situaciones de Altos de las Acacias, con estos veredictos esperados:
     - diseño Z1 → aprobado;
     - Z1 con errores (diámetro de 50 mm y hidrante a 336 m) → rechazado por los arts. 63 y 71;
     - Z1 con refuerzo → aprobado;
     - Z4 hipotética con el proyecto a unos 4 mca → rechazado por el art. 61;
     - Z4 con refuerzo → aprobado.
2. **Usuarios, perfiles y aval (prioridad 2, MEDIA):**
   - **D-F11-11:** crear usuarios desde la plataforma (admin), con rol y contraseña inicial que se cambia al primer ingreso; hoy solo se puede por SQL (`GUION_DEMO_MINVIVIENDA.md:30-33`);
   - **D-F11-13:** desactivar y reactivar usuarios y perfiles profesionales desde la interfaz, conservando documentos firmados y bitácora;
   - **D-F11-12:** revocar el aval del conjunto de reglas (admin o el propio ingeniero), con motivo y bitácora. Desde la revocación, los dictámenes nuevos vuelven a decir "reglas sin aval profesional"; los firmados no cambian. Un perfil desactivado o con matrícula vencida deja de avalar los dictámenes nuevos;
   - la bitácora registra el intento de validarse a sí mismo y el motivo de cada firma fallida;
   - el reporte firmado dice "reporte", no "dictamen";
   - `/firma` muestra el identificador visible (`AUD-…`, `REP-…`), no el número secuencial.
3. **Despliegue, importación y rendimiento (prioridad 3):**
   - **G1 (MEDIA):** el compose de producción monta `grafana_data` (Grafana 10) en lugar de `grafana12_data` (`docker-compose.prod.yml:511` y `:561`; guía 5.9, `GUIA_BACKUP_RESTORE.md:299`), así que seguir la guía migra el volumen viejo; corregir compose y guía;
   - **D-F11-1 (MEDIA):** el informe previo cuenta 27 sectores en vez de 5, porque mezcla las etiquetas de sector de `[TAGS]` con las de sensores, tanques y la PTAP; detectar solo las de sector o dejar elegir cuáles son sectores;
   - **D-F11-3 (MEDIA):** la segunda vez, el cierre tarda lo mismo que en frío en el worker (13,2 y 13,3 s); no reutiliza la simulación base en una red recién importada;
   - **D-F11-2 (MEDIA):** pico de memoria al terminar una importación: la banda de confianza (unos 421 MB, 192 s) coincide con el dibujo de la red nueva; retrasarla o limitar su concurrencia y memoria;
   - workers con `--max-tasks-per-child` o un límite de memoria (retienen memoria: worker-auditoria 283 → 439 MB, worker-sim-interactivo 286 → 366 MB);
   - **ALTA — atribución del mapa tapada:** en `/mapa` la barra de tiempo inferior oculta "© OpenStreetMap contributors © CARTO", lo que incumple las licencias de OSM y CARTO (hallazgo de las capturas del 6-dic-2026; para la captura se movió con un estilo inyectado). La atribución debe verse siempre, en todas las pantallas con mapa y en los PDF con mapa;
   - **MEDIA — `/overview` se contradice:** dice "✓ Modelo calibrado" sin ninguna calibración aprobada, "Telemetría en línea" junto a "Sin datos de sensores" y "No hay alarmas sin reconocer" con el contador de alarmas en 1. Cada indicador debe salir del dato real o decir "Sin datos";
   - **BAJA — plan de visita:** puntos sugeridos a unos 10 m entre sí se superponen en el mapa (agrupar o separar), y "Por qué se mide" no debería citar auditorías anuladas o rechazadas por defectos ya corregidos;
   - **BAJA:**
     - `restore.sh` avisa si hay poca memoria libre y la guía dice cuánta pide;
     - la vista previa de `restore.sh` lista solo los volúmenes que reemplaza;
     - la guía cubre el salto directo F8 → F11 y recuerda `COMPOSE_PROJECT_NAME` en `build` y `up -d`;
     - el `init` no se vuelve a ejecutar en cada arranque;
     - la guía o el ADR 0015 explican cómo revisar el almacén;
     - el nombre de la red no se corta a 100 caracteres sin avisar;
     - una cota 0 en todos los nudos se señala con claridad;
     - confirmar si en `/watermain` no se ven las tuberías de la red y corregirlo.

**Queda para otras fases:**
- D-F11-4 (dos redes con el mismo nombre visible) → F13 (alta de redes sin colisiones; **resuelto en F13**);
- D-F11-5 (memoria del mapa al acercar con 5.000 nodos, ALTA) → F24a y F23;
- objetos huérfanos en el almacén tras restaurar → F20 (conciliación);
- requisitos mínimos de hardware con la tabla de RAM por servicio → F20;
- la base de datos sigue llamándose `bluemetrics` en instalaciones antiguas → F20.

**Hecho cuando:**
- un proyecto con válvulas en los empalmes se acopla y se audita;
- el caso sintético de las cinco variantes da los veredictos esperados;
- un admin crea, desactiva y reactiva usuarios desde la interfaz;
- un aval se revoca con motivo;
- el compose y la guía usan `grafana12_data`;
- CI en verde.

### F13. Renombre `municipio` → `red`, organizaciones y RLS
**Por qué:**
- `municipio_id` no representa un cliente: un municipio puede tener varias redes y un operador varios municipios;
- no existe aislamiento entre clientes: hoy solo `reportes.py:68` revisa la red del usuario, y de forma opcional.
- Escala aproximada: unas 1 100 apariciones en 118 archivos del backend y SQL y unas 160 en el frontend, en 17 tablas.

**Alcance:**
- **Migración de Alembic:**
  - `municipios` → `redes` y `municipio_id` → `red_id` en todas las tablas, vistas materializadas y vistas de teselas de Martin (`sql/011_tiles_views.sql`);
  - `audit_*` → `auditoria_*`;
  - nueva tabla `organizaciones` y `redes.organizacion_id`;
  - usuarios vinculados a una organización y, opcionalmente, a una lista de redes.
- **Row-Level Security de PostgreSQL** en todas las tablas con `red_id`. `get_db` hace `SET app.organizacion_id` según el usuario. En una instalación propia hay una sola organización y RLS es transparente: **mismo código para los dos modos**.
- **API:**
  - rutas y parámetros nuevos con `red`;
  - el parámetro `municipio` y la ruta `/municipios/` se aceptan como alias obsoletos durante una versión, con la cabecera `Deprecation`.
- **Frontend:** stores, hooks y tipos pasan a `red` (por ejemplo `useMunicipioActivoId` → `useRedActivaId`).
- **Tests:** un usuario de la organización A no ve ninguna fila de la organización B en ningún endpoint (test transversal).
- **Hazlo en pasos dentro de la fase:**
  1. esquema con vistas de compatibilidad;
  2. backend;
  3. frontend;
  4. retirar las vistas de compatibilidad.

  Es la fase más grande: si no cabe en un chat, divídela así y registra el avance en la sección 5.

- **Alta de redes con cualquier nombre, sin colisiones** (revisión del 24-nov-2026 sobre `src/api/routers/redes.py`):
  - hoy el código interno se deriva del nombre reemplazando todo lo que no sea `[a-zA-Z0-9_]` por `_`, así que "Cereté" da `ceret_`, y "Red Norte" y "Red-Norte" dan el mismo `red_norte`;
  - si el código ya existe, la API ofrece **reemplazar**, y confirmar sobrescribe **una red diferente** (riesgo de perder un modelo).

  Hay que corregir:
  - generar el código con transliteración (á→a, ñ→n) y, si choca con una red distinta, agregar un sufijo único en vez de ofrecer el reemplazo;
  - el reemplazo solo se ofrece cuando el usuario eligió **explícitamente** una red existente desde la interfaz, mostrando su nombre, nodos y fecha, con confirmación escrita;
  - el código es único **por organización**, no global; *(F13: se decidió lo contrario, ver la sección 5 y el ADR 0016: el **nombre visible** es único por organización y el **código** sigue único en la plataforma, porque es la clave técnica de rutas, cachés y tareas del beat; el usuario nunca lo escribe)*;
  - el almacenamiento (F11) usa el id de la red, no su nombre, así que renombrar una red no mueve archivos;
  - la población de la red se pide al darla de alta (sin ella, el Art. 61 queda "no evaluado") y se puede editar después;
  - tests con nombres con tildes, eñes, espacios, guiones, mayúsculas, nombres de más de 50 caracteres y dos redes con el mismo nombre en organizaciones distintas.

**Vigilar (hallazgo de F0.5):** al reabrir un proyecto en `/auditoria`, los hallazgos tardan unos 5–12 s en dibujarse en el mapa. El renombre y RLS no deben empeorarlo; medirlo antes y después.

**Hecho cuando:**
- `grep -ri municipio src/ frontend/blue360platform/src` solo devuelve los alias obsoletos documentados;
- el test de aislamiento está en verde.

### F29. Investigación integral de proyectos y tecnologías de código abierto (no es código)
El alcance, las reglas y los entregables están en la **sección 46 de `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`**: una sola fase, sin subfases, que no modifica el producto. Sus resultados se escriben en ese mismo documento y son entrada de F30.

### F30. Análisis y decisión: de gemelo digital a plataforma de IA para la gestión de acueductos (no es código)
**Por qué:** la dirección está decidida (sección 1.2), pero no el cómo. Hay dos propuestas sin validar: la del usuario del 8-dic y la de Grok y MCP del showcase. Antes de construir hace falta un análisis que diga qué construir, para quién, con qué arquitectura y en qué orden.

**Reglas:**
- no cambia el código de la plataforma;
- cada afirmación sobre industria, mercado, regulación o tecnología lleva fuente y fecha de consulta;
- lo estimado se rotula como estimación, y no se inventan cifras;
- parte de lo que la plataforma ya hace (secciones 2 y 5), de la sección 1.2, de la propuesta del 8-dic y de los resultados de F29.

**Alcance:**
1. **Industria:** qué automatizan de verdad los productos de referencia (Xylem, Idrica GoAigua, Bentley WaterSight, Autodesk Info360, Qatium, Aquasuite, TaKaDu, Siemens, AVEVA, Veolia, Suez), qué dejan al operador, cómo se venden y qué resultados publicados tienen.
2. **Mercado:**
   - Colombia: tipos de operador; indicadores de la SSPD (IANC, continuidad, presión, IRCA); metas de pérdidas de la CRA; SUI; planes departamentales de agua; piloto MinVivienda;
   - Latinoamérica y otros países;
   - qué pagaría un operador por resolver, quién decide la compra y con qué presupuesto;
   - validarlo con el ingeniero civil y, si es posible, con uno o dos operadores.
3. **"Administrar con IA":**
   - niveles de autonomía;
   - qué decisiones caben en cada nivel;
   - responsabilidad del ingeniero;
   - seguridad de infraestructura crítica (IEC 62443, separación entre TI y OT);
   - dónde queda siempre una persona.
4. **Tecnología:**
   - proveedores de modelos (Grok, Claude, GPT, Gemini o modelos abiertos locales): costo, latencia, soberanía y funcionamiento sin Internet;
   - herramientas tipadas, servidor MCP o API propia;
   - IA no generativa: pronóstico, optimización de bombeo y presiones, aprendizaje por refuerzo, modelos informados por la física;
   - SCADA (OPC UA, MQTT) y medición inteligente;
   - evaluación de agentes: uso de herramientas, latencia, manejo de contexto, fidelidad y seguridad.
5. **Arquitectura objetivo:** dos o tres opciones con costos y riesgos, una recomendación y su encaje con lo existente (FastAPI, Celery, PostGIS, almacén de objetos, RLS de F13 y los tres destinos de despliegue).
6. **Negocio:** precio, SaaS o servidor propio, diferenciación y riesgos; se cruza con las secciones de estrategia, convocatorias y lanzamiento de la propuesta del 8-dic.

**Entregables:**
- `docs/horizonte/ANALISIS_PLATAFORMA_IA.md`, con un resumen ejecutivo de una página;
- los ADR de las decisiones de arquitectura;
- el **plan replanteado**: definir F28 (o reemplazarla) con dependencias y criterios "Hecho cuando", y ajustar F14–F23 si hace falta;
- actualizar la sección 1.2 y, si cambia la dirección, el README y el showcase.

**Hecho cuando:** el usuario aprueba el análisis y el plan replanteado. Ninguna fase de agente empieza antes.

### F14. Pronóstico de demanda liviano
**Por qué:** PyTorch (~2 GB) carga N-HiTS para series que hoy son simuladas.

**Alcance:**
- **StatsForecast** (MSTL o AutoETS) como línea base y **LightGBM vía `mlforecast`** con variables de calendario, festivos de Colombia y clima si existe;
- nivel de sector o DMA, entrenado solo con mediciones reales;
- métricas honestas (MASE y WAPE sobre un periodo reservado), publicadas junto al pronóstico;
- N-HiTS queda como opción del worker ML (perfil `ml`) solo si mejora la métrica;
- para desarrollar y probar sin datos de un cliente, usar los datos de sensores publicados de **L-Town (BattLeDIM 2020)**, rotulados siempre como datos de referencia y nunca mostrados como datos de un cliente.

**Hecho cuando:** el pronóstico corre en la imagen de simulación sin PyTorch y muestra su error real.

### F15. Detección de fugas por residuo y caudal nocturno
**Banco de pruebas:** L-Town (BattLeDIM 2020) trae un año de presiones, caudales y lecturas de medidores con fugas conocidas; es el banco de pruebas de referencia para medir detección y falsas alarmas, rotulado como dato de referencia.

**Requiere:** telemetría real de caudal o presión.

**Alcance:**
- residuo entre el sensor y la predicción del gemelo a la misma hora, con CUSUM o EWMA;
- **caudal mínimo nocturno (MNF) por sector**, con tendencia;
- cruce con el balance hídrico (IANC);
- STUMPY queda solo como herramienta auxiliar sobre telemetría real;
- las alertas indican la evidencia que las sustenta.

**Hecho cuando:** una fuga simulada en un banco de pruebas con telemetría sintética **de test** se detecta, y en producción solo se usan datos reales.

### F16. Calibración de rugosidad por grupos
**Alcance:**
- además de los factores de demanda, calibrar el coeficiente C de Hazen-Williams por grupos (material, diámetro, década);
- mínimos cuadrados con límites y validación cruzada contra las mediciones de campo;
- informe de sensibilidad;
- revisar el umbral de MAE de 5 mca con el ingeniero civil.

**Hecho cuando:** sobre las lecturas de la campaña (F17), el candidato mejora el MAE frente a la calibración solo de demanda, y se reporta.

### F17. Validación con datos reales (no es código)
Lo que separa un buen código de un buen producto:
- **primer paso: conseguir el modelo real del operador** del piloto (o su catastro de redes en SIG) mediante convenio o acuerdo de confidencialidad. Según comunicados públicos de 2025 y 2026, el operador actual en Cereté es Aqualia. Con ese modelo se reemplaza la red de demostración;
- campaña de 15 a 30 manómetros en Cereté, usando F12;
- calibración con facturación real y aprobación manual (F6);
- reporte del MAE antes y después;
- confirmación formal de los parámetros de la migración `022` por el ingeniero civil contra el texto vigente de la Res. 0330 y la Res. 0799;
- ensayo cronometrado del guion de demostración.

**Hecho cuando:** hay nodos en N3 respaldados por lecturas reales y el MAE real está documentado.

### F18. Conector SCADA real (condicional)
Solo si se ofrecerá control o lectura en tiempo real:
- conector OPC UA o MQTT de solo lectura primero;
- la escritura con doble aprobación y bitácora;
- separación de red y requisitos de la IEC 62443.

Hasta entonces, el telecontrol se rotula como "orden registrada".

### F19. TimescaleDB (condicional)
Cuando entre telemetría a 1–5 minutos en varias redes:
- tablas *hypertable* con compresión;
- agregados continuos que reemplazan `telemetria_promedios` y su tarea cada 5 minutos.

Revisar la licencia para el caso SaaS.

### F20. Paquete de instalación en servidores del operador
**Por qué:** un operador (por ejemplo Aqualia o Veolia) instala en su propio centro de datos, muchas veces **sin salida a Internet** y con sus propias reglas de seguridad. El compose de F1 es la base, pero no es un producto instalable.

**Alcance:**
- **Requisitos documentados:** servidor o VM **Linux** (Ubuntu LTS o RHEL), Docker Engine, CPU, RAM y disco por tamaño de red, y puertos. Los servidores Windows se atienden con una VM Linux; no se da soporte a Docker sobre Windows Server.
  - **RAM (dato de F0.5):** el despliegue completo corrió en una VM de 8 CPU y 3,8 GiB, y el simulacro de restauración (dos despliegues a la vez, unos 6 GB libres según la guía) pasó justo. Recomendar **8 GB como mínimo** para producción con simulacros mensuales en la misma máquina, y 4 GB solo sin simulacro ni perfil `ml`. Medir el pico real con v9 antes de publicar la tabla.
  - **Puertos:** los de diagnóstico se publican solo en `127.0.0.1` y se cambian por variable (`PUERTO_*`, desde F4); Postgres no se publica.
- **Almacenamiento S3 local:** usar la fuente de MinIO, o la alternativa compatible con S3, que se elija en F11 (la imagen `minio/minio` ya no está en Docker Hub y `quay.io` pide autenticación; hallazgo de F0.5). El paquete sin Internet debe llevar esa imagen fijada por digest.
- **Instalación sin Internet:**
  - paquete con las imágenes (`docker save`) firmadas (cosign) y su lista de SHA-256;
  - mapa base local en **PMTiles** servido por Martin o Caddy;
  - script `instalar.sh` que verifica el paquete, crea el `.env` y levanta todo.
- **Actualización en sitio:** `actualizar.sh` hace un respaldo automático (F7), migra con Alembic (F9), cambia las imágenes y corre el humo. Si falla, vuelve a la versión anterior con la restauración documentada.
- **Autenticación corporativa opcional:** OIDC o SAML (Entra ID, Active Directory FS, Keycloak) mapeado a los roles de Aquality, conservando el login local como respaldo.
- **Operación:** guía de dimensionamiento, monitoreo (Flower y health de F3), rotación de logs y de secretos, y un procedimiento de soporte remoto que el cliente pueda autorizar o negar.
- **Una sola organización** (F13): RLS activo, pero transparente.
- **Licenciamiento o activación:** solo si el negocio lo pide; nunca debe bloquear la operación por falta de Internet.

**Hecho cuando:** en una VM Linux limpia y **sin Internet**, el paquete se instala, se actualiza a una versión nueva conservando los datos, y el humo, los E2E y una restauración pasan.

### F21a y F21b. Despliegue en nube pública (AWS y Azure) — fases finales
**Por qué:** escalar a muchas alcaldías o al Ministerio sin operar servidores propios, al estilo de Qatium o Info360.

**Decisión (del usuario, 4-dic-2026):** el proveedor **se decide al final**, cuando la plataforma esté lista, según el primer contrato y los requisitos de residencia de datos (Ley 1581 de 2012 y lineamientos de MinTIC).
- **F21a** despliega y prueba completo el proveedor elegido.
- **F21b** valida el segundo proveedor con las mismas imágenes y el mismo código, sin bifurcar nada.

La infraestructura como código se escribe con una estructura común y un módulo por proveedor desde F21a.

**Alcance:**
- **Infraestructura como código** (Terraform u OpenTofu), con entornos separados (pruebas y producción).
- **Almacenamiento:** S3 o Blob gestionado; para los entornos de prueba locales, la misma fuente de MinIO (o alternativa S3 con versión fijada) definida en F11/F20 (hallazgo de F0.5).
- **Servicios gestionados:**
  - PostgreSQL con PostGIS (Amazon RDS o Azure Database for PostgreSQL – Flexible Server);
  - Redis gestionado;
  - almacenamiento S3 o Blob con bloqueo de objetos (la implementación de F11);
  - contenedores en ECS Fargate o EKS (AWS), o Azure Container Apps o AKS.
  - Se empieza por la opción más simple (ECS o Container Apps) y Kubernetes solo si la escala lo exige.
- **Escalado de workers** por cola (simulación, auditoría y general) según la profundidad de la cola.
- **Multi-cliente** con RLS (F13): una organización por alcaldía u operador, y alta de clientes sin desplegar código.
- **Seguridad:** secretos en el gestor del proveedor (Secrets Manager o Key Vault), WAF, TLS gestionado, cifrado en reposo y respaldos gestionados más los de F7 hacia otra región o cuenta.
- **Observabilidad:** logs y métricas centralizados y alertas.
- **CI/CD** que construye, firma y despliega primero en pruebas y luego en producción, con aprobación manual.
- **Costos:** estimación por número de redes y alertas de presupuesto.

**Hecho cuando:**
- la plataforma corre en el proveedor elegido (F21a) y en el segundo (F21b), con dos organizaciones de prueba aisladas;
- el humo y los E2E pasan contra el dominio público;
- una restauración en otra región o cuenta reproduce un dictamen con la misma huella;
- el mismo código sigue instalándose sin Internet con el paquete de F20.

### F22. Cumplimiento colombiano
**Por qué:** el producto se venderá a operadores y entidades públicas de Colombia. Hoy no hay política de tratamiento de datos personales (Ley 1581 de 2012), ni pruebas de accesibilidad, y los reportes regulatorios son genéricos. Cada punto normativo debe confirmarse contra el texto vigente con un asesor (jurídico o del sector) antes de declararlo cumplido: el código no inventa obligaciones.

**Alcance:**
- **Datos personales (Ley 1581 de 2012 y sus decretos reglamentarios):**
  - inventario de los datos personales que guarda la plataforma: usuarios, IP en `bitacora_accesos`, nombres de contratistas, interventores y cuadrillas, lecturas con autor;
  - política de tratamiento y aviso de privacidad visibles en la interfaz;
  - finalidad y retención por tabla, con borrado o anonimización programados;
  - atención de derechos del titular (consultar, actualizar, suprimir) desde `admin`, registrada en la bitácora.
- **Accesibilidad:**
  - WCAG 2.1 AA verificada con axe en todos los E2E;
  - revisión de teclado y lector de pantalla en las pantallas principales.

  Confirmar qué exige hoy la normativa de MinTIC para entidades públicas (Resolución 1519 de 2020 y su actualización vigente).
- **Regulación del sector:**
  - indicadores y formatos que exigen la SSPD (SUI) y la CRA para pérdidas y calidad del servicio, a confirmar con el operador piloto, por ejemplo si el indicador vigente es el IANC o el IPUF;
  - el reporte regulatorio de `/reportes` produce ese formato con datos reales y "sin datos" donde falten;
  - el ingeniero civil confirma los parámetros de la Res. 0330 de 2017 y la Res. 0799 de 2021 ya cargados.
- **Localización:** festivos de Colombia (usados por F14), zona horaria `America/Bogota` en toda la interfaz y los reportes, formatos `es-CO`, y MAGNA-SIRGAS / EPSG:9377 como CRS por defecto.
- **Seguridad para entidades públicas:** documentar la alineación con el Modelo de Seguridad y Privacidad de la Información (MSPI) de MinTIC en lo que aplique a un proveedor.

**Hecho cuando:**
- la política y el aviso de privacidad están publicados en la interfaz y hay retención aplicada por tabla;
- axe no reporta violaciones AA en los E2E;
- el reporte regulatorio tiene el formato confirmado por el operador;
- cada punto normativo indica en el plan quién lo confirmó y contra qué texto.

### F23. Calidad continua y vanguardia
**Por qué:** que la calidad lograda se mantenga sola y que la plataforma esté al nivel de los productos líderes.

**Alcance:**
- **Observabilidad:**
  - logs estructurados en JSON con identificador de petición propagado de la API a las tareas de Celery;
  - métricas (latencia, errores, profundidad de colas, duración de simulaciones) y trazas con OpenTelemetry;
  - tableros en Grafana y alertas operativas.
- **Seguridad de la cadena de suministro:**
  - Dependabot o Renovate;
  - `pip-audit` y `npm audit` en CI;
  - escaneo de imágenes con Trivy;
  - SBOM de cada imagen;
  - imágenes firmadas (enlaza con F20).
- **Rendimiento y escala:**
  - pruebas de carga (k6 o Locust) de la API y los flujos clave;
  - red sintética grande (unos 50.000 nodos) para medir importación, simulación, teselas y mapa;
  - objetivos de tiempo documentados y vigilados en CI.
  - **memoria del navegador** en `/mapa`, `/watermain` y `/auditoria` con la red grande (pedido de la verificación de F27, paso 0A, punto 8): medirla con el `JSHeapUsedSize` de Chrome (CDP) en el E2E y vigilar que no crezca entre versiones;
  - el análisis de cierre en la red grande, con el objetivo de menos de 20 s del paso 0A de F27.
- **Cobertura:** umbral mínimo en CI para backend y frontend que solo puede subir.
- **Revisión de módulos heredados** que ninguna fase ha tocado (balance, calidad, telemetría, BI, KPIs, overview, alertas): llevarlos a la sección 1.5, con tests de su lógica.
- **Documentación de producto:** manual de usuario y manual de administración en español, y la API documentada en español para integradores.
- **Versionado y entregas:** versionado semántico, `CHANGELOG.md` mantenido y notas de versión en español.

**Hecho cuando:**
- un fallo en producción se puede seguir de punta a punta con un identificador;
- CI bloquea dependencias vulnerables y caídas de cobertura;
- existen las mediciones de carga con la red grande y sus objetivos;
- los módulos heredados cumplen la sección 1.5.

### F24. Lenguaje visual, animaciones y cartografía de la red
**Por qué (pedido del usuario, 24-nov-2026):** el diseño, el logo y los colores actuales le gustan y **se conservan**. Pero varios módulos (por ejemplo, telemetría) son solo texto, faltan animaciones (carga, transiciones, interacción), y el mapa (tuberías, nodos y demás) necesita un lenguaje visual propio. El objetivo es una interfaz **clara, funcional y técnica**, a la vanguardia, y que también funcione como **material comercial**.

**Por qué va después de F13:** F13 renombra hooks, tipos y textos en todo el frontend; rediseñar antes provocaría conflictos y trabajo doble. Las fases de analítica (F14–F16) ya construyen su interfaz con este lenguaje.

**Principios:**
- se conservan la paleta, la tipografía y el logo de `DESIGN.md`, y su regla de que el color solo marca estados anormales, con doble codificación ■/▲. La riqueza visual se logra con forma, iconografía, grosor, movimiento y visualización de datos, no con más colores;
- animación con propósito: cada animación comunica estado o continuidad, nunca decora. Duraciones y curvas definidas como *tokens*; respeta `prefers-reduced-motion`; no baja de 60 fps en el mapa con v9;
- **se parte del diseño actual, no se rediseña desde cero.** La fuente de verdad es la interfaz que hoy está en producción y `DESIGN.md`, no las skills de diseño: el usuario las probó antes y no produjeron buenos diseños. Las skills de `.agents/skills/` solo se usan, si acaso, como lista de comprobación (accesibilidad, estados vacíos) y **nunca** para cambiar el estilo, la composición o la paleta;
- **mejora incremental y aprobada:** antes de aplicar un cambio de forma general, se muestra al usuario con capturas de antes y después sobre una o dos pantallas, y solo se extiende al resto si lo aprueba. Lo que no apruebe se descarta;
- accesibilidad AA desde el diseño (contraste, foco visible, tamaños), que F22 luego verifica.

**F24a — Sistema visual y cartografía de la red:**
- **`DESIGN.md` ampliado:**
  - *tokens* de movimiento (duraciones y curvas), elevación y paleta de visualización de datos (neutra, con color solo para lo anormal);
  - estados de carga, vacío, error y éxito;
  - catálogo de componentes documentado.
- **Iconografía hidráulica propia:** unión, tanque, embalse, bomba, válvula (por tipo), hidrante, sensor y medidor, coherente con lucide y legible a escala de mapa.
- **Cartografía de la red:**
  - grosor de tubería según el diámetro;
  - estilo según material, edad o estado cuando el dato exista ("sin dato" si no);
  - **dirección y magnitud del flujo animadas**, a partir de la última simulación;
  - símbolo de nodo por tipo;
  - etiquetas y detalle según el zoom;
  - estados de pasar el cursor, selección y resaltado de rutas;
  - leyenda automática de lo visible;
  - transiciones de cámara suaves;
  - rendimiento medido con v9.
- **Capas existentes** con el lenguaje nuevo: confianza N0–N3, hallazgos de auditoría, cierres, visitas de campo, calibración.
- **Pedidos de la verificación de F27 (paso 0A, 5-dic-2026):**
  - símbolos propios para **válvulas** (por tipo: PRV, PSV, FCV, TCV, GPV, de cierre) e **hidrantes** (los nudos marcados en `[TAGS]`), hoy dibujados como círculos genéricos;
  - el polígono de la **zona del cierre** en `/watermain` (paso 0A, punto 6) y los **sectores** de `[TAGS]` (punto 7) con el lenguaje nuevo;
  - **memoria del navegador en `/mapa`:** medir de nuevo con v9 y la red grande sintética (ver la entrada de F27 en la sección 5) y no subirla: teselas con nivel de detalle por zoom, nada de GeoJSON completo de la red en memoria, y capas animadas que no dupliquen las fuentes.

**F24b — Módulos, animaciones y material comercial:**
- **Módulos de solo texto:**
  - telemetría con tarjetas de sensor, minigráficos y tendencias con su estado;
  - balance y calidad con gráficos técnicos claros;
  - resumen ejecutivo;
  - alertas agrupadas.
- **Animaciones:**
  - esqueletos de carga coherentes;
  - transiciones entre pantallas;
  - progreso real de las tareas largas (simulación, auditoría, calibración, reporte);
  - micro-interacciones al pasar el cursor y al pulsar;
  - confirmaciones de éxito y error;
  - una animación de marca discreta en la carga inicial.
- **Pruebas:**
  - regresión visual con capturas de Playwright de las pantallas clave;
  - axe sin violaciones AA;
  - medición de fps del mapa.
- **Material comercial:**
  - juego de capturas de alta calidad de cada módulo;
  - video corto de demostración (ya existe un script de grabación en el frontend);
  - guía breve de uso del logo y la marca;
  - alinear `frontend/aquality-landing/` (la página de presentación) con la marca y el lenguaje nuevos;
  - **README de raíz final con logo, capturas y video** (pedido del usuario, 5-dic-2026: "que se haga bien"). Es la portada del producto en `main` desde M2 y debe tener:
    - logo de Aquality (`docs/assets/aquality-logo.svg`), nombre y una frase de qué es: gemelo digital hidráulico para operadores y proyectistas en Colombia;
    - una captura grande de la plataforma y, si existe, el video corto o un GIF;
    - **funciones por módulo**, cada una con su captura real y dos o tres líneas de para qué sirve: mapa de la red, "Añadir red" (importación de cualquier `.inp` con informe previo), simulación y niveles de confianza N0–N3, auditoría normativa con dictamen (Res. 0330 de 2017 y 0799 de 2021), firma profesional del ingeniero, análisis de cierres en `/watermain`, calibración, plan de visitas de campo, mediciones, alertas, reportes regulatorios y lo que agreguen F11 y F13;
    - para quién es (operadores, consultores e interventores, entidades como MinVivienda) y la base normativa;
    - arquitectura resumida con el diagrama C4 de contenedores y enlace a `docs/arquitectura/`;
    - formas de instalación (servidor propio y nube) con enlaces a las guías, y requisitos mínimos;
    - stack y versiones, calidad (CI, pruebas, cobertura) con insignias;
    - licencia propietaria y avisos de terceros, sin datos de contacto mientras la empresa no esté constituida;
    - capturas solo con **redes de demostración rotuladas "red de demostración"** o redes públicas del corpus, nunca datos de un operador, y con la atribución visible del mapa base (© OpenStreetMap, © CARTO);
    - imágenes en `docs/assets/capturas/`, optimizadas (PNG o WebP) y con texto alternativo.

  Las capturas con mapa base real se toman en el PC del usuario o en un entorno con acceso a CARTO, en la verificación previa a M2 (ver sección 1.3): ese chat del PC deja las imágenes listas y el chat de la nube las integra en el README.

**Hecho cuando:**
- ningún módulo queda en solo texto;
- el mapa tiene simbología por tipo, diámetro y flujo;
- las animaciones están definidas por *tokens* y respetan el movimiento reducido;
- la regresión visual y axe pasan en CI;
- el README y la página de presentación muestran el producto real con su marca.

---

## 4. Lo que se conserva (no cambiar sin una razón nueva)

- PostgreSQL + PostGIS.
- Martin + MapLibre GL.
- WNTR con EPANET 2.2 en el backend.
- Celery + Redis con colas separadas.
- FastAPI síncrono con SQLAlchemy Core y `text()`.
- Next.js + React + TanStack Query + Zustand.
- ReportLab con SHA-256 y QR.
- Los principios de las semanas 1 a 4: confianza N0–N3, aprobación humana del modelo, "sin datos" honesto y auditoría aislada.

## 5. Registro de avance

Cada fase cerrada agrega una entrada aquí, la más reciente arriba, con este formato:

```
### FNN — fecha — rama — commit
- Hecho: …
- Verificación: pytest N/N, E2E N/N, lint/build OK, red_activa intacto.
- Pendiente o hallazgos: …
```

### F24d — 12-dic-2026 — `fase/F24d-pulido-m2` — ver la tabla
- **Partida:** `origin/verificacion/pc-m2b` (informe de la reverificación en el PC, defectos D-M2b-1 a D-M2b-7), sin cherry-pick ni merge de otras ramas. La PR #14 (F24c) se cierra sin fusionar; la PR nueva en borrador es solo para el CI. **Sin migraciones nuevas.**
- **Defectos corregidos, en el orden pedido (un commit por defecto):**
  - **D-M2b-3 (`218db91`), según el ADR 0017:** la tabla de impacto sobre usuarios existentes lista **primero y completos** los usuarios que cruzan un límite, agrupados por límite (15/12/10 mca, "Cruzan 10 mca: N usuarios"); el resto va ordenado por caída, paginado ("Ver 50 más" / "Ver todos"), sin el tope silencioso de 500. El "Aumento" de cada banda es el **área nueva** bajo el límite por el proyecto (≥ A y < B) y la **variación neta** (B − A) va en su propia columna. El dictamen lista todos los cruces y, del resto, los 60 de mayor caída diciendo cuántos son y dónde está el listado completo. Los resultados ya guardados de F24c se agrupan igual (se deriva de `cruza`). Prueba con 7 usuarios que cruzan 10 mca por 2 cm entre cientos con caídas mayores.
  - **D-M2b-1 (`ca281a7`):** el PDF del plan de visitas ya no falla con 38 motivos: las alertas se agrupan por tipo y origen con su conteo y la tabla parte una fila que no cabe en la página (`splitInRow`). Prueba con 50 motivos (sin el arreglo da `LayoutError`).
  - **D-M2b-4 (`d2a319f`):** el recálculo de confianza de la red de ~5.000 nudos se mide por etapas (`[CONFIANZA] … etapas (s)` en el log). El Monte Carlo usa el toolkit de EPANET sobre un `.inp` escrito una vez (unas 2,3 veces más rápido por muestra, banda igual a la de antes con diferencias < 1 mm), no se repite si la **huella** del modelo y los supuestos no cambió, cierra con las muestras hechas al pasar `CONFIANZA_PRESUPUESTO_S` (200 s, mínimo 10, declarado en los supuestos) y **confirma la transacción antes** de simular (ya no deja una transacción abierta que frene a la api). Va en la cola `simulacion_batch` (`worker-sim`, `cpu_shares: 256`): la api y la simulación interactiva tienen prioridad de CPU. Prueba de rendimiento `tests/test_f24d_rendimiento_confianza.py` (< 60 s aquí).
  - **D-M2b-2 (`b6ff1c3`):** los motivos de las visitas usan el nombre para personas de la alerta ("Presión baja", no `low_pressure`) y se agrupan igual en el panel, el enlace del técnico y el PDF.
  - **D-M2b-5 (`07301a4`):** la E2E 19b espera a que el mapa publique `dataset.aqFlujo` y a que las capas del flujo existan con la visibilidad de ese estado; sin esperas fijas.
  - **Lanzador con movimiento reducido (`c065318`):** la E2E intermitente "el lanzador abre sin animación" tenía dos causas: con movimiento reducido el primer cuadro de framer-motion todavía era opacidad 0 (la prueba miraba a los 40 ms) y `Ctrl K` podía llegar antes de la hidratación. Ahora, con movimiento reducido, `initial` es `false` (el primer cuadro ya es el final) y el botón marca `data-atajo="listo"` cuando el atajo escucha; la E2E espera esa marca y comprueba que no hay animaciones (`getAnimations`), sin reintentos ni tiempos fijos. Vitest con `useReducedMotion` simulado.
  - **D-M2b-7 (`8e540f5`):** el foco del login va usuario → contraseña → "Mostrar" → "Ingresar" ("Mostrar" va dentro del campo, después de la contraseña). Capturas de referencia `login-*` regeneradas en el contenedor de Playwright (las anteriores eran de antes de F24c y pasaban por el margen del 2 %).
  - **D-M2b-6 (`622aea1`):** la simulación base del cierre se guarda en el volumen **`cache_cierre`** del `worker-sim-interactivo`, con la versión de WNTR en la huella y poda a las 24 más recientes: tras recrear el contenedor el primer cierre la reutiliza si el modelo no cambió. Es seguro porque la huella incluye el `.inp`, los parámetros y el motor; si cambia cualquiera se recalcula.
  - **README (`56e5216`):** capturas WebP 01–08 del lenguaje visual F24 integradas con texto alternativo y explicación (en el mapa, la nota de las presiones bajas de 8–10 m.c.a. frente a la SSPD), sin los PNG que ya no se usaban, y "Estado del proyecto" en M2.
- **Pruebas nuevas:** `tests/test_f24d_impacto_tabla.py`, `test_f24d_visitas_motivos.py`, `test_f24d_rendimiento_confianza.py` (24 en total); Vitest de impacto, lanzador y login.
- **Verificación (local):**
  - **pytest completo: 1114 passed, 0 failed, 71 omitidas** (las mismas de F24c).
  - ruff, ruff format, mypy (161 archivos) y pre-commit (incluido gitleaks): OK.
  - Frontend: `npm run lint`, `npm run build` y Vitest (29 archivos, 115 pruebas): OK.
  - **E2E, la suite completa dos veces seguidas sobre la misma base, en el contenedor de Playwright y sin reintentos: 41/41 y 41/41** (incluye axe WCAG 2.2 AA sin violaciones en el login, las pantallas con sesión y el lanzador, en ambos temas, y la regresión visual con las referencias del login regeneradas).
  - **`red_activa.inp`:** SHA-256 de las 5 redes igual al del inicio de la fase. Documentos firmados y el informe de la reverificación sin cambios.
- **No verificado aquí (dicho explícitamente):** los tiempos del recálculo de confianza, del cierre en frío tras actualizar y de la api durante el Monte Carlo **en el PC** con la red de 4.981 nudos; las auditorías reales de Altos de las Acacias; la imagen de producción construida (se verificó el compose por prueba); Martin de la imagen (aquí el binario 1.16.1).
- **Para la verificación M2 en el PC:**
  1. Actualizar a esta rama: el `init` no tiene migraciones nuevas; el compose crea el volumen `cache_cierre`.
  2. Recalcular la confianza de la red de 5.000 nudos y anotar las etapas del log; la api debe responder durante el cálculo.
  3. Cierre en frío tras `up -d` (segundo cierre de la misma red tras recrear el worker): debe reutilizar la base.
  4. PDF del plan de visitas con muchas alertas; auditoría Z1/Z4 mirando la tabla de impacto.
  5. **Volver a tomar la captura `04-auditoria`** después de M2: la tabla de impacto cambió de forma visible (grupos de cruces primero y columnas "Aumento (área nueva)" y "Variación neta"). Conviene retomar también `02-anadir-red`, que aún muestra "Sistema detectado" repetido (corregido en F24c).
  6. Sigue pendiente **revocar el token de GitHub** del historial (ver F24c).

### F24c — 12-dic-2026 — `fase/F24c-correcciones-m2` — `92dd24c`
- **Partida:** `origin/verificacion/pc-m2` (informe de la verificación en el PC previa a M2, `docs/verificaciones/2026-12-12-m2/`), sin cherry-pick ni merge de otras ramas. La PR #13 (F24b) se cierra sin fusionar; la PR nueva en borrador es solo para el CI.
- **Defectos corregidos, en el orden pedido:**
  - **D-M2-1 (ALTA, `1d7dd0b`):** la revisión `0016` recortaba el nombre repetido a 190 caracteres antes de agregar " (n)", pero `redes.nombre` es `varchar(100)`: con dos redes de 99 caracteres la actualización F11 → F24b fallaba. Ahora recorta según el largo real de la columna; para nombres cortos el resultado es idéntico, así que una base que ya pasó `0016` no cambia. Prueba con el caso exacto del informe.
  - **D-M2-6 (ALTA, `191cb7a`):** los nudos de empalme confirmados sin demanda y las uniones sin demanda que solo se alimentan por la red existente o por un tanque son **frontera del proyecto**: no se evalúan como usuarios (presión estática, QMH, incendio) y se informan aparte (escenario `frontera_proyecto`, con su presión en QMH). Un empalme con demanda sigue siendo usuario.
  - **D-M2-5 (ALTA, `956d25d`, `9818b76`), con el criterio técnico del ingeniero civil revisor aprobado por el usuario (ADR 0017):**
    1. el art. 61 se aplica **literal** a los nudos de consumo del proyecto en la hora de máxima demanda, con sus tolerancias por área; si falta la población del sistema existente, el informe previo lo dice ("por confirmar", advertencia) y no se inventa;
    2. sobre los usuarios existentes se calcula el **impacto incremental A/B** (sin y con el proyecto) por usuario, con clases de caída editables (0,05/0,10/0,30 m), los cruces de un límite siempre marcados, el aumento de área por banda y el **déficit preexistente aparte** (no se le atribuye al proyecto);
    3. **RECHAZADO** solo si el proyecto incumple el art. 61 o deja usuarios existentes bajo el límite absoluto con una caída de clase de revisión; si no, APROBADO CON OBSERVACIONES con el detalle;
    4. **excepción justificada** del ingeniero firmante (`POST /proyectos/{pid}/auditorias/{run_id}/excepcion`), con bitácora y un dictamen nuevo que la cita; no cambia el veredicto técnico;
    5. los requisitos **normativos** solo los cambia el administrador con fuente y justificación; las clases técnicas las edita el ingeniero;
    6. revisión `0019_impacto_incremental_empalme` (reglas técnicas, `EMPALME_DELTA_MAX` inactiva, columnas de la excepción), vista "Impacto sobre usuarios existentes" en `/auditoria` y corpus sintético con una variante por rama del veredicto. La regla a proteger se lee con `ServicioNormativo` (prueba de F5: un solo lector).
  - **D-M2-7 (MEDIA, `2c537b9`):** el cierre en frío de la red de 4.981 nudos tardaba 26,6 s porque WNTR importa Matplotlib y la primera importación construía la caché de fuentes. El worker se **precalienta** al arrancar (`worker_init`: Matplotlib, pandas, WNTR, el servicio de cierre y una simulación mínima; `CELERY_PRECALENTAR=0` lo apaga) y la tarea guarda su desglose en `resultado.simulacion.segundos_tarea` (copia del modelo, cola y arranque, motor, ubicación, total), también en el log. `/tareas` devuelve el resultado de la base cuando la tarea ya está `COMPLETED`. Aquí, en frío y en un proceso nuevo: unos 6 s. Prueba de rendimiento `tests/test_f24c_rendimiento_cierre.py` (< 20 s en frío).
  - **D-M2-9 (MEDIA, `061f299`):** "Presión baja" es **■ alarma en todas partes** (decisión ya propuesta en F24b): la simulación la guarda `critical` (`SEVERIDAD_PRESION`), la revisión `0020_presion_baja_alarma` corrige las alertas activas, `/overview` la agrupa como ■ y el grupo dice "N nodos" con el mismo conteo que el mapa.
  - **D-M2-2 (MEDIA, `c4767a4`):** la caché de fuentes de Matplotlib se construye **en la imagen** (`MPLCONFIGDIR=/app/.config/matplotlib`, como `appuser`), y los healthchecks de la api (180 s) y de los workers (120 s) tienen `start_period` suficiente para el primer `up -d` tras actualizar.
  - **D-M2-3 y D-M2-4 (MEDIA, `c5f181b`):** una sola navegación al login (`irAlLogin`), el usuario empieza vacío, el formulario marca `data-hidratado` y los E2E (`e2e/apoyo/login.ts`) esperan la hidratación y comprueban lo escrito antes de enviar; `video/demo.spec.ts` igual.
  - **D-M2-12 (MEDIA, `282f814`):** el flujo avanza a pasos fijos de 100 ms con todas las clases en el mismo paso: el mapa se redibuja como mucho 10 veces por segundo en lugar de unas 26; se conserva la degradación automática a flechas fijas. **Modo medición:** `localStorage["aq-flujo-medir"]="1"` mantiene la animación y publica los fps en `dataset.aqFlujoFps`. Mediciones en `docs/verificaciones/f24c-fps-mapa.md`: con GL por software (sin GPU) cualquier redibujo cuesta 60–100 ms, los ■ pesan poco en v9 y cerca de un 30 % en la red de 5.000; `fadeDuration: 0` y sacar los nudos del índice de colisiones no mejoraron nada medible y se descartaron. **La medición que decide es la del PC con GPU.**
  - **D-M2-10 (BAJA, `79ee210`):** las órdenes de telecontrol que quedan en "SIMULANDO" vencen solas (la limpieza periódica las rechaza pasado el doble del límite de `simular_antes_de_operar`, 360 s, con el motivo "Venció…; vuelva a solicitarla") y se pueden cancelar desde la lista con confirmación.
  - **D-M2-8 (BAJA, `facd03c`):** "Sistema detectado" sale una sola vez en el informe previo de "Añadir red".
  - **D-M2-11 (BAJA, `4e7c9b9`):** las alertas muestran su nombre para personas ("Desviación entre telemetría y modelo") en `/overview`, la cinta de eventos, la cola de alarmas y el mapa; el estado del gemelo distingue sensores reales de telemetría de prueba.
  - **Confirmaciones (`a1c26e8`):** "Desactivar usuario" y "Quitar punto" de un plan piden confirmación.
- **CI y secretos (`93dabfd`):** `concurrency` por rama con `cancel-in-progress: true` (los trabajos no cambian); el trabajo de seguridad usa **gitleaks 8.30.1 descargado y verificado por SHA-256** (sin la acción de terceros), revisa el árbol y los commits de la PR y bloquea el resumen si falla; `.gitleaks.toml` (reglas por defecto, rutas generadas y la clave de ejemplo del RFC 6455) y `.gitleaksignore` como línea base de los falsos positivos conocidos. pre-commit ya tenía gitleaks 8.30.1. **Hallazgo:** en el historial queda un token real de GitHub en `docs/archive/agents/mcp_servers_template.json` (agregado en `b5eee99`, borrado en `4c576fe`); no se puso en la línea base a propósito: **hay que revocarlo en GitHub** (reescribir el historial no basta si ya se publicó).
- **Pruebas nuevas:** `tests/test_f24c_impacto.py` (20), `test_f24c_presion_baja.py`, `test_f24c_rendimiento_cierre.py`, `test_f24c_ci.py`, la de `0016` con nombres de 99 caracteres, las de frontera del proyecto y del vencimiento de órdenes; Vitest de `irAlLogin`, login, alertas, impacto, telemetría y flujo.
- **Verificación (local):**
  - **pytest completo: 1090 passed, 0 failed, 71 omitidas** (corpus público no descargado, S3 y Azure reales). Las 3 de restauración pasan con el cliente `pg_dump` 18 del contenedor de PostgreSQL 18 (el del sistema es el 16).
  - ruff, ruff format, mypy (161 archivos) y pre-commit (incluido gitleaks): OK.
  - Frontend: `npm run lint`, `npm run build` y Vitest (29 archivos, 111 pruebas): OK.
  - **E2E, la suite completa dos veces seguidas sobre la misma base, en el contenedor de Playwright y sin reintentos: **41/41 y 41/41** (incluye axe WCAG 2.2 AA sin violaciones en las 19 pantallas, el login y el lanzador, y la regresión visual)**.
  - **`red_activa.inp`:** SHA-256 de las 5 redes igual a la referencia del inicio de la fase. Documentos firmados del repositorio y el informe de la verificación sin cambios.
  - **CI (PR #14, borrador, en `24d6d3e`): los 8 trabajos en verde** (backend con Redis y con Valkey, frontend, pre-commit, seguridad con gitleaks, producción, E2E y resumen). El de Redis falló la primera vez antes de correr nada, porque `apt-get` del runner recibió un 403 de `packages.microsoft.com`; se volvió a lanzar solo ese trabajo y pasó. La PR #13 (F24b) quedó cerrada sin fusionar.
- **Hallazgos al verificar, corregidos (`92dd24c`):** la E2E de telecontrol tomaba el "Cancelar" nuevo de la lista de órdenes en lugar del de los resultados; la captura de referencia `mapa-dark` del repositorio se había tomado con la tipografía de reserva (la del tema claro ya tenía Atkinson Hyperlegible) y se regeneró en el contenedor.
- **No verificado aquí (dicho explícitamente):** las cinco auditorías de Altos de las Acacias (solo en el PC, con las redes reales); el tiempo del cierre en el PC; los fps con GPU; el login y la captura `04-auditoria` en el PC; la imagen de producción construida (se verificó el Dockerfile y el compose por prueba, no se construyó aquí); el mapa base real de CARTO; Martin de la imagen (aquí el binario 1.16.1).
- **Reverificación en el PC (lista corta, en este orden):**
  1. **Actualizar** la instalación del PC a esta rama: el `init` aplica `0016` (si faltaba), `0019` y `0020` sin reintentos; el primer `up -d` queda `healthy` sin repetirlo.
  2. **Las cinco auditorías de Altos de las Acacias** sobre `cerete_demo_v10`, con sus válvulas. Resultados esperados con el criterio aprobado:
     - Z1 diseño: **APROBADO CON OBSERVACIONES**;
     - Z1 con errores: **RECHAZADO**;
     - Z1 con refuerzo: **APROBADO CON OBSERVACIONES**;
     - Z4 hipotética: **RECHAZADO**;
     - Z4 con refuerzo: **RECHAZADO**, salvo excepción justificada del ingeniero firmante (queda en la bitácora y en un dictamen nuevo; el veredicto técnico no cambia).
     Si alguna sale distinta, anotar la variante, el veredicto y los hallazgos del dictamen.
  3. **Cierre** en la red de 4.981 nudos con el worker recién arrancado: < 20 s; anotar `segundos_tarea` del resultado o del log del worker.
  4. **fps** en Chrome con GPU, v9 y la red de 5.000, un minuto en `/mapa`: `dataset.aqFlujo` = `animado`; con `localStorage["aq-flujo-medir"]="1"`, anotar `dataset.aqFlujoFps` con y sin la capa de nodos (`docs/verificaciones/f24c-fps-mapa.md`). Si sigue `flechas-equipo-lento`, decidir flechas fijas para todos.
  5. **Login:** la pantalla abre con el usuario vacío, entra a la primera y `e2e/contenedor.sh` pasa completo dos veces seguidas.
  6. **Captura `04-auditoria`** con un proyecto acoplado que muestre el impacto sobre usuarios existentes.
  7. **Revocar el token de GitHub** que aparece en el historial (ver CI y secretos).

### F24b — 11-dic-2026 — `fase/F24b-modulos-animaciones` — `8d09a14`
- **Partida:** `def87bc` de `fase/F24a-sistema-visual-cartografia`, sin cherry-pick ni merge de otras ramas. Única excepción, pedida por el usuario: se fusionaron (`git merge`, sin rebase ni push forzado) sus 9 commits del 8-dic en esta misma rama remota, que solo agregan `docs/proximos-pasos/PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`. Ese documento no se tocó: se revisa después de M2. La PR #12 (F24a) se cierra sin fusionar; la #13 es el borrador nuevo solo para el CI.
- **Forma de trabajo:** prototipo con capturas de antes y después y videos, y 11 propuestas. El usuario aprobó las 11. Para la 7 pidió grabar las etapas del reporte con una consulta lenta simulada (se hizo con un worker temporal fuera del repositorio). Para la 11 pidió el atajo `Ctrl K` discreto **dentro** del lanzador abierto y que la transición no salte si Next tarda. Se conservan la paleta, la tipografía, el logo y la regla ■/▲.
  1. **Telemetría** (`/telemetria`, módulo nuevo): una tarjeta por sensor con valor, tendencia por hora, estado y serie de 24 h sobre la banda normal; los tramos fuera de banda llevan ■ (bajo) o ▲ (sobre) y texto. Solo lee `telemetria_promedios`. **Sin lecturas dice "Sin datos de sensores" y no dibuja nada simulado.**
  2. **Balance:** IANC con su banda hasta el 30 % (SSPD), consumo frente a pérdida en neutro (la pérdida va en rojo solo por encima del 30 %), tendencia con el límite y tabla por sector, rotulado "estimación desde la simulación".
  3. **Calidad:** cloro mínimo, edad máxima y nudos fuera de banda, dos histogramas con su banda y tabla filtrable, rotulado "simulación, no laboratorio". **Corrección del backend:** la simulación de calidad daba cloro y edad 0 en todos los nudos; ahora simula 72 h con la dosis solo en los embalses.
  4. **Centro de operaciones (`/overview`):** presión mínima de la red por hora con la media y la banda, y demanda en 24 h, ambas rotuladas "simulación · últimas 24 h".
  5. **Alertas agrupadas** por tipo y origen ("Presión baja × 37") con ■/▲, tiempo, nudos y "Ver en el mapa". De paso: balance y calidad ya respetan la red elegida.
  6. **Esqueletos y entrada suave** (respiración de opacidad y 4 px), en lugar de `animate-pulse` y giradores.
  7. **Progreso real de las tareas largas** (`8f750c8`): reporte, cierres y calibración publican etapa y porcentaje (`informar()`), con barra accesible. La auditoría sigue con su progreso por escenario de antes.
  8. **Confirmaciones:** éxito con un visto que se traza una vez, sin verde; error ■ y advertencia ▲. **Corrección:** el `<Toaster>` no estaba montado, así que ningún aviso se veía en toda la plataforma (`0beb1cb`).
  9. **Marca al cargar la sesión:** las facetas de la gota aparecen una vez, en gris.
  10. **Microinteracciones:** se hunde 1 px al pulsar; las tarjetas con acción suben un nivel de superficie. Indicador de actividad común (`Ocupado`) en lugar de giradores, y gráficas con los tokens del tema (`useColoresTema`), sin colores fijos (`f303037`).
  11. **Barra superior con lanzador de módulos** (`da65d81`, `f303037`): en reposo, logo · red · el módulo actual como pastilla azul · alarmas · reloj · cuenta. La pastilla o `Ctrl+K` abre los módulos agrupados (Operación, Campo, Modelo, Gestión y Administración según el rol), con entrada escalonada y transición de elemento compartido (`layoutId` de framer-motion, ya dependencia). Menú ARIA con flechas, `Inicio`/`Fin`, foco atrapado y `Esc`; las alarmas no se ocultan nunca. `Ctrl K` aparece en el pie del lanzador abierto ("abre y cierra · flechas · Esc"). Si Next tarda, la pastilla ya dice el módulo nuevo y la barra lleva `aria-busy` y una línea indeterminada hasta que la pantalla está lista (verificado retrasando el RSC 2,5 s). La excepción del azul quedó en `DESIGN.md`.
  - **Corrección pedida:** el rótulo de carga del mapa se centra fuera del panel del módulo.
- **Telemetría de prueba en lugar de datos ficticios en la base** (`401dad0`): `scripts/sembrar_telemetria_prueba.py` siembra 24 h de promedios **ficticios** marcados con `muestras = -1` (se borran con `--limpiar` sin tocar lecturas reales) y se niega a correr con `APP_ENV=production`. Lo usan la E2E, la regresión visual, las capturas y el CI.
- **Pendientes de F24a, en el orden pedido:**
  1. **Firma E2E repetible** (`70640eb`): cada corrida crea su propia ingeniera ficticia por la API (usuario, clave y matrícula `PRUEBA-E2E-…` únicos); solo hace falta la cuenta admin local.
  2. **Aval repetible:** la prueba del aval usa otra ingeniera ficticia con perfil validado; avala (200) y revoca, sin depender de `firma.spec`.
  3. **`/watermain` sin el GeoJSON de toda la red** (`cd3e74d`, revisión `0018_teselas_todas_tuberias`, reversible): la red se dibuja con teselas (`todas=1` entrega todas las tuberías por debajo de la z13); la lista de tuberías viaja sin geometría (4,6 KB en Cereté) y solo se pide la geometría de la tubería elegida y de las cerradas (309 B).
  4. **Resto de F24a, no hecho** (no cupo; sigue pendiente): estilo de tubería por material, edad o estado; resaltado de rutas aguas arriba y abajo; vuelo de cámara al activo desde las listas; densidad de válvulas de cierre de la red sintética desde z17.
- **Pruebas nuevas:**
  - `tests/test_f24b_modulos.py` (telemetría, "Sin datos de sensores", series rotuladas, progreso, calidad sin ceros, `/watermain` sin GeoJSON completo y tesela `todas=1`); Vitest de gráficas, alertas agrupadas, progreso, lanzador y renovación de sesión.
  - **E2E:** `modulos.spec.ts` (lanzador con teclado y movimiento reducido; telemetría con y sin datos), `accesibilidad.spec.ts` (**axe WCAG 2.2 AA en las 19 pantallas con sesión, el login y el lanzador abierto, en tema oscuro y claro**), `visual.spec.ts` (regresión visual: login, telemetría, lanzador, mapa y reportes en los dos temas, con lo variable enmascarado) y las de E2E existentes adaptadas al lanzador.
  - **Contenedor de Playwright** (`e2e/contenedor.sh`): la suite corre en `mcr.microsoft.com/playwright:v1.60.0-noble` fijado por digest, igual en local y en el CI, para que las capturas de referencia coincidan.
  - **CI:** trabajo nuevo **E2E (Playwright, axe AA y regresión visual)** en `ubuntu-24.04` (Playwright 1.60 no tiene Chromium para ubuntu 26.04) con PostGIS, Valkey, Martin 1.16.1 por digest, API, Celery y `next start`; claves aleatorias de la ejecución; una ingeniera ficticia creada por la API; **la suite completa corre dos veces seguidas sobre la misma base**.
- **Hallazgos al verificar, corregidos:**
  - **Sesión perdida al navegar durante la renovación** (`7f01b52`, defecto real): si la página navegaba con el `POST /auth/refresh` en vuelo, el navegador lo abortaba; el servidor ya había rotado el refresh, la cookie nueva no llegaba y el intento siguiente presentaba el refresh usado, que el servidor toma por robo y **revoca la sesión**. Con el Chromium del CI pasaba siempre (E2E 11 y 19). La renovación usa ahora `fetch` con `keepalive`; la detección de reutilización del servidor no se tocó.
  - Contraste: `fg-subtle` claro de `#646C75` a `#5C646C` (4,89:1); "CER" de telecontrol y "Cerrado" de las modificaciones dejaron el rojo (no son estados); etiquetas de formulario y botones de filtro con nombre accesible; el historial de telecontrol con desplazamiento es alcanzable con el teclado; "Revertir" dejó el ámbar.
  - CI: pruebas de F6 y F12 que buscaban los enlaces en `TopBar.tsx` verifican ahora el catálogo `modulos.ts` y que la barra usa el lanzador; finales de línea de `ForecastChart.tsx`.
- **Material comercial:**
  - **Guía de marca y logo:** `docs/marca/GUIA_DE_MARCA.md` con los símbolos SVG (reposo y color, sobre oscuro y claro).
  - **Capturas** en `docs/assets/capturas/f24b/` (WebP, red de demostración y telemetría de prueba rotulada).
  - **Video:** guion y script de grabación (`playwright.video.config.ts`, `video/demo.spec.ts`, credenciales solo por entorno) en `docs/marca/video-demo/`; se graba en el PC. Reemplaza `scripts/record-investor-demo.ts`, que ya no correspondía a la interfaz.
  - **README de raíz final:** capturas F24b, módulos nuevos (centro de operaciones, lanzador, telemetría), insignias de CI, E2E y axe, E2E en contenedor y video, guía de marca, y el aviso de que las capturas con mapa se reemplazan en el PC.
  - **Landing (`frontend/aquality-landing`): no se alineó.** Por decisión del usuario del 8-dic-2026 (sección 44 de `PROPUESTA_PRODUCTO_AGENTICO_POST_M2.md`) es un legado desechable que no se corrige: la web comercial nueva se hará desde cero. La guía de marca y el README lo dicen.
- **Verificación (local):**
  - **pytest completo: 1053 passed, 0 failed, 0 errores, 72 omitidas** (el corpus público de redes no está descargado aquí, y S3 y Azure reales). Las 3 de restauración con `pg_dump` pasaron con el cliente 18 tomado del contenedor de PostgreSQL 18 (el del sistema es el 16). Las 5 de aval, que en F24a fallaban sobre una base donde ya había corrido la E2E, pasan: su limpieza borra antes las revocaciones (`8d09a14`).
  - ruff, ruff format, mypy (158 archivos) y pre-commit: OK.
  - Frontend: tsc, `npm run lint`, `npm run build` y Vitest (25 archivos, 99 pruebas): OK.
  - **E2E, la suite completa dos veces seguidas sobre la misma base, en el contenedor de Playwright y sin reintentos: 41/41 y 41/41.** Antes de esas dos corridas se repitieron aparte las de sesión (3 × 3) y la regresión visual (2 de 2).
  - **`red_activa.inp`:** SHA-256 de las 5 redes igual a la referencia del inicio de la fase.
  - **CI (PR #13):** en `7f01b52` corrieron los 7 trabajos: backend con Redis y con Valkey, frontend, pre-commit, seguridad y producción (imágenes, compose y humo) en verde; el E2E pasó 39/41 en el contenedor y fallaron solo las dos capturas de Reportes, por el alto de la lista (corregido en `72954d9` y verificado aquí). **Desde `72954d9` GitHub no arranca ningún trabajo:** "recent account payments have failed or your spending limit needs to be increased". Es la facturación de la cuenta, no el código; cuando el usuario la resuelva, hay que volver a correr el CI de la PR #13 y, si queda en verde, marcar F24 como `hecha`.
- **"Hecho cuando" de F24:**
  - ningún módulo queda en solo texto: **cumplido** (telemetría, balance, calidad, centro de operaciones y alertas con gráficas; sin datos, "Sin datos de sensores");
  - el mapa tiene simbología por tipo, diámetro y flujo: **cumplido en F24a**;
  - animaciones definidas por tokens y con movimiento reducido: **cumplido** (E2E de movimiento reducido);
  - regresión visual y axe pasan en CI: **pendiente de confirmar**. Pasan en local con el mismo contenedor que usa el CI, y en el CI pasaron axe (las 4 pruebas) y 8 de las 10 capturas antes de la corrección de Reportes. El CI siguiente no arrancó por la facturación de GitHub;
  - el README y la página de presentación muestran el producto real con su marca: **README cumplido**, con las capturas de mapa por reemplazar en el PC; **la página de presentación queda fuera por la decisión del usuario del 8-dic** (se rehace desde cero).
- **No verificado aquí (dicho explícitamente):** el mapa base real de CARTO (las pruebas y capturas usan un fondo liso); Martin 1.16.1 de la imagen (aquí Martin 1.14.0 compilado, con la misma configuración; el CI sí usa la imagen 1.16.1); los 60 fps del flujo con GPU; el QR de dictámenes firmados desde un teléfono; el video; `worker-ml`/PyTorch; S3 y Azure reales.
- **Hallazgos sin corregir:**
  - **Severidad de "Presión baja" inconsistente:** el centro de operaciones la agrupa como ▲ advertencia (la severidad que guarda la alerta en la base) y el mapa y la barra superior marcan ■ alarma a los nudos bajo la mínima de la Res. 0330 (art. 61). Unificar el criterio es una decisión de producto: se propone que una presión bajo la mínima normativa sea siempre ■.
  - La auditoría muestra su progreso por escenario, no por etapas como reporte, cierre y calibración.
- **Verificación en el PC previa a M2 (lista exacta, en este orden):**
  1. **Actualizar desde F27b/F8 con datos:** sobre la instalación del PC con sus datos, desplegar esta rama; el `init` debe aplicar `0017` y `0018` sin reintentos y conservar redes, dictámenes y reportes. Humo y `e2e/contenedor.sh` en verde.
  2. **QR de un dictamen firmado:** firmar uno con el perfil validado y abrir su QR desde un teléfono (verificación pública `valido`, nombre y matrícula).
  3. **Auditoría de Altos de las Acacias original:** auditar las cinco variantes originales, **con sus válvulas**, sobre `cerete_demo_v10`, y comparar los veredictos con los esperados de F27b; de paso, avalar la versión nueva de las reglas si sigue pendiente.
  4. **Flujo a 60 fps:** en `/mapa` con v9, tras un minuto de uso, `document.documentElement.dataset.aqFlujo` debe decir `animado`. Si dice `flechas-equipo-lento`, decidir si se dejan flechas fijas para todos (alternativa ya aprobada).
  5. **Capturas del README con el mapa base real** (tema oscuro, 1440×900 a 2×, WebP, red de demostración rotulada y atribución visible), en `docs/assets/capturas/`: `01-mapa` (v9 con presión, ■ y la leyenda), `03-cierre` (zona de cierre en `/watermain`), `04-auditoria` (proyecto acoplado con hallazgos), `02-anadir-red` (informe previo), `07-visitas` (plan con puntos) y `08-calibracion`; además una de `/telemetria` y del lanzador abierto sobre el mapa real. El chat de la nube las integra en el README.
  6. **Grabar el video** con `docs/marca/video-demo/README.md` y revisarlo completo.
  7. **Quitar el override de Grafana:** levantar la pila sin `~/aquality-verificacion/f11/compose.f11-grafana12.yml` (ver la entrada de F27) y confirmar que Grafana arranca sano con el compose de producción solo.
  8. **Medir cierres e importación:** tiempo de "Analizar un cierre" en v9 (meta de unos 15 s en 5.000 nodos) y de "Añadir red" con el `.inp` más grande del usuario, en el PC.

### F24a — 7-dic-2026 — `fase/F24a-sistema-visual-cartografia` — `def87bc`
- **Partida:** `3f4992d` de `fase/F13-organizaciones-rls`, sin otras ramas. Un commit por bloque. La PR #11 (F13) se cierra sin fusionar: su contenido viaja en esta rama.
- **Forma de trabajo:** prototipo sobre `/mapa` y `/watermain` con capturas de antes y después y ocho propuestas. El usuario aprobó 1, 2, 4, 5, 6, 7 y 8, y la 3 con condiciones. Solo se extendió lo aprobado. Las skills de diseño no se usaron para el estilo; se conservan la paleta, la tipografía, el logo y la regla ■/▲.
  1. **Iconos hidráulicos propios** (`cea06ef`): unión, tanque, embalse, bomba, hidrante, sensor, medidor y válvulas por tipo (cierre, PRV, PSV, PBV, FCV, TCV, GPV y genérica, cada una con su variante cerrada). Son SDF para el mapa y tienen un gemelo SVG (`IconoHidraulico`) para la interfaz.
  2. **Grosor continuo por diámetro**; sin diámetro, trazo fino (no se inventa).
  3. **Flujo animado** (aprobado con condiciones: ≥ 60 fps con v9 y memoria que no crece). Raya clara en el sentido del caudal medio de la última simulación, en tres velocidades, desde z14. Se hace con 6 fases de `line-dasharray` en capas que comparten geometría, alternando `line-opacity`: cambiar el dasharray recargaba todas las teselas en MapLibre 5. Con movimiento reducido o si el equipo no sostiene 50 fps (dos ventanas seguidas de 2 s), pasa a **flechas fijas**.
  4. **Símbolo por tipo de nudo** desde `[TAGS]` (hidrante, sensor, medidor). Un ■ manda sobre el símbolo.
  5. **Etiquetas y detalle por zoom.** Válvulas de regulación (PRV, PSV, PBV, FCV, GPV y TCV con consigna > 0) y bombas desde z15; válvulas de cierre desde z17, como pidió el usuario. Los glifos propios de Atkinson se sirven desde `/mapa/glifos` (OFL, con `OFL.txt` y aviso en `THIRD_PARTY_NOTICES.md`).
  6. **Leyenda automática** de **8 líneas como máximo**: familias plegadas y desplegables ("Válvulas (7)", flujo, fuentes y bombeo), abajo a la derecha.
  7. **Sectores**: contorno discontinuo y nombre completo a lo largo del contorno; `GET /api/v1/redes/{id}/sectores`.
  8. **Zona de cierre** con trama roja y rótulo "■ Zona de cierre · N sin servicio". El encuadre automático tiene en cuenta el panel derecho (padding del mapa) y la centra en el área visible.
- **Ajustes pedidos en la aprobación:**
  - **Nombres de sector** (`9f413d0`): el importador lee `[TAGS]` completo, con espacios y con o sin comillas. Si vienen sin comillas, el informe previo lo avisa (`ETIQUETAS_CON_ESPACIOS`, advertencia con ejemplos de línea). Hay pruebas, y v9 ya muestra "San Jose", "Bella Vista", "20 de Julio" y "Zona Comercial".
  - **■ a zoom bajo:** no se oculta. Se reduce por zoom con `TAMANO_ESTADO` (0,30 en z10 → 1,0 en z18) y lleva halo del color del fondo, en todas las capas de estado.
- **Datos (revisión `0017_cartografia_red`, reversible):**
  - tipo, estado inicial y consigna de válvula, y `nodos.etiqueta`;
  - `caudales_tuberia` con RLS, escrita por cada simulación que reescribe la ventana, y cambio de `teselas_version`;
  - teselas con `elemento`, `caudal_lps`, `velocidad_ms` y atributos de válvula;
  - las redes ya importadas completan sus atributos en la próxima simulación.
- **Capas existentes con el lenguaje nuevo** (`830216f`): confianza N0–N3, hallazgos, calibración y cierre usan `TAMANO_ESTADO` y `HALO_SIMBOLO`. Visitas ya cumplía (puntos neutros numerados). Se retiró `iconGenerator.ts`.
- **`DESIGN.md` ampliado** (`e793d0c`): elevación y orden de capas, estados (carga, vacío, error, éxito y advertencia), movimiento de cámara y flujo, paleta de gráficas, catálogo de componentes y la sección "Cartografía de la red".
- **Accesibilidad** (`def87bc`): axe WCAG 2.1 A/AA **sin violaciones** en `/mapa` (con la leyenda desplegada), `/watermain` (con resultado), `/calibracion`, `/auditoria` y `/visitas`. Se corrigieron cuatro casos que venían de antes y estaban en esas pantallas:
  - nombre accesible del selector de red y de la cuenta (2.5.3);
  - tabla con desplazamiento de `/watermain` sin acceso por teclado;
  - `aria-label` en el reloj;
  - lectura de cursor y zoom a 4,05:1 en el peor caso (ahora 5,05:1).

  La atribución del mapa pasó de 11 a 12 px. Quedan "por revisar a mano" los textos sobre paneles encima del canvas: calculados con los tokens, el peor es 5,05:1.
- **Medición con v9 (D-F11-5):** Chromium headless **sin GPU** (SwiftShader), build de producción.
  - **Memoria (E2E 19a, CDP `JSHeapUsedSize` tras recolectar basura):** 19,8 → 21,1 → 21,5 → 21,3 → 21,9 → 21,4 MB en 30 ciclos de zoom y desplazamiento. Se estabiliza; el flujo no duplica fuentes. Antes (F13) y con el mismo método, 18,8 → 20,1…20,9 MB: lo nuevo cuesta de 1,4 a 3 MB.
  - **fps:** con la animación, 15–17 fps de rAF en headless, con JS por cuadro de 4,2 ms de mediana y 6 ms en el p95 (el cuello de botella es el dibujo por software). El vigilante pasa a flechas en unos segundos (E2E 19b: `flechas-equipo-lento`). Con movimiento reducido, 60 fps. **Los ≥ 60 fps con GPU no se pueden verificar aquí:** queda para el PC del usuario (en la consola, `document.documentElement.dataset.aqFlujo` debe decir `animado` tras un minuto de uso). Si no lo cumple, la alternativa aprobada es dejar las flechas fijas para todos.
- **Verificación (local):**
  - **pytest:** 1033 passed, 71 skipped, 3 failed, 5 errors en la corrida completa.
    - Con el corpus descargado después, sus 198 pruebas pasan, así que solo quedan omitidas las 8 de S3 y Azure reales, como en F13.
    - Los 3 fallos son las pruebas de restauración con `pg_dump`: el contenedor trae el cliente 16 y el servidor es el 18, y no se pudo instalar el cliente 18 aquí. Las cubre el CI.
    - Los 5 errores son `test_f27_aval` y `test_f27b_usuarios`, que no pueden limpiar una revocación de aval (inmutable por diseño) que dejó la E2E de F27b en la misma base. **Pasan en una base nueva migrada con Alembic.**
    - Las pruebas nuevas de F24a: `tests/test_f24a_cartografia.py` (17).
  - ruff, ruff format, mypy (155 archivos) y pre-commit: OK.
  - Frontend: tsc, `npm run lint`, Vitest 83/83 y `npm run build`: OK. Los 2 avisos de fuentes de la build ya estaban en F13.
  - **E2E:** 28 passed, 1 failed y 1 skipped en la corrida completa final.
    - El fallo es `firma.spec.ts`: su matrícula ficticia fija "ya está registrada en otro perfil" al repetirlo sobre la misma base. El omitido depende de él.
    - Los dos pasaron con una cuenta nueva (8/8 en la repetición aislada de los que habían fallado).
    - Los 4 E2E nuevos de F24a (19a memoria, 19b flujo o flechas, 19c leyenda ≤ 8 líneas y 19d atribución en `/mapa`, `/watermain`, `/visitas`, `/calibracion` y `/auditoria`) pasaron 3 de 3 veces seguidas.
    - **Hallazgos al verificar, corregidos:**
      - 19c fallaba de forma intermitente: el centro de la bbox de v9 cae en un hueco sin red, así que la prueba ahora va a un punto con red;
      - la leyenda abría varias cadenas de reintento.
    - Del entorno local, no del código:
      - el sustituto local de Caddy quitaba el `Host` y no pasaba `/docs` a la API;
      - pytest y la E2E no deben correr a la vez sobre la misma base.
  - **`red_activa.inp`:** SHA-256 de las 5 redes igual antes y después.
  - **Capturas** aprobadas en `docs/assets/capturas/f24a/` (antes y después, WebP, con texto alternativo).
- **No verificado aquí (dicho explícitamente):**
  - **60 fps del flujo con GPU real** (ver arriba);
  - el mapa base real de CARTO: las capturas llevan fondo liso;
  - Martin real (se usó el sustituto local con las mismas funciones `mvt_red_*`);
  - Node 24 (aquí Node 22);
  - `worker-ml`/PyTorch, y S3 y Azure reales.
- **Pendiente de F24a (no se propuso o no se hizo; se suma a F24b o lo decide el usuario):**
  - estilo de tubería por material, edad o estado cuando exista el dato;
  - resaltado de rutas (aguas arriba y aguas abajo);
  - transiciones de cámara más allá del encuadre (vuelo al activo desde las listas);
  - densidad de válvulas de cierre en la red sintética a partir de z17;
  - `/watermain` aún carga el GeoJSON completo de tuberías hasta z13 (F27b), y conviene llevarlo a teselas;
  - las E2E de F27 (`firma`, `usuarios`) no se pueden repetir sobre la misma base.

### F13 — 6-dic-2026 — `fase/F13-organizaciones-rls` — `3f4992d`
- **Hecho (desde `a199bcc` de `fase/F27b-correcciones-verificacion`, sin otras ramas; un commit por bloque):**
  1. **Renombre** (`92b9907`, revisión `0015_renombre_red`, reversible): `municipios` → `redes`, `municipio_id` → `red_id` y `audit_*` → `auditoria_*` en tablas, columnas, vistas, restricciones, índices, secuencias, disparadores y funciones de teselas. Cada cambio queda en `aq_renombres_f13` para deshacerlo exacto (el esquema es idéntico tras subir y bajar). Backend, workers, scripts, Grafana y frontend con los nombres nuevos (`useMunicipioActivoId` → `useRedActivaId`, `red_codigo` en reportes, balance y calidad). **Alias obsoletos durante una versión** (`api.core.compat`, cabeceras `Deprecation` y `Link`): `/api/v1/municipios/…`, `municipio_id`, `municipio_codigo`, `municipio`, `target_municipio_id` en los formularios de `/auditoria` y `MUNICIPIOS` como alias de `REDES`.
  2. **Organizaciones y RLS** (`51ae9eb`, revisión `0016_organizaciones_rls`, ADR 0016):
     - `organizaciones`, `redes.organizacion_id`, `usuarios_redes` (lista opcional de redes por usuario) y `organizacion_id` en las tablas con datos de la organización, completado por disparador. Todo lo existente pasa a la organización inicial (`ORGANIZACION_INICIAL_NOMBRE`).
     - Rol `aquality_rls` sin `BYPASSRLS` y una política por tabla, también en las particionadas (la política en el padre; las particiones sin permisos para el rol). Vistas con `security_invoker`.
     - `api.core.rls`: contexto por transacción con `set_config(..., true)`, en tres modos (organización, sistema y cerrado). **Cerrado por defecto** en la API y los workers. La API lo fija con el usuario autenticado. Celery lo lleva en las cabeceras de cada tarea, y las del beat corren en modo sistema.
     - Login, sesión, verificación pública por QR y enlace de visita buscan en modo sistema y devuelven solo lo pedido.
  3. **Almacén y ModelStore por organización** (`901d30e`): los objetos nuevos van bajo `org/<id>/…`. Las claves anteriores a F13 no se mueven (las filas firmadas las nombran) y son de la organización inicial. Otra organización recibe "no existe".
  4. **D-F11-4** (`5f39850`): un nombre visible repetido en la organización (sin distinguir mayúsculas ni espacios en los extremos) responde 409 con la red que lo usa. Dos organizaciones sí pueden repetirlo. El código lleva sufijo `_2`, `_3`… si choca.
  5. **Frontend** (`a803e43`): sin red elegida, el mapa pide `mvt_red_*?org=<id>` de la organización del usuario. `/auth/me` devuelve `organizacion_id` y `organizacion_nombre`.
  6. **Martin, Caddy, restauración y pruebas** (`3f4992d`):
     - Martin ya no publica `mvt_nodos`/`mvt_tuberias`. Caddy hace `forward_auth` contra `/api/v1/auth/teselas`, que solo deja pasar `red=<id>` visible u `org=<id>` propia.
     - `humo_produccion.sh` comprueba la tesela propia y el 403 de las vistas globales, las tablas y las redes ajenas.
     - `restore.sh` crea el rol `aquality_rls` antes de `pg_restore`: sin eso, restaurar un respaldo de F13 en un servidor nuevo fallaba con `role "aquality_rls" does not exist` (comprobado).
  7. **Documentación:** ADR 0016 (nuevo), notas en ADR 0005 y 0015, sección 0 del ROADMAP, guía de respaldo (5.10) y guion de la demo.
- **Fugas encontradas y cerradas por la prueba de aislamiento:**
  - `/tareas/{id}` devolvía el resultado de Redis de una tarea de otra organización. Ahora responde `PENDING` sin datos si el registro no es visible.
  - `POST /simulaciones` lanzaba una simulación sobre una red ajena. Ahora da 404.
- **Desvíos del alcance escrito (decididos aquí, con su porqué):**
  - **Código de red único en toda la plataforma**, no por organización. Es la clave técnica de rutas locales, cachés, argumentos de tareas y búsquedas del beat (que corren sin organización); repetido entre organizaciones, esas búsquedas serían ambiguas. Lo que el usuario ve y escribe, el **nombre**, es único por organización y se repite entre organizaciones. `aq_codigos_red_ocupados(prefijo)` solo devuelve códigos.
  - **Sin vistas de compatibilidad** (pasos 1 y 4 del alcance): el renombre se hizo en una sola migración reversible, con los alias en la API. No hay código que lea los nombres viejos en la base, y el downgrade lo deshace exacto.
  - **Clave `target_municipio_id` en el contenido firmado de los dictámenes:** se conserva para que el formato del hash no cambie y los documentos firmados verifiquen igual (comentado en `servicio.py`). Es el único `municipio` fuera de los alias.
  - **Grafana** ve todas las organizaciones (usuario de solo lectura del operador). `auditoria_reglas` es un catálogo global. Separarlos, y el alta de organizaciones por la API, quedan para **F21**.
- **Verificación (local):**
  - pytest **1085 passed, 8 skipped** con el corpus (los 8: S3 y Azure reales). Después de los últimos cambios (alias de `/auditoria`, clave firmada, `restore.sh`) se repitieron `test_auditoria`, `test_f07` y rendimiento: 66 OK.
  - **`tests/test_f13_organizaciones.py` (34) en verde.** Usa una organización B ficticia ("prueba-f13-b"): dos redes (una con el mismo nombre que una de A), un admin y un usuario limitado a una red, y alertas, escenario, reporte, tarea, proyecto con dictamen, plan de visita, comando SCADA, documento e importación.
    - Esquema: toda tabla con `red_id`/`organizacion_id` tiene RLS, particiones sin permisos, vistas `security_invoker`, modo cerrado sin filas, sin fuga de contexto entre transacciones.
    - **API:** barrido de todas las rutas GET con ids de B, las listas con la red de B y **todas las rutas que modifican** (huella de B igual), creación en la organización propia, límite de `usuarios_redes`.
    - **Celery:** contexto en cabeceras, tarea con cabeceras de A no toca B, por defecto cerrado, beat en sistema y estado de tareas.
    - **Martin:** matriz de `forward_auth` y funciones `mvt_red_*` sin mezclar organizaciones.
    - Almacén y ModelStore cruzados, verificación pública sin datos de otra organización, alias obsoletos.
    - **Actualización 0014 → head con un documento firmado:** documento idéntico, mismo resultado de `firma.verificar`, nombres repetidos renombrados " (2)", RLS por organización y la vuelta atrás devuelve los nombres originales.
  - ruff, ruff format, mypy (153 archivos) y pre-commit OK. Frontend: tsc, `npm run lint`, Vitest 62/62 y `npm run build` (Node 24) OK.
  - **E2E 26/26 sin reintentos** contra uvicorn + Celery + `next start`, con cuentas locales en variables de entorno:
    - 21 en la corrida completa;
    - `anadir-red` y `18a`–`18d` de `capas-mapa`, con un sustituto de Caddy + Martin en el mismo origen: un proxy local que hace el `forward_auth` contra `/api/v1/auth/teselas` y sirve las mismas funciones `mvt_red_*`. La imagen de Martin sigue bloqueada aquí. `E2E_MAPA_BASE_LOCAL=1`, cero peticiones fallidas.
    - Con el proxy local, más lento que Caddy, el login de `capas-mapa` rellenaba el formulario antes de la hidratación. Se corrió con una espera de 3 s en una copia local del spec, sin cambiar el del repositorio.
    - Cadena de teselas: login 200, organización propia 204/200, organización ajena 403, sin sesión 401, vista global 403.
  - **`red_activa.inp`:** SHA-256 de las 5 redes igual antes y después.
  - **"Hecho cuando":** `grep -ri municipio src/ frontend/aquality-web/src` solo devuelve los alias obsoletos documentados (`compat.py`, comentarios de `main.py` y `redes.py`, el alias de configuración, `esquema_legado`) y la clave firmada `target_municipio_id`. El test de aislamiento está en verde.
  - **Documentos firmados:** en la prueba de migración y en una restauración real de un respaldo anterior a F13 en un servidor nuevo (0014 → 0016), los 42 documentos firmados quedaron idénticos (md5 del volcado igual: SHA-256, identificador visible y verificación pública), los reportes también, todo en la organización 1. La organización 1 ve 42 documentos y 77 nodos; una organización 2 vacía ve 0.
  - **Rendimiento de `/auditoria` al reabrir** (vigilar de F0.5; cifras ruidosas, sin empeoramiento claro):

    | Medida | F27b | F13 |
    |---|---|---|
    | Proyecto | 0,32–0,34 s | 0,31–0,45 s |
    | Resultado | 0,60–0,61 s | 0,57–0,74 s |
    | Auditar | ~8 s | ~9 s |

- **CI (PR #11 en borrador) en verde sobre `9597700`:** backend con Valkey y con Redis, pre-commit, frontend, seguridad y **producción**: imágenes, compose, humo completo con las teselas por organización (403 para vistas globales y redes ajenas), respaldo, simulacro de restauración "verificada" con humo OK y restauración en sitio "verificada". La PR no tiene conflictos con `main`. La primera corrida (`9d2380a`) falló por dos defectos que la base local no mostraba porque sus modelos son anteriores a F13; los dos están corregidos en el commit siguiente.
  - En una instalación nueva los modelos quedan bajo `org/<id>/modelos/`, y `ModelStore.leer` en modo sistema (sin organización: beat, `init`) solo buscaba la clave anterior a F13. Ahora usa la clave que registró la versión. Prueba nueva en `test_f13_organizaciones` (falla sin el arreglo). `revisar-almacen` agrupa por `org/<id>/<tipo>`.
  - `humo_produccion.sh` pedía el reporte con `?red=`, cuando el parámetro es `red_codigo`.
  - Segunda y tercera corrida:
    - la prueba de Azure lee un modelo sin sesión: `leer` solo consulta la base si hay una;
    - el respaldo del compose falló porque `scripts.respaldo` corre fuera de la API con el contexto **cerrado** por defecto. Sin permiso sobre `alembic_version` y sin filas, no puede leer nada. `respaldo` y `migraciones` pasan a modo sistema al arrancar (`compat_respaldo` no: corre en el host con la biblioteca estándar, y una prueba lo exige). Prueba nueva en `test_f13_organizaciones` con el contexto cerrado por defecto.
- **No verificado aquí (dicho explícitamente):**
  - Martin real y el compose de producción completo (imagen de ghcr.io bloqueada por el proxy). Por eso tampoco se probó `restore.sh` completo en Docker ni la actualización de una instalación F27b con Docker; la restauración se probó con `pg_restore` + migración en un PostgreSQL 18 nuevo, y el CI cubre compose, humo y simulacro.
  - `worker-ml`/PyTorch.
  - S3 y Azure reales.
  - El mapa base real de CARTO.
- **Pendiente para la verificación en el PC:** actualizar la instalación del PC (F27b → F13) y comprobar que los dictámenes firmados verifican por QR igual que antes; ver el mapa con "todas las redes" (teselas `org=`); `humo_produccion.sh` con Martin real.

### F27b — 6-dic-2026 — `fase/F27b-correcciones-verificacion` — `a199bcc`
- **Hecho (desde `319dcab` de `fase/F11-repositorio-modelos`, sin otras ramas; un commit por bloque, en el orden pedido):**
  1. **Proyectos acoplados** (`ae61f19`, revisión `0013_auditoria_acoplada`): D-F11-6 (el acople copia válvulas de todos los tipos con estado, consigna y pérdida, bombas y retenciones; lo que no se puede acoplar es bloqueante en el informe previo), D-F11-7 (art. 71 literal: separación entre hidrantes consecutivos por la red; la cobertura de 150 m pasa al criterio técnico `HIDRANTE_COBERTURA`, solo observación), D-F11-8 (demanda existente dentro del área propuesta en el informe previo; el usuario confirma cuál reemplaza), D-F11-9 (tolerancias por área del art. 61 sobre los usuarios existentes) y D-F11-10 (nudos detrás de un elemento cerrado por diseño no se evalúan por presión). Caso sintético de corpus con las cinco variantes (`tests/corpus/sinteticos/acoplados/`) y sus veredictos; no se usaron los archivos de Altos de las Acacias ni la red de Cereté del PC. **Nueva versión del conjunto de reglas, sin aval** hasta que un ingeniero la avale (el dictamen lo dice); los documentos firmados existentes no cambian. El ejemplo limpio movió J3 (T3 274,49 m, T4 202,24 m) porque J2–J3 medía 325 m entre hidrantes.
  2. **Usuarios, perfiles y aval** (`805029f`, revisión `0014_gestion_usuarios`): `/usuarios` (solo `admin`) crea usuarios con contraseña inicial que la persona cambia al entrar (403 con `X-Debe-Cambiar-Password` en todo lo demás), desactiva (revoca sus sesiones; no a sí mismo ni al último admin activo), reactiva y pone contraseña temporal. El admin desactiva y reactiva perfiles profesionales con motivo (un perfil desactivado no firma y su aval deja de contar). El ingeniero (o un admin) **revoca un aval** con motivo (`revocaciones_aval`, inmutable). Bitácora: autovalidaciones rechazadas y firmas y avales fallidos con su motivo, y cada acción sobre usuarios. El reporte firmado dice "reporte" en la declaración y el bloque de firma (la del dictamen no cambia: mismos SHA-256). `/firma` muestra el identificador visible.
  3. **Despliegue, importación y rendimiento** (`b9b5da8`, `a199bcc`): G1 (`grafana12_data` en los dos compose y en la guía 5.6); atribución del mapa siempre visible (`AtribucionMapa`, también sobre la barra de `/mapa`); `/overview` sin contradicciones (calibración aprobada, "Servidor en línea · sin telemetría", contador de alarmas explicado); D-F11-1 (sectores solo de etiquetas de nudos con un mínimo de 3 nudos o 1 %; las descartadas se listan); D-F11-3 (caché de la simulación base en `ALMACEN_CACHE_DIR/cierre_base` y tiempos por etapa en el resultado); D-F11-2 (la banda de confianza tras importar se encola con `CONFIANZA_RETRASO_TRAS_IMPORTAR_S`, 300 s); workers con `--max-memory-per-child` y `--max-tasks-per-child`. BAJA: `restore.sh` con aviso de memoria y vista previa de lo que reemplaza; guía con el salto F8 → F11 y `COMPOSE_PROJECT_NAME` en `build` y `up -d`; el `init` ya no relee los volúmenes si no cambiaron (marca en el almacén, `INIT_FORZAR_MIGRACION`); `scripts.respaldo revisar-almacen`; aviso de nombre recortado a 100 caracteres y de cota 0 en todos los nudos; `/watermain` (confirmado: por debajo de la z13 las teselas solo traen troncales y una red extensa abre en z11,5) dibuja todas las tuberías desde el GeoJSON hasta la z13, y las demás pantallas avisan "solo troncales"; plan de visita con sugerencias a menos de 15 m agrupadas y sin citar dictámenes anulados ni corridas sobre otra versión del modelo.
- **Verificación (local):** pytest **1052 passed, 8 skipped** (los 8: S3 y Azure reales, sin servidor de prueba aquí); ruff, ruff format, mypy (149 archivos) y pre-commit OK; `npm run lint` y `npm run build` OK; Vitest 62/62. **E2E** contra uvicorn + Celery + `next start` con una base nueva inicializada por el `init` y cuentas locales en variables de entorno (la del ingeniero creada por la API de usuarios, sin SQL): **21 OK** sin reintentos, incluidos los dos nuevos de `e2e/usuarios.spec.ts` (crear → cambio de contraseña inicial → desactivar → reactivar; revocar el aval → "Reglas sin aval profesional") y el de firma. Fallan solo por el entorno `anadir-red` (pide una tesela a Martin) y `18a` de `capas-mapa` (y `18b`–`18d`, en serie, no corren): Martin no se pudo levantar aquí (la imagen de ghcr.io está bloqueada por el proxy). `/watermain` se comprobó aparte con Playwright y un sustituto de Martin que llama a las mismas funciones `mvt_red_*` de la base: a z11,5 las teselas dibujan 16 tuberías y la capa nueva las 24 de la red. `init` dos veces seguidas: la segunda dice `omitido`. `red_activa.inp`: SHA-256 de las 5 redes igual antes y después.
- **CI de GitHub (PR #10 en borrador) en verde sobre `fbf15b0`:** backend con Valkey y con Redis, pre-commit, frontend (lint, Vitest, build), seguridad y **producción** (imágenes, compose con `grafana12_data`, humo OK, respaldo, simulacro de restauración "verificada" con humo OK y restauración en sitio "verificada" con humo OK). La primera corrida (`310a991`) falló en el simulacro: `restore.sh` no levantó `almacen` porque `dc config --services | grep -qx almacen` con `pipefail` da falso cuando grep sale antes y compose recibe SIGPIPE (6 de 30 corridas aquí); corregido en `fbf15b0` (lista en una variable, también en `respaldo.sh` y `lib_respaldo.sh`).
- **No verificado aquí (dicho explícitamente):** actualización de una instalación F11 con datos a F27b y restauración de un respaldo hecho en F11 (Docker de producción no se pudo levantar aquí: Martin bloqueado; el CI cubre compose, humo y restauración de un respaldo hecho en esta rama); `worker-ml` y pruebas de IA (PyTorch bloqueado); D-F11-3 con los tiempos del PC (aquí, con una red sintética de 5 000 nudos, 3,0 s en frío y 1,6 s la segunda vez: confirmar en el PC con `cerete_demo_v10`); el mapa base real de CARTO; los originales de Altos de las Acacias con válvulas.
- **Pendiente para la próxima verificación en el PC:** auditar los originales con válvulas de Altos de las Acacias; avalar la versión nueva de las reglas; quitar el override de Grafana; medir de nuevo cierres e importación.

### Verificación de F27 + F11 en el PC del usuario — 5-dic-2026 — `fase/F11-repositorio-modelos` — `d6b4538`
Windows + WSL2 (3,8 GB visibles) + Docker Desktop, con el mapa base real de CARTO, sobre la instalación existente `aquality-f12` (código de F8, Alembic `0005`). Informe completo en el PC: `~/aquality-verificacion/INFORME.md`.
- **OK:**
  - actualización en sitio F8 → F11 (`0005` → `0012`, unos 2 s), con respaldo previo verificado, conteos iguales, humo 14/14, las 5 redes en la versión 1 con el mismo SHA-256, los dictámenes antiguos verificándose (ahora `AUD-…`/`REP-…`) y los workers montando solo `ia_modelos`;
  - importación de `cerete_demo_v10`: informe previo de 39,6 s sin cortes y con progreso; total 75 s (unos 240 s en F8); casilla de demostración propuesta; la red aparece sin reiniciar Martin; se creó como red nueva sin reemplazar nada;
  - cierre de P00001: 15,4 s en frío y 10,9 s la segunda vez (84 s en F8), con el polígono de la zona;
  - `/mapa`: carga en 9,7 s, heap 23,8 MB, Chromium 399 → 583 MB; reabrir `/auditoria`: 2,0–3,9 s;
  - firma completa con datos ficticios: no hay autovalidación; la contraseña equivocada no lleva al login; el PDF tiene la huella correcta, el QR con verificación pública, el texto de responsabilidad y el aviso "sin aval"; modificar da 409; anular y reemplazar funciona; el aval quita el aviso; el reporte semanal también se firmó;
  - almacén SeaweedFS: el firmado en COMPLIANCE, el borrado y el acortamiento de la retención rechazados, respaldo con `almacen.tar.gz` (46 objetos, 8 bloqueados), restauración en sitio en 3 min 13 s, sin reutilizar números (el siguiente dictamen fue el 16) y con `restaurado_desde`.
- **Defectos:** todos están en el alcance de **F27b** (sección 3), salvo los que esa sección envía a F13, F20, F23 y F24a. Los cuatro ALTA de la auditoría de proyectos acoplados son la prioridad 1.
- **Altos de las Acacias** (copias sin válvulas; art. 64 "no evaluable"): las cinco variantes salieron RECHAZADAS. Tras corregir D-F11-7 a D-F11-10 se espera: diseño Z1 viable, Z1 con errores rechazada, Z1 con refuerzo viable, Z4 hipotética rechazada y Z4 con refuerzo viable. Volver a auditar los **originales con válvulas** en la siguiente verificación en el PC.
- **RAM:** con la pila completa quedan unos 750 MB libres en WSL (3,8 GB); hubo que parar Grafana, Uptime Kuma y worker-sim para medir. La tabla por servicio está en el informe del PC (dato para F20).
- **Estado del PC:** volúmenes viejos de PG 15, Redis y Grafana 10 borrados; imágenes de F8 y respaldo `aquality_20261205T214930Z` conservados para volver atrás; la pila se levanta con el override `~/aquality-verificacion/f11/compose.f11-grafana12.yml` hasta que F27b corrija G1; cuenta del ingeniero de prueba desactivada (su aval sigue vigente en esa instalación hasta que cambie la versión de las reglas).

### F11 — 5-dic-2026 — `fase/F11-repositorio-modelos` — `d09247b`
- **Hecho (desde `9465013` de F27, sin reutilizar otras ramas; un commit por bloque, en el orden pedido):**
  1. **Almacén de objetos** (`bda1be6`): interfaz propia `AlmacenObjetos` (`api.services.almacen`) con `local` (solo desarrollo), `s3` (boto3: SeaweedFS propio o Amazon S3, cambia solo `ALMACEN_S3_ENDPOINT`) y `azure` (`azure-storage-blob`, con identidad administrada vía `azure-identity`), elegidos con `ALMACEN_TIPO`. Los objetos inmutables usan S3 Object Lock en **COMPLIANCE** con retención (`ALMACEN_RETENCION_DIAS`, 3 650 por defecto) o la política **bloqueada** de Azure; si el proveedor no aplica el bloqueo, el objeto se borra y se informa (**falla cerrado**). Servidor S3 propio elegido: **SeaweedFS 4.56**, imagen oficial fijada por el digest multiarquitectura `sha256:01e431db…8466d`, comprobado contra la API de Docker Hub; MinIO descartado (sin imagen publicada), Garage descartado (sin Object Lock) ([ADR 0015](../adr/0015-almacen-de-objetos-y-repositorio-de-modelos.md)).
  2. **Repositorio de modelos** (`4613a11`, revisión `0012_repositorio_modelos`; número por red en `d5cfd61`): `modelos_version` (número dentro de la red, SHA-256, padre, origen, aprobador, calibración, métricas y fecha; un disparador impide modificarla) y la versión activa en `municipios.modelo_version_id`. `ModelStore.activo/versiones/leer/promover`: el archivo es un objeto direccionado por contenido (`modelos/<sha256>.inp`, bloqueado) que se sube completo **antes** de mover el puntero; promover es una transacción con la fila de la red bloqueada (`FOR UPDATE`) y comparación con la base esperada, y de dos promociones concurrentes desde la misma base la segunda falla con 409 (prueba de concurrencia con dos hilos). Aprobar una calibración, reemplazar o importar una red promueven una versión. Los workers leen la versión activa desde una caché local comprobada por SHA-256. Dictámenes, PDF firmados, reportes, perfiles y candidatos de calibración van al almacén (`obj:<clave>` en la base); las filas anteriores conservan su ruta, que se traduce a la clave con la misma ruta relativa, porque las firmadas no se pueden reescribir. **Migración de datos** en el `init` (idempotente): crea el bucket con bloqueo, adopta los `red_activa.inp` como **versión 1** de cada red con el mismo SHA-256 y sube los volúmenes (los firmados, bloqueados). Se quitó el parche de rutas de Windows de `tasks/calibration.py`. **Identificadores visibles no secuenciales** (`AUD-…`, `REP-…`) en el PDF, el nombre del archivo y la descarga.
  3. **Respaldo y restauración** (`50f9a48`): `respaldo.sh` agrega `almacen.tar.gz` (exportado por la API del almacén, sea SeaweedFS, S3 o Azure) y `objetos` en el manifiesto (SHA-256 y bloqueo); `restore.sh` lo repone respetando el bloqueo, anota las secuencias antes y las avanza después, y registra `restaurado_desde` en `bitacora_accesos` (respaldo, fecha, último número de dictamen y reporte y secuencias avanzadas). Un respaldo anterior a F11 repone los volúmenes y el `init` los sube.
  4. **N2 y N3 por versión** (`a79124b`): `mediciones_campo`, `calibraciones`, `audit_runs` y `confianza_nodo` guardan `modelo_version_id`; N2 y N3 solo cuentan lo que se midió o calibró sobre la versión activa, así que recargar o reemplazar una red invalida N2 y N3.
  5. **Despliegue** (`81971ca`, ajuste de volúmenes en `d09247b`): servicio `almacen` (SeaweedFS por digest; no arranca sin `ALMACEN_S3_ACCESS_KEY/SECRET_KEY`, volúmenes de 1 GB tantos como quepan en el disco), workers **sin volúmenes** (solo `ia_modelos`), los volúmenes anteriores solo en el `init` y, en solo lectura, en la API; se retiró `calibration_tmp`. El `init` rechaza `ALMACEN_TIPO=local` en producción. CI: SeaweedFS y Azurite por digest con credenciales aleatorias y `PRUEBA_ALMACENES_OBLIGATORIO=1` (faltar el servidor es un fallo, no una omisión).
  6. **Descargas y medición** (`f944e65`): el frontend descarga con el nombre que da el servidor (`Content-Disposition` con `AUD-…`/`REP-…`). **Rendimiento de `/auditoria` al reabrir** (hallazgo de F0.5), medido con una malla de 2 501 nudos en EPSG:9377 y 14 769 hallazgos (`tests/test_f11_rendimiento_auditoria.py`): `GET /auditoria/proyectos/{id}` 0,29 s y 3,2 MB, resultado de la auditoría 0,53 s y 5,5 MB (la auditoría en sí, 8,7 s, no se repite al reabrir). El servidor no es el cuello de botella: los 5–12 s se van en bajar y dibujar unos 9 MB en el navegador; la prueba falla si pasa de 5 s o de 20 MB. Reducir el GeoJSON (teselas o hallazgos agrupados) queda para F13/F24.
- Verificación (PostgreSQL 18 + PostGIS 3.6 en 5433, Valkey 9, worker Celery, SeaweedFS 4.56 y Azurite 3.35.0 por digest):
  - pytest **1015 passed, 0 skipped, 0 failed** (con `PRUEBA_ALMACENES_OBLIGATORIO=1`). `ruff check`, `ruff format --check`, `mypy` (145 archivos) y `pre-commit run --all-files` en verde.
  - Frontend (Node 24.23.0): `npm run lint` 0 problemas, Vitest **48/48**, `npm run build` OK.
  - E2E de Playwright contra el **compose de producción de F11** (Caddy en 8443, cuentas ingeniero y admin locales con claves aleatorias solo en variables de entorno, perfil y firma ficticios): **19/24 passed** sin reintentos, incluido el **E2E de firma**; los 2 fallos (10 y 18a) son solo las teselas, porque Martin no se pudo bajar (ver abajo), y los 3 de 18b–d no corren tras 18a (grupo en serie). El 10 hizo la importación, el informe previo y la confirmación de una red nueva (versión 1 por importación) antes de fallar en la tesela. El 15 con `E2E_APROBAR_CALIBRACION=1` pasó, pero el candidato salió `pechoso` (la medición del E2E 5) y no se llegó a aprobar en el compose; la promoción por aprobación la cubren `test_f11_modelos` y `test_calibracion`.
  - `red_activa.inp` de las 5 redes: mismo sha256 antes y después (y el de la versión 1 de cada red es el del repositorio).
  - **Docker (imágenes de F27 y F11 construidas aquí, mismo proyecto y volúmenes):** instalación de F27 con humo y un reporte firmado por un perfil ficticio → respaldo de F27 → **actualización en sitio a F11** (0011 → 0012, bucket con Object Lock, 11 archivos subidos y 1 bloqueado, 4 redes en versión 1 con el SHA-256 del repositorio, firmado bloqueado y con verificación pública por Caddy, dictamen y reporte anteriores con el mismo SHA-256) → **dos réplicas de cada worker sin ningún volumen**: 8 auditorías APROBADAS y 8 simulaciones repartidas 4 y 4, sin fallos, y la API sirve el dictamen que escribió un worker → respaldo de F11 (31 objetos, 5 bloqueados) y **restauración en sitio** "verificada" con `restaurado_desde` y humo verde → **restauración del respaldo de F27 sobre F11**: verificada, modelos en versión 1, firmado bloqueado y verificable, y el dictamen siguiente tomó el número 11 (el respaldo llegaba al 1 y el servidor había usado hasta el 10): **no se reutilizan números**. Guía de respaldos 5.9 y 8.
  - **CI de GitHub (PR #9 en borrador, reemplaza al #8) en verde sobre `d6da84a`:** backend con Valkey y con Redis (con SeaweedFS y Azurite obligatorios), pre-commit, frontend, seguridad y **producción** (compose real con Martin, humo completo con teselas, respaldo con 12 objetos y 4 bloqueados, simulacro en un entorno limpio y restauración en sitio "verificadas"). La primera corrida (`44fc628`) encontró dos fallos ajenos al código de F11, corregidos en `d6da84a`: el runner de producción se quedaba sin disco al levantar el compose (se libera espacio antes de construir) y una prueba de telemetría de F27 fallaba en el primer minuto de cada hora.
  - **Hecho cuando de F11:** dos workers sin volumen compartido auditan y simulan (arriba; en la misma máquina, sin ningún montaje, que es lo que exige repartirlos en servidores distintos); la aprobación es atómica con su prueba de concurrencia. **Cumplido.**
- **No verificado / pendiente:**
  - **Inmutabilidad real en Azure:** Azurite no implementa las políticas de inmutabilidad; con él se probó todo lo demás (`ALMACEN_BLOQUEO=desactivado`) y que con el bloqueo obligatorio el almacén falla cerrado. Falta una cuenta de Azure (F21). Tampoco se probó Amazon S3 real (solo SeaweedFS, que habla la misma API con Object Lock).
  - **Martin en el compose local:** el proxy de esta sesión no deja bajar `ghcr.io` (Martin corrió como sustituto 404; el humo, sin los pasos de teselas). Por el límite de Docker Hub, Grafana y Uptime Kuma también fueron sustitutos en la restauración. La etapa de compilación de la imagen `api` usó `python:3.14-trixie` en lugar de `apt-get install gcc` (el proxy bloquea `deb.debian.org`). El CI del PR corre el compose real completo.
  - **Medición en el navegador** del dibujo de los hallazgos en MapLibre: no se hizo (solo servidor y transferencia).
  - Workers en **dos servidores físicos** distintos: probado sin volúmenes en uno solo (F20).
  - Respaldo de un almacén de muchos GB: la exportación y la importación pasan por la memoria del contenedor `api`; convendrá hacerlo por partes o con la réplica del proveedor (F20/F21).
  - Los volúmenes anteriores a F11 siguen montados (init y API en solo lectura) durante la transición; retirarlos cuando no queden instalaciones de F27.
- **Siguiente fase:** F13 (renombre `municipio` → `red`, organizaciones y RLS; depende de F9 y F10b, hechas), desde `fase/F11-repositorio-modelos` en una rama nueva `fase/F13-redes-organizaciones`.

### F27 (cierre) — 5-dic-2026 — `fase/F27-reglas-y-firma` — `9465013`
- **Hecho (desde `9b4cc0e`, sin reutilizar otras ramas; un commit por bloque):**
  1. **Texto literal y cotejo** (`0b50e2a`, revisión `0008_cotejo_texto_literal`): con `docs/normativa/RES_0330_2017_texto_literal.md` (extraído por el usuario en su PC) se rehízo la tabla de cotejo de `RES_0330_2017_extractos.md` (regla, valor del plan, valor literal, artículo, coincide/difiere). Confirmados con su cita literal: dotación (art. 43, 140/130/120), K1/K2 (**art. 47 par. 2**, ≤ 1,3/1,6 y ≤ 1,2/1,5), pérdidas (art. 44 par., ≤ 25 %), diámetro mínimo (art. 63 mod. 0799, 75 mm urbano y 50 mm rural). Difiere del plan y coincide con la plataforma: hidrantes simultáneos (art. 70). **Nuevo con cifras:** diámetro del hidrante (art. 72): 75 mm en residencial de menos de 200 hab/ha, 100 mm en zonas densas, comerciales o industriales, 150 mm sobre tuberías de 150 mm o más; la auditoría pide el diámetro declarado y la densidad. Todas las reglas normativas quedan `texto_literal_cotejado` y confirmadas; cinco interpretaciones quedan anotadas para el firmante. **Nueva auditoría de los ejemplos:** el limpio pasa de "con observaciones" (8 parámetros por confirmar) a **Aprobado**; el rechazado sigue **Rechazado** solo por T4 (D_MIN), con J4 como observación; las redes de demostración siguen como estaban (sin hidrantes, el art. 72 queda sin evaluar).
  2. **Perfil profesional** (`121eaab`, `0009_perfil_profesional`): matrícula COPNIA única, certificado de vigencia (PDF, fechas de expedición y vencimiento), firma escaneada (PNG/JPEG verificada), consentimiento con finalidad declarada y su versión (Ley 1581), validación por un `admin` que no puede ser el mismo usuario (restricción en la base), aviso 30 días antes del vencimiento; sin validar o vencido no firma. Archivos fuera de la base, servidos solo al dueño o a un admin; la bitácora no lleva datos personales.
  3. **Firma electrónica** (`1638cbe`, `0010_documentos_firmados`): dictamen y reporte semanal nacen **"Pendiente de firma"** (las líneas en blanco "Elaboró/Revisó" del reporte son ahora el bloque de firma); firmar exige perfil validado y vigente, declaración aceptada y reautenticación con contraseña (bloqueo tras 5 fallos en 15 min); huella SHA-256 con contenido, firmante, declaración, reglas, aval y fecha; QR a la verificación pública con nombre y matrícula; un firmado es **inmutable en la base** (disparador: ni UPDATE ni DELETE) y solo se anula con motivo, con reemplazo pendiente; todo en `bitacora_accesos`. Texto de responsabilidad en la plataforma y en el PDF.
  4. **Aval de reglas y PAdES** (`5df517f`, `0011_aval_reglas`, ADR 0014): un ingeniero validado avala la **versión** vigente del conjunto de reglas (declaración y contraseña; aval inmutable con copia de las reglas). Cambiar una regla cambia la versión y el aval no se arrastra; sin aval el dictamen dice "REGLAS SIN AVAL PROFESIONAL" arriba y en el bloque de firma. `firma_digital` define el protocolo `ProveedorFirmaDigital` (PAdES-B-LT, entidad acreditada por el ONAC) y `FIRMA_DIGITAL_PROVEEDOR`; sin conector instalado, pedir PAdES rechaza la firma (503).
  5. **E2E de firma y correcciones** (`9465013`): el E2E destapó dos fallos que las pruebas de API no veían: el formulario del perfil mandaba el FormData como JSON (llegaba vacío) y la contraseña errada al firmar respondía 401, que el cliente toma por sesión vencida (renovaba, reintentaba y mandaba al login): ahora 403. Las pruebas de F27 ya no tienen claves en el repositorio.
- Verificación (PostgreSQL 18.6 + PostGIS 3.6 en 5433, Valkey 9, worker Celery y API con el código de F27; Node 24.23.0):
  - pytest **982 passed, 1 skipped, 1 failed**. El fallo (`test_calibracion.py::TestBackupINP::test_backup_inp_existe_en_contenedor`) es del entorno: la pila sin Docker de esta sesión creó `/app/epanet/calibrados/cerete` (en Docker es el volumen) y la prueba, pensada para dentro del contenedor, deja de omitirse. No se borró `/app` (la protección del entorno lo impide sin aprobación); el CI lo corre limpio. Corpus de F25 descargado (28/28).
  - `ruff check`, `ruff format --check`, `mypy` (136 archivos) y `pre-commit run --all-files` en verde.
  - Frontend: `npm run lint` (0 problemas), Vitest **45/45**, `npm run build` OK.
  - E2E de Playwright **24/24** sin reintentos (`--retries=0 --trace off`) contra `next start`, la API y el worker de F27 sobre `aquality_test`, Martin 1.16.1 y `E2E_MAPA_BASE_LOCAL=1`, incluido el **E2E de firma** (perfil → validación del admin → firma con reautenticación, primero con contraseña errada → PDF firmado íntegro y QR con nombre y matrícula → PATCH rechazado 409 → anular y reemplazar). Cuentas locales de rol ingeniero y admin con claves aleatorias solo en variables de entorno, datos del perfil ficticios. La primera pasada completa dio 21/24 por el entorno (sin Martin y con `E2E_USER` admin, cuando el 16 espera un ingeniero). El E2E 10 volvió a escribir modelos en `epanet/modelos/` del repositorio (hallazgo de 0A): se borraron.
  - `red_activa.inp` de las 5 redes: mismo sha256 antes y después.
  - **Bloque 5 (Docker), a nivel de base y archivos:** instalación de F8 creada con el código de F8 (`401fc24`, *worktree* aparte) y su `init` completo sobre `postgis/postgis:18-3.6`, con 4 redes, 1 848 resultados, 3 dictámenes y 1 reporte hechos con la API de F8. Actualización en sitio con el `init` de F27 (0005 → 0011), y restauración del respaldo anterior a F27 en una base nueva (0005 → 0011): en los dos casos, mismos conteos, los 3 dictámenes anteriores verificados con el mismo SHA-256 (`sin_documento_firmable`), y un dictamen nuevo firmado por un perfil ficticio. Guía, sección 5.8 y sección 8.
  - **Hecho cuando de F27:** criterio sin rechazo (desde 0007); incendio, diámetro e hidrantes por población y zona (0007 y 0008); un ingeniero validado firma y el PDF y el QR muestran nombre y matrícula (E2E y `test_f27_firma`); un firmado no se modifica, solo se anula y reemplaza (disparador, API y E2E); ejemplos auditados de nuevo con sus tests. **Cumplido.**
  - **CI de GitHub (PR #8 en borrador) en verde sobre `1638cbe` (bloque 3) y sobre `9465013`:** backend con **Valkey** y con **Redis** (980 passed, 4 skipped en cada uno), pre-commit, frontend (lint, Vitest, build), seguridad y **producción** (imágenes, compose con volúmenes nuevos, humo con el ejemplo limpio **APROBADO** y dictamen pendiente de firma, respaldo, simulacro de restauración y restauración en sitio "verificada" con humo OK).
- **No verificado / pendiente:**
  - la actualización desde F8 y la restauración del respaldo anterior a F27 **con el `docker-compose.prod.yml` y las imágenes** de F8 y F27 construidas aquí (`restore.sh`, Caddy, humo): no cupo en esta sesión. El CI corre el compose de producción con el código de F27 (volúmenes nuevos, humo, respaldo, simulacro y restauración en sitio);
  - la firma digital PAdES real (necesita contrato con una entidad acreditada por el ONAC);
  - segundo factor en la reautenticación (cuando exista en F2/F22); firma opcional del plan de visita y del análisis de cierre (el plan los deja como opcionales);
  - confirmar en el PC del usuario el cierre en menos de 20 s con su red de 5.000 nodos y la memoria de `/mapa` (de 0A).
- **Siguiente fase:** F11 (repositorio de modelos y almacenamiento de objetos; depende de F25, hecha), desde `fase/F27-reglas-y-firma` en una rama nueva `fase/F11-repositorio-modelos`.

### F27 (en curso, historial) — 5-dic-2026 — `fase/F27-reglas-y-firma` — `2f5f929`
- **Verificación del usuario en su PC (5-dic-2026) de F25 + F26 + F8** (punto 10 del paso 0A). Lo que encontró y lo que se hizo, punto por punto:
  1. **El informe previo de "Añadir red" agotaba el plazo** con redes de unos 5.000 nodos. Ahora es asíncrono (`087bd67`): la subida responde 202, la tarea `redes_tasks.analizar_importacion` (cola interactiva, límite propio) deja el progreso por etapa y la pantalla lo sondea con plazo y reintentos. Revisión de Alembic `0006_importacion_asincrona`.
  2. **Una red recién importada no se veía hasta reiniciar Martin** (caché en memoria). Teselas por red y por versión (`4053604`): funciones `mvt_red_nodos` / `mvt_red_tuberias` con `?red=<id>&v=<teselas_version>`; la versión cambia en cada importación (las redes que ya existían quedan en `inicial`, determinista). Por debajo de la z13 las teselas traen solo tanques, embalses y troncales.
  3. **Guía 5.6 equivocada** (`81f3419`): Valkey 9 no lee el RDB v12 de Redis 7.4 → volumen nuevo `valkey_data`; Grafana 12 chocaba con las fuentes que dejó Grafana 10 → `deleteDatasources`. Probado con Docker real sobre volúmenes viejos (guía, sección 8).
  4. **"Analizar un cierre" tardaba 84–131 s con 5.000 nodos** (`10fc526`): el análisis desactiva la calidad, simula a lo sumo 24 h y reutiliza la simulación base por huella del modelo. Medido aquí con 4.806 nodos, paso de 1 min, AGE, 72 h y reporte de 5 min: **~38 s → 6,5 s (primera vez) y 4,0 s (base reutilizada)**. En el PC del usuario se espera bajo 20 s: **por confirmar allí**.
  5. **Hueco de ~170 s sin logs al importar** (`1cf290b`): era la banda Monte Carlo de confianza dentro de la carga. Ahora la red se activa tras importar, simular y calcular N0–N3, y la banda va aparte en `simulacion_batch`; cada etapa queda en el log con su duración. 4.806 nodos: hasta activar la red **60,6 s → 10,1 s**.
  6. **Zona del cierre en `/watermain`** (`c962352`): polígono (envolvente de las tuberías del segmento con 15 m de margen) con doble codificación: relleno y borde continuo de alarma si hay nudos sin servicio, borde discontinuo de advertencia si no.
  7. **Sectores de `[TAGS]`** (`087bd67`): se importan a `nodos.sector` y `sectores_hidraulicos` con su polígono; el informe previo los cuenta. Los símbolos de válvulas e hidrantes quedan anotados en F24a.
  8. **Memoria del navegador en `/mapa`:** la reducción está en `4053604`: cada tesela trae una sola red y, por debajo de la z13, solo tanques, embalses y troncales; `/mapa` no carga ningún GeoJSON completo de la red. Medido aquí después del cambio (Chromium sin GPU, build de producción, CDP `JSHeapUsedSize` tras recolectar basura y RSS de los procesos de renderizado): al abrir, 15,1 MB de heap y ~312 MB de RSS; con Cereté (19 nodos), 16,9 MB / 321 MB; con la red sintética de **4.806 nodos**, **19,8 MB / 368 MB**, y tras acercar 4 pasos y alejar 6, 20,7 MB / 405 MB (el heap de JS casi no crece; lo que sube es la memoria de las teselas y del dibujo). **No hay medición de antes** con el mismo método (la del usuario fue en su PC): confirmar allí con su red. Anotado para F23 (medición vigilada) y F24a.
  9. **Casilla de demostración:** se propone marcada si el título del modelo dice "demostración" o "demo" (`087bd67`).
- **Paso 0B, norma:** el mensaje traía el marcador `[PEGAR AQUÍ …]` en vez del texto, y desde la nube no se llega a las fuentes oficiales. `docs/normativa/RES_0330_2017_extractos.md` tiene las precisiones del usuario palabra por palabra, la **tabla de cotejo** y cómo se mide el "área" de las tolerancias (Σ L/2 por nudo, bandas anidadas), y **no inventa ninguna cifra**. Resultado: arts. 61 y 62 difieren del plan (faltaban las tolerancias), el caudal y los hidrantes simultáneos están en el art. 70 (no 71) y el número de hidrantes difiere, K1/K2 en el art. 47 par. 2, art. 72 (diámetro del hidrante) es nuevo sin cifra; diámetro mínimo, dotación y pérdidas **sin cotejar**.
- Hecho de F27 (`b2478fe`, `55e5ee6`; revisión `0007_reglas_tipo_fuente`):
  - **Tipo de fuente** por regla (normativa, criterio técnico, criterio operativo) con artículo y cita, o justificación; **solo una regla normativa confirmada, de diseño, rechaza**: cualquier otro incumplimiento baja a advertencia (en el motor, no en la vista). Velocidades, presión residual en incendio, edad, empalmes y validaciones pasan a criterio. El hallazgo, el panel y el dictamen muestran el tipo.
  - **Tolerancias por área** de los arts. 61 y 62 (observación dentro de la banda, incumplimiento fuera).
  - **Reglas por población, zona y altitud** (`elegir_regla`, la más exigente que aplica): diámetro mínimo urbano/rural, caudal de incendio por población, hidrantes simultáneos por población y tipo de zona, distancia de hidrantes solo en zona residencial (en otras, la que declare el proyecto). La auditoría pide zona y tipo de zona; sin ellos, advertencia con supuesto declarado.
  - **Incendio con N hidrantes simultáneos** (los N hidrantes con menor presión en QMH, separados por la red), con caudal total, criterio, supuestos e interpretación ("no es adicional a la QMH").
  - **Comprobaciones de valores declarados** (dotación por altitud, K1, K2, pérdidas; reglas **pendientes** hasta el texto literal) y **capacidad de lavado a 1,8 m/s** (art. 92A, de operación: observación, nunca rechazo).
  - Nueva auditoría de `epanet/ejemplos` (pruebas): el limpio sale "con observaciones" mientras las reglas declaradas estén pendientes y "Aprobado" al confirmarlas; el rechazado lo es solo por T4 (diámetro), J4 queda como observación. Guion de la demostración actualizado.
- Verificación:
  - pytest **948 passed, 2 skipped** (PostgreSQL 18.6 + PostGIS 3.6 en 5433, Valkey 9, worker Celery con el código nuevo). La primera pasada dio 9 fallos de pruebas de guarda (límite de la tarea nueva, sesión propia en `redes_alta`, cabeza de Alembic, nombres antiguos en la compatibilidad de Grafana, `teselas_version` al azar que rompía la igualdad legado/nuevo de F9, y la marca de demostración de la v9 que esta sesión había quitado en la base de pruebas): corregidos en `eaef633`.
  - `ruff check`, `ruff format --check`, `mypy` (125 archivos) y `pre-commit run --all-files` en verde.
  - Frontend en Node 24.23.0 (contenedor): `npm run lint` (0 problemas), Vitest **43/43**, `npm run build` OK.
  - E2E de Playwright **23/23** sin reintentos (`--retries=0 --trace off`) contra el build de producción de Next (`next start`), la API y un worker con el código de F27 sobre `aquality_dev`, Martin 1.16.1 y `E2E_MAPA_BASE_LOCAL=1`, con una cuenta local de rol ingeniero creada para la corrida (credenciales solo en el entorno). Antes, contra `next dev`, 20/23: el 10 ("Añadir red") esperaba las teselas sin estilo de mapa base (no usaba `E2E_MAPA_BASE_LOCAL`; corregido en `5cd86bc`), y el 17 y el 19 los tapaba el panel de desarrollo de Next. **No hay E2E de firma**: la firma no está hecha. Hallazgo: en una pila sin Docker, el E2E 10 escribe el modelo nuevo en `epanet/modelos/` del repositorio (el código usa `ROOT_DIR/epanet/modelos`, que en Docker es el volumen); se movió fuera al terminar.
  - `red_activa.inp` de las 5 redes con el mismo sha256 antes y después.
  - **CI de GitHub (PR #8 en borrador, solo para el CI; el #7 se cerró sin fusionar) en verde sobre `2f5f929`:** backend con **Valkey** y con **Redis** (946 passed, 4 skipped en cada uno), pre-commit, frontend (lint, Vitest, build), seguridad y **producción**: imágenes, compose con volúmenes nuevos, humo OK, respaldo, simulacro de restauración OK y restauración en sitio "verificada" con humo OK (respaldos hechos en F27). La primera corrida (`301b3f5`) falló en dos cosas que no se vieron en local y se corrigieron en `2f5f929`:
    - la clave foránea de `sectores_hidraulicos` sin `ON DELETE`: borrar una red con sectores fallaba (la fixture de v9 no limpiaba y la red quedaba sin la marca de demostración); ahora `ON DELETE CASCADE` como nodos y tuberías;
    - el humo auditaba el ejemplo sin zona ni valores declarados: con F27 esas comprobaciones quedan sin evaluar. Ahora declara lo mismo que el formulario.
- **Pendiente (F27 sigue `en curso`):**
  - **Texto literal de la Res. 0330** (lo entrega el usuario): pegarlo en el archivo de extractos, rehacer el cotejo y confirmar o corregir dotación, K1/K2, pérdidas, diámetro mínimo y el diámetro del hidrante (art. 72, hoy inactiva).
  - **Perfil profesional** (matrícula COPNIA, certificado de vigencia, firma escaneada, validación por el administrador, aviso de vencimiento): no empezado.
  - **Firma electrónica del dictamen** (reautenticación, declaración de responsabilidad, huella que incluye al firmante, QR con nombre y matrícula, inmutabilidad con anular/reemplazar, bitácora) y su **E2E de firma** con datos ficticios: no empezados.
  - **Aval del conjunto de reglas**, texto de responsabilidad en la plataforma y preparación para **PAdES**: no empezados.
  - **Docker de producción de F27 en este entorno:** el compose con volúmenes nuevos, el humo y la restauración en sitio corrieron en el CI (arriba), pero **la actualización desde una instalación de F8 con datos y la restauración de un respaldo anterior a F27 no se corrieron** (sí la guía 5.6 con volúmenes viejos reales de Redis 7.4 y Grafana 10). Va al cierre de F27.
  - Confirmar en el PC del usuario: el cierre en menos de 20 s con su red de 5.000 nodos y la memoria de `/mapa`.
  - **Siguiente chat:** continuar F27 desde `fase/F27-reglas-y-firma` (la fase siguiente de la tabla no empieza mientras F27 esté `en curso`), en este orden: texto literal y cotejo si el usuario lo trae, perfil profesional, firma electrónica con su E2E, aval de reglas y PAdES, y la verificación Docker que falta.

### F8 — 4-dic-2026 — `fase/F08-particionado` — `1f0fb0e` (docs: `38d298a`)
- Hecho (desde F26 `14d7e23`, sin reutilizar otras ramas; **se adelantó a F27**, de la que dependía en la tabla, porque el usuario lo pidió expresamente; F8 no usa nada de F27):
  - **Particionado nativo mensual de PostgreSQL 18** ([ADR 0013](../adr/0013-particionado-mensual-y-simulacion-incremental.md)), sin `pg_partman`, `pg_cron`, TimescaleDB ni ninguna extensión: igual en servidor propio, Amazon RDS y Azure Flexible Server. `resultados_simulacion` y `telemetria_raw` por `timestamp`, `mediciones_campo` por `fecha_hora` (no tiene `timestamp`). Particiones `<tabla>_pAAAAMM` con límites en UTC y una `<tabla>_pdefecto` para que ninguna inserción falle; la clave primaria pasa a `(id, columna de partición)`.
  - **Revisión de Alembic `0005_particionado_mensual`**, que convierte las tablas **con sus datos** en una transacción: renombra la tabla vieja, crea la particionada, crea las particiones de los meses con datos y de −1 a +3 meses, copia, **comprueba que los conteos coinciden (si no, aborta)**, recrea claves, índices, foráneas, comentarios, permisos y vistas dependientes, conserva la secuencia de `id` y borra la vieja. Solo avanza (como las demás). Funciones SQL propias: `aq_asegurar_particion_mes` (crea el mes y mueve a él lo que hubiera caído en la de defecto), `aq_retener_particiones` (borra particiones completas) y `aq_particion_columna`.
  - **Mantenimiento automático:** `api.services.particionado` (mypy estricto) y la tarea diaria de Celery `mantener_particiones` (beat 02:20, cola `general`), que también corre en el `init`: crea el mes en curso y los `PARTICIONES_MESES_ADELANTE` siguientes (3), aplica la retención y avisa si hay filas en la partición por defecto. **Retención configurable** por tabla (`RETENCION_RESULTADOS_SIMULACION_MESES`, `RETENCION_TELEMETRIA_RAW_MESES`, `RETENCION_MEDICIONES_CAMPO_MESES`; 0 = sin límite; por defecto solo la telemetría cruda, 1 mes, que ya se borraba a los 7 días con `limpiar_telemetria_raw`). En `docker-compose.prod.yml` y `.env.example`.
  - **Índice único duplicado (hallazgo de F10b) eliminado:** en `resultados_simulacion` queda solo `uq_resultados_municipio_nodo_ts`. **BRIN evaluado** con 7,2 millones de filas sintéticas (base desechable): en `resultados_simulacion` se queda el btree de `timestamp` (`MAX(timestamp)` 0,44 ms frente a 274 ms con BRIN; la simulación incremental y las series lo usan); en `telemetria_raw`, que solo se consulta por rangos recientes, BRIN reemplaza al btree (240 kB frente a ~12 MB por mes).
  - **Simulación horaria incremental** (`epanet.simulator`): se sigue simulando la ventana de 24 h completa (EPANET necesita el arranque), pero solo se escriben las horas que no están guardadas. La huella SHA-256 del `.inp` va en `simulaciones.parametros.modelo_sha256`; si el modelo cambió (calibración, reemplazo) se reescribe la ventana completa. `simulate_municipio(..., incremental=False)` fuerza la reescritura. El resultado informa `escritura` (`incremental` / `ventana_completa`) y `horas_escritas`. El `ON CONFLICT` ya actualizaba `calidad` y `edad_agua` en el código de F26 (corregido antes): ahora tiene prueba.
  - `red_hidraulica.serie_nodo` en dos pasos (último `timestamp` y luego rango fijo) para que el planificador pode particiones.
  - `scripts/medir_particionado.py` (filas escritas, tiempo de guardado, `EXPLAIN` de las consultas de series con las particiones leídas). `tests/test_f08_particionado.py` (28 pruebas: conversión con datos desde 0004, base vacía, restauración de un `pg_dump` anterior y posterior a F8, portabilidad sin extensiones, mantenimiento y retención, volumen sintético de ~208 000 filas en 2039 con poda verificada y revertido, incremental, `ON CONFLICT`). Documentación: ADR 0013, sección 0 del roadmap ("Desde F8"), guía de respaldos 5.7 y 8.
- **Medición antes (F26) y después (F8)**, mismo PostgreSQL 18.6, 3 corridas horarias tras la inicial, medianas (`scripts/medir_particionado.py`):

  | Red | Filas escritas por corrida horaria | Guardado | Corrida total |
  |---|---|---|---|
  | v9 (1 592 nudos), antes | 38 208 (1 592 nuevas + 36 616 reescritas) | 1,422 s | 2,094 s |
  | v9, después | **1 592** (24 veces menos) | 0,049 s | 0,614 s |
  | BWSN2 (12 527 nudos, copia con `UNBALANCED CONTINUE 10`), antes | 300 648 | 10,482 s | 14,381 s |
  | BWSN2, después | **12 527** (24 veces menos) | 0,383 s | 4,045 s |

  `EXPLAIN (ANALYZE)` después: la serie de un nodo, la ventana de alertas y las horas guardadas leen solo `resultados_simulacion_p202612`; la agregación de telemetría descarta las demás particiones (`Subplans Removed: 2`); con el volumen sintético de los tests, una consulta de un mes lee una sola partición. **Conversión de una tabla grande:** 10 millones de filas sintéticas de `resultados_simulacion` (3,1 GB, 7 meses) en **34 s**; la base queda en 1,9 GB.
- Verificación:
  - pytest **900 passed, 2 skipped** (los 2 de `/app` conocidos) con PostgreSQL 18.6 + PostGIS en 5433, Valkey 9.0.8 y un worker Celery con el código nuevo. `ruff check`, `ruff format --check`, `mypy` (122 archivos) y `pre-commit run --all-files` en verde.
  - Frontend (sin cambios en F8) en Node 24: `npm run lint` (0 problemas), Vitest **36/36** y `npm run build`.
  - E2E **23/23** sin reintentos (`--retries=0 --trace off`) contra el compose de producción de F8 (https://localhost), cuenta local `ingeniero` creada para la corrida con las credenciales solo en el entorno, `E2E_MAPA_BASE_LOCAL=1`.
  - `red_activa.inp` de las 5 redes con el mismo sha256 antes y después.
  - **Docker real** (imágenes `api` y `frontend` de F8 y de F26 construidas con la CA del proxy solo en Dockerfiles temporales fuera del repositorio): compose de producción de F8 con volúmenes nuevos, 14 servicios arriba, `init` "0001 → … → 0005 (base nueva)", humo con `HUMO_BLOQUEO=1` **OK**. **Actualización con datos:** F26 con volúmenes nuevos + humo + filas de prueba en las tres tablas (1 848 resultados, 500 lecturas crudas de oct–dic, 40 mediciones de ago–dic) → respaldo → código F8 `up -d`: `init` 0004 → 0005, las tres tablas particionadas con los mismos conteos (la telemetría de octubre, 167 filas, se borró por la retención de 1 mes, como se espera), humo OK; la primera simulación después de actualizar reescribe la ventana (no hay huella previa) y las siguientes son incrementales. **Restauración en sitio del respaldo anterior a F8** sobre F8: "verificada" (1 dictamen, 1 reporte, 8 archivos, verificación pública), el `init` volvió a convertir con los mismos conteos, humo con bloqueo OK. **Simulacro** (sección 6 de la guía) OK con un respaldo hecho en F8 y con el anterior a F8.
- Pendiente o hallazgos:
  - **CI de GitHub (PR #7 en borrador, solo para el CI; el #6 se cerró sin fusionar) en verde sobre `4c29dde`:** backend con **Valkey** y con **Redis** (pytest 898 passed, 4 skipped en cada uno, PostgreSQL 18 + PostGIS 3.6, corpus de 28 redes), pre-commit, frontend (lint, Vitest, build), producción (imágenes, compose y humo, respaldo, simulacro y restauración en sitio) y seguridad. La primera corrida (`76bd17b`) falló en 2 pruebas de F10b que simulan `san_carlos` a la hora actual: con la simulación incremental, otra prueba ya había escrito esa hora y no quedaba nada por escribir. Se corrigieron las pruebas (fuerzan la ventana completa; comprueban transacciones, no la escritura incremental) y la de la partición por defecto, que no toleraba filas que deja `test_fase7` al correr la suite dos veces sobre la misma base (`4c29dde`; local: 900 passed, 2 skipped en la segunda pasada).
  - **No probado:** PostgreSQL gestionado real (RDS, Azure Flexible Server) con las tablas particionadas; el particionado nativo y las funciones plpgsql no usan nada que esos servicios no ofrezcan, pero no se corrió allí. Volúmenes de cientos de millones de filas reales (solo sintéticos en tests y en bases desechables).
  - **F27 sigue pendiente** y es la siguiente fase según la tabla (la primera `pendiente` con dependencias cumplidas).
  - Una base convertida no vuelve a 0004 con Alembic: la vuelta atrás es restaurar el respaldo previo (guía 5.7).

### F26 — 4-dic-2026 — `fase/F26-actualizacion-plataforma` — `274456b`
- Hecho (desde F25 `c4ed861`, sin reutilizar otras ramas; un commit por bloque):
  - **Paso 0 (`143c9d5`), mejoras de la auditoría vistas con "Altos de las Acacias":**
    - regla **`HIDRANTE_DIST_MAX`** (300 m citados de la Res. 0330 de 2017) en el motor normativo, **pendiente de confirmación del ingeniero**: un hidrante es un nudo con la etiqueta `HIDRANTE` en `[TAGS]`; cada zona del proyecto a más de D/2 por la red del hidrante más cercano da un hallazgo "falta un hidrante". Mientras la regla esté pendiente, un diseño sin hallazgos sale "con observaciones" (1 parámetro por confirmar); confirmada, "Aprobado". Los ejemplos de `epanet/ejemplos` llevan hidrantes;
    - **`INCENDIO_CAUDAL`:** la discrepancia 10 L/s (investigación) frente a 5 L/s (migración 022) **no cambia el valor**: queda anotada en la regla (`audit_rules.aviso_revision`) y "Reglas normativas" la muestra con ▲; guardar la regla (decisión del ingeniero) borra el aviso;
    - **radio de empalme por defecto de 5 m a 2 m** (con 2 m salían exactamente los empalmes declarados); el panel muestra el radio usado y la distancia de cada candidato;
    - advertencia **`MALLA_DE_PASO`** si el agua pública entra por un empalme y sale por otro (sugiere un solo empalme o válvulas de retención);
    - **identificadores de más de 31 caracteres:** el lector común los lista con sección y línea en el informe previo (antes, error en inglés de WNTR); la auditoría los muestra como `ID_LARGO_EPANET`;
    - revisión de Alembic **`0004_reglas_hidrantes_y_avisos`**.
  - **Bloqueo de dependencias (`94e837d`):** `requirements-*.txt` solo con rangos (origen; WNTR fijo a propósito); versiones exactas con huellas SHA-256 en `requirements-api.lock`, `requirements-worker-ml.lock` (resuelto con el de la API como restricción: mismas versiones compartidas) y `requirements-dev.lock`, regenerables con `scripts/bloquear_dependencias.sh` (uv). Las imágenes instalan con `pip install --require-hashes --no-deps`.
  - **Python 3.14 + Debian 13 (`bb4ce67`):** `python:3.14-slim-trixie` en `api` y `worker-ml` (también la de IA: PyTorch 2.15 CPU, neuralforecast 3.4 y numba 0.68 ya soportan 3.14, no hizo falta dejarla en 3.13), ruff/mypy en `py314`, CI en 3.14. Antes de cambiar se comprobó en 3.14 WNTR 1.5.0 (sin rueda: se compila con gcc/g++ en la etapa de construcción), pandas 2.3.3 (no 3.0), NumPy 2.5, psycopg 3.3, pyproj 3.8, Pydantic 2.14, SQLAlchemy 2.1 y Celery 5.7. bcrypt 5.1: el código ya truncaba a 72 bytes de forma explícita (F10a), sin cambios.
  - **Node 24 LTS (`b43ac2f`):** imágenes del frontend (`node:24.23.0-alpine`), todos los jobs del CI, `engines` `>=24 <25`.
  - **PostgreSQL 18 + PostGIS 3.6 (`b5eee99`)**, fijada por digest; **volumen nuevo `postgres18_data`** montado en `/var/lib/postgresql` (lo exige la imagen 18); el de 15 queda intacto como vuelta atrás y los datos pasan con respaldo → restauración (guía 5.6).
  - **Servicios (`3ad4b13`):** Valkey 9.0.8 como broker (el servicio sigue llamándose `redis`; `redis-server`/`redis-cli` existen en las dos imágenes), Martin 1.16.1 (`ghcr.io`, misma configuración), Grafana 12.4.16 (sin descarga de plugins preinstalados), Caddy 2.11.9, Uptime Kuma 2.5.13 (mismo healthcheck); todo por etiqueta y digest, ninguna `latest`; imagen de desarrollo `aquality/backend-dev:f26`. CI: matriz **Valkey 9.0 / Redis 7.4** en el job de backend. Avisos de terceros regenerados desde la imagen `worker-ml`.
  - **Servicios gestionados (consultado el 4-dic-2026, [ADR 0012](../adr/0012-versiones-de-la-plataforma.md)):** RDS PostgreSQL 18 con PostGIS 3.6.3; Azure Flexible Server PostgreSQL 18 (GA) con PostGIS 3.6.4; ElastiCache Valkey 7.2–9.1 (Redis OSS solo hasta 7.1); Azure Managed Redis 7.4 GA (Azure Cache for Redis en retiro). PostgreSQL 18 + PostGIS 3.6 es la más alta común con PostGIS.
  - `tests/test_f26_paso0.py` y `tests/test_f26_plataforma.py` (bloqueos con huellas, Python 3.14 sobre trixie, Node 24, compose sin `latest`, volumen de 18, matriz del CI). `scripts/comparar_simulaciones.py`. Documentación: ADR 0012, guía de respaldos 5.6, sección 0 del roadmap, README, arquitectura, sección 1.4 de este plan.
- Verificación:
  - **Simulación antes/después** (`scripts/comparar_simulaciones.py`, tolerancia `|d − a| ≤ atol + 1e-6·|a|` con atol 1 mm de presión, 0,001 L/s y 0,001 h de edad): 46 redes (5 de `epanet/modelos`, 13 sintéticas y las 28 públicas del corpus) entre Python 3.11.18 / pandas 2.2.3 / NumPy 2.4.6 y Python 3.14.6 / pandas 2.3.3 / NumPy 2.5.5 con WNTR 1.5.0: **46/46 coinciden, diferencia máxima 0** en presión, caudal y edad.
  - pytest **872 passed, 2 skipped** en Python 3.14 con PostgreSQL 18.6 + PostGIS 3.6.4 (5433), worker Celery y **Valkey 9.0.8**; otra vez **872 passed, 2 skipped** con **Redis 7.4.12**; `CORPUS_OBLIGATORIO=1` con las 28 redes. `comparar_esquemas` idéntico en PostgreSQL 18. Los clientes `pg_dump`/`pg_restore` de 18 se usaron desde la imagen (apt.postgresql.org bloqueado aquí). `ruff check`, `ruff format --check`, `mypy` (119 archivos) y `pre-commit run --all-files` en verde.
  - Frontend en **Node 24.23.0** (contenedor oficial): `npm ci`, `npm run lint` (0 problemas), Vitest **36/36** y `npm run build`.
  - E2E contra el compose de producción de F26 (Caddy en https://localhost, cuenta `ingeniero` local con las credenciales solo en el entorno, `E2E_MAPA_BASE_LOCAL=1`, `--retries=0 --trace off`): primera corrida 21/23 (el E2E 7 contaba también las reglas operativas como pendientes del dictamen: corregido en `274456b`; y el 11, ver hallazgos), después **23/23**.
  - `red_activa.inp` de las 5 redes con el mismo sha256 antes y después.
  - **Docker real:** imágenes `api` (863 MB), `worker-ml` (3,1 GB) y `frontend` (336 MB) de F26 construidas con la CA del proxy solo en Dockerfiles temporales fuera del repositorio. Instalación de **F25 con PostgreSQL 15 + Redis 7.2** con datos del humo → respaldo → **actualización a F26** (PostgreSQL 18 en el volumen nuevo, Valkey 9 leyendo el volumen de Redis 7.2): 14 servicios `healthy` (también Martin, Grafana 12 con sus datasources y tableros provisionados, y Uptime Kuma 2), `init` "0004 (base nueva)", humo con `HUMO_BLOQUEO=1` **OK** (incluye `/tiles` 401 sin sesión, tesela con sesión y tabla no publicada en 404 con Martin 1.16); **restauración en sitio del respaldo anterior a F26** "verificada" (1 dictamen, 1 reporte, 8 archivos, verificación pública), mismos conteos que en 15 (77 nodos, 1 848 resultados…), Alembic 0003 → 0004, humo OK y el volumen de 15 intacto; **simulacro** (sección 6 de la guía) OK con el respaldo anterior a F26 y con uno hecho en F26; `worker-ml` (perfil `ml`) arriba en Python 3.14.10.
- Pendiente o hallazgos:
  - **CI de GitHub (PR #6 en borrador, solo para el CI; el #5 se cerró sin fusionar) en verde sobre `2280bde`:** backend con **Valkey 9.0.8** y con **Redis 7.4.12** (pytest 870 passed, 4 skipped en cada uno, Python 3.14, PostgreSQL 18 + PostGIS 3.6, corpus de 28 redes con `CORPUS_OBLIGATORIO=1`), pre-commit, frontend en Node 24 (lint, Vitest, build), producción (imágenes, compose y humo, respaldo, simulacro y restauración en sitio) y seguridad.
  - **Reglas pendientes del ingeniero:** confirmar `HIDRANTE_DIST_MAX` (300 m) contra el texto de la Res. 0330 y decidir el caudal de incendio (5 o 10 L/s). Hasta entonces los dictámenes sin hallazgos salen "con observaciones".
  - **E2E 11 intermitente:** falló una vez (volvió al login tras borrar la cookie de acceso) y pasó solo y en la corrida completa siguiente. Parece una carrera entre la renovación de la sesión de la página anterior y la navegación (el *refresh* es rotativo); se revisa en F23 si reaparece.
  - **No probado:** la migración de los datos internos de Grafana 10 → 12 y de Uptime Kuma 1 → 2 (por el límite de descargas de Docker Hub en este entorno, la instalación de F25 corrió con esos servicios ya en F26; no se respaldan); servicios gestionados reales en AWS y Azure; la imagen de desarrollo `Dockerfile` no se construyó (sí `Dockerfile.prod`, que comparte base y bloqueo).
  - **Preexistente, fuera de F26:** el datasource "Aquality BI (Read-Only)" de Grafana usa el rol `grafana_bi`, que a propósito no se crea (`sql/legacy/011_bi_readonly_user.sql`): su prueba de conexión falla. Quitarlo o crear el rol con clave del `.env` queda para F23.

### F25 — 4-dic-2026 — `fase/F25-importacion-universal` — `877a2cf`
- Hecho (desde F10b `40f14c8`, sin reutilizar otras ramas):
  - **Un solo servicio de ingesta ([ADR 0011](../adr/0011-ingesta-unica-de-modelos.md))** en `src/api/services/ingesta/` (`codificacion`, `secciones`, `crs`, `lector`, `informe`), usado por "Añadir red" y por la auditoría (`services/auditoria/ingesta.py` ya no tiene detección propia). Codificación: UTF-8 (con o sin BOM), UTF-16, Windows-1252 y Latin-1 sin perder tildes ni eñes. Lo que WNTR no entiende (p. ej. `[LEAKAGE]` de EPANET 2.3) se sanea y se declara en el informe; los avisos de WNTR salen resumidos en español, sin rutas temporales.
  - **"Añadir red" en dos pasos** (`services/redes_alta.py`, `routers/redes.py` sin SQL, `schemas/redes.py`): `POST /redes/importaciones` → informe previo (codificación, unidades, fórmula, coordenadas, elementos, diagnóstico topológico, simulación de prueba y lo no soportado) sin crear ninguna red → `POST /redes/importaciones/{id}/confirmar` con nombre, población (Art. 61, obligatoria), coordenadas o puntos de control y la marca de demostración → la red se crea inactiva y `redes_tasks` la importa, la simula y la activa. También `GET /importaciones/{id}`, `POST …/descartar`, `GET /redes/existentes`, `GET /redes/sistemas-coordenadas` y `PATCH /redes/{id}`; `require_role` en todos.
  - **Nombres (alcance de F13 adelantado):** código transliterado (`Cereté` → `cerete`), sufijo único si choca con otra red (`_2`), reemplazo solo eligiendo la red y escribiendo su nombre exacto (el modelo anterior va a `backups/`). Ningún nombre nuevo con `municipio`.
  - **Coordenadas:** catálogo comprobado contra pyproj al cargarse (9377, 3114–3118, 11114–11118, las 32 cuadrículas urbanas 6244–6275, 4686, 20046, WGS84 y UTM 17N–19N/18S–19S), detección por plausibilidad con elección del usuario si hay ambigüedad (las equivalentes a menos de 10 m se agrupan, p. ej. la cuadrícula de Medellín y el origen Bogotá), coordenadas locales con dos o más puntos de control (Helmert 2D con residuo informado) y redes sin coordenadas (se importan y se simulan, sin mapa). La red se guarda reproyectada a WGS84; el `.inp` conserva sus coordenadas.
  - **Fidelidad:** unidades (las 10 de EPANET), H-W, D-W (rugosidad en milipies con GPM, como EPANET) y C-M; paso hidráulico, de patrón y de calidad del modelo (no se fuerza 1 h); duración distinta de 24 h informada; controles, reglas, curvas, válvulas de todos los tipos, emisores, calidad (edad, químico, traza) y PDD. La simulación de prueba del informe corre la ventana del modelo hasta 48 h; un alto de EPANET (`HALT`, `UNBALANCED STOP`) sale como "no apto para simular" con el motivo en español (`epanet.simulator.correr_epanet`).
  - **Escala:** sin límites fijos en el frontend (`useNodosRed` y `useTelecontrol` siguen el cursor con `traerTodasLasPaginas`; la lista de telecontrol muestra de a 200 filas). `/red/nodos` y `/red/tuberias` paginan por cursor (`despues_de` → `siguiente`, hasta 10 000 por página). El mapa de la red sigue en teselas de Martin.
  - **Rendimiento (encontrado al medir):** el importador hacía pertenencias contra `wn.node_name_list` (WNTR la reconstruye en cada acceso: O(n²)); ahora usa un `set` (BWSN2: 17,6 s → 1,7 s). Justo después de una carga masiva el planificador de Postgres estimaba 1 fila y `check_alertas` tardaba 21 s en Net6: `persistir_modelo` corre `ANALYZE nodos, tuberias` en la misma transacción (0,18 s). Lo mismo en `tasks/calibration.py`.
  - **Revisión de Alembic `0003_importacion_universal`:** `municipios.es_demostracion` (las redes `cerete` y `red_cerete_profesional_v9` quedan marcadas), `crs_origen`, `georreferencia`, tabla `importaciones_red` y `nodos.geom` opcional.
  - **Red de demostración visible:** insignia en la barra superior y en el selector de redes (nombre accesible igual al de la red; la marca va como descripción), casilla en "Añadir red", `/municipios` la devuelve, aviso en la hoja de visitas (`visitas_pdf`) y en el reporte PDF (`report_tasks`), con pie "(red de demostración)". El dictamen no cambia (es de un proyecto auditado, no de una red).
  - **Corpus en CI** (`tests/corpus/`): 13 casos sintéticos versionados (generador con `--revisar`; Latin-1, Windows-1252, los orígenes MAGNA-SIRGAS, cuadrícula urbana, GPM + D-W + emisores + todas las válvulas, CMH + PDD + cloro, sin coordenadas, coordenadas locales, `[LEAKAGE]`, bloqueante) y 28 redes públicas en `manifiesto.json` con fuente, licencia y SHA-256: Net1–3 (MIT), Net6 (BSD), C-Town, KY1–KY15, L-Town, 6 de Exeter y BWSN2 (la más grande, 12 523 nudos). `descargar.py` (solo biblioteca estándar) las baja en el CI con caché; el CI falla si falta una (`CORPUS_OBLIGATORIO=1`). Licencias y cómo cargar `cerete_demo_v10` en `tests/corpus/README.md`.
  - Frontend: `AnadirRedPanel` reescrito por pasos (`InformePrevioVista`, `CoordenadasForm`, lógica en `useImportacionRed`), `InsigniaDemostracion`, `lib/api/paginar.ts`.
  - `scripts/medir_importacion.py`: mide informe, importación, simulación de 24 h, nodos paginados, válvulas y teselas de Martin (`MARTIN_URL`).
  - **Tests:** `test_f25_ingesta.py`, `test_f25_alta_red.py` (flujo completo con la tarea en proceso) y `test_f25_corpus.py` (cada red del corpus: lectura, informe, simulación; se salta lo que no esté descargado salvo con `CORPUS_OBLIGATORIO=1`): 153 en total, incluidas las 10 unidades de caudal de EPANET (el mismo modelo con cada una: se nombra, la demanda se convierte bien y simula). `test_redes_upload_inp.py` (el alta de un paso) se borró. Vitest: `paginar`, `DeviceList`, `useImportacionRed` (36 en total). E2E nuevo `e2e/anadir-red.spec.ts`.
  - mypy estricto agrega `api.services.ingesta.*`, `redes_alta`, `auditoria.ingesta`, `schemas.redes`, `routers.redes` y `tasks.redes_tasks`.
  - Documentación: ADR 0011, sección 0 del roadmap ("Desde F25"), `tests/corpus/README.md`.
- **Medición con la red más grande disponible (BWSN2: 12 523 nudos, 14 831 enlaces; Postgres 16 local, Martin v0.8.0 en contenedor; copia con `UNBALANCED CONTINUE 10` porque el original se detiene, ver hallazgos):**

  | Operación | Tiempo |
  |---|---|
  | Informe previo (lectura, CRS, diagnóstico, simulación de prueba) | 2,6 s |
  | Importación a la base | 1,7 s (antes del arreglo O(n²): 17,6 s) |
  | Simulación de 24 h y guardado (300 648 resultados) | 12,6 s (antes de los dos arreglos: 209 s) |
  | `/red/nodos` completo paginado (3 páginas de 5 000) | 0,19 s |
  | Válvulas y bombas (telecontrol) | 0,006 s |
  | Teselas de Martin en zoom 14 (9 teselas que cubren la red) | nodos 0,08 s (604 KB), tuberías 0,06 s (637 KB) |

  No hay en el corpus redes públicas de 50 000 a 100 000 nudos con licencia o fuente estable: la medición a esa escala queda para F23 (la tarea de carga tiene el límite de 300 s de `worker-sim-interactivo`; extrapolando BWSN2, una red de 100 000 nudos simularía ~100 s).
- Verificación:
  - pytest **826 passed, 1 skipped** con Postgres 16 + PostGIS en 5433, Redis y un worker Celery con el código nuevo, más 1 fallo que no es del código: `test_calibracion.py::TestBackupINP` deja de saltarse porque el E2E 15 crea `/app/epanet/calibrados` en el host (ya anotado en F10a/F12/F10b; aquí tampoco se pudo borrar `/app`, el entorno exige confirmación humana). Los 10 tests de unidades de caudal se agregaron después de esa corrida y pasan aparte (10/10). `ruff check`, `ruff format --check`, `mypy` (118 archivos) y `pre-commit run --all-files` en verde.
  - `npm run lint` (0 problemas), `npm run build` y Vitest **36/36**.
  - E2E **23/23** sin reintentos (`--retries=0 --trace off`; cuenta `ingeniero` local creada para la corrida con las credenciales solo en el entorno; Martin real en un contenedor; `E2E_MAPA_BASE_LOCAL=1`), incluido el nuevo `anadir-red.spec.ts`: `.inp` en MAGNA-SIRGAS → informe previo (UTF-8, Hazen-Williams, EPSG:9377) → sin población no deja confirmar → confirmar como demostración → la red queda seleccionada en el mapa con la insignia y su centro en Cereté (−75,79; 8,885). Al correr la suite apareció que la insignia cambiaba el nombre accesible del ítem del selector ("Cerete Demostración") y rompía los E2E 13, 15 y 18a: corregido (`aria-label` con el nombre y la marca como descripción).
  - `red_activa.inp` de las 5 redes con el mismo sha256 antes y después.
  - **Docker real en este entorno:** imágenes `api` (885 MB) y `frontend` (285 MB) de F25, construidas con la CA del proxy del entorno solo en las etapas de compilación (Dockerfiles temporales fuera del repositorio; la imagen final no la lleva). Compose de producción con volúmenes nuevos: `init` 0 aplicando `0002 → 0003_importacion_universal`, 14 servicios arriba, `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` **OK (14/14)**; el reporte PDF de Cereté sale con "RED DE DEMOSTRACIÓN" y el pie "(red de demostración)". Además, contra la API de producción: subir `magna_9377_cerete.inp` → informe apto con EPSG:9377 → confirmar → la tarea en `worker-sim-interactivo` activó la red en (−75,790; 8,886) marcada como demostración.
- Pendiente o hallazgos:
  - **CI de GitHub (PR #5 en borrador, solo para el CI; el #4 se cerró sin fusionar) en verde sobre `58977c2`:** backend (pytest 834 passed, 4 skipped, con las 28 redes del corpus descargadas y verificadas por SHA-256 y `CORPUS_OBLIGATORIO=1`), pre-commit, frontend (lint, Vitest, build), producción (imágenes, compose y humo) y seguridad. La subida de cobertura a Codecov sigue fallando por falta de token (no bloquea; ya pasaba antes).
  - **Licencias no verificadas:** KY1–15, L-Town, C-Town (conjunto BATADAL), Exeter y BWSN2 no tienen licencia de datos explícita o su página no respondió desde aquí (uky.edu, exeter.ac.uk, zenodo.org, batadal.net). No se versionan: el CI las descarga y comprueba el SHA-256. Si alguien confirma una licencia por escrito, se actualiza el manifiesto.
  - **BWSN2 se detiene en EPANET** (`UNBALANCED STOP` a las 27:00, con el modelo tal cual): el informe la marca no apta para simular, con el motivo. Es una propiedad del modelo, no de la importación.
  - **`cerete_demo_v10`** (ODbL, solo en el PC del usuario) no se sube al repositorio ni se probó aquí: cómo cargarla está en `tests/corpus/README.md`.
  - **Para la auditoría (fuera de F25):** la ingesta dice "apto" para una variante de proyecto que solo resulta inviable en la simulación acoplada con la red operativa (caso Z4 de `altos_acacias` revisado en otra sesión). La auditoría necesita esa etapa acoplada; el informe previo no la sustituye. EPANET limita los identificadores a 31 caracteres: el informe lo avisa.
  - Para F8: las restricciones únicas duplicadas de `resultados_simulacion` (anotado en F10b) siguen.

### F10b — 1-dic-2026 — `fase/F10b-capa-datos` — `5aaa362`
- Hecho (desde F10a `412678b`, sin reutilizar otras ramas):
  - **Un solo acceso a datos ([ADR 0010](../adr/0010-capa-de-datos-psycopg3.md)):** `api.core.conexion.crear_engine` crea el único *engine* de SQLAlchemy 2 con el driver **psycopg 3** (`psycopg[binary]==3.3.8`; `sqlalchemy` sigue en 2.0.23). `DATABASE_URL` se sigue escribiendo como `postgresql://…` (la usan también `pg_dump` y los scripts); `url_sqlalchemy` la traduce a `postgresql+psycopg`. Parámetros enlazados en el cliente (`psycopg.ClientCursor`): con el enlace en el servidor de psycopg 3 fallaban consultas `text()` que reutilizan un parámetro con tipos distintos (`:u` como `varchar` y en `:u || '@…'`), visto en la suite. Lo usan también `alembic/env.py`, `scripts.migraciones`, `comparar_esquemas`, `generar_base_alembic` y los tests de F9.
  - **psycopg2 eliminado:** `src/db/` borrado, `simulator.py` e `importer.py` reescritos sobre la sesión única, `psycopg2-binary` fuera de `requirements-core.txt`, avisos de terceros (psycopg 3 es LGPL-3.0, sin modificar; la conclusión de licencias no cambia) y `Dockerfile.prod`. `grep -r psycopg2 src/` no devuelve nada (lo comprueba un test).
  - **COPY binario** (`api.core.copia`): `crear_tabla_temporal` (`ON COMMIT DROP`) + `copiar_filas` (`COPY … FROM STDIN (FORMAT BINARY)`) sobre la conexión de la misma sesión y un `INSERT … SELECT … ON CONFLICT` desde la temporal. Identificadores con `psycopg.sql.Identifier` y tipos de una lista cerrada; los errores del driver salen como excepciones de SQLAlchemy (`IntegrityError`…). Lo usan `simulator.guardar_resultados` (las 24 h en una sola carga) y el importador (nodos y tuberías; los patrones, pocos, con un `INSERT` por lotes).
  - **Sesiones:** `get_db` es una sola función (`api.deps` la reexporta). Los 9 `SessionLocal()` de routers pasaron a `Depends(get_db)` (`kpis`, `overview`, `balance`, `calidad`, `telemetria` y el WebSocket de `scada_control`, que termina la transacción de lectura en cada envío para devolver la conexión al *pool*); al tocarlos, el SQL de `balance`, `calidad` y `telemetria` pasó a `services/` (`balance_hidrico`, `calidad_agua`, `telemetria_ingesta`, con `ErrorDeDominio`). Los 7 de `services/simulaciones.py` y `services/municipios.py` reciben la sesión como parámetro (se borraron `crear_registro` e `insertar_resultados_bulk`, sin uso; nuevo `municipios.id_por_codigo`). Todas las tareas de Celery, el `init`, `health`, `bitacora` y `security` usan el *context manager* común `api.core.database.sesion_de_tarea()` (commit al salir bien, rollback ante una excepción, conserva lo que la tarea confirmó antes de relanzar). `vacuum_analyze_bi` usa una conexión AUTOCOMMIT del mismo *engine* (VACUUM no corre en transacción; antes mezclaba la sesión con `execution_options(autocommit=True)`). `SessionLocal` solo existe dentro de `api.core.database` (test).
  - **Simulador:** `simulate_municipio(…, db=None)`: con sesión escribe en la transacción de quien llama sin confirmar; sin ella abre `sesion_de_tarea`. Registro, resultados y alertas se confirman juntos (antes `check_alertas` confirmaba a mitad). `check_alertas` y `ServicioNormativo` usan la misma sesión.
  - **Importador (sin el alcance de F25):** etapa de lectura (`leer_modelo` → `ModeloRed` con `NodoModelo`, `EnlaceModelo`, `PatronModelo`, `srid`, estadísticas y omitidos) separada de la persistencia (`persistir_modelo(db, red, modelo, recreate)`). **Punto de conexión de F25:** el servicio único de ingesta entregará el mismo `ModeloRed`; la geometría ya se arma con `ST_Transform(ST_SetSRID(…, srid), 4326)` (con 4326 es la de siempre), así que F25 solo informará el SRID detectado. La lectura sigue igual (UTF-8 con `errors="ignore"`, coordenadas tal cual): codificación, unidades y CRS llegan en F25. La carga de una red nueva (`redes_tasks`) importa y simula en la misma sesión con commits explícitos.
  - **`/auth/refresh` (heredado de F10a):** con un *refresh* inválido, ausente o reutilizado el 401 (RFC 9457) lleva los `Set-Cookie` que borran `access_token` y `refresh_token` (mismo `Path`, `Secure`, `HttpOnly` y `SameSite` con que se fijaron, también en el logout). Antes el borrado se hacía sobre la respuesta de éxito, que se descartaba al lanzar el error.
  - Documentación: ADR 0010 (y nota en el 0009), README (estructura de `src/`), sección 0 del roadmap ("Desde F10b": sin cambios de configuración) y casilla de la capa de datos del roadmap marcada.
  - **Tests:** `tests/test_f10b_capa_datos.py` (32): driver psycopg 3, traducción de URL, sin psycopg2 en `src/` ni en dependencias, `src/db` borrado, `SessionLocal` solo en `api.core.database`, routers sin sesiones propias, servicios sin abrir sesión, `get_db` único, `sesion_de_tarea` (confirma, revierte, conserva lo confirmado), COPY en la transacción (rollback la deshace, error de datos como `IntegrityError`, tipo no admitido rechazado, temporal borrada al confirmar), upsert de resultados (gana la simulación más reciente), simulación con y sin sesión, importador (lectura igual a WNTR, **misma red en la base que la importada por el `init`** —nodos, tuberías con geometría y patrones—, idempotente, SRID reproyectado, `importar` con sesión sin confirmar, red inexistente), 401 del refresh con borrado de las dos cookies (sin cookie y con sesión revocada), VACUUM fuera de transacción y parámetros enlazados en el cliente. Adaptado el test de F5 que simulaba una conexión psycopg2 (`check_alertas` sobre la sesión real, sin confirmar). **E2E 19** nuevo: sesión revocada desde otro cliente → `POST /auth/refresh` 401 → el navegador ya no tiene ninguna de las dos cookies → `/overview` lleva al login.
  - mypy estricto agrega `api.core.conexion`, `database`, `copia`, `api.deps`, `epanet.importer`, `epanet.simulator`, `services.municipios`, `simulaciones`, `calidad_agua`, `balance_hidrico`, `telemetria_ingesta` y `tasks.bi_maintenance_tasks`.
- **Medición (antes en F10a `412678b` con psycopg2, después con F10b; v9 = `red_cerete_profesional_v9`, 1592 nodos, en una base aparte con Postgres 16 local, mediana de 5 corridas):**

  | Operación | Antes | Después |
  |---|---|---|
  | Importar la red v9 (`importar`, incluye leer el `.inp` con WNTR, ~0,04–0,06 s) | 0,511 s | 0,091 s (5,6×) |
  | Guardar los resultados de una simulación de v9 (24 h, 38 208 filas), inserción en limpio | 1,397 s | 0,863 s (1,6×) |
  | Lo mismo sobre una ventana ya guardada (*upsert*, el caso horario) | 1,480 s | 0,835 s (1,8×) |

  Desglose del guardado después: el `COPY` de las 38 208 filas tarda ~0,03 s; ~0,82 s son del `INSERT … ON CONFLICT` en el servidor (mantenimiento de índices y claves foráneas de `resultados_simulacion`). **Hallazgo para F8:** la tabla tiene dos restricciones únicas idénticas sobre `(municipio_id, nodo_id, timestamp)` (`resultados_simulacion_municipio_id_nodo_id_timestamp_key` y `uq_resultados_municipio_nodo_ts`): cada fila mantiene dos índices iguales. Quitar una es una revisión de Alembic; queda para F8, que rehace esa tabla (particionado e inserción solo de las horas nuevas).
- Verificación:
  - pytest **691 passed, 2 skipped** (los 2 *skips* previos por rutas `/app/...`), con Postgres 16 + PostGIS en 5433, Redis y un worker Celery con el código nuevo; `ruff check`, `ruff format --check`, `mypy` (109 archivos) y `pre-commit run --all-files` en verde.
  - `npm run lint` (0 problemas), `npm run build` y Vitest 22/22 (el frontend no cambió, salvo el E2E nuevo).
  - E2E **22/22** sin reintentos (`--retries=0 --trace off`; cuenta `ingeniero` local creada para la corrida, con las credenciales solo en el entorno; Martin real en un contenedor; `E2E_MAPA_BASE_LOCAL=1`).
  - `red_activa.inp` de las 5 redes con el mismo sha256 antes y después.
  - "Hecho cuando" de F10b: `grep -r psycopg2 src/` sin resultados (con `__pycache__` borrado: los `.pyc` no se versionan) y suite completa en verde.
  - **Docker real en este entorno:** imágenes `api` de F10a (864 MB) y de F10b (881 MB; la rueda de psycopg 3 trae su libpq) y `frontend` (286 MB). (1) Compose de producción con **F10a** y volúmenes nuevos: humo OK y **respaldo cifrado con age** (clave desechable) con 1 dictamen, 1 reporte y 8 archivos. (2) `down -v` y compose de producción con **F10b y volúmenes nuevos**: `init` 0, 14 servicios arriba, `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK (14/14). (3) **Restauración en esa instalación del respaldo anterior a F10b** con `scripts/restore.sh`: "Restauración … verificada" (SHA-256 de dictamen, reporte y archivos y verificación pública), revisión `0002_enlace_visita_reimprimible`, y humo OK después (los registros nuevos siguieron la numeración del respaldo). Como antes, imágenes base de `mirror.gcr.io` y construidas sobre bases con la CA del proxy del entorno (solo local); `worker-ml` no se construyó aquí (PyTorch bloqueado; lo construye el CI).
- Pendiente o hallazgos:
  - **CI de GitHub (PR #4 en borrador, solo para el CI; el #3 se cerró sin fusionar) en verde sobre `d8865cb`:** backend (pytest 689 passed, 4 skipped; ruff, mypy, comparación de esquemas), pre-commit, frontend (lint, Vitest, build), producción (imágenes incluida `worker-ml`, compose, humo, respaldo, simulacro y restauración en sitio) y seguridad. La primera corrida (`3f28b4c`) falló solo en `test_f12_visitas.py::TestPresionEsperada::test_modelo_cambiado_invalida_la_simulacion`: la carrera con el worker real anotada en F10a (la simulación que encola el alta del plan terminaba después de que el test alteraba la huella del modelo y la reescribía). Corregida en `d8865cb`: el test espera a que esa tarea termine antes de simular en proceso. El commit de esta línea solo cambia el plan.
  - Para F8: las dos restricciones únicas duplicadas de `resultados_simulacion` (ver la medición).
  - Para F25: `src/api/routers/redes.py` ("Añadir red") todavía ejecuta SQL en el router; F25 lo reemplaza por el servicio único de ingesta, que se conecta en `epanet.importer.leer_modelo`.
  - Entorno local: el E2E 15 vuelve a crear `/app/epanet/calibrados` y `/app/reportes` en el host (ya anotado en F10a/F12); hay que borrarlo a mano antes de otra corrida de pytest para que el *skip* de `TestBackupINP` no se vuelva fallo. Aquí no se borró (el entorno exige confirmación humana para borrar `/app`).
  - **No verificado aquí:** el mapa base de CARTO (bloqueado), la imagen `worker-ml` (la construye el CI) y la medición con Postgres 15 de las imágenes (se midió con el Postgres 16 local).

### F10a — 30-nov-2026 — `fase/F10a-orden-estandar` — `411d120` (bloques 1–6 hasta `9c014b6`; paso 0: `f6a64de`)
- **Cierre (30-nov-2026, `411d120`):**
  - **Routers a `services/` (ADR 0009):** `scenarios.py` 902 → 232 líneas (`services/escenarios.py`), `calibration.py` 793 → 217 (`services/calibracion.py`), `scada_control.py` 651 → 240 (`services/telecontrol.py`), `red.py` 521 → 182 (`services/red_hidraulica.py`), `auth.py` 516 → 243 (`services/autenticacion.py`; las cookies siguen en el router). También los otros cuatro que pasaban de 300 líneas con lógica: `overview.py` 403 → 42 (`services/panel_general.py`), `alertas.py` 340 → 98 (`services/alertas.py`), `auditoria.py` 420 → 220 (`services/auditoria/proyectos.py`) y `visitas.py` 477 → 316 (solo endpoints; el encolado y la hoja PDF a `services/visitas_flujo.py`). Ningún router ejecuta SQL; los esquemas Pydantic pasaron a `api/schemas/`.
  - **`api.core.errores.ErrorDeDominio`:** los servicios no importan FastAPI; lanzan el error con código, mensaje y extensiones (`error_code`, `sugerencia`…) y `api.core.problemas` lo responde en RFC 9457 igual que el `HTTPException` anterior. `visitas.PlanError` hereda de él, así que el router de visitas ya no envuelve cada llamada en `try/except` (la sesión se cierra sin confirmar). Los routers que devuelven `dict` declaran `response_model=None` para que FastAPI serialice igual que antes.
  - **Sin cambios de contrato:** 89 llamadas (lecturas y casos de error de los nueve routers) contra el código anterior (`a32ba83`) y el nuevo sobre la misma base: mismos códigos, cabeceras y cuerpos (las dos diferencias eran ruido: el ETag de otra copia del mismo `.inp`, mismo SHA-256, y los contadores de login de la corrida anterior).
  - **Tests:** `tests/test_f10a_servicios.py` (79): reglas de cada servicio sin HTTP, el manejador de `ErrorDeDominio`, ningún router por encima de unas 300 líneas ni con SQL, servicios sin FastAPI y en mypy estricto. Los 9 servicios nuevos, `api.core.errores` y los esquemas nuevos están en la lista estricta de mypy.
  - **Volúmenes de producción:** decisión del usuario registrada (se quedan `aquality_*`): ADR 0008, decisiones de F10a, guía de respaldos y roadmap.
  - **Pendientes del registro resueltos:** Redis fijado en `redis:7.2-alpine` (última serie BSD) en los dos compose y en el CI (el digest o Valkey quedan para F20/F23); Grafana ya no usa `bmuser` (resuelto en el bloque 2, lo cubre `test_grafana_lee_credenciales_del_entorno`); aviso de lint heredado de `scripts/record-investor-demo.ts` corregido (lint sin avisos). `sql/legacy/README.md` conserva la ruta vieja de la guía de respaldos a propósito: la carpeta está congelada (sección 1.1).
  - Verificación del cierre: pytest **659/659** (2 *skips* previos por rutas `/app/...`), con Postgres 16 + PostGIS en 5433, Redis y un worker Celery; `ruff check`, `ruff format --check`, `mypy` (106 archivos) y `pre-commit run --all-files` en verde; `npm run lint` (0 problemas), `npm run build` y Vitest 22/22; E2E **21/21** sin reintentos (`--retries=0 --trace off`, cuenta `ingeniero` local con credenciales solo en el entorno, Martin real en un contenedor, `E2E_MAPA_BASE_LOCAL=1`); `red_activa.inp` de las 5 redes con el mismo sha256 antes y después; **Docker real:** imágenes `api` (827 MB) y `frontend` construidas, compose de producción con **volúmenes nuevos** (`aquality_*`): `init` 0, 14 servicios arriba y `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK (14/14). Como antes, imágenes base de `mirror.gcr.io` con la CA del proxy del entorno (solo local); `worker-ml` no se construyó aquí (PyTorch bloqueado; lo construye el CI). **CI de GitHub (PR #3 en borrador, solo para el CI) en verde sobre `411d120`:** backend (pytest, ruff, mypy, comparación de esquemas), pre-commit, frontend (lint, Vitest, build), producción (imágenes incluida `worker-ml`, compose, humo, respaldo, simulacro y restauración en sitio) y seguridad. El commit de este registro solo cambia el plan.
- Hecho antes del cierre (desde F9 `ced55ad`, sin reutilizar otras ramas; un commit por bloque):
  - **Bloque 1, orden del repositorio (`12f4ec3`):** borrados `archive/` (6.292 archivos), `lightning_logs/`, `output/`, `celery/` (estado del *beat*), `ia/` (modelos y dataset entrenados sobre simulación; ninguna imagen los copiaba), reportes y videos de Playwright, y las configuraciones que no son Claude Code (`.codex`, `.cursor`, `.cursorrules`, `.superpowers`, `opencode.json`, `skills-lock.json` de la raíz, `install.ps1`, `.github/skills`, `.github/hooks`); scripts sin uso (CLI legado, semillas con datos aleatorios, compuertas de la fase 7.5, utilidades de Cursor/MCP). `.agents/`: se conserva `skills/`; personas, flujos, contexto, plantilla MCP y reglas a `docs/archive/agents/`; lo vigente de las reglas quedó en `.agents/rules/aquality.md`. `src/`: una sola carpeta de tareas (`src/tasks` → `src/api/tasks`, con los mismos nombres registrados en Celery), `db_helpers` → `api/services`, `schemas` → `api/schemas`; eliminados `src/orchestrator` (código muerto), `src/cli.py` y `src/core/database.py` (sin uso). `src/db/database.py` (psycopg2) sigue hasta F10b. `.gitignore` ampliado. `src/scripts` se conserva: son los comandos de la imagen (`init`, migraciones, respaldo).
  - **Bloque 2, marca única y licencia (`8eb5d38`):** `frontend/blue360platform` → `frontend/aquality-web`, `frontend/bluemetrics-landing` → `frontend/aquality-landing`; texto visible, PDF, correos, logs (`[AQUALITY]`), tableros, app Celery `aquality`, contenedores `aq_*` y red `aq_red` del compose de desarrollo, paquetes npm. Valores por defecto `POSTGRES_DB=aquality` y `POSTGRES_USER=aquality_app` (también en Grafana, que ya no tiene `bmuser` ni una clave fija). **Decisión a confirmar:** el proyecto de compose de producción sigue llamándose `aquality`, así que los volúmenes son `aquality_*` y no `aq_*`: cambiarlo obligaría a migrar los volúmenes de toda instalación existente; el prefijo `aq_` se aplicó donde los nombres son explícitos (compose de desarrollo). Compatibilidad: `scripts/compat_nombres.sh` (detecta una base con el nombre anterior y fija `POSTGRES_DB` en el `.env`), `restore.sh` restaura un respaldo con los nombres viejos en la base actual, guía de respaldos 5.5, el `init` explica qué hacer si la base del `.env` no existe (`44f58ae`), y las claves de `localStorage`/`sessionStorage` del navegador se migran solas (`src/lib/clavesAntiguas.ts`). El instalador v9 (`install.sh`, `update.sh`, `doctor.sh`…), `release.yml` y `scada-ci.yml` (apuntaban a contenedores y carpetas que ya no existen) pasaron a `docs/archive/instalador-v9/`. `LICENSE` propietaria en español (titular "Aquality S.A.S. (en constitución)", razón social y NIT `[COMPLETAR AL CONSTITUIR]`, cesión de derechos del autor a la sociedad, sin contacto; Ley 23 de 1982 y Decisión Andina 351 de 1993). `THIRD_PARTY_NOTICES.md` generado (`scripts/generar_avisos_terceros.py`): **ninguna dependencia GPL/AGPL enlazada**; copyleft débil sin modificar (psycopg2 LGPL, certifi/tqdm/lightningcss MPL, libvips LGPL); PostGIS (GPL) y Grafana (AGPL) corren como programas aparte. Encabezado de propiedad en `src/`, `alembic/` y el frontend. Referencias al repositorio `aquality` en README, plan y roadmap. Test de marca: falla si reaparece Blue360/BlueMetrics/bmuser fuera de `docs/archive/` y de las rutas de compatibilidad listadas en el test.
  - **Paso 0, verificación de F9 en el PC (`f6a64de`):**
    - **502 del primer cierre (MEDIA).** Causa probable: carrera de *keep-alive*. uvicorn cerraba las conexiones ociosas a los 5 s y Caddy las reutilizaba hasta 2 min; un POST enviado por una conexión que uvicorn estaba cerrando recibe 502 sin llegar a la app (encaja con "la API no registró la petición" y con que no se reprodujera). No se pudo reproducir aquí. Corrección: uvicorn `--timeout-keep-alive 75` y `--timeout-worker-healthcheck 30`; Caddy `keepalive 60s` (cierra primero), `dial_timeout 3s` y `lb_try_duration 10s` (reintenta solo si la conexión no se abrió, seguro con POST); Caddy espera a la API sana. Frontend: política común `src/lib/tareas/espera.ts` (solo reintenta 502/503/504, red o tiempo agotado, 3 veces; deja de sondear ante un error; plazo por flujo: cierre 7 min, calibración y reportes 11 min, auditoría 65 min, visitas 7 min, carga de redes 11 min) y `ErrorConReintento` en cierre, calibración, auditoría, reportes, visitas y carga de redes. Se encontraron otras dos esperas sin salida: la calibración se quedaba en "Calibración en cola…" para siempre si el sondeo fallaba, y la auditoría reemplazaba toda la vista por el error.
    - **PDF (BAJA):** un segmento de 1–2 caracteres tras `_` nunca queda solo; si un trozo no cabe, baja la letra de esa celda hasta 5,5 pt (`ajustar_identificador`).
    - **Enlace del PDF (BAJA):** imprimir reutiliza el enlace vigente (`enlace_visita_reimpreso` en la bitácora). Revisión de Alembic `0002_enlace_visita_reimprimible`: `token_semilla`, del que el servidor deriva el token con HMAC-SHA256 y la `SECRET_KEY` (la base sola no basta para abrir el plan). `POST /visitas/planes/{id}/enlaces/renovar` ("Generar enlace nuevo", con confirmación) revoca los vigentes y crea uno. Un enlace anterior a F10a (sin semilla) responde 409 y pide generar uno nuevo. Cambiar la `SECRET_KEY` deja los enlaces vigentes sin poder reimprimirse (siguen abriendo).
    - La comparación de esquemas de F9 compara ahora la cadena legada **estampada y actualizada** (el camino del `init`) contra una base nueva con `upgrade head`, porque ya hay revisiones después de la base.
  - **Bloque 3, calidad (`cd98cd7`):** `pyproject.toml` con ruff (E, W, F, I, B, UP, T20, BLE, S110, E722; largo 120; formato) y mypy gradual en `src/` y `alembic/`, estricto en `problemas`, `horario`, `visitas_pdf` y `compat_respaldo` (cada fase agrega los módulos que toca). `.pre-commit-config.yaml` (fin de línea, líneas mixtas sin tocar CRLF, YAML/JSON, ruff, gitleaks, mypy; excluye `epanet/`). CI: ruff y mypy bloquean el backend y un job nuevo corre pre-commit; se quitó flake8 opcional. Código heredado: sin `print()` en la API, ningún `except` vacío, los `except Exception` que son fronteras registran con `exc_info`, `raise … from`, imports normalizados (`from core/db/epanet/api`, no `from src.*`, que cargaba dos copias del mismo módulo), 80 errores de tipos corregidos. No queda ningún `TODO`.
  - **Bloque 4, parcial (`9aaa7d3`):** errores de la API en formato único **RFC 9457** (`src/api/core/problemas.py`): `application/problem+json`, `title` en español, mismo código HTTP, `detail` siempre texto, `errores` con los campos en un 422, `error_code` y demás datos como extensiones, cabeceras conservadas (`Retry-After`), 500 sin traza. Cambio de contrato permitido: el `error_code` de escenarios ya no va dentro de `detail`.
  - **Bloque 5, Vitest (`bf5bca6` y paso 0):** Vitest + Testing Library + jsdom; 22 tests: hooks de cierre, calibración, auditoría, visitas, reportes y sesión de F2; política de espera; formato de error; componente `ErrorConReintento`. `npm run test` en el CI.
  - **Bloque 6, documentación (`9c014b6`):** README de raíz (primera versión, con logo; capturas y video en F24), `PRODUCT.md` reescrito al producto real, `docs/` por tema (`arquitectura/` con C4 de contexto, contenedores y componentes; `adr/` con 7 ADR; `operacion/`; `piloto/`; `proximos-pasos/`; `horizonte/`; `archive/` con reportes de fases 9–10, guías v9, auditorías e investigación WASM), sección 0 del roadmap.
- Verificación:
  - pytest **577/577** (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. Una corrida intermedia tuvo un fallo intermitente en `test_f12_visitas.py::TestPresionEsperada` (carrera con el worker real, ya visto antes de F10a; pasa solo y en la corrida final). Otra tuvo `/health` *degraded* justo después de reiniciar el worker y el *skip* de `TestBackupINP` convertido en fallo porque el E2E 15 creó `/app/epanet/calibrados` en el host (como en F12); limpiado aquí, vuelve a ser *skip*.
  - `ruff check .`, `ruff format --check .`, `mypy` (89 archivos) y `pre-commit run --all-files` en verde.
  - `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`), `npm run build` y `npm run test` (22/22) en verde.
  - E2E **21/21** local (`next start` + uvicorn) **sin reintentos**, con una cuenta `ingeniero` local (credenciales solo en el entorno), Martin real en un contenedor y `E2E_MAPA_BASE_LOCAL=1`.
  - `red_activa.inp` de las 5 redes intacto (sha256 igual antes y después).
  - **Docker real en este entorno:** imágenes `api` (867 MB) y `frontend` (286 MB). (1) **Instalación creada con los nombres anteriores** (base `bluemetrics`, usuario `bmuser`, volúmenes nuevos): humo con `HUMO_BLOQUEO=1` OK (14/14). (2) La misma instalación con un `.env` antiguo **sin** `POSTGRES_DB`: el `init` falla (esperado); `scripts/compat_nombres.sh` lo detecta y con `--aplicar` fija el nombre; humo OK. (3) Respaldo cifrado de esa instalación. (4) **Instalación nueva con volúmenes nuevos y los nombres nuevos** (`aquality`/`aquality_app`): `init` 0, humo OK (14/14). (5) **Restauración en ella del respaldo con los nombres anteriores**: verificada (2 dictámenes, 2 reportes, 11 archivos, verificación pública), revisión `0002` aplicada y humo OK. Como antes, las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local).
- Pendiente o hallazgos:
  - **"Hecho cuando" de F10a completo:** raíz y `docs/` según la sección 1.5; ruff y mypy en CI y en pre-commit; ningún router con lógica de negocio por encima de unas 300 líneas; tests unitarios del frontend en CI; pytest, E2E y humo en verde sin cambios de comportamiento.
  - Resuelto en el cierre: los routers a `services/` y la decisión de los volúmenes (`aquality_*`, ADR 0008).
  - **Para el usuario (no es código):** revisión de la licencia y de los avisos de terceros por un abogado y registro del software ante la DNDA.
  - **Para F10b:** siguen 9 `SessionLocal()` abiertos a mano en routers (`kpis`, `balance`, `calidad`, `overview`, `telemetria`, el WebSocket de `scada_control`) y 7 en `services/simulaciones.py` y `services/municipios.py`; `/auth/refresh` intenta borrar las cookies cuando el *refresh* es inválido, pero como responde con error esas cabeceras nunca se envían (comportamiento heredado, sin cambiar en F10a para no tocar el contrato; candidato para F23).
  - **Hito M1 — primer CI de GitHub sobre las ramas de fase** (PR en borrador #3 hacia `main`, solo para el CI; no se fusiona): **en verde** sobre `143ccaa` (backend con pytest, ruff, mypy y comparación de esquemas; pre-commit; frontend con lint, Vitest y build; producción con imágenes, compose, humo, respaldo, simulacro y restauración en sitio; seguridad). Las dos primeras corridas fallaron por problemas que el CI nunca había ejercitado, corregidos en la rama: (1) un test de F9 ejecutaba Node con una ruta fija y el job no tenía Node 22; otro hacía `pg_dump`/`pg_restore` con un cliente más nuevo que el servidor 15 (`7129b10`: Node 22 y `postgresql-client-15` en el job); (2) el simulacro de restauración chocaba con la protección del paso 0 de F6 (proyecto vacío con otro despliegue arriba), que ahora autoriza solo esa llamada (`0b13497`, reproducido y verificado con Docker local); (3) la restauración en sitio no podía iniciar sesión porque el humo con `HUMO_BLOQUEO=1` deja la IP bloqueada 15 min en ese Redis; el paso limpia los contadores antes (`143ccaa`).
  - **No verificado aquí:** el mapa base de CARTO (bloqueado), la imagen `worker-ml` (el CI la construye pero no la ejecuta), la reproducción del 502 original (no se reprodujo en el PC tampoco) y el comportamiento del *keep-alive* con un dominio real.
  - Redis: fijado en `7.2-alpine` en el cierre; falta fijarlo por digest o pasar a Valkey (F20/F23).
  - `sql/legacy/README.md` (congelado) conserva la ruta vieja `docs/GUIA_BACKUP_RESTORE.md`; la guía está en `docs/operacion/` (no se corrige: carpeta congelada).

### Verificación de F9 en el PC del usuario — 28-nov-2026 — sobre `fase/F09-alembic` (sin commit; correcciones en el paso 0 de F10a)
- Entorno: Windows + WSL2 + Docker Desktop, con el mapa base real de CARTO.
- **OK:** la base existente `aquality-f12` (anterior a F9) se estampó y actualizó sola con conteos idénticos; humo 13/13; capas del mapa bien en 11 de 12 cargas, con 0 `ERR_INSUFFICIENT_RESOURCES` (antes, cientos); hora de Colombia en la calibración; `/mapa` coherente; `/visitas` encuadra y numera los puntos; PDF del plan a 8 pt.
- **FALLAS** (corregidas en el paso 0 de F10a, ver su entrada):
  - MEDIA: primer cierre tras arrancar en `/watermain`: Caddy devolvió 502 a los 11 s, la API no registró la petición (sin reinicio ni falta de memoria) y la pantalla se quedó esperando sin mostrar el error. No se reprodujo en 3 intentos más.
  - BAJA: en el PDF del plan, 4 nombres de nodo aún se partían antes del último dígito (`BQ_EL_PROGRESO_` / `1`, y otros `_1`/`_2`).
  - BAJA: cada impresión del PDF del plan creaba un enlace público nuevo.

### F9 — 24-nov-2026 — `fase/F09-alembic` — `8032381` (paso 0: `cae5836`)
- Hecho (desde F12 `95092ae`, sin reutilizar otras ramas):
  - **Paso 0 (verificación de F6 + F12 en el PC del usuario, registrada arriba), commit propio `cae5836`:**
    - **Capas del mapa (ALTA).** Causas encontradas: (1) el efecto del mapa base llamaba `setStyle` al montar con el mismo estilo; MapLibre lo aplicaba con *diff* y quitaba en silencio las capas propias, que solo volvían si un `styledata` posterior llegaba con todo cargado; (2) la red y los overlays esperaban `map.isStyleLoaded()`, que es falso mientras hay teselas en vuelo, así que una capa podía no agregarse nunca; (3) ninguna capa llevaba `beforeId`: el orden dependía de quién llegara primero, y al re-agregarse la red quedaba encima (por eso tapaba los nodos ajustados); (4) los íconos ■/▲ se registraban asíncronos y las capas de símbolos esperaban "a que hubiera íconos"; (5) cada `styledata` volvía a hacer `setData` de cada overlay; (6) las teselas se pedían hasta z16. Cambios: `src/lib/maplibre/capas.ts` con **ranuras** (capas vacías que marcan el techo de cada grupo: red < resultados < símbolos < herramientas) y `useCapaGeoJSON` (agrega en su grupo con `beforeId`, se rehace solo en `style.load`, actualiza con `setData` sin recrear y se retira al salir); formas ■/▲ dibujadas en un *canvas* y registradas de forma síncrona una vez por estilo; red en `style.load` (no en `styledata`), mapa base sin recarga al montar y con `diff: false` al cambiarlo; teselas `maxzoom: 14` (sobre-amplía z15–z16). Cierres, calibración, visitas, auditoría y confianza usan el hook común. **Medición** (Playwright, 1920×1080, 3 cargas por pantalla de 15 s, mapa base local, misma secuencia antes y después): `/mapa` 159–172 peticiones y 47–60 teselas → 142 y 30; `/watermain` (con `P_MATRIZ_02`) 182–230 y 66–114 → 155–166 y 39–50; `/calibracion` 175 y 60 → 151 y 36; `/visitas` 176 y 60 → 152 y 36; sin `ERR_INSUFFICIENT_RESOURCES` en ninguna de las dos (solo cancelaciones `ERR_ABORTED` de MapLibre al mover la cámara). **E2E 18** (`e2e/capas-mapa.spec.ts`, 4 pruebas): carga cada pantalla 3 veces, comprueba que existen las capas esperadas, su orden por ranuras y que no hay peticiones fallidas (todo error distinto de `ERR_ABORTED`, y teselas o API con 4xx/5xx); `/visitas` comprueba además los 3 números dibujados y la vista previa. `window.__aqMapa` expone el mapa para ese E2E.
    - **Hora 5 h adelantada (MEDIA).** Causa: `calibraciones.creado_en`, `completado_en` y `aprobado_en`, `datos_facturacion.cargado_en` y `nodos_ajustados.creado_en` son `TIMESTAMP` sin zona con `NOW()` de un servidor en UTC; la API los enviaba sin desfase y el navegador los leía como hora local. `src/api/core/horario.py` (`iso_utc`, `fmt_colombia`): la API envía siempre el desfase; el dictamen y el reporte regulatorio dicen la hora de Colombia (antes "UTC" o la zona del contenedor) y el periodo del reporte termina en el día de Colombia. `src/lib/format.ts` suma `partesColombia`, `hoyColombia`, `instanteColombia`, `localColombia`, `isoDesdeLocalColombia`, `fmtFechaHoraCompleta`, `fmtDiaMes`, `fmtHoraSegundosDia` y `selloColombia`, y ninguna hora visible sale ya de la zona del equipo (barra, línea de tiempo, alarmas, telecontrol, cierres, balance, escenarios, anomalías, pronóstico, captura del mapa, `/campo` y `/visitas`; se quitó `date-fns` de esos componentes). `/campo` interpreta la fecha escrita como hora de Colombia y lo dice en la etiqueta. Test: `format.ts` ejecutado con Node en una zona distinta (`TZ=Asia/Tokyo`).
    - **`/mapa` contradictorio (MEDIA).** Causas: el conteo "bajo 15 mca" leía `presion_prom` de las teselas de Martin, que no publican presión (siempre 0), y "Sin alarmas" solo miraba alertas de IA sobre telemetría, no las alertas agrupadas de la simulación (F5). Ahora una sola fuente, `GET /api/v1/red/estado-presion?red_id=` (`src/api/services/estado_presion.py`): las alertas agrupadas vigentes con su conteo y sus nodos (la misma consulta y el mismo umbral que `check_alertas` sobre el periodo de la alerta) y los umbrales de `ServicioNormativo`. La usan el panel (conteo "N de M" de toda la red y las alertas de presión con sus peores nodos), el contador de la barra (■ bajo la mínima, ▲ sobre la máxima, enlazan a `/mapa`) y los ■/▲ de los nodos en el mapa. Si los resultados cambian después de la alerta, el panel lo dice (▲) en vez de maquillar el conteo.
    - **`/visitas` (MEDIA):** encuadre del mapa a los puntos (una vez por plan o vista previa, con margen para los controles); fichas numeradas en el mapa con el mismo número de la tabla y del PDF (íconos `aq-num-N` dibujados bajo demanda en `styleimagemissing`, sin depender de las fuentes del mapa base); vista previa de las sugerencias antes de crear el plan (las elegidas con el número que tendrán, también en la lista); panel de `min(880px, 50vw)` en vez de 1020 px fijos (a 1920 px queda la mitad para el mapa; a 1366 px, 683 px).
    - **Motivos (BAJA):** `motivos_del_punto` reescribe el motivo de confianza "sin banda Monte Carlo" con la banda del plan a la hora de la visita cuando existe (panel, enlace y PDF salen de los mismos datos) y quita textos repetidos.
    - **PDF del plan (BAJA):** tabla a 8 pt, "Por qué se mide" completo (sin el recorte a 260 caracteres), un motivo por línea y sin repetidos; ids de nodo partidos solo después de `_`, `-` o `.` (`partir_identificador`) y columnas recalculadas para que ningún encabezado se parta.
    - Tests: `tests/test_f09_paso0.py` (22); `e2e/blue360.spec.ts` (E2E 5 y 17) escriben la fecha de `/campo` en hora de Colombia.
  - **F9 — Alembic:**
    - **Revisión base `0001_esquema_base`** (`alembic/versions/`, SQL en `alembic/sql/0001_esquema_base.sql`): exactamente la cadena de `schema.sql` a la `027`, en el orden del `init` anterior, incluidas las de números repetidos que estaban en ella (`005_balance_calidad_reportes`, `005_ensure_municipios_grafana`, `010_reportes_inmutables`, `011_tiles_views`). Generada con `src/scripts/generar_base_alembic.py` desde una base creada con la cadena en la imagen `postgis/postgis:15-3.3`: `pg_dump --schema-only --no-owner --no-privileges`, datos semilla de todas las tablas con filas (`roles`, `audit_rules`, `plantillas_reportes`, `municipios`, `configuracion_alertas`, `configuracion_calidad`, `patrones_demanda`) sin las columnas de `now()`, valor de cada secuencia y el `GRANT` condicional a `bmuser`. Dos detalles de PostgreSQL resueltos en el generador: un `CHECK (col IN (...))` sobre `varchar` vuelve a guardarse distinto si se carga desde el volcado (se restituye la forma `IN`), y la imagen de PostGIS ya trae el esquema `topology` (`CREATE SCHEMA IF NOT EXISTS`). Fuera de la cadena (y del esquema) siguen `006`, `010_bi_materialized_views` y `011_bi_readonly_user`, como antes de F9 (README de `sql/legacy/`).
    - **`init`** (`src/scripts/migraciones.py`, `migrar_esquema`): base vacía → `upgrade head`; base anterior a F9 sin `alembic_version` → aplica los archivos legados que falten según `migraciones_sql`, la estampa en `0001_esquema_base` y `upgrade head`; base versionada → `upgrade head`; una base a medias y sin registro no se toca y el mensaje da el comando manual. Comando manual: `python -m scripts.migraciones estado|migrar`, `alembic current|upgrade head|stamp 0001_esquema_base` (con `alembic.ini` en la raíz y en `/app` de la imagen) y `scripts/run-migrations.sh [estado]`, que ahora corre el `init` del compose en vez de la lista manual.
    - **Retiros:** sin montajes de `docker-entrypoint-initdb.d` (el compose de desarrollo tiene un servicio `migraciones` antes de la API y los workers); `sql/` → `sql/legacy/` (congelada, con README); `Dockerfile` y `Dockerfile.prod` copian `alembic/` y `alembic.ini`; `alembic==1.20.1` en `requirements-core.txt`.
    - **Respaldos (F7):** el manifiesto lleva `alembic_version`; `restore.sh` valida la revisión contra `alembic/versions` (o, en un respaldo anterior a F9, sus archivos contra `sql/legacy/`) con `src/scripts/compat_respaldo.py` y avisa que el `init` estampará la base restaurada. Guía de respaldos 5.4.
    - **Comparación de esquemas** (`src/scripts/comparar_esquemas.py`, en CI como paso propio y en `tests/test_f09_alembic.py`): crea una base con la cadena legada y otra con `upgrade head` y compara desde el catálogo extensiones, esquemas, relaciones, columnas (tipo, nulidad, valor por defecto, identidad), restricciones, índices, vistas y vistas materializadas, funciones, triggers, comentarios, secuencias y los datos fila a fila de cada tabla con filas. Fuera, a propósito: objetos de extensiones, `alembic_version` y `migraciones_sql`, dueños y privilegios, y en los datos las columnas de `now()` (fecha de instalación).
    - **Regla nueva** en la sección 1.1 (toda migración con Alembic) y comando nuevo en la 1.4.
    - Tests: `tests/test_f09_alembic.py` (22): una cabeza, base sin padre, **head idéntico a la cadena**, la comparación detecta un cambio de datos y un índice, SQL base sin metacomandos, los cinco caminos del `init` (vacía, legada completa, legada incompleta con registro, con las extensiones de la imagen de PostGIS, versionada) y la base irreconocible, compatibilidad de respaldos, **un `pg_dump` de una base anterior a F9 restaurado y estampado**, compose, imágenes, CI y plan. Se adaptaron 4 tests que leían `sql/` o el registro viejo (F1, F7, F12 y auditoría).
- Verificación:
  - pytest 524/524 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433 (base del `init` anterior, estampada por el `init` nuevo), Redis y un worker Celery. Una corrida intermedia tuvo 1 fallo transitorio de `/health` (*degraded* con la simulación vieja tras reiniciar el entorno) que pasó al volver a simular. `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK.
  - E2E **21/21** local (`next start` + uvicorn) **sin reintentos**, incluido el E2E 18 de capas (4 pruebas, 3 cargas por pantalla), con una cuenta `ingeniero` local (credenciales solo en el entorno), Martin real en un contenedor y `E2E_MAPA_BASE_LOCAL=1` (CARTO bloqueado aquí). Nota del entorno local: un `.env` en la raíz del repositorio (el del compose de producción) lo lee también la API local y le cambia `CORS_ORIGINS`; con él, todos los E2E fallan con "Sin conexión con el motor". Correr los E2E locales sin ese archivo.
  - `red_activa.inp` de las 5 redes del repositorio intacto (sha256 igual antes y después; la API y el worker corrieron sobre una copia de `epanet/modelos`).
  - Comparación de esquemas: idéntico en PostgreSQL 15 (imagen de los compose), en PostgreSQL 16 local y dentro del despliegue de producción.
  - **"Hecho cuando":** `alembic upgrade head` es el único camino: el `init`, el compose de desarrollo y `run-migrations.sh` migran con Alembic, ningún archivo de `src/` crea esquema fuera de las revisiones y `sql/legacy/` queda congelada por test.
  - **Docker real en este entorno:** imágenes `api` (860 MB) y `frontend`. (1) Instalación **de F12** (imagen de antes de F9) con volúmenes nuevos: `init` 0 (26 archivos SQL) y humo OK; **respaldo real con el código de F12**. (2) La **misma instalación sin Alembic actualizada a la imagen de F9**: el `init` la estampó ("Base anterior a F9 estampada en 0001_esquema_base") sin tocar datos, humo OK. (3) **Restauración en sitio del respaldo de antes de F9** con el `restore.sh` nuevo: "Respaldo anterior a F9 (sin Alembic)…", base estampada, verificación de 1 dictamen, 1 reporte, 8 archivos y verificación pública, humo OK. (4) Respaldo hecho con F9 (`alembic_version` en el manifiesto) y **simulacro** `prueba_restauracion.sh` OK con humo. (5) **Volúmenes nuevos** con la imagen final: `init` 0 al primer intento ("base nueva"), 13 servicios arriba y `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK (14/14). La primera vez con volúmenes nuevos el `init` falló porque la imagen de PostGIS ya trae el esquema `topology`: se corrigió en el generador y se agregó su test.
- Pendiente o hallazgos:
  - **No verificado aquí:** el mapa base de CARTO (bloqueado: el E2E 18 y las mediciones usan un estilo vacío; las ~700 `ERR_INSUFFICIENT_RESOURCES` no se reproducen en este entorno de 16 GB, así que la mejora está medida en número de peticiones y teselas, no sobre la falla original): **repetir en el PC del usuario** `/watermain`, `/calibracion` y `/visitas` (6 sesiones, como en la verificación) y correr el E2E 18 sin `E2E_MAPA_BASE_LOCAL`; el job de CI en GitHub (corre en PR o en `main`, hito M1); la imagen `worker-ml`. Como antes, las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local), y Martin con `MARTIN_IMAGE` por digest (Docker Hub limitó las descargas).
  - Las cinco columnas `TIMESTAMP` sin zona siguen así (la revisión base debía ser idéntica): convertirlas a `TIMESTAMPTZ` es una revisión de Alembic candidata para F13, que ya toca esas tablas.
  - `migraciones_sql` queda en las bases estampadas como registro histórico (fuera de la comparación); no se borra.
  - Las revisiones solo avanzan (`downgrade` lanza error): volver atrás es restaurar un respaldo.
  - Grafana sigue con datasources de `bmuser` (hallazgo de F7, va con F10a o F13).

### Verificación de F6 + F12 en el PC del usuario — 24-nov-2026 — sobre `fase/F12-visitas-campo` (sin commit; correcciones en el paso 0 de F9)
- Entorno: Windows + WSL2 + Docker Desktop (VM con 3,8 GiB de RAM), con el mapa base real de CARTO.
- **OK:** `init` en 0 a la primera y humo 13/13; cierre de `P_MATRIZ_02` con ■ 14 sin servicio y ▲ 2 que empeoran; comparación de calibración (no aprobada); plan de 15 puntos con motivos y PDF; `/visita` en un iPhone 13 sin sesión; leyenda de confianza con los umbrales nuevos; `/accesos` como admin.
- **FALLAS** (corregidas en el paso 0 de F9, ver su entrada):
  - ALTA: capas del mapa intermitentes en `/watermain`, `/calibracion` y `/visitas` (red completa solo en 4 de 6 sesiones, a veces sin ■/▲); en `/calibracion` la red tapaba los nodos ajustados; unas 700 peticiones fallidas `ERR_INSUFFICIENT_RESOURCES` en las sesiones.
  - MEDIA: la hora de la calibración salía 5 h adelantada (16:57 en vez de 11:57): una hora UTC presentada como local.
  - MEDIA: `/mapa` se contradecía: 0 nodos bajo 15 mca y "Sin alarmas" con una alerta vigente de 3 a 5 mca.
  - MEDIA: `/visitas` no encuadraba el mapa en los puntos, no los numeraba como la tabla y el PDF, no mostraba las sugerencias antes de crear el plan y dejaba poco mapa a 1920 px y en portátiles.
  - BAJA: los motivos decían "sin banda Monte Carlo" en puntos que mostraban su banda.
  - BAJA: PDF del plan con "Por qué se mide" a 6,5 pt y texto repetido, y nombres de nodo partidos (`BQ_SANTA_TERES/A`).

### F12 — 24-nov-2026 — `fase/F12-visitas-campo` — `0bdee50`
- Hecho (desde F6 `e707bc0`, sin reutilizar otras ramas; nombres nuevos con `red`, nada nuevo con `municipio`):
  - **`sql/027_planes_visita.sql`** (en el `init`, el compose de desarrollo y `run-migrations.sh`): `planes_visita` (red, nombre, fecha y hora prevista, estado abierto/cerrado, simulación a la hora de la visita con su huella del modelo, confianza inicial y resumen de cierre), `planes_visita_puntos` (nodo, origen sugerido/manual, **motivos**, acceso, instrumento, nivel inicial, presión esperada y banda), `planes_visita_enlaces` (solo el **SHA-256** del token, vencimiento, revocación, usos) y `mediciones_campo.plan_visita_id`. `red_id` referencia `municipios(id)` hasta F13.
  - **Sugerencias con su porqué** (`src/api/services/visitas.py`, `GET /visitas/sugerencias`): nodos N0/N1 con el ancho de la banda Monte Carlo y su puesto en la red; hallazgos de auditoría sobre usuarios de la red existente (`red_existente` del último run completado de cada ampliación con destino en la red); alertas agrupadas vigentes de F5 y sus peores nodos; nodos sin servicio, bajo la mínima o que empeoran en análisis de cierre de los últimos 30 días (un tramo analizado varias veces cuenta una vez). Solo nudos de consumo. Cada sugerencia lleva sus motivos en texto; el ingeniero quita y agrega puntos a mano (un punto con lecturas no se puede quitar).
  - **Presión esperada:** tarea `simular_plan_visita` (cola `simulacion_interactiva`, límite 170/180 s, sobre una copia del modelo bajo el candado de escenarios) que simula el modelo activo a la **hora local de la visita** (hora del patrón, la misma alineación de `calcular_ventana`) y la banda p05–p95 Monte Carlo **a esa misma hora** (`calcular_banda_montecarlo` acepta `hora_objetivo`; por defecto sigue en la hora pico). Se guarda con la huella del modelo: si el modelo cambia, si la tarea falla (también por la limpieza de F3) o mientras corre, el punto dice **"Sin simulación para esa hora"** con el motivo; nunca se estima. Cambiar la hora o los puntos obliga a simular de nuevo.
  - **PDF** (`src/api/services/visitas_pdf.py`, ReportLab como el dictamen): A4 apaisada con tabla (punto, nodo, coordenadas, acceso, presión esperada, banda, instrumento, **casillas para la lectura y la hora**, por qué se mide), croquis dibujado solo con los tramos de `tuberias` y los puntos numerados por sus coordenadas WGS84 (sin mapa base ni fondo inventado; sin geometría lo dice) y **QR al enlace en línea**. `POST /visitas/planes/{id}/pdf` crea un enlace nuevo con la vigencia pedida (o reutiliza uno vigente) y lo devuelve una vez en `X-Enlace-Visita`.
  - **Enlace de solo lectura:** token de 256 bits (`secrets.token_urlsafe(32)`) limitado al plan; la URL es `PUBLIC_URL/visita#t=<token>`: el token va en el fragmento (el navegador no lo envía, no queda en logs) y la página lo manda en el cuerpo de `POST /visitas/enlace`, **la única ruta pública nueva**, con `credentials: "omit"`. Vencimiento configurable (`VISITA_ENLACE_DIAS`, 7 por defecto, 1–90), revocable a mano y revocado al cerrar el plan. `bitacora_accesos`: `enlace_visita_creado`, `enlace_visita_usado`, `enlace_visita_rechazado` (solo un prefijo del hash, nunca el token), `enlace_visita_revocado`, `plan_visita_creado` y `plan_visita_cerrado`. La vista pública devuelve solo nombre, red, fecha, notas, estado de la simulación, vencimiento y los puntos (sin usuarios, lecturas ni enlaces). **Test transversal de F2:** la ruta está en `RUTAS_PUBLICAS`; `test_token_de_visita_no_abre_ninguna_otra_ruta` usa el token como Bearer y como cookie de acceso en todas las rutas de la app (todas 401) y `test_ruta_publica_de_visita_exige_token_vigente`.
  - **Lecturas y cierre:** `POST /campo/mediciones/puntual` y `datalogger` aceptan `plan_visita_id` (punto del plan, misma red, plan abierto: si no, 422/404/409). El plan muestra cubiertos y pendientes con la última lectura de cada punto y su nivel inicial → actual. `POST /visitas/planes/{id}/cerrar` recalcula la confianza, exige confirmar si quedan pendientes y guarda el resumen: cubiertos, pendientes, comparados, nodos que pasaron a N3, MAE y sesgo de las lecturas, conteo de la red antes y después y % en N3; revoca los enlaces.
  - **Roles:** `ingeniero` y `admin` crean, editan, simulan, comparten, imprimen y cierran; `operador` consulta (`GET`) y registra lecturas en `/campo`; `gerencia` no ve planes.
  - **Frontend:** `/visitas` (enlace "Visitas" entre Telecontrol y Campo; red obligatoria en la barra) con nuevo plan (sugerencias con motivos y casillas, agregar a mano), detalle (estado de la simulación con barra indeterminada, ▲ y "Simular de nuevo" si no es vigente; tabla con presión esperada y banda o "Sin simulación para esa hora", instrumento y acceso editables, motivos, lectura, N inicial → actual), hoja PDF, enlaces con vigencia y revocación, "Registrar lecturas en /campo", cierre con confirmación y resumen; anillo neutro de los puntos en el mapa. Página pública **`/visita`** (grupo `(publico)`, sin `AuthGuard`, sin barra ni enlaces internos, sin `apiClient`, `noindex` y `no-referrer`) pensada para el celular. `/campo` permite elegir un plan abierto (o llega con `?red=&plan=`), muestra los puntos con su estado y presión esperada y envía `plan_visita_id`. Ningún archivo tocado usa CRLF (comprobado con `git ls-files --eol`).
  - **Guion de demostración:** el paso 3 tiene ahora 3.1 "Preparar la visita en `/visitas`" antes de 3.2 "Registrar la lectura en `/campo`"; se conservó la numeración (el paso 4 sigue siendo `/calibracion`), 38 min en total.
  - **Humo de producción:** paso 6b crea un plan "Humo F12", espera la simulación, baja el PDF, abre el enlace sin sesión, comprueba que el token no es sesión y que `/visita` responde, cierra el plan y comprueba que el enlace deja de abrir. `PUBLIC_URL` y `VISITA_ENLACE_DIAS` pasan al contenedor; `X-Enlace-Visita` en `expose_headers` de CORS.
  - **Tests:** `tests/test_f12_visitas.py` (25): migración y nombres sin `municipio`, cola y límite, motivos de cada fuente (banda, auditoría, alerta, cierre sin duplicar), N2/N3 sin motivo de confianza, roles, crear con sugerencias o elegidos, quitar/agregar/editar puntos (repetido 409, tanque 422, inexistente 404), **presión esperada igual a una corrida independiente de WNTR a esa hora**, "Sin simulación para esa hora" (error, modelo cambiado, hora cambiada, tarea sin modelo), enlace (solo su plan, campos exactos, solo hash, vencido, revocado, vigencia acotada, bitácora sin el token), PDF (texto con `pdftotext`, reutilizar enlace, sin simulación), validaciones de lectura contra el plan, data-logger contra el plan, **"Hecho cuando" con 15 puntos** y guion/pantallas. F2: 2 tests nuevos en el transversal. **E2E 17**: crear plan con 3 puntos → PDF descargado → enlace en un contexto sin sesión (solo el plan, sin enlaces internos, API 401) → 2 lecturas en `/campo` contra el plan → cierre con pendiente confirmado y resumen de confianza.
- Verificación:
  - pytest 480 pasan, 1 *skip* previo y **1 fallo de entorno, no de F12**: `test_calibracion.py::TestBackupINP::test_backup_inp_existe_en_contenedor` (antes *skip*) falla porque el E2E 15 de calibración, corrido aquí con el worker local sin `INP_BACKUP_DIR`, creó `/app/epanet/calibrados/cerete/calibrado_49.inp` en el host y la prueba encontró la carpeta sin archivos `backup_*`. No se pudo borrar `/app` desde este entorno (protección del sistema); en un entorno limpio vuelve a ser *skip*. En la corrida anterior a ese E2E: 480 pasan y 2 *skips*. Local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK (rutas `/visitas` y `/visita`).
  - E2E 17/17 local (`next start` + uvicorn) **sin reintentos**, con una cuenta `ingeniero` local (credenciales solo en el entorno).
  - `red_activa.inp` de las 5 redes del repositorio intacto (sha256 igual antes y después; la simulación del plan trabaja sobre una copia).
  - **"Hecho cuando":** `test_hecho_cuando_plan_de_15_puntos` crea un plan de 15 puntos en Ciénaga de Oro, lo simula, lo imprime (PDF con QR; el enlace abre los 15 puntos), registra 14 lecturas como `operador` y 1 transcrita por la oficina a la hora simulada, y lo cierra: 15 cubiertos, 15 comparados, 15 en N3 en el resumen, los nuevos N3 listados y el % de la red en N3 antes y después; el enlace queda revocado y el plan no admite cambios ni lecturas.
  - **Docker real en este entorno:** imágenes `api` (855 MB) y `frontend` (286 MB). Compose de producción con **volúmenes nuevos** (dos veces, la segunda con el compose final): `init` con código 0 (aplicó la 027), los servicios sanos, con `PUERTO_API`, `PUERTO_FRONTEND` y `PUERTO_REDIS` cambiados (los usaba el entorno local). `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK, incluido el paso 6b de F12. E2E 17/17 contra el despliegue (`E2E_BASE_URL=https://localhost`), sin reintentos.
- Pendiente o hallazgos:
  - **No verificado aquí:** el mapa base de CARTO (bloqueado), así que el anillo de los puntos del plan en el mapa de `/visitas` solo lo cubren lint, build y el panel; abrir el QR del PDF con un **celular real** sobre el dominio del piloto (D6); el job de CI en GitHub; la imagen `worker-ml`. Como antes, las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local). En el venv local faltaban `stumpy` y `scikit-learn` (librerías de IA, no del código de F12); se instalaron para correr la suite completa.
  - **Foto de referencia por punto** (alcance de F12 "si existe"): no hay hoy ninguna foto de nodos en la base ni almacenamiento de objetos; no se inventa. Va con F11 (`AlmacenObjetos`) si se quiere subir fotos.
  - **Presión esperada:** es la simulación del modelo activo a la hora del patrón que corresponde a la hora local de la visita, no un valor de `resultados_simulacion` (la ventana horaria solo guarda horas pasadas, así que para una visita futura nunca habría simulación guardada). Si el ingeniero prefiere no simular por plan, la alternativa honesta es mostrar siempre "Sin simulación para esa hora" hasta que pase la hora.
  - La banda de las sugerencias es la de `confianza_nodo` (hora pico) y la del plan es la de la hora de la visita: el panel y el PDF dicen de qué hora es cada una. Muchas redes no tienen la banda calculada (el `init` no la corre); entonces la sugerencia dice "sin banda Monte Carlo calculada" y ordena por nivel y por la otra evidencia.
  - **Instrumento requerido:** por defecto "Manómetro", editable por punto; no se deduce un rango de manómetro de la presión esperada (sería un criterio nuevo para el ingeniero civil).
  - El humo deja en la base un plan "Humo F12" cerrado (como ya deja una auditoría y un reporte).
  - Para F13: `planes_visita.red_id` y `planes_visita_puntos.red_id` ya usan el nombre final; solo sus llaves foráneas apuntan a `municipios(id)` y `nodos(municipio_id, id)`. Los `POST /campo/mediciones/*` siguen con `municipio_id` en el cuerpo (previo).

### F6 — 24-nov-2026 — `fase/F06-calibracion-ui` — `810fe30` (paso 0: `919a4b6`)
- Hecho (desde F5 `d83d5ba`, sin reutilizar otras ramas):
  - **Paso 0 (verificación de F4 en el PC del usuario), commit propio `919a4b6`:**
    - **Cierre (ALTA):** `clasificar_nodo` en `src/api/services/cierre.py`. Presión ≤ 0 mca con el cierre → `sin_servicio` (motivo `presion_nula`) sea cual sea la presión base (solo se excluye el nodo que ya estaba en ≤ 0 sin el cierre y no empeora); sin fuente → `sin_servicio` (`sin_fuente`). Estado nuevo `empeora_bajo_minimo`: ya bajo la mínima y empeora más que `CAIDA_CRITICA_OPERACION` (sin valor de la regla, cualquier caída por encima de la tolerancia numérica, y el panel lo dice). `/watermain` lo lista y lo dibuja con ▲, "Ya bajo la mínima antes del cierre; empeora X mca"; la fila "no atribuibles" desapareció; el borrador imprimible lo incluye. **`P_MATRIZ_02` en Cereté** (copia del modelo): de "0 sin servicio, 0 bajo el mínimo, 17 ya bajo el mínimo" a 14 sin servicio por presión nula, 2 que empeoran (PTAP_DESCARGA 5,8 mca, BQ_SANTA_TERESA 8,2 mca) y 1 que ya estaba bajo la mínima y baja 3,8 mca (< 5). v9 (`ACR_COR_MARTINEZ`) no cambia: 72 sin servicio.
    - **Fuente del tramo (BAJA):** `fuentes_en_segmento` solo nombra fuentes que son extremos del tramo cerrado; las alcanzables sin pasar por una válvula (sin válvulas en el modelo: toda la red, de ahí `TORRE_DIST`) van en `fuentes_alcanzables_sin_valvula`.
    - **Red obligatoria (BAJA):** hook `useRedObligatoria` (fija la primera red real si no hay una elegida; nunca un id supuesto). La barra no ofrece "Todas las redes" en `/watermain` ni en `/calibracion` y el panel muestra "Red: …". `useShutdownAnalysis` recibe la red en vez de suponer `?? 1`.
    - **Restauración (MEDIA):** `describir_proyecto` en `lib_respaldo.sh` imprime proyecto, archivos, carpeta, contenedores y volúmenes antes de pedir RESTAURAR (y en `respaldo.sh`); si el proyecto está vacío y hay otro con servicio `api`, lo avisa y sugiere `COMPOSE_PROJECT_NAME`; con `--si` se detiene salvo `RESTAURAR_PROYECTO_VACIO=1`. Guía 5.1 documenta `COMPOSE_PROJECT_NAME` (`docker compose ls`) y el aviso de números reutilizados.
    - Plan: verificación registrada en esta sección y comportamiento conocido de los números de auditoría/reporte tras restaurar en F7 y F11 con la solución propuesta.
    - `tests/test_f06_paso0_cierre.py` (12) y 2 tests de F4 adaptados al campo nuevo; E2E 13 elige la red en la barra y cierra `P_MATRIZ_02` en Cereté.
  - **Pantalla `/calibracion`** (enlace "Calibración" en la barra, entre Campo y Auditoría): subir el CSV de facturación de la red elegida, seguir la tarea (`/tareas/{id}`, barra indeterminada), historial de calibraciones con estado (■ rechazado o error, ▲ solo facturación), **comparación del candidato con el modelo activo** (MAE de ambos contra mediciones reales o "Sin datos", lecturas usadas, factores aplicados mín.–máx., cuántos se limitaron al rango 0,3–3,0 con ▲, tabla de nodos ajustados y anillo en el mapa con ▲ donde se limitó), candidato obsoleto (■) y **aprobación con confirmación explícita**: explica qué se reemplaza y, si es `calibrado_solo_facturacion`, exige escribir "Apruebo sin validación de campo". **Versiones del modelo activo**: huella actual, de qué calibración viene y cada aprobación (quién, cuándo, validada o no, huella anterior → nueva).
  - **Backend:** `sql/026_calibracion_ui.sql` (en el `init`, el compose de desarrollo y `run-migrations.sh`): `nodos_ajustados.factor_calculado` y `fue_limitado`; `calibraciones.advertencia`, `candidato_sha256`, `modelo_aprobado_sha256` y `confirmacion_texto`. `historial` y `upload` aceptan `red_id`; `historial/{id}` devuelve la comparación completa (todos los nodos con ubicación, unidos por red: antes el join por `nodo_id` mezclaba redes que comparten ids), `aprobable`, `obsoleto` y la frase; `GET /calibracion/versiones?red_id=` nuevo. `aprobar` acepta `confirmacion_texto` (si llega debe ser la frase; se guarda en la fila y en `bitacora_accesos`) y **reemplaza `red_activa.inp` de forma atómica** (temporal en la misma carpeta + `os.replace`). `_obtener_ruta_inp` prefiere `red_activa.inp` (antes tomaba el primer `.inp` de `os.listdir`). Una reentrega no duplica `nodos_ajustados`.
  - **`/docs`, `/redoc` y `/openapi.json` solo `admin`:** FastAPI ya no los publica; se sirven como rutas con `require_role(["admin"])`, así que el recorrido del test transversal de F2 los cubre (401 sin sesión, 403 otro rol). Caddy envía también `/redoc` a la API. El humo comprueba 401 en `/docs` y `/openapi.json`.
  - **Bloqueos de login:** un login correcto descuenta un fallo de su IP (Lua atómico; un contador ya bloqueado no se toca; en 0 se borra). `GET /auth/bloqueos` y `POST /auth/bloqueos/desbloquear` (`admin`), con registro `login_desbloqueado` (quién, a quién, fallos previos). Pantalla **`/accesos`** (enlace solo para `admin`): contadores vigentes con "Desbloquear" y desbloqueo manual por IP o usuario, y los últimos desbloqueos de la bitácora.
  - **Umbrales de validación de campo en `audit_rules`** (pendiente de F5): `VALIDACION_DELTA_ADVERTENCIA` (2 mca) y `VALIDACION_DELTA_ALARMA` (5 mca), operativas y **pendientes de revisión del ingeniero**, editables en "Reglas normativas". `ServicioNormativo.umbrales_validacion()`; `/red/umbrales-presion` los entrega en `validacion`; `/campo` (Δ y "Dentro de ±X mca"), la capa e inspector de confianza y la leyenda los usan (sin valor no se marca). El resumen de campo cambió `pct_delta_menor_2mca/5mca` por `pct_dentro_advertencia/alarma` con los umbrales de la regla. Ya no hay `CONFIANZA_DELTA_*` en el frontend.
  - **Guion de demostración:** el paso 4 se hace en `/calibracion` (tabla y texto sin `/docs`); el paso 3 nombra las reglas de validación.
  - **Tests:** `tests/test_f06_calibracion.py` (18) sobre la copia aislada de `calibracion_aislada`: historial y comparación, frase errónea 422 y aprobación registrada (huella, frase, bitácora, sin temporal), versiones, candidato obsoleto, gerencia sin aprobar ni subir, ruta del modelo, documentación solo `admin` y dentro del recorrido de F2, Caddy, descuento de la IP, bloqueo que no se descuenta, desbloqueo con registro y permisos, umbrales de validación (cambiar la regla cambia el resumen, sin valor "Sin datos") y vista, enlace y guion. **E2E 15** (subir el CSV de prueba `e2e/fixtures/facturacion_prueba.csv` → tarea → comparación → confirmación con frase → aprobar → versiones; la aprobación real solo con `E2E_APROBAR_CALIBRACION=1`, que se usa con la API sobre una COPIA de los modelos; sin ella llega a la confirmación y cancela; si hay lecturas de campo recientes y el candidato queda rechazado, comprueba que no se ofrezca aprobar) y **E2E 16** (`/docs`, `/openapi.json` y `/redoc`: 401 sin sesión, 403 ingeniero).
- Verificación:
  - pytest 453/453 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK.
  - E2E 16/16 local (`next start` + uvicorn) **sin reintentos**, con una cuenta `ingeniero` local (credenciales solo en el entorno), con la API y el worker sobre una **copia** de `epanet/modelos` (`INP_DIR`) y `E2E_APROBAR_CALIBRACION=1`. El E2E 15 se corrió además por separado en sus dos caminos: con la lectura de manómetro del E2E 5 el candidato quedó rechazado (MAE 3,91 → 5,86 mca: ■, sin botón de aprobar) y, sin lecturas, se aprobó escribiendo la frase (calibración aprobada, frase en la fila y en la bitácora, nueva huella `02fa9765…` solo en la copia).
  - `red_activa.inp` de las 5 redes del repositorio intacto (sha256 igual antes y después).
  - **"Hecho cuando":** el paso 4 del guion se hace en `/calibracion`, sin `/docs` (test del guion y E2E 15).
  - **Docker real en este entorno:** imágenes `api` (853 MB) y `frontend` (286 MB). Compose de producción con **volúmenes nuevos**: `init` con código 0 (aplicó la 026), los servicios sanos, con `PUERTO_API`, `PUERTO_FRONTEND` y `PUERTO_REDIS` cambiados (los usaba el entorno local). `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK y otra vez con la comprobación nueva de `/docs` y `/openapi.json`. E2E 16/16 contra el despliegue (`E2E_BASE_URL=https://localhost`), sin reintentos y sin `E2E_APROBAR_CALIBRACION` (no se aprobó nada en el despliegue).
- Pendiente o hallazgos:
  - **No verificado aquí:** el mapa base de CARTO (bloqueado; el mapa se queda en "Cargando la red…"), por eso el anillo de los nodos ajustados en `/calibracion` y la capa de confianza con los umbrales nuevos sobre el mapa solo los cubren lint, build y el panel: verlos en el PC del usuario. Tampoco la imagen `worker-ml`, el job de CI en GitHub ni un servidor con dominio real. Como antes, las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local, nada en el repositorio).
  - **Para el ingeniero civil:** confirmar o ajustar `VALIDACION_DELTA_ADVERTENCIA` y `VALIDACION_DELTA_ALARMA` (y siguen pendientes las dos de F5). El criterio de aceptación de la calibración (`MAE_UMBRAL_MCA`, 5 mca) y el rango del factor (0,3–3,0) siguen como constantes de `api.tasks.calibration`: no son umbrales de presión de servicio; revisarlos en F16 (ya lo pide su alcance) y, si se quieren editables, llevarlos a `audit_rules`.
  - **Versiones del modelo:** salen de las calibraciones aprobadas. Una importación o carga manual del `.inp` no aparece hasta F11 (`modelos_version`). La aprobación ya es atómica en el disco local; la prueba de concurrencia y el almacenamiento de objetos siguen en F11.
  - El E2E de la aprobación real exige `E2E_APROBAR_CALIBRACION=1` y una API sobre una copia de los modelos: no activarlo contra un despliegue en uso. `/accesos` no tiene E2E (necesita una cuenta `admin`); lo cubren los tests de la API.
  - `POST /calibracion/upload` y `historial` siguen aceptando `municipio_codigo` (la pantalla usa `red_id`); el alias se retira con F13. La respuesta del upload sigue anunciando `estimated_seconds: 600` (previo).
  - Con la plataforma en uso, el historial de calibraciones de una red puede crecer: la lista muestra las 50 más recientes (`limite`).

### Verificación de F4 en el PC del usuario — 24-nov-2026 — sobre `fase/F04-cierres-backend` (sin commit; correcciones en el paso 0 de F6)
- Entorno: Windows + WSL2 + Docker Desktop, como F0.5.
- **OK:** arranque desde cero con `init` en código 0 al primer intento; humo 11/11; `worker-ml` con pandas 2.2.3; `/watermain` con el mapa base de CARTO y el cierre dibujado; el panel de confianza ya no tapa `/auditoria`; restauración en sitio según la guía 5.1, sin contenedores de desarrollo, con humo OK después.
- **FALLAS** (corregidas en el paso 0 de F6, ver su entrada):
  - ALTA: al cerrar `P_MATRIZ_02` en Cereté, 17 nodos bajaron hasta −18 mca, pero el resultado decía "0 sin servicio, 0 bajo el mínimo" y el mapa solo marcaba la tubería: esos nodos ya estaban bajo 15 mca antes del cierre y se rotulaban "no atribuibles".
  - MEDIA: la guía 5.1 no documentaba `COMPOSE_PROJECT_NAME`, necesario si el proyecto no se llama `aquality`; los scripts no decían qué proyecto iban a tocar antes de pedir RESTAURAR.
  - BAJA: el resultado nombraba como fuente del tramo un tanque que no pertenece a él (`TORRE_DIST`); la barra superior decía "Todas las redes" aunque `/watermain` analizaba una red concreta.
- **Comportamiento conocido (no es falla del procedimiento):** tras restaurar, los números de auditoría y de reporte se reutilizan para documentos nuevos distintos (la secuencia vuelve al estado del respaldo). Anotado en F7 y F11 con la solución propuesta (identificador visible no secuencial, evento `restaurado_desde` en `bitacora_accesos` y avance de las secuencias), y en la guía 5.1 como aviso.

### F5 — 23-nov-2026 — `fase/F05-ia-honesta` — `b320e4d`
- Hecho (desde F4 `8450759`, sin reutilizar otras ramas):
  - **`ServicioNormativo`** (`src/api/services/normativo.py`): único lector de `audit_rules` (prueba: ningún otro archivo de `src/` hace `FROM audit_rules`). Presión mínima del Art. 61 según la población (`elegir_presion_minima`, función pura que también usa el motor de auditoría sobre la copia congelada del dictamen), máxima estática del Art. 62 y dos reglas operativas nuevas. Lo usan: la auditoría (`reglas_actuales` = `reglas_auditoria()`, sin las operativas), `check_alertas`, el análisis de cierre (se quitó `presion_minima_red` de `scenarios.py`, el lector duplicado de F4), la semaforización de escenarios, la simulación previa del telecontrol y el clasificador de la IA. El panel "Reglas normativas" lista y edita también las operativas.
  - **`sql/025_ia_honesta_umbrales.sql`** (en el `init`, el compose de desarrollo y `run-migrations.sh`):
    - `audit_rules.escenario` admite `operacion`; reglas `CAIDA_CRITICA_OPERACION` (5 mca: semáforo rojo de escenarios y nodos críticos del telecontrol) y `CAIDA_RIESGO_TELECONTROL` (10 mca: rechaza la orden), con el valor que antes estaba fijo en el código y **`pendiente_revision_ingeniero`**. Sin valor, el telecontrol rechaza toda orden (falla cerrada) y los escenarios no marcan rojo.
    - `alertas.origen` (`simulacion`, `telemetria`, `ia_telemetria`, `ia_sobre_simulacion`, `manual`), `alertas.detalle` (evidencia) y `alertas.creado_por` (`POST /alertas` ya la escribía y la columna no existía: el endpoint fallaba); tipo `patron_atipico`.
    - **Histórico rotulado, no borrado:** las alertas de STUMPY sobre la simulación pasan a `ia_sobre_simulacion`, inactivas y con el prefijo "[IA sobre simulación, no sobre mediciones]"; las de presión por nodo con 10/70 mca a `simulacion`, inactivas, con "[Umbral fijo anterior a F5]".
    - Funciones `presion_minima_red(red_id)` y `presion_maxima_estatica()`; `vista_nodos_criticos`, `vista_resumen_municipio` y, si existe, `mv_kpis_diarios_por_municipio` (y `sql/010_bi_materialized_views.sql`) ya no tienen 10/70 mca. `vista_resumen_municipio` se reescribió con subconsultas (mismas columnas): unía nodos × tuberías × resultados y no terminaba.
  - **`check_alertas`:** una alerta por red, tipo y periodo simulado (`nodo_id` NULL), solo uniones (embalses y tanques no tienen presión de servicio), con el conteo, los 5 peores nodos, la regla y su artículo. Si un 25 % o más de los nodos está fuera de norma, el mensaje dice que la causa probable es el modelo o su calibración, no la norma, y pide revisar la calibración antes de actuar en campo. Red sin población: no se evalúa la mínima. **v9** (registrada solo para la verificación con la población de `cerete`, 85 000, y borrada después): **1 alerta** — "1215 de 1585 nodos quedan por debajo de 15,0 mca (P_MIN_DIN_MAS_12500, Art. 61)… Con el 77 % de los nodos fuera de norma, la causa probable es el modelo o su calibración". (F4 contaba 1213 de 1592 sobre todos los nodos; aquí son uniones.)
  - **IA solo sobre telemetría real** (`src/api/services/telemetria_ia.py`, `telemetria_promedios` llevada a series horarias):
    - STUMPY por red: sin al menos un sensor de presión con 72 h de lecturas en 7 días, `estado: sin_datos` con "Sin datos de sensores: la detección requiere telemetría real" y **ninguna alerta**. El criterio del percentil 95 (que siempre daba "anomalías") se cambió por `evaluar_discordia`: las últimas 24 h contra el patrón de los días anteriores (AB-join), anomalía solo si superan 1,5 veces la mayor distancia dentro del propio histórico. Con series sintéticas: 0 de 40 falsos positivos y 0 de 40 roturas sin detectar; el criterio anterior marcaba anomalía en una serie limpia. Clasificador: bajo la mínima de `audit_rules` → ■ `presion_baja`; caída de más de 3 desviaciones → ▲ `rotura_probable`; si no → ▲ `patron_atipico`. Alertas con `origen='ia_telemetria'` y la evidencia en `detalle`. STUMPY ya no depende de que esté PyTorch.
    - N-HiTS entrena con caudal medido (serie `red_id:nodo_id`); sin telemetría no entrena (devuelve el motivo, no falla). `GET /kpis/prediccion_demanda` acepta `red_id` y sin telemetría responde `sin_telemetria: true` con el mensaje.
    - `GET /api/v1/ia/estado?red_id=` (los 4 roles) dice si hay datos para detección y pronóstico.
  - **Datos honestos:** `/overview/dashboard` ya no reparte las anomalías con fracciones fijas (`//2`, `//3`) ni muestra MAPE 0: sin telemetría devuelve `null` y el mensaje. Se retiró `GET /kpis/resumen` (cifras de ejemplo fijas, sin uso). `src/scripts/sembrar_datos.py` (720 simulaciones para "entrenar la IA") pasó a `docs/archive/ia-simulada/` con un README.
  - **Frontend:** `/stumpy` consulta `/ia/estado` y sin sensores muestra "Sin datos de sensores: la detección requiere telemetría real" (sin contadores, sin el falso "Red Hidráulica Estable", sin el nodo fijo "N-101" ni los "umbrales 3,0/6,0" inventados); solo lista alertas `ia_telemetria`. `/nhits` muestra "Sin datos de sensores: el pronóstico requiere telemetría real". "Estado del gemelo" dice "Sin datos de sensores" en vez de "Sin anomalías en 7 días". **El mapa ya no tiene umbrales fijos** (10/20 mca y un 25 mca inventado cuando faltaba la presión): `GET /api/v1/red/umbrales-presion?red_id=` da mínima y máxima de `audit_rules`; ■ bajo la mínima, ▲ sobre la máxima estática, sin dato o sin regla no se marca. Leyenda, conteo e inspector usan los mismos valores. CRLF conservado en `ForecastPanel.tsx` y `useAnomalias.ts`.
  - **`blue360-reforma/` eliminada** (139 archivos; copia vieja con `epanet-js`). Búsquedas previas: solo la nombraban `.dockerignore` (exclusión, retirada), la auditoría de noviembre (histórico) y este plan; nada en compose, CI ni scripts. Git conserva el historial.
  - **Tests:** `tests/test_f05_ia_honesta.py` (37): barrido de `src/` sin umbrales de presión literales, vistas vigentes en la base, un solo lector, SQL y Python eligen la misma mínima, alertas agrupadas solo con uniones, **cambiar una regla confirmada cambia las alertas de la siguiente simulación**, red sin población, **red sin telemetría sin alertas de IA**, estado y pronóstico sin sensores, patrón repetido sin anomalía, caída sintética con alerta y evidencia (telemetría sintética **solo en la base de pruebas**, borrada al terminar), histórico inactivo, filtro por origen, resumen sin desglose inventado, umbrales del mapa y frontend sin `PRESION_*_MCA`. Se adaptaron `test_ia.py` (clasificador con la regla), `test_auditoria.py` (las operativas quedan pendientes a propósito) y `test_f04_cierres.py` (presión mínima por el servicio). E2E 4 actualizado y E2E 14 nuevo ("Sin datos de sensores" en `/stumpy`).
- Verificación:
  - pytest 423/423 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK. E2E 14/14 local (`next start` + uvicorn) **sin reintentos**, con una cuenta `ingeniero` local (credenciales solo en el entorno). `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después).
  - **"Hecho cuando":** ningún umbral de presión fijo fuera de `audit_rules` (prueba de barrido en `src/`, vistas SQL vigentes y frontend; quedan solo tolerancias numéricas rotuladas como no normativas y los datos de la demostración `lib/demo`); una red sin telemetría no produce alertas de IA (prueba directa con la tarea, E2E 14 y en el despliegue).
  - **Docker real en este entorno:** imágenes `api` (853 MB) y `frontend` (285 MB). Compose de producción con **volúmenes nuevos**: `init` con código 0 (aplicó la 025; 13 reglas: 11 confirmadas y 2 operativas pendientes; 4 alertas agrupadas, una por red y tipo), los servicios sanos, con `PUERTO_API`, `PUERTO_FRONTEND` y `PUERTO_REDIS` cambiados (los usaba el entorno local). `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK y E2E 14/14 contra el despliegue (`E2E_BASE_URL=https://localhost`), sin reintentos.
- Pendiente o hallazgos:
  - **No verificado aquí:** la imagen `worker-ml` y STUMPY/N-HiTS en el perfil `ml` con telemetría real (no hay sensores; STUMPY se probó con la librería en el entorno local y telemetría sintética de test); el mapa base de CARTO y por tanto la capa de nodos coloreada con los umbrales nuevos sobre el mapa (la lógica está en las expresiones y la cubren lint, build y el panel; verlo en el PC del usuario); el job de CI en GitHub. Como antes, las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local).
  - **Para el ingeniero civil:** confirmar o ajustar `CAIDA_CRITICA_OPERACION` y `CAIDA_RIESGO_TELECONTROL` en "Reglas normativas" (hoy pendientes con los valores heredados). Revisar el criterio del mapa: antes 10–20 mca era advertencia; ahora el ▲ es solo sobre la presión estática máxima (Art. 62) y bajo la mínima del Art. 61 es ■.
  - **El dato de v9 no cambia la norma:** 77 % de las uniones bajo 15 mca apunta al modelo o a la calibración (F6, F16, F17). v9 sigue sin población registrada: hasta registrarla, su presión mínima es "Sin datos" y no genera alerta de mínima.
  - `vista_ultimos_resultados` (previa) toma el último resultado por `nodo_id` sin separar redes, y varias redes comparten ids (`RIO_SINU`); las vistas que dependen de ella heredan esa mezcla. Corregir con F13.
  - Las alertas manuales (`POST /alertas`) siguen sin `municipio_id` (previo). La tarea `fusionar_telemetria` sigue usando 15 % de desviación relativa (no es un umbral de presión en mca); candidato para una regla en F15.
  - Los umbrales de validación de campo (|Δ| 2 y 5 mca en `CONFIANZA_DELTA_*` del frontend, Semana 2) son de comparación medido-simulado, no de presión de servicio; quedaron igual. Si se quieren editables, llevarlos a `audit_rules` con F6 o F12.

### F4 — 23-nov-2026 — `fase/F04-cierres-backend` — `23930ac` (paso 0: `45f7c52`)
- Hecho (desde F7 `817c5a2`, que incluye F1–F3, sin reutilizar otras ramas):
  - **Paso 0 (hallazgos de F0.5), commit propio `45f7c52`:**
    - healthcheck de `postgres` por TCP (`pg_isready -h 127.0.0.1`) en los dos compose; `init` con `esperar_base()` (reintento acotado, `INIT_DB_INTENTOS`/`INIT_DB_PAUSA_S`);
    - `respaldo.sh`, `restore.sh` y `prueba_restauracion.sh` pasan todo por `dc()` en `lib_respaldo.sh`: `-f` por cada archivo de `COMPOSE_FILE` (por defecto `docker-compose.prod.yml`) y `-p` si hay `COMPOSE_PROJECT_NAME`, armado en cada llamada (el simulacro cambia ambos después de cargar la librería). `validar_compose` rechaza un compose sin `postgres`, `redis` y `api` (el de desarrollo). Guía 5.1 y cron corregidos; CI hace una restauración **en sitio** sin `COMPOSE_FILE` (token anterior en 401 y humo);
    - puertos del host por variable (`PUERTO_*`, valores de antes por defecto) en `.env.example`; **Postgres ya no se publica** (nada lo usa; override `scripts/compose.postgres-host.yml`);
    - `worker-ml`: `pip freeze` de la imagen `api` como restricción de `requirements-ml.txt` (no `-c requirements-core.txt`: pip no admite extras como `uvicorn[standard]` en restricciones). Resolución comprobada con `pip install --dry-run`: neuralforecast 3.3.0, torch 2.15.0, sin cambiar pandas ni numpy;
    - Uptime Kuma con `/app/extra/healthcheck` (el de su imagen); `.env.example` sin claves repetidas y con `openssl rand -hex 32` para Postgres; panel "Confianza del modelo" solo en `/mapa`;
    - plan: F0.5 hecha con su registro; notas de MinIO (F11, F20, F21), RAM (F20) y demora de `/auditoria` (F11, F13).
  - **Análisis de cierre en el backend:**
    - `src/api/services/cierre.py`: `buscar_aislamiento` (puerto de `findIsolationValves` sobre la topología real con networkx: recorre tuberías abiertas desde los dos extremos; válvulas y bombas son frontera; aísla solo si hay frontera y el segmento no tiene fuente). Si no, modo `solo_tuberia` con un mensaje que lo explica: **no se inventan válvulas** (el TS dibujaba dos "virtuales"). `nodos_sin_fuente` declara sin servicio por topología los nodos sin camino a un embalse o tanque, con presión `None` (con demanda fija EPANET da ahí unos −5,6·10⁶ mca). `analizar_cierre` simula base y cierre con WNTR y clasifica **todos** los nodos: `sin_servicio`, `bajo_minimo`, `con_caida`, `ya_bajo_minimo`, `sin_cambio`, `fuente`, con presión mínima base y con cierre, peor Δ y su hora.
    - Los cierres se aplican con `_aplicar_modificacion` de `scenarios.py` (`LinkStatus.Closed`; se agregó `cerrar_tuberia` a la rama de `cerrar_valvula`). `_obtener_ruta_inp_base` prefiere `red_activa.inp` (antes tomaba cualquier `.inp` en orden de `os.listdir`).
    - Tarea `api.tasks.scenarios.analizar_cierre` (`TareaRastreada`, cola `simulacion_interactiva` por `task_routes`, límite (170, 180) en `LIMITES`): copia el modelo bajo el mismo candado que los escenarios, toma la presión mínima de `audit_rules` según la población de la red (sin población: "Sin datos", no se supone un valor), agrega la ubicación de cada nodo y declara usuarios/población afectados como "Sin datos" (el modelo no los tiene); informa la demanda base sin servicio.
    - Endpoints: `GET /api/v1/escenarios/cierre/tuberias?red_id=` (todas las tuberías, sin límite) y `POST /api/v1/escenarios/cierre` `{red_id, tuberia_id}` → 202 con `task_id` (404 si la red o la tubería no existen); el resultado se lee en `GET /tareas/{id}`. Roles: `admin`, `ingeniero`, `operador` (y `gerencia` para listar).
  - **Frontend `/watermain`:** `useShutdownAnalysis` encola y sondea cada 1 s; panel "Analizar un cierre" con cobertura "N de N nodos", qué se cerró en realidad (▲ si no hay válvulas del modelo), métricas (■ sin servicio, ▲ bajo el mínimo de `audit_rules`), elementos confirmables (44 px), nodos afectados y borrador imprimible sin colores sueltos. Capa del mapa con `MAP_COLORS` y los íconos ■/▲ de `/auditoria`. El selector ya no inyecta "PVC (Simulado)" ni rugosidad 140. Se quitó el botón "Simular Impacto Completo (WNTR)", que enviaba un tipo `PIPE_STATUS` que el backend rechazaba siempre.
  - **Eliminado:** `epanet-js` (`package.json`, `package-lock.json` y `pnpm-lock.yaml`), `src/lib/watermain/`, `src/lib/epanet/`, el volcado `eslint-report.json` (código viejo con `epanet-js`; ahora en `.gitignore`) y el router `/api/v1/sync` ("Sincronización PWA" de eventos offline que marcaba todo como sincronizado sin guardarlo; nadie lo usaba). `docs/WASM_ENGINE.md`, `docs/PWA_OFFLINE.md`, `scripts/validate-wasm-parity.py` y las reglas, flujos y personas de agentes de las fases 10.1/10.2 pasaron a `docs/archive/wasm-pwa/` con un README del porqué. README raíz y del frontend, `playwright.config.ts` y las reglas de `.agents` ya no prometen WASM ni offline. No había manifest, service worker ni `next-pwa` en el frontend vivo.
  - **Tests:** `tests/test_f04_cierres.py` (18): red sintética con válvulas reales (aísla con V1 y V2; con un tanque en el segmento cae a `solo_tuberia`), v9 sin válvulas, **v9 completo con sus 1592 nodos** directo y **por la API con worker real** (1592 nodos con ubicación, `tareas_async` `COMPLETED` en 1 intento), cola y límite, `audit_rules`, 404/401 y lo retirado (sin `epanet-js`, sin WASM/PWA, sin `/sync`). v9 se registra solo en la base de pruebas si falta y se borra al terminar; su `red_activa.inp` no se escribe. `tests/test_f04_paso0_despliegue.py` (18) para el paso 0. E2E 13: "Analizar un cierre" de punta a punta.
- Verificación:
  - pytest 385/385 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK. E2E 13/13 local (`next start` + uvicorn) y 13/13 contra el despliegue, **sin reintentos**, con una cuenta `ingeniero` local (credenciales solo en el entorno). `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después). `grep -r epanet-js frontend/` no devuelve nada.
  - v9 completo en la interfaz (registrada solo en la base local de desarrollo): el selector lista las 1583 tuberías; cerrar `ACR_COR_MARTINEZ` da "1.592 de 1.592 nodos analizados", 72 nodos sin servicio (sector Cor. Martínez, 2,88 L/s de demanda base) y el aviso ▲ de que el modelo no tiene válvulas. Dos simulaciones de v9 tardan unos 1–2,5 s.
  - **Docker real en este entorno:** imágenes `api` (853 MB) y `frontend` (284 MB). Compose de producción con **volúmenes nuevos**: un solo `up -d`, `init` con código 0 sin ningún reintento de conexión, los 14 servicios sanos (Uptime Kuma `healthy`), con `PUERTO_API`, `PUERTO_FRONTEND` y `PUERTO_REDIS` cambiados (los usaba el entorno local) y Postgres sin puerto en el host. `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK. **Restauración en sitio siguiendo la guía 5.1 al pie de la letra** (sin `COMPOSE_FILE`, con `docker-compose.yml` en la carpeta): respaldo cifrado → `restore.sh` (escribiendo RESTAURAR) → verificada (2 dictámenes, 2 reportes, 11 archivos, verificación pública), ningún contenedor de desarrollo levantado, token anterior en 401 y humo verde. Simulacro (`prueba_restauracion.sh`) también OK con el despliegue real arriba.
- Pendiente o hallazgos:
  - **No verificado aquí:**
    - la imagen `worker-ml` con la restricción nueva (`download.pytorch.org` bloqueado): solo la resolución con `pip --dry-run`. Verificarlo en el PC del usuario (`docker compose -f docker-compose.prod.yml --profile ml build`, debe imprimir `worker-ml: pandas 2.2.3`);
    - el mapa base de CARTO (bloqueado: el mapa se queda en "Cargando la red…" en este entorno; con F0.5 se vio en el PC del usuario) y, por eso, la capa del cierre dibujada sobre el mapa; ver `/watermain` sobre v9 en el PC;
    - el job de CI en GitHub (solo corre en PR o en `main`), incluida la restauración en sitio nueva;
    - Docker Hub limitó las descargas: las imágenes base se bajaron de `mirror.gcr.io` y se construyeron sobre bases con la CA del proxy del entorno (solo local, nada en el repositorio).
  - Ningún modelo actual tiene válvulas (v9 tiene 12 bombas y 0 válvulas): todos los cierres reales salen hoy en modo `solo_tuberia`. El modo con válvulas del modelo está probado con una red sintética. Cargar válvulas de aislamiento reales en los modelos (catastro) es trabajo de datos, no de código.
  - En v9, 1213 de 1592 nodos ya están bajo 15 mca antes de cualquier cierre (presión mínima de las 24 h). Se rotulan "ya bajo el mínimo (no atribuibles al cierre)"; conviene revisarlo con la calibración (F6/F16/F17). v9 no tiene población registrada: si se registra como red, su presión mínima saldrá de `audit_rules`; hasta entonces "Sin datos".
  - `blue360-reforma/` (139 archivos versionados, una copia vieja del frontend) todavía usa `epanet-js` y el worker WASM. Está fuera de `frontend/` y del despliegue (`.dockerignore`); no se borró por ser trabajo de otros: **decidir si se archiva o elimina** (eliminada en F5 a pedido del usuario). `archive/frontends-discarded/` conserva sus `manifest.json` como archivo histórico.
  - El resultado de un cierre de v9 pesa unos 300 KB en `tareas_async.resultado` y en el backend de Celery (3 días); si se vuelve frecuente, guardar resultados en su propia tabla o en el almacenamiento de objetos (F11).
  - El análisis usa el modelo de demanda del `.inp` (DDA en todas las redes); los nodos sin servicio se determinan por topología, no por el solver.

### F0.5 — 23-nov-2026 — —, verificación local sin commit — sobre `817c5a2`
- Hecho (en el PC del usuario: Windows 11 + WSL2 Ubuntu 26.04 + Docker Desktop 4.90, VM con 8 CPU y 3,8 GiB de RAM, sobre `fase/F07-respaldos-restauracion`, commit `817c5a2`; informe en `~/aquality-verificacion/INFORME.md`, fuera del repositorio):
  - **OK:**
    - build: `api` 849 MB, `frontend` 285 MB, `worker-ml` 3,19 GB;
    - humo de producción;
    - mapa base real de CARTO con la red, y teselas `/tiles` en 200/204;
    - capa de confianza N0–N3;
    - auditoría: ejemplo limpio APROBADO; ejemplo con falla RECHAZADO con ■ T4 (D_MIN) y ■ J4 (incendio) en el mapa;
    - `worker-ml` con PyTorch 2.15.0+cpu y numpy 2.4.6 responde al ping;
    - respaldo cifrado y simulacro de restauración: huella y SHA-256 del PDF idénticos en los 3 dictámenes, y humo sobre lo restaurado.
  - **NO PROBADO:** `/watermain` (F4 no existía) y MinIO real (la imagen `minio/minio` ya no está en Docker Hub y `quay.io/minio/minio` pide autenticación).
  - **FALLAS** (corregidas en el paso 0 de F4, ver su entrada):
    - ALTA: con volúmenes nuevos, `init` fallaba con "Connection refused": el healthcheck de `postgres` pasaba por socket durante el servidor temporal de inicialización;
    - ALTA: `respaldo.sh`/`restore.sh` terminaron usando `docker-compose.yml` (desarrollo): la restauración en sitio abortó con "no such service: api" y su arranque final habría levantado los contenedores de desarrollo;
    - MEDIA: el 5432 del host, fijo en `docker-compose.prod.yml`, chocó con un PostgreSQL de Windows;
    - MEDIA: `worker-ml` instaló pandas 3.1.1 aunque `requirements-core.txt` fija 2.2.3;
    - BAJA: healthcheck de Uptime Kuma siempre `unhealthy` (archivo inexistente); `.env.example` con `APP_ENV` y `VERSION` repetidos y `openssl rand -base64` para una contraseña que va en una URL; el panel "Confianza del modelo" abierto en `/mapa` seguía abierto en `/auditoria` y tapaba los resultados.
- Pendiente o hallazgos (planificados):
  - fuente confiable de MinIO o alternativa S3 con versión fijada (F11, F20 y F21);
  - RAM mínima recomendada: el simulacro pidió unos 6 GB libres y pasó justo con 3,8 GiB (F20);
  - al reabrir un proyecto en `/auditoria`, los hallazgos tardan unos 5–12 s en dibujarse en el mapa (vigilar en F11 y F13).

### F7 — 23-nov-2026 — `fase/F07-respaldos-restauracion` — `65a200f`
- Hecho (desde F3, sin reutilizar otras ramas; se eligió F7 antes que F4 para cerrar el bloque "producción segura"):
  - **`scripts/respaldo.sh`:** un solo archivo `aquality_AAAAMMDDTHHMMSSZ.tar.age` con:
    - `db.dump` (`pg_dump -Fc`, con el usuario y la base del `.env` del contenedor; nada escrito a mano);
    - `archivos.tar.gz` con los volúmenes `epanet_modelos`, `epanet_calibrados`, `epanet_auditoria` y `reportes_pdf`;
    - `manifiesto.json`: cada dictamen con su huella y el SHA-256 del PDF, reportes, SHA-256 de cada archivo, migraciones aplicadas, conteos por tabla, tareas abiertas y `problemas_origen` (inconsistencias que ya había en el origen);
    - `SHA256SUMS`, y un `.sha256` del paquete al lado.
    - Orden manifiesto → base → archivos: los PDF y `.inp` se escriben antes que su fila, así que todo lo que la base menciona ya está en el disco.
    - Cifrado con age a una o varias claves **públicas** (`RESPALDO_AGE_DESTINATARIOS`); sin clave no corre, salvo `RESPALDO_SIN_CIFRAR=1` (solo pruebas).
    - Destino `local:/ruta` o `s3://bucket/prefijo` (S3 o MinIO con `RESPALDO_S3_ENDPOINT`; `aws` del host o la imagen `amazon/aws-cli:2.17.0`).
    - Retención por la fecha del nombre (`RESPALDO_RETENCION_DIAS`, 30) conservando siempre los `RESPALDO_RETENCION_MINIMA` (3) más recientes; con Object Lock el borrado fallido solo avisa. `RESPALDO_AVISO_URL` para un monitor *push* de Uptime Kuma.
    - Lee del `.env` solo `RESPALDO_*` y `AWS_*`, sin ejecutarlo; el entorno manda.
  - **`scripts/restore.sh`:** comprueba el `.sha256` y `SHA256SUMS`, descifra (`RESPALDO_AGE_IDENTIDAD`), rechaza un respaldo con migraciones que el código no conoce (salvo `--forzar`), detiene todo menos postgres y redis, borra y recrea la base y corre `pg_restore --no-owner --no-privileges --single-transaction`, vacía Redis, vacía y extrae los cuatro volúmenes, cierra las tareas abiertas, levanta el compose (el `init` aplica migraciones más nuevas) y verifica: SHA-256 de cada dictamen, reporte y archivo contra el manifiesto, conteos que no bajan y la verificación pública de cada dictamen. Pide escribir RESTAURAR salvo `--si`; `--sin-arrancar` se detiene antes de levantar.
  - **Decisión sobre Redis** (documentada en `docs/operacion/GUIA_BACKUP_RESTORE.md`, sección 2): **no se respalda y la restauración lo vacía.**
    - Las sesiones, los bloqueos de login y los contadores son efímeros. Restaurarlos reviviría sesiones revocadas: después de restaurar todos vuelven a iniciar sesión.
    - Las tareas encoladas no son efímeras, pero desde F3 cada tarea pedida por un usuario está en `tareas_async` antes de llegar a Redis. `python -m scripts.respaldo post-restauracion` las pasa de `PENDIENTE`/`IN_PROGRESS` a `FAILED` con "Restauración del respaldo …: la tarea estaba en cola o en curso … vuelva a lanzarla", y en cascada el run, la calibración o el escenario. Queda en `bitacora_accesos` (`restauracion_respaldo`).
    - No se reencola: el AOF y el `pg_dump` no son simultáneos, `tareas_async` no guarda los argumentos y relanzar a ciegas una calibración vieja es peor que avisar. Las tareas del *beat* se reprograman solas.
  - **`src/scripts/respaldo.py`** (dentro de la imagen `api`): `manifiesto`, `verificar` (con `--manifiesto` y `--url-api`) y `post-restauracion`, con SQLAlchemy Core y `text()`.
  - **`scripts/prueba_restauracion.sh`** + `scripts/compose.prueba-restauracion.yml`: restaura en un proyecto de compose aparte con volúmenes nuevos (sin puertos en `127.0.0.1`, Caddy en 8080/8443), se niega si el proyecto ya tiene volúmenes, comprueba **por Caddy** la verificación pública de cada dictamen y, con `HUMO_USUARIO`/`HUMO_PASSWORD`, corre el humo sobre lo restaurado. Se agregó al job de producción de CI: humo → respaldo cifrado → simulacro con humo.
  - **Hallazgo de F3 corregido:** `limpiar()` acepta `ambito` (`tareas_async`, `audit_runs` y `calibraciones` por id); el *beat* la llama sin él y limpia todo. Los 7 llamados de los tests pasan solo sus ids. La fixture `filas_ajenas` crea en cada test de `TestLimpieza` y `TestWorkerCaidoAMitadDeAuditoria` una tarea, un run, su proyecto y una calibración abiertos y viejos (30 días), y al terminar falla si alguno cambió. Se agregaron `test_fila_ajena_abierta_sigue_intacta` (reloj a +1 año) y `test_sin_ambito_limpia_todo_lo_vencido` (la limpieza global, dentro de una transacción que se deshace).
  - Se retiró `scripts/backup-to-s3.sh`. README, `RUNBOOK_INCIDENTES.md` (sección 6) y `.env.example` apuntan a los scripts nuevos. `docs/operacion/GUIA_BACKUP_RESTORE.md` se reescribió con el procedimiento probado; se quitaron los contactos de soporte inventados.
  - **Tests:** `tests/test_f07_respaldos.py` (26): sintaxis y permisos de los scripts, sin `bmuser`, carpetas iguales en bash, Python y el compose, override sin puertos, CI, validación de la configuración, lectura segura del `.env`, manifiesto, verificación (PDF alterado, dictamen o archivo faltante, problema previo del origen, verificación pública) y post-restauración sin tocar filas ajenas.
- Verificación:
  - pytest 351/351 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery. `tests/test_f03_celery_robusto.py` 31/31, incluidas las dos pruebas con worker real. E2E 12/12 local (`next start` + uvicorn) **sin reintentos** (`--retries=0`), con una cuenta `ingeniero` local (credenciales solo en el entorno). `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK; el frontend no cambió. `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después).
  - **Docker real en este entorno:**
    - compose de producción con volúmenes vacíos y `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK;
    - respaldo cifrado (304 KB: 1 dictamen, 1 reporte, 8 archivos). En la primera prueba se dejó a propósito una calibración `ejecutando` con su tarea `IN_PROGRESS`;
    - **"Hecho cuando":** `scripts/prueba_restauracion.sh` en un compose desechable con volúmenes nuevos, tres veces (la última dos veces seguidas con la imagen final). El dictamen restaurado tiene la misma huella (`db22807b…`) y el mismo SHA-256 del PDF (`2049d889…`) que el original. `/api/v1/auditoria/verificar/{huella}` por Caddy (`https://localhost:8443`) responde `valido`. Humo completo verde sobre lo restaurado. La tarea simulada quedó `FAILED` con el motivo y la calibración en `error`;
    - restauración **en sitio** sobre el despliegue `aquality`, desde S3 y desde disco: verificación OK, un token emitido antes responde 401 después y el humo queda verde.
    - Casos negativos: un paquete con un byte alterado y una clave age equivocada fallan antes de detener ningún servicio.
    - Se encontró y corrigió una carrera: con un volumen nuevo, la imagen de Postgres inicializa con un servidor temporal solo por socket, y `pg_isready` por socket decía "listo" antes de tiempo. Ahora se espera por TCP.
  - **S3:** la ruta `s3://` (subida, `.sha256`, retención con respaldos viejos falsos y descarga para restaurar) se probó contra **moto**, un emulador S3 local, con la imagen `amazon/aws-cli:2.17.0`. No se pudo bajar MinIO (quay.io bloqueado y Docker Hub limitado).
- Pendiente o hallazgos:
  - **No verificado aquí:**
    - un bucket S3 real, un MinIO real y Object Lock;
    - un servidor nuevo con dominio real;
    - el job de CI en GitHub (solo corre en PR o en `main`).
    - Como en F1–F3, las imágenes locales usaron bases con la CA del proxy del entorno y `mirror.gcr.io` (Martin con `MARTIN_IMAGE` por digest); nada de eso está en el repositorio.
  - **Entorno local:** sin `APP_ENV=test` las cookies salen `Secure` y dos tests de F2 fallan por http. CI ya lo define; quedó anotado en la sección 1.4. Además, `psycopg2-binary==2.9.9` y `sqlalchemy==2.0.23` no instalan en Python 3.13: el entorno local usa Python 3.11, igual que las imágenes.
  - El respaldo corre desde el host (cron), no desde el *beat*, porque necesita Docker. El simulacro necesita unos 6 GB libres para dos despliegues a la vez.
  - No se respaldan `.env`, certificados de Caddy, `grafana_data`, `uptime_kuma_data`, `ia_modelos` ni temporales (justificado en la guía). Los monitores de Uptime Kuma se configuran a mano.
  - Si se aprueba una calibración entre el `pg_dump` y la copia de archivos, el respaldo lleva el `red_activa.inp` nuevo con la base anterior. F11 (almacenamiento de objetos con versión por hash) lo resuelve; mientras tanto, conviene respaldar de madrugada.
  - El conteo `calibraciones` de `post-restauracion` solo cuenta las calibraciones sin tarea; las que se cierran en cascada desde `tareas_async` no se suman.
  - El simulacro deja el `init` crear el admin inicial si no existe en el respaldo. Es inocuo, pero conviene saberlo.
  - Grafana sigue con datasources que usan el usuario `bmuser` (`grafana/provisioning`). Es previo, pero en una instalación con otro `POSTGRES_USER` sus tableros no conectan. Candidato para F9 o F13.

### F3 — 23-nov-2026 — `fase/F03-celery-robusto` — `a3b7982`
- Hecho (desde F2, sin reutilizar otras ramas):
  - **Configuración** (`src/core/celery_app.py`): `task_acks_late` y `task_reject_on_worker_lost`; `result_expires` (3 días, `CELERY_RESULT_EXPIRES_S`); `visibility_timeout` de Redis en 2× el límite más largo + 600 s (4200 s), es decir, después de la limpieza; eventos de tareas para Flower.
  - **Límites por tarea** en `LIMITES` (blando, duro), aplicados con `task_annotations`; ningún decorador fija límites. Se conservaron los valores que ya regían (300 s por defecto, 1800 s la auditoría, 180 s SCADA), salvo las tareas de cada 5 min (270 s) y las que solo encolan o limpian (60–120 s).
  - **Rutas:** `task_routes` es la única fuente. Se quitó `queue=` de los decoradores, de todos los `send_task`/`apply_async` y del *beat*. STUMPY y N-HiTS van siempre a `ml` (antes el decorador decía `general`). La simulación manual y la de después de aprobar una calibración usan la tarea nueva `simular_red_interactiva`, que va a `simulacion_interactiva`.
  - **`TareaRastreada`** (`src/core/tareas.py`), base de todas las tareas (`task_cls`):
    - al empezar suma la ejecución en Redis (`aq:celery:ejecuciones:{task_id}:{reintento}`) y en `tareas_async.intentos`, y pasa el registro a `IN_PROGRESS`;
    - si el registro ya está `COMPLETED` (reentrega de algo que terminó) devuelve el resultado guardado sin repetir el trabajo;
    - más de `CELERY_MAX_REENTREGAS` reentregas (2 por defecto) → `TareaAbandonada`, con el motivo en el registro;
    - el fin (`COMPLETED`, o `FAILED` si lanza o devuelve `{"estado": "error"}`) se registra **antes** de que Celery guarde el resultado. En el despliegue se vio que, con `on_success`, un proceso muerto justo después de guardar `SUCCESS` dejaba el registro en `IN_PROGRESS` (Celery no reintenta: "succeeded before the worker was lost");
    - un fallo pasa a `error` el `audit_runs` y la `calibraciones` del mismo `task_id`.
  - **`encolar()`:** la API genera el `task_id`, registra la tarea (`PENDIENTE`, nombre y límite) y confirma antes de enviarla. Lo usan calibración, escenarios, reportes, carga de redes y auditoría (el run, su `task_id` y el registro van en la misma transacción). Si el broker falla, el registro queda `FAILED` (la auditoría responde 503). Antes, salvo la carga de redes, nada actualizaba `tareas_async`: las filas se quedaban en `PENDIENTE` para siempre.
  - **Limpieza** `limpiar_tareas_colgadas` (*beat* cada 5 min, cola `general`): marca error, con "Sin respuesta del worker durante más de N s…", lo que lleve más de 2× su límite en `PENDIENTE`/`IN_PROGRESS` (`tareas_async`, cada fila con su límite) y, en cascada, el run, el proyecto, la calibración o el escenario ligados; también los `audit_runs` y `calibraciones` sin registro de tarea.
  - **Idempotencia** (`sql/024_tareas_rastreadas.sql`, en el `init`, el compose de desarrollo y `run-migrations.sh`): `task_id` único en `audit_runs`, `calibraciones` y `reportes_generados`. La auditoría completada no se repite y la reentrega borra los hallazgos parciales; la calibración reutiliza su fila; el reporte no se genera dos veces. `tareas_async.municipio_id` admite NULL (auditoría de proyecto nuevo).
  - **`GET /tareas/{id}`:** si la base ya cerró la tarea, manda sobre Celery (un worker muerto deja Celery en `STARTED`); devuelve también `intentos`.
  - **Compose de producción:** `--max-memory-per-child` (`CELERY_MAX_MEMORIA_HIJO_KB`, 1 500 000 KB) en `worker-sim`, `worker-sim-interactivo` y `worker-auditoria`; `CELERY_MAX_REENTREGAS` en el entorno; **Flower 2.0.1** en el perfil `monitoreo` (imagen `api`, `127.0.0.1:5555`, no arranca sin `FLOWER_BASIC_AUTH`). `flower` se agregó a `requirements-core.txt`.
  - **Humo:** la tarea de la auditoría debe quedar `COMPLETED` en 1 intento y la del reporte `COMPLETED`.
  - **Tests:** `tests/test_f03_celery_robusto.py` (29): configuración, rutas y colas con worker en producción, `TareaRastreada`, limpieza con reloj fijado, idempotencia y la prueba del "Hecho cuando" con un worker Celery real (`tests/celery_lento.py`, cola propia):
    - se mata con SIGKILL el proceso que audita → el mensaje vuelve a la cola → el run termina **APROBADO** con `intentos = 2`;
    - se mata el worker entero → el run sigue `ejecutando`; la limpieza no lo toca antes de 2× el límite y después lo deja en `error` con el motivo (`GET /tareas` → `FAILURE`); al volver un worker, Redis reentrega el mensaje (aquí con visibilidad de 3 s) y la auditoría termina con `intentos = 2`.
  - Se adaptaron 5 tests que comprobaban la cola en el decorador o en el *beat*, o un `task_id` devuelto por un `send_task` falso: ahora comprueban lo mismo a través de `task_routes` y del registro previo.
- Verificación:
  - pytest 323/323 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery; `tests/test_f03_celery_robusto.py` 3 veces seguidas sin fallos. E2E 12/12 local (`next start` + uvicorn) sin reintentos, con una cuenta `ingeniero` local (credenciales solo en el entorno). `npm run lint` (0 errores; el aviso previo de `scripts/record-investor-demo.ts`) y `npm run build` OK; el frontend no cambió. `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después).
  - **Docker real en este entorno:** imágenes `api` (852 MB) y `frontend` construidas; `docker compose -f docker-compose.prod.yml --profile monitoreo up -d` con volúmenes vacíos: 14 servicios arriba. `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` (despliegue desechable) OK dos veces, la segunda con la imagen final.
  - **"Hecho cuando" sobre el despliegue:** SIGKILL al proceso hijo de `worker-auditoria` con el run en `ejecutando` (2 veces) → `WorkerLostError`, reentrega inmediata y run **APROBADO** con la tarea `COMPLETED` en 2 intentos. SIGKILL al worker entero → run `ejecutando`; `limpiar()` sin efecto ahora y con el reloj a +3601 s deja run y tarea en error con el motivo, y `GET /tareas` responde `FAILURE`; el contenedor se reinició solo. El *beat* ejecutó `limpiar_tareas_colgadas` en `worker-general`; sin perfil `ml` la cola `ml` quedó vacía. Flower: la interfaz y su API piden la clave.
- Pendiente o hallazgos:
  - **No verificado aquí:**
    - la reentrega por `visibility_timeout` en el despliegue (4200 s): se probó en pytest con 3 s;
    - la imagen `worker-ml` y el consumo real de la cola `ml` (`download.pytorch.org` bloqueado, como en F1);
    - el job de CI en GitHub (solo corre en PR o en `main`) y un servidor con dominio real.
    - Como en F1 y F2, las imágenes locales usaron bases con la CA del proxy del entorno y `mirror.gcr.io` (solo local, nada en el repositorio).
  - La limpieza cuenta desde la creación: una tarea que espera en cola más de 2× su límite (p. ej. varias auditorías seguidas con `worker-auditoria` de concurrencia 1) queda en error aunque luego se ejecute; al ejecutarse, el registro vuelve a avanzar y termina bien.
  - Flower 2.0 sirve `/metrics` y `/healthcheck` sin clave; por eso solo escucha en `127.0.0.1`. Para Prometheus en otra máquina, poner Flower detrás de Caddy con autenticación.
  - `tareas_async` conserva su vocabulario (`PENDIENTE`/`PENDING`, `IN_PROGRESS`, `COMPLETED`, `FAILED`) porque el frontend lo lee tal cual; un renombre al español va con F13.
  - Los límites siguen en 300 s para calibración, escenarios y carga de redes, como antes; la respuesta de la calibración anuncia `estimated_seconds: 600` (previo). Revisar con redes grandes (v9) en F4.
  - Los tests de limpieza fijan un reloj futuro y marcan en error las filas abiertas que haya en la base **de pruebas**; no correrlos contra una base con trabajo real.
  - El compose de desarrollo no tiene Flower ni límite de memoria por hijo (solo monta la `024`).

### F2 — 23-nov-2026 — `fase/F02-seguridad-acceso` — `4a56b53`
- Hecho (desde cero sobre F1; nada reutilizado de `fix/auditoria-lote-1-seguridad` ni de `v2.0-fase2-seguridad`):
  - **Sesiones** (`src/api/core/sesiones.py`, `security.py`, `routers/auth.py`):
    - el login abre una sesión en Redis (`aq:sesion:{sid}`) y entrega un acceso JWT de 30 min con `sid` y `typ=access`, más un *refresh* JWT rotativo (7 días) en la cookie httpOnly `refresh_token`, limitada a `/api/v1/auth`;
    - un acceso sin `sid` o con la sesión revocada responde 401 aunque su firma y su `exp` sean válidos;
    - `POST /auth/refresh` rota el *refresh* de forma atómica (Lua); presentar uno ya usado revoca la sesión completa;
    - `POST /auth/logout` revoca la sesión y borra las cookies; `cambiar-password` revoca las demás sesiones del usuario;
    - si Redis no responde, la autenticación falla cerrada (503).
  - **Límite de login** en Redis: contadores separados `aq:login:fallos:ip:*` y `aq:login:fallos:usuario:*`. El décimo fallo responde 429 con `Retry-After` y el bloqueo dura 15 min aunque la contraseña sea correcta. Un login correcto limpia el contador del usuario, no el de la IP. Configurable con `LOGIN_MAX_FALLOS` y `LOGIN_BLOQUEO_MINUTOS`. `/login` muestra "Demasiados intentos fallidos… Intenta de nuevo en N min." con la codificación ■ de alarma.
  - **Bitácora** `bitacora_accesos` (`sql/023_bitacora_accesos.sql`, agregada al `init`, al compose de desarrollo y a `run-migrations.sh`): login, login fallido, login bloqueado, logout, *refresh* reutilizado, cambio de contraseña, calibración aprobada, regla editada y telecontrol solicitado, aprobado o rechazado, con usuario, IP y fecha. Lectura en `GET /api/v1/auth/accesos` (solo `admin`).
  - **`nodos.py` eliminado**, junto con `db_helpers/nodos.py` y `schemas/nodo.py`. Ningún uso en el frontend, los E2E, los tests ni los scripts.
  - **`cuadrilla` → `operador`** en todos los `require_role` (`red.py`, `alertas.py`, `municipios.py`, `simulaciones.py`, `sync.py`, `tareas.py` y `campo.py`). Hasta ahora el operador recibía 403 en esas rutas. `/auth/me` y `cambiar-password` pasan a `require_role` con los 4 roles.
  - **WebSocket de SCADA:** solo lee la cookie `access_token` (se ignoran la query string y el header). Sin sesión, el handshake responde 401; con un rol distinto de `admin` o `ingeniero`, 403. Se corrigió además el `SessionLocal` que faltaba importar, que hacía fallar el stream.
  - **`/tiles`:** `forward_auth` de Caddy contra `GET /api/v1/auth/sesion` (204 o 401). Martin arranca con `martin/config.yaml` (`auto_publish: false`) y solo publica `mvt_nodos` y `mvt_tuberias`, en los dos compose.
  - **Frontend:** `apiClient` renueva la sesión una sola vez ante un 401 y repite la petición. `AuthGuard` renueva cada 25 min y al volver a la pestaña, para que las teselas no se pidan con un acceso vencido. "Cerrar sesión" revoca en el servidor.
  - **Tests:** `tests/test_f02_seguridad_acceso.py` (27). El test transversal recorre las rutas efectivas (sirve con FastAPI 0.165, que agrupa los `include_router`, y con versiones anteriores). Los tests que firmaban tokens sueltos usan sesiones reales (`tests/auth_util.py`). La fixture `cuadrilla_token` pasa a `operador_token`.
  - **E2E:** 10 (mensaje de 429), 11 (acceso vencido renovado sin volver al login) y 12 (cerrar sesión revoca).
  - **Humo:** 401 sin sesión en `/tiles` y el WebSocket, tesela con cookie, tabla no publicada en 404, logout revoca y, con `HUMO_BLOQUEO=1` (activado en CI), 10 fallos dan 429 con `Retry-After`.
- Verificación:
  - pytest 294/294 (2 *skips* previos por rutas `/app/...` de calibración), local con Postgres 16 + PostGIS en 5433, Redis y un worker Celery; E2E 12/12 local (`next start` + uvicorn) sin reintentos; `npm run lint` (0 errores; 1 aviso previo en `scripts/record-investor-demo.ts`) y `npm run build` OK; `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después).
  - **Docker real en este entorno:** imágenes `api` (841 MB) y `frontend` construidas; `docker compose -f docker-compose.prod.yml up -d` con volúmenes vacíos. `scripts/humo_produccion.sh` con `HUMO_BLOQUEO=1` OK por `https://localhost`: `/tiles` y WebSocket sin sesión en 401, tesela con sesión, `nodos` en 404 en Martin, auditoría **APROBADO**, reporte, logout con 401 y 429 al décimo fallo. E2E 12/12 contra el despliegue (`E2E_BASE_URL=https://localhost`) sin reintentos. En Chromium, el mapa dibujó la red con 28 teselas de `/tiles` (200/204) pasando por `forward_auth`; sin cookies, la misma tesela responde 401.
- Pendiente o hallazgos:
  - **No verificado aquí:**
    - el job de CI en GitHub (solo corre en PR o en `main`);
    - un servidor con dominio real y Let's Encrypt.
    - Como en F1, el mapa base externo se sustituyó por un estilo vacío y las imágenes locales usaron bases con la CA del proxy del entorno (solo local). Docker Hub limitó las descargas: se usó `mirror.gcr.io` con el mismo digest de Martin.
  - En desarrollo sin Caddy (`docker-compose.yml`, Martin en `:3001`) las teselas no exigen sesión; solo se limitan a las dos vistas.
  - `/docs` y `/openapi.json` siguen públicos detrás de Caddy (el paso 4 de la demo aún los usa). Conviene cerrarlos cuando F6 quite esa dependencia.
  - Tras un bloqueo, el contador por IP no se limpia con un login correcto. Detrás de un NAT compartido, 10 fallos de varias personas bloquean la IP 15 min; el administrador puede borrar `aq:login:fallos:ip:<ip>` en Redis.
  - F13 debe actualizar `martin/config.yaml` cuando renombre `municipio_id` en las vistas de teselas.

### F1 — 23-nov-2026 — `fase/F01-produccion-desplegable` — `8e964e2`
- Hecho:
  - `Dockerfile.prod` sin etapa de frontend. *Targets* `api` (núcleo + simulación, sin PyTorch, sin paquetes de sistema) y `worker-ml` (opcional). Sin `--target` sale `api`. Los workers de simulación, auditoría y general usan la imagen `api`: la API importa WNTR, así que una imagen `worker-sim` aparte tendría las mismas dependencias.
  - Dependencias en `requirements-core.txt`, `-sim.txt`, `-ml.txt` y `-dev.txt`. `requirements.txt` las agrega para desarrollo.
  - `docker-compose.prod.yml` reescrito:
    - servicio `init` (`src/scripts/inicializar_plataforma.py`): aplica `sql/` en el orden del compose de desarrollo, registra cada archivo en `migraciones_sql` (una base previa se marca sin reejecutar), crea el admin inicial desde `ADMIN_INICIAL_USUARIO`/`ADMIN_INICIAL_PASSWORD` e importa y simula las redes sin nodos. API y workers esperan a que termine bien;
    - Martin fijado por digest (0.8.0, la misma que ya corría `latest` en desarrollo) en `127.0.0.1:3100`; el frontend ya no apunta a `:3001` (Uptime Kuma);
    - `worker-ml` en el perfil `ml`. El *beat* programa la cola `ml` solo con `ML_HABILITADO=true`;
    - `IMAGE_REGISTRY` y `VERSION` configurables, sin `ghcr.io/tu-org`;
    - Caddy incluido: `/api` → API, `/tiles` → Martin, `/` → frontend, bajo el mismo dominio. Puertos internos solo en `127.0.0.1`.
  - Frontend: `/config.json` (*route handler*) con `AQUALITY_API_URL` y `AQUALITY_MARTIN_URL` leídos en ejecución. `apiClient` y el mapa los cargan antes de la primera petición. Sin `NEXT_PUBLIC_*` en producción.
  - `kpis.py` ya no importa `joblib` al cargar la API. Sin IA instalada, la predicción responde 503 con el motivo.
  - `sql/011_tiles_views.sql`: el `GRANT` a `bmuser` solo se aplica si el rol existe. Antes rompía cualquier instalación con otro usuario.
  - CI: construye `api`, `worker-ml` y `frontend` de verdad, exige que `api` pese menos de 1 GB, levanta el compose de producción y corre `scripts/humo_produccion.sh`. pytest corre sobre una base creada por el `init` y verifica el hash de `red_activa.inp`.
- Verificación:
  - pytest 267/267 (2 *skips* previos por rutas `/app/...` de calibración); E2E 9/9 local (`next start` + uvicorn); lint y build OK; `red_activa.inp` intacto (sha256 de las 5 redes igual antes y después).
  - **Docker real en este entorno:** `docker compose -f docker-compose.prod.yml up -d` con volúmenes vacíos dejó los 13 servicios arriba y sanos. Humo OK por `https://localhost` (Caddy): health, `/config.json`, tesela de Martin con datos, login, auditoría de `proyecto_nuevo_epsg9377.inp` **APROBADO** con dictamen PDF, y reporte semanal generado y descargable.
  - Mapa en Chromium sobre el despliegue: 32 teselas de `/tiles` con 200/204 y la red dibujada. El mapa base externo (`basemaps.cartocdn.com`) está bloqueado en este entorno: en la prueba se sustituyó por un estilo vacío.
  - E2E 9/9 contra el despliegue de producción (`E2E_BASE_URL=https://localhost`), sin reintentos.
  - Imagen `api`: 839 MB descomprimida.
- Pendiente o hallazgos:
  - **No verificado aquí:**
    - la imagen `worker-ml`, porque `download.pytorch.org` está bloqueado en este entorno;
    - el job de CI en GitHub, porque solo corre en PR o en `main`;
    - un servidor limpio con dominio real y Let's Encrypt.
    - Las imágenes locales se construyeron sobre bases con la CA del proxy del entorno (solo local, no está en el repositorio).
  - Martin 0.8 publica **todas** las tablas con geometría (incluidas `nodos`, `tuberias` y las de TIGER) sin autenticación en `/tiles/`. Ya pasaba en desarrollo en `:3001`. Conviene restringirlo con un archivo de configuración o subir a Martin ≥ 0.14 (`ghcr.io`): candidato para F2.
  - `scripts/install.sh` y `scripts/run-migrations.sh` siguen con el flujo anterior. El `init` los sustituye en producción, y F9 (Alembic) los retira.
  - La predicción N-HiTS desde la API necesita las librerías de IA dentro de la imagen `api`. Hoy responde 503 aunque el perfil `ml` esté activo; F14 lo resuelve con un pronóstico liviano.
  - El E2E 9 tenía una carrera: leía la barra antes de que se renderizara. Se agregó la espera.
