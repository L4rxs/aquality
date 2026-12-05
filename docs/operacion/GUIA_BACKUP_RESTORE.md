# Guía de respaldo y restauración — Aquality

**Versión:** F26 (plan maestro post-piloto)
**Última actualización:** 2026-12-04
**Audiencia:** administradores del servidor
**Scripts:** `scripts/respaldo.sh`, `scripts/restore.sh`, `scripts/prueba_restauracion.sh`

> **Regla de oro:** un respaldo que no se ha restaurado no es un respaldo. El simulacro de la sección 6 se corre cada mes y en CI en cada cambio.

Esta guía reemplaza la versión 9.6.0, que describía `backup-to-s3.sh`: ese script solo hacía `pg_dump` con un usuario de base de datos escrito a mano y no respaldaba ni los modelos ni los dictámenes. Se retiró en F7.

---

## 1. Qué se respalda y qué no

Un respaldo es **un solo archivo** `aquality_AAAAMMDDTHHMMSSZ.tar.age` (cifrado con [age](https://age-encryption.org)), con un `.sha256` al lado. Dentro:

| Archivo | Contenido |
|---|---|
| `db.dump` | `pg_dump -Fc` de la base completa: redes, nodos, simulaciones, calibraciones, auditorías, reportes, usuarios, `bitacora_accesos`, `tareas_async` y `alembic_version` (desde F9; antes, `migraciones_sql`) |
| `archivos.tar.gz` | Volúmenes `epanet_modelos` (`red_activa.inp` aprobados), `epanet_calibrados` (candidatos y copias de aprobación), `epanet_auditoria` (`.inp` auditados, dictámenes PDF y, desde F27, `perfiles/` con el certificado de vigencia y la firma escaneada de cada ingeniero, y `firmados/` con los PDF firmados) y `reportes_pdf` |
| `manifiesto.json` | Lo que la restauración debe reproducir: cada dictamen con su huella y el SHA-256 del PDF, cada reporte con su SHA-256, el SHA-256 de cada archivo, la revisión de Alembic (`alembic_version`, desde F9) y, en bases de antes de F9, los archivos SQL legados aplicados (`migraciones`), conteos por tabla y las tareas abiertas en ese momento |
| `SHA256SUMS` | De los tres anteriores |

**No se respalda (decisión explícita):**

| Qué | Por qué |
|---|---|
| **Redis** | Ver la sección 2. |
| `calibration_tmp` | Archivos de trabajo de una calibración en curso; se regeneran. |
| `ia_modelos` | Modelos de IA entrenados desde la base (perfil `ml`); se reentrenan. |
| `celery_beat_data` | Estado del planificador; el *beat* lo recrea. |
| `caddy_data`, `caddy_config` | Certificados; Caddy los vuelve a pedir a Let's Encrypt. |
| `grafana_data`, `uptime_kuma_data` | Los tableros de Grafana se aprovisionan desde `grafana/provisioning`. Los monitores de Uptime Kuma se configuran a mano: anótelos o exporte su respaldo desde la interfaz de Uptime Kuma. |
| `.env` | Tiene los secretos. Guárdelo en el gestor de contraseñas de la organización, **no** junto a los respaldos. |

### Consistencia

El orden es manifiesto → `pg_dump` → archivos. `pg_dump` toma una foto consistente de la base. Los dictámenes, reportes y `.inp` se escriben en el disco **antes** que su fila en la base, así que todo lo que la base del respaldo menciona ya existe cuando se copian los archivos. Un archivo creado entre el `pg_dump` y la copia queda en el respaldo sin fila en la base, y no hace daño.

Caso límite: si se aprueba una calibración justo entre el `pg_dump` y la copia de archivos, el respaldo lleva el `red_activa.inp` nuevo con la base anterior a la aprobación. Por eso conviene programar el respaldo fuera del horario de trabajo (sección 4).

---

## 2. Redis: qué pasa con las sesiones, los bloqueos y las tareas en cola

Redis **no se respalda**, y la restauración lo **vacía** (`FLUSHALL`). Desde F26 el servicio `redis` corre Valkey 9 (mismo protocolo; en la nube, ElastiCache Valkey o Azure Managed Redis): todo lo de esta sección vale igual. Lo que hay en Redis:

| Clave | Qué es | Al restaurar |
|---|---|---|
| `aq:sesion:*` | Sesiones de usuario (F2) | Se pierden: **todos vuelven a iniciar sesión**. Es lo correcto: restaurarlas reviviría sesiones que se cerraron o revocaron después del respaldo. |
| `aq:login:fallos:*` | Contadores y bloqueos de login (F2) | Se pierden. Son de 15 min y no tienen valor histórico. |
| `aq:celery:ejecuciones:*`, resultados de Celery | Contadores de reentrega y resultados (F3, 3 días) | Se pierden. El resultado que importa ya está en la base (`tareas_async`, `audit_runs`, `reportes_generados`…). |
| Colas de Celery (`auditoria`, `simulacion_*`, `general`…) | **Tareas encoladas o en curso**: no son efímeras | Ver abajo. |

**Las tareas en cola no se pierden en silencio.** Desde F3, toda tarea que pide un usuario (auditoría, calibración, escenario, reporte, carga de red) se registra en `tareas_async` **antes** de enviarse a Redis, y ese registro sí está en el respaldo. Al restaurar, `post-restauracion` marca como `FAILED` cada tarea que el respaldo dejó en `PENDIENTE`/`IN_PROGRESS`, con el motivo:

> Restauración del respaldo aquality_…: la tarea estaba en cola o en curso cuando se tomó el respaldo y la cola de Redis no se respalda. Se marcó como error; vuelva a lanzarla.

En cascada pasan a `error` el run de auditoría, la calibración y el escenario ligados. La pantalla muestra el error y el usuario vuelve a lanzarla. La restauración queda en `bitacora_accesos` (acción `restauracion_respaldo`) con cuántas tareas se cerraron.

¿Por qué no respaldar el archivo AOF de Redis y reencolar? Porque:
1. el AOF y el `pg_dump` no se toman en el mismo instante: reencolar podría repetir una tarea que ya terminó o ejecutar una que la base no conoce;
2. `tareas_async` no guarda los argumentos de la tarea;
3. relanzar a ciegas una calibración o una auditoría de hace horas es peor que avisar.

Las tareas periódicas del *beat* (simulación horaria, telemetría, limpieza) no necesitan nada: el *beat* las vuelve a programar.

---

## 3. Claves de cifrado

El servidor solo tiene la clave **pública**. La privada vive fuera de línea (gestor de contraseñas, bóveda o una USB en una caja fuerte) y solo se usa para restaurar. Así, alguien que entre al servidor o al bucket no puede leer los respaldos.

```bash
# En un equipo de confianza, NO en el servidor:
age-keygen -o aquality-respaldos.key
# Public key: age1qx…   ← esta va en RESPALDO_AGE_DESTINATARIOS del .env
```

- Guarde `aquality-respaldos.key` en **dos** lugares separados. Sin ella, los respaldos no se pueden abrir.
- Puede poner varias claves públicas separadas por espacio (por ejemplo, la del operador y la del proveedor); cualquiera de las privadas abre el respaldo.
- Instalar age en el servidor: `sudo apt-get install -y age` (Ubuntu 22.04 o posterior).

---

## 4. Configurar el respaldo automático

En el `.env` del servidor (ver `.env.example`):

```bash
RESPALDO_DESTINO=s3://aquality-respaldos/cerete        # o local:/var/backups/aquality
RESPALDO_S3_ENDPOINT=                                  # solo MinIO u otro S3 compatible
AWS_ACCESS_KEY_ID=…                                    # permiso solo sobre ese bucket/prefijo
AWS_SECRET_ACCESS_KEY=…
AWS_DEFAULT_REGION=us-east-1
RESPALDO_AGE_DESTINATARIOS=age1qx…
RESPALDO_RETENCION_DIAS=30
RESPALDO_RETENCION_MINIMA=3
RESPALDO_AVISO_URL=http://127.0.0.1:3001/api/push/XXXX?status=up   # opcional
```

- **Destino local** (`local:/ruta`): útil como segunda copia o en una instalación propia con un NAS montado. Un respaldo solo en el mismo disco no protege contra la pérdida del servidor.
- **S3 o MinIO** (`s3://bucket/prefijo`): usa el `aws` del host si existe; si no, la imagen `amazon/aws-cli:2.17.0` (`AWS_CLI_IMAGE` para cambiarla).
- **Retención:** borra los respaldos con más de `RESPALDO_RETENCION_DIAS` días según la fecha de su nombre, pero conserva siempre los `RESPALDO_RETENCION_MINIMA` más recientes, aunque sean viejos (por si los respaldos se detuvieron un tiempo).
- **Inmutabilidad (recomendado en S3/MinIO):** active *Object Lock* en el bucket, en modo *compliance*, con la misma retención. Si un objeto aún está bloqueado, el borrado falla y el script solo deja un aviso.
- **Aviso:** con `RESPALDO_AVISO_URL` (monitor *push* de Uptime Kuma de 25 h) se recibe una alerta si un día no llega el respaldo.

Programación con cron, como root o como un usuario del grupo `docker`, a las 2:17 a. m. hora local:

```cron
17 2 * * * cd /opt/aquality && COMPOSE_FILE=docker-compose.prod.yml scripts/respaldo.sh >> /var/log/aquality/respaldo.log 2>&1
```

Los scripts usan **siempre** `docker-compose.prod.yml` (el `COMPOSE_FILE=` de la línea lo deja explícito en el cron) con el proyecto `aquality`, y se niegan a correr con un compose sin los servicios `postgres`, `redis` y `api`, como el `docker-compose.yml` de desarrollo. Si el despliegue usa otros archivos u otro proyecto, defina `COMPOSE_FILE` (separados por `:`) y `COMPOSE_PROJECT_NAME`. La primera línea del log dice cuál se usó: `Compose: docker-compose.prod.yml · proyecto aquality`.

Respaldo manual, por ejemplo antes de una actualización:

```bash
cd /opt/aquality && scripts/respaldo.sh
# [02:17:05] Manifiesto de dictámenes, reportes y conteos
# [02:17:06] pg_dump de la base
# [02:17:07] Archivos: epanet/modelos epanet/calibrados epanet/auditoria reportes
# 12 dictámenes, 30 reportes, 61 archivos, 0 tareas abiertas
# [02:17:09] Respaldo terminado: s3://aquality-respaldos/cerete/aquality_20261124T071705Z.tar.age
```

El script corre con el compose arriba y sin detener el servicio.

---

## 5. Restaurar

`scripts/restore.sh` **reemplaza** la base y los cuatro volúmenes del proyecto de compose actual. Hace todo esto:

1. trae el respaldo (ruta local o `s3://…`), comprueba su `.sha256`, lo descifra y comprueba `SHA256SUMS`;
2. rechaza un respaldo con migraciones que el código instalado no conoce (respaldo más nuevo que el código: una revisión de Alembic que no está en `alembic/versions/` o un archivo legado que no está en `sql/legacy/`), salvo `--forzar`;
3. detiene todo menos `postgres` y `redis`;
4. borra y recrea la base, y corre `pg_restore` en **una sola transacción**: si algo falla, no queda una base a medias;
5. vacía Redis (sección 2);
6. vacía los cuatro volúmenes y extrae los archivos del respaldo;
7. cierra con error explícito las tareas que quedaron abiertas en el respaldo;
8. levanta el compose (el `init` lleva la base a la última revisión de Alembic; un respaldo de antes de F9 se estampa primero, ver 5.4) y **verifica**: el SHA-256 de cada dictamen, reporte y archivo contra el manifiesto, que los conteos no bajen y que la verificación pública (`/api/v1/auditoria/verificar/{huella}`) de cada dictamen responda `valido` con el mismo SHA-256 del PDF.

Si la verificación falla, el script termina con error y lista cada diferencia.

### 5.1 Volver atrás en el mismo servidor

Desde la raíz del despliegue, con el compose de producción arriba.

**Proyecto de compose (`COMPOSE_PROJECT_NAME`).** Los scripts tocan el proyecto `aquality` (el `name:` de `docker-compose.prod.yml`) salvo que `COMPOSE_PROJECT_NAME` diga otro. Si el despliegue se levantó con otro nombre (por ejemplo con `docker compose -p mi-alcaldia …`, o con `COMPOSE_PROJECT_NAME` en el `.env` o en el entorno), **hay que exportar el mismo nombre** antes de respaldar o restaurar; si no, los scripts trabajarían sobre otro proyecto (vacío) y no sobre el real. Para ver el nombre:

```bash
docker compose ls            # columna NAME: el proyecto que tiene los servicios de Aquality
```

Antes de pedir que se escriba RESTAURAR, `restore.sh` imprime el proyecto, los archivos de compose, la carpeta, los contenedores y los volúmenes que va a reemplazar. Si ese proyecto no tiene contenedores ni volúmenes pero hay otro proyecto con un servicio `api`, lo avisa y sugiere el `COMPOSE_PROJECT_NAME` correcto; con `--si` (sin pregunta) se detiene en ese caso, salvo `RESTAURAR_PROYECTO_VACIO=1` (restaurar a propósito en un proyecto nuevo). `respaldo.sh` imprime lo mismo antes de empezar.

```bash
cd /opt/aquality
export COMPOSE_FILE=docker-compose.prod.yml   # el de producción (es el valor por defecto)
export COMPOSE_PROJECT_NAME=aquality          # solo si el proyecto se llama distinto (docker compose ls)
# 1. Respaldo del estado actual: lo que pasó después del respaldo elegido se pierde
scripts/respaldo.sh
# 2. Clave privada solo durante la restauración (en tmpfs, y se borra después)
install -m 600 /dev/stdin /dev/shm/aquality.key < /media/usb/aquality-respaldos.key
# 3. Restaurar (pide escribir RESTAURAR; con --si no pregunta)
RESPALDO_AGE_IDENTIDAD=/dev/shm/aquality.key \
  scripts/restore.sh s3://aquality-respaldos/cerete/aquality_20261124T071705Z.tar.age
shred -u /dev/shm/aquality.key
# 4. Humo sobre lo restaurado (usuario que exista en el respaldo)
BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

**Números de auditoría y de reporte (comportamiento conocido).** La restauración devuelve las secuencias de la base al estado del respaldo: los dictámenes y reportes emitidos **después** del respaldo elegido se pierden, y sus números (`Dictamen auditoría N`, `dictamen_runN.pdf`, reporte N) se volverán a usar para documentos nuevos distintos. Antes de restaurar, anote los dictámenes y reportes emitidos desde la fecha del respaldo (`GET /api/v1/auditoria/proyectos`, historial de `/reportes`) y avise a quien los tenga: la huella SHA-256 del dictamen sigue distinguiéndolos. La corrección definitiva (identificador no secuencial y registro `restaurado_desde`) está planificada en F11.

Un respaldo en disco se restaura igual, con la ruta del archivo (`/var/backups/aquality/aquality_…tar.age`; el `.sha256` debe estar al lado).

`restore.sh` detiene los servicios **del compose de producción** (todos menos `postgres` y `redis`), restaura y, al final, vuelve a levantar ese mismo compose: nunca el de desarrollo. Todas las sesiones se cierran (sección 2).

### 5.2 Servidor nuevo (desastre)

1. Instalar Docker, Docker Compose ≥ 2.24 y `age`; clonar el repositorio en `/opt/aquality`, **en la misma versión o una más nueva** que la del respaldo (`manifiesto.json` → `respaldo.codigo`).
2. Recuperar el `.env` del gestor de contraseñas. `POSTGRES_PASSWORD` y `SECRET_KEY` pueden ser nuevos: el respaldo se restaura con `--no-owner`, las huellas de los dictámenes no dependen de `SECRET_KEY` y las sesiones se pierden de todas formas.
3. Construir o bajar las imágenes: `docker compose -f docker-compose.prod.yml build` (o `pull`).
4. **No** ejecutar `up -d` antes de restaurar (el `init` crearía una base vacía; no pasa nada si ya se hizo, porque la restauración la reemplaza).
5. Restaurar con `scripts/restore.sh` como en 5.1.
6. Correr el humo: `BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh`.
7. Si `PUBLIC_URL` cambió, los QR de los dictámenes viejos siguen apuntando a la URL anterior: redirija el dominio viejo o avise a quien tenga dictámenes impresos.

### 5.3 Solo restaurar, sin levantar

`scripts/restore.sh --sin-arrancar ORIGEN` se detiene en el paso 7. Para verificar después:

```bash
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml exec -T api \
  python -m scripts.respaldo verificar --url-api http://localhost:8000
```

### 5.4 Respaldos de antes de F9 (Alembic)

Desde F9 el esquema se migra con Alembic y la base tiene la tabla `alembic_version`. Un respaldo hecho **antes de F9** no la tiene (traía `migraciones_sql`), y se restaura igual en una instalación con F9, sin pasos extra:

1. `restore.sh` lo reconoce ("Respaldo anterior a F9 (sin Alembic)…") y comprueba que sus archivos SQL estén en `sql/legacy/`;
2. restaura la base tal como estaba;
3. al levantar el compose, el `init` ve una base con el esquema y sin `alembic_version`: aplica los archivos de la cadena legada que le falten según `migraciones_sql` (si el respaldo era de una versión anterior a la 027), la **estampa** en `0001_esquema_base` (no reejecuta nada) y aplica las revisiones siguientes (`upgrade head`). Los logs dicen "Base anterior a F9 estampada en 0001_esquema_base";
4. la verificación de hashes, conteos y verificación pública es la de siempre.

Comprobar la revisión después: `docker compose -f docker-compose.prod.yml run --rm init python -m scripts.migraciones estado`.

Con `--sin-arrancar` (5.3) el estampado ocurre al hacer `up -d`, o a mano con `scripts/run-migrations.sh`.

Si una base no tiene ni `alembic_version` ni el esquema completo anterior a F9 (por ejemplo, un volcado a medias), el `init` falla sin tocarla y el mensaje indica el comando manual. No estampe a mano una base incompleta: restaure otro respaldo.

### 5.5 Instalaciones y respaldos con los nombres antiguos (antes de F10a)

Desde F10a la marca única es Aquality y cambiaron los valores por defecto de la base: `POSTGRES_DB=aquality` (antes `bluemetrics`) y `POSTGRES_USER=aquality_app` (antes había que escribirlo siempre en el `.env`; en desarrollo valía `bmuser`). El proyecto de compose de producción sigue llamándose `aquality`, así que los volúmenes (`aquality_postgres_data`, `aquality_epanet_modelos`, …) no cambian: por decisión del usuario se quedan como `aquality_*` y no se migran a `aq_*` ([ADR 0008](../adr/0008-volumenes-produccion-aquality.md)). Los nombres antiguos se siguen aceptando por variable de entorno.

**Instalación de prueba creada antes de F10a.** Su base se llama `bluemetrics` y su `.env` no suele fijar `POSTGRES_DB`. Antes de levantar la versión nueva:

```bash
scripts/compat_nombres.sh            # informa: "Instalación anterior a F10a…"
scripts/compat_nombres.sh --aplicar  # agrega POSTGRES_DB=bluemetrics al .env
docker compose -f docker-compose.prod.yml up -d
```

El script solo levanta `postgres` para listar las bases; no toca datos. Si la base ya se llama `aquality` o el `.env` ya fija `POSTGRES_DB`, no hace nada. `POSTGRES_USER` no se toca: el `.env` de producción ya lo tenía. Grafana toma la base, el usuario y la contraseña del `.env` (antes tenía `bmuser` fijo y no conectaba con otro usuario).

**Respaldo hecho con los nombres antiguos.** Se restaura sin pasos extra en una instalación nueva: `restore.sh` restaura en la base y con el usuario del `.env` actual (`pg_restore --no-owner --no-privileges`), y los archivos van a los volúmenes del proyecto actual. El `GRANT` condicional a `bmuser` que trae la revisión base de Alembic no hace nada si ese rol no existe.

**Migrar del todo una instalación de prueba a los nombres nuevos** (opcional; no hay clientes con los nombres antiguos): respaldo (`scripts/respaldo.sh`), quitar `POSTGRES_DB=bluemetrics` del `.env`, `docker compose -f docker-compose.prod.yml down -v` (borra los volúmenes: solo después de comprobar el respaldo), `up -d` con volúmenes nuevos y `restore.sh` del respaldo (5.1).

### 5.6 Actualizar de PostgreSQL 15 a 18 (instalaciones anteriores a F26)

Desde F26 los compose usan `postgis/postgis:18-3.6` (PostgreSQL 18 + PostGIS 3.6, [ADR 0012](../adr/0012-versiones-de-la-plataforma.md)). Un directorio de datos de PostgreSQL 15 **no** se abre con 18, y la imagen 18 guarda los datos en otra ruta (`/var/lib/postgresql/18/docker`, con el volumen montado en `/var/lib/postgresql`). Por eso F26 usa un **volumen nuevo**, `postgres18_data` (`aquality_postgres18_data` en producción), y **no toca** el de 15 (`aquality_postgres_data`), que queda como vuelta atrás. Los datos pasan con un respaldo y una restauración:

```bash
cd /opt/aquality
# 1. Con la versión ANTERIOR todavía instalada y arriba: respaldo (y anotar su nombre)
scripts/respaldo.sh
# 2. Detener la versión anterior SIN borrar volúmenes (nunca `down -v`)
docker compose -f docker-compose.prod.yml down
# 3. Actualizar el código a F26 y construir o bajar las imágenes
git pull && docker compose -f docker-compose.prod.yml build   # o pull
# 4. Levantar: PostgreSQL 18 arranca con su volumen nuevo y vacío, y el init crea una base nueva
docker compose -f docker-compose.prod.yml up -d
# 5. Restaurar el respaldo del paso 1 (reemplaza esa base nueva; el init lleva Alembic a head)
install -m 600 /dev/stdin /dev/shm/aquality.key < /media/usb/aquality-respaldos.key
RESPALDO_AGE_IDENTIDAD=/dev/shm/aquality.key scripts/restore.sh /var/backups/aquality/aquality_….tar.age
shred -u /dev/shm/aquality.key
# 6. Humo sobre lo restaurado
BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

- `restore.sh` termina en "Restauración … verificada" (mismo SHA-256 de cada dictamen, reporte y archivo, y verificación pública) y los logs del `init` dicen "Esquema en 0004_… (base versionada)".
- **Vuelta atrás:** volver al código anterior (`git checkout` de la versión previa) y `up -d`: el compose anterior monta otra vez `aquality_postgres_data`, intacto. Lo hecho después del respaldo del paso 1 solo está en la base 18.
- **Borrar el volumen viejo** cuando la versión nueva lleve unos días en servicio y haya un respaldo nuevo probado: `docker volume rm aquality_postgres_data`.
- **Valkey usa un volumen propio, `valkey_data`** (`aquality_valkey_data`; corregido en F27, paso 0A). Lo que esta guía decía en F26 ("Valkey 9 lee el volumen `redis_data`") solo valía para Redis 7.2: la imagen `redis:7-alpine` de las instalaciones anteriores resolvía a **Redis 7.4**, que escribe el RDB en formato 12, y Valkey 9 no arranca sobre él (`Can't handle RDB format version 12 … AOF loading aborted`, reproducido en el PC del usuario y aquí). En Redis no hay datos que conservar (sección 2: sesiones, contadores, resultados y colas; las tareas pendientes las cierra `restore.sh` en el paso 5), así que el compose ya no monta `redis_data` y no hace falta ningún paso a mano. Efecto: todos vuelven a iniciar sesión, como en cualquier restauración. No hay que rotar `SECRET_KEY`: una sesión que no está en Valkey ya no es válida. El volumen viejo se borra cuando ya no haga falta volver atrás: `docker volume rm aquality_redis_data`.
- **Grafana 10 → 12 sobre el volumen anterior.** Grafana 12 se detenía con `data source with the same uid already exists`: el volumen de Grafana 10 guarda las fuentes de datos con sus nombres de antes de F10a (`PostgreSQL BlueMetrics`, `BlueMetrics PostgreSQL`, `BlueMetrics BI (Read-Only)`) y el aprovisionamiento nuevo trae otros nombres con el mismo `uid`. Desde F27 `grafana/provisioning/datasources/datasources.yaml` borra primero esas tres (`deleteDatasources`) y después crea las actuales: el aprovisionamiento es idempotente y no hay que borrar el volumen `grafana_data` (los tableros vienen del aprovisionamiento; los usuarios y preferencias que se hayan hecho en Grafana se conservan). Si se agregaron a mano otras fuentes con el mismo `uid`, bórrelas desde Grafana o con `docker volume rm aquality_grafana_data` (Grafana no se respalda: sección 1).
- Los respaldos hechos con PostgreSQL 15 se restauran en 18 sin pasos extra: `pg_dump` y `pg_restore` corren dentro del contenedor `postgres` (el `pg_restore` de 18 lee los volcados de 15). Un respaldo hecho con 18 **no** se restaura en una instalación anterior a F26.

En la nube (sección 1.2 del plan) la base es un servicio gestionado con PostgreSQL 18 + PostGIS 3.6 (Amazon RDS o Azure Flexible Server); la migración desde un servidor propio es la misma: respaldo → restauración contra la base gestionada.

### 5.7 Tablas particionadas por mes (desde F8)

Desde F8 (revisión de Alembic `0005_particionado_mensual`, [ADR 0013](../adr/0013-particionado-mensual-y-simulacion-incremental.md)) `resultados_simulacion`, `telemetria_raw` y `mediciones_campo` son tablas particionadas por mes (`<tabla>_pAAAAMM`, más `<tabla>_pdefecto`). El procedimiento de respaldo y restauración **no cambia**:

- `pg_dump -Fc` respalda la tabla madre y todas sus particiones, y `pg_restore` las recrea tal cual; los conteos del manifiesto (`mediciones_campo` entre ellos) se comparan igual.
- **Respaldo anterior a F8** (tablas sin particionar, revisión `0004_…` o anterior): se restaura con `restore.sh` en una instalación F8 y el `init` aplica la 0005 sobre la base restaurada, que convierte las tablas **con sus datos** (mismas filas, mismos `id`, misma secuencia) en la misma transacción; los logs del `init` dicen "Running upgrade 0004_reglas_hidrantes_y_avisos -> 0005_particionado_mensual" y "Esquema en 0005_particionado_mensual (base versionada)". En una base grande la conversión tarda lo que una copia de las tres tablas y necesita espacio libre para una segunda copia mientras dura: medido en F8 con PostgreSQL 18.6 y 10 millones de filas sintéticas de `resultados_simulacion` (3,1 GB de base, 7 meses de datos) tardó **34 s**, y al terminar la base ocupaba 1,9 GB (se elimina el índice único duplicado). La API no responde mientras dura (el `init` va antes que ella).
- **Actualizar una instalación existente a F8** es lo mismo que cualquier versión con revisión nueva: respaldo → código F8 → `up -d`; el `init` convierte las tablas. Si algo falla, la transacción se revierte y la base queda en 0004; para volver al código anterior después de convertir, se restaura el respaldo previo (las revisiones solo avanzan).
- Un respaldo hecho con F8 **no** se restaura en una instalación anterior a F8 (`restore.sh` lo rechaza: el respaldo trae una revisión de Alembic que ese código no conoce).
- **Retención:** si se configuran `RETENCION_*_MESES` (por defecto solo la telemetría cruda, 1 mes), la tarea diaria y el `init` borran particiones completas; lo borrado solo vuelve restaurando un respaldo anterior. Ojo: el `init` la aplica en el primer arranque después de convertir o restaurar, así que la telemetría cruda de hace más de un mes completo desaparece en ese momento (ya antes de F8 la tarea `limpiar_telemetria_raw` borraba la de más de 7 días: lo agregado queda en `telemetria_promedios`). Por defecto no se borra nada de `resultados_simulacion` ni de `mediciones_campo`, que siguen creciendo con el tamaño del respaldo.

### 5.8 Perfiles profesionales y documentos firmados (desde F27)

Desde F27 (revisiones `0008_cotejo_texto_literal` a `0011_aval_reglas`, [ADR 0014](../adr/0014-firma-electronica-y-preparacion-pades.md)) la base tiene `perfiles_profesionales`, `documentos_firmados` y `avales_reglas`, y el volumen `epanet_auditoria` guarda `perfiles/<usuario>/` (certificado de vigencia y firma escaneada) y `firmados/` (PDF firmados). El procedimiento **no cambia**: `pg_dump` lleva las tablas y `archivos.tar.gz` el volumen, con el SHA-256 de cada archivo en el manifiesto.

- **Datos personales (Ley 1581 de 2012):** el respaldo lleva nombre, matrícula, certificado y firma escaneada de los ingenieros. Por eso va cifrado con age y su clave privada no se guarda en el servidor (sección 3); quien custodia los respaldos custodia esos datos con la misma finalidad declarada en el perfil. Borrar un perfil no lo borra de los respaldos anteriores: se va con la retención.
- **Inmutabilidad:** `pg_restore` recrea los disparadores `documentos_firmados_inmutable` y `avales_reglas_inmutable` con el resto del esquema; un documento firmado restaurado sigue sin poder modificarse.
- **PDF firmado alterado o ausente:** si el SHA-256 de un PDF firmado no coincide, `GET /firmas/{id}/pdf` responde 409 y no lo sirve; la verificación pública por la huella de la firma sigue diciendo quién firmó, pero el PDF debe recuperarse de otro respaldo.
- **Actualizar una instalación anterior a F27** (F8 o posterior): respaldo → código F27 → `up -d`; el `init` aplica 0006 → 0011. Los dictámenes y reportes emitidos antes **no tienen documento firmable**: siguen verificándose por su huella (la verificación pública dice `estado_firma: sin_documento_firmable`) y para firmarlos se vuelve a ejecutar la auditoría, que emite un dictamen nuevo "pendiente de firma". Ninguna regla queda avalada: los dictámenes nuevos dicen "REGLAS SIN AVAL PROFESIONAL" hasta que un ingeniero validado avale la versión vigente.
- **Respaldo anterior a F27:** se restaura en una instalación F27 y el `init` lleva la base de 0005 a 0011, igual que arriba.

---

## 6. Simulacro mensual (y en CI)

`scripts/prueba_restauracion.sh` restaura un respaldo en un **proyecto de compose aparte, con volúmenes nuevos**, en la misma máquina y sin tocar el despliegue real:

- usa `docker-compose.prod.yml` + `scripts/compose.prueba-restauracion.yml` (sin puertos en `127.0.0.1`; Caddy en 8080/8443);
- se niega a correr si ese proyecto ya tiene volúmenes (no sería un entorno limpio);
- restaura con `restore.sh --si` (que ya verifica los SHA-256);
- comprueba **por Caddy**, como lo haría quien escanea el QR, que la verificación pública de cada dictamen responde `valido` con la misma huella y el mismo SHA-256 del PDF;
- con `HUMO_USUARIO`/`HUMO_PASSWORD` (de un usuario que exista en el respaldo), corre el humo completo contra lo restaurado;
- al final borra el entorno (`PRUEBA_CONSERVAR=1` para inspeccionarlo).

```bash
cd /opt/aquality
RESPALDO_AGE_IDENTIDAD=/dev/shm/aquality.key HUMO_USUARIO=… HUMO_PASSWORD=… \
  scripts/prueba_restauracion.sh s3://aquality-respaldos/cerete/aquality_20261124T071705Z.tar.age
```

Necesita memoria para dos despliegues a la vez (unos 6 GB libres). En CI (`.github/workflows/ci.yml`, job de producción) se hace en cada cambio: humo → respaldo cifrado → simulacro con humo.

Este es el criterio "Hecho cuando" de F7: una restauración en un entorno limpio reproduce un dictamen con la misma huella SHA-256 y su verificación pública responde.

---

## 7. Problemas frecuentes

| Mensaje | Causa y solución |
|---|---|
| `postgres no está corriendo en el proyecto de compose` | El respaldo se corre desde la raíz del despliegue y con el compose arriba. Si usa otro nombre de proyecto, exporte `COMPOSE_PROJECT_NAME`. |
| `COMPOSE_FILE=… no tiene el servicio 'api'` / `no such service: api` | Se apuntó al `docker-compose.yml` de desarrollo. Quite `COMPOSE_FILE` del entorno o póngalo en `docker-compose.prod.yml`. |
| `definir RESPALDO_AGE_DESTINATARIOS…` | Falta la clave pública en el `.env`. `RESPALDO_SIN_CIFRAR=1` existe solo para pruebas. |
| `el paquete no coincide con su .sha256` | El archivo se corrompió en el transporte o lo alteraron. Use otro respaldo y revise el bucket. |
| `no se pudo descifrar con RESPALDO_AGE_IDENTIDAD (¿clave equivocada?)` | La clave privada no corresponde a ninguna de las públicas con que se cifró. |
| `el respaldo tiene migraciones que este código no conoce` | Actualice el código a la versión del respaldo (`manifiesto.json` → `respaldo.codigo`). `alembic:<revisión>` es una revisión de Alembic más nueva que el código. |
| `La base tiene tablas de Aquality pero no el esquema completo anterior a F9…` (logs del `init`) | Base a medio crear y sin registro: no se estampa a ciegas. Restaure un respaldo completo (5.4). |
| `la verificación de la restauración falló` | Lea la lista: un archivo con otro SHA-256 o un dictamen que falta indica un respaldo dañado; use uno anterior. Las inconsistencias que ya existían en el servidor de origen (por ejemplo, un PDF borrado a mano) quedan en `problemas_origen` del manifiesto y no cuentan como fallo. |
| `no se pudo borrar … (¿bloqueo de objeto vigente?)` | Normal con Object Lock: el objeto aún no cumple su retención. |

---

## 8. Lo que no se probó todavía

Probado en F7 con Docker real: respaldo del compose de producción, restauración en un compose desechable con volúmenes nuevos y restauración en sitio, con verificación de hashes, verificación pública y humo, y la ruta S3 contra un emulador S3 local (`moto`) con la imagen `amazon/aws-cli`, retención incluida.

Probado en F4 (paso 0) con Docker real: restauración **en sitio** siguiendo la sección 5.1 al pie de la letra, sin `COMPOSE_FILE` y con el `docker-compose.yml` de desarrollo en la carpeta: usó `docker-compose.prod.yml` (proyecto `aquality`), no levantó ningún contenedor de desarrollo, verificó dictámenes, reportes, archivos y la verificación pública, un token emitido antes quedó en 401 y el humo pasó; el simulacro (sección 6) también, con el despliegue real arriba.

Probado en F9 con Docker real: un respaldo **hecho con el código de F12** (antes de F9) sobre una instalación de F12, restaurado en sitio en la instalación ya actualizada a F9: el `init` estampó la base restaurada en `0001_esquema_base`, la verificación pasó (1 dictamen, 1 reporte, 8 archivos, verificación pública) y el humo también. Un respaldo hecho con F9 lleva `alembic_version` y pasó el simulacro de la sección 6.

Probado en F26 con Docker real (imágenes construidas localmente): instalación de F25 (PostgreSQL 15 + PostGIS 3.3, Redis 7.2) con datos del humo (1 dictamen, 1 reporte, 1 plan de visita, 77 nodos, 1 848 resultados); respaldo; actualización a F26 siguiendo 5.6 (PostgreSQL 18.6 + PostGIS 3.6.4 en el volumen nuevo, Valkey 9.0.8 sobre el volumen de Redis 7.2); restauración en sitio "verificada" con los mismos conteos, Alembic de 0003 a 0004 y humo verde; el volumen de 15 quedó intacto. También el simulacro (sección 6) con ese respaldo anterior a F26 y con uno hecho en F26. Limitación: por el límite de descargas de Docker Hub en ese entorno, la instalación de F25 corrió con Caddy, Grafana, Uptime Kuma y Martin de F26 (la base, el broker y el código sí eran los de F25), así que no se probó la migración de los datos internos de Grafana 10 → 12 ni de Uptime Kuma 1 → 2 (no se respaldan: sección 1).

Probado en F8 con Docker real (imágenes construidas localmente): instalación de F26 con volúmenes nuevos y datos del humo más filas de prueba en las tres tablas (1 848 resultados, 500 lecturas crudas en oct–dic, 40 mediciones de campo en ago–dic); respaldo; actualización a F8 con `up -d`: el `init` aplicó 0004 → 0005, las tres tablas quedaron particionadas con los mismos conteos (la telemetría de octubre, 167 filas, se borró por la retención de 1 mes, como se espera) y el humo pasó. Después, restauración en sitio de ese respaldo **anterior a F8** sobre la instalación F8: "verificada" (1 dictamen, 1 reporte, 8 archivos, verificación pública), el `init` volvió a convertir con los mismos conteos y el humo (con bloqueo) pasó. La primera simulación horaria después de actualizar reescribe la ventana completa (las simulaciones anteriores no tienen huella del modelo); las siguientes son incrementales. El simulacro (sección 6) pasó con un respaldo hecho en F8 y con el respaldo anterior a F8.

Probado en F27 (paso 0A) con Docker real, a partir de la verificación del usuario en su PC: un volumen de `redis:7-alpine` (Redis 7.4.12, RDB v12) hace que Valkey 9.0.8 se detenga con `Can't handle RDB format version 12`; con el compose corregido (`-p prueba`, mismo nombre de proyecto, el volumen viejo presente) Valkey 9.0.8 arranca en `valkey_data`, conserva datos entre reinicios y el volumen viejo queda sin tocar. Grafana: un volumen creado por Grafana 10.2.0 con el aprovisionamiento anterior a F10a hace que Grafana 12.4.16 se detenga con `data source with the same uid already exists`; con `deleteDatasources` arranca sobre ese mismo volumen con las tres fuentes actuales (uid `PBFA97CFB590B2093`) y los 5 tableros, vuelve a arrancar sin error y también arranca con un volumen vacío. Probado con el `docker-compose.prod.yml` real (servicios `redis` y `grafana`).

Probado en F27 (cierre, bloque 5), sin las imágenes de producción (ver abajo): una **instalación de F8** creada con el código de F8 (`401fc24`, en un *worktree* aparte) y su `init` completo sobre PostgreSQL 18.6 + PostGIS 3.6 (contenedor `postgis/postgis:18-3.6`) en una base nueva: 4 redes importadas y simuladas (77 nodos, 1 848 resultados), 3 auditorías con su dictamen PDF y 1 reporte semanal, hechos con la API de F8. Respaldo anterior a F27 (`pg_dump -Fc` de PostgreSQL 18 y los archivos, con `SHA256SUMS`). Después:
- **actualización en sitio** con el `init` de F27 (`--solo-esquema`): 0005 → 0011 en una transacción, mismos conteos (auditorías, proyectos, reportes, resultados, nodos, usuarios), los 3 dictámenes anteriores se verifican por su huella con el mismo SHA-256 del PDF en disco (`sin_documento_firmable`), y sobre esa base un perfil ficticio validado firma un dictamen nuevo cuya verificación muestra la matrícula;
- **restauración** de ese respaldo en una base y una carpeta nuevas: sumas verificadas, `pg_restore`, el `init` aplica 0005 → 0011 y la misma verificación pasa.

**No se corrió en F27:** la actualización y la restauración con el `docker-compose.prod.yml` y las imágenes de F8 y F27 construidas localmente (`restore.sh`, Caddy y humo). Lo que se probó es la migración de la base con datos y los archivos con el código de cada versión; el compose de producción con el código de F27 (volúmenes nuevos, humo, respaldo, simulacro y restauración en sitio) lo corre el CI.

**Pendiente:** PostgreSQL gestionado real (Amazon RDS, Azure Flexible Server) con las tablas particionadas; un bucket S3 real, un MinIO real y Object Lock; un servidor nuevo con dominio real (sección 5.2); y el job de CI en GitHub, que solo corre en PR o en `main`.

---

## Registro de cambios

| Fecha | Versión | Cambios |
|---|---|---|
| 2026-12-05 | F27 | Sección 5.8: perfiles profesionales, documentos firmados y aval de reglas en el respaldo (datos personales cifrados), dictámenes anteriores sin documento firmable; actualización desde F8 con datos y restauración de un respaldo anterior a F27 probadas a nivel de base y archivos (sección 8). |
| 2026-12-05 | F27 (paso 0A) | Sección 5.6 corregida: Valkey en un volumen nuevo (`valkey_data`), porque Valkey 9 no lee el volumen de Redis 7.4, y aprovisionamiento de Grafana idempotente (`deleteDatasources`) para Grafana 12 sobre el volumen de Grafana 10. Probado con volúmenes reales de las versiones anteriores. |
| 2026-12-04 | F8 | Tablas de series particionadas por mes: los respaldos no cambian; un respaldo anterior a F8 se restaura y el `init` convierte las tablas con sus datos (sección 5.7). |
| 2026-12-04 | F26 | PostgreSQL 18 + PostGIS 3.6 en un volumen nuevo (`postgres18_data`) y Valkey 9 como broker: procedimiento de actualización desde PostgreSQL 15 (sección 5.6), probado con Docker. |
| 2026-11-24 | F9 | Migraciones con Alembic: el manifiesto lleva `alembic_version`; `restore.sh` valida la revisión (o los archivos de `sql/legacy/` en respaldos anteriores) y el `init` estampa una base restaurada de antes de F9 (sección 5.4). |
| 2026-11-23 | F4 (paso 0) | Hallazgos de F0.5: los scripts usan siempre `docker-compose.prod.yml` con `-f`/`-p` explícitos (o `COMPOSE_FILE`/`COMPOSE_PROJECT_NAME`) y rechazan el compose de desarrollo; sección 5.1 y cron corregidos; restauración en sitio en CI. |
| 2026-11-23 | F7 | Reescrita: `respaldo.sh`, `restore.sh` y simulacro probados; base + volúmenes, cifrado age, S3/MinIO/local, retención, decisión sobre Redis y verificación por SHA-256. Se retira `backup-to-s3.sh`. |
| 2026-05-25 | 9.6.0 | Versión inicial (solo `pg_dump`). |
