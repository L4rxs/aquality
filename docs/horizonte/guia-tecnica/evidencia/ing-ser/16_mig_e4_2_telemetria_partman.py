# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: alembic upgrade head / downgrade e401_telemetria_conector (ver 18b y 23)
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: alembic_e4/rutas/partman/e402_telemetria_partman.py
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E4 (F19, SI R-DEC-04 = pg_partman): ``telemetria_raw`` con clave natural y pg_partman.

Rehace ``telemetria_raw`` (particionada por mes desde 0005) como tabla particionada que
mantiene pg_partman:

- clave primaria natural ``(red_id, nodo_id, tipo_sensor, "timestamp")``: es la idempotencia
  de la ingesta (``INSERT … ON CONFLICT DO NOTHING``) y sirve a las consultas por punto; se
  retiran ``id``, su secuencia y el índice ``idx_telem_raw_red_nodo_ts``, que la clave cubre;
- ``tipo_sensor`` y ``calidad_dato`` pasan a NOT NULL; ``calidad_dato`` con lista cerrada;
- ``calidad_origen``: el código de calidad que trae la fuente (StatusCode de OPC UA, uint32);
- particiones mensuales en UTC, 3 por adelantado, ``infinite_time_partitions`` para que haya
  partición aunque el conector esté detenido, y partición por defecto;
- la RLS de siempre (0016) y los permisos con ``aq_otorgar_rls()``.

Las filas existentes se copian sin duplicados (la primera recibida gana). La tabla deja de
estar en ``api.services.particionado.TABLAS_PARTICIONADAS``: sus particiones las crea y retira
pg_partman (``partman.run_maintenance``), no ``aq_asegurar_particion_mes``.

Requiere la extensión instalada en la imagen de PostgreSQL (archivos de pg_partman 5.5.1).

