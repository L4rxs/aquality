-- =============================================================================
-- 020: Confianza hidráulica por nodo (N0–N3) y mediciones de campo (Semana 2)
-- =============================================================================
-- Responde a MinVivienda: "¿qué tan confiable es la presión de cada nodo?" y
-- "¿cómo cargamos una medición de manómetro o de data-logger?".
--
-- Niveles (reglas en api/services/confianza.py, recalculadas por evento):
--   0 topologia             nodo importado sin simulación reciente
--   1 simulado              simulado con demandas teóricas/base del .inp
--   2 calibrado_facturacion ajustado en una calibración APROBADA (facturación)
--   3 validado_campo        contrastado con medición física (manómetro/logger)
--
-- La banda presion_min/max_estimada es un intervalo de Monte Carlo (p05–p95)
-- bajo supuestos explícitos guardados en `supuestos_banda` (JSON): no es una
-- medición. Idempotente.
-- =============================================================================

CREATE TABLE IF NOT EXISTS confianza_nodo (
    municipio_id          INTEGER     NOT NULL,
    nodo_id               VARCHAR(50) NOT NULL,
    nivel                 SMALLINT    NOT NULL CHECK (nivel BETWEEN 0 AND 3),
    nivel_confianza       VARCHAR(30) NOT NULL CHECK (nivel_confianza IN
                              ('topologia', 'simulado', 'calibrado_facturacion', 'validado_campo')),
    presion_min_estimada  NUMERIC(10,4),
    presion_max_estimada  NUMERIC(10,4),
    presion_referencia    NUMERIC(10,4),
    hora_referencia       SMALLINT,
    supuestos_banda       JSONB,
    ultima_simulacion     TIMESTAMPTZ,
    calibracion_id        INTEGER REFERENCES calibraciones(id) ON DELETE SET NULL,
    medicion_id           BIGINT,
    ultima_validacion     TIMESTAMPTZ,
    delta_mca             NUMERIC(10,4),
    actualizado_en        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (municipio_id, nodo_id),
    FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE
);

COMMENT ON TABLE confianza_nodo IS
'Nivel de confianza hidráulica N0–N3 y banda de incertidumbre Monte Carlo por nodo.';
COMMENT ON COLUMN confianza_nodo.supuestos_banda IS
'Supuestos del Monte Carlo (muestras, semilla, variación de C y demanda, hora). La banda NO es una medición.';

CREATE INDEX IF NOT EXISTS idx_confianza_municipio_nivel ON confianza_nodo (municipio_id, nivel);

-- -----------------------------------------------------------------------------
-- Mediciones de campo (manómetro puntual y data-logger CSV)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS mediciones_campo (
    id                    BIGSERIAL   PRIMARY KEY,
    municipio_id          INTEGER     NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_id               VARCHAR(50) NOT NULL,
    fecha_hora            TIMESTAMPTZ NOT NULL,
    presion_mca           NUMERIC(10,4) NOT NULL,
    tipo_captura          VARCHAR(20) NOT NULL CHECK (tipo_captura IN ('manometro_puntual', 'datalogger_csv')),
    instrumento_codigo    VARCHAR(60) NOT NULL,
    observaciones         TEXT,
    operario_id           INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    -- Captura por GPS: punto tomado y distancia al nodo asignado
    geom_captura          geometry(Point, 4326),
    distancia_nodo_m      NUMERIC(10,2),
    lote_id               UUID,
    -- Comparación automática contra la simulación de la MISMA hora
    presion_simulada_mca  NUMERIC(10,4),
    delta_mca             NUMERIC(10,4),
    error_porcentual      NUMERIC(10,4),
    simulacion_timestamp  TIMESTAMPTZ,
    creado_en             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE,
    CHECK (presion_mca >= -10 AND presion_mca <= 200)
);

COMMENT ON TABLE mediciones_campo IS
'Mediciones físicas de presión (manómetro puntual o data-logger). delta_mca = medido - simulado de la misma hora.';
COMMENT ON COLUMN mediciones_campo.presion_simulada_mca IS
'Presión simulada del nodo en la hora que contiene fecha_hora (NULL si no hay simulación de esa hora).';

CREATE INDEX IF NOT EXISTS idx_med_campo_mun_nodo_fecha ON mediciones_campo (municipio_id, nodo_id, fecha_hora DESC);
CREATE INDEX IF NOT EXISTS idx_med_campo_lote ON mediciones_campo (lote_id);
-- Evita cargar dos veces el mismo punto de un logger
CREATE UNIQUE INDEX IF NOT EXISTS uq_med_campo_logger
    ON mediciones_campo (municipio_id, nodo_id, instrumento_codigo, fecha_hora)
    WHERE tipo_captura = 'datalogger_csv';
