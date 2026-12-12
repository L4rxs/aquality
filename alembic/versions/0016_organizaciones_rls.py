# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F13 (2/2): organizaciones, pertenencia y aislamiento con Row-Level Security (ADR 0016).

- ``organizaciones`` y la organización **inicial** (id 1): una instalación F27b pasa
  entera a ella (``ADD COLUMN … DEFAULT 1``: no reescribe filas ni dispara los
  disparadores de inmutabilidad, así que los firmados no cambian).
- ``organizacion_id`` en ``redes``, ``usuarios`` y las tablas con datos de una
  organización que no cuelgan de una red con ``red_id`` obligatorio. Al insertar sin
  valor, el disparador ``aq_completar_organizacion`` lo toma del contexto, de la fila
  padre (red, proyecto, corrida, escenario, calibración, plan, usuario, perfil o aval)
  o, si la instalación tiene una sola organización, de esa.
- ``usuarios_redes``: lista opcional de redes de un usuario (vacía = todas las de su
  organización).
- Códigos de red únicos **por organización** y nombres visibles únicos dentro de
  cada organización (D-F11-4, sin distinguir mayúsculas ni espacios de los extremos).
  Si ya había nombres repetidos, los posteriores reciben « (2) », « (3) »…
- Rol ``aquality_rls`` (sin BYPASSRLS) con permisos de lectura y escritura sobre las
  tablas (no sobre las particiones) y políticas ``aq_aislamiento`` en todas las
  tablas con datos de una organización, también las particionadas. Las vistas pasan
  a ``security_invoker`` para no saltarse la RLS.

``downgrade()`` quita todo lo anterior; los nombres de red desambiguados se conservan.
"""

from __future__ import annotations

import os

from sqlalchemy import text

from alembic import op

revision = "0016_organizaciones_rls"
down_revision = "0015_renombre_red"
branch_labels = None
depends_on = None

# Tablas aisladas por su red (red_id obligatorio o filas sin red que no son de nadie).
TABLAS_POR_RED = (
    "nodos tuberias confianza_nodo mediciones_campo resultados_simulacion telemetria_raw "
    "telemetria_promedios modelos_version planes_visita planes_visita_puntos comandos_scada "
    "balance_hidrico calibraciones configuracion_alertas configuracion_calidad cuadrillas "
    "datos_facturacion detecciones_anomalias ordenes patrones_demanda predicciones_demanda "
    "resultados_calidad sectores_hidraulicos simulaciones"
).split()

# Tablas con columna organizacion_id: (tabla, columna de red o None, origen del valor
# por defecto para el disparador: (columna de NEW, tabla padre, cómo leer la organización)).
TABLAS_POR_ORGANIZACION: tuple[tuple[str, str | None, tuple[str, str, str] | None, bool], ...] = (
    # (tabla, columna de red, padre, admite NULL)
    ("usuarios", None, None, False),
    ("perfiles_profesionales", None, ("usuario_id", "usuarios", "org"), False),
    ("documentos_firmados", None, ("perfil_id", "perfiles_profesionales", "org"), False),
    ("avales_reglas", None, ("perfil_id", "perfiles_profesionales", "org"), False),
    ("revocaciones_aval", None, ("aval_id", "avales_reglas", "org"), False),
    ("bitacora_accesos", None, ("usuario_id", "usuarios", "org"), True),
    ("auditoria_proyectos", "red_objetivo_id", ("red_objetivo_id", "redes", "org"), False),
    ("auditoria_corridas", None, ("project_id", "auditoria_proyectos", "org"), False),
    ("auditoria_hallazgos", None, ("run_id", "auditoria_corridas", "org"), False),
    ("alertas", "red_id", ("red_id", "redes", "org"), False),
    ("tareas_async", "red_id", ("red_id", "redes", "org"), False),
    ("importaciones_red", "red_id", ("red_id", "redes", "org"), False),
    ("reportes_generados", "red_id", ("red_id", "redes", "org"), False),
    ("escenarios", "red_id", ("red_id", "redes", "org"), False),
    ("modificaciones_escenario", None, ("escenario_id", "escenarios", "org"), False),
    ("resultados_escenario", None, ("escenario_id", "escenarios", "org"), False),
    ("nodos_ajustados", None, ("calibracion_id", "calibraciones", "red"), False),
    ("planes_visita_enlaces", None, ("plan_id", "planes_visita", "red"), False),
)

FUNCIONES = """
-- aq_redes_visibles nombra columnas y tablas que se crean más abajo en esta revisión
SET LOCAL check_function_bodies = off;
CREATE TABLE organizaciones (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(63) NOT NULL UNIQUE,
    nombre VARCHAR(200) NOT NULL,
    nit VARCHAR(20),
    inicial BOOLEAN NOT NULL DEFAULT FALSE,
    activa BOOLEAN NOT NULL DEFAULT TRUE,
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_organizaciones_codigo CHECK (codigo ~ '^[a-z0-9][a-z0-9_-]*$')
);
CREATE UNIQUE INDEX uq_organizaciones_inicial ON organizaciones (inicial) WHERE inicial;
COMMENT ON TABLE organizaciones IS
    'F13: empresas u operadores. Cada red y cada usuario pertenecen a una; la RLS aísla sus datos';
