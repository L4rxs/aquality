-- Usuario read-only para Grafana BI (defensa en profundidad)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'grafana_bi') THEN
        CREATE ROLE grafana_bi WITH LOGIN PASSWORD 'CambiarEstaPassword2025!';
    END IF;
END
$$;

-- Permisos: solo SELECT en vistas materializadas
GRANT CONNECT ON DATABASE bluemetrics TO grafana_bi;
GRANT USAGE ON SCHEMA public TO grafana_bi;

-- Solo lectura en vistas materializadas
GRANT SELECT ON mv_kpis_diarios_por_municipio TO grafana_bi;
GRANT SELECT ON mv_ianc_por_sector_diario TO grafana_bi;
GRANT SELECT ON mv_calidad_agua_resumen TO grafana_bi;
GRANT SELECT ON mv_alertas_por_tipo_semana TO grafana_bi;
GRANT SELECT ON mv_consumo_facturado_mensual TO grafana_bi;
GRANT SELECT ON mv_riesgo_tuberias TO grafana_bi;

-- Tablas auxiliares necesarias (municipios, sectores)
GRANT SELECT ON municipios TO grafana_bi;
GRANT SELECT ON sectores_hidraulicos TO grafana_bi;
GRANT SELECT ON plantillas_reportes TO grafana_bi;

-- Timeout de statement (5 segundos máximo por query)
ALTER ROLE grafana_bi SET statement_timeout = '5000';
