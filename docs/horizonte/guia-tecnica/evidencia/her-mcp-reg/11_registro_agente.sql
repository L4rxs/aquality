-- {{MIG:E2:1}}_registro_agente — cuerpo SQL de la migración (spike REG, PostgreSQL 18.6 / postgis 3.6).
-- Registro encadenado e inmutable de las acciones de agentes y de las llamadas a herramientas.

CREATE TABLE registro_agente (
    id BIGSERIAL PRIMARY KEY,
    organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
    secuencia BIGINT NOT NULL,
    ejecucion_id UUID NOT NULL,
    tipo_evento VARCHAR(30) NOT NULL CHECK (tipo_evento IN
        ('pregunta', 'llamada_herramienta', 'respuesta', 'aprobacion', 'rechazo', 'error')),
    usuario_id INTEGER REFERENCES usuarios(id),
    cuenta_servicio_id INTEGER REFERENCES cuentas_servicio(id),
    pregunta_sha256 CHAR(64) CHECK (pregunta_sha256 ~ '^[0-9a-f]{64}$'),
    herramienta VARCHAR(64) CHECK (herramienta ~ '^[a-z][a-z0-9_]{2,63}$'),
    version_herramienta VARCHAR(20),
    clave_idempotencia CHAR(64),
    entrada_sha256 CHAR(64),
    salida_sha256 CHAR(64),
    es_error BOOLEAN NOT NULL DEFAULT FALSE,
    configuracion_modelo VARCHAR(80),
    reglas_version VARCHAR(20) CHECK (reglas_version ~ '^R-[0-9a-f]{12}$'),
    modelo_version_id INTEGER,
    aprobacion JSONB,
    detalle JSONB NOT NULL DEFAULT '{}'::jsonb,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    hash_anterior CHAR(64) NOT NULL,
    hash_fila CHAR(64) NOT NULL UNIQUE,
    CONSTRAINT uq_registro_agente_secuencia UNIQUE (organizacion_id, secuencia),
    CONSTRAINT ck_registro_agente_actor CHECK (usuario_id IS NOT NULL OR cuenta_servicio_id IS NOT NULL),
    CONSTRAINT ck_registro_agente_llamada CHECK (
        tipo_evento <> 'llamada_herramienta'
        OR (herramienta IS NOT NULL AND version_herramienta IS NOT NULL
            AND entrada_sha256 IS NOT NULL AND (salida_sha256 IS NOT NULL OR es_error))
    ),
    CONSTRAINT ck_registro_agente_aprobacion CHECK (
        tipo_evento NOT IN ('aprobacion', 'rechazo')
        OR (usuario_id IS NOT NULL AND aprobacion ? 'reautenticado' AND (aprobacion->>'reautenticado')::boolean)
    )
);
CREATE INDEX ix_registro_agente_ejecucion ON registro_agente (ejecucion_id, secuencia);
CREATE INDEX ix_registro_agente_fecha ON registro_agente (organizacion_id, creado_en DESC);
COMMENT ON TABLE registro_agente IS
    'E2 (REG): acciones de agentes y llamadas a herramientas. Inmutable (disparador) y encadenado por SHA-256 por organización';
COMMENT ON COLUMN registro_agente.pregunta_sha256 IS
    'SHA-256 de ejecucion_id || pregunta normalizada. Nunca el texto (puede traer datos personales y esta tabla no se puede corregir)';
COMMENT ON COLUMN registro_agente.configuracion_modelo IS
    'Id interno de configuración del modelo de lenguaje (familia + licencia). Nunca el identificador del modelo (R-PRI-06)';

