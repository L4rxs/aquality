-- {{MIG:E3:1}}_asistente — upgrade (SQL que la revisión Alembic ejecuta con op.execute).
-- Ejecuciones del asistente (ORQ), aprobaciones con reautenticación y activaciones de NUB.

CREATE TABLE asistente_conversaciones (
    id              bigserial PRIMARY KEY,
    organizacion_id integer NOT NULL REFERENCES organizaciones(id),
    usuario_id      integer NOT NULL REFERENCES usuarios(id),
    red_id          integer REFERENCES redes(id),
    titulo          text,
    creada_en       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_asistente_conversaciones_org_usuario ON asistente_conversaciones (organizacion_id, usuario_id, creada_en DESC);

CREATE TABLE asistente_ejecuciones (
    id              bigserial PRIMARY KEY,
    conversacion_id bigint NOT NULL REFERENCES asistente_conversaciones(id) ON DELETE RESTRICT,
    organizacion_id integer NOT NULL REFERENCES organizaciones(id),
    usuario_id      integer NOT NULL REFERENCES usuarios(id),
    task_id         varchar(255),                       -- último task_id de tareas_async (ejecutar o reanudar)
    estado          text NOT NULL DEFAULT 'pendiente' CHECK (estado IN (
                        'pendiente', 'ejecutando', 'esperando_aprobacion', 'completada',
                        'bloqueada_fidelidad', 'rechazada_limite', 'error')),
    pregunta        text NOT NULL,
    historial       jsonb,                              -- ModelMessagesTypeAdapter.dump_json (estado diferido)
    respuesta       text,
    procedencia     jsonb,                              -- herramientas, versiones de motor y reglas, fecha de datos
    fidelidad       jsonb,                              -- salida del verificador determinista (R-AUT-03)
    uso             jsonb,                              -- RunUsage (requests, tool_calls, tokens)
    proveedor       text NOT NULL DEFAULT 'local' CHECK (proveedor IN ('local', 'nube')),
    modelo_ref      text,                               -- referencia de la configuración de instalación, nunca un identificador literal en el repo
    error           text,
    creada_en       timestamptz NOT NULL DEFAULT now(),
    actualizada_en  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_asistente_ejecuciones_conversacion ON asistente_ejecuciones (conversacion_id, creada_en);
CREATE INDEX idx_asistente_ejecuciones_org_estado ON asistente_ejecuciones (organizacion_id, estado);
CREATE UNIQUE INDEX uq_asistente_ejecuciones_task ON asistente_ejecuciones (task_id) WHERE task_id IS NOT NULL;

CREATE TABLE asistente_aprobaciones (
    id              bigserial PRIMARY KEY,
    ejecucion_id    bigint NOT NULL REFERENCES asistente_ejecuciones(id) ON DELETE RESTRICT,
    organizacion_id integer NOT NULL REFERENCES organizaciones(id),
    tool_call_id    text NOT NULL,
    herramienta     text NOT NULL,
    argumentos      jsonb NOT NULL,                     -- DeferredToolRequests.validated_args[tool_call_id]
    estado          text NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'aprobada', 'rechazada', 'vencida')),
    motivo          text,
    decidido_por    integer REFERENCES usuarios(id),
    decidido_en     timestamptz,
    reautenticado   boolean NOT NULL DEFAULT false,
    creada_en       timestamptz NOT NULL DEFAULT now(),
    UNIQUE (ejecucion_id, tool_call_id),
    CHECK (estado = 'pendiente' OR (decidido_en IS NOT NULL AND (estado = 'vencida' OR (decidido_por IS NOT NULL AND reautenticado))))
);

-- Una decisión registrada no se cambia ni se borra (patrón de documentos_firmados).
CREATE FUNCTION aq_asistente_aprobacion_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'asistente_aprobaciones es inmutable: no se borran filas';
    END IF;
    IF OLD.estado <> 'pendiente' THEN
        RAISE EXCEPTION 'La aprobación % ya fue decidida (%): es inmutable', OLD.id, OLD.estado;
    END IF;
    IF NEW.tool_call_id <> OLD.tool_call_id OR NEW.herramienta <> OLD.herramienta OR NEW.argumentos <> OLD.argumentos
       OR NEW.ejecucion_id <> OLD.ejecucion_id OR NEW.organizacion_id <> OLD.organizacion_id THEN
        RAISE EXCEPTION 'Solo se registra la decisión; la llamada aprobada no cambia';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER aq_asistente_aprobacion_inmutable BEFORE UPDATE OR DELETE ON asistente_aprobaciones
    FOR EACH ROW EXECUTE FUNCTION aq_asistente_aprobacion_inmutable();

-- NUB (R-AUT-02.05): historial de activaciones por organización, solo inserción.
CREATE TABLE ia_nube_activaciones (
    id              bigserial PRIMARY KEY,
    organizacion_id integer NOT NULL REFERENCES organizaciones(id),
    accion          text NOT NULL CHECK (accion IN ('activar', 'desactivar')),
    perfil          text,                               -- nombre de un perfil definido en la configuración de instalación
    usuario_id      integer NOT NULL REFERENCES usuarios(id),
    reautenticado   boolean NOT NULL CHECK (reautenticado),
    motivo          text NOT NULL,
    creado_en       timestamptz NOT NULL DEFAULT now(),
    CHECK (accion = 'desactivar' OR perfil IS NOT NULL)
);
CREATE INDEX idx_ia_nube_activaciones_org ON ia_nube_activaciones (organizacion_id, creado_en DESC);
CREATE FUNCTION aq_ia_nube_solo_insercion() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'ia_nube_activaciones es inmutable (solo inserción)';
END $$;
CREATE TRIGGER aq_ia_nube_solo_insercion BEFORE UPDATE OR DELETE ON ia_nube_activaciones
    FOR EACH ROW EXECUTE FUNCTION aq_ia_nube_solo_insercion();
-- Estado vigente: la última fila por organización (sin filas = desactivado: NUB apagado por defecto).
CREATE VIEW ia_nube_estado AS
    SELECT DISTINCT ON (organizacion_id) organizacion_id, (accion = 'activar') AS activa, perfil, usuario_id, creado_en
      FROM ia_nube_activaciones ORDER BY organizacion_id, creado_en DESC, id DESC;

-- RLS por organización (mismo predicado que _politica_organizacion() de 0016).
ALTER TABLE asistente_conversaciones ENABLE ROW LEVEL SECURITY;
ALTER TABLE asistente_ejecuciones   ENABLE ROW LEVEL SECURITY;
ALTER TABLE asistente_aprobaciones  ENABLE ROW LEVEL SECURITY;
ALTER TABLE ia_nube_activaciones    ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON asistente_conversaciones TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()));
CREATE POLICY aq_aislamiento ON asistente_ejecuciones   TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()));
CREATE POLICY aq_aislamiento ON asistente_aprobaciones  TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()));
CREATE POLICY aq_aislamiento ON ia_nube_activaciones    TO aquality_rls USING (organizacion_id = (SELECT aq_org_actual()));
-- La vista respeta la RLS de la tabla base para quien consulta (PostgreSQL 15+).
ALTER VIEW ia_nube_estado SET (security_invoker = true);
GRANT SELECT, INSERT, UPDATE ON asistente_conversaciones, asistente_ejecuciones, asistente_aprobaciones TO aquality_rls;
GRANT SELECT, INSERT ON ia_nube_activaciones TO aquality_rls;
GRANT SELECT ON ia_nube_estado TO aquality_rls;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO aquality_rls;
