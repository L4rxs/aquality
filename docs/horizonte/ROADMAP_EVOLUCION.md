# Aquality: hoja de ruta de evolución

> **Nota de vigencia (post-M2):** la hoja de ruta estratégica vigente es [`AQUALITY_ROADMAP.md`](AQUALITY_ROADMAP.md) (`R-…`) junto con [`docs/horizonte/guia-tecnica/`](guia-tecnica/00-INDICE.md) (`G-…`), y el plan operativo único de ejecución es [`docs/proximos-pasos/PLAN_MAESTRO.md`](../proximos-pasos/PLAN_MAESTRO.md) (espejo en [`plan.yaml`](../proximos-pasos/plan.yaml)). Este archivo conserva únicamente el registro histórico de las semanas 1–4 y la **sección 0** operativa de despliegue actual.

**Registro vivo** de pendientes técnicos y próximas actualizaciones. Cada ítem dice **qué** falta, **por qué** importa y **cómo se sabe que está hecho**. Cuando un ítem se cierre, se marca `[x]` con la fecha y el commit, en lugar de borrarlo.

- **Última actualización:** 23-nov-2026, al cerrar la Semana 4 (rama `feat/semana4-alistamiento-piloto`). Lo que queda vigente para despliegue es la **sección 0**.
- **Plan operativo único (etapas E0–E6 post-M2):** [`docs/proximos-pasos/PLAN_MAESTRO.md`](../proximos-pasos/PLAN_MAESTRO.md) y [`plan.yaml`](../proximos-pasos/plan.yaml). Desde ahí se ejecuta el trabajo siguiente; este archivo conserva el historial de las semanas 1–4.
- **Guion de la demostración:** [`docs/piloto/GUION_DEMO_MINVIVIENDA.md`](../piloto/GUION_DEMO_MINVIVIENDA.md).
- **Contexto:** [`docs/archive/auditorias/AUDITORIA_AQUALITY_MINVIVIENDA_2026-11.md`](../auditoria/AUDITORIA_AQUALITY_MINVIVIENDA_2026-11.md).

## Estado de partida

| Entrega | Rama | Resultado verificado |
|---|---|---|
| Semana 1: "Verdad antes que brillo" (R1–R5, cero datos inventados, PyJWT/bcrypt, WNTR 1.5) | `fix/semana1-verdad-hidraulica` | pytest completo en verde |
| Semana 2: blindaje de `red_activa.inp`, E2E reales, confianza N0–N3, mediciones de campo | `feat/semana2-fiabilidad-campo` | 211/211 pytest (con el worker Celery activo), 6/6 E2E de Playwright contra FastAPI, `npm run lint` sin errores, `npm run build` OK |
| Semana 3: auditoría e interventoría de proyectos nuevos y ampliaciones | `feat/semana3-auditoria-redes` | 240/240 pytest (29 nuevos en `tests/test_auditoria.py`), 7/7 E2E (nuevo flujo de auditoría completo), `tsc` y `eslint` sin errores, `npm run build` OK; `red_activa.inp` con el mismo SHA-256 antes y después de la suite |
| Semana 4: reglas confirmadas, `/reportes`, fachada "Red / Proyecto", guion de demostración | `feat/semana4-alistamiento-piloto` | 253/253 pytest (9 nuevos en `tests/test_reportes.py`, 4 nuevos en `tests/test_auditoria.py`), 9/9 E2E (auditoría APROBADA, reportes y enlaces), `npm run lint` sin errores, `npm run build` OK; `red_activa.inp` intacto |

Las pruebas de las cuatro semanas se corrieron **fuera de Docker**: Postgres 16 + PostGIS, Redis, Python 3.11 y Celery locales. Por eso existe la sección 1.

---

## 0. Lista de verificación final de despliegue en Docker (antes de la reunión)

**Desde F1 (rama `fase/F01-produccion-desplegable`) el despliegue es `docker-compose.prod.yml`.** Un solo `up -d` levanta todo bajo un mismo dominio detrás de Caddy (`/` frontend, `/api` API, `/tiles` Martin). El servicio `init` aplica el esquema SQL, crea el admin inicial e importa y simula las redes antes de que arranquen la API y los workers. El frontend lee sus URLs en ejecución desde `/config.json`: la misma imagen sirve a cualquier cliente. La IA es opcional (`--profile ml` con `ML_HABILITADO=true`). El compose de desarrollo (`docker-compose.yml`) sigue igual.

**Desde F2 (rama `fase/F02-seguridad-acceso`) el acceso está cerrado:**
- `/tiles` solo entrega teselas con una sesión válida: Caddy hace `forward_auth` contra `/api/v1/auth/sesion` con las cookies de la petición. Sin sesión responde 401.
- Martin arranca con `martin/config.yaml` (montado en el compose) y solo publica `mvt_nodos` y `mvt_tuberias`. Las tablas `nodos`, `tuberias`, `mediciones_campo`, etc. ya no se publican.
- Sesiones en Redis: acceso de 30 min y *refresh* rotativo en cookie httpOnly (`/api/v1/auth`); cerrar sesión o cambiar la contraseña revoca. Si Redis cae, el login y la API responden 503 (fallan cerradas).
- Límite de intentos de login en Redis por IP y por usuario: al décimo fallo, 429 con `Retry-After` durante 15 min. Variables opcionales: `ACCESS_TOKEN_MINUTOS`, `REFRESH_TOKEN_DIAS`, `LOGIN_MAX_FALLOS` y `LOGIN_BLOQUEO_MINUTOS`; `JWT_EXPIRY_HOURS` ya no se usa.
- El WebSocket de SCADA exige la cookie de sesión y rol `admin` o `ingeniero`.
- El `init` aplica `sql/023_bitacora_accesos.sql` (tabla `bitacora_accesos`; consulta en `GET /api/v1/auth/accesos`, solo `admin`).

**Desde F3 (rama `fase/F03-celery-robusto`) las tareas sobreviven a un worker caído:**
- Celery confirma cada mensaje al terminar (`task_acks_late`) y lo devuelve a la cola si muere el proceso que lo ejecutaba. Si muere el worker entero, Redis lo reentrega pasado `visibility_timeout` (por defecto 4200 s, después de la limpieza). Tras `CELERY_MAX_REENTREGAS` reentregas (por defecto 2) la tarea queda en error con el motivo, sin más reintentos.
- El `beat` ejecuta cada 5 min `limpiar_tareas_colgadas` en `worker-general`: lo que lleve más del doble de su límite en pendiente o ejecutando (`tareas_async`, `audit_runs`, `calibraciones`) pasa a error con "Sin respuesta del worker…". Una auditoría queda en error a la hora (límite de 1800 s).
- Cada tarea tiene su límite de tiempo en `src/core/celery_app.py` (`LIMITES`) y su cola solo en `task_routes`. STUMPY y N-HiTS van siempre a la cola `ml`; sin el perfil `ml`, el *beat* sigue sin programarlas.
- Los workers `worker-general`, `worker-sim`, `worker-sim-interactivo` y `worker-auditoria` reciclan el proceso hijo que pase de `CELERY_MAX_MEMORIA_HIJO_KB` (por defecto 800 000 KB desde F27b) o tras `CELERY_MAX_TAREAS_HIJO` tareas (20).
- El `init` aplica `sql/024_tareas_rastreadas.sql` (intentos, límite e inicio en `tareas_async`; `task_id` en `calibraciones` y `reportes_generados`).
- Monitoreo opcional: `--profile monitoreo` con `FLOWER_BASIC_AUTH=usuario:clave` en `.env` levanta Flower en `127.0.0.1:5555` (túnel SSH). La interfaz pide la clave; `/metrics` (Prometheus) responde sin ella, por eso el puerto no sale de `127.0.0.1` ni pasa por Caddy.

**Desde F7 (rama `fase/F07-respaldos-restauracion`) hay respaldo y restauración probados** (detalle en [`docs/operacion/GUIA_BACKUP_RESTORE.md`](../GUIA_BACKUP_RESTORE.md)):
- `scripts/respaldo.sh` respalda en un solo archivo cifrado con age (`aquality_AAAAMMDDTHHMMSSZ.tar.age`) la base (`pg_dump -Fc`) y los volúmenes `epanet_modelos`, `epanet_calibrados`, `epanet_auditoria` y `reportes_pdf`, con un manifiesto de dictámenes (huella y SHA-256 del PDF), reportes y archivos. Destino `local:/ruta` o `s3://bucket/prefijo` (S3 o MinIO con `RESPALDO_S3_ENDPOINT`), retención por días con un mínimo de respaldos que nunca se borran. Se corre con cron desde el host; las variables `RESPALDO_*` y `AWS_*` van en el `.env`, solo con la clave **pública** age. `scripts/backup-to-s3.sh` se retiró.
- `scripts/restore.sh` reemplaza la base y esos volúmenes, cierra con error explícito las tareas que el respaldo dejó abiertas, levanta el compose y verifica los SHA-256 y la verificación pública de cada dictamen. Necesita la clave **privada** age (`RESPALDO_AGE_IDENTIDAD`), que se guarda fuera del servidor.
- **Redis no se respalda:** al restaurar se vacía, todos vuelven a iniciar sesión y las tareas en cola quedan en error con un motivo que pide relanzarlas (`tareas_async` es la fuente de verdad desde F3).
- `scripts/prueba_restauracion.sh` restaura un respaldo en un compose desechable (volúmenes nuevos, Caddy en 8443) junto al real, verifica por Caddy cada dictamen y corre el humo. CI lo hace en cada cambio.
- No se respaldan: `.env` (gestor de contraseñas), certificados de Caddy, datos de Grafana y Uptime Kuma, modelos de IA ni temporales.

