-- =============================================================================
-- 025: Honestidad de la IA y umbrales únicos (F5)
-- =============================================================================
-- 1. Reglas operativas en audit_rules (escenario 'operacion'): las caídas de
--    presión que antes estaban fijas en el código (5 mca en escenarios y
--    telecontrol, 10 mca para rechazar una orden de telecontrol). Se cargan
--    con el mismo valor que usaba el código y quedan PENDIENTES de revisión
--    del ingeniero civil; se editan en "Reglas normativas".
-- 2. alertas.origen y alertas.detalle: de dónde sale cada alerta (simulación,
--    telemetría, IA sobre telemetría o manual) y su evidencia.
-- 3. Rotulado del histórico: las alertas que la IA generó sobre
--    resultados_simulacion (salidas del propio modelo, no mediciones) y las
--    de presión por nodo con umbral fijo (10/70 mca) se desactivan y se
--    rotulan. No se borran: quedan como histórico.
-- 4. Vistas SQL sin umbral fijo: presion_minima_red() y
--    presion_maxima_estatica() leen audit_rules con la misma selección que
--    ServicioNormativo (src/api/services/normativo.py).
-- Idempotente.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Reglas operativas
-- -----------------------------------------------------------------------------
ALTER TABLE audit_rules DROP CONSTRAINT IF EXISTS audit_rules_escenario_check;
ALTER TABLE audit_rules ADD CONSTRAINT audit_rules_escenario_check
    CHECK (escenario IN ('estatico', 'qmh', 'eps72', 'incendio', 'empalme', 'diseno', 'operacion'));

INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                         valor_min, valor_max, unidad, poblacion_min, poblacion_max,
                         estado_confirmacion, nota)
VALUES
  ('CAIDA_CRITICA_OPERACION', 'Caída de presión crítica en escenarios y telecontrol',
   'Criterio de operación del prestador', NULL, 'delta_presion', 'operacion', NULL, 5, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero',
   'Valor que el código usaba fijo antes de F5 (5 mca): semáforo rojo de los escenarios y nodos críticos del telecontrol. Confirmar con el ingeniero civil.'),
  ('CAIDA_RIESGO_TELECONTROL', 'Caída de presión que rechaza una orden de telecontrol',
   'Criterio de operación del prestador', NULL, 'delta_presion', 'operacion', NULL, 10, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero',
   'Valor que el código usaba fijo antes de F5 (10 mca): la simulación previa rechaza la orden si alguna caída lo iguala o supera. Sin valor, toda orden se rechaza. Confirmar con el ingeniero civil.')
ON CONFLICT (codigo) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 2. Origen y evidencia de cada alerta
-- -----------------------------------------------------------------------------
ALTER TABLE alertas ADD COLUMN IF NOT EXISTS origen VARCHAR(30);
ALTER TABLE alertas ADD COLUMN IF NOT EXISTS detalle JSONB;
-- POST /alertas ya escribía creado_por, pero la columna no existía.
ALTER TABLE alertas ADD COLUMN IF NOT EXISTS creado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL;

COMMENT ON COLUMN alertas.origen IS
'simulacion: resultado del modelo (check_alertas); telemetria: sensor contra modelo; ia_telemetria: IA sobre telemetría real; ia_sobre_simulacion: histórico de la IA corrida sobre resultados del modelo (retirado en F5); manual.';
COMMENT ON COLUMN alertas.detalle IS
'Evidencia de la alerta: regla de audit_rules, periodo, nodos afectados, peores nodos, puntaje de la IA.';

ALTER TABLE alertas DROP CONSTRAINT IF EXISTS alertas_tipo_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check
    CHECK (tipo IN (
        'presion_baja', 'presion_alta', 'calidad', 'edad_agua',
        'demanda_anomala', 'rotura_probable', 'desviacion_telemetria', 'patron_atipico'
    ));

-- -----------------------------------------------------------------------------
-- 3. Rotulado del histórico (solo filas sin origen: idempotente)
-- -----------------------------------------------------------------------------
UPDATE alertas SET origen = 'manual'
 WHERE origen IS NULL AND creado_por IS NOT NULL;

