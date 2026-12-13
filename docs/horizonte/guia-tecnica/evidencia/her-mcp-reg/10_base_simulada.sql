-- Spike REG: base mínima que simula lo que ya existe en Aquality f9e802d.
-- Rol aquality_rls: copiado de /home/claude/aquality/alembic/versions/0016_organizaciones_rls.py (constante ROL).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_rls') THEN
        CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT pg_has_role(current_user, 'aquality_rls', 'MEMBER') THEN
        EXECUTE format('GRANT aquality_rls TO %I', current_user);
    END IF;
END $$;
;
CREATE TABLE organizaciones (id SERIAL PRIMARY KEY, codigo VARCHAR(63) NOT NULL UNIQUE, nombre VARCHAR(200) NOT NULL);
CREATE TABLE usuarios (id SERIAL PRIMARY KEY, organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id), username VARCHAR(50) NOT NULL);
-- Stub del contrato E0 (la tabla real la diseña 03-E0):
CREATE TABLE cuentas_servicio (id SERIAL PRIMARY KEY, organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id), nombre VARCHAR(100) NOT NULL, alcances TEXT[] NOT NULL, token_sha256 CHAR(64) NOT NULL UNIQUE, revocada_en TIMESTAMPTZ);
-- Funciones de contexto copiadas de /home/claude/aquality/alembic/versions/0016_organizaciones_rls.py (L91-L96):
CREATE FUNCTION aq_org_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.organizacion_id', true), '')::integer
$$;
CREATE FUNCTION aq_usuario_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.usuario_id', true), '')::integer
$$;
-- aq_otorgar_rls() copiada de /home/claude/aquality/alembic/versions/0016_organizaciones_rls.py (L155-L181):
CREATE FUNCTION aq_otorgar_rls() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    r record;
BEGIN
    EXECUTE 'GRANT USAGE ON SCHEMA public TO aquality_rls';
    FOR r IN SELECT c.relname, c.relkind, c.relispartition FROM pg_class c
              WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'S')
                AND c.relname NOT IN ('alembic_version', 'spatial_ref_sys')
                AND left(c.relname, 3) <> 'aq_'  -- registros de las migraciones
                AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass
                                   AND d.objid = c.oid AND d.deptype = 'e') LOOP
        IF r.relispartition THEN
            -- Solo por el padre (donde están las políticas); RLS sin políticas como respaldo
            EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', r.relname);
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('GRANT USAGE, SELECT, UPDATE ON SEQUENCE public.%I TO aquality_rls', r.relname);
        ELSIF r.relkind = 'v' THEN
            EXECUTE format('GRANT SELECT ON public.%I TO aquality_rls', r.relname);
        ELSE
            EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);
        END IF;
    END LOOP;
    EXECUTE 'GRANT SELECT ON public.spatial_ref_sys TO aquality_rls';
    -- Tablas temporales de las cargas con COPY (api.core.copia)
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls', current_database());
END $$;
