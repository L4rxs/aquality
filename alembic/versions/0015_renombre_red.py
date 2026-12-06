# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F13 (1/2): renombre ``municipio`` → ``red`` y ``audit_*`` → ``auditoria_*`` (ADR 0005).

Solo renombra: no copia ni reescribe filas, así que conserva todos los datos, los
documentos firmados (sus filas no se tocan) y los SHA-256.

- ``municipios`` → ``redes`` (con su secuencia, su disparador y sus índices).
- ``municipio_id`` → ``red_id`` en todas las tablas. En las particionadas
  (``resultados_simulacion``, ``telemetria_raw``, ``mediciones_campo``) el
  renombre del padre se propaga a todas las particiones.
- ``audit_projects/runs/findings/rules`` → ``auditoria_proyectos/corridas/
  hallazgos/reglas`` y ``target_municipio_id`` → ``red_objetivo_id``.
- Índices, restricciones y secuencias cuyo nombre lleva ``municipio`` o
  ``audit_`` se renombran igual (también los de las particiones).
- Vistas: la columna ``municipio_id`` pasa a ``red_id`` y
  ``vista_resumen_municipio`` → ``vista_resumen_red``.
- Funciones SQL cuyo cuerpo nombraba las tablas o columnas viejas
  (``mvt_red_*``, ``presion_minima_red``, ``presion_maxima_estatica``) se recrean.

Los JSON guardados (``datos_render`` de los firmados, ``reglas_snapshot``…) no se
tocan: el código lee las dos claves.

``downgrade()`` deshace exactamente lo mismo (F13 lo pide reversible).
"""

from __future__ import annotations

from alembic import op

revision = "0015_renombre_red"
down_revision = "0014_gestion_usuarios"
branch_labels = None
depends_on = None

TABLAS = (
    ("municipios", "redes"),
    ("audit_projects", "auditoria_proyectos"),
    ("audit_runs", "auditoria_corridas"),
    ("audit_findings", "auditoria_hallazgos"),
    ("audit_rules", "auditoria_reglas"),
)

# Registro exacto de lo renombrado: `downgrade()` lo deshace en orden inverso.
_REGISTRO = """
CREATE TABLE aq_renombres_f13 (
    orden SERIAL PRIMARY KEY,
    clase TEXT NOT NULL,          -- tabla, vista, columna, columna_vista, restriccion, indice, secuencia, disparador
    tabla TEXT,
    viejo TEXT NOT NULL,
    nuevo TEXT NOT NULL
);
COMMENT ON TABLE aq_renombres_f13 IS 'F13: renombres de la revisión 0015, para deshacerlos con exactitud';
"""

# Renombra columnas, índices, restricciones y secuencias. Las columnas por nombre
# exacto; los demás objetos reemplazando fragmentos (en orden). Un nombre destino ya
# ocupado se deja y se avisa.
_RENOMBRAR_OBJETOS = """
DO $$
DECLARE
    r record;
    nuevo text;
    columnas text[][] := ARRAY[['municipio_id', 'red_id'], ['target_municipio_id', 'red_objetivo_id']];
    fragmentos text[][] := ARRAY[
        ['municipios', 'redes'], ['target_municipio', 'red_objetivo'], ['municipio', 'red'],
        ['audit_projects', 'auditoria_proyectos'], ['audit_runs', 'auditoria_corridas'],
        ['audit_findings', 'auditoria_hallazgos'], ['audit_rules', 'auditoria_reglas']];
    i int;