UPDATE alertas SET origen = 'telemetria'
 WHERE origen IS NULL AND tipo = 'desviacion_telemetria';

-- check_alertas anterior: una alerta por nodo con umbral fijo de 10/70 mca.
UPDATE alertas
   SET origen = 'simulacion',
       activa = FALSE,
       detalle = jsonb_build_object('rotulo_f5',
           'Alerta por nodo con umbral fijo anterior a F5; reemplazada por la alerta agrupada con la regla de audit_rules.'),
       descripcion = '[Umbral fijo anterior a F5] ' || COALESCE(descripcion, '')
 WHERE origen IS NULL AND tipo IN ('presion_baja', 'presion_alta') AND umbral_utilizado IS NOT NULL;

-- STUMPY corrido sobre resultados_simulacion: no son mediciones.
UPDATE alertas
   SET origen = 'ia_sobre_simulacion',
       activa = FALSE,
       detalle = jsonb_build_object('rotulo_f5',
           'Generada por la IA sobre resultados de la simulación, no sobre mediciones: no es evidencia de campo.'),
       descripcion = '[IA sobre simulación, no sobre mediciones] ' || COALESCE(descripcion, '')
 WHERE origen IS NULL AND tipo IN ('presion_baja', 'rotura_probable', 'demanda_anomala');

-- Lo que quede sin clasificar se trata como manual (calidad, edad del agua).
UPDATE alertas SET origen = 'manual' WHERE origen IS NULL;

ALTER TABLE alertas ALTER COLUMN origen SET DEFAULT 'manual';
ALTER TABLE alertas ALTER COLUMN origen SET NOT NULL;
ALTER TABLE alertas DROP CONSTRAINT IF EXISTS alertas_origen_check;
ALTER TABLE alertas ADD CONSTRAINT alertas_origen_check
    CHECK (origen IN ('simulacion', 'telemetria', 'ia_telemetria', 'ia_sobre_simulacion', 'manual'));
CREATE INDEX IF NOT EXISTS idx_alertas_origen ON alertas (origen, activa, created_at DESC);

-- -----------------------------------------------------------------------------
-- 4. Umbrales de presión en SQL leídos de audit_rules
-- -----------------------------------------------------------------------------
-- Misma selección que ServicioNormativo.presion_minima: regla activa de
-- presión en QMH cuyo rango de población contiene la de la red; si varias
-- aplican, la más exigente. Sin población o sin regla: NULL.
CREATE OR REPLACE FUNCTION presion_minima_red(p_red_id INTEGER) RETURNS NUMERIC
LANGUAGE sql STABLE AS $$
    SELECT r.valor_min
      FROM municipios m
      JOIN audit_rules r
        ON r.activo AND r.parametro = 'presion' AND r.escenario = 'qmh' AND r.valor_min IS NOT NULL
       AND (r.poblacion_min IS NULL OR m.poblacion >= r.poblacion_min)
       AND (r.poblacion_max IS NULL OR m.poblacion <= r.poblacion_max)
     WHERE m.id = p_red_id AND m.poblacion IS NOT NULL
     ORDER BY r.valor_min DESC
     LIMIT 1
$$;

CREATE OR REPLACE FUNCTION presion_maxima_estatica() RETURNS NUMERIC
LANGUAGE sql STABLE AS $$
    SELECT valor_max FROM audit_rules WHERE codigo = 'P_MAX_EST' AND activo
$$;

CREATE OR REPLACE VIEW vista_nodos_criticos AS
SELECT
    v.municipio_id,
    v.nodo_id,
    v.presion,
    v.nodo_tipo,
    v.elevacion,
    ST_X(v.geom) AS longitud,
    ST_Y(v.geom) AS latitud,
    CASE
        WHEN v.presion IS NULL THEN 'sin_datos'
        -- Embalses y tanques no tienen presión de servicio
        WHEN v.nodo_tipo <> 'junction' THEN 'no_aplica'
        WHEN v.presion < presion_minima_red(v.municipio_id) THEN 'critica_baja'
        WHEN v.presion > presion_maxima_estatica() THEN 'critica_alta'
        WHEN presion_minima_red(v.municipio_id) IS NULL THEN 'sin_regla'
        ELSE 'normal'
    END AS estado_presion
