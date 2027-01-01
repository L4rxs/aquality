# Guía de actualización — Aquality

Para una instalación que ya está en servicio. Una instalación nueva no necesita estos pasos.

| Versión instalada | Qué seguir |
|---|---|
| Anterior a E0i3 | El paso previo de la sección 8.2, las secciones 1 a 5 y, sin volver a actualizar, las secciones 6.1, 6.3, 7.1, 7.3, 8.1, 8.3, 9.1, 9.3, 10.1, 10.3, 11.1, 11.3, 12.1, 12.3, 13.1, 13.3, 14.1 y 14.3 |
| E0i3 | El paso previo de la sección 8.2 y las secciones 6, 7, 8, 9, 10, 11, 12, 13 y 14, en una sola actualización |
| E0i4 | El paso previo de la sección 8.2 y las secciones 7, 8, 9, 10, 11, 12, 13 y 14, en una sola actualización |
| E0a | Secciones 8, 9, 10, 11, 12, 13 y 14, en una sola actualización |
| E0b | Secciones 9, 10, 11, 12, 13 y 14, en una sola actualización |
| E0c | Secciones 10, 11, 12, 13 y 14, en una sola actualización |
| E0c2 o E0e | Secciones 11, 12, 13 y 14, en una sola actualización |
| E1a | Secciones 12, 13 y 14, en una sola actualización |
| E1b | Secciones 13 y 14, en una sola actualización |
| E1c | Sección 14 |

**Antes de actualizar el código, agregue al `.env` las claves que falten:** `APP_DB_PASSWORD` en cualquier versión anterior
a E0c2 (sección 10.2, paso 2), `GRAFANA_BI_PASSWORD` si es anterior a E0c (sección 9.2, paso 2) y `REDIS_PASSWORD` si es
anterior a E0b (sección 8.2, paso 2). Si falta alguna,
`docker compose` se detiene con un mensaje y no toca nada. Desde E0b
tampoco existe el servicio `martin`: donde una sección anterior dice `restart martin caddy`, use
`restart caddy`.

# E0i3: tareas y colas en inglés

## 1. Por qué hace falta vaciar las colas

E0i3 cambió el nombre de las tareas de Celery, de sus argumentos y de las colas (sección 5). Una
tarea que quedó en Valkey con el nombre viejo **no la ejecuta nadie** después de actualizar: la
cola `general` ya no tiene quien la lea, y un worker que recibiera una tarea con nombre viejo la
descarta por desconocida. No hay nombres antiguos de respaldo a propósito: se vacían las colas
**antes** de actualizar.

No cambian: la base de datos (E0i3 no trae migración), los respaldos, los documentos firmados, el
almacén, las variables del `.env` ni los nombres de los servicios del Compose. Las rutas y los JSON de
la API cambian en E0i4 (sección 6).

## 2. Actualizar

Los pasos usan el Compose de producción. Con otro proyecto, agregue `-p <proyecto>` o
`COMPOSE_PROJECT_NAME` como en la [guía de respaldos](GUIA_BACKUP_RESTORE.md) (sección 5.1).

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Cerrar la entrada de tareas: beat deja de programar y la API deja de encolar.
#    Los workers siguen arriba y terminan lo que ya estaba en cola.
$DC stop beat caddy api

# 3. Esperar las colas en cero (repetir hasta que todas digan 0)
for cola in celery general alertas reportes balance simulacion_batch simulacion \
            simulacion_interactiva auditoria ml; do
  echo "$cola: $($DC exec -T redis redis-cli LLEN "$cola")"
done
echo "en ejecución: $($DC exec -T redis redis-cli HLEN unacked)"

# 4. Detener los workers y actualizar el código y las imágenes
$DC stop worker-general worker-sim worker-sim-interactivo worker-auditoria
$DC --profile ml stop worker-ml        # solo si la instalación lo usa
git pull && $DC build                  # o `$DC pull`

# 5. Arrancar todo con la versión nueva
$DC up -d                              # con IA: $DC --profile ml up -d
```

- **`en ejecución`** cuenta las tareas que un worker ya tomó y no ha terminado: también debe llegar
  a 0. Una auditoría o una simulación de una red grande puede tardar varios minutos.
- **La cola `ml`** solo se vacía si `worker-ml` está arriba. Si la instalación no usa la IA y hay
  tareas en `ml`, no son de nadie: siga con el paso siguiente y bórrelas en la sección 3.
- **Las órdenes de telecontrol** que esperan una decisión no están en Celery: viven en la base y no se
  pierden.

## 3. Comprobar

```bash
# Cada worker lee sus colas nuevas
$DC exec -T worker-general celery -A core.celery_app inspect active_queues | grep "name"
# Humo completo: encola en todas las colas menos `ml`
BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

Si en el paso 3 de la sección anterior no se esperó a que una cola llegara a 0, sus tareas quedaron
huérfanas. Se ven con `LLEN general` mayor que 0 después de actualizar. Bórrelas y vuelva a pedir el
trabajo desde la pantalla:

```bash
$DC exec -T redis redis-cli DEL general alertas reportes balance simulacion_batch simulacion \
  simulacion_interactiva auditoria
```

En la base, el registro de esas tareas y el documento o la simulación que estaban haciendo quedan
«en proceso» hasta que la limpieza automática (cada 5 minutos) los pasa a error con su motivo, al
doble del límite de tiempo de cada tarea. No se quedan así para siempre. Las tareas periódicas (simulación
horaria, agregación, balance) las vuelve a encolar `beat` solo.

## 4. Volver a la versión anterior

El mismo cuidado en sentido contrario: detener `beat`, `caddy` y `api`, esperar en cero las colas
**nuevas** (`celery default simulation_batch simulation simulation_interactive audit ml`), detener los
workers, volver al código anterior y `up -d`. No hay migración que deshacer.

## 5. Nombres viejos y nuevos

### Colas

| Antes | Ahora | Quién la consume (producción) |
|---|---|---|
| `general` | `default` | `worker-general` |
| `simulacion_batch` | `simulation_batch` | `worker-sim` |
| `simulacion` | `simulation` | `worker-sim` (sin tareas todavía) |
| `simulacion_interactiva` | `simulation_interactive` | `worker-sim-interactivo` |
| `auditoria` | `audit` | `worker-auditoria` |
| `ml` | `ml` | `worker-ml` (perfil `ml`) |
| `celery` | `celery` | `worker-general` |
| *(nueva, E3a)* | `agents` | `worker-agents` (perfil `assistant`) |
| `alertas`, `reportes`, `balance` | *(se retiran: ninguna tarea las usaba)* | — |

Si tiene paneles o alertas propios que miran colas o tareas por su nombre (por ejemplo en Flower o en
Uptime Kuma), actualícelos.

### Tareas

