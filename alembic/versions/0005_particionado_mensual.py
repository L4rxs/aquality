# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F8: particionado mensual de las series de tiempo.

Convierte, **con sus datos**, tres tablas en tablas particionadas por rango
mensual con el particionado nativo de PostgreSQL (sin extensiones: igual en un
servidor propio, en Amazon RDS y en Azure Database for PostgreSQL – Flexible
Server; no se usa ``pg_partman`` ni ``pg_cron``):

- ``resultados_simulacion`` por ``timestamp``;
- ``telemetria_raw`` por ``timestamp``;
- ``mediciones_campo`` por ``fecha_hora`` (la hora de la lectura; la tabla no
  tiene columna ``timestamp``).

Por cada tabla: se renombra la original, se crea la particionada con las
mismas columnas (``LIKE``: tipos, valores por defecto, ``CHECK`` y
comentarios de columna), se crean las particiones de cada mes con datos más
la ventana del mes anterior a tres meses adelante y una partición por defecto
(red de seguridad: ninguna inserción falla por falta de partición), se copian
todas las filas, se comprueba que el número de filas y el ``id`` máximo
coinciden, se crean la clave primaria (``id`` + columna de partición, como
exige PostgreSQL), las únicas, los índices y las claves foráneas con los
mismos nombres, se conservan la secuencia (mismo valor: ningún ``id`` se
repite), el comentario de la tabla y los permisos, y se borra la original.
Las vistas que dependen de ellas (``vista_ultimos_resultados``,
``vista_nodos_criticos``, ``vista_resumen_municipio``…) se guardan, se borran
y se vuelven a crear con su misma definición, comentario y permisos.

Cambios de índices:

- ``resultados_simulacion`` tenía dos restricciones únicas idénticas sobre
  ``(municipio_id, nodo_id, timestamp)`` (hallazgo de F10b): queda solo
  ``uq_resultados_municipio_nodo_ts``. ``idx_resultados_municipio`` sobra (la
  única empieza por ``municipio_id`` y sirve a las claves foráneas).
- ``telemetria_raw``: el B-tree por tiempo ``idx_telem_raw_ts`` se reemplaza
  por un BRIN (``idx_telem_raw_ts_brin``): sus consultas son por rango de
  tiempo sobre datos que llegan en orden. En ``resultados_simulacion`` se
  conserva el B-tree por tiempo: ``MAX(timestamp)`` (``/health``, balance,
  mapa) lo necesita y un BRIN no lo resuelve (ver la medición de F8 en el plan).

Funciones de mantenimiento (las llama la tarea diaria
``api.tasks.particiones_tasks.mantener_particiones`` y el ``init``):

- ``aq_asegurar_particion_mes(tabla, mes)``: crea la partición del mes si no
  existe; si la partición por defecto tiene filas de ese mes, las mueve a la
  partición nueva antes de adjuntarla.
- ``aq_retener_particiones(tabla, meses)``: borra las particiones mensuales
  anteriores a la retención (y esas filas de la partición por defecto).

Los límites de cada mes son en UTC. Las revisiones solo avanzan: para volver
atrás se restaura un respaldo (F7).

Revisión: 0005_particionado_mensual
Anterior: 0004_reglas_hidrantes_y_avisos
Creada: 2026-12-04
"""

from typing import NamedTuple

from sqlalchemy import text
from sqlalchemy.engine import Connection

from alembic import op

revision = "0005_particionado_mensual"
down_revision = "0004_reglas_hidrantes_y_avisos"
branch_labels = None
depends_on = None

# Meses que se crean alrededor del mes actual (además de los meses con datos).
MESES_ATRAS = 1
MESES_ADELANTE = 3

FUNCIONES = r"""
CREATE OR REPLACE FUNCTION public.aq_particion_columna(p_tabla regclass) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT a.attname::text
      FROM pg_partitioned_table pt
      JOIN pg_attribute a ON a.attrelid = pt.partrelid AND a.attnum = pt.partattrs[0]
     WHERE pt.partrelid = p_tabla
$$;

COMMENT ON FUNCTION public.aq_particion_columna(regclass) IS
    'F8: columna de partición de una tabla particionada (NULL si no lo está).';