**Desde F4 (rama `fase/F04-cierres-backend`) cambian el arranque, los puertos, la restauración y los cierres:**
- **Arranque a la primera con volúmenes nuevos:** el healthcheck de `postgres` comprueba por TCP (`pg_isready -h 127.0.0.1`) y el `init` reintenta la conexión de forma acotada (`INIT_DB_INTENTOS`, 30 × `INIT_DB_PAUSA_S`, 2 s). Antes, en una máquina limpia, el `init` podía fallar con "Connection refused" (hallazgo de F0.5).
- **Puertos configurables:** todos los puertos de diagnóstico se publican solo en `127.0.0.1` y se cambian en el `.env` (`PUERTO_REDIS` 6379, `PUERTO_API` 8000, `PUERTO_FRONTEND` 3002, `PUERTO_MARTIN` 3100, `PUERTO_GRAFANA` 3000, `PUERTO_UPTIME_KUMA` 3001, `PUERTO_FLOWER` 5555; Caddy sigue con `CADDY_HTTP_PORT`/`CADDY_HTTPS_PORT`). **Postgres ya no se publica**; para un `psql` desde el host: `-f scripts/compose.postgres-host.yml` (`PUERTO_POSTGRES`).
- **Restauración en sitio:** `respaldo.sh`, `restore.sh` y `prueba_restauracion.sh` usan siempre `docker-compose.prod.yml` con `-f`/`-p` explícitos (o `COMPOSE_FILE`/`COMPOSE_PROJECT_NAME`) y se niegan a correr con el compose de desarrollo. Procedimiento: [`docs/operacion/GUIA_BACKUP_RESTORE.md`](../GUIA_BACKUP_RESTORE.md) 5.1 (respaldo previo → restaurar → humo). CI la ejecuta en sitio además del simulacro.
- **`worker-ml`:** las librerías de IA se instalan con lo que ya trae la imagen `api` como restricción (pandas 2.2.3 del núcleo, no 3.x).
- **Uptime Kuma** usa el healthcheck de su imagen (antes salía siempre `unhealthy`).
- **"Analizar un cierre" (`/watermain`) corre en el backend:** `POST /api/v1/escenarios/cierre` encola `analizar_cierre` en `simulacion_interactiva` (lo atiende `worker-sim-interactivo`), que busca las válvulas de aislamiento del modelo y simula la red completa con WNTR. Se retiraron `epanet-js`, el motor WASM y el endpoint de sincronización offline `/api/v1/sync`; no hay PWA.

**Desde F5 (rama `fase/F05-ia-honesta`) la IA solo usa telemetría real y los umbrales de presión salen de `audit_rules`:**
- El `init` aplica `sql/025_ia_honesta_umbrales.sql`: dos reglas operativas nuevas en "Reglas normativas" (`CAIDA_CRITICA_OPERACION`, 5 mca, y `CAIDA_RIESGO_TELECONTROL`, 10 mca, el valor que antes estaba fijo en el código, **pendientes de revisión del ingeniero**), las columnas `alertas.origen` y `alertas.detalle`, y el rotulado del histórico: las alertas que la IA generó sobre la simulación y las alertas por nodo con umbral fijo quedan inactivas y rotuladas (no se borran).
- `check_alertas` crea **una alerta por red y tipo** con el conteo de nodos, los cinco peores y la regla usada (Art. 61 según la población de la red; Art. 62 para la máxima). Una red sin población registrada no evalúa la presión mínima.
- STUMPY y N-HiTS leen solo `telemetria_promedios`. Sin sensores suficientes, `/stumpy` y `/nhits` muestran "Sin datos de sensores…" y no hay alertas de IA (`GET /api/v1/ia/estado?red_id=`). El mapa colorea los nodos con `GET /api/v1/red/umbrales-presion?red_id=`.
- Se retiró `GET /api/v1/kpis/resumen` (cifras de ejemplo fijas, sin uso).

**Desde F6 (rama `fase/F06-calibracion-ui`) la calibración tiene pantalla y la documentación de la API ya no es pública:**
- El `init` aplica `sql/026_calibracion_ui.sql`: factores calculados y limitados por nodo, advertencia y huellas del candidato y del modelo aprobado en `calibraciones`, y dos reglas operativas nuevas en "Reglas normativas" (`VALIDACION_DELTA_ADVERTENCIA`, 2 mca, y `VALIDACION_DELTA_ALARMA`, 5 mca: |medido − simulado| de la validación de campo, antes fijos en el frontend; **pendientes de revisión del ingeniero**).
- **`/calibracion`** (barra superior): subir el CSV de facturación, seguir la tarea, comparar el candidato con el modelo activo, aprobar con confirmación explícita (frase obligatoria si no hay validación de campo) y ver las versiones del modelo. La aprobación reemplaza `red_activa.inp` de forma atómica (temporal y `os.replace`). El paso 4 del guion ya no usa `/docs`.
- **`/docs`, `/redoc` y `/openapi.json` solo para `admin`** (401 sin sesión, 403 con otro rol), también detrás de Caddy. Quien necesite la documentación interactiva entra primero a la plataforma con una cuenta `admin` en el mismo dominio.
- **`/accesos`** (solo `admin`, enlace en la barra): contadores de intentos fallidos por IP y por usuario y botón **Desbloquear**, registrado en `bitacora_accesos` (`login_desbloqueado`). Un login correcto descuenta un fallo de su IP (antes solo limpiaba el del usuario).
- `/watermain` y `/calibracion` exigen una red concreta: la barra no ofrece "Todas las redes" en ellos.
- `respaldo.sh` y `restore.sh` imprimen el proyecto de compose, los contenedores y los volúmenes que van a tocar antes de pedir RESTAURAR; si el proyecto no se llama `aquality`, exportar `COMPOSE_PROJECT_NAME` (guía 5.1).

**Desde F12 (rama `fase/F12-visitas-campo`) la oficina prepara las visitas de campo:**
- El `init` aplica `sql/027_planes_visita.sql` (`planes_visita`, `planes_visita_puntos`, `planes_visita_enlaces` y `mediciones_campo.plan_visita_id`).
- **`/visitas`** (barra superior, entre Telecontrol y Campo; `ingeniero` y `admin` crean, editan y cierran, `operador` consulta): puntos sugeridos con su porqué, presión esperada simulada a la hora de la visita con su banda Monte Carlo (tarea `simular_plan_visita` en `simulacion_interactiva`, la atiende `worker-sim-interactivo`; sin ella dice "Sin simulación para esa hora"), hoja PDF con croquis y QR, y cierre con lo cubierto, lo pendiente y el cambio de confianza. Las lecturas se registran en `/campo` eligiendo el plan.
- **Ruta pública nueva** `POST /api/v1/visitas/enlace` y página **`/visita`**: el celular de la cuadrilla abre el plan sin sesión con un token aleatorio limitado al plan, que viaja en el fragmento `#t=` de la URL (no llega a los logs de Caddy). Vence (`VISITA_ENLACE_DIAS`, 7 días por defecto, máximo 90), se revoca a mano o al cerrar el plan y cada uso queda en `bitacora_accesos`. El enlace se arma con `PUBLIC_URL` (D6): debe ser la dirección que abre un celular.
- El humo (D9) crea, simula, imprime y cierra un plan "Humo F12" en la red del humo y comprueba el enlace sin sesión; el plan queda cerrado en la base.

**Desde F9 (rama `fase/F09-alembic`) el esquema se migra con Alembic:**
- El `init` ya no aplica archivos de `sql/`: corre las migraciones de `alembic/versions/` y decide solo el camino. **Base vacía** (volúmenes nuevos): `alembic upgrade head`. **Base existente de antes de F9** (sin tabla `alembic_version`): si su registro `migraciones_sql` muestra archivos faltantes de la cadena anterior, los aplica; luego la **estampa** en `0001_esquema_base` y sigue con `upgrade head`, sin reejecutar el esquema ni tocar los datos. **Base ya versionada**: `upgrade head`. Una base a medio crear sin registro no se toca y el `init` falla con el comando manual en el mensaje.
- Comando manual (la misma lógica del `init`): `docker compose -f docker-compose.prod.yml run --rm init python -m scripts.migraciones estado` (revisión actual) y `… run --rm init python -m scripts.inicializar_plataforma --solo-esquema` (migrar); también `scripts/run-migrations.sh [estado]`. Con Alembic directo, dentro de la imagen: `alembic current`, `alembic upgrade head` y, solo para una base de antes de F9 completa, `alembic stamp 0001_esquema_base`.
- La cadena anterior quedó congelada en `sql/legacy/` (con su README); la revisión base es idéntica a ella (esquema, vistas, funciones, triggers, índices y semillas), lo compara CI. El compose de desarrollo ya no monta `docker-entrypoint-initdb.d`: tiene un servicio `migraciones` que corre antes de la API.
- **Respaldos (F7):** el manifiesto lleva `alembic_version`. Un respaldo hecho **antes de F9** se restaura en una instalación con F9: `restore.sh` lo acepta y, al arrancar, el `init` estampa la base restaurada y la lleva a `head` (guía de respaldos, sección 5.4).
- Paso 0 de F9 (verificación de F6 + F12 en el PC): orden fijo de las capas del mapa (red, resultados y ■/▲), menos teselas por pantalla (hasta z14), horas siempre en hora de Colombia (también en los PDF), `/mapa` con una sola fuente de presión (`GET /api/v1/red/estado-presion`), y `/visitas` con puntos numerados, encuadre y vista previa de las sugerencias.