| Antes | Ahora |
|---|---|
| `tasks.simulation_tasks.simulate_red_task` | `tasks.simulation_tasks.simulate_network_task` |
| `tasks.simulation_tasks.simular_red_interactiva` | `tasks.simulation_tasks.simulate_network_interactive` |
| `tasks.simulation_tasks.simulate_all_redes_task` | `tasks.simulation_tasks.simulate_all_networks_task` |
| `api.tasks.quality_tasks.simular_calidad_agua` | `api.tasks.quality_tasks.simulate_water_quality` |
| `api.tasks.confianza_tasks.recalcular_confianza_task` | `api.tasks.confidence_tasks.recompute_confidence_task` |
| `api.tasks.scenarios.run_scenario_simulation` | *(igual)* |
| `api.tasks.scenarios.analizar_cierre` | `api.tasks.scenarios.analyze_shutdown` |
| `api.tasks.contingency_tasks.analyze_contingency` | *(igual)* |
| `api.tasks.visitas_tasks.simular_plan_visita` | `api.tasks.visit_tasks.simulate_visit_plan` |
| `api.tasks.calibration.run_calibration_pipeline` | *(igual)* |
| `api.tasks.scada_tasks.simular_antes_de_operar` | `api.tasks.scada_tasks.simulate_before_operating` |
| `api.tasks.redes_tasks.run_red_upload_pipeline` | `api.tasks.network_tasks.run_network_upload_pipeline` |
| `api.tasks.redes_tasks.analizar_importacion` | `api.tasks.network_tasks.analyze_import` |
| `api.tasks.auditoria_tasks.ejecutar_auditoria_task` | `api.tasks.audit_tasks.run_audit_task` |
| `api.tasks.report_tasks.generar_pdf_semanal` | `api.tasks.report_tasks.generate_weekly_pdf` |
| `api.tasks.balance_tasks.calcular_balance_hidrico` | `api.tasks.balance_tasks.compute_water_balance` |
| `api.tasks.telemetry_tasks.agregar_fusionar_telemetria` | `api.tasks.telemetry_tasks.aggregate_fuse_telemetry` |
| `api.tasks.telemetry_tasks.limpiar_telemetria_raw` | `api.tasks.telemetry_tasks.clean_raw_telemetry` |
| `api.tasks.particiones_tasks.mantener_particiones` | `api.tasks.partition_tasks.maintain_partitions` |
| `api.tasks.bi_refresh_tasks.refrescar_vistas_bi` | `api.tasks.bi_refresh_tasks.refresh_bi_views` |
| `api.tasks.bi_maintenance_tasks.vacuum_analyze_bi` | *(igual)* |
| `api.tasks.mantenimiento_tasks.limpiar_tareas_colgadas` | `api.tasks.maintenance_tasks.clean_stuck_tasks` |
| `observability.check_system_health` | *(igual)* |
| `api.tasks.ai_tasks.entrenar_nhits` | `api.tasks.ai_tasks.train_nhits` |
| `api.tasks.ai_tasks.detectar_anomalias_stumpy` | `api.tasks.ai_tasks.detect_stumpy_anomalies` |

### Scripts del servidor

Los scripts `.sh` (`respaldo.sh`, `restore.sh`, `run-migrations.sh`, `humo_produccion.sh`) conservan su
nombre, y el `cron` no cambia. Si llamaba a mano a un módulo de Python, su nombre nuevo es:

| Antes | Ahora |
|---|---|
| `python -m scripts.comparar_esquemas` | `python -m scripts.compare_schemas` |
| `python -m scripts.compat_respaldo` | `python -m scripts.backup_compat` |
| `python -m scripts.esquema_legado` | `python -m scripts.legacy_schema` |
| `python -m scripts.generar_base_alembic` | `python -m scripts.generate_alembic_base` |
| `python -m scripts.inicializar_plataforma` | `python -m scripts.initialize_platform` |
| `python -m scripts.migraciones` | `python -m scripts.migrations` |
| `python -m scripts.respaldo` | `python -m scripts.backup` |
| `python scripts/comparar_simulaciones.py` | `python scripts/compare_simulations.py` |
| `python scripts/generar_avisos_terceros.py` | `python scripts/generate_third_party_notices.py` |
| `python scripts/generar_red_grande.py` | `python scripts/generate_large_network.py` |
| `python scripts/medir_importacion.py` | `python scripts/measure_import.py` |
| `python scripts/medir_particionado.py` | `python scripts/measure_partitioning.py` |
| `python scripts/sembrar_telemetria_prueba.py` | `python scripts/seed_test_telemetry.py` |

# E0i4: API, teselas y páginas en inglés

## 6. Actualizar a E0i4

### 6.1 Qué cambia y qué no

La API, las teselas y la interfaz cambian juntas: la base, la API, Martin, Caddy y el frontend se
actualizan **en el mismo paso**. Una mezcla de versiones deja el mapa vacío o la pantalla sin datos.

Siguen funcionando sin hacer nada:

- los códigos QR de los documentos entregados (`/api/v1/auditoria/verificar/…`);
- los enlaces de visita entregados (`/visita#t=…`) y los marcadores de las páginas viejas (`/mapa`,
  `/campo`…), que llevan a la página nueva;
- los documentos firmados, los respaldos anteriores, las sesiones abiertas, el `.env`, el `cron` y los
  archivos CSV y de *data logger* con encabezados en español.

**Deja de funcionar todo programa propio que llame a la API con los nombres viejos**, por ejemplo un
script que envía lecturas a `/api/v1/telemetria/ingesta`. La API responde 404 y las lecturas no se
guardan. Actualícelo en el mismo momento con la tabla de
[`CORRESPONDENCIA_API_E0i4.md`](../arquitectura/CORRESPONDENCIA_API_E0i4.md); la dirección nueva es
`/api/v1/telemetry/ingestion`.

### 6.2 Pasos

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Código e imágenes nuevas
git pull && $DC build                  # o `$DC pull`

# 3. Arrancar todo. El servicio `init` aplica la migración 0020c_mvt_english (dos funciones de las
#    teselas; no toca tablas ni filas)
$DC up -d                              # con IA: $DC --profile ml up -d

# 4. Martin y Caddy leen su configuración al arrancar: reiniciarlos si no se recrearon
$DC restart martin caddy

# 5. Humo completo
BASE_URL=https://$DOMAIN HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

Quien tenga la plataforma abierta en el navegador debe **recargar la página**: la versión anterior de
la pantalla pide direcciones que ya no existen. Conviene actualizar fuera del horario de las cuadrillas:
una lectura que se esté escribiendo en `/campo` y no se haya enviado se pierde al recargar, igual que
antes.

Las colas no cambian de nombre: no hay que vaciarlas. Una tarea que quedó en espera la ejecuta el
worker nuevo.

### 6.3 Comprobar

1. El mapa muestra nodos y tuberías.
2. Un QR de un documento ya entregado abre su verificación.
3. Llegan lecturas nuevas de telemetría, si la instalación las recibe.

### 6.4 Volver a la versión anterior

Devolver primero la migración, con el código nuevo todavía instalado, y después el código:

```bash
$DC run --rm init alembic downgrade 0020b_english_schema
git checkout <versión anterior> && $DC build && $DC up -d && $DC restart martin caddy
```

Los documentos firmados y los enlaces creados con E0i4 siguen sirviendo, porque conservan su formato y
su dirección impresa. Un enlace de visita creado con E0i4 dice `/visit#t=…`: la versión anterior no
conoce esa página, así que hay que cambiar `/visit` por `/visita` o generar el enlace otra vez.

