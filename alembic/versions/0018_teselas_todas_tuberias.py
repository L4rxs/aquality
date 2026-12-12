# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24b (pendiente de F24a): ``mvt_red_tuberias`` con ``?todas=1``.

Por debajo de la z13 la tesela de tuberías solo trae troncales (y bombas). En
``/watermain`` hay que elegir cualquier tubería, y hasta ahora la pantalla
descargaba en GeoJSON la geometría completa de la red para dibujarlas todas
hasta la z13. Con ``todas=1`` la misma función devuelve todas las tuberías de la
red en cualquier zoom: ``ST_AsMVTGeom`` ya las recorta y simplifica a la
cuadrícula de la tesela, así que el navegador solo guarda lo que se ve.

La autorización no cambia: Caddy sigue preguntando a la API por ``red``/``org``.
``downgrade()`` vuelve a la función de la revisión 0017.
"""

from __future__ import annotations

from alembic import op

revision = "0018_teselas_todas_tuberias"
down_revision = "0017_cartografia_red"
branch_labels = None
depends_on = None

FUNCION_0017 = """
CREATE OR REPLACE FUNCTION public.mvt_red_tuberias(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.red_id, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               p.anio_instalacion, p.tipo_valvula, p.estado_inicial, p.consigna,
               round(c.caudal_lps::numeric, 2) AS caudal_lps,
               round(c.velocidad_ms::numeric, 2) AS velocidad_ms,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
          LEFT JOIN caudales_tuberia c ON c.red_id = p.red_id AND c.tuberia_id = p.id
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND (
           CASE WHEN query->>'red' IS NOT NULL THEN p.red_id = (query->>'red')::integer
                ELSE p.red_id IN (SELECT r.id FROM redes r WHERE r.organizacion_id = (query->>'org')::integer)
           END)
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.tipo = 'pump'
                OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;
"""

FUNCION_NUEVA = """
CREATE OR REPLACE FUNCTION public.mvt_red_tuberias(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.red_id, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               p.anio_instalacion, p.tipo_valvula, p.estado_inicial, p.consigna,
               round(c.caudal_lps::numeric, 2) AS caudal_lps,
               round(c.velocidad_ms::numeric, 2) AS velocidad_ms,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
          LEFT JOIN caudales_tuberia c ON c.red_id = p.red_id AND c.tuberia_id = p.id
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND (
           CASE WHEN query->>'red' IS NOT NULL THEN p.red_id = (query->>'red')::integer
                ELSE p.red_id IN (SELECT r.id FROM redes r WHERE r.organizacion_id = (query->>'org')::integer)
           END)
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.tipo = 'pump' OR query->>'todas' = '1'
                OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;
"""


def upgrade() -> None:
    op.execute(FUNCION_NUEVA)


def downgrade() -> None:
    op.execute(FUNCION_0017)