**Desde F10a (rama `fase/F10a-orden-estandar`) la marca es única y cambian valores por defecto:**
- Marca Aquality en todo el producto. El frontend vive en `frontend/aquality-web` (y la página de presentación en `frontend/aquality-landing`); el repositorio se llama `aquality` (`git remote set-url origin https://github.com/L4rxs/aquality.git`).
- Valores por defecto `POSTGRES_DB=aquality` y `POSTGRES_USER=aquality_app` (antes la base tenía el nombre anterior del producto y el usuario era obligatorio). El proyecto de compose sigue siendo `aquality`, así que los volúmenes no cambian: se quedan como `aquality_*` por decisión del usuario ([ADR 0008](../adr/0008-volumenes-produccion-aquality.md)). **Una instalación anterior a F10a** cuyo `.env` no fija `POSTGRES_DB` debe ejecutar `scripts/compat_nombres.sh --aplicar` antes de actualizar; si no, el `init` se detiene y lo indica (guía de respaldos 5.5). Grafana toma base, usuario y clave del `.env`.
- Redis queda fijado en la serie 7.2 (`redis:7.2-alpine`, la última con licencia BSD) en los dos compose y en el CI; antes `7-alpine` podía resolver a 7.4+ (RSALv2/SSPL). Fijarla por digest o pasar a Valkey queda para F20/F23.
- Caddy espera a que la API esté sana, cierra las conexiones ociosas hacia la API antes que uvicorn (60 s contra 75 s) y reintenta 10 s la conexión si la API no la acepta: corrige el 502 del primer cierre tras arrancar (paso 0 de F10a).
- Revisión de Alembic `0002_enlace_visita_reimprimible` (la aplica el `init`): imprimir la hoja de un plan reutiliza su enlace vigente; uno nuevo solo con "Generar enlace nuevo", que revoca el anterior.
- Errores de la API en formato RFC 9457 (`application/problem+json`, mensajes en español).

**Desde F10b (rama `fase/F10b-capa-datos`) hay una sola capa de datos (sin cambios de configuración):**
- Las imágenes `api` y `worker-*` usan el driver **psycopg 3** (`psycopg[binary]`) con SQLAlchemy 2; ya no instalan `psycopg2`. `DATABASE_URL` se sigue escribiendo como `postgresql://usuario:clave@postgres:5432/base` (la leen también `pg_dump` y los scripts de respaldo); la API la traduce sola al dialecto `postgresql+psycopg`.
- Un solo *pool* de conexiones por proceso (antes el simulador y el importador abrían conexiones aparte). Guardar los resultados de una simulación e importar una red usan `COPY` binario: la importación de v9 pasa de ~0,5 s a ~0,08 s.
- Con un *refresh* inválido, `POST /api/v1/auth/refresh` responde 401 **y borra** las cookies de sesión del navegador.
- Respaldos de antes de F10b se restauran igual: el esquema no cambió (sin revisión de Alembic nueva).

**Desde F25 (rama `fase/F25-importacion-universal`) "Añadir red" acepta cualquier `.inp` y pide confirmación ([ADR 0011](../adr/0011-ingesta-unica-de-modelos.md)):**
- Revisión de Alembic `0003_importacion_universal` (la aplica el `init`): `municipios.es_demostracion`, `crs_origen` y `georreferencia`, tabla `importaciones_red` y `nodos.geom` opcional (redes sin coordenadas). Las redes `cerete` y `red_cerete_profesional_v9` quedan marcadas como **red de demostración** (barra superior y PDF). Sin variables nuevas en el `.env`.
- "Añadir red" en dos pasos: subir el `.inp` → **informe previo** (codificación, unidades, fórmula, sistema de coordenadas, diagnóstico, simulación de prueba y lo no soportado) → confirmar nombre, población, coordenadas y la marca de demostración → la carga corre en `worker-sim-interactivo` (límite de 300 s, como antes) y activa la red al terminar. Modelos en metros MAGNA-SIRGAS (Origen Nacional, Gauss-Krüger y cuadrículas urbanas), WGS84, UTM, coordenadas locales con puntos de control y redes sin coordenadas. El nombre nunca pisa otra red (sufijo); reemplazar exige elegir la red y escribir su nombre.
- Sin límites fijos de nodos en la interfaz: `/api/v1/red/nodos` y `/red/tuberias` paginan por cursor (`despues_de`/`siguiente`).
- Respaldos de antes de F25 se restauran igual: el `init` (o `alembic upgrade head`) aplica la 0003 sobre la base restaurada.

**Desde F26 (rama `fase/F26-actualizacion-plataforma`) cambian las versiones de la plataforma y el volumen de la base ([ADR 0012](../adr/0012-versiones-de-la-plataforma.md)):**
- **PostgreSQL 18 + PostGIS 3.6** (`postgis/postgis:18-3.6`) en un **volumen nuevo**, `aquality_postgres18_data`. Una instalación anterior **no** se actualiza con un simple `up -d`: arrancaría con una base vacía. Procedimiento: respaldo con la versión anterior → `down` (sin `-v`) → código F26 → `up -d` → `restore.sh` del respaldo → humo ([guía de respaldos 5.6](../operacion/GUIA_BACKUP_RESTORE.md)). El volumen de PostgreSQL 15 queda intacto como vuelta atrás hasta que se borre a mano.
- **Valkey 9.0.8** como broker (el servicio sigue llamándose `redis`, sin cambios en `.env`; lee el volumen de Redis 7.2). En la nube: ElastiCache Valkey (AWS) o Azure Managed Redis 7.4; el CI prueba Valkey y Redis.
- **Python 3.14 sobre Debian 13** en las imágenes `api` y `worker-ml`, con las dependencias exactas y sus huellas (`requirements-*.lock`); **Node 24 LTS** en el frontend; **Martin 1.16.1**, **Grafana 12.4.16**, **Caddy 2.11.9** y **Uptime Kuma 2.5.13**, todas fijadas por digest. Los resultados de simulación no cambian (46 redes comparadas, diferencia 0).
- Revisión de Alembic `0004_reglas_hidrantes_y_avisos` (paso 0): regla `HIDRANTE_DIST_MAX` (300 m) **pendiente de confirmación del ingeniero** en "Reglas normativas" (mientras lo esté, un dictamen sin hallazgos sale "con observaciones") y aviso ▲ en `INCENDIO_CAUDAL` por la discrepancia 5/10 L/s; radio de empalme por defecto de 2 m, advertencia de "malla de paso" e identificadores de más de 31 caracteres en el informe previo.
- Construir las imágenes de Python requiere salida a `deb.debian.org` (gcc/g++ para compilar WNTR) y a `download.pytorch.org` para `worker-ml`.

**Desde F8 (rama `fase/F08-particionado`) las series de tiempo están particionadas por mes y la simulación horaria es incremental ([ADR 0013](../adr/0013-particionado-mensual-y-simulacion-incremental.md)):**
- Revisión de Alembic `0005_particionado_mensual` (la aplica el `init`): `resultados_simulacion`, `telemetria_raw` y `mediciones_campo` pasan a tablas particionadas por mes **conservando sus datos** (filas, `id`, secuencias, vistas, claves foráneas). Sin extensiones: igual en servidor propio, RDS y Azure Flexible Server. En una base grande el primer `init` tarda lo que una copia de esas tablas y necesita espacio para ella; hacer antes un respaldo (guía 5.7).
- Tarea diaria nueva del *beat* (`mantener_particiones`, 2:20, cola `general`; también la corre el `init`): crea las particiones de los próximos meses y aplica la retención. Variables nuevas, opcionales, en el `.env`: `PARTICIONES_MESES_ADELANTE` (3) y `RETENCION_RESULTADOS_SIMULACION_MESES` (0 = sin límite), `RETENCION_TELEMETRIA_RAW_MESES` (1) y `RETENCION_MEDICIONES_CAMPO_MESES` (0).
- La simulación horaria solo escribe la hora nueva (24 veces menos filas; con v9 el guardado pasa de ~1,4 s a ~0,05 s); si cambia el modelo activo, reescribe la ventana de 24 h.
- Respaldos de antes de F8 se restauran igual: el `init` aplica la 0005 sobre la base restaurada.

