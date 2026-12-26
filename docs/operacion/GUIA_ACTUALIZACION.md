# Guía de actualización — Aquality

Para una instalación que ya está en servicio. Una instalación nueva no necesita estos pasos.

| Versión instalada | Qué seguir |
|---|---|
| Anterior a E0i3 | Secciones 1 a 5 y, sin volver a actualizar, las secciones 6.1 y 6.3 |
| E0i3 | Sección 6 |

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
