# 0010 — Capa de datos única: SQLAlchemy 2 + psycopg 3

**Contexto.** Hasta F10a convivían dos accesos a PostgreSQL: el *engine* de SQLAlchemy
(API y tareas) y conexiones `psycopg2` directas en el simulador, el importador y
`src/db/database.py`. Eran dos *pools* y dos modelos de transacción; además había 9
`SessionLocal()` abiertos a mano en routers y 7 en servicios, y cada tarea de Celery
cerraba (o no) su sesión a su manera.

**Decisión.**
- Un solo *engine* (`api.core.database.engine`), creado con `api.core.conexion.crear_engine`
  sobre el driver **psycopg 3** (`postgresql+psycopg`). `DATABASE_URL` sigue en formato
  libpq (`postgresql://…`) porque también la usan `pg_dump` y los scripts; la traducción
  al dialecto se hace al crear el *engine*.
- Parámetros enlazados en el cliente (`psycopg.ClientCursor`), como el driver anterior:
  el SQL con `text()` reutiliza parámetros en contextos de tipos distintos y usa
  `:x IS NULL`, que con el enlace en el servidor fallan por inferencia de tipos.
- Cómo se obtiene una sesión: routers con `Depends(get_db)`; servicios la reciben como
  parámetro; tareas de Celery, comandos y procesos sin petición con el *context manager*
  `sesion_de_tarea()` (confirma al salir bien, revierte ante una excepción). `SessionLocal`
  solo se usa dentro de `api.core.database` (lo comprueba `tests/test_f10b_capa_datos.py`).
- Cargas masivas con `COPY … FROM STDIN (FORMAT BINARY)` (`api.core.copia`) sobre la
  conexión de la misma sesión: a una tabla temporal `ON COMMIT DROP` y un
  `INSERT … SELECT … ON CONFLICT` desde ella. Lo usan los resultados de simulación y la
  importación de redes.
- El importador separa la lectura (`ModeloRed`) de la persistencia: F25 conectará allí el
  servicio único de ingesta (codificación, unidades, CRS) y solo tendrá que informar el SRID.

**Consecuencias.** Una sola transacción por unidad de trabajo, también al importar o
simular desde una tarea. La importación de v9 baja de ~0,51 s a ~0,08 s y guardar 24 h de
resultados de v9 (38 208 filas) de ~1,4 s a ~0,9 s (medición en el registro de F10b del
plan). Sin cambios de esquema ni de configuración de despliegue.
