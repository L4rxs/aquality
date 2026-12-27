# 0016 — Organizaciones y aislamiento con Row-Level Security de PostgreSQL

**Contexto.** Hasta F27b la plataforma no tenía clientes: todas las redes, usuarios,
documentos y objetos eran de la misma instalación, y solo un endpoint (`reportes.py`)
revisaba, de forma opcional, la red del usuario. F13 pide aislar a cada operador (empresa,
municipio o consultora) con el **mismo código** para los dos modos de despliegue (ADR 0006):
en una instalación propia hay una sola organización y el aislamiento es transparente; en
la nube varias organizaciones comparten la base.

Filtrar en cada consulta (`WHERE organizacion_id = …`) depende de que nadie lo olvide, y
la plataforma tiene cientos de consultas SQL a mano (ADR 0010), tareas de Celery y teselas
de Martin.

**Decisión.**

- **Modelo.**
  - Tabla `organizaciones` (`codigo`, `nombre`, `nit`, `inicial`, `activa`).
  - `redes.organizacion_id`: cada red pertenece a una organización.
  - Cada usuario pertenece a una organización. Con filas en `usuarios_redes`, el usuario
    queda limitado a esas redes; sin filas, ve todas las de su organización.
  - Las tablas que cuelgan de una red se aíslan por su `red_id`. Las tablas con datos de la
    organización que no siempre tienen red (usuarios, perfiles, documentos firmados, avales,
    auditorías, alertas, tareas, importaciones, reportes, escenarios, bitácora…) llevan
    `organizacion_id`. Al insertar, un disparador lo completa: con la organización del
    contexto, la de la fila padre o, en una instalación con una sola organización, esa.
  - **Nombres de red (D-F11-4).** El nombre visible es único dentro de cada organización,
    sin distinguir mayúsculas ni espacios en los extremos (índice
    `uq_redes_organizacion_nombre`). Dos organizaciones pueden tener una red con el mismo
    nombre.
  - **Código de red: único en toda la plataforma (desvío del alcance escrito de F13, que
    decía "por organización").** El código es el identificador técnico de las rutas
    locales, las cachés, los argumentos de las tareas y las búsquedas de las tareas
    programadas, que corren sin organización. Un código repetido entre organizaciones
    volvería ambiguas esas búsquedas. El código se deriva del nombre con transliteración y,
    si ya existe (en cualquier organización), lleva un sufijo `_2`, `_3`… La función
    `aq_codigos_red_ocupados(prefijo)` solo devuelve códigos, nunca nombres ni
    organizaciones. El usuario nunca escribe el código: el nombre sí se repite entre
    organizaciones.
- **Row-Level Security.**
  - Rol `aquality_rls` (`NOLOGIN`, sin `BYPASSRLS`), del que es miembro el usuario de la
    aplicación.
  - Una política `aq_aislamiento` por tabla:
    - tablas con red: `red_id = ANY(aq_redes_visibles())`;
    - tablas con organización: `organizacion_id = aq_org_actual()`, y la red si la tiene.
  - Las funciones auxiliares son `SECURITY DEFINER`, y el arreglo de redes se calcula una
    vez por consulta (*initplan*).
  - Las particiones (ADR 0013) no se pueden consultar directamente: la política vive en el
    padre y la partición tiene RLS sin políticas.
  - Las vistas usan `security_invoker`.
  - `organizaciones` es de solo lectura para el rol.
  - Una prueba transversal (`tests/test_f13_organizations.py`) falla si una tabla nueva
    con `red_id` u `organizacion_id` no tiene RLS.
- **Contexto por transacción** (`api.core.rls`). Al empezar cada transacción, el evento
  `begin` del *engine* ejecuta `set_config(..., true)`. El valor es local a la transacción,
  así que nunca pasa a la siguiente petición que reutilice la conexión del *pool*. Hay tres
  modos:
  - *organización*: `role = aquality_rls`, `app.organizacion_id` y `app.usuario_id`;
  - *sistema*: el dueño del esquema, que no está sujeto a RLS. Se usa para el `init`, las
    migraciones, las tareas programadas que recorren todas las organizaciones y las
    búsquedas previas a conocer la organización: login, sesión, verificación pública por
    QR y enlace de un plan de visita. Esas búsquedas devuelven solo el registro pedido;
  - *cerrado*: el rol sin organización (cero filas). Es el modo por defecto de la API y de
    los workers: un camino que olvide fijar el contexto falla cerrado.
- **Dónde se fija el contexto.**
  - **API:** `get_current_user` fija el contexto con la organización del usuario; un
    usuario de una organización inactiva recibe 401.
  - **Celery:** `before_task_publish` copia el contexto a las cabeceras de la tarea, y
    `TareaRastreada` lo restaura en el worker. Las tareas del *beat* (`TAREAS_SISTEMA`)
    corren en modo sistema.
  - **Redis de Celery:** no sabe de organizaciones, así que `/tareas/{id}` solo consulta
    el resultado guardado en Redis si el registro de la tarea es visible.
- **Martin** (hasta `E0b`; desde entonces las teselas las sirve la API en el contexto del usuario,
  [ADR 0019](0019-teselas-por-la-api.md)). No puede fijar la organización de cada petición. Por eso:
  - Caddy pregunta antes a `/api/v1/auth/teselas` (`forward_auth`) con la URI original,
    y la API solo deja pasar `mvt_red_nodos` y `mvt_red_tuberias` con `red=<id>` de una
    red visible para el usuario, u `org=<id>` de su organización (si el usuario no tiene
    lista de redes);
  - las vistas de todas las redes (`mvt_nodos`, `mvt_tuberias`) salen de la configuración
    de Martin;
  - Martin sigue solo en la red interna de los contenedores.
- **Almacén de objetos (ADR 0015).**
  - Los objetos nuevos van bajo `org/<id>/…`, y los modelos en `org/<id>/modelos/<sha>.inp`.
  - Las claves anteriores a F13 no se mueven, porque las filas firmadas que las nombran no
    se pueden reescribir. Esas claves pertenecen a la organización inicial.
  - `documentos.comprobar_acceso` responde "no existe" a cualquier otra organización, sin
    decir que el objeto existe.
- **Migración de una instalación existente** (revisión `0016_organizaciones_rls`):
  - todo pasa a la organización 1, `inicial`, con el nombre de
    `ORGANIZACION_INICIAL_NOMBRE`;
  - los nombres repetidos se renombran con " (n)", y la vuelta atrás devuelve los
    originales;
  - los documentos firmados conservan su SHA-256, su huella, su identificador visible y su
    verificación pública: solo ganan `organizacion_id`;
  - el renombre `municipio` → `red` (revisión `0015_renombre_red`, ADR 0005) es anterior y
    también reversible.

**Consecuencias.**

- Un olvido falla cerrado: una consulta sin contexto no ve nada, en vez de verlo todo.
- **Grafana** consulta la base con su propio usuario de solo lectura y ve todas las
  organizaciones. Es una herramienta del operador de la instalación, no de los clientes.
  Separarla por organización queda para F21 (SaaS).
- `auditoria_reglas` (las reglas de la Resolución 0330) es un catálogo **global**, igual
  para todas las organizaciones. Editarlas en una instalación con varias organizaciones
  queda para F21.
- Los nombres de usuario siguen siendo únicos en toda la instalación, porque el login no
  pide organización.
- Los endpoints de alta y administración de organizaciones quedan para F21. En F13 la
  organización inicial se crea en la migración y las demás, en SQL por el operador.
- Una tabla nueva con datos de clientes necesita su política. La prueba transversal lo
  exige.
