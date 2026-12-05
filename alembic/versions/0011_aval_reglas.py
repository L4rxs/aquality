# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27: aval profesional del conjunto de reglas.

Un ingeniero con perfil validado avala la **versión** del conjunto de reglas
de auditoría (huella corta de cada regla: código, versión, valores, estado y
tipo de fuente; ``api.services.firma.version_reglas``). Cambiar cualquier regla
cambia la versión: el aval anterior deja de aplicar y los dictámenes nuevos
salen marcados "reglas sin aval profesional" hasta un aval nuevo.

El aval se reautentica con contraseña y es inmutable (disparador): se guarda
la copia de las reglas avaladas y los datos del ingeniero al avalar.

Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0011_aval_reglas"
down_revision = "0010_documentos_firmados"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE avales_reglas (
    id SERIAL PRIMARY KEY,
    reglas_version VARCHAR(80) NOT NULL,
    reglas JSONB NOT NULL,
    ingeniero_id INTEGER NOT NULL REFERENCES usuarios(id),
    perfil_id INTEGER NOT NULL REFERENCES perfiles_profesionales(id),
    ingeniero JSONB NOT NULL,
    declaracion TEXT NOT NULL,
    avalado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (reglas_version, perfil_id)
);
CREATE INDEX ix_avales_reglas_version ON avales_reglas (reglas_version, avalado_en DESC);
COMMENT ON TABLE avales_reglas IS
    'F27: aval de un ingeniero validado a una versión del conjunto de reglas (inmutable)';

CREATE FUNCTION avales_reglas_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'aval_inmutable: un aval de reglas no se modifica ni se borra' USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_avales_reglas_inmutable BEFORE UPDATE OR DELETE ON avales_reglas
    FOR EACH ROW EXECUTE FUNCTION avales_reglas_inmutable();
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
