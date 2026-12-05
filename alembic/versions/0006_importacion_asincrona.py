# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Paso 0A de F27: informe previo asíncrono, teselas por red y versión, y sectores.

Hallazgos de la verificación de F25 + F26 + F8 en el PC del usuario con la red
de demostración ``cerete_demo_v10`` (4.981 nodos):

- **Informe previo asíncrono.** El análisis de esa red tardó 37,5 s y el cliente
  HTTP del frontend corta a los 30 s. Ahora ``POST /redes/importaciones`` solo
  guarda el archivo y encola el análisis; ``importaciones_red`` admite los
  estados ``analizando`` y ``error``, guarda el ``task_id``, el progreso por
  etapa y el motivo del error, y el informe queda vacío mientras se analiza.
- **Teselas por red y por versión.** Martin guarda las teselas en una caché en
  memoria y una red recién importada no se veía hasta reiniciarlo. Las
  funciones ``mvt_red_nodos`` y ``mvt_red_tuberias`` sirven las teselas de UNA
  red (parámetro ``red``) y el frontend agrega ``v`` = ``municipios.teselas_version``:
  la caché de Martin distingue la cadena de consulta de las fuentes de función
  (comprobado con Martin 1.16.1), así que una versión nueva nunca recibe una
  tesela vieja. La versión cambia en cada importación (``epanet.importer``).
  Además, nivel de detalle por zoom para no cargar en el navegador lo que no se
  ve: por debajo de la z13 solo tanques, embalses y tuberías troncales
  (≥ 150 mm); por debajo de la z11, solo tuberías ≥ 300 mm. La capa dentro de
  la tesela se sigue llamando ``mvt_nodos`` / ``mvt_tuberias``, como en las
  vistas, para que los estilos del mapa no cambien.
- **Sectores de ``[TAGS]``.** ``nodos.sector`` guarda la etiqueta de sector del
  modelo (p. ej. ``Z1``…``Z5``) y ``sectores_hidraulicos`` (ya existía, sin uso)
  recibe un polígono por sector con su código y la cantidad de nodos.

Revisión: 0006_importacion_asincrona
Anterior: 0005_particionado_mensual
Creada: 2026-12-05
"""

from sqlalchemy import text

from alembic import op

revision = "0006_importacion_asincrona"
down_revision = "0005_particionado_mensual"
branch_labels = None
depends_on = None

# Nivel de detalle por zoom (comentado arriba). Mismos atributos que las vistas
# mvt_nodos y mvt_tuberias de la revisión base.
FUNCION_NODOS = """
CREATE OR REPLACE FUNCTION mvt_red_nodos(z integer, x integer, y integer, query json)
RETURNS bytea AS $$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.municipio_id, n.tipo, n.elevacion, n.sector,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodos n
         WHERE n.activo = true
           AND n.geom IS NOT NULL
           AND n.municipio_id = (query->>'red')::integer
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.tipo) IN ('tank', 'reservoir'))
      ) t
$$ LANGUAGE sql STABLE PARALLEL SAFE
"""

FUNCION_TUBERIAS = """
CREATE OR REPLACE FUNCTION mvt_red_tuberias(z integer, x integer, y integer, query json)
RETURNS bytea AS $$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.municipio_id, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND p.municipio_id = (query->>'red')::integer
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$$ LANGUAGE sql STABLE PARALLEL SAFE
"""


def upgrade() -> None:
    """Estados del análisis, versión de teselas, funciones MVT por red y sector de los nodos."""
    op.execute(
        text("""
        ALTER TABLE importaciones_red
            ALTER COLUMN informe DROP NOT NULL,
            ADD COLUMN IF NOT EXISTS task_id VARCHAR(64),
            ADD COLUMN IF NOT EXISTS progreso JSONB,
            ADD COLUMN IF NOT EXISTS error TEXT,
            ADD COLUMN IF NOT EXISTS analizado_en TIMESTAMPTZ
    """)
    )
    op.execute(text("ALTER TABLE importaciones_red DROP CONSTRAINT IF EXISTS importaciones_red_estado_check"))
    op.execute(
        text("""
        ALTER TABLE importaciones_red ADD CONSTRAINT importaciones_red_estado_check
            CHECK (estado IN ('analizando', 'error', 'pendiente', 'confirmada', 'descartada'))
    """)
    )
    op.execute(
        text(
            "COMMENT ON COLUMN importaciones_red.progreso IS "
            "'Etapa del análisis previo en curso: {etapa, porcentaje, mensaje} (paso 0A de F27).'"
        )
    )
    op.execute(
        text("""
        ALTER TABLE municipios
            ADD COLUMN IF NOT EXISTS teselas_version VARCHAR(32) NOT NULL DEFAULT 'inicial'
    """)
    )
    # Las redes que ya existían quedan con 'inicial' (determinista: una base
    # legada y una nueva siguen siendo idénticas, F9); las nuevas y cada
    # importación toman una versión al azar. La URL también lleva ?red=<id>.
    op.execute(
        text(
            "ALTER TABLE municipios ALTER COLUMN teselas_version "
            "SET DEFAULT substr(md5(random()::text || clock_timestamp()::text), 1, 12)"
        )
    )
    op.execute(
        text(
            "COMMENT ON COLUMN municipios.teselas_version IS "
            "'Cambia en cada importación del modelo; va en la URL de las teselas (?v=) para no servir "
            "teselas viejas de la caché de Martin (paso 0A de F27).'"
        )
    )
    op.execute(text("ALTER TABLE nodos ADD COLUMN IF NOT EXISTS sector VARCHAR(64)"))
    op.execute(text("COMMENT ON COLUMN nodos.sector IS 'Sector del modelo según [TAGS] (paso 0A de F27).'"))
    op.execute(
        text("""
        ALTER TABLE sectores_hidraulicos
            ADD COLUMN IF NOT EXISTS codigo VARCHAR(64),
            ADD COLUMN IF NOT EXISTS nodos INTEGER,
            ADD COLUMN IF NOT EXISTS origen VARCHAR(20) NOT NULL DEFAULT 'manual'
    """)
    )
    op.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_sectores_red_codigo "
            "ON sectores_hidraulicos (municipio_id, codigo) WHERE codigo IS NOT NULL"
        )
    )
    # Los sectores salen del modelo (como nodos y tuberías): al borrar la red se
    # borran con ella. Antes la clave foránea no lo permitía y la red quedaba.
    op.execute(
        text("""
        ALTER TABLE sectores_hidraulicos
            DROP CONSTRAINT IF EXISTS sectores_hidraulicos_municipio_id_fkey,
            ADD CONSTRAINT sectores_hidraulicos_municipio_id_fkey
                FOREIGN KEY (municipio_id) REFERENCES municipios(id) ON DELETE CASCADE
    """)
    )
    op.execute(text(FUNCION_NODOS))
    op.execute(text(FUNCION_TUBERIAS))
    for fn in ("mvt_red_nodos", "mvt_red_tuberias"):
        op.execute(
            text(
                f"COMMENT ON FUNCTION {fn}(integer, integer, integer, json) IS "
                "'Teselas de una red (?red=<id>&v=<teselas_version>) con nivel de detalle por zoom (F27).'"
            )
        )
    # EXECUTE de una función nueva ya es de PUBLIC: Martin las lee con cualquier rol.


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