# E0a: registro de accesos inmutable, contraseña al aprobar y "Orden registrada"

## 7. Actualizar a E0a

### 7.1 Qué cambia y qué no

- **El registro de accesos (`access_logs`) ya no se modifica ni se borra**, tampoco desde `psql`. Un
  script propio que borre filas viejas falla con `registro_accesos_inmutable`. Lo único que cambia una
  fila es borrar a la persona: `user_id` queda vacío y `username` se conserva.
- **Cada fila queda enlazada con la anterior** por una huella. Las filas que ya existían se enlazan al
  actualizar: la huella no dice nada de lo que les pasó antes. En la prueba, 100.000 filas tardaron 3 s.
- **Aprobar una calibración, aprobar una orden de telecontrol y revocar un aval piden la contraseña.** Al
  quinto error en 15 minutos se bloquean, junto con la firma, durante ese tiempo. La sesión sigue abierta.
- **Telecontrol dice "Orden registrada"** en vez de "Ejecutado". Nunca actuó sobre equipos y sigue igual.

**Un programa propio que use la API debe cambiar en el mismo momento:** esos tres `POST` exigen
`password` (sin ella responden 422), el estado `ejecutado` de una orden es `orden_registrada` y
`executed_at` es `recorded_at`, también en el WebSocket (`last_command`).

### 7.2 Pasos

Los de la sección 6.2. El servicio `init` aplica las migraciones `0021` a `0023`. La API y la interfaz se
actualizan juntas, y quien tenga la plataforma abierta debe **recargar la página**: la pantalla anterior
no pide la contraseña y no puede aprobar.

### 7.3 Comprobar el registro de accesos

```bash
$DC exec postgres psql -U aquality_app -d aquality -c 'SELECT * FROM aq_verify_access_logs()'
```

Sin filas, la cadena coincide. Si algo se cambió, dice la posición, el `id` y qué pasó. Cada respaldo hace
la misma revisión y anota en su manifiesto la última posición y su huella
([guía de respaldos](GUIA_BACKUP_RESTORE.md), sección 1).

**Qué demuestra y qué no.** La cadena detecta cambios; no los impide. Quien administra la base puede
quitar los disparadores y recalcularla entera. Eso solo se nota al compararla con el manifiesto de un
respaldo guardado en otro sitio, fuera del alcance de esa persona.

### 7.4 Volver a la versión anterior

Devolver primero las migraciones, con el código nuevo todavía instalado, y después el código:

```bash
$DC run --rm init alembic downgrade 0020c_mvt_english
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden dos cosas:** las huellas del registro de accesos (al volver a subir se calculan sobre las filas
que haya entonces, y un cambio hecho mientras tanto no se nota) y la columna que dice quién aprobó cada
orden, aunque el registro de accesos lo conserva. Las filas del registro y las órdenes no se pierden.

# E0b: teselas por la API, contraseña de Valkey y límite de tiempo

## 8. Actualizar a E0b

### 8.1 Qué cambia y qué no

- **Valkey exige contraseña.** Es una variable nueva y obligatoria del `.env`, `REDIS_PASSWORD`. Si falta,
  **ningún** comando de `docker compose` corre: dice qué agregar y no toca los contenedores. La plataforma
  sigue funcionando con la versión anterior y las tareas en espera quedan intactas. El respaldo programado
  también se detiene con ese mensaje: no deje el código nuevo sin la variable.
- **El mapa ya no usa Martin** ([ADR 0019](../adr/0019-teselas-por-la-api.md)). La API entrega las teselas en
  la misma dirección, `/tiles/…`. Desaparecen el servicio `martin`, su puerto (3100) y las variables
  `MARTIN_IMAGE` y `PUERTO_MARTIN`; si están en el `.env`, no estorban.
- **Una consulta de la API que pase de 30 segundos se corta** y la pantalla dice que tardó demasiado. Se
  ajusta con `DB_STATEMENT_TIMEOUT_MS`. Los *workers*, las migraciones y los respaldos no tienen límite.
- **La API solo cree la IP que le informa Caddy.** Un programa no puede escribir otra en el registro de
  accesos. Para eso hay una red nueva, `edge`, con direcciones fijas (`10.213.77.0/24`).
- **No hay migraciones** de la base. No cambian los respaldos anteriores, los documentos ni las sesiones.

### 8.2 Pasos

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Contraseña de Valkey en el .env. Solo letras y números: va dentro de una dirección
grep -q '^REDIS_PASSWORD=' .env || printf '\nREDIS_PASSWORD=%s\n' "$(openssl rand -hex 32)" >> .env

# 3. Código e imágenes nuevas. La plataforma anterior sigue atendiendo mientras tanto
git pull && $DC build                  # o `$DC pull`

# 4. Detener la plataforma: cada worker termina o devuelve a la cola lo que está haciendo antes de
#    que Valkey cambie de contraseña
$DC stop

# 5. Arrancar todo y retirar el contenedor de Martin, que ya no está en el compose
$DC up -d --remove-orphans             # con IA: $DC --profile ml up -d --remove-orphans

# 6. Caddy lee su configuración al arrancar: reiniciarlo si no se recreó
$DC restart caddy

# 7. Humo completo
BASE_URL=https://localhost HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

Las colas no hay que vaciarlas: Valkey guarda las tareas en su volumen, que es el mismo, y los *workers*
nuevos las ejecutan. La plataforma no responde durante cerca de un minuto (44 s en la prueba). Quien la tenga abierta no tiene que
volver a entrar.

**Si `up -d` dice `Pool overlaps with other one on this address space`**, el servidor ya usa las direcciones
`10.213.77.x`. Ponga otras tres cifras libres en el `.env` y repita: `EDGE_NETWORK_PREFIX=10.214.88`.

**Con Caddy instalado en el servidor** (`scripts/install-caddy.sh`) en vez del contenedor, la API debe creerle
a la puerta de enlace de su red. Sin esto, todas las personas aparecen con la misma IP en el registro de
accesos y comparten el límite de intentos de ingreso:

```bash
docker network inspect aquality_default -f '{{(index .IPAM.Config 0).Gateway}}'   # p. ej. 172.18.0.1
# en el .env:  FORWARDED_ALLOW_IPS=172.18.0.1
```

Vuelva a copiar el `Caddyfile` a `/etc/caddy/`: el anterior busca a Martin y el mapa saldría vacío.

**Un programa propio que use Valkey** (por ejemplo, un `redis-cli` en el `cron`) necesita la contraseña.
Dentro del contenedor no hay que escribirla: `$DC exec redis redis-cli …` ya la tiene.

**En desarrollo** (`docker-compose.yml`), borre `NEXT_PUBLIC_MARTIN_URL` de `.env.local` si apunta a
`http://localhost:3001`. Ese compose sigue sin contraseña de Valkey.

### 8.3 Comprobar

1. El humo dice `Valkey sin contraseña: rechazado (NOAUTH)`.
2. El mapa muestra nodos y tuberías.
3. El registro de accesos (`/access-logs`) muestra IP distintas para equipos distintos.

