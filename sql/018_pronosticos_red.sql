-- =============================================================================
-- BlueMetrics - Migración 018: Pronóstico de red + IA por municipio (idempotente)
-- =============================================================================
-- 1) pronosticos_red: estado hidráulico FUTURO por nodo (EPANET corrido con la
--    demanda prevista por N-HiTS). Separado de resultados_simulacion para que
--    el pronóstico nunca contamine el histórico (balance, STUMPY, timeline).
-- 2) predicciones_demanda / detecciones_anomalias: llaves únicas por
--    (municipio, nodo, timestamp) para upserts idempotentes, y severidad en
--    las detecciones (el dashboard la desglosa).
-- =============================================================================

CREATE TABLE IF NOT EXISTS pronosticos_red (
    municipio_id    INTEGER      NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_id         VARCHAR(50)  NOT NULL,
    timestamp       TIMESTAMPTZ  NOT NULL,
    presion         NUMERIC(10, 4),
    demanda         NUMERIC(12, 6),             -- L/s
    fuente_demanda  VARCHAR(20)  NOT NULL DEFAULT 'patron'
                    CHECK (fuente_demanda IN ('nhits', 'patron')),
    generado_en     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (municipio_id, timestamp, nodo_id)
);

-- predicciones_demanda: upsert por (municipio, nodo, timestamp, modelo)
DELETE FROM predicciones_demanda a
USING predicciones_demanda b
WHERE a.id < b.id
  AND a.municipio_id IS NOT DISTINCT FROM b.municipio_id
  AND a.nodo_id = b.nodo_id
  AND a.timestamp = b.timestamp
  AND a.modelo = b.modelo;

CREATE UNIQUE INDEX IF NOT EXISTS uq_pred_demanda_mun_nodo_ts
    ON predicciones_demanda (municipio_id, nodo_id, timestamp, modelo);

-- detecciones_anomalias: severidad + dedupe (STUMPY corre cada 5 min sobre
-- la misma ventana y reencuentra la misma discordancia)
ALTER TABLE IF EXISTS detecciones_anomalias
    ADD COLUMN IF NOT EXISTS severidad VARCHAR(20) NOT NULL DEFAULT 'warning';

DELETE FROM detecciones_anomalias a
USING detecciones_anomalias b
WHERE a.id < b.id
  AND a.municipio_id IS NOT DISTINCT FROM b.municipio_id
  AND a.nodo_id = b.nodo_id
  AND a.timestamp = b.timestamp
  AND a.metrica = b.metrica;

CREATE UNIQUE INDEX IF NOT EXISTS uq_det_anomalias_mun_nodo_ts
    ON detecciones_anomalias (municipio_id, nodo_id, timestamp, metrica);
