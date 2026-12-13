-- Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
-- Fecha: 2026-12-12
-- Comando: psql -f 10_partman.sql (lo aplica medir_ser.py partman)
-- Versiones: Python 3.14.6; psycopg 3.3.9; contenedores postgis/postgis:18-3.6 + pg_partman 5.5.1 (puerto 55461) y timescale/timescaledb-ha:pg18 = pg18.7-ts2.32.3 (puerto 55462), --memory 1g
-- Origen en el spike: ser/10_partman.sql
-- Spike SER, ruta "SI R-DEC-04 = pg_partman": tabla particionada nativa + pg_partman 5.5.1 (sin BGW).
\set ON_ERROR_STOP on
CREATE SCHEMA partman;
CREATE EXTENSION pg_partman SCHEMA partman;
SELECT extversion FROM pg_extension WHERE extname = 'pg_partman';

-- Diseño E4 de telemetria_raw: clave natural (punto + instante) = idempotencia (ON CONFLICT DO NOTHING)
CREATE TABLE public.telemetria_raw (
    red_id INTEGER NOT NULL,
    nodo_id VARCHAR(50) NOT NULL,
    "timestamp" TIMESTAMPTZ NOT NULL,
    tipo_sensor VARCHAR(20) NOT NULL,
    valor NUMERIC(10,4),
    calidad_dato VARCHAR(20) NOT NULL DEFAULT 'valido',
    calidad_origen BIGINT,
    recibido_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT telemetria_raw_tipo_sensor_check CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
    CONSTRAINT telemetria_raw_pkey PRIMARY KEY (red_id, nodo_id, tipo_sensor, "timestamp")
) PARTITION BY RANGE ("timestamp");
CREATE INDEX idx_telem_raw_ts_brin ON public.telemetria_raw USING brin ("timestamp");

SELECT partman.create_partition(
    p_parent_table := 'public.telemetria_raw',
    p_control := 'timestamp',
    p_interval := '1 month',
    p_premake := 3,
    p_start_partition := '2026-05-01 00:00:00+00'
);

-- RLS como en 0016 (política por red visible, solo para el rol de la aplicación)
ALTER TABLE public.telemetria_raw ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON public.telemetria_raw TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
GRANT SELECT, INSERT, UPDATE, DELETE ON public.telemetria_raw TO aquality_rls;
GRANT SELECT ON public.redes, public.nodos, public.organizaciones TO aquality_rls;

SELECT parent_table, control, partition_interval, premake, retention FROM partman.part_config;
SELECT count(*) AS particiones FROM pg_inherits WHERE inhparent = 'public.telemetria_raw'::regclass;
