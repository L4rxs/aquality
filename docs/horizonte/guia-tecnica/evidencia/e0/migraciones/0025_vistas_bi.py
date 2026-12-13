# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0.8 (R-EST-04.03, R-EST-02.16): vistas de BI y rol ``grafana_bi`` en la cadena de Alembic.

``sql/legacy/010_bi_materialized_views.sql`` y ``011_bi_readonly_user.sql`` nunca
entraron en la cadena (nombres anteriores a F13, columnas que no existen y una
contraseña fija). Aquí se crean las seis vistas que refrescan
``api.tasks.bi_refresh_tasks`` y leen los tableros de ``grafana/provisioning``,
escritas contra el esquema actual:

- todas llevan ``red_id`` y ``organizacion_id``; las fechas se cortan en
  ``America/Bogota``; cada una tiene el índice único que exige
  ``REFRESH MATERIALIZED VIEW CONCURRENTLY``;
- ``mv_calidad_agua_resumen`` ya no llama "IRCA" al porcentaje de muestras que no
  cumplen (el IRCA de la Res. 2115 de 2007 es otro cálculo):
  ``pct_muestras_no_cumplen``;
- ``mv_riesgo_tuberias`` cuenta tuberías y roturas registradas: el esquema no tiene un
  puntaje de riesgo y aquí no se inventa uno.

Rol ``grafana_bi``: se crea **sin LOGIN y sin contraseña** (R-PRI-06); el ``init`` le
pone LOGIN y la contraseña de ``GRAFANA_BI_PASSWORD`` si está definida. Lee solo las
vistas y, de ``redes``, las columnas que usan los tableros (política
``aq_bi_lectura``). Las vistas materializadas no tienen RLS: el rol ``aquality_rls``
no recibe permisos sobre ellas (``aq_otorgar_rls`` no toca ``relkind = 'm'``).

``presion_minima_red(integer)`` recibe ``SET search_path = public, pg_temp``: desde
PostgreSQL 17, ``CREATE``/``REFRESH MATERIALIZED VIEW`` corren las funciones con un
``search_path`` seguro y la función no encontraba ``redes``.

``downgrade()`` borra vistas, permisos y política; el rol queda (es del servidor).
"""

from __future__ import annotations

from alembic import op

revision = "0025_vistas_bi"
down_revision = "0024_cuentas_servicio"
branch_labels = None
depends_on = None

VISTAS = (
    "mv_kpis_diarios_por_red",
    "mv_ianc_por_sector_diario",
    "mv_calidad_agua_resumen",
    "mv_alertas_por_tipo_semana",
    "mv_consumo_facturado_mensual",
    "mv_riesgo_tuberias",
)

ROL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_bi') THEN
        CREATE ROLE grafana_bi NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
END $$;
ALTER ROLE grafana_bi SET statement_timeout = '5s';
-- PostgreSQL 17+ evalúa las vistas materializadas (CREATE y REFRESH) con un search_path
-- seguro (pg_catalog, pg_temp): la función, que nombra `redes` sin esquema, necesita el suyo
ALTER FUNCTION presion_minima_red(integer) SET search_path = public, pg_temp;
"""