### 8.4 Volver a la versión anterior

No hay migraciones que devolver. La versión anterior no usa `REDIS_PASSWORD`; puede quedarse en el `.env`.

```bash
git checkout <versión anterior> && $DC build && $DC up -d && $DC restart caddy
```

# E0c: claves para otros sistemas y reportes de Grafana

## 9. Actualizar a E0c

### 9.1 Qué cambia y qué no

- **Grafana entra a la base con su propio rol, `grafana_bi`.** Es una variable nueva y obligatoria del `.env`,
  `GRAFANA_BI_PASSWORD`, aunque no use Grafana. Si falta, **ningún** comando de `docker compose` corre: dice
  qué agregar y no toca los contenedores. El respaldo programado también se detiene con ese mensaje.
- **Los tableros de Grafana vuelven a mostrar datos.** Desde Grafana 12 todos daban error en el navegador, porque a
  la fuente le faltaba el nombre de la base. Los de la carpeta de reportes leen seis vistas que se recalculan cada hora, al
  minuto 30, y en cada arranque. Donde no hay datos dicen "Sin datos". Una consulta de más de 5 segundos se corta.
- **Un `admin` puede crear claves para que otro sistema envíe telemetría** (Usuarios → Claves para otros
  sistemas). Nada cambia para quien ya la envía con un usuario.
- **Migraciones:** `0024_service_accounts` y `0025_bi_views`. No tocan las tablas ni las filas que ya existen. No cambian las sesiones, los documentos ni los respaldos anteriores.

**Si editó una fuente de datos o un tablero de Aquality dentro de Grafana**, ese cambio se reemplaza: se cargan
desde el repositorio. Los tableros que haya creado aparte se conservan; si usan una tabla que `grafana_bi` no
puede leer, dirán `permission denied`. La lista de lo que lee está en `aq_grant_bi()` (`0025_bi_views`).

### 9.2 Pasos

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Contraseña del rol de Grafana en el .env: 16 caracteres o más y distinta de POSTGRES_PASSWORD
grep -q '^GRAFANA_BI_PASSWORD=' .env || printf '\nGRAFANA_BI_PASSWORD=%s\n' "$(openssl rand -hex 32)" >> .env

# 3. Código e imágenes nuevas. La plataforma anterior sigue atendiendo mientras tanto
git pull && $DC build                  # o `$DC pull`

# 4. Arrancar todo. El servicio `init` aplica las migraciones, le pone la contraseña al rol y calcula las vistas
$DC up -d                              # con IA: $DC --profile ml up -d

# 5. Humo completo
BASE_URL=https://localhost HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

Las colas no hay que vaciarlas. Quien tenga la plataforma abierta debe recargar la página para ver la sección nueva.

**Con PostgreSQL administrado** (RDS, Azure), el usuario de `POSTGRES_USER` necesita permiso para crear roles
(`CREATEROLE`), como ya lo pedía `aquality_rls`.

### 9.3 Comprobar

```bash
# Ninguna fila con error y la hora del último refresco
$DC logs init | grep -iE 'vistas|grafana'

# grafana_bi puede entrar, tiene el límite de 5 s y no puede leer usuarios
$DC exec postgres psql -U aquality_app -d aquality -c \
  "SELECT rolcanlogin, rolconfig, has_table_privilege('grafana_bi', 'users', 'SELECT') AS lee_usuarios
     FROM pg_roles WHERE rolname = 'grafana_bi'"
```

Debe decir `t`, `statement_timeout=5s` y `f`. En Grafana, los tableros abren sin `permission denied`.

**Para cambiar la contraseña de Grafana:** ponga otra en `GRAFANA_BI_PASSWORD` y corra `$DC up -d init grafana`.

### 9.4 Conectar otro sistema

1. Usuarios → Claves para otros sistemas. Escriba el nombre del sistema, elija la vigencia y confirme con su contraseña.
2. Copie la clave en ese momento: no se vuelve a mostrar.
3. El otro sistema la envía en la cabecera `Authorization: Bearer aqs_…` a `POST /api/v1/telemetry/ingestion`.

Si la clave se filtra, revóquela ahí mismo: deja de servir de inmediato. Veinte claves equivocadas en 15 minutos
bloquean esa IP durante ese tiempo, también para los demás sistemas que salgan por ella. Las sesiones de las
personas no se afectan.

### 9.5 Volver a la versión anterior

Devolver primero las migraciones, con el código nuevo todavía instalado, y después el código:

```bash
$DC run --rm init alembic downgrade 0023_recorded_order
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden las claves creadas:** los sistemas que las usaban dejan de enviar datos y, al volver a E0c, hay que
crear otras. No se pierde ninguna lectura ni ninguna fila de las tablas que ya existían. El rol `grafana_bi`
queda en el servidor sin permisos; Grafana vuelve a entrar con el usuario de la aplicación y los tableros
vuelven a dar error, como antes. `GRAFANA_BI_PASSWORD` puede quedarse en el `.env`.

## 10. Actualizar a E0c2

### 10.1 Qué cambia y qué no

- **La plataforma entra a la base con un usuario propio, `aquality_app_login`.** Antes entraba con el dueño de la base
  (`POSTGRES_USER`), que puede hacer cualquier cosa en el servidor. El usuario nuevo solo trabaja con los datos: no puede
  cambiar las tablas, ni editar o borrar el registro de accesos, ni ver las contraseñas de la base.
- **Hay una clave nueva y obligatoria en el `.env`: `APP_DB_PASSWORD`.** Si falta, **ningún** comando de `docker compose`
  corre: dice qué agregar y no toca los contenedores. El respaldo programado también se detiene con ese mensaje.
- **`POSTGRES_PASSWORD` no cambia,** y ahora solo la conocen los servicios `postgres` e `init`.
- **`scripts/rotate-secrets.sh` ya cambia las claves de verdad** (sección 10.4).
- **Migración:** `0025a_app_role`. Solo agrega permisos: no toca ninguna fila. No cambian las sesiones, los documentos, las
  claves `aqs_` ni los respaldos anteriores.

**Si tiene un programa propio que lee la base** con el usuario `aquality_app`, sigue funcionando igual.

### 10.2 Pasos

La plataforma se detiene unos minutos, mientras se aplica la migración.

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Clave del usuario nuevo en el .env: 16 caracteres o más y distinta de las otras
grep -q '^APP_DB_PASSWORD=' .env || printf '\nAPP_DB_PASSWORD=%s\n' "$(openssl rand -hex 32)" >> .env

# 3. Código e imágenes nuevas. La plataforma anterior sigue atendiendo mientras tanto
git pull && $DC build                  # o `$DC pull`

# 4. Detener lo que usa la base, para que la migración no espere a nadie
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')

# 5. Arrancar todo. El servicio `init` aplica la migración, crea el usuario y le pone la clave
$DC up -d                              # con IA: $DC --profile ml up -d

# 6. Humo completo
BASE_URL=https://localhost HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

Las colas no hay que vaciarlas: las tareas en espera siguen cuando la plataforma vuelve. Guarde la clave nueva en su
gestor de contraseñas, junto con las demás del `.env`.

**Con PostgreSQL administrado** (RDS, Azure), el usuario de `POSTGRES_USER` necesita permiso para crear roles
(`CREATEROLE`), como hasta ahora. No se ha probado con un servicio real.

### 10.3 Comprobar

El humo lo revisa. Para verlo a mano:

```bash
# Con quién está entrando la plataforma: solo aquality_app_login (y grafana_bi, si usa Grafana)
$DC exec postgres psql -U aquality_app -d aquality -c \
  "SELECT usename, count(*) FROM pg_stat_activity
    WHERE datname = 'aquality' AND pid <> pg_backend_pid() AND usename IS NOT NULL GROUP BY 1"
