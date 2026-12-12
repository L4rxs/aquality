# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27b: gestión de usuarios, perfiles profesionales y revocación del aval.

- ``usuarios``: ``debe_cambiar_password`` (la contraseña inicial que pone un
  admin se cambia en el primer ingreso; mientras tanto la API solo deja cambiarla)
  y quién y cuándo desactivó la cuenta (D-F11-11 y D-F11-13). Desactivar no borra
  nada: los documentos firmados y la bitácora se conservan.
- ``perfiles_profesionales``: ``activo`` y el motivo de la desactivación
  (D-F11-13). Un perfil desactivado no firma ni avala.
- ``revocaciones_aval``: revocación inmutable de un aval de reglas, con motivo
  (D-F11-12). Desde la revocación, los dictámenes nuevos vuelven a decir
  "reglas sin aval profesional"; los firmados no cambian (el aval es inmutable).

Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0014_gestion_usuarios"
down_revision = "0013_auditoria_acoplada"
branch_labels = None
depends_on = None

SQL = """
ALTER TABLE usuarios
    ADD COLUMN debe_cambiar_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN desactivado_en TIMESTAMPTZ,
    ADD COLUMN desactivado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    ADD COLUMN creado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL;
ALTER TABLE usuarios ADD CONSTRAINT ck_usuarios_no_autodesactivado
    CHECK (desactivado_por IS NULL OR desactivado_por <> id);
COMMENT ON COLUMN usuarios.debe_cambiar_password IS
    'F27b: la contraseña inicial puesta por un admin se cambia en el primer ingreso';

ALTER TABLE perfiles_profesionales
    ADD COLUMN activo BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN desactivado_en TIMESTAMPTZ,
    ADD COLUMN desactivado_por INTEGER REFERENCES usuarios(id),
    ADD COLUMN motivo_desactivacion TEXT;
COMMENT ON COLUMN perfiles_profesionales.activo IS
    'F27b: un perfil desactivado no firma ni avala; sus documentos firmados se conservan';

CREATE TABLE revocaciones_aval (
    id SERIAL PRIMARY KEY,
    aval_id INTEGER NOT NULL UNIQUE REFERENCES avales_reglas(id),
    revocado_por INTEGER NOT NULL REFERENCES usuarios(id),
    motivo TEXT NOT NULL CHECK (length(btrim(motivo)) >= 5),
    revocado_en TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
COMMENT ON TABLE revocaciones_aval IS
    'F27b: revocación de un aval de reglas (inmutable); los documentos ya firmados no cambian';

CREATE FUNCTION revocaciones_aval_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'revocacion_inmutable: una revocación de aval no se modifica ni se borra'
        USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_revocaciones_aval_inmutable BEFORE UPDATE OR DELETE ON revocaciones_aval
    FOR EACH ROW EXECUTE FUNCTION revocaciones_aval_inmutable();
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
