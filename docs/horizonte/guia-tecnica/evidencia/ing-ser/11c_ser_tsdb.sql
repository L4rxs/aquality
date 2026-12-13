-- Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
-- Fecha: 2026-12-12
-- Comando: psql -f 11_tsdb.sql (lo aplica medir_ser.py tsdb)
-- Versiones: Python 3.14.6; psycopg 3.3.9; contenedores postgis/postgis:18-3.6 + pg_partman 5.5.1 (puerto 55461) y timescale/timescaledb-ha:pg18 = pg18.7-ts2.32.3 (puerto 55462), --memory 1g
-- Origen en el spike: ser/11_tsdb.sql
-- Spike SER, ruta "SI R-DEC-04 = TimescaleDB": hypertable con la misma tabla y la misma RLS.
\set ON_ERROR_STOP on
CREATE EXTENSION IF NOT EXISTS timescaledb;
SELECT extname, extversion FROM pg_extension WHERE extname IN ('timescaledb', 'postgis') ORDER BY 1;
SHOW timescaledb.license;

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
);
-- API de 2.13+ (by_range); intervalo de chunk de 7 días
SELECT * FROM create_hypertable('public.telemetria_raw', by_range('timestamp', INTERVAL '7 days'));

ALTER TABLE public.telemetria_raw ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON public.telemetria_raw TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
GRANT SELECT, INSERT, UPDATE, DELETE ON public.telemetria_raw TO aquality_rls;
GRANT SELECT ON public.redes, public.nodos, public.organizaciones TO aquality_rls;