```

### 10.4 Cambiar las claves

```bash
sudo scripts/rotate-secrets.sh
```

Cambia las claves de la base, de Grafana, de Valkey y de las sesiones, en el `.env` y también dentro de cada servicio. Pide
confirmar, detiene la plataforma unos minutos y todos deben iniciar sesión de nuevo.

**Si falla antes de terminar, deja las claves anteriores** en el `.env` y en la base. Si el servidor se apaga a mitad de
camino, vuelva a correrlo: antes de preguntar nada, arregla lo que quedó a medias.

**Si usó este script antes de E0c2,** la `POSTGRES_PASSWORD` del `.env` puede no ser la de la base, porque solo cambiaba el
archivo. El `init` se detendrá con `password authentication failed for user "aquality_app"`. Para igualarlas sin perder
nada, ponga en la base la que dice el `.env` y arranque otra vez:

```bash
printf "ALTER ROLE aquality_app PASSWORD '%s';\n" "$(sed -n 's/^POSTGRES_PASSWORD=//p' .env)" |
  $DC exec -T postgres psql -q -U aquality_app -d aquality
$DC up -d
```

**Para cambiar solo la del usuario de la aplicación:** ponga otra en `APP_DB_PASSWORD` y corra `$DC up -d`.

### 10.5 Volver a la versión anterior

Primero la migración, con el código nuevo todavía instalado, y después el código. Si se cambia solo el código, el `init`
anterior no reconoce la base y se detiene.

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0025_bi_views
git checkout <versión anterior> && $DC build && $DC up -d
```

No se pierde nada. El usuario `aquality_app_login` queda en el servidor, sin permisos y sin poder entrar.
`APP_DB_PASSWORD` puede quedarse en el `.env`.

# E1a: pronóstico de demanda sin red neuronal

## 11. Actualizar a E1a

### 11.1 Qué cambia y qué no

- **Hay un pronóstico de demanda nuevo y viene apagado.** Calcula el caudal de las próximas 24 horas de cada sensor de
  caudal, con su error, y dice si supera repetir la semana anterior. Solo usa caudal medido.
- **No hay claves obligatorias nuevas en el `.env`.** `ANALYTICS_ENABLED` es opcional; si falta, vale `false`.
- **N-HiTS ya no se entrena cada 6 horas.** Con el perfil `ml` sigue la detección de anomalías, igual que antes. Los
  archivos del modelo viejo quedan en su volumen y nadie los lee.
- **El pronóstico pide 28 días seguidos (672 horas) de caudal medido**, antes 14 y sin que fueran seguidos. Si falta una
  hora, cuenta desde ese hueco: no se rellena. Mientras tanto la pantalla dice «Sin datos» con el motivo.
- **`GET /api/v1/kpis/demand-forecast` ya no responde 503.** Conserva su forma y agrega la hora, el modelo y el error.
  `normalized_demand` puede venir vacío si el caudal fue constante.
- **En `/api/v1/overview/dashboard`,** `nhits_version` y `nhits_mape_7d` pasan a `forecast_model` y `forecast_error_pct`.
  En `/api/v1/overview/timeline`, el tipo `nhits` pasa a `forecast`.
- **Una red con historial de pronósticos no se puede borrar de la base:** se conserva como evidencia. Desactívela.
- **La imagen `api` crece:** en disco, de 719 a 973 MB; la descarga, de 227 a 300 MB. Deje 2 GB libres en el disco.
- **Migración:** `0026_forecast_runs`. Crea la tabla `forecast_runs` y una columna vacía en `demand_forecasts`. No cambia
  ninguna fila.

### 11.2 Pasos

La plataforma se detiene unos minutos, mientras se aplica la migración.

```bash
cd /opt/aquality
DC="docker compose -f docker-compose.prod.yml"

# 1. Respaldo con la versión que está instalada
scripts/respaldo.sh

# 2. Código e imágenes nuevas. La plataforma anterior sigue atendiendo mientras tanto
git pull && $DC build                  # o `$DC pull`

# 3. Detener lo que usa la base, para que la migración no espere a nadie
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')

# 4. Arrancar todo. El servicio `init` aplica la migración
$DC up -d                              # con IA: $DC --profile ml up -d

# 5. Humo completo
BASE_URL=https://localhost HUMO_USUARIO=… HUMO_PASSWORD=… scripts/humo_produccion.sh
```

No hay que vaciar las colas.

### 11.3 Comprobar

```bash
# Debe decir 0026_forecast_runs (o 0027_leak_detection si pasó directo a E1b)
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# Debe decir False: el pronóstico está apagado
$DC exec api python -c "from core.config import settings; print(settings.analytics_enabled)"
```

### 11.4 Encender el pronóstico

**En un piloto, solo después de la compuerta `R-COMP-01`.** Ponga `ANALYTICS_ENABLED=true` en el `.env` y corra
`$DC up -d`. Se calcula cada día a las 5:40 a. m. en el `worker-sim`, la misma cola de las simulaciones programadas: cada
sensor tarda unos segundos y una red de más de 100 sensores de caudal puede no terminar en un día; al siguiente empieza
por los que faltaron. Para apagarlo, vuelva a `false`; lo ya calculado se conserva y vence a las 24 horas.

### 11.5 Volver a la versión anterior

Primero la migración, con el código nuevo todavía instalado, y después el código.

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0025a_app_role
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierde el historial de pronósticos** (`forecast_runs` y sus horas). Es dato calculado: no toca la telemetría, las
simulaciones ni las predicciones anteriores a E1a. Si quiere conservarlo, haga antes un respaldo. `ANALYTICS_ENABLED`
puede quedarse en el `.env`.

## 12. Actualizar a E1b

### 12.1 Qué cambia y qué no

- **Hay una detección de posibles fugas nueva y viene apagada.** Usa el mismo interruptor del pronóstico,
  `ANALYTICS_ENABLED`. **Si ya lo tiene en `true`, la detección empieza sola** a la mañana siguiente de actualizar.
- **Mira dos cosas,** solo con lecturas reales de los sensores: si el caudal mínimo de la noche sube y se queda arriba, y si lo
  medido se aparta del modelo de forma persistente (más caudal en la fuente o menos presión en un punto).
- **Abre alertas de tipo «Caudal nocturno alto» y «Posible fuga por diferencia con el modelo».** Son avisos de una posible
  fuga por verificar, no una confirmación. Se pueden escoger al planear una visita; ninguna crea visitas por su cuenta.
