-- Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
-- Fecha: 2026-12-12
-- Comando: psql -f 00_base.sql (lo aplica medir_ser.py)
-- Versiones: Python 3.14.6; psycopg 3.3.9; contenedores postgis/postgis:18-3.6 + pg_partman 5.5.1 (puerto 55461) y timescale/timescaledb-ha:pg18 = pg18.7-ts2.32.3 (puerto 55462), --memory 1g
-- Origen en el spike: ser/00_base.sql
-- Spike SER: base común (organizaciones, redes, nodos y contexto RLS) para los dos contenedores.
-- Réplica mínima del mecanismo de alembic/versions/0016_organizaciones_rls.py (aq_org_actual,
-- aq_redes_visibles, rol aquality_rls) sin usuarios_redes. Datos 100 % sintéticos.
\set ON_ERROR_STOP on
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE organizaciones (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(63) NOT NULL UNIQUE
);
CREATE TABLE redes (
    id SERIAL PRIMARY KEY,
    organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
    codigo VARCHAR(63) NOT NULL UNIQUE
);
CREATE TABLE nodos (
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    id VARCHAR(50) NOT NULL,
    PRIMARY KEY (red_id, id)
);

-- Igual que 0016: contexto de la transacción
CREATE FUNCTION aq_org_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.organizacion_id', true), '')::integer
$$;
-- Simplificada (sin usuarios_redes): redes de la organización del contexto
CREATE FUNCTION aq_redes_visibles() RETURNS integer[] LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT COALESCE(array_agg(r.id ORDER BY r.id), '{}') FROM redes r WHERE r.organizacion_id = aq_org_actual()
$$;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_rls') THEN
        CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO aquality_rls;

INSERT INTO organizaciones (codigo) VALUES ('org-a'), ('org-b');
INSERT INTO redes (organizacion_id, codigo) VALUES (1, 'red-a'), (2, 'red-b');
-- 25 puntos de presión por red (50 en total)
INSERT INTO nodos (red_id, id)
SELECT r, 'N' || lpad(n::text, 3, '0') FROM generate_series(1, 2) r, generate_series(1, 25) n;
