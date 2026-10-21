-- =============================================================================
-- BlueMetrics - Migración 014: Columnas de compatibilidad API (idempotente)
-- =============================================================================
-- La API (auth.py, overview.py) espera columnas que el esquema base no trae
-- en instalaciones frescas (la BD histórica sí las tenía):
--   - usuarios.ultimo_login       (auth.py: login + GET /me)
--   - simulaciones.created_at     (overview.py: dashboard + timeline)
--   - balance_hidrico.municipio_id + métricas IANC a nivel municipio
--     (overview.py: dashboard; la tabla base de 005 es por sector)
-- Todo con IF NOT EXISTS: seguro re-ejecutar en BD existentes y en
-- /docker-entrypoint-initdb.d para volúmenes nuevos.
-- =============================================================================

-- 1) usuarios.ultimo_login
ALTER TABLE IF EXISTS usuarios
    ADD COLUMN IF NOT EXISTS ultimo_login TIMESTAMPTZ;

-- 2) simulaciones.created_at (backfill desde ejecutada_en/timestamp)
ALTER TABLE IF EXISTS simulaciones
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();

UPDATE simulaciones
SET created_at = COALESCE(ejecutada_en, timestamp, NOW())
WHERE created_at IS NULL;

-- 3) balance_hidrico a nivel municipio
ALTER TABLE IF EXISTS balance_hidrico
    ADD COLUMN IF NOT EXISTS municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS perdidas_reales_pct NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS perdidas_aparentes_pct NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS consumo_autorizado_pct NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS cmn_l_con_dia NUMERIC(10,2);

CREATE INDEX IF NOT EXISTS idx_balance_municipio
    ON balance_hidrico(municipio_id, timestamp DESC);

-- Backfill de municipio_id vía el sector (cuando exista)
UPDATE balance_hidrico b
SET municipio_id = s.municipio_id
FROM sectores_hidraulicos s
WHERE b.sector_id = s.id AND b.municipio_id IS NULL;