- **Pide 56 días con datos por sensor** antes de evaluar el primero. Mientras tanto dice «Sin datos» con el motivo.
- **La alerta por diferencia entre presión medida y simulada sigue igual: 15 %,** con `ANALYTICS_ENABLED` encendido o
  apagado. Lo nuevo es que el 15 % ya no está en el código: es la regla `DESVIACION_TELEMETRIA_PCT`. **Si alguien la desactiva,
  esa alerta deja de evaluarse.**
- **Seis reglas nuevas, pendientes de revisión del ingeniero:** `CUSUM_K`, `CUSUM_H`, `CUSUM_H_RESIDUO`, `MNF_VENTANA`,
  `MNF_HORAS_MIN` y `DESVIACION_TELEMETRIA_PCT`. También cuentan para la compuerta del piloto, que pide todas las reglas avaladas.
- **No hay pantallas nuevas** (llegan en E1c2), ni claves nuevas en el `.env`, ni librerías nuevas.
- **Migración:** `0027_leak_detection`. Crea la tabla `night_flows`, agrega tres columnas a `anomaly_detections` y admite el
  origen y los tipos nuevos en `alerts`. No cambia ninguna alerta ni detección anterior.

### 12.2 Pasos

Los mismos de la sección 11.2: respaldo, código e imágenes nuevas, detener lo que usa la base, arrancar y humo. La plataforma
se detiene unos minutos. No hay que vaciar las colas.

### 12.3 Comprobar

```bash
# Debe decir 0027_leak_detection
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# Deben salir seis reglas activas; DESVIACION_TELEMETRIA_PCT con 15
$DC exec postgres psql -U aquality_app -d aquality -c "SELECT code, min_value, max_value, unit, is_active
  FROM audit_rules WHERE code LIKE 'CUSUM%' OR code LIKE 'MNF%' OR code = 'DESVIACION_TELEMETRIA_PCT'"
# Dice si la detección está encendida (False en una instalación que no la ha activado)
$DC exec api python -c "from core.config import settings; print(settings.analytics_enabled)"
```

### 12.4 Encender la detección

**En un piloto, solo después de la compuerta `R-COMP-01` y de que el ingeniero revise las seis reglas.** Ponga
`ANALYTICS_ENABLED=true` en el `.env` y corra `$DC up -d`: enciende a la vez el pronóstico y la detección. Se calcula cada
día a las 5:20 a. m., en el `worker-sim`. Los resultados se leen en `GET /api/v1/analytics/night-flow` y
`GET /api/v1/analytics/detections`.

**Espere falsas alarmas en la diferencia con el modelo.** Con los valores iniciales y series de ensayo sin fuga, el caudal
nocturno dio una falsa alarma en 1 de cada 500 años de sensor; la diferencia con el modelo, en 7 de cada 100. **Con sensores
reales pueden ser muchas más:** si el error del modelo dura varios días, en los ensayos subieron a entre 30 y 59 de cada 100. No
la encienda sin medirla antes con datos del operador. Cada método tiene su límite: `CUSUM_H` el caudal nocturno y
`CUSUM_H_RESIDUO` la diferencia con el modelo. **Para apagar solo la diferencia con el modelo,** desactive `CUSUM_H_RESIDUO`.
Cifras: [informe de E1b](../verificaciones/2026-12-29-e1b-posibles-fugas.md).

- **Al atender una alerta,** la cuenta de ese sensor vuelve a cero. Si la causa sigue, se abre otra en unos días.
- **Al cambiar el modelo de la red,** la diferencia con el modelo empieza de nuevo y tarda otros 56 días en evaluar. El caudal
  nocturno no se afecta.
- **Para apagarla,** vuelva a `false`. Lo calculado y las alertas abiertas se conservan.

### 12.5 Volver a la versión anterior

Primero la migración, con el código nuevo todavía instalado, y después el código.

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0026_forecast_runs
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden** las alertas de posible fuga (también las atendidas), los caudales nocturnos, las evaluaciones y las seis
reglas, con los valores que haya cambiado el ingeniero. Las órdenes de campo se conservan, pero sin el enlace a esas alertas. La
telemetría, las simulaciones y las demás alertas no se tocan, y la alerta del 15 % vuelve a estar en el código. Si quiere
conservar algo de esto, haga antes un respaldo.

## 13. Actualizar a E1c

### 13.1 Qué cambia y qué no

- **En «Calibración del modelo» hay un botón nuevo, «Calibrar la rugosidad».** Aparece al abrir una calibración de demanda
  terminada, para los roles admin e ingeniero. Crea **otra** calibración; la de demanda no cambia.
- **La pantalla ahora dice que la calibración de demanda solo escala demandas:** nunca tocó la rugosidad de las tuberías.
- **Nada corre solo.** Si nadie usa el botón, no pasa nada.
- **El modelo activo no cambia al calibrar.** Solo cambia cuando un ingeniero aprueba el candidato con su contraseña, como antes.
- **Se juzga con mediciones reservadas.** Los puntos medidos se separan: dos tercios para ajustar y un tercio para comprobar. Un
  candidato que no mejora lo suficiente en los reservados se guarda y se muestra, pero no se puede aprobar.
- **Pide al menos 9 puntos con presión medida en los últimos 30 días.** Con menos, no calibra y dice cuántos hay. Varias lecturas
  en el mismo punto cuentan como un solo punto. Las lecturas de ensayo no cuentan.
- **Tres reglas nuevas, pendientes de revisión del ingeniero:** `RUGOSIDAD_FACTOR` (0,5 a 1,3), `RUGOSIDAD_C_HW` (40 a 150) y
  `RUIDO_MANOMETRO` (0,5 mca). También cuentan para la compuerta del piloto, que pide todas las reglas avaladas.
- **En el mapa, el panel de una tubería** muestra «Roturas históricas» solo si hay alguna registrada, y ya no tiene «Presión
  promedio», que nunca tuvo un dato detrás.
- **No hay claves nuevas en el `.env` ni librerías nuevas.**
- **Migración:** `0028_roughness_calibration`. Agrega cinco columnas a `calibrations` y crea `calibration_roughness_groups`. Las
  calibraciones que ya existen quedan marcadas como de demanda, sin otro cambio.

### 13.2 Pasos

Los mismos de la sección 11.2: respaldo, código e imágenes nuevas, detener lo que usa la base, arrancar y humo. La plataforma
se detiene unos minutos. No hay que vaciar las colas.

### 13.3 Comprobar

```bash
# Debe decir 0028_roughness_calibration
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# Deben salir tres reglas activas
$DC exec postgres psql -U aquality_app -d aquality -c "SELECT code, min_value, max_value, unit, is_active
  FROM audit_rules WHERE code LIKE 'RUGOSIDAD%' OR code = 'RUIDO_MANOMETRO'"
# Todas las calibraciones anteriores deben salir como «demanda»
$DC exec postgres psql -U aquality_app -d aquality -c "SELECT type, count(*) FROM calibrations GROUP BY type"
```

En la pantalla, abra una calibración de demanda: debe aparecer «Rugosidad de las tuberías», con el botón o con el motivo por el
que no se puede usar.