CREATE OR REPLACE FUNCTION public.aq_asegurar_particion_mes(p_tabla text, p_mes date) RETURNS boolean
LANGUAGE plpgsql AS $$
DECLARE
    v_mes date := date_trunc('month', p_mes)::date;
    v_nombre text := p_tabla || '_p' || to_char(date_trunc('month', p_mes), 'YYYYMM');
    v_defecto text := p_tabla || '_pdefecto';
    v_desde timestamptz := v_mes::timestamp AT TIME ZONE 'UTC';
    v_hasta timestamptz := (v_mes + interval '1 month')::timestamp AT TIME ZONE 'UTC';
    v_col text;
BEGIN
    IF to_regclass(format('public.%I', v_nombre)) IS NOT NULL THEN
        RETURN false;
    END IF;
    v_col := public.aq_particion_columna(format('public.%I', p_tabla)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_tabla;
    END IF;
    -- Tabla suelta + ATTACH: el bloqueo sobre la tabla madre es menor que con
    -- CREATE TABLE … PARTITION OF y permite mover antes las filas del mes que
    -- hubieran caído en la partición por defecto.
    EXECUTE format(
        'CREATE TABLE public.%I (LIKE public.%I INCLUDING DEFAULTS INCLUDING CONSTRAINTS '
        'INCLUDING STORAGE INCLUDING COMPRESSION)', v_nombre, p_tabla);
    IF to_regclass(format('public.%I', v_defecto)) IS NOT NULL THEN
        EXECUTE format(
            'WITH movidas AS (DELETE FROM public.%I WHERE %I >= $1 AND %I < $2 RETURNING *) '
            'INSERT INTO public.%I SELECT * FROM movidas', v_defecto, v_col, v_col, v_nombre)
            USING v_desde, v_hasta;
    END IF;
    EXECUTE format('ALTER TABLE public.%I ATTACH PARTITION public.%I FOR VALUES FROM (%L) TO (%L)',
                   p_tabla, v_nombre, v_desde, v_hasta);
    RETURN true;
END
$$;

COMMENT ON FUNCTION public.aq_asegurar_particion_mes(text, date) IS
    'F8: crea la partición mensual (límites en UTC) si no existe; mueve a ella las filas de ese mes '
    'que estuvieran en la partición por defecto. Devuelve true si la creó.';

CREATE OR REPLACE FUNCTION public.aq_retener_particiones(p_tabla text, p_meses integer) RETURNS integer
LANGUAGE plpgsql AS $$
DECLARE
    v_corte date;
    v_col text;
    v_n integer := 0;
    r record;
BEGIN
    IF p_meses IS NULL OR p_meses < 1 THEN
        RAISE EXCEPTION 'La retención debe ser de al menos 1 mes (recibido %)', p_meses;
    END IF;
    v_col := public.aq_particion_columna(format('public.%I', p_tabla)::regclass);
    IF v_col IS NULL THEN
        RAISE EXCEPTION 'La tabla % no está particionada', p_tabla;
    END IF;
    -- Se conservan el mes en curso y los p_meses meses completos anteriores.
    v_corte := (date_trunc('month', now() AT TIME ZONE 'UTC') - make_interval(months => p_meses))::date;
    FOR r IN
        SELECT c.relname
          FROM pg_inherits i
          JOIN pg_class c ON c.oid = i.inhrelid
         WHERE i.inhparent = format('public.%I', p_tabla)::regclass
           AND c.relname ~ ('^' || p_tabla || '_p[0-9]{6}$')
           AND to_date(right(c.relname, 6), 'YYYYMM') < v_corte
         ORDER BY c.relname
    LOOP
        EXECUTE format('DROP TABLE public.%I', r.relname);
        v_n := v_n + 1;
    END LOOP;
    IF to_regclass(format('public.%I', p_tabla || '_pdefecto')) IS NOT NULL THEN
        EXECUTE format('DELETE FROM public.%I WHERE %I < $1', p_tabla || '_pdefecto', v_col)
            USING v_corte::timestamp AT TIME ZONE 'UTC';
    END IF;
    RETURN v_n;
END
$$;

COMMENT ON FUNCTION public.aq_retener_particiones(text, integer) IS
    'F8: borra las particiones mensuales anteriores a los p_meses meses completos previos al mes en curso '
    '(y esas filas de la partición por defecto). Devuelve cuántas particiones borró.';
"""


class Tabla(NamedTuple):
    """Lo que se rehace de una tabla al particionarla."""

    nombre: str
    columna: str
    pk: str
    # (nombre, definición tras ADD CONSTRAINT …)
    unicas: tuple[tuple[str, str], ...] = ()
    # (nombre, definición tras ON tabla …)
    indices: tuple[tuple[str, str], ...] = ()
    foraneas: tuple[tuple[str, str], ...] = ()


TABLAS = [
    Tabla(
        nombre="resultados_simulacion",
        columna="timestamp",
        pk='PRIMARY KEY (id, "timestamp")',
        unicas=(("uq_resultados_municipio_nodo_ts", 'UNIQUE (municipio_id, nodo_id, "timestamp")'),),
        indices=(
            ("idx_resultados_nodo_ts", 'USING btree (nodo_id, "timestamp" DESC)'),
            ("idx_resultados_simulacion", "USING btree (simulacion_id)"),
            ("idx_resultados_ts", 'USING btree ("timestamp" DESC)'),
        ),
        foraneas=(
            (
                "resultados_simulacion_municipio_id_fkey",
                "FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE",
            ),
            (
                "resultados_simulacion_municipio_id_nodo_id_fkey",
                "FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE",
            ),
            (
                "resultados_simulacion_simulacion_id_fkey",
                "FOREIGN KEY (simulacion_id) REFERENCES public.simulaciones(id) ON DELETE CASCADE",
            ),
        ),
    ),
    Tabla(
        nombre="telemetria_raw",
        columna="timestamp",
        pk='PRIMARY KEY (id, "timestamp")',
        indices=(
            ("idx_telem_raw_municipio_nodo_ts", 'USING btree (municipio_id, nodo_id, "timestamp" DESC)'),
            ("idx_telem_raw_ts_brin", 'USING brin ("timestamp")'),
        ),
    ),
    Tabla(
        nombre="mediciones_campo",
        columna="fecha_hora",
        pk="PRIMARY KEY (id, fecha_hora)",
        indices=(
            ("idx_med_campo_lote", "USING btree (lote_id)"),
            ("idx_med_campo_mun_nodo_fecha", "USING btree (municipio_id, nodo_id, fecha_hora DESC)"),
            ("idx_med_campo_plan", "USING btree (plan_visita_id, nodo_id) WHERE (plan_visita_id IS NOT NULL)"),
        ),
        foraneas=(
            (
                "mediciones_campo_municipio_id_fkey",
                "FOREIGN KEY (municipio_id) REFERENCES public.municipios(id) ON DELETE CASCADE",
            ),
            (
                "mediciones_campo_municipio_id_nodo_id_fkey",
                "FOREIGN KEY (municipio_id, nodo_id) REFERENCES public.nodos(municipio_id, id) ON DELETE CASCADE",
            ),
            (
                "mediciones_campo_operario_id_fkey",
                "FOREIGN KEY (operario_id) REFERENCES public.usuarios(id) ON DELETE SET NULL",
            ),
            (
                "mediciones_campo_plan_visita_id_fkey",
                "FOREIGN KEY (plan_visita_id) REFERENCES public.planes_visita(id) ON DELETE SET NULL",
            ),
        ),
    ),
]

# Índice único parcial de mediciones_campo (incluye la columna de partición).
UNICO_LOGGER = (
    "CREATE UNIQUE INDEX uq_med_campo_logger ON public.mediciones_campo USING btree "
    "(municipio_id, nodo_id, instrumento_codigo, fecha_hora) WHERE ((tipo_captura)::text = 'datalogger_csv'::text)"
)


class Vista(NamedTuple):
    """Vista (o vista materializada) que depende de una tabla particionada."""

    oid: int
    nombre: str
    tipo: str
    definicion: str
    comentario: str | None
    permisos: list[str]


def _ident(nombre: str) -> str:
    return '"' + nombre.replace('"', '""') + '"'


def _permisos(conn: Connection, relacion: str) -> list[str]:
    """GRANT que reproducen los permisos explícitos de la relación (sin los del dueño)."""
    filas = conn.execute(
        text("""
        SELECT a.privilege_type, CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(g.rolname) END
          FROM pg_class c
          CROSS JOIN LATERAL aclexplode(c.relacl) a
          LEFT JOIN pg_roles g ON g.oid = a.grantee
         WHERE c.oid = to_regclass(:r) AND a.grantee <> c.relowner
         ORDER BY 2, 1
    """),
        {"r": f"public.{relacion}"},
    ).all()
    return [f"GRANT {priv} ON public.{_ident(relacion)} TO {quien}" for priv, quien in filas]


def _vistas_dependientes(conn: Connection, tablas: list[str]) -> list[Vista]:
    """Vistas que dependen (directa o indirectamente) de las tablas, en orden de creación."""
    filas = conn.execute(
        text("""
        WITH RECURSIVE dep(oid, nivel) AS (
            SELECT DISTINCT r.ev_class, 1
              FROM pg_depend d
              JOIN pg_rewrite r ON r.oid = d.objid
             WHERE d.classid = 'pg_rewrite'::regclass
               AND d.refobjid = ANY(CAST(:tablas AS regclass[]))
               AND r.ev_class <> d.refobjid
            UNION
            SELECT r.ev_class, dep.nivel + 1
              FROM dep
              JOIN pg_depend d ON d.refobjid = dep.oid AND d.classid = 'pg_rewrite'::regclass
              JOIN pg_rewrite r ON r.oid = d.objid
             WHERE r.ev_class <> dep.oid AND dep.nivel < 20
        )
        SELECT c.oid, c.relname, c.relkind, MAX(dep.nivel) AS nivel,
               pg_get_viewdef(c.oid, true), obj_description(c.oid, 'pg_class')
          FROM dep JOIN pg_class c ON c.oid = dep.oid
         WHERE c.relkind IN ('v', 'm')
         GROUP BY c.oid, c.relname, c.relkind
         ORDER BY nivel, c.relname
    """),
        {"tablas": [f"public.{t}" for t in tablas]},
    ).all()
    return [
        Vista(
            oid=int(f[0]),
            nombre=f[1],
            tipo=f[2],
            definicion=f[4],
            comentario=f[5],
            permisos=_permisos(conn, f[1]),
        )
        for f in filas
    ]


def _meses(conn: Connection, tabla: str, columna: str) -> list[str]:
    """Meses (YYYY-MM-01, en UTC) con datos en la tabla original más la ventana alrededor de hoy."""
    filas = conn.execute(
        text(f"""
        SELECT DISTINCT to_char(date_trunc('month', {_ident(columna)} AT TIME ZONE 'UTC'), 'YYYY-MM-DD')
          FROM public.{_ident(tabla + "_previa_f8")}
         UNION
        SELECT to_char(date_trunc('month', now() AT TIME ZONE 'UTC') + make_interval(months => g), 'YYYY-MM-DD')
          FROM generate_series(:atras, :adelante) AS g
         ORDER BY 1
    """),  # noqa: S608 (identificadores fijos de esta revisión)
        {"atras": -MESES_ATRAS, "adelante": MESES_ADELANTE},
    ).all()
    return [f[0] for f in filas]


def _particionar(conn: Connection, t: Tabla) -> None:
    """Rehace una tabla como particionada conservando filas, ids, secuencia, comentario y permisos."""
    previa = t.nombre + "_previa_f8"
    secuencia = conn.execute(text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": f"public.{t.nombre}"}).scalar()
    comentario = conn.execute(
        text("SELECT obj_description(to_regclass(:t), 'pg_class')"), {"t": f"public.{t.nombre}"}
    ).scalar()
    permisos = _permisos(conn, t.nombre)
    antes = conn.execute(text(f"SELECT COUNT(*), MAX(id) FROM public.{_ident(t.nombre)}")).one()  # noqa: S608

    conn.execute(text(f"ALTER TABLE public.{_ident(t.nombre)} RENAME TO {_ident(previa)}"))
    # Los índices y restricciones de la original liberan sus nombres para la nueva.
    indices = conn.execute(
        text(
            "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE i.indrelid = to_regclass(:t)"
        ),
        {"t": f"public.{previa}"},
    ).scalars()
    for nombre in list(indices):
        conn.execute(text(f"ALTER INDEX public.{_ident(nombre)} RENAME TO {_ident(nombre[:50] + '_previa_f8')}"))
    if secuencia:
        conn.execute(text(f"ALTER SEQUENCE {secuencia} OWNED BY NONE"))

    conn.execute(
        text(
            f"CREATE TABLE public.{_ident(t.nombre)} (LIKE public.{_ident(previa)} INCLUDING DEFAULTS "
            "INCLUDING CONSTRAINTS INCLUDING COMMENTS INCLUDING STORAGE INCLUDING COMPRESSION) "
            f"PARTITION BY RANGE ({_ident(t.columna)})"
        )
    )
    conn.execute(
        text(f"CREATE TABLE public.{_ident(t.nombre + '_pdefecto')} PARTITION OF public.{_ident(t.nombre)} DEFAULT")
    )
    for mes in _meses(conn, t.nombre, t.columna):
        conn.execute(text("SELECT public.aq_asegurar_particion_mes(:t, CAST(:m AS date))"), {"t": t.nombre, "m": mes})

    conn.execute(
        text(f"INSERT INTO public.{_ident(t.nombre)} SELECT * FROM public.{_ident(previa)}")  # noqa: S608
    )
    despues = conn.execute(text(f"SELECT COUNT(*), MAX(id) FROM public.{_ident(t.nombre)}")).one()  # noqa: S608
    if tuple(antes) != tuple(despues):
        raise RuntimeError(
            f"F8: la copia de {t.nombre} no coincide (antes {tuple(antes)}, después {tuple(despues)}); "
            "no se cambió nada"
        )

    conn.execute(text(f"ALTER TABLE public.{_ident(t.nombre)} ADD CONSTRAINT {_ident(t.nombre + '_pkey')} {t.pk}"))
    for nombre, definicion in t.unicas:
        conn.execute(text(f"ALTER TABLE public.{_ident(t.nombre)} ADD CONSTRAINT {_ident(nombre)} {definicion}"))
    for nombre, definicion in t.indices:
        conn.execute(text(f"CREATE INDEX {_ident(nombre)} ON public.{_ident(t.nombre)} {definicion}"))
    for nombre, definicion in t.foraneas:
        conn.execute(text(f"ALTER TABLE public.{_ident(t.nombre)} ADD CONSTRAINT {_ident(nombre)} {definicion}"))
    if t.nombre == "mediciones_campo":
        conn.execute(text(UNICO_LOGGER))

    if comentario is not None:
        conn.execute(text(f"COMMENT ON TABLE public.{_ident(t.nombre)} IS {_literal(conn, comentario)}"))
    for g in permisos:
        conn.execute(text(g))
    if secuencia:
        conn.execute(text(f"ALTER SEQUENCE {secuencia} OWNED BY public.{_ident(t.nombre)}.id"))
    conn.execute(text(f"DROP TABLE public.{_ident(previa)}"))


def _literal(conn: Connection, valor: str) -> str:
    return str(conn.execute(text("SELECT quote_literal(:v)"), {"v": valor}).scalar())


def upgrade() -> None:
    """Funciones de mantenimiento, conversión de las tres tablas y vistas dependientes."""
    conn = op.get_bind()
    for sentencia in _sentencias(FUNCIONES):
        conn.execute(text(sentencia))

    vistas = _vistas_dependientes(conn, [t.nombre for t in TABLAS])
    for v in reversed(vistas):
        tipo = "MATERIALIZED VIEW" if v.tipo == "m" else "VIEW"
        conn.execute(text(f"DROP {tipo} public.{_ident(v.nombre)}"))

    for t in TABLAS:
        _particionar(conn, t)

    for v in vistas:
        if v.tipo == "m":
            conn.execute(
                text(f"CREATE MATERIALIZED VIEW public.{_ident(v.nombre)} AS {v.definicion.rstrip(';')} WITH DATA")
            )
        else:
            conn.execute(text(f"CREATE VIEW public.{_ident(v.nombre)} AS {v.definicion.rstrip(';')}"))
        if v.comentario is not None:
            tipo = "MATERIALIZED VIEW" if v.tipo == "m" else "VIEW"
            conn.execute(text(f"COMMENT ON {tipo} public.{_ident(v.nombre)} IS {_literal(conn, v.comentario)}"))
        for g in v.permisos:
            conn.execute(text(g))

    for t in TABLAS:
        conn.execute(text(f"ANALYZE public.{_ident(t.nombre)}"))


def _sentencias(bloque: str) -> list[str]:
    """Separa el bloque en sentencias por ``;`` al final de línea, respetando los cuerpos ``$$ … $$``."""
    sentencias, actual, dentro = [], [], False
    for linea in bloque.strip().splitlines():
        actual.append(linea)
        if linea.count("$$") % 2 == 1:
            dentro = not dentro
        if not dentro and linea.rstrip().endswith(";"):
            sentencias.append("\n".join(actual).strip().rstrip(";"))
            actual = []
    if "".join(actual).strip():
        sentencias.append("\n".join(actual).strip())
    return sentencias


def downgrade() -> None:
    """Las revisiones solo avanzan (sección 1.1 del plan): se vuelve atrás restaurando un respaldo."""
    raise NotImplementedError("F8 no tiene vuelta atrás con Alembic: restaure un respaldo anterior (F7).")