**Desde F27 (rama `fase/F27-reglas-y-firma`) — reglas por tipo de fuente, cotejo con el texto literal y firma profesional del ingeniero ([ADR 0014](../adr/0014-firma-electronica-y-preparacion-pades.md)):**
- Revisiones de Alembic `0006_importacion_asincrona` y `0007_reglas_tipo_fuente` (las aplica el `init`; solo avanzan). La 0007 clasifica cada regla en **normativa**, **criterio técnico** o **criterio operativo** (solo la normativa confirmada rechaza un diseño), agrega las tolerancias por área de los arts. 61 y 62, las reglas por población, zona y altitud (diámetro mínimo urbano/rural, caudal de incendio por población, hidrantes simultáneos, dotación, K1/K2, pérdidas) y la velocidad de lavado (1,8 m/s, de operación). **Las reglas nuevas de valores declarados quedan "pendientes de confirmación"** hasta cotejarlas con el texto literal de la Res. 0330 (`docs/normativa/RES_0330_2017_extractos.md`): mientras tanto, un dictamen sin hallazgos sale "con observaciones".
- La auditoría pide la **zona** (urbana/rural) y el **tipo de zona** del proyecto, y acepta valores de diseño declarados (dotación, altitud, K1, K2, pérdidas); el ensayo del guion los usa (pasos 3 y 5).
- **Valkey usa un volumen nuevo `valkey_data`** (Valkey 9 no lee el RDB de Redis 7.4) y Grafana borra por nombre las fuentes de datos antiguas antes de crear las nuevas (guía 5.6). El volumen `redis_data` queda sin uso: se borra a mano cuando todo funcione.
- El informe previo de "Añadir red" es asíncrono (redes de miles de nodos ya no agotan el plazo del navegador); las teselas van por red y por versión (una red importada se ve sin reiniciar Martin); el análisis de cierre simula solo presiones de las primeras 24 h y reutiliza la simulación base; `/watermain` dibuja la zona del cierre.
- **D2 desde F27:** además de las reglas de antes, `audit_rules` trae las de F27; en una base nueva quedan en `pendiente_revision_ingeniero` las de valores declarados (dotación, K1, K2 y pérdidas), y `HIDRANTE_DIAMETRO` inactiva hasta tener la cifra del art. 72. La 0007 confirma las que el usuario precisó (arts. 61, 62, 70, 71 y 92A).
- **Cotejo con el texto literal** (revisión `0008_cotejo_texto_literal`): todas las reglas normativas quedan confirmadas con su cita literal; el diámetro del hidrante (art. 72) es 75 mm en zona unifamiliar, 100 mm en zonas densas y 150 mm sobre tubería de 150 mm. La auditoría acepta además el diámetro de los hidrantes y la densidad (hab/ha). Con eso el ejemplo limpio sale **Aprobado** y el humo lo espera así.
- **Firma profesional** (revisiones `0009_perfil_profesional`, `0010_documentos_firmados`, `0011_aval_reglas`): módulo **Firma** (`/firma`, roles admin e ingeniero). El ingeniero carga su perfil (matrícula COPNIA, certificado de vigencia y firma escaneada; datos personales con finalidad declarada) y un `admin` distinto lo valida. El dictamen y el reporte semanal nacen **"Pendiente de firma"**; el ingeniero los firma con declaración de responsabilidad y su contraseña; el PDF firmado lleva nombre, matrícula, firma, huella SHA-256 y QR; un firmado es inmutable (disparador en la base) y solo se anula y reemplaza con motivo. Un ingeniero validado **avala la versión vigente del conjunto de reglas**; sin aval, el dictamen dice "REGLAS SIN AVAL PROFESIONAL".
- **Nuevos archivos en el volumen `epanet_auditoria`:** `perfiles/` (certificados y firmas escaneadas) y `firmados/`; van en el respaldo cifrado (guía 5.8). Los dictámenes emitidos antes de F27 se siguen verificando, pero no tienen documento firmable: para firmarlos se vuelve a auditar.
- **Firma digital PAdES:** preparada, no implementada. `FIRMA_DIGITAL_PROVEEDOR` queda vacía (firma electrónica). Si se define sin un conector de una entidad acreditada por el ONAC instalado, la firma se rechaza (503).

**Desde F11 (rama `fase/F11-repositorio-modelos`) los archivos van a un almacén de objetos y los modelos tienen versiones ([ADR 0015](../adr/0015-almacen-de-objetos-y-repositorio-de-modelos.md)):**
- **Servicio nuevo `almacen`:** SeaweedFS 4.56 (S3 con Object Lock), imagen oficial fijada por digest, volumen `almacen_objetos`. **Variables nuevas obligatorias en el `.env`:** `ALMACEN_S3_ACCESS_KEY` y `ALMACEN_S3_SECRET_KEY` (sin ellas `almacen` no arranca). En AWS o Azure se cambia solo la configuración: `ALMACEN_TIPO` (`s3` o `azure`), `ALMACEN_S3_ENDPOINT` vacío para Amazon S3, o `ALMACEN_AZURE_*`; `ALMACEN_RETENCION_DIAS` (3 650 por defecto) fija cuánto tiempo no se puede borrar un documento firmado.
- Revisión de Alembic `0012_repositorio_modelos` (la aplica el `init`): `modelos_version` (cada versión del `.inp` de una red con su número dentro de la red, SHA-256, padre, origen, aprobador y métricas; no se modifica) y la versión activa en `municipios.modelo_version_id`. Aprobar una calibración o reemplazar una red **promueve** una versión nueva de forma atómica; dos aprobaciones simultáneas desde el mismo modelo: la segunda responde 409.
- Al actualizar, el `init` crea el bucket con bloqueo de objetos y sube los volúmenes anteriores: los `red_activa.inp` quedan como la **versión 1** de cada red con el mismo SHA-256, los PDF ya emitidos siguen verificando y los firmados quedan bloqueados (guía de respaldos 5.9).
- **Los workers no montan volúmenes** (salvo `ia_modelos` para la IA): leen el modelo activo y escriben dictámenes, reportes y candidatos en el almacén, con una caché local comprobada por SHA-256. Pueden correr en otros servidores (F20). Los volúmenes anteriores (`epanet_modelos`, `epanet_calibrados`, `epanet_auditoria`, `reportes_pdf`) quedan montados solo en el `init` y, en solo lectura, en la API, durante la transición; `calibration_tmp` se retira.
- **Dictámenes y reportes con identificador visible no secuencial** (`AUD-…`, `REP-…`) en el PDF, el nombre del archivo y la descarga; tras una restauración los números ya no se reutilizan y queda el evento `restaurado_desde` en `bitacora_accesos`.
- La confianza **N2** (medición de campo) y **N3** cuentan solo para la versión activa del modelo: recargar o reemplazar una red los invalida.
- El respaldo incluye el almacén (`almacen.tar.gz`); un respaldo anterior a F11 se restaura en F11 y el `init` sube sus archivos.

**Desde F27b (rama `fase/F27b-correcciones-verificacion`) — correcciones de la verificación de F27 + F11 en el PC:**
- **Grafana 12 en su propio volumen `grafana12_data`** (los dos compose): seguir la guía ya no migra `grafana_data` de Grafana 10, que queda intacto para volver atrás. Ya no hace falta el *override* de la verificación.
- Revisiones de Alembic `0013_auditoria_acoplada` (nueva versión del conjunto de reglas: art. 71 como separación entre hidrantes consecutivos por la red, proyectos acoplados con válvulas, demanda existente y tolerancias del art. 61 en usuarios existentes) y `0014_gestion_usuarios`. **La versión nueva de las reglas queda sin aval** hasta que un ingeniero la avale; los documentos ya firmados no cambian (mismo SHA-256, misma verificación pública).
- **Usuarios desde la plataforma** (`/usuarios`, solo `admin`): crear con contraseña inicial que la persona cambia al entrar, desactivar (cierra sus sesiones), reactivar y poner una contraseña temporal. El admin también desactiva y reactiva perfiles profesionales, y el ingeniero puede **revocar su aval** con motivo. La bitácora registra las autovalidaciones rechazadas y las firmas fallidas con su motivo. Ya no se crean cuentas por SQL.
- **Atribución del mapa** (© OpenStreetMap, CARTO o Esri) siempre visible, también en `/mapa` sobre la barra de tiempo. `/overview` muestra cada indicador desde su dato real (calibración aprobada, telemetría, alarmas).
- Informe previo: los sectores se toman solo de etiquetas de nudos (sin sensores, tanques ni puntos aislados); aviso si el nombre pasa de 100 caracteres o si ningún nudo trae cota.
- Cierres: reutilizan la simulación base en una red recién importada (caché en `ALMACEN_CACHE_DIR/cierre_base`) y el resultado separa los tiempos. La banda de confianza tras importar se retrasa `CONFIANZA_RETRASO_TRAS_IMPORTAR_S` (300 s). `/watermain` dibuja todas las tuberías también por debajo de la z13.
- Los workers reciclan el proceso hijo (`CELERY_MAX_MEMORIA_HIJO_KB`, 800 000 KB; `CELERY_MAX_TAREAS_HIJO`, 20).
- El `init` sigue corriendo en cada `up -d`, pero ya no vuelve a leer los volúmenes anteriores a F11 si no cambiaron (`INIT_FORZAR_MIGRACION=1` lo fuerza). `restore.sh` avisa con poca memoria y su vista previa dice qué reemplaza; `python -m scripts.respaldo revisar-almacen` revisa el almacén (guía de respaldos 5.1 y 5.9).

**Desde F13 (rama `fase/F13-organizaciones-rls`) — `red` en vez de `municipio`, organizaciones y aislamiento con RLS ([ADR 0016](../adr/0016-organizaciones-y-rls.md)):**
- Revisiones de Alembic `0015_renombre_red` (`municipios` → `redes`, `municipio_id` → `red_id`, `audit_*` → `auditoria_*`, reversible) y `0016_organizaciones_rls`. **Todo lo existente pasa a la organización inicial** (id 1, `inicial`, nombre de `ORGANIZACION_INICIAL_NOMBRE`; por defecto "Organización inicial"). Las redes con el mismo nombre visible en la organización (sin distinguir mayúsculas) se renombran con " (2)" (el `init` lo deja en su log). Los documentos firmados no cambian: mismo SHA-256, huella, identificador visible y verificación por QR.
- **Row-Level Security:** la API y los workers consultan con el rol `aquality_rls` y la organización del usuario (o de la tarea). El `init` crea el rol si falta y le da los permisos (`aq_otorgar_rls()`); al restaurar un respaldo anterior a F13 en un servidor nuevo, el rol se crea en ese `init`. Una consulta sin organización no ve nada (falla cerrada).
- **Teselas:** Caddy hace `forward_auth` contra `/api/v1/auth/teselas` (antes `/api/v1/auth/sesion`), que exige `red=<id>` de una red del usuario u `org=<id>` de su organización. Martin ya no publica `mvt_nodos` ni `mvt_tuberias` (todas las redes de la plataforma); el mapa sin red elegida pide `mvt_red_*?org=<id>`.
- **Alias obsoletos durante una versión** (cabecera `Deprecation: true`): `/api/v1/municipios/…`, los parámetros `municipio_id`, `municipio_codigo` y `municipio`, el campo `target_municipio_id` de la auditoría y la variable `MUNICIPIOS` (ahora `REDES`). Los campos JSON de las respuestas ya dicen `red_*`.
- **Nombres de red:** únicos por organización (409 al dar de alta un nombre repetido; "Cereté" y " cereté " son el mismo). El código interno sigue siendo único en la plataforma y lleva sufijo si choca.
- **Almacén:** los objetos nuevos van bajo `org/<id>/` (los anteriores a F13 no se mueven y son de la organización inicial).
- Grafana sigue viendo todas las organizaciones (es del operador de la instalación); el catálogo de reglas es global. Ambas cosas se revisan en F21.

