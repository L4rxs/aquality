# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E5 (A2, R-AUT-02.06): borradores del asistente y su único camino a documento oficial.

Número provisional del spike (9002). En la guía: ``{{MIG:E5:2}}_borradores_agente``.

- ``borradores_agente``: borradores que prepara el asistente (dictamen de
  auditoría, orden de trabajo, actualización normativa). Cada uno cita la
  versión de las reglas y las salidas de herramientas que usó (``citas``) y el
  resultado del verificador determinista de cifras (``verificacion``).
- ``borradores_agente_revisiones``: cada versión del contenido (la del agente
  y cada edición de una persona), inmutable; la escribe un disparador.

Estados y transiciones (disparador ``borradores_agente_transicion``):

    borrador ──editar (persona)──▶ borrador
    borrador ──incorporar (persona + reautenticación)──▶ incorporado   (solo dictamen)
    borrador ──aprobar (persona + reautenticación)──▶ aprobado         (orden, actualización normativa)
    borrador | incorporado ──descartar (persona, motivo)──▶ descartado
    incorporado ──(solo el disparador de la firma)──▶ oficial

``oficial`` solo lo pone el disparador ``tr_documentos_firmados_borrador_oficial``
cuando el documento pendiente donde se incorporó pasa a ``firmado`` con la misma
huella de contenido; ``documentos_firmados`` solo pasa a ``firmado`` desde
``api.services.firma.firmar``, que reautentica; con el rol de la RLS, el disparador
``tr_documentos_firmados_firma_humana`` exige además que el firmante sea la persona
del contexto, reautenticada en la transacción y sin sesión no humana. Cualquier
otro intento falla.

