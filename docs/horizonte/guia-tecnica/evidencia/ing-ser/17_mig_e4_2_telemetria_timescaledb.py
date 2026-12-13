# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: alembic upgrade head (ver 18b_correr_alembic_e4.sh tsdb)
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: alembic_e4/rutas/tsdb/e402_telemetria_timescaledb.py
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E4 (F19, SI R-DEC-04 = TimescaleDB): hypertable comprimida, agregado continuo y vistas filtradas.

En TimescaleDB 2.32 la compresión columnar no admite RLS en la hypertable ("columnstore cannot
be used on table with row security") y un agregado continuo no admite RLS; además los chunks
heredan los GRANT de la hypertable pero no su RLS (spike de E4). Por eso:

- los datos viven en la hypertable ``telemetria_lecturas`` (sin RLS y **sin ningún permiso para
  ``aquality_rls``**; sus chunks heredan esa ausencia de permisos);
- ``telemetria_raw`` pasa a ser una **vista** ``security_barrier`` con ``CHECK OPTION`` sobre
  ella, con el mismo filtro que la política de 0016. El código existente (ingesta, tareas,
  fusión) no cambia de nombre de tabla; el ``INSERT … ON CONFLICT`` funciona a través de la vista;
- ``telemetria_promedios`` pasa a ser una vista filtrada sobre el agregado continuo
  ``telemetria_5min`` (ventanas de 5 min, solo lecturas ``valido``), con las mismas columnas que
  leen hoy ``telemetria_resumen``, ``telemetria_ia``, ``panel_general``, la calibración y la
  fusión. La tabla anterior queda como ``telemetria_promedios_previa_e4`` hasta la verificación;
- ``aq_permisos_rls`` (E0.2) deja sin ningún permiso a la hypertable y al agregado (lista vacía)
  y ``aq_otorgar_rls()`` la aplica también a las vistas (si no, el ``init`` les volvería a dar
  permisos a ``aquality_rls`` y se saltaría el aislamiento);
- políticas: compresión a los 7 días, refresco del agregado cada 5 min (últimos 3 días) y
  retención de 13 meses en la hypertable (TSL).

Requiere la imagen ``timescale/timescaledb-ha:pg18`` (la extensión en shared_preload_libraries)
y ``timescaledb.telemetry_level=off`` en la línea de comandos de PostgreSQL (R-PRI-04).

Revisión: {{MIG:E4:2}}_telemetria_timescaledb  (en el spike: e402_telemetria_timescaledb)
Anterior: {{MIG:E4:1}}_telemetria_conector
"""

from alembic import op

revision = "e402_telemetria_timescaledb"
down_revision = "e401_telemetria_conector"
branch_labels = None
depends_on = None

CALIDADES = "'valido', 'fuera_rango', 'salto', 'dudoso_origen', 'malo_origen', 'desconectado', 'calibrando'"
# Visible para aquality_rls solo lo de sus redes; el dueño (modo sistema del beat y del init) ve todo.
FILTRO = "(current_user <> 'aquality_rls' OR red_id = ANY ((SELECT aq_redes_visibles())::integer[]))"
# aq_otorgar_rls() de E0.2 (0021) más dos cambios de E4: aq_permisos_rls admite la lista
# vacía (= ningún permiso) y también se aplica a las vistas.
PERMISOS = """
ALTER TABLE aq_permisos_rls DROP CONSTRAINT ck_aq_permisos_rls;
ALTER TABLE aq_permisos_rls ADD CONSTRAINT ck_aq_permisos_rls CHECK (
    permisos <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']::text[]);
COMMENT ON COLUMN aq_permisos_rls.permisos IS
    'E0.2 + E4: permisos de aquality_rls; lista vacía = ninguno (solo se accede por vistas filtradas)';
INSERT INTO aq_permisos_rls (tabla, permisos, motivo) VALUES
    ('telemetria_lecturas', '{}', 'E4 TimescaleDB: hypertable sin RLS posible; se usa por la vista telemetria_raw'),
    ('telemetria_5min', '{}', 'E4 TimescaleDB: agregado continuo sin RLS posible; se usa por la vista telemetria_promedios'),
    ('telemetria_raw', '{SELECT,INSERT}', 'E4 TimescaleDB: vista filtrada con CHECK OPTION; la ingesta inserta por ella');

CREATE OR REPLACE FUNCTION aq_otorgar_rls() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    r record;
    permisos text[];
BEGIN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO aquality_rls';
    FOR r IN SELECT c.relname, c.relkind, c.relispartition FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'S')
                AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys')
                AND left(c.relname, 3) <> 'aq_'  -- registros de las migraciones
                AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                                   AND d.objid = c.oid AND d.deptype = 'e') LOOP
        IF r.relispartition THEN
            EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.%I TO aquality_rls', r.relname);
        ELSE
            SELECT p.permisos INTO permisos FROM aq_permisos_rls p WHERE p.tabla = r.relname;
            IF permisos IS NULL AND r.relkind = 'v' THEN
                EXECUTE format('GRANT SELECT ON public.%I TO aquality_rls', r.relname);
            ELSIF permisos IS NULL THEN
                EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);
            ELSE
                EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
                IF cardinality(permisos) > 0 THEN
                    EXECUTE format('GRANT %s ON public.%I TO aquality_rls', array_to_string(permisos, ', '), r.relname);
                END IF;
            END IF;
        END IF;
    END LOOP;
    EXECUTE 'GRANT SELECT ON public.spatial_ref_sys TO aquality_rls';
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls', current_database());
END $$;
COMMENT ON FUNCTION aq_otorgar_rls() IS
    'F13, E0.2 y E4: permisos del rol aquality_rls; respeta aq_permisos_rls (lista vacía = ninguno), también en vistas';
