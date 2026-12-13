# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E5 (R-SOB-02, R-AUT-02.04, R-AUT-02.07): órdenes de trabajo desde alertas y cierre de alertas con motivo.

Número provisional del spike (9003). En la guía: ``{{MIG:E5:3}}_ordenes_trabajo``.

- ``ordenes`` (sin uso desde la base): pasa a ser el **registro de órdenes de
  trabajo** para cuadrillas. Nace ``registrada`` (nunca "ejecutada"), siempre
  con red, persona que la registró y reautenticación; queda ligada al borrador
  del asistente y a la alerta, con su evidencia. No tiene ningún vínculo con
  ``comandos_scada``: una orden no actúa sobre equipos (R-AUT-04).
- ``cuadrillas``: se conserva sin ``supervisor`` ni ``telefono`` (datos
  personales sin uso; F22). Se aborta si tienen datos.
- ``configuracion_alertas``: se retira (R-SOB-02). Umbrales sin uso y en
  conflicto con ``auditoria_reglas`` (presión alta 70 frente a 50 m.c.a. del
  art. 62); los umbrales viven en ``auditoria_reglas`` ("sin regla no hay umbral").
- ``alertas``: cierre con motivo (``cierre`` atendida/descartada, persona y
  fecha). Una alerta cerrada no cambia.
"""

from __future__ import annotations

from alembic import op

revision = "9003_ordenes_trabajo"
down_revision = "9002_borradores_agente"
branch_labels = None
depends_on = None

GUARDAS = r"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM ordenes) THEN
        RAISE EXCEPTION 'ordenes tiene filas: expórtelas antes de convertir la tabla en el registro de órdenes de trabajo';
    END IF;
    IF EXISTS (SELECT 1 FROM cuadrillas WHERE supervisor IS NOT NULL OR telefono IS NOT NULL) THEN
        RAISE EXCEPTION 'cuadrillas tiene supervisor o teléfono: expórtelos antes de retirar esas columnas';
    END IF;
END $$;
"""

SQL = r"""
ALTER TABLE cuadrillas DROP COLUMN supervisor, DROP COLUMN telefono;
DROP TABLE configuracion_alertas;

ALTER TABLE ordenes DROP CONSTRAINT ordenes_estado_check;
ALTER TABLE ordenes
    ALTER COLUMN red_id SET NOT NULL,
    ALTER COLUMN estado SET DEFAULT 'registrada',
    ALTER COLUMN estado SET NOT NULL,
    ALTER COLUMN prioridad SET NOT NULL,
    ALTER COLUMN created_at SET NOT NULL,
    ADD COLUMN borrador_id INTEGER REFERENCES borradores_agente(id),
    ADD COLUMN evidencia JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN registrada_por INTEGER NOT NULL REFERENCES usuarios(id),
    ADD COLUMN reautenticado_en TIMESTAMPTZ NOT NULL,
    ADD COLUMN cancelada_por INTEGER REFERENCES usuarios(id),
    ADD COLUMN motivo_cancelacion TEXT,
    ADD COLUMN actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    ADD CONSTRAINT ordenes_estado_check CHECK (estado IN ('registrada', 'asignada', 'en_proceso', 'completada', 'cancelada')),
    ADD CONSTRAINT ck_ordenes_cancelada CHECK (estado <> 'cancelada'
        OR (cancelada_por IS NOT NULL AND length(btrim(coalesce(motivo_cancelacion, ''))) >= 5)),
    ADD CONSTRAINT ck_ordenes_asignada CHECK (estado NOT IN ('asignada', 'en_proceso', 'completada')
        OR (cuadrilla_id IS NOT NULL AND assigned_at IS NOT NULL)),
    ADD CONSTRAINT ck_ordenes_completada CHECK (estado <> 'completada' OR completed_at IS NOT NULL);
CREATE UNIQUE INDEX uq_ordenes_borrador ON ordenes (borrador_id) WHERE borrador_id IS NOT NULL;
COMMENT ON TABLE ordenes IS
    'E5: registro de órdenes de trabajo para cuadrillas (nace registrada; nunca actúa sobre equipos, R-AUT-04)';

CREATE FUNCTION ordenes_registro() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
        RAISE EXCEPTION 'orden_inmutable: una orden registrada no se borra (se cancela con motivo)' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.estado <> 'registrada' OR NEW.registrada_por IS DISTINCT FROM aq_usuario_actual()
           OR NOT aq_reautenticado(NEW.registrada_por)
           OR aq_sin_sesion_humana() THEN
            RAISE EXCEPTION 'orden_registro: la registra la persona con sesión, reautenticada, en estado registrada'
                USING ERRCODE = 'insufficient_privilege';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.estado IN ('completada', 'cancelada') THEN
        RAISE EXCEPTION 'orden_inmutable: la orden % está %', OLD.id, OLD.estado USING ERRCODE = 'check_violation';
    END IF;
    IF (to_jsonb(NEW) - ARRAY['estado', 'cuadrilla_id', 'assigned_at', 'completed_at', 'cancelada_por',
                              'motivo_cancelacion', 'actualizado_en', 'foto_url'])
       <> (to_jsonb(OLD) - ARRAY['estado', 'cuadrilla_id', 'assigned_at', 'completed_at', 'cancelada_por',
                                 'motivo_cancelacion', 'actualizado_en', 'foto_url']) THEN
        RAISE EXCEPTION 'orden_inmutable: lo registrado de una orden no cambia' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT ((OLD.estado = NEW.estado)
            OR (OLD.estado = 'registrada' AND NEW.estado = 'asignada')
            OR (OLD.estado = 'asignada' AND NEW.estado = 'en_proceso')
            OR (OLD.estado = 'en_proceso' AND NEW.estado = 'completada')
            OR NEW.estado = 'cancelada') THEN
        RAISE EXCEPTION 'orden_transicion: de % a % no es válido', OLD.estado, NEW.estado USING ERRCODE = 'check_violation';
    END IF;
    IF aq_usuario_actual() IS NULL OR aq_sin_sesion_humana() THEN
        RAISE EXCEPTION 'orden_transicion: la cambia una persona con sesión' USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER tr_ordenes_registro BEFORE INSERT OR UPDATE OR DELETE ON ordenes
    FOR EACH ROW EXECUTE FUNCTION ordenes_registro();
CREATE TRIGGER tr_ordenes_sin_truncate BEFORE TRUNCATE ON ordenes
    FOR EACH STATEMENT EXECUTE FUNCTION ordenes_registro();
INSERT INTO aq_permisos_rls (tabla, permisos, motivo)
    VALUES ('ordenes', '{SELECT,INSERT,UPDATE}', 'E5 (R-AUT-02.04): una orden no se borra; se cancela con motivo');
SELECT aq_otorgar_rls();

-- ── Cierre de alertas con motivo (R-AUT-02.07) ──────────────────────────
ALTER TABLE alertas
    ADD COLUMN cierre VARCHAR(20) CHECK (cierre IS NULL OR cierre IN ('atendida', 'descartada')),
    ADD COLUMN motivo_cierre TEXT,
    ADD COLUMN cerrada_por INTEGER REFERENCES usuarios(id),
    ADD COLUMN cerrada_en TIMESTAMPTZ,
    ADD CONSTRAINT ck_alertas_cierre CHECK (cierre IS NULL OR (cerrada_por IS NOT NULL AND cerrada_en IS NOT NULL
        AND length(btrim(coalesce(motivo_cierre, ''))) >= 5 AND activa IS FALSE));

CREATE FUNCTION alertas_cierre() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.cierre IS NOT NULL THEN
        RAISE EXCEPTION 'alerta_cerrada: la alerta % ya se cerró (%); no cambia', OLD.id, OLD.cierre
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.cierre IS NOT NULL AND (NEW.cerrada_por IS DISTINCT FROM aq_usuario_actual()
            OR aq_sin_sesion_humana()) THEN
        RAISE EXCEPTION 'alerta_cierre: la cierra la persona con sesión (cerrada_por = app.usuario_id)'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER tr_alertas_cierre BEFORE UPDATE ON alertas FOR EACH ROW EXECUTE FUNCTION alertas_cierre();
"""