COMMENT ON COLUMN organizaciones.inicial IS
    'F13: la organización que recibió los datos de la instalación anterior a F13 (y las claves del almacén sin prefijo)';

-- Contexto de la transacción (api.core.rls): vacío = sin organización
CREATE FUNCTION aq_org_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.organizacion_id', true), '')::integer
$$;
CREATE FUNCTION aq_usuario_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.usuario_id', true), '')::integer
$$;
-- La única organización de una instalación propia; NULL si hay varias
CREATE FUNCTION aq_org_unica() RETURNS integer LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT CASE WHEN count(*) = 1 THEN min(id) END FROM organizaciones
$$;
-- Redes visibles en el contexto: las de la organización, filtradas por la lista del usuario
CREATE FUNCTION aq_redes_visibles() RETURNS integer[] LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT COALESCE(array_agg(r.id ORDER BY r.id), '{}')
      FROM redes r
     WHERE r.organizacion_id = aq_org_actual()
       AND (NOT EXISTS (SELECT 1 FROM usuarios_redes ur WHERE ur.usuario_id = aq_usuario_actual())
            OR r.id IN (SELECT ur.red_id FROM usuarios_redes ur WHERE ur.usuario_id = aq_usuario_actual()))
$$;
-- True si el usuario del contexto tiene una lista de redes en usuarios_redes
CREATE FUNCTION aq_usuario_limitado() RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT EXISTS (SELECT 1 FROM usuarios_redes WHERE usuario_id = aq_usuario_actual())
$$;
-- Códigos de red ocupados en toda la plataforma (el código es el identificador técnico
-- global de rutas, cachés y tareas). Solo devuelve códigos con el prefijo pedido, no
-- nombres ni organizaciones.
CREATE FUNCTION aq_codigos_red_ocupados(prefijo text) RETURNS SETOF text LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT codigo FROM redes WHERE left(codigo, length(prefijo)) = prefijo
$$;
COMMENT ON FUNCTION aq_redes_visibles() IS
    'F13: redes visibles para la RLS (organización del contexto y, si existe, lista del usuario en usuarios_redes)';

-- organizacion_id al insertar sin valor: contexto, fila padre o la única organización.
-- TG_ARGV: columna de NEW, tabla padre y 'org' (el padre tiene organizacion_id) o
-- 'red' (el padre cuelga de una red).
CREATE FUNCTION aq_completar_organizacion() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    v integer;
BEGIN
    IF NEW.organizacion_id IS NOT NULL THEN
        RETURN NEW;
    END IF;
    v := aq_org_actual();
    IF v IS NULL AND TG_NARGS = 3 THEN
        IF TG_ARGV[1] = 'redes' THEN
            EXECUTE format('SELECT organizacion_id FROM redes WHERE id = ($1).%I', TG_ARGV[0]) INTO v USING NEW;
        ELSIF TG_ARGV[2] = 'red' THEN
            EXECUTE format('SELECT r.organizacion_id FROM %I p JOIN redes r ON r.id = p.red_id WHERE p.id = ($1).%I',
                           TG_ARGV[1], TG_ARGV[0]) INTO v USING NEW;
        ELSE
            EXECUTE format('SELECT organizacion_id FROM %I WHERE id = ($1).%I', TG_ARGV[1], TG_ARGV[0])
               INTO v USING NEW;
        END IF;
    END IF;
    NEW.organizacion_id := COALESCE(v, aq_org_unica());
    RETURN NEW;