**Desde F24a (rama `fase/F24a-sistema-visual-cartografia`) — cartografía de la red y sistema visual ([`DESIGN.md`](../../DESIGN.md), sección "Cartografía de la red"):**
- Revisión de Alembic **`0017_cartografia_red`** (reversible): `tuberias.tipo_valvula`, `tuberias.estado_inicial` y `tuberias.consigna`, `nodos.etiqueta`, tabla `caudales_tuberia` (caudal medio con signo y velocidad de la última simulación, **con RLS** por red) y funciones `mvt_red_nodos`/`mvt_red_tuberias` que entregan esos atributos y `elemento` (hidrante, sensor, medidor). Las bombas viajan también por debajo de la z13. **El `init` la aplica solo**; las redes ya importadas completan válvulas y etiquetas en su próxima simulación, y el flujo aparece desde entonces (no hace falta reimportar).
- **Importador:** las etiquetas de `[TAGS]` se leen completas, con espacios y con o sin comillas ("San Jose", "20 de Julio"). Si un archivo trae nombres con espacios **sin comillas**, el informe previo lo avisa (`ETIQUETAS_CON_ESPACIOS`, advertencia) con ejemplos de línea; la red se importa igual.
- **Mapa:** iconos hidráulicos propios (válvulas por tipo, bomba, tanque, embalse, hidrante, sensor, medidor), grosor por diámetro, flujo animado con flechas fijas si el equipo no sostiene 50 fps o con movimiento reducido, leyenda automática de 8 líneas como máximo, sectores con su nombre completo y zona de cierre con trama en `/watermain`.
- **Glifos del mapa servidos por la plataforma** (`/mapa/glifos/…`, fuentes Atkinson, OFL): el texto del mapa ya no depende de las fuentes de CARTO. El mapa base sigue viniendo de CARTO (`basemaps.cartocdn.com`) y la atribución "© OpenStreetMap © CARTO" está en toda pantalla con mapa.
- `GET /api/v1/redes/{id}/sectores` (todos los roles de lectura; 404 para redes de otra organización) entrega los polígonos de sector como GeoJSON.
- Nada cambia en el compose, Caddy, Martin ni las variables de entorno.

**Desde F24b (rama `fase/F24b-modulos-animaciones`) — módulos con datos, lanzador de módulos y pruebas de accesibilidad y regresión visual:**
- Revisión de Alembic **`0018_teselas_todas_tuberias`** (reversible): `mvt_red_tuberias` acepta `todas=1` en la consulta de la tesela para entregar todas las tuberías por debajo de la z13 (lo usa `/watermain`, que ya no descarga el GeoJSON de toda la red). **El `init` la aplica solo.** Caddy no cambia: su `forward_auth` sigue mirando solo `red`/`org`.
- `GET /api/v1/escenarios/cierre/tuberias` entrega la lista **sin geometría** por defecto; `geometria=true&ids=…` trae solo las tuberías pedidas (la elegida y las cerradas).
- **Barra superior:** los módulos se abren con la pastilla del módulo activo o `Ctrl+K` (lanzador agrupado por tarea). El centro de operaciones (`/overview`) se abre con el logo. Nueva pantalla **`/telemetria`**: sin lecturas dice "Sin datos de sensores" y no dibuja series.
- Las tareas de cierre y calibración publican su etapa y porcentaje (sin cambios de configuración).
- **Telemetría de prueba (solo bases de demostración o de prueba):** `python -m scripts.sembrar_telemetria_prueba --red <id>` siembra 24 h de promedios ficticios marcados con `muestras = -1`; `--limpiar` los borra. Se niega a correr con `APP_ENV=production`. **Nunca en el servidor del piloto.**
- **E2E:** la suite (41 pruebas, incluidas axe WCAG 2.2 AA en todas las pantallas y la regresión visual) corre con `frontend/aquality-web/e2e/contenedor.sh`, en el contenedor oficial de Playwright 1.60, y se puede repetir sobre la misma base. Necesita también `E2E_ADMIN_USER`/`E2E_ADMIN_PASSWORD`; las pruebas de firma y aval crean **ingenieros ficticios** nuevos en cada corrida (por eso, contra el servidor del piloto, ver D10).


**Desde F24c (rama `fase/F24c-correcciones-m2`) — correcciones de la verificación en el PC previa a M2:**
- Revisiones de Alembic **`0019_impacto_incremental_empalme`** (reglas técnicas del impacto sobre usuarios existentes, `EMPALME_DELTA_MAX` inactiva y columnas de la excepción justificada) y **`0020_presion_baja_alarma`** ("Presión baja" de la simulación pasa a ■ alarma); las dos reversibles. `0016` ya no falla con nombres de red de 99 caracteres. **El `init` las aplica solo.**
- Nuevo `POST /api/v1/auditoria/proyectos/{pid}/auditorias/{run_id}/excepcion`: el ingeniero firmante registra una excepción justificada (bitácora y dictamen nuevo; el veredicto técnico no cambia). Los requisitos normativos de las reglas solo los cambia el `admin`, con fuente y justificación.
- **Imagen:** la caché de fuentes de Matplotlib se construye en la imagen (`MPLCONFIGDIR=/app/.config/matplotlib`). **Compose:** `start_period` de 180 s en la api y de 120 s en los workers, para que el primer `up -d` tras actualizar no falle.
- **Workers:** se precalientan al arrancar (Matplotlib, pandas, WNTR y una simulación mínima); `CELERY_PRECALENTAR=0` lo apaga. El resultado del cierre trae su desglose en `simulacion.segundos_tarea`.
- **Telecontrol:** una orden que quede en "SIMULANDO" vence sola pasados 6 min, en la limpieza periódica siguiente, y se puede cancelar desde la lista.
- **CI:** una ejecución por rama (`concurrency`, cancela la anterior) y escáner de secretos **gitleaks 8.30.1** verificado por SHA-256 en el CI y en pre-commit, con `.gitleaks.toml` y `.gitleaksignore`. **Antes del piloto, revocar el token de GitHub que aparece en el historial** (ver la entrada de F24c del plan).
- **Mapa:** el flujo animado redibuja como mucho 10 veces por segundo; `localStorage["aq-flujo-medir"]="1"` mide los fps sin apagar la animación (`docs/verificaciones/f24c-fps-mapa.md`).

**Desde F24d (rama `fase/F24d-pulido-m2`) — pulido previo a M2 (defectos de la reverificación M2b):**
- **Sin migraciones nuevas.** El `init` no cambia.
- **Compose:** volumen nuevo **`cache_cierre`** montado en `worker-sim-interactivo` (`AQ_CACHE_CIERRE=/app/cache/cierre`, creado en la imagen para `appuser`): la simulación base de "Analizar un cierre" sobrevive a recrear el contenedor, así el primer cierre tras una actualización la reutiliza si el modelo y WNTR no cambiaron. Se poda a las 24 más recientes (`AQ_CACHE_CIERRE_MAX`). No se respalda: es una caché. `worker-sim` (cola `simulacion_batch`) lleva `cpu_shares: 256`: con la CPU escasa, la api y la simulación interactiva van primero.
- **Confianza:** el Monte Carlo usa el toolkit de EPANET (unas 2,3 veces más rápido, misma banda), no se repite si la huella del modelo y los supuestos no cambió, cierra con las muestras hechas al pasar `CONFIANZA_PRESUPUESTO_S` (200 s por defecto, mínimo 10 muestras, declarado en los supuestos) y deja el tiempo de cada etapa en el log (`[CONFIANZA] … etapas (s)`).
- **Visitas:** el PDF del plan agrupa las alertas por tipo con su conteo y parte entre páginas una fila que no cabe (antes, 500 con `LayoutError`).
- **Auditoría:** la tabla de impacto lista primero, completos y por límite, los usuarios que cruzan 15/12/10 mca; el resto, por caída y paginado. El "Aumento" de cada banda es el área nueva bajo el límite; la resta neta va aparte. Los dictámenes ya firmados no cambian.

**Desde E0b (rama `HorizonF9`) — teselas por la API, contraseña de Valkey y límite de tiempo ([ADR 0019](../adr/0019-teselas-por-la-api.md)):**
- **Sin Martin:** `/tiles/…` lo responde la API con la sesión y la RLS del usuario. Desaparecen su servicio, su puerto (3100) y `/api/v1/auth/tiles`.
- **`.env`:** `REDIS_PASSWORD` es obligatoria; sin ella `docker compose` no arranca nada. Opcionales: `DB_STATEMENT_TIMEOUT_MS` (30 s) y `EDGE_NETWORK_PREFIX`.
- **IP del cliente:** la API solo cree la que informa Caddy.
- Pasos para una instalación existente: [guía de actualización](../operacion/GUIA_ACTUALIZACION.md), sección 8.