SQL_VISTAS = """
CREATE MATERIALIZED VIEW mv_kpis_diarios_por_red AS
SELECT r.id AS red_id, r.organizacion_id, r.codigo, r.nombre,
       (rs.timestamp AT TIME ZONE 'America/Bogota')::date AS fecha,
       count(DISTINCT rs.nodo_id) AS nodos_monitoreados,
       avg(rs.presion) AS presion_promedio_mca,
       min(rs.presion) AS presion_minima_mca,
       max(rs.presion) AS presion_maxima_mca,
       percentile_cont(0.10) WITHIN GROUP (ORDER BY rs.presion) AS presion_p10,
       percentile_cont(0.90) WITHIN GROUP (ORDER BY rs.presion) AS presion_p90,
       count(DISTINCT CASE WHEN rs.presion < presion_minima_red(r.id) THEN rs.nodo_id END) AS nodos_baja_presion,
       sum(rs.demanda) AS demanda_total_ls
  FROM redes r
  JOIN resultados_simulacion rs ON rs.red_id = r.id AND rs.timestamp > now() - interval '90 days'
 WHERE r.activo
 GROUP BY r.id, r.organizacion_id, r.codigo, r.nombre, (rs.timestamp AT TIME ZONE 'America/Bogota')::date;
CREATE UNIQUE INDEX uq_mv_kpis_diarios_por_red ON mv_kpis_diarios_por_red (red_id, fecha);

CREATE MATERIALIZED VIEW mv_ianc_por_sector_diario AS
SELECT sh.id AS sector_id, sh.red_id, r.organizacion_id, r.codigo, sh.nombre AS sector_nombre,
       (bh.timestamp AT TIME ZONE 'America/Bogota')::date AS fecha,
       avg(bh.caudal_entrada_ls) AS caudal_entrada_promedio,
       avg(bh.caudal_facturado_ls) AS caudal_facturado_promedio,
       avg(bh.caudal_perdido_ls) AS caudal_perdido_promedio,
       avg(bh.ianc_pct) AS ianc_promedio_pct,
       max(bh.ianc_pct) AS ianc_maximo_pct,
       bool_or(bh.alerta_regulatoria) AS alerta_regulatoria_activa
  FROM sectores_hidraulicos sh
  JOIN redes r ON r.id = sh.red_id
  JOIN balance_hidrico bh ON bh.sector_id = sh.id AND bh.timestamp > now() - interval '90 days'
 WHERE sh.activo
 GROUP BY sh.id, sh.red_id, r.organizacion_id, r.codigo, sh.nombre, (bh.timestamp AT TIME ZONE 'America/Bogota')::date;
CREATE UNIQUE INDEX uq_mv_ianc_por_sector_diario ON mv_ianc_por_sector_diario (sector_id, fecha);
CREATE INDEX idx_mv_ianc_por_sector_diario_red ON mv_ianc_por_sector_diario (red_id, fecha DESC);

CREATE MATERIALIZED VIEW mv_calidad_agua_resumen AS
SELECT r.id AS red_id, r.organizacion_id, r.codigo,
       date_trunc('week', rc.timestamp AT TIME ZONE 'America/Bogota') AS semana,
       count(*) AS muestras_totales,
       avg(rc.cloro_residual) AS cloro_promedio_mgl,
       min(rc.cloro_residual) AS cloro_minimo_mgl,
       max(rc.cloro_residual) AS cloro_maximo_mgl,
       count(*) FILTER (WHERE NOT rc.cumple_norma) AS muestras_no_cumplen,
       round(100.0 * count(*) FILTER (WHERE NOT rc.cumple_norma) / NULLIF(count(*), 0), 2) AS pct_muestras_no_cumplen,
       count(DISTINCT rc.nodo_id) FILTER (WHERE rc.tipo_alerta = 'cloro_bajo') AS nodos_cloro_bajo,
       count(DISTINCT rc.nodo_id) FILTER (WHERE rc.tipo_alerta = 'edad_alta') AS nodos_edad_alta
  FROM redes r
  JOIN resultados_calidad rc ON rc.red_id = r.id AND rc.timestamp > now() - interval '90 days'
 WHERE r.activo
 GROUP BY r.id, r.organizacion_id, r.codigo, date_trunc('week', rc.timestamp AT TIME ZONE 'America/Bogota');
CREATE UNIQUE INDEX uq_mv_calidad_agua_resumen ON mv_calidad_agua_resumen (red_id, semana);

CREATE MATERIALIZED VIEW mv_alertas_por_tipo_semana AS
SELECT r.id AS red_id, r.organizacion_id, r.codigo,
       date_trunc('week', a.created_at AT TIME ZONE 'America/Bogota') AS semana,
       a.tipo, a.severidad,
       count(*) AS total_alertas,
       count(*) FILTER (WHERE a.atendida_en IS NOT NULL) AS alertas_atendidas,
       round(100.0 * count(*) FILTER (WHERE a.atendida_en IS NOT NULL) / NULLIF(count(*), 0), 2)
           AS porcentaje_atendidas,
       avg(extract(epoch FROM (a.atendida_en - a.created_at)) / 3600)
           FILTER (WHERE a.atendida_en IS NOT NULL) AS horas_promedio_atencion
  FROM redes r
  JOIN alertas a ON a.red_id = r.id AND a.created_at > now() - interval '90 days'
 WHERE r.activo
 GROUP BY r.id, r.organizacion_id, r.codigo, date_trunc('week', a.created_at AT TIME ZONE 'America/Bogota'),
          a.tipo, a.severidad;
CREATE UNIQUE INDEX uq_mv_alertas_por_tipo_semana ON mv_alertas_por_tipo_semana (red_id, semana, tipo, severidad);

CREATE MATERIALIZED VIEW mv_consumo_facturado_mensual AS
SELECT r.id AS red_id, r.organizacion_id, r.codigo,
       df.periodo_ano AS periodo_anio, df.periodo_mes,
       count(DISTINCT df.conexion_id) AS conexiones_facturadas,
       sum(df.consumo_m3) AS consumo_total_m3,
       avg(df.consumo_m3) AS consumo_promedio_m3,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY df.consumo_m3) AS consumo_mediana_m3,
       count(*) FILTER (WHERE df.consumo_m3 = 0) AS conexiones_cero_consumo
  FROM redes r
  JOIN datos_facturacion df ON df.red_id = r.id
   AND make_date(df.periodo_ano, df.periodo_mes, 1) >= (date_trunc('month', now() AT TIME ZONE 'America/Bogota') - interval '12 months')::date
 WHERE r.activo
 GROUP BY r.id, r.organizacion_id, r.codigo, df.periodo_ano, df.periodo_mes;
CREATE UNIQUE INDEX uq_mv_consumo_facturado_mensual ON mv_consumo_facturado_mensual (red_id, periodo_anio, periodo_mes);

CREATE MATERIALIZED VIEW mv_riesgo_tuberias AS
SELECT r.id AS red_id, r.organizacion_id, r.codigo,
       count(t.id) AS total_tuberias,
       round(sum(t.longitud_m) / 1000.0, 3) AS longitud_total_km,
       count(t.id) FILTER (WHERE t.roturas_historicas > 0) AS tuberias_con_roturas,
       COALESCE(sum(t.roturas_historicas), 0) AS roturas_registradas,
       round(sum(t.longitud_m) FILTER (WHERE t.roturas_historicas > 0) / 1000.0, 3) AS km_con_roturas
  FROM redes r
  JOIN tuberias t ON t.red_id = r.id AND t.activo
 WHERE r.activo
 GROUP BY r.id, r.organizacion_id, r.codigo;
CREATE UNIQUE INDEX uq_mv_riesgo_tuberias ON mv_riesgo_tuberias (red_id);
COMMENT ON MATERIALIZED VIEW mv_riesgo_tuberias IS
    'E0.8: tuberías y roturas registradas por red. Sin puntaje de riesgo: el esquema no lo tiene';
"""


