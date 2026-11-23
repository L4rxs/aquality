-- ═══════════════════════════════════════════════════════
-- Fase 10.3 — BI Self-Service: Vistas Materializadas
-- ═══════════════════════════════════════════════════════
-- IMPORTANTE: Estas vistas se actualizan cada hora via Celery.
-- NO consultar tablas transaccionales directamente desde Grafana.
-- Requiere sql/025_ia_honesta_umbrales.sql (presion_minima_red).
-- ═══════════════════════════════════════════════════════

-- 1. KPIs diarios por municipio (presión, calidad, alertas)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_kpis_diarios_por_municipio AS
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
    -- Umbral de audit_rules según la población (función de sql/025; F5)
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

-- 2. IANC por sector y día
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_ianc_por_sector_diario AS
SELECT
    sh.id AS sector_id,
    sh.municipio_id,
    m.codigo AS municipio_codigo,
    sh.nombre AS sector_nombre,
    DATE(bh.timestamp) AS fecha,
    AVG(bh.caudal_entrada_ls) AS caudal_entrada_promedio,
    AVG(bh.caudal_facturado_ls) AS caudal_facturado_promedio,
    AVG(bh.caudal_perdido_ls) AS caudal_perdido_promedio,
    AVG(bh.ianc_pct) AS ianc_promedio_pct,
    MAX(bh.ianc_pct) AS ianc_maximo_pct,
    BOOL_OR(bh.alerta_regulatoria) AS alerta_regulatoria_activa
FROM sectores_hidraulicos sh
JOIN municipios m ON m.id = sh.municipio_id
LEFT JOIN balance_hidrico bh
    ON bh.sector_id = sh.id
    AND bh.timestamp > NOW() - INTERVAL '90 days'
WHERE sh.activo = TRUE
GROUP BY sh.id, sh.municipio_id, m.codigo, sh.nombre, DATE(bh.timestamp);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_ianc_sector
    ON mv_ianc_por_sector_diario (sector_id, fecha);

CREATE INDEX IF NOT EXISTS idx_mv_ianc_mun_fecha
    ON mv_ianc_por_sector_diario (municipio_id, fecha DESC);

-- 3. Calidad del agua (resumen semanal)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_calidad_agua_resumen AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    DATE_TRUNC('week', rc.timestamp) AS semana,
    COUNT(*) AS muestras_totales,
    AVG(rc.cloro_residual) AS cloro_promedio_mgl,
    MIN(rc.cloro_residual) AS cloro_minimo_mgl,
    MAX(rc.cloro_residual) AS cloro_maximo_mgl,
    COUNT(CASE WHEN NOT rc.cumple_norma THEN 1 END) AS muestras_no_cumplen,
    ROUND(
        100.0 * COUNT(CASE WHEN NOT rc.cumple_norma THEN 1 END) / NULLIF(COUNT(*), 0),
        2
    ) AS irca_pct,
    COUNT(DISTINCT CASE WHEN rc.tipo_alerta = 'cloro_bajo' THEN rc.nodo_id END) AS nodos_cloro_bajo,
    COUNT(DISTINCT CASE WHEN rc.tipo_alerta = 'edad_alta' THEN rc.nodo_id END) AS nodos_edad_alta
FROM municipios m
LEFT JOIN resultados_calidad rc
    ON rc.municipio_id = m.id
    AND rc.timestamp > NOW() - INTERVAL '90 days'
WHERE m.activo = TRUE
GROUP BY m.id, m.codigo, DATE_TRUNC('week', rc.timestamp);

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_calidad_semana
    ON mv_calidad_agua_resumen (municipio_id, semana);

-- 4. Alertas por tipo y semana
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_alertas_por_tipo_semana AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    DATE_TRUNC('week', a.creada_en) AS semana,
    a.tipo,
    a.severidad,
    COUNT(*) AS total_alertas,
    COUNT(CASE WHEN a.atendida_en IS NOT NULL THEN 1 END) AS alertas_atendidas,
    ROUND(
        100.0 * COUNT(CASE WHEN a.atendida_en IS NOT NULL THEN 1 END) / NULLIF(COUNT(*), 0),
        2
    ) AS porcentaje_atendidas,
    AVG(EXTRACT(EPOCH FROM (a.atendida_en - a.creada_en)) / 3600)
        FILTER (WHERE a.atendida_en IS NOT NULL) AS horas_promedio_atencion
FROM municipios m
LEFT JOIN alertas a
    ON a.municipio_id = m.id
    AND a.creada_en > NOW() - INTERVAL '90 days'
WHERE m.activo = TRUE
GROUP BY m.id, m.codigo, DATE_TRUNC('week', a.creada_en), a.tipo, a.severidad;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_alertas_tipo
    ON mv_alertas_por_tipo_semana (municipio_id, semana, tipo, severidad);

CREATE INDEX IF NOT EXISTS idx_mv_alertas_semana
    ON mv_alertas_por_tipo_semana (semana DESC);

-- 5. Consumo facturado mensual
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_consumo_facturado_mensual AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    df.periodo_anio,
    df.periodo_mes,
    COUNT(DISTINCT df.conexion_id) AS conexiones_facturadas,
    SUM(df.consumo_m3) AS consumo_total_m3,
    AVG(df.consumo_m3) AS consumo_promedio_m3,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY df.consumo_m3) AS consumo_mediana_m3,
    COUNT(CASE WHEN df.consumo_m3 = 0 THEN 1 END) AS conexiones_cero_consumo
FROM municipios m
LEFT JOIN datos_facturacion df
    ON df.municipio_id = m.id
    AND (df.periodo_anio, df.periodo_mes) >= (
        EXTRACT(YEAR FROM NOW() - INTERVAL '12 months'),
        EXTRACT(MONTH FROM NOW() - INTERVAL '12 months')
    )
WHERE m.activo = TRUE
GROUP BY m.id, m.codigo, df.periodo_anio, df.periodo_mes;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_consumo_mensual
    ON mv_consumo_facturado_mensual (municipio_id, periodo_anio, periodo_mes);

-- 6. Score de riesgo de tuberías (snapshot)
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_riesgo_tuberias AS
SELECT
    t.municipio_id,
    m.codigo,
    COUNT(*) AS total_tuberias,
    AVG(t.riesgo_score) AS riesgo_promedio,
    COUNT(CASE WHEN t.riesgo_score >= 0.8 THEN 1 END) AS riesgo_alto,
    COUNT(CASE WHEN t.riesgo_score >= 0.6 AND t.riesgo_score < 0.8 THEN 1 END) AS riesgo_medio,
    COUNT(CASE WHEN t.riesgo_score < 0.6 THEN 1 END) AS riesgo_bajo,
    SUM(t.longitud_m) FILTER (WHERE t.riesgo_score >= 0.8) AS km_riesgo_alto
FROM tuberias t
JOIN municipios m ON m.id = t.municipio_id
GROUP BY t.municipio_id, m.codigo;

CREATE UNIQUE INDEX IF NOT EXISTS idx_mv_riesgo_tuberias
    ON mv_riesgo_tuberias (municipio_id);