Las decisiones exigen ``decidido_por = app.usuario_id`` y, para incorporar o
aprobar, ``app.reautenticacion = '<usuario_id>:…'`` en la transacción (lo fija
la reautenticación, local a la transacción; no viaja a los workers).
"""

from __future__ import annotations

from alembic import op

revision = "9002_borradores_agente"
down_revision = "9001_registro_normativo"
branch_labels = None
depends_on = None

SQL = r"""
CREATE TABLE borradores_agente (
    id SERIAL PRIMARY KEY,
    id_visible VARCHAR(20) NOT NULL UNIQUE
        DEFAULT ('BOR-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 12))),
    organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
    red_id INTEGER REFERENCES redes(id),
    tipo VARCHAR(30) NOT NULL CHECK (tipo IN ('dictamen_auditoria', 'orden_trabajo', 'actualizacion_normativa')),
    estado VARCHAR(30) NOT NULL DEFAULT 'borrador' CHECK (estado IN
        ('borrador', 'rechazado_verificacion', 'incorporado', 'aprobado', 'oficial', 'descartado')),
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    contenido JSONB NOT NULL,
    contenido_sha256 VARCHAR(64) NOT NULL CHECK (contenido_sha256 ~ '^[0-9a-f]{64}$'),
    citas JSONB NOT NULL,
    reglas_version VARCHAR(80),
    verificacion JSONB NOT NULL,
    ejecucion_agente UUID NOT NULL,
    solicitado_por INTEGER NOT NULL REFERENCES usuarios(id),
    corrida_id INTEGER REFERENCES auditoria_corridas(id),
    documento_firmado_id INTEGER REFERENCES documentos_firmados(id),
    huella_incorporada VARCHAR(64),
    alerta_id INTEGER REFERENCES alertas(id),
    orden_id INTEGER REFERENCES ordenes(id),
    norma_id INTEGER REFERENCES normas(id),
    norma_version_id INTEGER REFERENCES normas_versiones(id),
    decidido_por INTEGER REFERENCES usuarios(id),
    decidido_en TIMESTAMPTZ,
    reautenticado_en TIMESTAMPTZ,
    motivo_descarte TEXT,
    oficial_en TIMESTAMPTZ,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_ba_citas CHECK (jsonb_typeof(citas -> 'salidas') = 'array'
        AND jsonb_array_length(citas -> 'salidas') >= 1),
    CONSTRAINT ck_ba_dictamen CHECK (tipo <> 'dictamen_auditoria'
        OR (corrida_id IS NOT NULL AND reglas_version IS NOT NULL AND citas ->> 'reglas_version' = reglas_version)),
    CONSTRAINT ck_ba_orden CHECK (tipo <> 'orden_trabajo' OR (alerta_id IS NOT NULL AND red_id IS NOT NULL)),
    CONSTRAINT ck_ba_normativa CHECK (tipo <> 'actualizacion_normativa' OR norma_id IS NOT NULL),
    CONSTRAINT ck_ba_verificacion CHECK (jsonb_typeof(verificacion -> 'ok') = 'boolean'
        AND (estado = 'rechazado_verificacion') = NOT (verificacion ->> 'ok')::boolean),
    CONSTRAINT ck_ba_incorporado CHECK (estado NOT IN ('incorporado', 'oficial')
        OR (tipo = 'dictamen_auditoria' AND documento_firmado_id IS NOT NULL AND huella_incorporada IS NOT NULL
            AND decidido_por IS NOT NULL AND decidido_en IS NOT NULL AND reautenticado_en IS NOT NULL)),
    CONSTRAINT ck_ba_oficial CHECK ((estado = 'oficial') = (oficial_en IS NOT NULL)),
    CONSTRAINT ck_ba_aprobado CHECK (estado <> 'aprobado'
        OR (tipo IN ('orden_trabajo', 'actualizacion_normativa') AND decidido_por IS NOT NULL
            AND decidido_en IS NOT NULL AND reautenticado_en IS NOT NULL
            AND (tipo <> 'orden_trabajo' OR orden_id IS NOT NULL)
            AND (tipo <> 'actualizacion_normativa' OR norma_version_id IS NOT NULL))),
    CONSTRAINT ck_ba_descartado CHECK (estado <> 'descartado'
        OR (decidido_por IS NOT NULL AND length(btrim(coalesce(motivo_descarte, ''))) >= 5))
);
CREATE INDEX ix_borradores_agente_bandeja ON borradores_agente (organizacion_id, estado, creado_en DESC);
CREATE INDEX ix_borradores_agente_documento ON borradores_agente (documento_firmado_id) WHERE documento_firmado_id IS NOT NULL;
COMMENT ON TABLE borradores_agente IS
    'E5 (A2): borradores del asistente. Solo se vuelven oficiales por la firma con reautenticación (R-AUT-02.06)';

CREATE TABLE borradores_agente_revisiones (
    id SERIAL PRIMARY KEY,
    borrador_id INTEGER NOT NULL REFERENCES borradores_agente(id),
    organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
    version INTEGER NOT NULL,
    contenido JSONB NOT NULL,
    contenido_sha256 VARCHAR(64) NOT NULL,
    autor VARCHAR(10) NOT NULL CHECK (autor IN ('agente', 'persona')),
    autor_usuario_id INTEGER REFERENCES usuarios(id),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (borrador_id, version),
    CONSTRAINT ck_bar_persona CHECK (autor = 'agente' OR autor_usuario_id IS NOT NULL)
);
COMMENT ON TABLE borradores_agente_revisiones IS 'E5: cada versión del contenido de un borrador (agente o persona), inmutable';

ALTER TABLE normas_versiones ADD CONSTRAINT fk_nv_borrador FOREIGN KEY (borrador_id) REFERENCES borradores_agente(id);

-- ── Disparadores ──────────────────────────────────────────────────────
CREATE FUNCTION borradores_agente_insercion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.estado NOT IN ('borrador', 'rechazado_verificacion') OR NEW.decidido_por IS NOT NULL
       OR NEW.documento_firmado_id IS NOT NULL OR NEW.orden_id IS NOT NULL OR NEW.oficial_en IS NOT NULL
       OR NEW.version <> 1 THEN
        RAISE EXCEPTION 'borrador_invalido: un borrador nace en estado borrador (o rechazado_verificacion), versión 1 y sin decisión'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION aq_reautenticado(usuario integer) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT usuario IS NOT NULL
       AND split_part(COALESCE(current_setting('app.reautenticacion', true), ''), ':', 1) = usuario::text
$$;
COMMENT ON FUNCTION aq_reautenticado(integer) IS
    'E5: TRUE si la transacción pasó por la reautenticación de ese usuario (app.reautenticacion, local a la transacción)';

CREATE FUNCTION borradores_agente_transicion() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    d record;
    fijos text[] := ARRAY['id', 'id_visible', 'organizacion_id', 'red_id', 'tipo', 'citas', 'reglas_version',
                          'verificacion', 'ejecucion_agente', 'solicitado_por', 'corrida_id', 'alerta_id',
                          'norma_id', 'creado_en'];
BEGIN
    IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
        RAISE EXCEPTION 'borrador_inmutable: un borrador no se borra (se descarta con motivo)' USING ERRCODE = 'check_violation';
    END IF;
    -- Lo que nunca cambia
    IF (SELECT jsonb_object_agg(k, to_jsonb(NEW) -> k) FROM unnest(fijos) k)
       IS DISTINCT FROM (SELECT jsonb_object_agg(k, to_jsonb(OLD) -> k) FROM unnest(fijos) k) THEN
        RAISE EXCEPTION 'borrador_inmutable: origen, citas y verificación de un borrador no cambian' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.estado IN ('oficial', 'aprobado', 'descartado', 'rechazado_verificacion') THEN
        RAISE EXCEPTION 'borrador_inmutable: el borrador % está %', OLD.id, OLD.estado USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.estado = 'oficial' THEN
        IF OLD.estado <> 'incorporado' THEN
            RAISE EXCEPTION 'borrador_sin_firma: un borrador solo se vuelve oficial cuando se firma el documento donde se incorporó'
                USING ERRCODE = 'check_violation';
        END IF;
        SELECT estado, huella_contenido INTO d FROM documentos_firmados WHERE id = OLD.documento_firmado_id;
        IF d.estado IS DISTINCT FROM 'firmado' OR d.huella_contenido IS DISTINCT FROM OLD.huella_incorporada
           OR (to_jsonb(NEW) - ARRAY['estado', 'oficial_en', 'actualizado_en'])
              <> (to_jsonb(OLD) - ARRAY['estado', 'oficial_en', 'actualizado_en']) THEN
            RAISE EXCEPTION 'borrador_sin_firma: el documento % no está firmado con el contenido incorporado',
                OLD.documento_firmado_id USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF OLD.estado = 'incorporado' THEN
        IF NEW.estado <> 'descartado' THEN
            RAISE EXCEPTION 'borrador_inmutable: un borrador incorporado solo se firma (vía el documento) o se descarta'
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    IF NEW.estado = 'borrador' THEN  -- edición de una persona
        IF NEW.version <> OLD.version + 1 OR aq_usuario_actual() IS NULL
           OR aq_sin_sesion_humana()
           OR (to_jsonb(NEW) - ARRAY['contenido', 'contenido_sha256', 'version', 'actualizado_en'])
              <> (to_jsonb(OLD) - ARRAY['contenido', 'contenido_sha256', 'version', 'actualizado_en']) THEN
            RAISE EXCEPTION 'borrador_edicion: solo una persona edita el contenido, subiendo la versión'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    -- Decisiones: siempre de la persona del contexto
    IF NEW.decidido_por IS DISTINCT FROM aq_usuario_actual()
       OR aq_sin_sesion_humana() THEN
        RAISE EXCEPTION 'borrador_decision: decide la persona con sesión (decidido_por = app.usuario_id)'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF NEW.version <> OLD.version OR NEW.contenido IS DISTINCT FROM OLD.contenido THEN
        RAISE EXCEPTION 'borrador_decision: se decide sobre la versión revisada, sin cambiar el contenido'
            USING ERRCODE = 'check_violation';
    END IF;

    IF NEW.estado = 'incorporado' THEN
        IF NOT aq_reautenticado(NEW.decidido_por) THEN
            RAISE EXCEPTION 'borrador_sin_reautenticacion: incorporar exige reautenticación' USING ERRCODE = 'insufficient_privilege';
        END IF;
        SELECT tipo, referencia_id, estado, huella_contenido INTO d FROM documentos_firmados WHERE id = NEW.documento_firmado_id;
        IF d.tipo IS DISTINCT FROM 'dictamen_auditoria' OR d.referencia_id IS DISTINCT FROM NEW.corrida_id
           OR d.estado IS DISTINCT FROM 'pendiente_firma' OR d.huella_contenido IS DISTINCT FROM NEW.huella_incorporada THEN
            RAISE EXCEPTION 'borrador_incorporacion: el dictamen pendiente de la corrida no tiene la huella incorporada'
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.estado = 'aprobado' THEN
        IF NOT aq_reautenticado(NEW.decidido_por) THEN
            RAISE EXCEPTION 'borrador_sin_reautenticacion: aprobar exige reautenticación' USING ERRCODE = 'insufficient_privilege';
        END IF;
        IF NEW.tipo = 'orden_trabajo' AND NOT EXISTS (SELECT 1 FROM ordenes WHERE id = NEW.orden_id AND borrador_id = NEW.id) THEN
            RAISE EXCEPTION 'borrador_aprobacion: la orden registrada no corresponde a este borrador' USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.tipo = 'actualizacion_normativa' AND NOT EXISTS (
               SELECT 1 FROM normas_versiones WHERE id = NEW.norma_version_id AND borrador_id = NEW.id) THEN
            RAISE EXCEPTION 'borrador_aprobacion: la versión normativa no corresponde a este borrador' USING ERRCODE = 'check_violation';
        END IF;
    ELSIF NEW.estado <> 'descartado' THEN
        RAISE EXCEPTION 'borrador_transicion: de % a % no es una transición válida', OLD.estado, NEW.estado
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION borradores_agente_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' OR NEW.version <> OLD.version THEN
        INSERT INTO borradores_agente_revisiones (borrador_id, organizacion_id, version, contenido, contenido_sha256,
                                                  autor, autor_usuario_id)
        VALUES (NEW.id, NEW.organizacion_id, NEW.version, NEW.contenido, NEW.contenido_sha256,
                CASE WHEN TG_OP = 'INSERT' THEN 'agente' ELSE 'persona' END,
                CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE aq_usuario_actual() END);
    END IF;
    RETURN NULL;
END;
$$;

-- Único camino a oficial: la firma del documento donde se incorporó
CREATE FUNCTION documentos_firmados_borrador_oficial() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE borradores_agente SET estado = 'oficial', oficial_en = NEW.firmado_en, actualizado_en = now()
     WHERE documento_firmado_id = NEW.id AND estado = 'incorporado' AND huella_incorporada = NEW.huella_contenido;
    RETURN NULL;
END;
$$;

-- La firma la hace una persona reautenticada (firma.reautenticar fija app.reautenticacion): ni una cuenta
-- de servicio ni el asistente pasan un documento a 'firmado', aunque la RLS les deje hacer UPDATE
CREATE FUNCTION documentos_firmados_firma_humana() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'aquality_rls' AND (aq_sin_sesion_humana()
            OR NEW.firmante_id IS DISTINCT FROM aq_usuario_actual() OR NOT aq_reautenticado(NEW.firmante_id)) THEN
        RAISE EXCEPTION 'firma_sin_reautenticacion: firma la persona con sesión, reautenticada en esta transacción'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION borradores_revisiones_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'revision_inmutable: una revisión de borrador no se modifica ni se borra' USING ERRCODE = 'check_violation';
END;
$$;

CREATE TRIGGER aq_completar_organizacion BEFORE INSERT ON borradores_agente
    FOR EACH ROW EXECUTE FUNCTION aq_completar_organizacion('solicitado_por', 'usuarios', 'org');
CREATE TRIGGER tr_borradores_agente_insercion BEFORE INSERT ON borradores_agente
    FOR EACH ROW EXECUTE FUNCTION borradores_agente_insercion();
CREATE TRIGGER tr_borradores_agente_transicion BEFORE UPDATE OR DELETE ON borradores_agente
    FOR EACH ROW EXECUTE FUNCTION borradores_agente_transicion();
CREATE TRIGGER tr_borradores_agente_revision AFTER INSERT OR UPDATE ON borradores_agente
    FOR EACH ROW EXECUTE FUNCTION borradores_agente_revision();
CREATE TRIGGER tr_borradores_revisiones_inmutable BEFORE UPDATE OR DELETE ON borradores_agente_revisiones
    FOR EACH ROW EXECUTE FUNCTION borradores_revisiones_inmutable();
CREATE TRIGGER tr_borradores_agente_sin_truncate BEFORE TRUNCATE ON borradores_agente
    FOR EACH STATEMENT EXECUTE FUNCTION borradores_agente_transicion();
CREATE TRIGGER tr_borradores_revisiones_sin_truncate BEFORE TRUNCATE ON borradores_agente_revisiones
    FOR EACH STATEMENT EXECUTE FUNCTION borradores_revisiones_inmutable();
CREATE TRIGGER tr_documentos_firmados_firma_humana BEFORE UPDATE OF estado ON documentos_firmados
    FOR EACH ROW WHEN (OLD.estado = 'pendiente_firma' AND NEW.estado = 'firmado')
    EXECUTE FUNCTION documentos_firmados_firma_humana();
CREATE TRIGGER tr_documentos_firmados_borrador_oficial AFTER UPDATE OF estado ON documentos_firmados
    FOR EACH ROW WHEN (OLD.estado = 'pendiente_firma' AND NEW.estado = 'firmado')
    EXECUTE FUNCTION documentos_firmados_borrador_oficial();

CREATE INDEX idx_borradores_agente_organizacion ON borradores_agente (organizacion_id);
ALTER TABLE borradores_agente ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON borradores_agente TO aquality_rls
    USING (organizacion_id = (SELECT aq_org_actual())
           AND (red_id IS NULL OR red_id = ANY ((SELECT aq_redes_visibles())::integer[])));
ALTER TABLE borradores_agente_revisiones ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON borradores_agente_revisiones TO aquality_rls
    USING (organizacion_id = (SELECT aq_org_actual()));

-- E0 (G-E0-21): sin DELETE para el rol de la RLS aunque aq_otorgar_rls() corra en cada arranque
INSERT INTO aq_permisos_rls (tabla, permisos, motivo) VALUES
    ('borradores_agente', '{SELECT,INSERT,UPDATE}', 'E5 (A2): un borrador no se borra; se descarta con motivo'),
    ('borradores_agente_revisiones', '{SELECT,INSERT}', 'E5 (A2): las revisiones de un borrador son inmutables');
SELECT aq_otorgar_rls();
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Deshace 9002 (la prueba de migración de F13 baja hasta 0014). En producción: restaurar un respaldo."""
    op.execute("""
        DELETE FROM aq_permisos_rls WHERE tabla IN ('borradores_agente', 'borradores_agente_revisiones');
        DROP TRIGGER tr_documentos_firmados_borrador_oficial ON documentos_firmados;
        DROP TRIGGER tr_documentos_firmados_firma_humana ON documentos_firmados;
        ALTER TABLE normas_versiones DROP CONSTRAINT fk_nv_borrador;
        DROP TABLE borradores_agente_revisiones;
        DROP TABLE borradores_agente;
        DROP FUNCTION documentos_firmados_borrador_oficial();
        DROP FUNCTION documentos_firmados_firma_humana();
        DROP FUNCTION borradores_agente_revision();
        DROP FUNCTION borradores_agente_transicion();
        DROP FUNCTION borradores_agente_insercion();
        DROP FUNCTION borradores_revisiones_inmutable();
        DROP FUNCTION aq_reautenticado(integer);
    """)
