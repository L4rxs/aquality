# 📊 Auditoría Técnica — BlueMetrics v7.0
## 🎯 Resumen Ejecutivo

BlueMetrics v7.0 evidencia una evolución funcional significativa: FastAPI expone módulos de red, autenticación, calibración, escenarios, IA, balance, calidad, reportes y telemetría; PostgreSQL/PostGIS contiene un modelo hidráulico con geometrías e índices; Celery+Redis separa parcialmente tareas generales y simulaciones WNTR; y el dominio hidráulico está representado mediante EPANET/WNTR, calibración por facturación, análisis IANC, calidad de agua, STUMPY, N-HiTS y fusión sensor-gemelo.

La auditoría cruzó `README.md`, `ESTADO_ACTUAL_PROYECTO.md` y la estructura real del repositorio. El documento `BlueMetrics_Guia_Construccion_v2.0.docx` no fue localizado en el árbol del proyecto durante la inspección, por lo que no pudo ser usado como evidencia directa. Esta ausencia debe tratarse como contexto faltante, no como conformidad.

El estado actual es apto como MVP técnico avanzado, pero no está listo para una Fase 8 orientada a optimización de intervenciones en producción municipal sin corregir brechas críticas de seguridad, consistencia transaccional, aislamiento de tareas WNTR, observabilidad y gobierno de datos. Los riesgos más relevantes están en endpoints heredados sin RBAC, `CORSMiddleware` permisivo en `src/api/main.py`, secretos/defaults operativos en `.env.example` y `docker-compose.yml`, mezcla de `psycopg2` y SQLAlchemy, tareas largas ejecutadas con `FastAPI BackgroundTasks`, agregación de telemetría no idempotente, y reportes regulatorios todavía demasiado básicos para SSPD/CRA.

No se ejecutó la suite `pytest` durante esta auditoría para evitar alterar base de datos, backups `.inp`, artefactos IA o estado operativo. La evaluación de testing se basa en lectura de `tests/`, `README.md`, `ESTADO_ACTUAL_PROYECTO.md` y patrones del código.

## ✅ Fortalezas Validadas

- Separación funcional amplia: `src/api/routers/` cubre autenticación, red, calibración, escenarios, KPIs, balance, calidad, reportes y telemetría; `src/api/tasks/` concentra procesos batch y WNTR; `sql/` contiene migraciones por fase.
- Uso correcto de WNTR 1.x en puntos críticos: `src/epanet/simulator.py` usa `wntr.sim.EpanetSimulator`; `src/api/tasks/calibration.py` y `src/api/tasks/scenarios.py` usan `wntr.epanet.InpFile().write(...)`, evitando APIs obsoletas.
- Calibración hidráulica con defensas de dominio: `src/api/tasks/calibration.py` crea backup `.inp`, limita factores de demanda a `[0.3, 3.0]`, usa `demand_timeseries_list[0].base_value` y valida MAE contra históricos.
- Modelo PostGIS con geometría e índices base: `sql/schema.sql` define `geom` en `nodos` y `tuberias`, índices GIST y tablas de simulación; `sql/006_fix_nodos_scope_por_municipio.sql` corrige el alcance compuesto `(municipio_id, id)` para nodos.
- Celery tiene separación inicial de cargas: `docker-compose.yml` define `celery-general` con concurrencia 4 y `celery-sim` con concurrencia 1 para WNTR; `src/core/celery_app.py` enruta simulación y calidad a `simulacion`.
- Telemetría incorpora validación física: `src/api/routers/telemetria.py` marca lecturas fuera de rango como `calidad_dato='fuera_rango'` sin perder trazabilidad.
- Agregación sensor-gemelo usa primitives modernas: `src/api/tasks/telemetry_tasks.py` usa `date_bin('5 minutes', ...)` y `LEFT JOIN LATERAL` para comparar contra simulaciones recientes.
- Las consultas SQL revisadas usan en general parámetros enlazados con `text()` o placeholders de `psycopg2`, reduciendo riesgo de inyección directa en módulos como `src/api/core/security.py`, `src/api/routers/red.py`, `src/api/routers/telemetria.py` y `src/db_helpers/municipios.py`.
- Hay pruebas por fase en `tests/test_calibracion.py`, `tests/test_escenarios.py`, `tests/test_ia.py`, `tests/test_fase6.py` y `tests/test_fase7.py`, alineadas con los conteos reportados en `README.md` y `ESTADO_ACTUAL_PROYECTO.md`.