Se ejecuta en el servidor del piloto, en este orden, y se registra la fecha y el resultado de cada ítem. Los detalles de V1–V3 están en la sección 1.0.

- [ ] **D1. Código y configuración:** desplegar la rama de la última fase hecha (ver `docs/proximos-pasos/PLAN_MAESTRO.md`). Copiar `.env.example` a `.env` y completar `POSTGRES_PASSWORD`, `SECRET_KEY`, `GRAFANA_ADMIN_PASSWORD`, `DOMAIN`, `PUBLIC_URL`, `ADMIN_INICIAL_USUARIO`, `ADMIN_INICIAL_PASSWORD` y, desde F11, `ALMACEN_S3_ACCESS_KEY` y `ALMACEN_S3_SECRET_KEY` (nunca en el repositorio). Si las imágenes están en un registro, fijar `IMAGE_REGISTRY` y `VERSION`; si no, `docker compose -f docker-compose.prod.yml build`.
- [ ] **D2. Arranque:** `docker compose -f docker-compose.prod.yml up -d`, una sola vez. Si algún puerto de diagnóstico ya está ocupado en el servidor (por ejemplo un Redis o un Grafana propio), cambiarlo antes con `PUERTO_*` en el `.env`.
  *Hecho cuando:* el `init` sale con código 0 sin reintentar a mano (`docker compose -f docker-compose.prod.yml ps -a init`), `docker compose -f docker-compose.prod.yml logs init` termina en "Inicialización terminada" y `SELECT codigo, estado_confirmacion, version FROM auditoria_reglas` (antes `audit_rules`) muestra las 11 reglas de auditoría en `confirmado` (los 7 parámetros de la 022 en versión 2) y, desde F5, las 2 operativas (`escenario = operacion`) en `pendiente_revision_ingeniero` hasta que el ingeniero las confirme en "Reglas normativas". Desde F9, los logs del `init` dicen "Esquema en 0001_esquema_base (base nueva)", "(base estampada)" si la base venía de antes de F9, o "(base versionada)"; `docker compose -f docker-compose.prod.yml run --rm init python -m scripts.migraciones estado` muestra la revisión.
- [ ] **D3. Redes y simulación:** el `init` importa y simula 24 h las redes activas sin nodos y recalcula la confianza. Una red ya importada no se toca. Para reimportar a propósito: V2.
- [ ] **D4. Workers y colas:** `docker compose -f docker-compose.prod.yml ps` muestra `healthy` en `api`, `worker-general` (reportes), `worker-sim`, `worker-sim-interactivo` (telecontrol) y `worker-auditoria`; `beat` en ejecución. A los 5 min, `docker compose -f docker-compose.prod.yml logs worker-general | grep limpiar_tareas_colgadas` muestra la limpieza ejecutada (F3).
- [ ] **D5. Almacén de objetos (desde F11; antes, volúmenes con escritura de `appuser`):** `docker compose -f docker-compose.prod.yml ps almacen` en `healthy` y en los logs del `init` "Almacén s3:http://almacen:8333/aquality: … 'conflictos': 0". Dictámenes, reportes, firmados y versiones del modelo se guardan ahí; en una instalación nueva el `init` sube los `.inp` de la imagen como versión 1 de cada red.
- [ ] **D6. URL pública para el QR:** `PUBLIC_URL` es la dirección que abrirá un celular en la sala (no `localhost`); el compose la pasa como `PUBLIC_API_URL`. *Hecho cuando:* el QR de un dictamen de prueba abre `/api/v1/auditoria/verificar/{huella}` desde un teléfono y, desde F12, el QR de la hoja de un plan de visita abre `/visita` con el plan desde un teléfono sin iniciar sesión.
- [ ] **D7. Mismo origen:** frontend y API van por el mismo dominio, así que no hay CORS que configurar (`CORS_ORIGINS` = `PUBLIC_URL`). La descarga de un dictamen muestra "PDF descargado (SHA-256 …)".
- [ ] **D8. Cuentas de la demo:** una cuenta `ingeniero` y una `admin` con contraseñas nuevas; ninguna credencial en el repositorio ni en las diapositivas. Desde F27, el perfil profesional del ingeniero cargado en `/firma` y validado por el `admin` (guion, paso 5b), y decidir si el aval de las reglas se hace antes o en vivo.
- [ ] **D9. Humo funcional:** `BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh` (health; `/tiles` y WebSocket sin sesión en 401; login; tesela con sesión y tabla no publicada en 404; auditoría **APROBADO** del ejemplo limpio con su tarea `COMPLETED` en 1 intento; un reporte descargable; desde F12, un plan de visita simulado, impreso, abierto por su enlace sin sesión y revocado al cerrarlo; logout que revoca el token). **No** usar `HUMO_BLOQUEO=1` en el servidor del piloto: bloquea 15 min la IP desde la que se corre. Además, a mano, el `.inp` de falla controlada sale **RECHAZADO** (D_MIN en T4 e incendio en J4).
- [ ] **D10. E2E contra el despliegue:** `E2E_USER=… E2E_PASSWORD=… npx playwright test --trace off` (desde F27 también `E2E_ING_USER`/`E2E_ING_PASSWORD` y `E2E_ADMIN_USER`/`E2E_ADMIN_PASSWORD`, cuentas de prueba distintas para el E2E de firma; **no** correrlo con el perfil real del ingeniero, porque lo reemplaza por datos ficticios) → 24/24 desde F27 (desde F24b: 41 pruebas con `e2e/contenedor.sh`; firma y aval crean cuentas de ingeniero ficticias en la base, así que en el servidor del piloto se corren solo `aquality.spec.ts`, `anadir-red.spec.ts` y `capas-mapa.spec.ts`, o en una copia restaurada; incluye "Analizar un cierre", desde F5 "Sin datos de sensores" en `/stumpy` si la red no tiene telemetría, desde F12 el plan de visita de punta a punta y, desde F9, el E2E 18 de capas del mapa: cada pantalla con mapa cargada tres veces, con el orden de capas y sin peticiones fallidas; en la sala con el mapa base real, sin `E2E_MAPA_BASE_LOCAL`).
- [ ] **D11. Mapa en la sala:** V3 (`/tiles`, con la sesión iniciada) y el mapa base sobre la red del recinto, incluidas las capas de confianza (■/▲) y de hallazgos de `/auditoria`. El mapa base (`basemaps.cartocdn.com`) requiere salida a Internet desde el navegador.
- [ ] **D12. Ensayo del guion** tres veces y cronometrado; uno de ellos con la API detenida (paso 8).
- [ ] **D13. Respaldo y restauración (F7):** generar la clave age fuera del servidor y poner solo la pública en `RESPALDO_AGE_DESTINATARIOS`; configurar `RESPALDO_DESTINO` y el cron de `scripts/respaldo.sh` (con `RESPALDO_AVISO_URL` hacia un monitor *push* de Uptime Kuma).
  *Hecho cuando:* una restauración **en sitio** siguiendo la guía 5.1 termina en "Restauración … verificada" y el humo pasa (desde F4), y `scripts/prueba_restauracion.sh` sobre el último respaldo, con `HUMO_USUARIO`/`HUMO_PASSWORD`, termina en "Simulacro de restauración OK": mismo SHA-256 de cada dictamen y reporte, verificación pública por Caddy y humo verde sobre lo restaurado. Necesita unos 6 GB de memoria libre; si el servidor no los tiene, hacerlo en otra máquina con las mismas imágenes.

## 1. Verificaciones pendientes en entorno Docker (post-Semana 1)

### 1.0 Protocolo de verificación en Docker real (obligatorio antes del piloto)

Todo lo entregado en las semanas 1 y 2 se probó **en local**. Estas tres verificaciones confirman que funciona igual en los contenedores. Hay que repetirlas tras cada semana y registrar aquí la fecha, el commit y el resultado.

- [ ] **V1. Reconstruir contenedores y validar dependencias científicas con `numpy >= 2.2.6`.**
  ```bash
  docker compose build && docker compose up -d
  docker compose exec app       python -c "import numpy, wntr; print(numpy.__version__, wntr.__version__)"
  docker compose exec aq_celery_ml python -c "import numpy, torch, neuralforecast, wntr; print(numpy.__version__, torch.__version__, neuralforecast.__version__, wntr.__version__)"
  docker compose exec aq_celery_ml celery -A src.core.celery_app inspect ping
  ```
  *Hecho cuando:* los tres imports funcionan sin `ImportError` ni avisos de ABI de numpy, numpy es ≥ 2.2.6, wntr es 1.5.0 y el worker de IA responde. Si torch o neuralforecast fallan, se aplica la separación de la imagen de IA (sección 3).
- [ ] **V2. Aplicar las migraciones 018, 019 y 020 (y las siguientes) y reimportar las redes.**
  ```bash
  docker compose exec app bash scripts/run-migrations.sh        # 018 → 019 → 020 → 021 …
  docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "\d calibraciones"
  # Reimportación (corrige bombas guardadas como 'pipe'); por cada red:
  docker compose exec app python -c "from src.epanet.importer import importar; print(importar('epanet/modelos/cerete/red_activa.inp','cerete'))"
  docker compose exec postgres psql -U $POSTGRES_USER -d $POSTGRES_DB -c "SELECT municipio_id, tipo, COUNT(*) FROM tuberias GROUP BY 1,2 ORDER BY 1,2"
  ```
  *Hecho cuando:* `calibraciones` tiene `archivo_inp_candidato`, existen `confianza_nodo` y `mediciones_campo`, y cada red con bombas muestra filas `tipo='pump'`.