DOWNGRADE = r"""
DROP TRIGGER tr_alertas_cierre ON alertas;
DROP FUNCTION alertas_cierre();
ALTER TABLE alertas DROP CONSTRAINT ck_alertas_cierre,
    DROP COLUMN cierre, DROP COLUMN motivo_cierre, DROP COLUMN cerrada_por, DROP COLUMN cerrada_en;

DELETE FROM aq_permisos_rls WHERE tabla = 'ordenes';
DROP TRIGGER tr_ordenes_sin_truncate ON ordenes;
DROP TRIGGER tr_ordenes_registro ON ordenes;
DROP FUNCTION ordenes_registro();
DROP INDEX uq_ordenes_borrador;
ALTER TABLE ordenes DROP CONSTRAINT ordenes_estado_check;
UPDATE ordenes SET estado = 'pendiente' WHERE estado = 'registrada';
ALTER TABLE ordenes DROP CONSTRAINT ck_ordenes_cancelada,
    DROP CONSTRAINT ck_ordenes_asignada, DROP CONSTRAINT ck_ordenes_completada,
    DROP COLUMN borrador_id, DROP COLUMN evidencia, DROP COLUMN registrada_por, DROP COLUMN reautenticado_en,
    DROP COLUMN cancelada_por, DROP COLUMN motivo_cancelacion, DROP COLUMN actualizado_en,
    ALTER COLUMN red_id DROP NOT NULL, ALTER COLUMN estado SET DEFAULT 'pendiente'::character varying,
    ALTER COLUMN estado DROP NOT NULL, ALTER COLUMN prioridad DROP NOT NULL, ALTER COLUMN created_at DROP NOT NULL;
ALTER TABLE ordenes ADD CONSTRAINT ordenes_estado_check
    CHECK (estado IN ('pendiente', 'asignada', 'en_proceso', 'completada', 'cancelada'));
COMMENT ON TABLE ordenes IS NULL;

ALTER TABLE cuadrillas ADD COLUMN supervisor character varying(100), ADD COLUMN telefono character varying(20);
-- Columnas al final: el orden cambia frente a la base (no afecta a ninguna consulta; sin uso en src/)

CREATE TABLE configuracion_alertas (
    id SERIAL PRIMARY KEY,
    red_id integer REFERENCES redes(id) ON DELETE CASCADE,
    tipo character varying(50) NOT NULL,
    umbral_min numeric(10,4),
    umbral_max numeric(10,4),
    habilitado boolean DEFAULT true,
    enviar_email boolean DEFAULT false,
    enviar_sms boolean DEFAULT false,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT configuracion_alertas_red_id_tipo_key UNIQUE (red_id, tipo)
);
ALTER TABLE configuracion_alertas ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON configuracion_alertas TO aquality_rls
    USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
"""


def upgrade() -> None:
    op.execute(GUARDAS)
    op.execute(SQL)


def downgrade() -> None:
    """Deshace 9003 (la prueba de migración de F13 baja hasta 0014). Las semillas de
    ``configuracion_alertas`` no se restauran (sin uso). En producción: restaurar un respaldo."""
    op.execute(DOWNGRADE)