## 🚨 Hallazgos Críticos (Pre-Fase 8)

1. Superficie API expuesta sin autorización uniforme. `src/api/routers/red.py` declara endpoints públicos para `/api/v1/red/nodos`, `/api/v1/red/tuberias` y `/api/v1/red/estadisticas`; `src/api/routers/alertas.py` mantiene `GET /alertas` y `GET /alertas/{id}` sin autenticación; `src/api/routers/municipios.py` permite `POST /api/v1/municipios/` sin RBAC; `src/api/routers/simulaciones.py` permite disparar simulaciones con `POST /api/v1/municipios/{municipio_id}/simulate` sin `get_current_user` ni `require_role`. Para acueductos municipales, esto expone topología, estado operativo y ejecución de cargas costosas.

2. CORS permisivo incompatible con producción. `src/api/main.py` configura `allow_origins=["*"]`, `allow_credentials=True`, `allow_methods=["*"]` y `allow_headers=["*"]`. Aunque sea cómodo en desarrollo, combinado con JWT Bearer y endpoints operativos amplía innecesariamente la superficie de abuso desde navegadores.

3. Gestión de secretos y defaults débiles. `.env.example` y `docker-compose.yml` contienen credenciales por defecto para PostgreSQL; los tests (`tests/conftest.py`, `tests/test_fase6.py`, `tests/test_fase7.py`, `tests/test_ia.py`) dependen de credenciales administrativas conocidas como `admin123` o el password de ejemplo. `.env` no aparece versionado según `git ls-files`, pero existe localmente con credenciales reales y `SECRET_KEY`; el riesgo operativo es que los defaults se conviertan en configuración de despliegue.

4. Tareas hidráulicas largas se ejecutan dentro del proceso FastAPI. `src/api/routers/calibration.py`, `src/api/routers/scenarios.py` y `src/api/routers/reportes.py` usan `BackgroundTasks` para `run_calibration_pipeline`, `run_scenario_simulation` y `generar_pdf_semanal`. Esto evita el broker Celery, no respeta la cola `simulacion`, no aprovecha `celery-sim` con concurrencia 1 y puede bloquear o degradar workers Uvicorn durante simulaciones WNTR, escritura de `.inp` o generación PDF.

5. Riesgo de carrera sobre archivos `.inp`. `src/api/tasks/calibration.py` modifica el `.inp` activo del municipio después de crear backup; `src/tasks/simulation_tasks.py` puede lanzar simulaciones periódicas; `src/api/tasks/scenarios.py` lee el modelo base. No se observan locks por municipio, versión de modelo, checksum ni coordinación entre calibración, simulación horaria y escenarios. Una calibración concurrente puede afectar simulaciones o escenarios en curso.

6. Persistencia de telemetría no idempotente. `src/api/tasks/telemetry_tasks.py` inserta en `telemetria_promedios` ventanas de los últimos 10 minutos cada 5 minutos sin `UNIQUE` lógico ni `ON CONFLICT`. `sql/008_telemetria.sql` no define restricción única por `(municipio_id, nodo_id, tipo_sensor, ventana_inicio)`. El resultado probable es duplicación de promedios y alertas repetidas.

7. Fusión sensor-gemelo inconsistente. La tarea `src/api/tasks/telemetry_tasks.py` usa `LEFT JOIN LATERAL` con la última simulación por nodo, pero el endpoint `src/api/routers/telemetria.py` hace `LEFT JOIN resultados_simulacion` sin seleccionar la simulación temporalmente más cercana ni limitar por timestamp. Esto puede devolver múltiples filas por ventana o un `simulado` no correspondiente a la ventana medida.

8. Modelo de datos de telemetría sin integridad referencial. `sql/008_telemetria.sql` define `telemetria_raw` y `telemetria_promedios` con `municipio_id` y `nodo_id` obligatorios, pero sin FK compuesta hacia `nodos(municipio_id, id)` ni FK a `municipios`. Esto permite lecturas huérfanas, nodos inexistentes y contaminación entre municipios.

