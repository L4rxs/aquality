# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27: firma electrónica de dictámenes y reportes (Ley 527 de 1999, Decreto 2364 de 2012).

``documentos_firmados`` guarda cada documento firmable (dictamen de auditoría o
reporte regulatorio) desde que se genera:

- ``pendiente_firma``: el PDF base (sin firma) y los datos para volver a
  dibujarlo con el bloque de firma;
- ``firmado``: el firmante (y una copia de sus datos al firmar), la declaración
  de responsabilidad aceptada, la versión del conjunto de reglas y su aval, la
  huella SHA-256 que incluye al firmante y el PDF firmado con su SHA-256;
- ``anulado``: motivo, quién y cuándo, y el documento que lo reemplaza.

**Inmutabilidad en la base**: un disparador rechaza cualquier cambio a un
documento firmado o anulado, salvo pasar de ``firmado`` a ``anulado`` con su
motivo (sin tocar nada de lo firmado), y rechaza borrarlo. Así ni la API ni un
``UPDATE`` a mano pueden alterar lo firmado: corregir exige anular y reemplazar.

Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0010_documentos_firmados"
down_revision = "0009_perfil_profesional"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE documentos_firmados (
    id SERIAL PRIMARY KEY,
    tipo VARCHAR(30) NOT NULL CHECK (tipo IN ('dictamen_auditoria', 'reporte_regulatorio')),
    referencia_id INTEGER NOT NULL,
    titulo VARCHAR(300) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'pendiente_firma'
        CHECK (estado IN ('pendiente_firma', 'firmado', 'anulado')),
    huella_contenido VARCHAR(64) NOT NULL,
    datos_render JSONB NOT NULL,
    pdf_base_ruta TEXT NOT NULL,
    pdf_base_sha256 VARCHAR(64) NOT NULL,
    reglas_version VARCHAR(80),
    -- Firma
    firmante_id INTEGER REFERENCES usuarios(id),
    perfil_id INTEGER REFERENCES perfiles_profesionales(id),
    firmante JSONB,
    declaracion TEXT,
    aval_reglas JSONB,
    firma_tipo VARCHAR(20) CHECK (firma_tipo IS NULL OR firma_tipo IN ('electronica', 'digital_pades')),
    huella_firma VARCHAR(64) UNIQUE,
    pdf_firmado_ruta TEXT,
    pdf_firmado_sha256 VARCHAR(64),
    firmado_en TIMESTAMPTZ,
    -- Anulación
    anulado_por INTEGER REFERENCES usuarios(id),
    anulado_en TIMESTAMPTZ,
    motivo_anulacion TEXT,
    reemplaza_a INTEGER REFERENCES documentos_firmados(id),
    reemplazado_por INTEGER REFERENCES documentos_firmados(id),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_doc_firmado_completo CHECK (
        estado = 'pendiente_firma' OR (firmante_id IS NOT NULL AND perfil_id IS NOT NULL AND firmante IS NOT NULL
            AND declaracion IS NOT NULL AND huella_firma IS NOT NULL AND pdf_firmado_ruta IS NOT NULL
            AND pdf_firmado_sha256 IS NOT NULL AND firmado_en IS NOT NULL AND firma_tipo IS NOT NULL)
    ),
    CONSTRAINT ck_doc_anulado_motivo CHECK (
        estado <> 'anulado' OR (anulado_por IS NOT NULL AND anulado_en IS NOT NULL
            AND length(trim(coalesce(motivo_anulacion, ''))) >= 5)
    )
);
CREATE INDEX ix_documentos_firmados_ref ON documentos_firmados (tipo, referencia_id);
CREATE INDEX ix_documentos_firmados_estado ON documentos_firmados (estado, creado_en DESC);
COMMENT ON TABLE documentos_firmados IS
    'F27: dictámenes y reportes firmables. Un documento firmado es inmutable (disparador): solo anular y reemplazar';
COMMENT ON COLUMN documentos_firmados.huella_firma IS
    'F27: SHA-256 del contenido del documento + datos del firmante + declaración + reglas y aval + fecha de firma';

CREATE FUNCTION documentos_firmados_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.estado <> 'pendiente_firma' THEN
            RAISE EXCEPTION 'documento_firmado_inmutable: un documento firmado o anulado no se borra'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.estado = 'pendiente_firma' THEN
        RETURN NEW;
    END IF;
    IF OLD.estado = 'firmado' AND NEW.estado = 'anulado'
       AND (to_jsonb(NEW) - ARRAY['estado', 'anulado_por', 'anulado_en', 'motivo_anulacion', 'reemplazado_por'])
         = (to_jsonb(OLD) - ARRAY['estado', 'anulado_por', 'anulado_en', 'motivo_anulacion', 'reemplazado_por']) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'documento_firmado_inmutable: el documento % está %; solo se puede anular y reemplazar',
        OLD.id, OLD.estado USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_documentos_firmados_inmutable
    BEFORE UPDATE OR DELETE ON documentos_firmados
    FOR EACH ROW EXECUTE FUNCTION documentos_firmados_inmutable();
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