-- Cabeza de la cadena por organización: serializa los INSERT concurrentes (FOR UPDATE).
CREATE TABLE registro_agente_cabeza (
    organizacion_id INTEGER PRIMARY KEY REFERENCES organizaciones(id),
    secuencia BIGINT NOT NULL,
    hash_fila CHAR(64) NOT NULL,
    actualizado_en TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- Forma canónica de una fila (lo que cubre el hash). La fecha se fija en UTC para que el
-- resultado no dependa del TimeZone de la sesión.
CREATE FUNCTION aq_registro_agente_canon(r registro_agente) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT jsonb_build_object(
        'organizacion_id', r.organizacion_id, 'secuencia', r.secuencia, 'ejecucion_id', r.ejecucion_id,
        'tipo_evento', r.tipo_evento, 'usuario_id', r.usuario_id, 'cuenta_servicio_id', r.cuenta_servicio_id,
        'pregunta_sha256', r.pregunta_sha256, 'herramienta', r.herramienta,
        'version_herramienta', r.version_herramienta, 'clave_idempotencia', r.clave_idempotencia,
        'entrada_sha256', r.entrada_sha256, 'salida_sha256', r.salida_sha256, 'es_error', r.es_error,
        'configuracion_modelo', r.configuracion_modelo, 'reglas_version', r.reglas_version,
        'modelo_version_id', r.modelo_version_id, 'aprobacion', r.aprobacion, 'detalle', r.detalle,
        'creado_en', to_char(r.creado_en AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"')
    )::text
$$;

CREATE FUNCTION aq_registro_agente_hash(r registro_agente) RETURNS char(64) LANGUAGE sql STABLE AS $$
    SELECT encode(sha256(convert_to(r.hash_anterior || '|' || aq_registro_agente_canon(r), 'UTF8')), 'hex')
$$;

-- Encadenado: SECURITY DEFINER para escribir la cabeza (aquality_rls no tiene permisos sobre ella).
CREATE FUNCTION aq_registro_agente_encadenar() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    c record;
BEGIN
    IF NEW.organizacion_id IS NULL THEN
        NEW.organizacion_id := aq_org_actual();
    END IF;
    INSERT INTO registro_agente_cabeza (organizacion_id, secuencia, hash_fila)
        VALUES (NEW.organizacion_id, 0, repeat('0', 64)) ON CONFLICT (organizacion_id) DO NOTHING;
    SELECT secuencia, hash_fila INTO c FROM registro_agente_cabeza
     WHERE organizacion_id = NEW.organizacion_id FOR UPDATE;
    NEW.secuencia := c.secuencia + 1;
    NEW.hash_anterior := c.hash_fila;
    NEW.creado_en := clock_timestamp();
    NEW.hash_fila := aq_registro_agente_hash(NEW);
    UPDATE registro_agente_cabeza
       SET secuencia = NEW.secuencia, hash_fila = NEW.hash_fila, actualizado_en = NEW.creado_en
     WHERE organizacion_id = NEW.organizacion_id;
    RETURN NEW;
END $$;
CREATE TRIGGER tr_registro_agente_encadenar
    BEFORE INSERT ON registro_agente
    FOR EACH ROW EXECUTE FUNCTION aq_registro_agente_encadenar();

-- Inmutabilidad: mismo patrón que documentos_firmados_inmutable() (alembic/versions/0010_documentos_firmados.py
-- L79-L102), sin excepciones: ninguna fila se cambia ni se borra.
CREATE FUNCTION registro_agente_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'registro_agente_inmutable: el registro de agentes no se modifica ni se borra (%)', TG_OP
        USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_registro_agente_inmutable
    BEFORE UPDATE OR DELETE ON registro_agente
    FOR EACH ROW EXECUTE FUNCTION registro_agente_inmutable();
CREATE TRIGGER tr_registro_agente_sin_truncate
    BEFORE TRUNCATE ON registro_agente
    FOR EACH STATEMENT EXECUTE FUNCTION registro_agente_inmutable();
CREATE TRIGGER tr_registro_agente_cabeza_sin_borrar
    BEFORE DELETE OR TRUNCATE ON registro_agente_cabeza
    FOR EACH STATEMENT EXECUTE FUNCTION registro_agente_inmutable();

-- RLS (mismo predicado que _politica_organizacion() en 0016_organizaciones_rls.py L242-L243).
ALTER TABLE registro_agente ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento_leer ON registro_agente FOR SELECT TO aquality_rls
    USING (organizacion_id = (SELECT aq_org_actual()));
CREATE POLICY aq_aislamiento_insertar ON registro_agente FOR INSERT TO aquality_rls
    WITH CHECK (organizacion_id = (SELECT aq_org_actual()));
-- Cabeza: RLS con una política cerrada (USING false): aquality_rls no ve ni cambia nada aunque alguien
-- le otorgue permisos. Hace falta al menos una política: tests/test_f13_organizaciones.py:321 falla con
-- "Tablas con RLS pero sin política" para toda tabla con columna organizacion_id.
ALTER TABLE registro_agente_cabeza ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_cabeza_cerrada ON registro_agente_cabeza FOR ALL TO aquality_rls
    USING (false) WITH CHECK (false);