9. Inconsistencia de catálogo de alertas. `sql/008_telemetria.sql` agrega severidad `alta` y tipo `desviacion_telemetria`, pero `src/api/routers/alertas.py` valida `tipo` sin incluir `desviacion_telemetria` y valida severidad solo como `info`, `warning`, `critical`. Además, el esquema base `sql/schema.sql` y varios módulos siguen usando `critical/warning`. Esta divergencia rompe uniformidad de API, dashboards y reglas de atención.

10. Capa de datos duplicada y acoplada. Conviven `src/api/core/database.py` con SQLAlchemy, `src/core/database.py` con `psycopg2`, `src/db/database.py`, y `src/db_helpers/`. Routers heredados como `src/api/routers/municipios.py`, `src/api/routers/nodos.py` y `src/api/routers/simulaciones.py` inyectan `get_db` pero luego ignoran esa sesión y llaman helpers que abren conexiones propias. Esto dificulta pooling, trazabilidad, transacciones y testing.

11. Infraestructura Docker no endurecida. `Dockerfile` ejecuta `uvicorn` con `--reload` y corre como root; `docker-compose.yml` monta todo el repositorio en `/app`, expone PostgreSQL, Redis, API y Grafana en host, no define límites CPU/memoria, no configura rotación de logs y solo PostgreSQL tiene `healthcheck`. `redis`, `app`, `celery-general`, `celery-sim`, `celery-beat` y `grafana` carecen de healthchecks propios.

12. Observabilidad insuficiente para operación 24/7. `/health` en `src/api/main.py` devuelve estado estático y no verifica PostgreSQL, Redis, Celery Beat, cola `simulacion`, latencia DB ni frescura de última simulación/telemetría. Los logs son texto estándar con `logging`, sin correlación request-id/task-id, sin métricas Prometheus, sin trazabilidad de tareas Celery ni auditoría por evento operacional.

13. Reportes SSPD/CRA todavía son informativos, no regulatorios. `src/api/tasks/report_tasks.py` genera un PDF con IANC promedio y cloro promedio, pero no evidencia estructura oficial, anexos, responsable, metodología, trazabilidad de datos, series temporales, límites CRA/SSPD, cumplimiento por municipio/sector ni firma/versionado documental. Para producción regulada en Colombia, este módulo es un stub funcional.

## ⚠️ Recomendaciones Priorizadas (🔴 Alta / 🟡 Media / 🟢 Baja)

- 🔴 Unificar RBAC en toda la API. Proteger endpoints de red, municipios, simulaciones y alertas con roles explícitos, manteniendo solo `/health` y `/api/v1/auth/login` como públicos. Priorizar `src/api/routers/simulaciones.py`, `src/api/routers/municipios.py`, `src/api/routers/alertas.py` y `src/api/routers/red.py`.
- 🔴 Cerrar CORS para producción. Sustituir la política global de `src/api/main.py` por orígenes controlados desde configuración y separar perfiles desarrollo/producción.
- 🔴 Mover calibración, escenarios y reportes a Celery. Enrutar WNTR a `simulacion` y PDF/reportes a `general`, persistiendo `task_id`, estado, error y timestamps. Esto aplica a `src/api/routers/calibration.py`, `src/api/routers/scenarios.py` y `src/api/routers/reportes.py`.
- 🔴 Implementar control de concurrencia por municipio/modelo. Antes de Fase 8, bloquear o versionar `.inp` activos durante calibración, simulación y escenarios. La decisión debe reflejarse en `src/api/tasks/calibration.py`, `src/tasks/simulation_tasks.py`, `src/api/tasks/scenarios.py` y estructura de `epanet/modelos/`.
- 🔴 Hacer idempotente la telemetría. Definir llave lógica para promedios, evitar duplicados por ventana y deduplicar alertas `desviacion_telemetria` por municipio/nodo/ventana/tipo. Revisar `sql/008_telemetria.sql` y `src/api/tasks/telemetry_tasks.py`.
- 🔴 Endurecer secretos y despliegue. Remover credenciales reales de entornos compartidos, rotar `SECRET_KEY`, eliminar passwords administrativos por defecto, exigir variables obligatorias sin fallback inseguro y separar `.env` local de configuración productiva.
- 🟡 Consolidar la capa de datos. Reducir gradualmente la mezcla SQLAlchemy/`psycopg2` y evitar routers que inyectan una sesión pero usan helpers externos. Priorizar rutas heredadas en `src/api/routers/municipios.py`, `src/api/routers/nodos.py`, `src/api/routers/simulaciones.py` y helpers en `src/db_helpers/`.
- 🟡 Mejorar integridad referencial. Añadir FKs compuestas a telemetría, revisar joins sin `municipio_id` en `src/api/routers/red.py`, `src/db_helpers/simulaciones.py` y `src/db_helpers/nodos.py`, y alinear constraints de `alertas`.
- 🟡 Robustecer IA operacional. Versionar modelos N-HiTS, hacer cargas atómicas en `src/api/routers/kpis.py`, evitar borrado no atómico en `src/api/tasks/ai_tasks.py`, registrar métricas de entrenamiento y validar umbrales STUMPY contra datos reales.
- 🟡 Reforzar observabilidad. Expandir `/health`, agregar métricas de colas Celery, duración WNTR, número de ventanas telemétricas, frescura de simulación, tasa de alertas, errores por módulo y trazas de tarea.
- 🟡 Aislar testing. Crear base de datos de prueba efímera, fixtures independientes de passwords reales, mocks de WNTR/NeuralForecast donde aplique y pruebas de concurrencia para calibración/simulación/telemetría.
- 🟢 Normalizar estilo e imports. El código mezcla comentarios extensos, emojis en logs, funciones legacy y módulos nuevos; conviene aplicar una política de linting, formateo, typing y estructura por capa.
- 🟢 Documentar Runbooks. Agregar procedimientos de rotación de credenciales, restauración de `.inp`, limpieza de telemetría, respuesta a desviaciones, caída de Redis/Celery y regeneración de reportes regulatorios.

