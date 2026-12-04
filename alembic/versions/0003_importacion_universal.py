# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""Importación universal de modelos .inp (F25).

- ``municipios.es_demostracion``: la red es una red de demostración (no es el
  modelo del operador); la interfaz y los PDF lo muestran. Se marcan las redes
  de Cereté del repositorio (``cerete`` y ``red_cerete_profesional_v9``),
  decisión del usuario del 28-nov-2026.
- ``municipios.crs_origen`` y ``municipios.georreferencia``: sistema de
  coordenadas del modelo (``EPSG:9377``, ``LOCAL`` o ``SIN_COORDENADAS``) y cómo
  se lleva a WGS84 (EPSG del catálogo o puntos de control). La red operativa se
  guarda reproyectada a WGS84; el ``.inp`` conserva sus coordenadas originales.
  NULL en las redes anteriores a F25 (se leen como WGS84, como siempre).
- ``importaciones_red``: el archivo subido, su informe previo y la decisión del
  usuario. Una red solo se crea o se reemplaza al confirmar la importación.
- ``nodos.geom`` admite NULL: una red sin coordenadas se importa y se simula,
  pero no se dibuja en el mapa.

Revisión: 0003_importacion_universal
Anterior: 0002_enlace_visita_reimprimible
Creada: 2026-12-03
"""

from sqlalchemy import text

from alembic import op

revision = "0003_importacion_universal"
down_revision = "0002_enlace_visita_reimprimible"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Columnas de la red, tabla de importaciones y geometría opcional de los nodos."""
    op.execute(
        text("""
        ALTER TABLE municipios
            ADD COLUMN IF NOT EXISTS es_demostracion BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS crs_origen VARCHAR(20),
            ADD COLUMN IF NOT EXISTS georreferencia JSONB
    """)
    )
    op.execute(
        text(
            "COMMENT ON COLUMN municipios.es_demostracion IS "
            "'Red de demostración: no es el modelo del operador. Se muestra en la interfaz y en los PDF (F25).'"
        )
    )
    op.execute(
        text(
            "COMMENT ON COLUMN municipios.georreferencia IS "
            "'Cómo se llevan las coordenadas del .inp a WGS84: {metodo: epsg|puntos_control|sin_coordenadas, ...}. "
            "NULL = red anterior a F25, coordenadas en WGS84.'"
        )
    )
    op.execute(
        text("UPDATE municipios SET es_demostracion = TRUE WHERE codigo IN ('cerete', 'red_cerete_profesional_v9')")
    )
    op.execute(text("ALTER TABLE nodos ALTER COLUMN geom DROP NOT NULL"))
    op.execute(
        text("""
        CREATE TABLE IF NOT EXISTS importaciones_red (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            usuario_id INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
            nombre_archivo TEXT NOT NULL,
            sha256 CHAR(64) NOT NULL,
            contenido BYTEA NOT NULL,
            informe JSONB NOT NULL,
            estado VARCHAR(20) NOT NULL DEFAULT 'pendiente'
                CHECK (estado IN ('pendiente', 'confirmada', 'descartada')),
            red_id INTEGER REFERENCES municipios(id) ON DELETE SET NULL,
            decision JSONB,
            creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            confirmado_en TIMESTAMPTZ
        )
    """)
    )
    op.execute(text("CREATE INDEX IF NOT EXISTS idx_importaciones_red_estado ON importaciones_red (estado, creado_en)"))
    op.execute(
        text(
            "COMMENT ON TABLE importaciones_red IS "
            "'Archivos .inp subidos con su informe previo (F25). La red se crea o reemplaza solo al confirmar.'"
        )
    )


def downgrade() -> None:
    """Las migraciones de Aquality solo avanzan; para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Para volver atrás, restaure un respaldo (docs/operacion/GUIA_BACKUP_RESTORE.md)")