- [ ] **V3. Verificar en navegador, contra el servidor Martin MVT real, la capa "Confianza del modelo (N0–N3)".**
  En `/mapa`, con Martin y el mapa base cargados, abrir Capas → "Confianza del modelo" y comprobar:
  - los círculos se dibujan sobre cada nodo de la red activa;
  - N0 aparece como contorno vacío y N3 con anillo;
  - los N3 con |Δ| > 2 mca llevan ▲ ámbar y los de |Δ| > 5 mca ■ rojo;
  - desmarcar un nivel en la leyenda lo oculta del mapa;
  - al hacer clic en un círculo se abre el panel del nodo con su nivel.

  *Hecho cuando:* hay capturas en escritorio y en móvil adjuntas a este documento o al PR. En el entorno de pruebas el mapa base externo no carga, así que solo se verificaron la leyenda, el filtro y los datos.

- [ ] **IA (N-HiTS) con `numpy >= 2.2.6`.**
  - *Por qué:* `wntr 1.5.0` exige numpy 2.2.6 o superior, lo que obligó a subir `pandas` a 2.2.3. En el entorno de pruebas no se pudo instalar `torch` ni `neuralforecast`, porque `download.pytorch.org` estaba bloqueado.
  - *Riesgo:* el worker `aq_celery_ml` podría no arrancar, o `NeuralForecast.load` podría fallar con objetos serializados bajo numpy 1.
  - *Hecho cuando:*
    1. `docker compose build` termina.
    2. `aq_celery_ml` responde a `celery inspect ping`.
    3. `entrenar_nhits` corre de punta a punta.
    4. `GET /api/v1/kpis/prediccion_demanda?nodos=…` responde con `modelo_entrenado=true`.

    Si torch o neuralforecast no soportan numpy 2, se separa la imagen de IA (sección 3) con su propio pin de numpy.
- [ ] **Migraciones en bases desplegadas, en este orden:**
  - `018_calibracion_estado_solo_facturacion.sql`
  - `019_calibracion_candidato_aprobacion.sql`
  - `020_confianza_y_mediciones_campo.sql`

  Son idempotentes y están en `docker-compose.yml` (solo aplican a volúmenes nuevos) y en `scripts/run-migrations.sh`. *Hecho cuando:* `\d calibraciones` muestra `archivo_inp_candidato`, y existen las tablas `confianza_nodo` y `mediciones_campo`.
- [ ] **Reimportar las redes existentes.**
  - *Por qué:* el importador anterior guardaba bombas y válvulas como `tipo='pipe'` y su UPSERT no actualizaba el tipo. La reimportación corrige el dato.
  - *Hecho cuando:* `SELECT tipo, COUNT(*) FROM tuberias GROUP BY 1` muestra `pump`, y Telecontrol lista las bombas reales.
- [ ] **Primer cálculo de confianza en cada red:** `POST /api/v1/red/confianza/recalcular?municipio_id=…`. Después de eso, el *beat* lo mantiene tras cada simulación.
- [ ] **Costo del Monte Carlo en el *beat* horario.**
  - La banda en v9 (1 592 nodos, 30 muestras) tarda unos 4 s en local.
  - *Hecho cuando:* en Docker, el tiempo de `recalcular_confianza_task` por red se mide en los logs y no retrasa la cola `simulacion_batch`. Si lo hace, se ajusta `MC_MUESTRAS` o se calcula la banda solo una vez al día.
- [ ] **E2E en CI.**
  - Requisitos: un job con Postgres, Redis, la API, un worker en las colas `simulacion_interactiva` y `auditoria` y Next en `:3002`.
  - Variables: `E2E_USER` y `E2E_PASSWORD` como secretos; `PW_CHROMIUM_PATH` solo si la versión de Chromium del runner no coincide con `@playwright/test`.
  - *Hecho cuando:* `npx playwright test --trace off` corre en cada PR.
- [ ] **Migraciones 021 y 022 y worker de auditoría.** Aplicar `021_auditoria_proyectos.sql` y `022_confirmar_reglas_auditoria.sql` y levantar `aq_celery_auditoria` (cola `auditoria`) con el volumen `epanet_auditoria`. *Hecho cuando:* `GET /api/v1/auditoria/reglas` lista las 11 reglas y una auditoría de prueba llega a `completado` con su PDF.
- [ ] **Verificación visual de las capas nuevas sobre el mapa base** (no fue posible en el entorno de pruebas, ver el ítem siguiente): forma ■/▲ de N3 con |Δ| alto en "Confianza del modelo" y semáforo de hallazgos en `/auditoria` (encuadre de la red auditada, vuelo al hallazgo al hacer clic).
- [ ] **El mapa no carga sin internet.**
  - El mapa base y los tiles de Martin dejan la vista en "Cargando la red…" si no hay salida a internet o si Martin no está levantado. Así ocurrió en el entorno de pruebas.
  - *Riesgo para el piloto:* municipios con conectividad pobre.
  - *Hecho cuando:* se verifica en Docker con Martin levantado y se decide si usar un mapa base de respaldo local.

## 2. Entregables del piloto MinVivienda (semanas 3 y 4)

### Semana 3: módulo de auditoría e interventoría de redes nuevas — **completada 23-nov-2026**

Rama `feat/semana3-auditoria-redes`. Nueva vista `/auditoria` (pestaña "Auditoría" y "Red → Auditar proyecto nuevo"); "Añadir Red" se mantiene para cargar la red **operativa**.

- [x] **Proyectos aislados** (migración `021`: `audit_projects`, `audit_rules`, `audit_runs`, `audit_findings`). Un proyecto nunca escribe en `municipios`, `nodos`, `tuberias` ni en `epanet/modelos/`; vive en `AUDIT_DIR/{id}/`. Una ampliación referencia su red con `target_municipio_id` y se acopla a una **copia en memoria** del modelo existente solo para simular (IDs `PN*/PL*/PP*`, tubos de empalme `PE*`, registrados como supuestos en el dictamen). Test: hash de `red_activa.inp` intacto.
- [x] **Validación en memoria antes de persistir:** `POST /auditoria/diagnostico` (sin guardar) y `POST /auditoria/proyectos` (rechaza con 422 y el diagnóstico si hay bloqueantes).
- [x] **CRS:** detección por plausibilidad geográfica (Colombia) de EPSG:4326 / 9377 / 3116 / 3115 y reproyección a 4326 con `pyproj`. Si dos sistemas caben (3115/3116), se exige elegir (422 con candidatos). Los **vértices** de `[VERTICES]` se conservan en el GeoJSON.
- [x] **Saneamiento topológico** (`networkx`): nudos huérfanos, componentes sin fuente, longitud ≤ 0, diámetro/rugosidad ≤ 0 (también cuando WNTR no puede leer el archivo), longitud declarada incoherente con la geometría, cotas en cero, nudos coincidentes.
- [x] **Empalmes** con la red existente por `ST_DWithin` (radio configurable, 5 m por defecto), confirmados uno a uno por el usuario antes de auditar.
- [x] **Motor paramétrico** en `audit_rules` (artículo, versión, `estado_confirmacion`). Confirmados: Art. 61 (10 / 15 mca según población de diseño), Art. 62 (50 mca estática) y continuidad de tanques. **Sin valor y pendientes de ingeniero:** velocidades mín./máx., diámetro mínimo (Art. 63), caudal y presión residual de incendio, edad del agua, ΔP máximo en empalme. Una regla pendiente solo genera advertencias, nunca un rechazo; una regla sin valor queda como "no evaluada" en el dictamen. Edición: `PUT /auditoria/reglas/{codigo}` (admin, ingeniero), con versión.
- [x] **Cinco escenarios WNTR** en la cola Celery aislada `auditoria`: estático, QMH, EPS 72 h (tanques y edad), incendio (se omite si sus parámetros no están definidos) y empalme (ΔP en usuarios existentes y presión mínima del Art. 61).
- [x] **Dictamen PDF** (ReportLab): datos del proyecto, tabla de reglas marcando las pendientes, resumen por escenario, hallazgos críticos, veredicto (APROBADO / APROBADO CON OBSERVACIONES / RECHAZADO), huella SHA-256 del contenido y **QR** a la verificación pública `GET /auditoria/verificar/{huella}`. El SHA-256 del archivo PDF va en la cabecera `X-Content-SHA256` y en `audit_runs.pdf_sha256`.
- [x] **Frontend:** flujo guiado (tipo, red existente, .inp, CRS, diagnóstico, datos del proyecto), confirmación de empalmes, ejecución con sondeo, mapa de hallazgos con doble codificación (■ incumple, ▲ advertencia), filtro por severidad y escenario, detalle con artículo al hacer clic, descarga del dictamen y panel de parametrización normativa.
- [x] **Doble codificación en la capa de confianza:** N3 con |Δ| alto se dibuja como ■ (alarma) o ▲ (advertencia), no solo por color.

**Hallazgos de la Semana 3:**
- El modelo v9 da 0 bloqueantes pero **1 539 tramos con longitud declarada incoherente con su geometría** (`LONGITUD_INCONSISTENTE`). Es un dato del modelo, no del código: revisar con el modelador antes de usar v9 como red existente en una ampliación.
- El test E2E 5 (campo) suponía que una lectura fija de 15,5 mca siempre validaba el nodo (N3). Con datos reales el Δ puede salir de tolerancia y el nodo sigue en N1. El test ahora verifica que la transición se informe, no un nivel fijo.
- `tests/test_calibracion.py` no aceptaba los estados `pendiente_aprobacion` y `aprobado` de la Semana 2. Corregido.