## 🏗️ Arquitectura & Estructura

La arquitectura documentada en `README.md` coincide parcialmente con el repositorio: FastAPI vive en `src/api/main.py`, routers en `src/api/routers/`, tareas Celery en `src/api/tasks/` y `src/tasks/`, configuración en `src/core/`, modelos EPANET en `epanet/modelos/`, migraciones SQL en `sql/`, y dashboards en `grafana/`. La separación por fases es clara y facilita auditoría funcional.

El principal problema arquitectónico es la convivencia de dos generaciones de acceso a datos. `src/api/core/database.py` define SQLAlchemy con pool; `src/core/database.py` abre conexiones `psycopg2`; `src/db/database.py` usa otra variante; `src/db_helpers/` contiene funciones legacy. Esto rompe la regla local documentada en `src/api/deps.py` de usar `get_db()` en routers y genera acoplamiento implícito entre API, helpers y scripts.

Los routers nuevos están más alineados con FastAPI moderno: `src/api/routers/calibration.py`, `src/api/routers/scenarios.py`, `src/api/routers/kpis.py`, `src/api/routers/balance.py`, `src/api/routers/calidad.py`, `src/api/routers/reportes.py` y `src/api/routers/telemetria.py` usan Pydantic, `Depends` y SQLAlchemy `text()`. Los routers heredados (`municipios.py`, `nodos.py`, `simulaciones.py`) conservan anotaciones de `psycopg2.extensions.cursor`, ignoran la sesión inyectada y delegan en helpers externos.

La división Celery es conceptualmente correcta, pero incompleta. `src/core/celery_app.py` centraliza Beat y colas; `docker-compose.yml` define un worker dedicado WNTR con `--queues=simulacion --concurrency=1`. Sin embargo, escenarios y calibración se disparan desde FastAPI BackgroundTasks, no desde Celery, pese a usar WNTR y manipular modelos.

El patrón de dominio hidráulico existe, pero falta un concepto explícito de “versión de modelo hidráulico”. Actualmente el `.inp` activo en `epanet/modelos/{municipio}/red_activa.inp` es fuente viva para simulaciones, escenarios y calibraciones. Para Fase 8, donde las decisiones de inversión dependen de comparaciones reproducibles, se requiere trazabilidad de versión, calibración, fecha, parámetros y municipio.

## ⚡ Rendimiento & Escalabilidad