FROM vista_ultimos_resultados v;

-- Mismas columnas que antes. Se reescribe con subconsultas: la versión
-- anterior unía nodos × tuberías × resultados (producto cartesiano) y no
-- terminaba con redes reales.
CREATE OR REPLACE VIEW vista_resumen_municipio AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    m.nombre,
    (SELECT COUNT(*) FROM nodos n WHERE n.municipio_id = m.id) AS total_nodos,
    (SELECT COUNT(*) FROM tuberias t WHERE t.municipio_id = m.id) AS total_tuberias,
    (SELECT COUNT(DISTINCT r.nodo_id) FROM resultados_simulacion r WHERE r.municipio_id = m.id) AS nodos_simulados,
    u.presion_promedio,
    u.presion_min,
    u.presion_max,
    -- NULL (no 0) si la red no tiene población o no hay regla de presión mínima
    CASE WHEN presion_minima_red(m.id) IS NULL THEN NULL ELSE u.nodos_bajo END AS nodos_presion_baja,
    u.ultima_simulacion
FROM municipios m
LEFT JOIN LATERAL (
    SELECT ROUND(AVG(v.presion)::numeric, 2) AS presion_promedio,
           MIN(v.presion) AS presion_min,
           MAX(v.presion) AS presion_max,
           COUNT(DISTINCT CASE WHEN v.nodo_tipo = 'junction' AND v.presion < presion_minima_red(m.id)
                               THEN v.nodo_id END) AS nodos_bajo,
           MAX(v.timestamp) AS ultima_simulacion
      FROM vista_ultimos_resultados v
     WHERE v.municipio_id = m.id
) u ON TRUE;

-- Vista materializada de BI (sql/010_bi_materialized_views.sql, opcional):
-- si existe, se recrea con el umbral de audit_rules.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_matviews WHERE matviewname = 'mv_kpis_diarios_por_municipio') THEN
    DROP MATERIALIZED VIEW mv_kpis_diarios_por_municipio;
    CREATE MATERIALIZED VIEW mv_kpis_diarios_por_municipio AS
    SELECT
        m.id AS municipio_id,
        m.codigo,
        m.nombre,
        DATE(rs.timestamp) AS fecha,
        COUNT(DISTINCT rs.nodo_id) AS nodos_monitoreados,
        AVG(rs.presion) AS presion_promedio_mca,
        MIN(rs.presion) AS presion_minima_mca,
        MAX(rs.presion) AS presion_maxima_mca,
        PERCENTILE_CONT(0.10) WITHIN GROUP (ORDER BY rs.presion) AS presion_p10,
        PERCENTILE_CONT(0.90) WITHIN GROUP (ORDER BY rs.presion) AS presion_p90,
        COUNT(DISTINCT CASE WHEN rs.presion < presion_minima_red(m.id) THEN rs.nodo_id END) AS nodos_baja_presion,
        SUM(rs.demanda) AS demanda_total_ls
    FROM municipios m
    LEFT JOIN resultados_simulacion rs
        ON rs.municipio_id = m.id
        AND rs.timestamp > NOW() - INTERVAL '90 days'
    WHERE m.activo = TRUE
    GROUP BY m.id, m.codigo, m.nombre, DATE(rs.timestamp);
    CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_kpis_diarios
        ON mv_kpis_diarios_por_municipio (municipio_id, fecha);
    CREATE INDEX IF NOT EXISTS idx_mv_kpis_fecha
        ON mv_kpis_diarios_por_municipio (fecha DESC);
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_bi') THEN
      GRANT SELECT ON mv_kpis_diarios_por_municipio TO grafana_bi;
    END IF;
  END IF;
END $$;