END $$;

-- Permisos del rol de la RLS sobre lo que existe (tablas, no particiones). La llaman
-- esta revisión y el `init` en cada arranque, y la tarea de particiones tras crear una.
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
COMMENT ON FUNCTION aq_otorgar_rls() IS 'F13: permisos del rol aquality_rls (idempotente; la llama el init)';
"""

ROL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_rls') THEN
        CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
    END IF;
    IF NOT pg_has_role(current_user, 'aquality_rls', 'MEMBER') THEN
        EXECUTE format('GRANT aquality_rls TO %I', current_user);
    END IF;
END $$;
"""

# Teselas de Martin (sin RLS: lo protege Caddy con /api/v1/auth/teselas). Con `red`, solo
# esa red; sin `red`, todas las de la organización `org` (la vista de todas las redes ya no
# usa las vistas globales mvt_nodos/mvt_tuberias, que salen de la configuración de Martin).
_FILTRO_TESELA = """(
           CASE WHEN query->>'red' IS NOT NULL THEN {a}.red_id = (query->>'red')::integer
                ELSE {a}.red_id IN (SELECT r.id FROM redes r WHERE r.organizacion_id = (query->>'org')::integer)
           END)"""
FUNCIONES_TESELAS = f"""
CREATE OR REPLACE FUNCTION public.mvt_red_nodos(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.red_id, n.tipo, n.elevacion, n.sector,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodos n
         WHERE n.activo = true
           AND n.geom IS NOT NULL
           AND {_FILTRO_TESELA.format(a="n")}
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.tipo) IN ('tank', 'reservoir'))
      ) t
$function$;

CREATE OR REPLACE FUNCTION public.mvt_red_tuberias(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.red_id, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND {_FILTRO_TESELA.format(a="p")}
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;
"""

POLITICA_RED = "red_id = ANY ((SELECT aq_redes_visibles())::integer[])"


def _politica_organizacion(col_red: str | None) -> str:
    base = "organizacion_id = (SELECT aq_org_actual())"
    if col_red:
        base += f" AND ({col_red} IS NULL OR {col_red} = ANY ((SELECT aq_redes_visibles())::integer[]))"
    return base


def _nombre_organizacion_inicial() -> str:
    return (os.getenv("ORGANIZACION_INICIAL_NOMBRE") or "Organización inicial").strip()[:200]