### 13.4 Usarla

1. **Pídale al ingeniero que revise las tres reglas antes de la primera vez.** La más importante es `RUIDO_MANOMETRO`: debe ser la
   de los equipos que se usan. Un valor muy bajo calibra ruido; uno muy alto no deja calibrar nada.
2. Calibre primero la demanda. Si el modelo activo cambia después, hay que volver a calibrarla.
3. Mida en puntos repartidos por la red y con caudal alto. Con consumo normal, muchas tuberías casi no pierden presión y su
   rugosidad no se puede conocer: esos grupos salen «No identificable» y no se cambian.
4. Un factor marcado con ▲ quedó en el límite. **No lo tome como rugosidad:** revise antes si hay una válvula cerrada, un diámetro
   mal escrito o un manómetro dañado.
5. **Revise el balance de agua antes de aprobar.** Las presiones no distinguen una tubería rugosa de agua que falta en las
   demandas, y la facturación no incluye las fugas. Si un consumo distinto explica lo mismo, el resultado lo avisa y dice cuánto;
   si hay fugas y rugosidad a la vez, puede no avisar.
6. La búsqueda usa hasta unos 9 minutos. Si se le acaba el tiempo, usa lo mejor que encontró y lo avisa. Solo puede haber una en
   curso por red.

Cuánto se puede confiar en el resultado, con cifras: [informe de E1c](../verificaciones/2026-12-29-e1c-rugosidad.md).

### 13.5 Volver a la versión anterior

**Antes, mire si el modelo activo viene de una calibración de rugosidad** (en «Versiones del modelo activo»). Volver atrás **no**
cambia el modelo activo: si quiere también el modelo anterior, restaure el respaldo que hizo antes de actualizar.

Primero la migración, con el código nuevo todavía instalado, y después el código.

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0027_leak_detection
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden** las calibraciones de rugosidad, aprobadas o no, con sus grupos y errores, y las tres reglas, con los valores que
haya cambiado el ingeniero. Las calibraciones de demanda se conservan. Los archivos de los candidatos quedan en el almacén, sin
uso. Si quiere conservar algo de esto, haga antes un respaldo.

## 14. Actualizar a E1c2

### 14.1 Qué cambia y qué no

- **Balance IPUF agregado (`POST` y `GET /api/v1/analytics/ipuf-balance`):** aparece dentro de «Balance hídrico». Solo recibe
  totales por periodo y macromedición, sin filas por suscriptor ni datos personales. Las correcciones no borran ni editan la fila
  anterior: crean una nueva enlazada por `replaces_id`.
- **La fórmula oficial del IPUF sigue pendiente de confirmar:** el sistema guarda `ipuf` vacío y `formula_version` vacía, y
  muestra «IPUF: fórmula pendiente de confirmar contra el texto oficial». No se sembraron reglas `IPUF_REF_*`.
- **El IANC deja de calcularse con el modelo y dice «Sin datos»:** en un modelo hidráulico todo lo que entra sale en los nudos,
  aunque tenga fugas, así que la pérdida calculada siempre sería 0 %. El IANC necesita macromedición y facturación. Desde esta
  versión solo se muestra si la fila de `water_balance` tiene `nrw_source = 'macromedicion'`, y hoy ninguna función la llena.
  Los valores calculados antes se conservan en la base, pero ya no salen en pantallas, reportes ni Grafana. Los reportes ya
  generados no cambian: su IANC salió del modelo y no debe citarse como medido.
- **Las cifras del IPUF se escriben como en Colombia** (miles con punto, decimales con coma) y se revisan antes de guardar. No
  puede haber dos balances vigentes del mismo periodo y sector.
- **Los umbrales fijos del IANC (30 %, 20 %, 15 %) pasan a tres reglas operativas en `audit_rules`**, pendientes de
  revisión del ingeniero: `IANC_TECNICO_CRITICO` (30 %), `IANC_TECNICO_ELEVADO` (20 %) y `PERDIDAS_REALES_TECNICO` (15 %). Se
  retiró el `1500` sin fuente en el centro de operaciones y el rótulo impropio «alerta SSPD» pasa a «umbral técnico». Los registros JSON viejos con `alerta_sspd` siguen funcionando gracias a la traducción en `stored_json.py`.
- **Corrección del balance de entrada con tanques:** el cálculo de `compute_water_balance` ahora usa la entrada neta
  (`-demand`) de embalses y tanques en lugar de `ABS(demand)`, evitando inflar la entrada cuando un tanque se está llenando
  (como ocurría en Net3 y en modelos con tanques).
- **Pantallas de analítica:** Pronóstico (`/nhits`) ahora consume `GET /api/v1/analytics/forecast` (accesible para los cuatro
  roles), muestra MAE frente a repetir la semana anterior, WAPE, sMAPE, MASE, ventanas y aviso cuando no supera la referencia.
  Anomalías (`/stumpy`) agrega la pestaña «Caudal nocturno» y muestra los rótulos en español de las alertas de E1b.
- **Grafana rotula los datos de demostración:** `aq_grant_bi()` concede a `grafana_bi` lectura únicamente de la columna
  `networks.is_demo` (además de lo que ya leía en `0025_bi_views`). Los cinco tableros muestran el origen de los datos y añaden
  `[DEMOSTRACIÓN]` a las redes marcadas como demostración.
- **Flujo manual de BattLeDIM:** `.github/workflows/battledim-benchmark.yml` queda solo de ejecución manual y desactivado hasta
  confirmar la licencia y las sumas SHA-256 reales de Zenodo 4017659.
- **`ANALYTICS_ENABLED` sigue apagado por defecto.** No hay variables nuevas en `.env` ni librerías nuevas.
- **Migración:** `0029_ipuf_balance`. Crea `ipuf_balances` (solo `SELECT`/`INSERT` para la aplicación y RLS por red), agrega las
  tres reglas técnicas y la columna `water_balance.nrw_source`, recrea `mv_network_nrw_daily` y actualiza `aq_grant_bi()`.

### 14.2 Pasos

Los mismos de la sección 11.2: respaldo, código e imágenes nuevas, detener lo que usa la base, arrancar (`init` aplica la
migración y actualiza los permisos de `grafana_bi`) y correr el humo de producción. No hay que vaciar las colas.

### 14.3 Comprobar

```bash
# Debe decir 0029_ipuf_balance
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# Deben salir tres reglas activas pendientes de revisión
$DC exec postgres psql -U aquality_app -d aquality -c "SELECT code, max_value, unit, confirmation_status, is_active
  FROM audit_rules WHERE code IN ('IANC_TECNICO_CRITICO', 'IANC_TECNICO_ELEVADO', 'PERDIDAS_REALES_TECNICO')
  ORDER BY code"
# grafana_bi debe poder leer networks.is_demo, pero no SELECT * FROM networks
$DC exec postgres psql -U aquality_app -d aquality -Atc \
  "SELECT has_column_privilege('grafana_bi', 'networks', 'is_demo', 'SELECT'),
          has_column_privilege('grafana_bi', 'networks', 'population', 'SELECT')"
```

