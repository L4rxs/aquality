# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0i4: map tiles with their layers, attributes and query parameters in English (ADR 0018).

Only ``CREATE OR REPLACE`` of the two functions Martin publishes; no table or row is touched:

- layers: ``mvt_nodos`` → ``mvt_nodes`` and ``mvt_tuberias`` → ``mvt_pipes``;
- attributes: the names of the columns (``network_id``, ``type``, ``diameter_mm``…);
- parameters: ``?red=`` → ``?network=`` and ``?todas=1`` → ``?all=1`` (``org`` and ``v`` stay).

It is deployed together with ``martin/config.yaml``, the API and the interface: a layer or an
attribute that does not match leaves the map empty without any error. ``downgrade()`` restores
the functions of ``0020b``.
"""

from __future__ import annotations

from alembic import op

revision = "0020c_mvt_english"
down_revision = "0020b_english_schema"
branch_labels = None
depends_on = None

_FILTER = """(
           CASE WHEN query->>'network' IS NOT NULL THEN {a}.network_id = (query->>'network')::integer
                ELSE {a}.network_id IN (SELECT r.id FROM networks r WHERE r.organization_id = (query->>'org')::integer)
           END)"""

_FILTER_0020B = """(
           CASE WHEN query->>'red' IS NOT NULL THEN {a}.network_id = (query->>'red')::integer
                ELSE {a}.network_id IN (SELECT r.id FROM networks r WHERE r.organization_id = (query->>'org')::integer)
           END)"""

NODES = f"""
CREATE OR REPLACE FUNCTION public.mvt_network_nodes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_nodes', 4096, 'geom')
      FROM (
        SELECT n.id, n.network_id, n.type, n.elevation, n.sector,
               CASE
                 WHEN upper(n.tag) ~ '(HIDRANTE|HYDRANT)' THEN 'hidrante'
                 WHEN upper(n.tag) ~ '(MACROMEDIDOR|MEDIDOR|METER)' THEN 'medidor'
                 WHEN upper(n.tag) ~ '(SENSOR|LOGGER)' THEN 'sensor'
               END AS element,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodes n
         WHERE n.is_active = true
           AND n.geom IS NOT NULL
           AND {_FILTER.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.type) IN ('tank', 'reservoir'))
      ) t
$$"""

PIPES = f"""
CREATE OR REPLACE FUNCTION public.mvt_network_pipes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_pipes', 4096, 'geom')
      FROM (
        SELECT p.id, p.network_id, p.type, p.diameter_mm, p.material,
               p.past_breaks AS risk_score,
               p.installation_year, p.valve_type,
               p.initial_status, p.setpoint,
               round(c.flow_lps::numeric, 2) AS flow_lps,
               round(c.velocity_ms::numeric, 2) AS velocity_ms,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM pipes p
          LEFT JOIN pipe_flows c ON c.network_id = p.network_id AND c.pipe_id = p.id
         WHERE p.is_active = true
           AND p.geom IS NOT NULL
           AND {_FILTER.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.type = 'pump' OR query->>'all' = '1'
                OR COALESCE(p.diameter_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$$"""

NODES_0020B = f"""
CREATE OR REPLACE FUNCTION public.mvt_network_nodes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.network_id AS red_id, n.type AS tipo, n.elevation AS elevacion, n.sector,
               CASE
                 WHEN upper(n.tag) ~ '(HIDRANTE|HYDRANT)' THEN 'hidrante'
                 WHEN upper(n.tag) ~ '(MACROMEDIDOR|MEDIDOR|METER)' THEN 'medidor'
                 WHEN upper(n.tag) ~ '(SENSOR|LOGGER)' THEN 'sensor'
               END AS elemento,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodes n
         WHERE n.is_active = true
           AND n.geom IS NOT NULL
           AND {_FILTER_0020B.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.type) IN ('tank', 'reservoir'))
      ) t
$$"""

PIPES_0020B = f"""
CREATE OR REPLACE FUNCTION public.mvt_network_pipes(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.network_id AS red_id, p.type AS tipo, p.diameter_mm AS diametro_mm, p.material,
               p.past_breaks AS riesgo_score,
               p.installation_year AS anio_instalacion, p.valve_type AS tipo_valvula,
               p.initial_status AS estado_inicial, p.setpoint AS consigna,
               round(c.flow_lps::numeric, 2) AS caudal_lps,
               round(c.velocity_ms::numeric, 2) AS velocidad_ms,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM pipes p
          LEFT JOIN pipe_flows c ON c.network_id = p.network_id AND c.pipe_id = p.id
         WHERE p.is_active = true
           AND p.geom IS NOT NULL
           AND {_FILTER_0020B.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.type = 'pump' OR query->>'todas' = '1'
                OR COALESCE(p.diameter_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$$"""


def upgrade() -> None:
    op.execute(NODES)
    op.execute(PIPES)


def downgrade() -> None:
    op.execute(NODES_0020B)
    op.execute(PIPES_0020B)
