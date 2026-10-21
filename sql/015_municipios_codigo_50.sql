-- 015: ampliar municipios.codigo a VARCHAR(50).
-- El endpoint POST /api/v1/redes/upload-inp acepta codigo_red de 2-50 caracteres
-- (derivado del nombre de la red cuando no se envia codigo). Con VARCHAR(20) los
-- nombres reales (>20 chars, ej. red_cerete_profesional_v9) rompian el INSERT con
-- StringDataRightTruncation -> 500 sin cabeceras CORS -> "Network Error" en el UI.
--
-- La columna tiene dependientes (vista_resumen_municipio y, si se aplico el
-- 010, las vistas materializadas mv_*): hay que recrearlos alrededor del ALTER.
-- En BDs frescas (init docker) solo existe la vista; las matviews del 010 no se
-- crean en el init (ver docker-compose.yml), por eso van como DROP IF EXISTS.

DROP VIEW IF EXISTS vista_resumen_municipio;
DROP MATERIALIZED VIEW IF EXISTS mv_kpis_diarios_por_municipio;
DROP MATERIALIZED VIEW IF EXISTS mv_ianc_por_sector_diario;
DROP MATERIALIZED VIEW IF EXISTS mv_calidad_agua_resumen;
DROP MATERIALIZED VIEW IF EXISTS mv_alertas_por_tipo_semana;
DROP MATERIALIZED VIEW IF EXISTS mv_consumo_facturado_mensual;
DROP MATERIALIZED VIEW IF EXISTS mv_riesgo_tuberias;

ALTER TABLE IF EXISTS municipios ALTER COLUMN codigo TYPE VARCHAR(50);

CREATE OR REPLACE VIEW vista_resumen_municipio AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    m.nombre,
    COUNT(DISTINCT n.id) AS total_nodos,
    COUNT(DISTINCT t.id) AS total_tuberias,
    COUNT(DISTINCT r.nodo_id) AS nodos_simulados,
    ROUND(AVG(v.presion)::numeric, 2) AS presion_promedio,
    MIN(v.presion) AS presion_min,
    MAX(v.presion) AS presion_max,
    COUNT(DISTINCT CASE WHEN v.presion < 10 THEN v.nodo_id END) AS nodos_presion_baja,
    MAX(v.timestamp) AS ultima_simulacion
FROM municipios m
LEFT JOIN nodos n ON n.municipio_id = m.id
LEFT JOIN tuberias t ON t.municipio_id = m.id
LEFT JOIN vista_ultimos_resultados v ON v.municipio_id = m.id
LEFT JOIN resultados_simulacion r ON r.municipio_id = m.id
GROUP BY m.id, m.codigo, m.nombre;

-- NOTA: si el 010_bi_materialized_views.sql se aplico en esta BD, re-ejecutarlo
-- tras esta migracion para recrear las matviews (mas REFRESH + grants del 011).