Debe responder `t|f`. En la pantalla, abra `/water-balance` (aviso de fórmula pendiente del IPUF y umbral leído desde la API),
`/nhits` (métricas de validación) y `/stumpy` (pestaña «Caudal nocturno»).

### 14.4 Volver a la versión anterior

Primero la migración, con el código nuevo todavía instalado, y después el código:

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0028_roughness_calibration
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden** las filas de `ipuf_balances` y las tres reglas técnicas (con cualquier cambio que hubiera hecho el ingeniero).
`aq_grant_bi()` y `mv_network_nrw_daily` vuelven exactamente a la versión de `0025_bi_views` (se revoca `networks.is_demo` a `grafana_bi`). Los datos de
migraciones anteriores no cambian. Si necesita conservar los agregados IPUF, haga un respaldo antes.

# E2a: registro encadenado de agentes y catálogo de herramientas

## 15. Actualizar a E2a

### 15.1 Qué cambia y qué no

- **No se conecta ningún modelo de lenguaje ni cambia el frontend.** Tampoco se añade ninguna librería ni variable nueva en `.env`, y el tamaño de la imagen `api` no crece por dependencias nuevas.
- **Registro encadenado de agentes (`agent_ledger` y `agent_ledger_heads`):** cada evento de herramientas o agentes queda enlazado con SHA-256 por organización (`chain_position` sin huecos, `previous_fingerprint` y `row_fingerprint` fijados por el disparador `agent_ledger_chain()`). Solo se guardan huellas de preguntas, entradas y salidas — nunca textos libres — porque la tabla es de solo inserción (`UPDATE`, `DELETE` y `TRUNCATE` fallan incluso para el dueño).
- **Aislamiento y permisos en cada arranque:** `agent_ledger` queda con `SELECT` e `INSERT` bajo RLS por organización (`aq_isolation` y `aq_system`). `agent_ledger_heads` queda cerrada para toda la aplicación (`aquality_rls` y `aquality_system`); la verificación en modo sistema lee las cabezas solo mediante la función `SECURITY DEFINER` `aq_agent_ledger_heads()`. `aq_rls_permissions` admite arreglos de permisos vacíos para que `aq_grant_rls()` conserve ese cierre en cada arranque.
- **Catálogo de 11 herramientas + `task_status` (`src/api/services/tools/`):** contratos estrictos Pydantic v2 (`extra="forbid"`, tope de 64 KB, procedencia obligatoria, tres capas contra datos personales y escritura falla cerrada en `agent_ledger`). Todas son de solo lectura y nunca escriben datos del negocio ni tocan `red_activa.inp` ni SCADA/OT.
- **Dos tareas Celery nuevas de solo lectura (`src/api/tasks/tool_tasks.py`):** `simulate_network` (cola `simulation_interactive`) y `compute_confidence_band` (cola `simulation_batch`). Se ejecutan en los *workers* que ya existen, sin crear colas ni servicios nuevos.
- **Límite documentado del encadenado:** sin un ancla externa guardada fuera de la base (por ejemplo en almacenamiento inmutable con Object Lock o copia fuera del servidor), un superusuario con control total de PostgreSQL podría reescribir toda la cadena desde la posición 1 sin que la verificación local lo note. El verificador `scripts.verify_agent_ledger` ya soporta `--save-anchor` y `--anchor`; la exportación diaria automática queda para una fase posterior.
- **Migración:** `0030_agent_ledger`. No modifica ni borra ninguna fila de tablas anteriores.

### 15.2 Pasos

Los mismos de la sección 11.2: respaldo con la versión instalada, código e imágenes nuevas, detener lo que usa la base, arrancar (`init` aplica `0030_agent_ledger` y vuelve a aplicar `prepare_rls`) y correr el humo de producción. No hay que vaciar las colas ni cambiar el `.env`.

### 15.3 Comprobar

```bash
# Debe decir 0030_agent_ledger
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# Verificar la cadena de punta a punta (debe responder OK y salir con código 0)
$DC run --rm --no-deps api python -m scripts.verify_agent_ledger
# Confirmar que agent_ledger_heads queda cerrada para la aplicación (debe responder f|f)
$DC exec postgres psql -U aquality_app -d aquality -Atc \
  "SELECT has_table_privilege('aquality_rls', 'agent_ledger_heads', 'SELECT'),
          has_table_privilege('aquality_system', 'agent_ledger_heads', 'SELECT')"
```

Opcionalmente, guarde un ancla externa fuera del servidor de base de datos:

```bash
$DC run --rm --no-deps api python -m scripts.verify_agent_ledger --save-anchor /tmp/ancla_reg.json
```

### 15.4 Volver a la versión anterior

Primero la migración, con el código nuevo todavía instalado, y después el código:

```bash
$DC stop $($DC ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0029_ipuf_balance
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden** todas las filas de `agent_ledger` y `agent_ledger_heads`, junto con sus disparadores y funciones de verificación. `aq_rls_permissions` y `aq_grant_rls()` vuelven exactamente a la versión de `0025a_app_role`. Todos los datos de `0029_ipuf_balance` y migraciones anteriores permanecen intactos. Si necesita conservar el historial de eventos de agentes, haga un respaldo antes de devolver la migración.

# E3a: motor del asistente, apagado

## 16. Actualizar a E3a

### 16.1 Qué cambia y qué no

- **El asistente queda apagado** (`ASSISTANT_ENABLED=false`): sus rutas responden 503 y no arranca ningún contenedor nuevo. No hay pantalla ni modelo de lenguaje todavía.
- **Cuatro tablas nuevas** (`assistant_settings`, `assistant_sessions`, `assistant_messages`, `assistant_approvals`), todas con RLS. No cambia ninguna fila de las tablas anteriores ni de `agent_ledger`.
- **Cola `agents`** con su worker `worker-agents`, en el perfil `assistant`.
- **Las cuentas de servicio de `/mcp/` funcionan igual**, con las mismas claves y alcances.
- **Una tarea programada nueva** (`purge_assistant`, cada hora en `worker-general`), que borra las sesiones vencidas.
- Variables nuevas, todas opcionales: las `ASSISTANT_*` de `.env.example`. Cómo encenderlo y cómo se borra el texto: [`ASISTENTE.md`](ASISTENTE.md).

### 16.2 Pasos

Los mismos de la sección 11.2. El `init` aplica `0031_assistant`. No hay que vaciar las colas ni cambiar el `.env`.

### 16.3 Comprobar

```bash
# Debe decir 0031_assistant
$DC exec postgres psql -U aquality_app -d aquality -Atc "SELECT version_num FROM alembic_version"
# La bitácora de agentes sigue íntegra (código 0)
$DC run --rm --no-deps api python -m scripts.verify_agent_ledger
```

### 16.4 Volver a la versión anterior

```bash
$DC --profile assistant stop $($DC --profile assistant ps --services | grep -vxE 'postgres|redis|almacen')
$DC run --rm --no-deps init alembic downgrade 0030_agent_ledger
git checkout <versión anterior> && $DC build && $DC up -d
```

**Se pierden** las sesiones, preguntas, respuestas y aprobaciones del asistente. `agent_ledger` queda intacta.
