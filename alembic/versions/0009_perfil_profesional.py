# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27: perfil profesional del ingeniero que firma.

Un dictamen solo tiene valor técnico y legal si lo firma un ingeniero con
matrícula profesional (Ley 842 de 2003, COPNIA). El perfil guarda:

- nombre completo, profesión, número de matrícula y su fecha de expedición;
- el certificado de vigencia de la matrícula (PDF) con su fecha de expedición
  y de vencimiento, y la firma manuscrita escaneada (PNG o JPEG): los archivos
  van al volumen de auditoría (``AUDIT_DIR/perfiles/<usuario>/``), aquí solo la
  ruta y su SHA-256;
- el consentimiento del titular (Ley 1581 de 2012): fecha y versión del texto
  de finalidad que aceptó;
- el estado: ``pendiente_validacion`` → ``validado`` o ``rechazado`` por un
  admin distinto del titular. Cualquier cambio del titular lo devuelve a
  ``pendiente_validacion``.

Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0009_perfil_profesional"
down_revision = "0008_cotejo_texto_literal"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE perfiles_profesionales (
    id SERIAL PRIMARY KEY,
    usuario_id INTEGER NOT NULL UNIQUE REFERENCES usuarios(id) ON DELETE RESTRICT,
    nombre_completo VARCHAR(200) NOT NULL,
    profesion VARCHAR(120) NOT NULL,
    matricula VARCHAR(40) NOT NULL,
    matricula_expedida DATE NOT NULL,
    certificado_ruta TEXT,
    certificado_sha256 VARCHAR(64),
    certificado_expedido DATE,
    certificado_vence DATE,
    firma_ruta TEXT,
    firma_sha256 VARCHAR(64),
    firma_tipo VARCHAR(20) CHECK (firma_tipo IS NULL OR firma_tipo IN ('image/png', 'image/jpeg')),
    consentimiento_en TIMESTAMPTZ NOT NULL,
    finalidad_version VARCHAR(20) NOT NULL,
    estado VARCHAR(25) NOT NULL DEFAULT 'pendiente_validacion'
        CHECK (estado IN ('pendiente_validacion', 'validado', 'rechazado')),
    validado_por INTEGER REFERENCES usuarios(id),
    validado_en TIMESTAMPTZ,
    motivo_rechazo TEXT,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_perfil_validado CHECK (
        estado <> 'validado' OR (validado_por IS NOT NULL AND validado_en IS NOT NULL
            AND certificado_ruta IS NOT NULL AND firma_ruta IS NOT NULL AND certificado_vence IS NOT NULL)
    ),
    CONSTRAINT ck_perfil_no_autovalidado CHECK (validado_por IS NULL OR validado_por <> usuario_id),
    CONSTRAINT ck_perfil_certificado_fechas CHECK (
        certificado_vence IS NULL OR certificado_expedido IS NULL OR certificado_vence > certificado_expedido
    )
);
CREATE UNIQUE INDEX uq_perfiles_matricula ON perfiles_profesionales (upper(matricula));
CREATE INDEX ix_perfiles_estado ON perfiles_profesionales (estado, certificado_vence);
COMMENT ON TABLE perfiles_profesionales IS
    'F27: perfil profesional del ingeniero firmante (datos personales, Ley 1581: finalidad declarada y acceso por rol)';
COMMENT ON COLUMN perfiles_profesionales.matricula IS 'F27: número de matrícula profesional (COPNIA, Ley 842 de 2003)';
COMMENT ON COLUMN perfiles_profesionales.finalidad_version IS
    'F27: versión del texto de finalidad y tratamiento que aceptó el titular (Ley 1581 de 2012)';
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