def upgrade() -> None:
    op.execute(FUNCIONES)
    op.get_bind().execute(
        text("INSERT INTO organizaciones (id, codigo, nombre, inicial) VALUES (1, 'inicial', :n, true)"),
        {"n": _nombre_organizacion_inicial()},
    )
    op.execute("SELECT setval('organizaciones_id_seq', 1)")

    # Redes: organización y nombre visible único por organización (D-F11-4). El código
    # sigue siendo único en toda la plataforma: es el identificador técnico de rutas,
    # cachés y argumentos de tareas (ADR 0016).
    op.execute("""
        ALTER TABLE redes ADD COLUMN organizacion_id INTEGER NOT NULL DEFAULT 1 REFERENCES organizaciones(id);
        ALTER TABLE redes ALTER COLUMN organizacion_id SET DEFAULT COALESCE(aq_org_actual(), aq_org_unica());
        CREATE INDEX idx_redes_organizacion ON redes (organizacion_id);
    """)
    op.execute("""
        -- Nombres originales de las redes renombradas, para devolverlos en el downgrade
        CREATE TABLE aq_nombres_red_f13 (red INTEGER PRIMARY KEY, nombre TEXT NOT NULL);
        -- D-M2-1 (F24c): el sufijo " (n)" debe caber en la columna real. redes.nombre es
        -- varchar(100) (heredado de municipios.nombre): se recorta el nombre antes de agregar
        -- el sufijo según el largo declarado de la columna (sin límite si es text).
        DO $$
        DECLARE r record; n int; candidato text; sufijo text; largo int;
        BEGIN
            SELECT character_maximum_length INTO largo
              FROM information_schema.columns
             WHERE table_schema = current_schema() AND table_name = 'redes' AND column_name = 'nombre';
            FOR r IN SELECT id, organizacion_id, nombre,
                            row_number() OVER (PARTITION BY organizacion_id, lower(btrim(nombre)) ORDER BY id) AS k
                       FROM redes LOOP
                IF r.k > 1 THEN
                    n := r.k;
                    LOOP
                        sufijo := ' (' || n || ')';
                        candidato := rtrim(left(btrim(r.nombre), COALESCE(largo, 190 + length(sufijo))
                                                                 - length(sufijo))) || sufijo;
                        EXIT WHEN NOT EXISTS (SELECT 1 FROM redes WHERE organizacion_id = r.organizacion_id
                                                AND lower(btrim(nombre)) = lower(candidato));
                        n := n + 1;
                    END LOOP;
                    RAISE NOTICE 'F13 (D-F11-4): la red % "%" pasa a llamarse "%"', r.id, r.nombre, candidato;
                    INSERT INTO aq_nombres_red_f13 (red, nombre) VALUES (r.id, r.nombre);
                    UPDATE redes SET nombre = candidato WHERE id = r.id;
                END IF;
            END LOOP;
        END $$;
        CREATE UNIQUE INDEX uq_redes_organizacion_nombre ON redes (organizacion_id, lower(btrim(nombre)));
        COMMENT ON COLUMN redes.organizacion_id IS 'F13: organización dueña de la red';
    """)

    op.execute("""
        CREATE TABLE usuarios_redes (
            usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
            red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
            PRIMARY KEY (usuario_id, red_id)
        );
        CREATE INDEX idx_usuarios_redes_red ON usuarios_redes (red_id);
        COMMENT ON TABLE usuarios_redes IS
            'F13: redes a las que se limita un usuario (sin filas = todas las de su organización)';
    """)

    for tabla, _col_red, padre, nula in TABLAS_POR_ORGANIZACION:
        op.execute(
            f"ALTER TABLE {tabla} ADD COLUMN organizacion_id INTEGER NOT NULL DEFAULT 1 REFERENCES organizaciones(id)"
        )
        op.execute(f"ALTER TABLE {tabla} ALTER COLUMN organizacion_id DROP DEFAULT")
        if nula:
            op.execute(f"ALTER TABLE {tabla} ALTER COLUMN organizacion_id DROP NOT NULL")
        argumentos = ", ".join(f"'{a}'" for a in padre) if padre else ""
        op.execute(
            f"CREATE TRIGGER aq_completar_organizacion BEFORE INSERT ON {tabla} "
            f"FOR EACH ROW EXECUTE FUNCTION aq_completar_organizacion({argumentos})"
        )
        op.execute(f"CREATE INDEX idx_{tabla}_organizacion ON {tabla} (organizacion_id)")
    # Los nombres de usuario siguen siendo únicos en toda la instalación (el login no pide organización)

    op.execute(ROL)
    op.execute("SELECT aq_otorgar_rls()")

    # Políticas: una por tabla, para todas las órdenes (USING y WITH CHECK iguales)
    for tabla in TABLAS_POR_RED:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY aq_aislamiento ON {tabla} TO aquality_rls USING ({POLITICA_RED})")
    for tabla, col_red, _padre, _nula in TABLAS_POR_ORGANIZACION:
        op.execute(f"ALTER TABLE {tabla} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY aq_aislamiento ON {tabla} TO aquality_rls USING ({_politica_organizacion(col_red)})")
    op.execute(f"""
        ALTER TABLE redes ENABLE ROW LEVEL SECURITY;
        -- Sin aq_redes_visibles() en la condición de la fila: una red recién insertada no está
        -- en la foto de la función y el INSERT ... RETURNING fallaría.
        CREATE POLICY aq_aislamiento ON redes TO aquality_rls
            USING (organizacion_id = (SELECT aq_org_actual())
                   AND (NOT (SELECT aq_usuario_limitado()) OR id = ANY ((SELECT aq_redes_visibles())::integer[])))
            WITH CHECK (organizacion_id = (SELECT aq_org_actual()));
        ALTER TABLE organizaciones ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON organizaciones TO aquality_rls USING (id = (SELECT aq_org_actual()));
        ALTER TABLE usuarios_redes ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON usuarios_redes TO aquality_rls
            USING (usuario_id IN (SELECT id FROM usuarios) AND {POLITICA_RED});
        REVOKE INSERT, UPDATE, DELETE ON organizaciones FROM aquality_rls;
    """)
    op.execute(FUNCIONES_TESELAS)
    # Las vistas se evalúan con los permisos de quien consulta (si no, saltarían la RLS)
    op.execute("""
        DO $$
        DECLARE v record;
        BEGIN
            FOR v IN SELECT viewname FROM pg_views WHERE schemaname = 'public'
                       AND viewname NOT IN ('geography_columns', 'geometry_columns') LOOP
                EXECUTE format('ALTER VIEW public.%I SET (security_invoker = true)', v.viewname);
            END LOOP;
        END $$;
    """)