BEGIN
    -- Columnas de tablas y particionadas (las particiones heredan el renombre) y de vistas
    FOR r IN
        SELECT c.relname, c.relkind, a.attname
          FROM pg_attribute a
          JOIN pg_class c ON c.oid = a.attrelid
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v')
           AND NOT c.relispartition AND a.attnum > 0 AND NOT a.attisdropped
           AND a.attname IN ('municipio_id', 'target_municipio_id')
         ORDER BY c.relkind DESC, c.relname
    LOOP
        FOR i IN 1 .. array_length(columnas, 1) LOOP
            IF r.attname = columnas[i][1] THEN nuevo := columnas[i][2]; END IF;
        END LOOP;
        IF r.relkind = 'v' THEN
            EXECUTE format('ALTER VIEW public.%I RENAME COLUMN %I TO %I', r.relname, r.attname, nuevo);
            INSERT INTO aq_renombres_f13 (clase, tabla, viejo, nuevo) VALUES ('columna_vista', r.relname, r.attname, nuevo);
        ELSE
            EXECUTE format('ALTER TABLE public.%I RENAME COLUMN %I TO %I', r.relname, r.attname, nuevo);
            INSERT INTO aq_renombres_f13 (clase, tabla, viejo, nuevo) VALUES ('columna', r.relname, r.attname, nuevo);
        END IF;
    END LOOP;

    -- Restricciones (renombrar la restricción renombra su índice)
    FOR r IN
        SELECT con.conname, c.relname
          FROM pg_constraint con
          JOIN pg_class c ON c.oid = con.conrelid
         WHERE con.connamespace = 'public'::regnamespace AND con.conname ~ 'municipio|audit_'
         ORDER BY c.relname, con.conname
    LOOP
        nuevo := r.conname;
        FOR i IN 1 .. array_length(fragmentos, 1) LOOP
            nuevo := replace(nuevo, fragmentos[i][1], fragmentos[i][2]);
        END LOOP;
        IF EXISTS (SELECT 1 FROM pg_class WHERE relname = nuevo AND relnamespace = 'public'::regnamespace)
           OR EXISTS (SELECT 1 FROM pg_constraint WHERE conname = nuevo AND connamespace = 'public'::regnamespace) THEN
            RAISE NOTICE 'F13: % ya existe; se conserva %', nuevo, r.conname;
        ELSE
            EXECUTE format('ALTER TABLE public.%I RENAME CONSTRAINT %I TO %I', r.relname, r.conname, nuevo);
            INSERT INTO aq_renombres_f13 (clase, tabla, viejo, nuevo) VALUES ('restriccion', r.relname, r.conname, nuevo);
        END IF;
    END LOOP;

    -- Índices y secuencias restantes
    FOR r IN
        SELECT c.relname, c.relkind
          FROM pg_class c
         WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('i', 'I', 'S')
           AND c.relname ~ 'municipio|audit_'
         ORDER BY c.relname
    LOOP
        nuevo := r.relname;
        FOR i IN 1 .. array_length(fragmentos, 1) LOOP
            nuevo := replace(nuevo, fragmentos[i][1], fragmentos[i][2]);
        END LOOP;
        IF EXISTS (SELECT 1 FROM pg_class WHERE relname = nuevo AND relnamespace = 'public'::regnamespace) THEN
            RAISE NOTICE 'F13: % ya existe; se conserva %', nuevo, r.relname;
        ELSIF r.relkind = 'S' THEN
            EXECUTE format('ALTER SEQUENCE public.%I RENAME TO %I', r.relname, nuevo);
            INSERT INTO aq_renombres_f13 (clase, viejo, nuevo) VALUES ('secuencia', r.relname, nuevo);
        ELSE
            EXECUTE format('ALTER INDEX public.%I RENAME TO %I', r.relname, nuevo);
            INSERT INTO aq_renombres_f13 (clase, viejo, nuevo) VALUES ('indice', r.relname, nuevo);
        END IF;
    END LOOP;
END $$;
"""

_DESHACER = """
DO $$
DECLARE r record;
BEGIN
    FOR r IN SELECT * FROM aq_renombres_f13 ORDER BY orden DESC LOOP
        CASE r.clase
            WHEN 'tabla' THEN EXECUTE format('ALTER TABLE public.%I RENAME TO %I', r.nuevo, r.viejo);
            WHEN 'vista' THEN EXECUTE format('ALTER VIEW public.%I RENAME TO %I', r.nuevo, r.viejo);
            WHEN 'columna' THEN EXECUTE format('ALTER TABLE public.%I RENAME COLUMN %I TO %I', r.tabla, r.nuevo, r.viejo);
            WHEN 'columna_vista' THEN EXECUTE format('ALTER VIEW public.%I RENAME COLUMN %I TO %I', r.tabla, r.nuevo, r.viejo);
            WHEN 'restriccion' THEN EXECUTE format('ALTER TABLE public.%I RENAME CONSTRAINT %I TO %I', r.tabla, r.nuevo, r.viejo);
            WHEN 'indice' THEN EXECUTE format('ALTER INDEX public.%I RENAME TO %I', r.nuevo, r.viejo);
            WHEN 'secuencia' THEN EXECUTE format('ALTER SEQUENCE public.%I RENAME TO %I', r.nuevo, r.viejo);
            WHEN 'disparador' THEN EXECUTE format('ALTER TRIGGER %I ON public.%I RENAME TO %I', r.nuevo, r.tabla, r.viejo);
        END CASE;
    END LOOP;