"""


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    op.execute(f"""
        CREATE TABLE telemetria_lecturas (
            red_id INTEGER NOT NULL,
            nodo_id VARCHAR(50) NOT NULL,
            "timestamp" TIMESTAMPTZ NOT NULL,
            tipo_sensor VARCHAR(20) NOT NULL,
            valor NUMERIC(10,4),
            calidad_dato VARCHAR(20) NOT NULL DEFAULT 'valido',
            calidad_origen BIGINT,
            recibido_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT telemetria_lecturas_tipo_sensor_check CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
            CONSTRAINT telemetria_lecturas_calidad_check CHECK (calidad_dato IN ({CALIDADES})),
            CONSTRAINT telemetria_lecturas_pkey PRIMARY KEY (red_id, nodo_id, tipo_sensor, "timestamp")
        );
        COMMENT ON TABLE telemetria_lecturas IS
            'E4: hypertable de lecturas. Sin permisos para aquality_rls: se lee y escribe por la vista telemetria_raw';
        SELECT create_hypertable('public.telemetria_lecturas', by_range('timestamp', INTERVAL '7 days'));

        INSERT INTO telemetria_lecturas (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, recibido_en)
        SELECT red_id, nodo_id, "timestamp", tipo_sensor, valor,
               CASE WHEN calidad_dato IN ({CALIDADES}) THEN calidad_dato ELSE 'valido' END,
               COALESCE(recibido_en, now())
          FROM telemetria_raw
         WHERE tipo_sensor IS NOT NULL
         ORDER BY recibido_en NULLS LAST
        ON CONFLICT (red_id, nodo_id, tipo_sensor, "timestamp") DO NOTHING;
        DROP TABLE telemetria_raw;

        CREATE VIEW telemetria_raw WITH (security_barrier = true) AS
            SELECT red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, calidad_origen, recibido_en
              FROM telemetria_lecturas
             WHERE {FILTRO}
            WITH CASCADED CHECK OPTION;
        COMMENT ON VIEW telemetria_raw IS
            'E4: lecturas visibles para el contexto (mismo filtro que la RLS de 0016) sobre telemetria_lecturas';

        ALTER TABLE telemetria_lecturas SET (
            timescaledb.enable_columnstore = true,
            timescaledb.segmentby = 'red_id, nodo_id, tipo_sensor',
            timescaledb.orderby = '"timestamp" DESC'
        );
    """)
    # El agregado continuo no puede crearse dentro de una transacción con datos (WITH DATA);
    # se crea vacío y lo llena la política.
    op.execute("""
        CREATE MATERIALIZED VIEW telemetria_5min WITH (timescaledb.continuous) AS
        SELECT red_id, nodo_id, tipo_sensor,
               time_bucket(INTERVAL '5 minutes', "timestamp") AS ventana_inicio,
               avg(valor) AS valor_prom, min(valor) AS valor_min, max(valor) AS valor_max,
               count(*) AS muestras
          FROM telemetria_lecturas
         WHERE calidad_dato = 'valido'
         GROUP BY red_id, nodo_id, tipo_sensor, time_bucket(INTERVAL '5 minutes', "timestamp")
        WITH NO DATA
    """)
    op.execute(f"""
        ALTER TABLE telemetria_promedios RENAME TO telemetria_promedios_previa_e4;
        CREATE VIEW telemetria_promedios WITH (security_barrier = true) AS
            SELECT red_id, nodo_id, ventana_inicio, ventana_inicio + INTERVAL '5 minutes' AS ventana_fin,
                   tipo_sensor, round(valor_prom, 4) AS valor_prom, valor_min, valor_max,
                   muestras::integer AS muestras
              FROM telemetria_5min
             WHERE {FILTRO};
        COMMENT ON VIEW telemetria_promedios IS
            'E4: promedios de 5 min desde el agregado continuo telemetria_5min (antes, tabla llenada por Celery)';
    """)
    op.execute("""
        SELECT add_continuous_aggregate_policy('telemetria_5min', start_offset => INTERVAL '3 days',
               end_offset => INTERVAL '5 minutes', schedule_interval => INTERVAL '5 minutes');
        CALL add_columnstore_policy('telemetria_lecturas', after => INTERVAL '7 days');
        SELECT add_retention_policy('telemetria_lecturas', drop_after => INTERVAL '13 months');
    """)
    op.execute(PERMISOS)
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    raise NotImplementedError("Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)")