**Quedó fuera de la Semana 3 (pasa a la Semana 4 o posterior):**
- [ ] Entrada en GeoJSON y Shapefile (hoy solo `.inp`).
- [ ] Cruces de tuberías sin nodo, catálogo de diámetros y rugosidades, contraste de cotas con un DEM.
- [ ] Modo PDD en redes con presiones bajas (hoy DD con EPANET 2.2, declarado en el dictamen).
- [ ] Diferencia de hallazgos entre versiones del proyecto entregadas por el contratista.
- [ ] Firma digital PAdES (requiere certificado de una entidad certificadora).
- [ ] Mapas dentro del PDF.
- [ ] Reemplazar los umbrales fijos 10 / 70 mca de `simulator.check_alertas` (red operativa) por las reglas de `audit_rules`.

### Semana 4: alistamiento operativo y guion de demostración — **completada 23-nov-2026**

Rama `feat/semana4-alistamiento-piloto`.

- [x] **Reglas normativas confirmadas** (migración `022_confirmar_reglas_auditoria.sql`): V_MIN 0,50 m/s · V_MAX 3,00 m/s · D_MIN 75 mm (Art. 63) · caudal de incendio 5,0 L/s · presión residual de incendio 10,0 mca · edad máxima del agua 72 h · ΔP máximo por empalme 2,0 mca.
  - Valores **aprobados por el equipo de ingeniería del proyecto** para el piloto. La procedencia queda en `audit_rules.nota` y la versión sube a 2.
  - La migración solo toca reglas que sigan pendientes, así que no pisa una edición hecha desde el panel.
  - Con todas las reglas confirmadas, un diseño correcto alcanza **APROBADO** y el escenario de incendio se ejecuta (test y E2E).
- [x] **Ejemplos para la reunión** en `epanet/ejemplos/` (generados por `tests/fixtures/ejemplos_demo.py`; un test verifica que coinciden):
  - `proyecto_nuevo_epsg9377.inp` sale **APROBADO**: 4 escenarios ejecutados (empalme no aplica), residual de incendio mín. ≈ 18,6 mca y estática máx. 46 mca;
  - `proyecto_rechazado_epsg9377.inp` sale **RECHAZADO** por D_MIN en T4 (50 mm) y presión residual negativa en J4 durante el incendio.
- [x] **Vista `/reportes`** (protegida por el `AuthGuard` del grupo de plataforma): selección de red, generación asíncrona en Celery, historial con estado, SHA-256 e indicadores, y descarga del PDF. Solo usa los tres endpoints existentes. Ajustes en el backend:
  - **Cero datos inventados:** sin balance hídrico el reporte decía "IANC 0,0 %". Ahora dice "Sin datos registrados en el periodo", y el historial expone los indicadores reales (`indicadores_snapshot`) con su número de registros.
  - **Integridad:** un archivo por reporte, con marca de tiempo. Antes, dos reportes del mismo día sobrescribían el PDF de uno ya bloqueado. La descarga recalcula el SHA-256 y responde 409 si no coincide.
  - **Ruta:** directorio configurable con `REPORTES_DIR` (por defecto `/app/reportes`). La validación de ruta se hace con `Path.is_relative_to`.
  - **Roles:** `ingeniero` puede consultar y generar reportes (antes solo admin y gerencia; el ingeniero conduce la demo). `operador` recibe 403.
  - **Encabezado del PDF:** "Red hidráulica", periodo de 7 días calendario, cobertura y fuentes, y firmas.
- [x] **Fachada "Red / Proyecto":**
  - el selector de la barra se titula "Red / Proyecto", tiene `aria-label` "Seleccionar red hidráulica" e indica cuando no hay redes cargadas;
  - el título del balance muestra el nombre de la red;
  - los mensajes de error de la API visibles en la UI dicen "Red hidráulica no encontrada";
  - los PDF usan "Red hidráulica" y "Red existente".
  - Las columnas `municipio_id` y el parámetro `municipio` de la API **no cambian** (sección 3).
  - El selector ya cargaba las redes desde `GET /municipios/`: `REDES_FALLBACK` se había eliminado en la Semana 1. Se quitó un comentario obsoleto.
- [x] **Corrección de la Semana 3:** CORS no exponía `X-Content-SHA256`, así que el navegador nunca veía la huella del PDF descargado. Ahora se exponen `X-Content-SHA256`, `X-Huella-SHA256` y `Content-Disposition`, y el E2E lo verifica.
- [x] **Guion de 8 pasos** en `docs/piloto/GUION_DEMO_MINVIVIENDA.md`, con preparación, tiempos, resultados esperados y plan de contingencia.
- [x] **Pruebas:**
  - `tests/test_reportes.py`: sin datos da null y no 0, indicadores reales, integridad (409), ruta (403), inmutabilidad y roles;
  - `tests/test_auditoria.py`: reglas de la 022, semilla de la 021 sin valores, ejemplo APROBADO y ejemplo RECHAZADO;
  - E2E 7 (APROBADO con incendio), E2E 8 (`/reportes`) y E2E 9 (sin enlaces rotos en la barra ni en las acciones de turno).

**Hallazgos de la Semana 4:**
- La calibración con facturación (paso 4 del guion) **no tenía pantalla** y se demostraba desde `/docs`. Desde F6 se hace en `/calibracion`.
- El entorno de pruebas restauró una base anterior a las migraciones 018–021. Se aplicaron 018 → 022 en orden sin errores, lo que también prueba su idempotencia y su orden.

**Pendiente para después de la reunión** (movido desde la lista anterior de la Semana 4):
- [ ] **Umbrales normativos en la red operativa:** `simulator.check_alertas` debe leer Art. 61/62 de `audit_rules` según la población de la red, en lugar de 10 / 70 mca fijos.
- [ ] **Auditoría con un proyecto real** de un contratista (o una ampliación de Cereté), revisada en paralelo por el ingeniero.
- [ ] **Campaña de medición en Cereté:** 15–30 lecturas, calibración con facturación real y aprobación manual. *Hecho cuando:* hay nodos en N3 y se reporta el MAE antes y después.
- [ ] **Pantalla de calibración** (carga del CSV, candidato, aprobación con confirmación explícita).
- [ ] **Módulos que todavía muestran IA sin modelo** (STUMPY, N-HiTS): revisar sus mensajes antes de mostrarlos.
- [ ] **Entradas GeoJSON / Shapefile y PDD en auditoría** (ver "Quedó fuera de la Semana 3").
- [ ] **Ensayo del guion** (sección 0, D12).

## 3. Refactorizaciones estructurales post-piloto (congeladas a propósito durante el piloto)

> Se congelan porque tocan esquema, consultas y stores en todo el sistema. Hacerlas durante el piloto pondría en riesgo la demostración sin aportar nada visible al Ministerio.

- [ ] **Unificación de dominio (`municipio_id` → `network_id`):** migrar el esquema SQL, las consultas, los endpoints y los stores del frontend para que la entidad central sea `network`. Así un mismo municipio puede tener varias redes o proyectos nuevos.
  - Incluye las tablas de la Semana 2 (`confianza_nodo`, `mediciones_campo`) y los de proyectos de la Semana 3.
  - El *código* de la red debe seguir resolviendo la carpeta del modelo (lección de R5).
- [x] **Modernización de la capa de datos (psycopg 3 + Alembic):** hecha (Alembic en F9; psycopg 3, `COPY` binario y sesiones únicas en F10b).
  - eliminar los helpers residuales de `psycopg2` directo (`simulator.py`, `importer.py`, `db/database.py`, `core/database.py`);
  - unificar el acceso a PostgreSQL en el *engine* de SQLAlchemy 2.0 con **psycopg 3**, y usar `COPY` para escrituras masivas;
  - adoptar **Alembic** para versionar todas las migraciones DDL, incluidas las tablas de IA `predicciones_demanda` y `detecciones_anomalias`. Hoy el orden de las migraciones se mantiene a mano en `docker-compose.yml` y en `run-migrations.sh`.
- [ ] **Aislamiento de los contenedores de IA y escalabilidad:**
  - separar PyTorch (~2 GB) y `neuralforecast` en una imagen exclusiva del worker de IA (`requirements-ml.txt`), de modo que las imágenes de la API y de WNTR queden livianas;
  - evaluar **TimescaleDB** o particionado mensual para `resultados_simulacion`, `telemetria_promedios` y `mediciones_campo`, con retención y compresión.
- [ ] **Confianza ligada a la versión del modelo:**
  - hoy N2 se otorga por una calibración aprobada, sin comprobar que el modelo activo siga siendo el que se aprobó; una recarga de la red debería invalidarla;
  - crear `modelos_version` (con `sha256`, padre, aprobador y métricas) y enlazar a ella calibraciones, confianza y mediciones.
- [ ] **Campo sin conexión y trazabilidad del instrumento:**
  - PWA con cola offline (IndexedDB) para lecturas sin cobertura;
  - registro de instrumentos con certificado de calibración y fecha de vencimiento, que bloquee los vencidos;
  - foto de la lectura como evidencia de interventoría.
- [ ] **Banda de incertidumbre más informada:** reducir σ según la distancia hidráulica a los nodos medidos (hoy la banda solo depende del nivel del nodo) y calibrar C por grupos (material, diámetro, década) por mínimos cuadrados con validación cruzada, como se describe en la Misión 2 de la auditoría.