def upgrade() -> None:
    op.execute(ROL)
    op.execute(SQL_VISTAS)
    op.execute("DO $$ BEGIN EXECUTE format('GRANT CONNECT ON DATABASE %I TO grafana_bi', current_database()); END $$")
    op.execute("GRANT USAGE ON SCHEMA public TO grafana_bi")
    for vista in VISTAS:
        op.execute(f"GRANT SELECT ON {vista} TO grafana_bi")
    # Variable "red" de los tableros: SELECT id, nombre FROM redes WHERE activo
    op.execute("GRANT SELECT (id, codigo, nombre, activo, organizacion_id) ON redes TO grafana_bi")
    op.execute("CREATE POLICY aq_bi_lectura ON redes FOR SELECT TO grafana_bi USING (true)")


def downgrade() -> None:
    op.execute("ALTER FUNCTION presion_minima_red(integer) RESET search_path")
    op.execute("DROP POLICY aq_bi_lectura ON redes")
    op.execute("REVOKE SELECT (id, codigo, nombre, activo, organizacion_id) ON redes FROM grafana_bi")
    for vista in VISTAS:
        op.execute(f"DROP MATERIALIZED VIEW {vista}")
    op.execute("REVOKE USAGE ON SCHEMA public FROM grafana_bi")
    op.execute("DO $$ BEGIN EXECUTE format('REVOKE CONNECT ON DATABASE %I FROM grafana_bi', current_database()); END $$")