Revisión: {{MIG:E4:2}}_telemetria_partman  (en el spike: e402_telemetria_partman)
Anterior: {{MIG:E4:1}}_telemetria_conector
"""

from alembic import op

revision = "e402_telemetria_partman"
down_revision = "e401_telemetria_conector"
branch_labels = None
depends_on = None

CALIDADES = "'valido', 'fuera_rango', 'salto', 'dudoso_origen', 'malo_origen', 'desconectado', 'calibrando'"


def upgrade() -> None:
    op.execute(f"""
        CREATE SCHEMA IF NOT EXISTS partman;
        CREATE EXTENSION IF NOT EXISTS pg_partman SCHEMA partman;

        ALTER TABLE telemetria_raw RENAME TO telemetria_raw_previa_e4;
        ALTER INDEX idx_telem_raw_ts_brin RENAME TO idx_telem_raw_ts_brin_previa_e4;
        ALTER TABLE telemetria_raw_previa_e4 RENAME CONSTRAINT telemetria_raw_tipo_sensor_check
            TO telemetria_raw_tipo_sensor_check_previa_e4;
        ALTER TABLE telemetria_raw_previa_e4 RENAME CONSTRAINT telemetria_raw_pkey TO telemetria_raw_pkey_previa_e4;

        CREATE TABLE telemetria_raw (
            red_id INTEGER NOT NULL,
            nodo_id VARCHAR(50) NOT NULL,
            "timestamp" TIMESTAMPTZ NOT NULL,
            tipo_sensor VARCHAR(20) NOT NULL,
            valor NUMERIC(10,4),
            calidad_dato VARCHAR(20) NOT NULL DEFAULT 'valido',
            calidad_origen BIGINT,
            recibido_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT telemetria_raw_tipo_sensor_check CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
            CONSTRAINT telemetria_raw_calidad_check CHECK (calidad_dato IN ({CALIDADES})),
            CONSTRAINT telemetria_raw_pkey PRIMARY KEY (red_id, nodo_id, tipo_sensor, "timestamp")
        ) PARTITION BY RANGE ("timestamp");
        CREATE INDEX idx_telem_raw_ts_brin ON telemetria_raw USING brin ("timestamp");
        CREATE INDEX idx_telem_raw_recibido_brin ON telemetria_raw USING brin (recibido_en);
        COMMENT ON TABLE telemetria_raw IS
            'Lecturas de sensores empujadas por el conector del operador (E4). Particiones mensuales con pg_partman.';
        COMMENT ON COLUMN telemetria_raw.calidad_origen IS
            'Código de calidad de la fuente (StatusCode de OPC UA, uint32) tal como llegó; NULL si no vino';

        SELECT partman.create_partition(
            p_parent_table := 'public.telemetria_raw',
            p_control := 'timestamp',
            p_interval := '1 month',
            p_premake := 3,
            p_start_partition := to_char(
                date_trunc('month', LEAST(now(), COALESCE((SELECT min("timestamp") FROM telemetria_raw_previa_e4), now()))
                           AT TIME ZONE 'UTC'),
                'YYYY-MM-DD HH24:MI:SS') || '+00'
        );
        UPDATE partman.part_config
           SET infinite_time_partitions = true,
               retention = '13 months',
               retention_keep_table = false
         WHERE parent_table = 'public.telemetria_raw';

        INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, recibido_en)
        SELECT red_id, nodo_id, "timestamp", tipo_sensor, valor,
               CASE WHEN calidad_dato IN ({CALIDADES}) THEN calidad_dato ELSE 'valido' END,
               COALESCE(recibido_en, now())
          FROM telemetria_raw_previa_e4
         WHERE tipo_sensor IS NOT NULL
         ORDER BY recibido_en NULLS LAST
        ON CONFLICT (red_id, nodo_id, tipo_sensor, "timestamp") DO NOTHING;

        DROP TABLE telemetria_raw_previa_e4;

        ALTER TABLE telemetria_raw ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON telemetria_raw TO aquality_rls
            USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
    """)
    op.execute("SELECT aq_otorgar_rls()")
    op.execute("ANALYZE telemetria_raw")


def downgrade() -> None:
    """Vuelve al particionado nativo de 0005 (F8). Pierde ``calidad_origen`` y la clave natural."""
    op.execute("""
        ALTER TABLE telemetria_raw RENAME TO telemetria_raw_e402;
        ALTER INDEX idx_telem_raw_ts_brin RENAME TO idx_telem_raw_ts_brin_e402;
        ALTER TABLE telemetria_raw_e402 RENAME CONSTRAINT telemetria_raw_pkey TO telemetria_raw_pkey_e402;
        ALTER TABLE telemetria_raw_e402 RENAME CONSTRAINT telemetria_raw_tipo_sensor_check TO telemetria_raw_tipo_e402;
        DELETE FROM partman.part_config WHERE parent_table = 'public.telemetria_raw';
        DROP TABLE IF EXISTS partman.template_public_telemetria_raw;

        CREATE SEQUENCE telemetria_raw_id_seq;
        CREATE TABLE telemetria_raw (
            id BIGINT NOT NULL DEFAULT nextval('telemetria_raw_id_seq'),
            red_id INTEGER NOT NULL,
            nodo_id VARCHAR(50) NOT NULL,
            "timestamp" TIMESTAMPTZ NOT NULL,
            tipo_sensor VARCHAR(20),
            valor NUMERIC(10,4),
            calidad_dato VARCHAR(20) DEFAULT 'valido',
            recibido_en TIMESTAMPTZ DEFAULT now(),
            CONSTRAINT telemetria_raw_tipo_sensor_check CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
            CONSTRAINT telemetria_raw_pkey PRIMARY KEY (id, "timestamp")
        ) PARTITION BY RANGE ("timestamp");
        ALTER SEQUENCE telemetria_raw_id_seq OWNED BY telemetria_raw.id;
        CREATE INDEX idx_telem_raw_red_nodo_ts ON telemetria_raw USING btree (red_id, nodo_id, "timestamp" DESC);
        CREATE INDEX idx_telem_raw_ts_brin ON telemetria_raw USING brin ("timestamp");
        COMMENT ON TABLE telemetria_raw IS 'Datos crudos de sensores IoT/SCADA. Retención: 7 días (limpieza vía Celery).';
        COMMENT ON COLUMN telemetria_raw.calidad_dato IS 'Estado del dato: valido, fuera_rango, desconectado, calibrando.';
        COMMENT ON COLUMN telemetria_raw.recibido_en IS 'Timestamp de recepción en servidor (UTC).';
        CREATE TABLE telemetria_raw_pdefecto PARTITION OF telemetria_raw DEFAULT;

        -- meses con datos, los próximos 3 y los que nombra aq_renombres_f13 (0015 los deshace por nombre)
        SELECT aq_asegurar_particion_mes('telemetria_raw', m)
          FROM (
            SELECT g::date AS m FROM generate_series(
                 date_trunc('month', LEAST(now(), COALESCE((SELECT min("timestamp") FROM telemetria_raw_e402), now()))
                            AT TIME ZONE 'UTC'),
                 date_trunc('month', now() AT TIME ZONE 'UTC') + interval '3 months',
                 interval '1 month') AS g
            UNION
            SELECT to_date(substring(nuevo FROM '^telemetria_raw_p([0-9]{6})'), 'YYYYMM')
              FROM aq_renombres_f13 WHERE nuevo ~ '^telemetria_raw_p[0-9]{6}'
          ) meses ORDER BY m;

        INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, recibido_en)
        SELECT red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato, recibido_en
          FROM telemetria_raw_e402 ORDER BY recibido_en;
        DROP TABLE telemetria_raw_e402;

        ALTER TABLE telemetria_raw ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON telemetria_raw TO aquality_rls
            USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
    """)
    op.execute("""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM partman.part_config) THEN
            DROP EXTENSION pg_partman;
            DROP SCHEMA partman;
          END IF;
        END $$;
    """)
    op.execute("SELECT aq_otorgar_rls()")
