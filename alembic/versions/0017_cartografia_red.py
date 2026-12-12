# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F24a: atributos para la cartografía de la red (simbología por tipo y flujo animado).

- ``tuberias.tipo_valvula`` (PRV, PSV, PBV, FCV, TCV, GPV), ``tuberias.estado_inicial``
  (``abierta``, ``cerrada`` o ``activa``, de ``[STATUS]``) y ``tuberias.consigna`` (el
  ajuste de la válvula en las unidades del modelo). Sin dato quedan en NULL: el mapa
  dibuja entonces el símbolo genérico de válvula, nunca un tipo inventado.
- ``nodos.etiqueta``: la etiqueta cruda del nudo en ``[TAGS]``. De ella sale el
  elemento que el mapa dibuja con símbolo propio (hidrante, sensor, medidor); el sector
  sigue en ``nodos.sector``.
- ``caudales_tuberia``: caudal medio con signo (L/s) y velocidad media (m/s) de cada
  enlace en la ventana de la última simulación que los escribió. El signo dice el
  sentido respecto al dibujo de la tubería (de ``nodo_inicio`` a ``nodo_fin``).
- Las funciones de teselas ``mvt_red_nodos`` y ``mvt_red_tuberias`` devuelven esos
  atributos (y ``elemento`` calculado). Las bombas viajan también por debajo de la z13.

``downgrade()`` vuelve a las funciones de la revisión 0016 y quita columnas y tabla.
"""

from __future__ import annotations

from alembic import op

revision = "0017_cartografia_red"
down_revision = "0016_organizaciones_rls"
branch_labels = None
depends_on = None

_FILTRO_TESELA = """(
           CASE WHEN query->>'red' IS NOT NULL THEN {a}.red_id = (query->>'red')::integer
                ELSE {a}.red_id IN (SELECT r.id FROM redes r WHERE r.organizacion_id = (query->>'org')::integer)
           END)"""

# Palabras de [TAGS] que nombran un elemento con símbolo propio (mismo criterio que
# api.services.ingesta.sectores.ETIQUETAS_NO_SECTOR, que las excluye de los sectores).
_ELEMENTO = """CASE
                 WHEN upper(n.etiqueta) ~ '(HIDRANTE|HYDRANT)' THEN 'hidrante'
                 WHEN upper(n.etiqueta) ~ '(MACROMEDIDOR|MEDIDOR|METER)' THEN 'medidor'
                 WHEN upper(n.etiqueta) ~ '(SENSOR|LOGGER)' THEN 'sensor'
               END"""

FUNCIONES_NUEVAS = f"""
CREATE OR REPLACE FUNCTION public.mvt_red_nodos(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.red_id, n.tipo, n.elevacion, n.sector,
               {_ELEMENTO} AS elemento,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodos n
         WHERE n.activo = true
           AND n.geom IS NOT NULL
           AND {_FILTRO_TESELA.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.tipo) IN ('tank', 'reservoir'))
      ) t
$function$;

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
           AND {_FILTRO_TESELA.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR p.tipo = 'pump'
                OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;
"""

FUNCIONES_0016 = f"""
CREATE OR REPLACE FUNCTION public.mvt_red_nodos(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.red_id, n.tipo, n.elevacion, n.sector,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodos n
         WHERE n.activo = true
           AND n.geom IS NOT NULL
           AND {_FILTRO_TESELA.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.tipo) IN ('tank', 'reservoir'))
      ) t
$function$;

CREATE OR REPLACE FUNCTION public.mvt_red_tuberias(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.red_id, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND {_FILTRO_TESELA.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;
"""

POLITICA_RED = "red_id = ANY ((SELECT aq_redes_visibles())::integer[])"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE tuberias
            ADD COLUMN tipo_valvula VARCHAR(8)
                CHECK (tipo_valvula IN ('PRV', 'PSV', 'PBV', 'FCV', 'TCV', 'GPV')),
            ADD COLUMN estado_inicial VARCHAR(10)
                CHECK (estado_inicial IN ('abierta', 'cerrada', 'activa')),
            ADD COLUMN consigna NUMERIC(12, 4);
        COMMENT ON COLUMN tuberias.tipo_valvula IS 'F24a: tipo EPANET de la válvula (NULL: sin dato o no es válvula)';
        COMMENT ON COLUMN tuberias.estado_inicial IS 'F24a: estado inicial de [STATUS] (abierta, cerrada, activa)';
        COMMENT ON COLUMN tuberias.consigna IS 'F24a: ajuste de la válvula en las unidades del modelo';

        ALTER TABLE nodos ADD COLUMN etiqueta VARCHAR(64);
        COMMENT ON COLUMN nodos.etiqueta IS 'F24a: etiqueta cruda del nudo en [TAGS] (hidrante, sensor, sector...)';

        CREATE TABLE caudales_tuberia (
            red_id INTEGER NOT NULL,
            tuberia_id VARCHAR(50) NOT NULL,
            caudal_lps DOUBLE PRECISION,
            velocidad_ms DOUBLE PRECISION,
            simulacion_id INTEGER REFERENCES simulaciones(id) ON DELETE SET NULL,
            actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (red_id, tuberia_id),
            FOREIGN KEY (red_id, tuberia_id) REFERENCES tuberias(red_id, id) ON DELETE CASCADE
        );
        COMMENT ON TABLE caudales_tuberia IS
            'F24a: caudal medio con signo (L/s, + de nodo_inicio a nodo_fin) y velocidad media de la última simulación';
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON caudales_tuberia TO aquality_rls")
    op.execute("ALTER TABLE caudales_tuberia ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY aq_aislamiento ON caudales_tuberia TO aquality_rls USING ({POLITICA_RED})")
    op.execute(FUNCIONES_NUEVAS)


def downgrade() -> None:
    op.execute(FUNCIONES_0016)
    op.execute("""
        DROP TABLE caudales_tuberia;
        ALTER TABLE nodos DROP COLUMN etiqueta;
        ALTER TABLE tuberias DROP COLUMN tipo_valvula, DROP COLUMN estado_inicial, DROP COLUMN consigna;
    """)