PostgreSQL/PostGIS tiene una base razonable: `sql/schema.sql` define índices GIST para geometrías e índices temporales para simulaciones; `sql/008_telemetria.sql` agrega índices por municipio/nodo/timestamp. No obstante, varias consultas no explotan completamente la clave compuesta por municipio. En `src/api/routers/red.py`, el detalle de nodo usa `LEFT JOIN LATERAL` contra `resultados_simulacion` filtrando solo por `nodo_id`; en redes multi-municipio, esto puede tomar la presión de otro municipio si se repite el identificador EPANET.

La telemetría es el punto de mayor riesgo de crecimiento. `telemetria_raw` puede crecer rápidamente con sensores cada minuto o segundos; la tarea `limpiar_telemetria_raw` elimina datos mayores a 7 días, pero no hay particionamiento por fecha ni estrategia BRIN/particiones. `telemetria_promedios` promete retención de 2 años, pero no tiene constraint único ni partición; la agregación cada 5 minutos puede duplicar registros y elevar costos de consulta.

WNTR se controla parcialmente con `celery-sim` de concurrencia 1, pero ese control se rompe con `BackgroundTasks`. Calibración (`src/api/tasks/calibration.py`) simula y escribe `.inp`; escenarios (`src/api/tasks/scenarios.py`) simula modelo base y modificado; calidad (`src/api/tasks/quality_tasks.py`) ejecuta dos simulaciones WNTR. Estas cargas deben gestionarse como recursos escasos y no como tareas indistintas.

N-HiTS y STUMPY están funcionalmente integrados, pero su escalabilidad es incierta. `src/api/tasks/ai_tasks.py` carga todo `resultados_simulacion` para entrenamiento, filtra nodos con 336 registros y ejecuta `max_steps=1000`; con la configuración global de `src/core/celery_app.py` de 300 segundos, el entrenamiento puede fallar en redes grandes. STUMPY analiza por nodo los últimos 7 días; sin límites por municipio, muestreo o control de cardinalidad, puede volverse costoso.

La paginación existe en `src/api/routers/red.py`, `src/api/routers/alertas.py`, `src/api/routers/calibration.py` y `src/api/routers/scenarios.py`. Falta paginación o filtros robustos en endpoints heredados como `src/api/routers/nodos.py` y en algunos historiales/reportes, además de filtros por municipio obligatorios para reducir escaneos.

## 🔐 Seguridad & Confiabilidad

La autenticación JWT está bien encaminada en `src/api/core/security.py`: `SECRET_KEY` viene del entorno, los tokens expiran, se verifica usuario activo y `require_role()` consulta el rol en base de datos. El uso de consultas parametrizadas en autenticación reduce riesgo de SQL injection.

La aplicación, sin embargo, no aplica seguridad de forma uniforme. Los endpoints legacy y varios GET operativos permanecen públicos o con protección parcial. La exposición de `/api/v1/red/*` puede revelar topología de nodos/tuberías; `/api/v1/municipios/` puede permitir cambios no autorizados; `/api/v1/municipios/{municipio_id}/simulate` puede disparar cómputo intensivo; y `/api/v1/alertas` permite consultar eventos operativos.

La política de secretos debe endurecerse. Aunque `.env` no aparece versionado, `.env.example`, `docker-compose.yml` y tests normalizan credenciales de ejemplo que podrían terminar en ambientes productivos. Además, `Dockerfile` corre como root y con `--reload`, lo que no corresponde a una imagen de producción.

La confiabilidad transaccional es desigual. Hay commits explícitos y rollbacks en muchos puntos, pero `src/api/tasks/calibration.py` hace commits parciales durante agregación antes de validar WNTR; si luego falla, queda trazabilidad parcial. `src/epanet/simulator.py` inserta resultados con `ON CONFLICT DO NOTHING`, útil para idempotencia, pero puede ocultar intentos de simulación duplicados sin reportar diferencia. `src/api/tasks/telemetry_tasks.py` no deduplica promedios ni alertas.

La descarga de reportes en `src/api/routers/reportes.py` usa `FileResponse` con ruta almacenada en base de datos. Aunque `reporte_id` es numérico y la ruta proviene de `reportes_generados`, falta validación de que el archivo esté dentro de `/app/reportes`, pertenezca al municipio autorizado y no apunte a rutas externas por corrupción de datos.

