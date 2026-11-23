-- =============================================================================
-- Vistas Materializadas / Queries para Vector Tiles (Martin)
-- =============================================================================
-- Solo atributos estaticos para no regenerar el tile en cada simulacion
-- El estado hidraulico se trae como overlay via GeoJSON

-- Vista para tuberias (edges)
CREATE OR REPLACE VIEW mvt_tuberias AS
SELECT
    id,
    municipio_id,
    tipo,
    diametro_mm,
    material,
    roturas_historicas AS riesgo_score,
    geom
FROM tuberias
WHERE activo = true;

-- Vista para nodos (nodes)
CREATE OR REPLACE VIEW mvt_nodos AS
SELECT
    id,
    municipio_id,
    tipo,
    elevacion,
    geom
FROM nodos
WHERE activo = true;

-- Permisos para el rol historico de desarrollo, solo si existe. En produccion
-- Martin se conecta con el mismo usuario que crea las vistas (F1).
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bmuser') THEN
        GRANT SELECT ON mvt_tuberias TO bmuser;
        GRANT SELECT ON mvt_nodos TO bmuser;
    END IF;
END $$;