END $$;
"""


def _funciones(tabla_redes: str, col: str, reglas: str) -> str:
    """Funciones SQL cuyo cuerpo nombra tablas o columnas (se recrean tras renombrar)."""
    return f"""
CREATE OR REPLACE FUNCTION public.mvt_red_nodos(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_nodos', 4096, 'geom')
      FROM (
        SELECT n.id, n.{col}, n.tipo, n.elevacion, n.sector,
               ST_AsMVTGeom(ST_Transform(n.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM nodos n
         WHERE n.activo = true
           AND n.geom IS NOT NULL
           AND n.{col} = (query->>'red')::integer
           AND n.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR lower(n.tipo) IN ('tank', 'reservoir'))
      ) t
$function$;

CREATE OR REPLACE FUNCTION public.mvt_red_tuberias(z integer, x integer, y integer, query json)
 RETURNS bytea LANGUAGE sql STABLE PARALLEL SAFE
AS $function$
    SELECT ST_AsMVT(t, 'mvt_tuberias', 4096, 'geom')
      FROM (
        SELECT p.id, p.{col}, p.tipo, p.diametro_mm, p.material,
               p.roturas_historicas AS riesgo_score,
               ST_AsMVTGeom(ST_Transform(p.geom, 3857), ST_TileEnvelope(z, x, y), 4096, 64, true) AS geom
          FROM tuberias p
         WHERE p.activo = true
           AND p.geom IS NOT NULL
           AND p.{col} = (query->>'red')::integer
           AND p.geom && ST_Transform(ST_TileEnvelope(z, x, y, margin => 64.0 / 4096), 4326)
           AND (z >= 13 OR COALESCE(p.diametro_mm, 0) >= CASE WHEN z >= 11 THEN 150 ELSE 300 END)
      ) t
$function$;

CREATE OR REPLACE FUNCTION public.presion_maxima_estatica()
 RETURNS numeric LANGUAGE sql STABLE
AS $function$
    SELECT valor_max FROM {reglas} WHERE codigo = 'P_MAX_EST' AND activo
$function$;

CREATE OR REPLACE FUNCTION public.presion_minima_red(p_red_id integer)
 RETURNS numeric LANGUAGE sql STABLE
AS $function$
    SELECT r.valor_min
      FROM {tabla_redes} m
      JOIN {reglas} r
        ON r.activo AND r.parametro = 'presion' AND r.escenario = 'qmh' AND r.valor_min IS NOT NULL
       AND (r.poblacion_min IS NULL OR m.poblacion >= r.poblacion_min)
       AND (r.poblacion_max IS NULL OR m.poblacion <= r.poblacion_max)
     WHERE m.id = p_red_id AND m.poblacion IS NOT NULL
     ORDER BY r.valor_min DESC
     LIMIT 1
$function$;
"""


def upgrade() -> None:
    op.execute(_REGISTRO)
    for viejo, nuevo in TABLAS:
        op.execute(f"ALTER TABLE {viejo} RENAME TO {nuevo}")
        op.execute(f"INSERT INTO aq_renombres_f13 (clase, viejo, nuevo) VALUES ('tabla', '{viejo}', '{nuevo}')")
    op.execute("ALTER TRIGGER update_municipios_updated_at ON redes RENAME TO update_redes_updated_at")
    op.execute(
        "INSERT INTO aq_renombres_f13 (clase, tabla, viejo, nuevo) "
        "VALUES ('disparador', 'redes', 'update_municipios_updated_at', 'update_redes_updated_at')"
    )
    op.execute(_RENOMBRAR_OBJETOS)
    op.execute("ALTER VIEW vista_resumen_municipio RENAME TO vista_resumen_red")
    op.execute(
        "INSERT INTO aq_renombres_f13 (clase, viejo, nuevo) VALUES ('vista', 'vista_resumen_municipio', 'vista_resumen_red')"
    )
    op.execute(_funciones("redes", "red_id", "auditoria_reglas"))


def downgrade() -> None:
    op.execute(_DESHACER)
    op.execute("DROP TABLE aq_renombres_f13")
    op.execute(_funciones("municipios", "municipio_id", "audit_rules"))