## 🧪 Testing & Observabilidad

La suite descrita por `README.md` y `ESTADO_ACTUAL_PROYECTO.md` reporta 104 pruebas distribuidas por fases. La lectura de `tests/` confirma cobertura de autenticación, validación CSV, escenarios, IA, balance/calidad/reportes y telemetría. Es una fortaleza para evitar regresiones de MVP.

La limitación principal es que los tests parecen depender de una base viva y de credenciales administrativas conocidas. `tests/conftest.py` intenta login con `admin/admin123`; `tests/test_fase6.py` y `tests/test_fase7.py` tienen fallback a passwords de ejemplo; algunas pruebas usan `pytest.skip` cuando no hay datos o backups. Esto reduce reproducibilidad CI y puede ocultar fallos en entornos limpios.

`TestClient` ejecuta `BackgroundTasks` de manera síncrona en pruebas, como se documenta en `tests/test_calibracion.py` y `tests/test_escenarios.py`. Esto valida lógica local, pero no reproduce colas Celery, concurrencia real, timeouts, retries, serialización JSON de tareas ni fallos de Redis/worker.

No se observan métricas operativas formales. `src/api/main.py` tiene `/health` estático; `src/core/celery_app.py` configura `task_track_started`, pero no hay endpoints de estado de tareas, correlación de `task_id` por operación, dashboards de cola, trazas, métricas Prometheus ni alertas de infraestructura. Para un acueducto municipal, faltan señales de “simulación atrasada”, “telemetría sin ingresar”, “worker caído”, “Redis no disponible” y “modelo IA vencido”.

Los logs son abundantes, pero no estructurados. Módulos como `src/api/tasks/calibration.py`, `src/api/tasks/scenarios.py`, `src/api/tasks/quality_tasks.py` y `src/epanet/simulator.py` registran pasos útiles, pero sin campos consistentes por municipio, nodo, escenario, calibración, task_id, usuario y request_id. Esto complica auditoría post-incidente.

## 🗺️ Hoja de Ruta de Mejoras (Priorizada)

1. Cierre Pre-Fase 8 de seguridad API: RBAC uniforme, CORS por entorno, revisión de endpoints públicos y rotación de credenciales/defaults.

2. Estabilización de ejecución asíncrona: migrar calibración, escenarios y reportes a Celery; persistir estado y `task_id`; forzar cola `simulacion` para toda tarea WNTR; definir timeouts por tipo de tarea.

3. Gobierno de modelos hidráulicos: versionar `.inp` por municipio, registrar checksum, calibración origen, usuario, fecha y estado; evitar escrituras concurrentes con locks o workflow de promoción de modelo.

4. Corrección de telemetría productiva: FKs compuestas, unicidad por ventana, agregación idempotente, deduplicación de alertas, particionamiento o estrategia temporal, y fusión por timestamp más cercano con tolerancia explícita.

5. Consolidación de datos y queries: retirar progresivamente helpers legacy, unificar SQLAlchemy o definir fronteras claras para scripts, corregir joins sin `municipio_id` y revisar índices para patrones reales de Grafana/API.

6. Observabilidad operacional: healthchecks reales en API/Redis/Celery/Grafana, métricas de colas y WNTR, logs estructurados, correlación de tareas, endpoint de estado por operación y alertas de frescura de datos.

7. Testing reproducible: base efímera de pruebas, datos mínimos seed, fixtures sin secretos reales, pruebas de Celery con broker controlado, pruebas de concurrencia por municipio y validación de migraciones SQL.

8. Endurecimiento Docker/DevOps: remover `--reload` en producción, usuario no root, límites de recursos, rotación de logs, healthchecks por servicio, redes menos expuestas y perfiles separados desarrollo/producción.

9. Maduración hidráulica y regulatoria: formalizar umbrales CRA/SSPD, reportes con metodología y trazabilidad, calibración con métricas por sector/nodo, validación de sensores SCADA por calidad, y análisis de incertidumbre antes de optimización costo-beneficio.

10. Preparación Fase 8: definir modelo de intervenciones, costos unitarios, restricciones hidráulicas, KPIs de beneficio, escenarios reproducibles, comparación contra baseline versionado y criterios de aceptación operacional para municipios de Córdoba/Colombia.
