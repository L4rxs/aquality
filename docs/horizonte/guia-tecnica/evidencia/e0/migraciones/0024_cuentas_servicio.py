# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0.6 (R-EST-03.06): cuentas de servicio por organización, sin sesión humana.

- ``cuentas_servicio``: un conector (ingesta OT) o el servidor MCP se autentican con
  ``Authorization: Bearer aqs_…``. Solo se guarda el SHA-256 del token (hex); el token
  se muestra una vez al crearla. ``alcances``: ``telemetria:escribir``,
  ``herramientas:leer``, ``herramientas:calcular``.
- Una cuenta no se borra ni se reactiva (disparador ``tr_cuentas_servicio_protegida``):
  solo se revoca (``revocada_en`` y ``revocada_por``, una vez) y se anota su último uso.
- RLS por organización (``aq_aislamiento``) y, en ``aq_permisos_rls``, SELECT, INSERT y
  UPDATE para ``aquality_rls`` (sin DELETE). La búsqueda por el hash del token ocurre
  antes de conocer la organización, en modo sistema, como el login.

``downgrade()`` borra la tabla y sus funciones.
"""

from __future__ import annotations

from alembic import op

revision = "0024_cuentas_servicio"
down_revision = "0023_orden_registrada"
branch_labels = None
depends_on = None

ALCANCES = "'telemetria:escribir', 'herramientas:leer', 'herramientas:calcular'"

SQL = f"""
CREATE TABLE cuentas_servicio (
    id SERIAL PRIMARY KEY,
    organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
    nombre VARCHAR(100) NOT NULL,
    alcances TEXT[] NOT NULL,
    token_sha256 CHAR(64) NOT NULL UNIQUE,
    token_prefijo VARCHAR(12) NOT NULL,
    creada_por INTEGER NOT NULL REFERENCES usuarios(id),
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    expira_en TIMESTAMPTZ,
    revocada_en TIMESTAMPTZ,
    revocada_por INTEGER REFERENCES usuarios(id),
    motivo_revocacion TEXT,
    ultimo_uso_en TIMESTAMPTZ,
    CONSTRAINT ck_cuentas_servicio_alcances CHECK (
        cardinality(alcances) > 0 AND alcances <@ ARRAY[{ALCANCES}]::text[]
    ),
    CONSTRAINT ck_cuentas_servicio_hash CHECK (token_sha256 ~ '^[0-9a-f]{{64}}$'),
    CONSTRAINT ck_cuentas_servicio_nombre CHECK (length(btrim(nombre)) >= 3),
    CONSTRAINT ck_cuentas_servicio_revocada CHECK (
        (revocada_en IS NULL AND revocada_por IS NULL AND motivo_revocacion IS NULL)
        OR (revocada_en IS NOT NULL AND revocada_por IS NOT NULL AND coalesce(length(btrim(motivo_revocacion)), 0) >= 5)
    )
);
CREATE UNIQUE INDEX uq_cuentas_servicio_nombre ON cuentas_servicio (organizacion_id, lower(btrim(nombre)))
    WHERE revocada_en IS NULL;
CREATE INDEX idx_cuentas_servicio_organizacion ON cuentas_servicio (organizacion_id);
COMMENT ON TABLE cuentas_servicio IS
    'E0.6: identidades de conectores y del servidor MCP por organización. Solo el SHA-256 del token; se revocan, no se borran';
COMMENT ON COLUMN cuentas_servicio.token_prefijo IS 'E0.6: primeros caracteres del token (aqs_xxxx) para reconocerla en la lista';

CREATE TRIGGER aq_completar_organizacion BEFORE INSERT ON cuentas_servicio
    FOR EACH ROW EXECUTE FUNCTION aq_completar_organizacion('creada_por', 'usuarios', 'org');

-- Solo cambian: el último uso y, una vez, la revocación
CREATE FUNCTION cuentas_servicio_protegida() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: una cuenta de servicio no se borra; se revoca'
            USING ERRCODE = 'check_violation';
    END IF;
    IF (to_jsonb(NEW) - ARRAY['ultimo_uso_en', 'revocada_en', 'revocada_por', 'motivo_revocacion'])
       <> (to_jsonb(OLD) - ARRAY['ultimo_uso_en', 'revocada_en', 'revocada_por', 'motivo_revocacion']) THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: solo se anota el último uso o se revoca'
            USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.revocada_en IS NOT NULL AND (NEW.revocada_en IS DISTINCT FROM OLD.revocada_en
        OR NEW.revocada_por IS DISTINCT FROM OLD.revocada_por
        OR NEW.motivo_revocacion IS DISTINCT FROM OLD.motivo_revocacion) THEN
        RAISE EXCEPTION 'cuenta_servicio_protegida: la cuenta % ya está revocada', OLD.id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER tr_cuentas_servicio_protegida
    BEFORE UPDATE OR DELETE ON cuentas_servicio
    FOR EACH ROW EXECUTE FUNCTION cuentas_servicio_protegida();

INSERT INTO aq_permisos_rls (tabla, permisos, motivo)
    VALUES ('cuentas_servicio', '{{SELECT,INSERT,UPDATE}}', 'E0.6: las cuentas de servicio se revocan, no se borran');
ALTER TABLE cuentas_servicio ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON cuentas_servicio TO aquality_rls
    USING (organizacion_id = (SELECT aq_org_actual()));
"""


def upgrade() -> None:
    op.execute(SQL)
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.execute("""
        DELETE FROM aq_permisos_rls WHERE tabla = 'cuentas_servicio';
        DROP TABLE cuentas_servicio;
        DROP FUNCTION cuentas_servicio_protegida();
    """)