def downgrade() -> None:
    op.execute("""
        DO $$
        DECLARE v record;
        BEGIN
            FOR v IN SELECT viewname FROM pg_views WHERE schemaname = 'public'
                       AND viewname NOT IN ('geography_columns', 'geometry_columns') LOOP
                EXECUTE format('ALTER VIEW public.%I RESET (security_invoker)', v.viewname);
            END LOOP;
        END $$;
    """)
    op.execute(
        FUNCIONES_TESELAS.replace(_FILTRO_TESELA.format(a="n"), "n.red_id = (query->>'red')::integer").replace(
            _FILTRO_TESELA.format(a="p"), "p.red_id = (query->>'red')::integer"
        )
    )
    todas = [*TABLAS_POR_RED, *(t for t, *_ in TABLAS_POR_ORGANIZACION), "redes", "organizaciones", "usuarios_redes"]
    for tabla in todas:
        op.execute(f"DROP POLICY IF EXISTS aq_aislamiento ON {tabla}")
        op.execute(f"ALTER TABLE {tabla} DISABLE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        DECLARE r record;
        BEGIN
            FOR r IN SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relispartition AND relkind IN ('r', 'p') LOOP
                EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', r.relname);
            END LOOP;
            REVOKE ALL ON ALL TABLES IN SCHEMA public FROM aquality_rls;
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM aquality_rls;
            REVOKE USAGE ON SCHEMA public FROM aquality_rls;
            EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM aquality_rls', current_database());
        END $$;
    """)
    for tabla, *_ in TABLAS_POR_ORGANIZACION:
        op.execute(f"DROP TRIGGER aq_completar_organizacion ON {tabla}")
        op.execute(f"ALTER TABLE {tabla} DROP COLUMN organizacion_id")
    op.execute("""
        DROP TABLE usuarios_redes;
        DROP INDEX uq_redes_organizacion_nombre;
        UPDATE redes r SET nombre = l.nombre FROM aq_nombres_red_f13 l WHERE l.red = r.id;
        DROP TABLE aq_nombres_red_f13;
        ALTER TABLE redes DROP COLUMN organizacion_id;
        DROP TABLE organizaciones;
        DROP FUNCTION aq_otorgar_rls();
        DROP FUNCTION aq_completar_organizacion();
        DROP FUNCTION aq_codigos_red_ocupados(text);
        DROP FUNCTION aq_usuario_limitado();
        DROP FUNCTION aq_redes_visibles();
        DROP FUNCTION aq_org_unica();
        DROP FUNCTION aq_usuario_actual();
        DROP FUNCTION aq_org_actual();
    """)
