-- =============================================================================
-- Migración: 008_telemetria.sql
-- Fase: 7A - Tablas de Telemetría IoT/SCADA
-- Autor: BlueMetrics Agent [Fase 7A - Schema Telemetría]
-- Fecha: 2026-05-14
-- Dependencias: schema.sql (tabla nodos con PK compuesta municipio_id, id)
-- =============================================================================
-- Retención sugerida:
--   telemetria_raw     → 7 días (gestionado por tarea Celery de limpieza en celery-general)
--   telemetria_promedios → 2 años (agregados 5min/1h, operación continua)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. TABLA: telemetria_raw (datos crudos de sensores SCADA/IoT)
-- Retención: 7 días. Tarea Celery periódica elimina registros > 7d.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS telemetria_raw (
    id              BIGSERIAL       PRIMARY KEY,
    municipio_id    INTEGER         NOT NULL,
    nodo_id         VARCHAR(50)     NOT NULL,
    timestamp       TIMESTAMPTZ     NOT NULL,
    tipo_sensor     VARCHAR(20)     CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
    valor           NUMERIC(10,4),
    calidad_dato    VARCHAR(20)     DEFAULT 'valido',
    recibido_en     TIMESTAMPTZ     DEFAULT NOW()
);

COMMENT ON TABLE telemetria_raw IS 'Datos crudos de sensores IoT/SCADA. Retención: 7 días (limpieza vía Celery).';
COMMENT ON COLUMN telemetria_raw.calidad_dato IS 'Estado del dato: valido, fuera_rango, desconectado, calibrando.';
COMMENT ON COLUMN telemetria_raw.recibido_en IS 'Timestamp de recepción en servidor (UTC).';

-- Índice compuesto principal: búsquedas por municipio + nodo + rango temporal
CREATE INDEX IF NOT EXISTS idx_telem_raw_municipio_nodo_ts
    ON telemetria_raw (municipio_id, nodo_id, timestamp DESC);

-- Índice secundario: búsquedas por timestamp global (limpieza, dashboards)
CREATE INDEX IF NOT EXISTS idx_telem_raw_ts
    ON telemetria_raw (timestamp DESC);

-- -----------------------------------------------------------------------------
-- 2. TABLA: telemetria_promedios (agregados 5min/1h para operación)
-- Retención: 2 años. Datos consolidados para dashboards y fusión con gemelo.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS telemetria_promedios (
    id              BIGSERIAL       PRIMARY KEY,
    municipio_id    INTEGER         NOT NULL,
    nodo_id         VARCHAR(50)     NOT NULL,
    ventana_inicio  TIMESTAMPTZ     NOT NULL,
    ventana_fin     TIMESTAMPTZ     NOT NULL,
    tipo_sensor     VARCHAR(20)     NOT NULL,
    valor_prom      NUMERIC(10,4),
    valor_min       NUMERIC(10,4),
    valor_max       NUMERIC(10,4),
    muestras        INTEGER
);

COMMENT ON TABLE telemetria_promedios IS 'Agregados 5min/1h de telemetría. Retención: 2 años.';
COMMENT ON COLUMN telemetria_promedios.ventana_inicio IS 'Inicio de la ventana de agregación (tumbling window, UTC).';
COMMENT ON COLUMN telemetria_promedios.muestras IS 'Cantidad de lecturas crudas agregadas en esta ventana.';

-- Limpieza de duplicados históricos
WITH duplicados AS (
  SELECT id,
         ROW_NUMBER() OVER (
           PARTITION BY municipio_id, nodo_id, tipo_sensor, ventana_inicio
           ORDER BY id DESC
         ) as rn
  FROM telemetria_promedios
)
DELETE FROM telemetria_promedios WHERE id IN (SELECT id FROM duplicados WHERE rn > 1);

-- Constraint única
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'uq_telemetria_ventana') THEN
    ALTER TABLE telemetria_promedios
    ADD CONSTRAINT uq_telemetria_ventana UNIQUE (municipio_id, nodo_id, tipo_sensor, ventana_inicio);
  END IF;
END $$;

-- FKs compuestas
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'fk_telem_prom_nodo') THEN
    ALTER TABLE telemetria_promedios
    ADD CONSTRAINT fk_telem_prom_nodo FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE;
  END IF;
END $$;

-- Índice compuesto: búsquedas por ventana temporal + nodo (dashboards Grafana)
CREATE INDEX IF NOT EXISTS idx_telem_prom_ventana_nodo
    ON telemetria_promedios (ventana_inicio DESC, nodo_id);

-- Índice compuesto: fusión gemelo-sensor por municipio + nodo + ventana
CREATE INDEX IF NOT EXISTS idx_telem_prom_municipio_nodo_ventana
    ON telemetria_promedios (municipio_id, nodo_id, ventana_inicio DESC);

-- -----------------------------------------------------------------------------
-- 3. EXTENSIÓN: Agregar 'desviacion_telemetria' al CHECK de alertas.tipo
-- Requerido por Fase 7B: la tarea de fusión inserta alertas de este tipo.
-- -----------------------------------------------------------------------------
ALTER TABLE alertas DROP CONSTRAINT IF EXISTS alertas_tipo_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check
    CHECK (tipo IN (
        'presion_baja', 'presion_alta', 'calidad', 'edad_agua',
        'demanda_anomala', 'rotura_probable', 'desviacion_telemetria'
    ));

-- -----------------------------------------------------------------------------
-- 4. EXTENSIÓN: Agregar 'alta' al CHECK de alertas.severidad (si no existe)
-- Requerido por Fase 7B: alertas de desviación usan severidad 'alta'.
-- -----------------------------------------------------------------------------
ALTER TABLE alertas DROP CONSTRAINT IF EXISTS alertas_severidad_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_severidad_check
    CHECK (severidad IN ('info', 'warning', 'critical', 'alta'));
