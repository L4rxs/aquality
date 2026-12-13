# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0.2 (R-EST-03.03): ``bitacora_accesos`` inmutable, mismo patrón que ``documentos_firmados``.

- ``aq_permisos_rls``: tablas a las que el rol ``aquality_rls`` recibe **menos** que
  SELECT, INSERT, UPDATE y DELETE. ``aq_otorgar_rls()`` (la llaman esta revisión, el
  ``init`` en cada arranque y la tarea de particiones) la consulta: sin esta tabla el
  ``init`` volvería a conceder UPDATE y DELETE en el siguiente arranque.
  ``bitacora_accesos`` queda con SELECT e INSERT; ``organizaciones`` con SELECT (lo que
  ya hacía ``scripts.migraciones.preparar_rls`` a mano).
- Disparador ``tr_bitacora_accesos_inmutable``: ninguna fila se modifica ni se borra,
  tampoco por el dueño del esquema (modo sistema). Única excepción: el
  ``ON DELETE SET NULL`` de ``usuarios`` (lo ejecuta la llave foránea, con
  ``pg_trigger_depth() > 1``, y solo puede poner ``usuario_id`` en NULL).
- Disparador ``tr_bitacora_accesos_sin_truncate``: tampoco se vacía con TRUNCATE.

``downgrade()`` existe para las pruebas de migración; en producción se vuelve atrás
restaurando un respaldo.
"""

from __future__ import annotations

from alembic import op

revision = "0021_bitacora_inmutable"
down_revision = "0020_presion_baja_alarma"
branch_labels = None
depends_on = None

# Cuerpo de aq_otorgar_rls() con la consulta a aq_permisos_rls
OTORGAR_NUEVO = """
CREATE OR REPLACE FUNCTION aq_otorgar_rls() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    r record;
    permisos text[];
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
            -- E0.2: tablas con permisos reducidos (aq_permisos_rls); el resto, los cuatro
            SELECT p.permisos INTO permisos FROM aq_permisos_rls p WHERE p.tabla = r.relname;
            IF permisos IS NULL THEN
                EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON public.%I TO aquality_rls', r.relname);
            ELSE
                EXECUTE format('REVOKE ALL ON public.%I FROM aquality_rls', r.relname);
                EXECUTE format('GRANT %s ON public.%I TO aquality_rls', array_to_string(permisos, ', '), r.relname);
            END IF;
        END IF;
    END LOOP;
    EXECUTE 'GRANT SELECT ON public.spatial_ref_sys TO aquality_rls';
    -- Tablas temporales de las cargas con COPY (api.core.copia)
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO aquality_rls', current_database());
END $$;
COMMENT ON FUNCTION aq_otorgar_rls() IS
    'F13 y E0.2: permisos del rol aquality_rls (idempotente; la llama el init). Respeta aq_permisos_rls';
"""

# Cuerpo de la revisión 0016, para el downgrade
OTORGAR_0016 = """
CREATE OR REPLACE FUNCTION aq_otorgar_rls() RETURNS void LANGUAGE plpgsql AS $$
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
COMMENT ON FUNCTION aq_otorgar_rls() IS 'F13: permisos del rol aquality_rls (idempotente; la llama el init)';
"""

SQL = """
CREATE TABLE aq_permisos_rls (
    tabla TEXT PRIMARY KEY,
    permisos TEXT[] NOT NULL,
    motivo TEXT NOT NULL,
    CONSTRAINT ck_aq_permisos_rls CHECK (
        cardinality(permisos) > 0 AND permisos <@ ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']::text[]
    )
);
COMMENT ON TABLE aq_permisos_rls IS
    'E0.2: tablas con menos permisos que SELECT, INSERT, UPDATE y DELETE para aquality_rls (las lee aq_otorgar_rls)';
INSERT INTO aq_permisos_rls (tabla, permisos, motivo) VALUES
    ('bitacora_accesos', '{SELECT,INSERT}', 'E0.2 (R-EST-03.03): bitácora inmutable'),
    ('organizaciones', '{SELECT}', 'F13: la API no crea ni cambia organizaciones');

CREATE FUNCTION bitacora_accesos_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'TRUNCATE' THEN
        RAISE EXCEPTION 'bitacora_inmutable: la bitácora de accesos no se vacía'
            USING ERRCODE = 'check_violation';
    END IF;
    -- Única excepción: ON DELETE SET NULL de usuarios (la acción de la llave foránea corre
    -- dentro de su propio disparador, por eso pg_trigger_depth() > 1)
    IF TG_OP = 'UPDATE' AND pg_trigger_depth() > 1
       AND OLD.usuario_id IS NOT NULL AND NEW.usuario_id IS NULL
       AND (to_jsonb(NEW) - 'usuario_id') = (to_jsonb(OLD) - 'usuario_id') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'bitacora_inmutable: el registro % de la bitácora no se modifica ni se borra', OLD.id
        USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER tr_bitacora_accesos_inmutable
    BEFORE UPDATE OR DELETE ON bitacora_accesos
    FOR EACH ROW EXECUTE FUNCTION bitacora_accesos_inmutable();
CREATE TRIGGER tr_bitacora_accesos_sin_truncate
    BEFORE TRUNCATE ON bitacora_accesos
    FOR EACH STATEMENT EXECUTE FUNCTION bitacora_accesos_inmutable();
COMMENT ON TABLE bitacora_accesos IS
    'F2: inicios de sesión y acciones sensibles con usuario, IP y fecha. E0.2: inmutable (disparador)';
"""


def upgrade() -> None:
    op.execute(SQL)
    op.execute(OTORGAR_NUEVO)
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER tr_bitacora_accesos_sin_truncate ON bitacora_accesos;
        DROP TRIGGER tr_bitacora_accesos_inmutable ON bitacora_accesos;
        DROP FUNCTION bitacora_accesos_inmutable();
        COMMENT ON TABLE bitacora_accesos IS
            'F2: inicios de sesión y acciones sensibles (calibración, reglas, telecontrol) con usuario, IP y fecha';
    """)
    op.execute(OTORGAR_0016)
    op.execute("DROP TABLE aq_permisos_rls")
    op.execute("SELECT aq_otorgar_rls()")
    op.execute("REVOKE INSERT, UPDATE, DELETE ON organizaciones FROM aquality_rls")
