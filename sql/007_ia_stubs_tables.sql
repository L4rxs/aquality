-- =============================================================================
-- Migración 007: Stubs de Tablas de IA (Pre-Fase 7)
-- Proyecto: BlueMetrics Digital Twin
-- Fecha: 2026-05-14
-- Descripción: Crea las tablas de predicciones de demanda y detecciones de
--              anomalías de forma idempotente. Garantiza que Grafana no se
--              rompa si se recrea la base de datos.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Tabla: predicciones_demanda
-- Almacena predicciones de demanda horaria por nodo (modelo N-HiTS / NeuralForecast)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS predicciones_demanda (
    id              BIGSERIAL       PRIMARY KEY,
    nodo_id         VARCHAR(50)     NOT NULL,
    timestamp       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    demanda_predicha NUMERIC(10, 4) NOT NULL,          -- m³/h
    horizonte_horas  INTEGER        NOT NULL DEFAULT 1, -- horas hacia adelante
    modelo          VARCHAR(100)    NOT NULL DEFAULT 'nhits',
    municipio_id    INTEGER         REFERENCES municipios(id) ON DELETE SET NULL,
    creado_en       TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Índices para consultas frecuentes de Grafana y API
CREATE INDEX IF NOT EXISTS idx_pred_demanda_nodo_id
    ON predicciones_demanda (nodo_id);

CREATE INDEX IF NOT EXISTS idx_pred_demanda_timestamp
    ON predicciones_demanda (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_pred_demanda_nodo_ts
    ON predicciones_demanda (nodo_id, timestamp DESC);

-- ---------------------------------------------------------------------------
-- Tabla: detecciones_anomalias
-- Almacena anomalías detectadas por STUMPY (Matrix Profile) por nodo
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS detecciones_anomalias (
    id              BIGSERIAL       PRIMARY KEY,
    nodo_id         VARCHAR(50)     NOT NULL,
    timestamp       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    anomaly_score   NUMERIC(10, 6)  NOT NULL,          -- distancia normalizada del Matrix Profile
    is_anomaly      BOOLEAN         NOT NULL DEFAULT FALSE,
    umbral          NUMERIC(10, 6)  NOT NULL DEFAULT 3.0, -- umbral de detección (z-score equiv.)
    metrica         VARCHAR(50)     NOT NULL DEFAULT 'presion', -- presion | caudal | calidad
    municipio_id    INTEGER         REFERENCES municipios(id) ON DELETE SET NULL,
    creado_en       TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Índices para consultas frecuentes de Grafana y API
CREATE INDEX IF NOT EXISTS idx_det_anomalias_nodo_id
    ON detecciones_anomalias (nodo_id);

CREATE INDEX IF NOT EXISTS idx_det_anomalias_timestamp
    ON detecciones_anomalias (timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_det_anomalias_nodo_ts
    ON detecciones_anomalias (nodo_id, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_det_anomalias_is_anomaly
    ON detecciones_anomalias (is_anomaly)
    WHERE is_anomaly = TRUE;

-- ---------------------------------------------------------------------------
-- Comentario de finalización
-- ---------------------------------------------------------------------------
-- INSTRUCCIÓN PARA EL USUARIO (NO ejecutar por el agente):
-- Ejecuta manualmente:
--   Get-Content sql/007_ia_stubs_tables.sql | docker exec -i bm_postgres psql -U bmuser -d bluemetrics
-- ---------------------------------------------------------------------------
