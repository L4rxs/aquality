# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E5 (F22, P-42 a P-44): registro normativo versionado.

Número provisional del spike (9001). En la guía: ``{{MIG:E5:1}}_registro_normativo``.

- ``normas``: identidad de cada norma (tipo, número, año, emisor, ámbito).
- ``normas_versiones``: metadatos versionados (expedición, publicación oficial,
  vigencia desde/hasta, derogatoria, fuente oficial con URL, fecha de consulta y
  SHA-256, estado de verificación). Solo se agregan filas: la versión vigente es
  la de número mayor.
- ``normas_articulos``: artículos versionados (estado frente a la norma que los
  modifica o adiciona, extracto literal con su referencia y SHA-256).
- ``reglas_articulos``: vínculo de una regla de ``auditoria_reglas`` con la
  versión de un artículo. Un vínculo a una versión que ya no es la vigente, o a
  una norma derogada, deja la regla en ``reglas_por_revisar``: decide una
  persona (P-44); nada aquí cambia una regla.

Las cuatro tablas son inmutables (disparador) y globales de la instalación,
como ``auditoria_reglas``. La RLS deja leer a todos y escribir solo con un
usuario humano en el contexto y sin sesión no humana (``aq_sin_sesion_humana()``:
``app.cuenta_servicio_id`` de una cuenta de servicio o ``app.agente_ejecucion`` del
asistente). El mismo guardián se aplica a ``auditoria_reglas``: ni una cuenta de
servicio ni el asistente la cambian.

Carga inicial: Res. 0330 de 2017 (artículos del texto literal del repositorio),
Res. 0799 de 2021 y Res. 0548 de 2022 (normas que la modifican), Res. CRA 1032 y
1038 de 2026 y Ley 1581 de 2012, solo con metadatos que tienen fuente; lo demás
queda NULL y ``no_verificado`` o ``pendiente_cotejo``.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "9001_registro_normativo"
down_revision = "0025_vistas_bi"  # en la guía: la última migración anterior a E5
branch_labels = None
depends_on = None

CARGA_ARTICULOS = Path(__file__).resolve().parents[1] / "sql" / "9001_carga_res0330.sql"

SQL = r"""
CREATE TABLE normas (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(60) NOT NULL UNIQUE CHECK (codigo ~ '^[A-Z0-9][A-Z0-9-]*$'),
    tipo VARCHAR(20) NOT NULL CHECK (tipo IN ('ley', 'decreto', 'resolucion', 'circular', 'concepto')),
    numero VARCHAR(30) NOT NULL,
    anio SMALLINT NOT NULL CHECK (anio BETWEEN 1886 AND 2100),
    emisor VARCHAR(200),
    titulo TEXT,
    ambito TEXT[] NOT NULL CHECK (cardinality(ambito) > 0 AND ambito <@ ARRAY['agua_potable', 'tarifas',
        'perdidas', 'calidad_agua', 'datos_personales', 'firma_electronica', 'ciberseguridad', 'general']::text[]),
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    creada_por INTEGER REFERENCES usuarios(id)
);
COMMENT ON TABLE normas IS 'E5 (F22): identidad de cada norma del registro normativo (inmutable)';

CREATE TABLE normas_versiones (
    id SERIAL PRIMARY KEY,
    norma_id INTEGER NOT NULL REFERENCES normas(id),
    version INTEGER NOT NULL CHECK (version >= 1),
    fecha_expedicion DATE,
    publicacion_oficial TEXT,
    vigente_desde DATE,
    vigente_hasta DATE,
    estado_vigencia VARCHAR(30) NOT NULL CHECK (estado_vigencia IN
        ('vigente', 'vigente_modificada', 'derogada', 'suspendida', 'por_verificar')),
    derogada_por INTEGER REFERENCES normas(id),
    fuente_url TEXT CHECK (fuente_url IS NULL OR fuente_url ~ '^https://'),
    fuente_descripcion TEXT,
    fuente_consultada_en DATE,
    fuente_sha256 VARCHAR(64) CHECK (fuente_sha256 IS NULL OR fuente_sha256 ~ '^[0-9a-f]{64}$'),
    estado_verificacion VARCHAR(20) NOT NULL CHECK (estado_verificacion IN
        ('verificado', 'pendiente_cotejo', 'no_verificado')),
    verificado_por INTEGER REFERENCES usuarios(id),
    nota TEXT,
    borrador_id INTEGER,
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    creada_por INTEGER REFERENCES usuarios(id),
    UNIQUE (norma_id, version),
    CONSTRAINT ck_nv_fuente CHECK (estado_verificacion = 'no_verificado' OR fuente_url IS NOT NULL),
    CONSTRAINT ck_nv_verificado CHECK (estado_verificacion <> 'verificado'
        OR (verificado_por IS NOT NULL AND fuente_consultada_en IS NOT NULL)),
    CONSTRAINT ck_nv_rango CHECK (vigente_hasta IS NULL OR vigente_desde IS NULL OR vigente_hasta >= vigente_desde),
    CONSTRAINT ck_nv_derogada CHECK (estado_vigencia <> 'derogada' OR (vigente_hasta IS NOT NULL AND derogada_por IS NOT NULL))
);
COMMENT ON TABLE normas_versiones IS
    'E5 (F22): metadatos versionados de una norma: vigencia, derogatoria y fuente oficial (solo se agregan filas)';

CREATE TABLE normas_articulos (
    id SERIAL PRIMARY KEY,
    norma_id INTEGER NOT NULL REFERENCES normas(id),
    articulo VARCHAR(60) NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    titulo TEXT,
    estado VARCHAR(20) NOT NULL CHECK (estado IN ('original', 'modificado', 'adicionado', 'derogado', 'por_verificar')),
    modificado_por_norma INTEGER REFERENCES normas(id),
    modificado_por_articulo VARCHAR(60),
    vigente_desde DATE,
    vigente_hasta DATE,
    texto_extracto TEXT,
    texto_ref TEXT,
    texto_ref_sha256 VARCHAR(64) CHECK (texto_ref_sha256 IS NULL OR texto_ref_sha256 ~ '^[0-9a-f]{64}$'),
    pagina_fuente VARCHAR(80),
    nota TEXT,
    creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    creada_por INTEGER REFERENCES usuarios(id),
    UNIQUE (norma_id, articulo, version),
    CONSTRAINT ck_na_modificado CHECK (estado NOT IN ('modificado', 'adicionado') OR modificado_por_norma IS NOT NULL),
    CONSTRAINT ck_na_texto CHECK (texto_extracto IS NULL OR (texto_ref IS NOT NULL AND texto_ref_sha256 IS NOT NULL))
);
COMMENT ON TABLE normas_articulos IS 'E5 (F22): artículos versionados con extracto literal y su referencia (inmutable)';

CREATE TABLE reglas_articulos (
    id SERIAL PRIMARY KEY,
    regla_codigo VARCHAR(40) NOT NULL REFERENCES auditoria_reglas(codigo),
    articulo_id INTEGER NOT NULL REFERENCES normas_articulos(id),
    regla_version INTEGER NOT NULL,
    origen VARCHAR(20) NOT NULL CHECK (origen IN ('migracion', 'persona')),
    vinculado_por INTEGER REFERENCES usuarios(id),
    vinculado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    nota TEXT,
    CONSTRAINT ck_ra_persona CHECK (origen = 'migracion' OR vinculado_por IS NOT NULL)
);
CREATE INDEX ix_reglas_articulos_regla ON reglas_articulos (regla_codigo, vinculado_en DESC);
COMMENT ON TABLE reglas_articulos IS
    'E5 (P-44): vínculo regla → versión de artículo. Un cambio de la norma deja la regla por revisar; no la cambia';

-- Inmutabilidad: solo se agregan filas
CREATE FUNCTION registro_normativo_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'registro_normativo_inmutable: % no se modifica ni se borra; agregue una versión nueva',
        TG_TABLE_NAME USING ERRCODE = 'check_violation';
END;
$$;

-- Sesión no humana: una cuenta de servicio (E0) o una ejecución del asistente (ORQ) en la transacción
CREATE FUNCTION aq_sin_sesion_humana() RETURNS boolean LANGUAGE sql STABLE AS $f$
    SELECT COALESCE(current_setting('app.cuenta_servicio_id', true), '') <> ''
        OR COALESCE(current_setting('app.agente_ejecucion', true), '') <> ''
$f$;
COMMENT ON FUNCTION aq_sin_sesion_humana() IS
    'E5: TRUE si la transacción la abre una cuenta de servicio (app.cuenta_servicio_id) o el asistente (app.agente_ejecucion)';

-- Solo personas: con el rol de la RLS, hace falta un usuario en el contexto y ninguna sesión no humana
CREATE FUNCTION aq_solo_personas() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'aquality_rls' AND (aq_usuario_actual() IS NULL
            OR aq_sin_sesion_humana()) THEN
        RAISE EXCEPTION 'solo_personas: % solo lo cambia una persona con sesión (no una cuenta de servicio ni el asistente)',
            TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;
COMMENT ON FUNCTION aq_solo_personas() IS
    'E5 (P-44): con el rol aquality_rls exige app.usuario_id y rechaza cuentas de servicio y al asistente';
"""

TABLAS = ("normas", "normas_versiones", "normas_articulos", "reglas_articulos")

VISTAS = r"""
CREATE VIEW normas_vigentes WITH (security_invoker = true) AS
SELECT DISTINCT ON (v.norma_id)
       n.id AS norma_id, n.codigo, n.tipo, n.numero, n.anio, n.emisor, n.titulo, n.ambito,
       v.id AS version_id, v.version, v.fecha_expedicion, v.publicacion_oficial, v.vigente_desde, v.vigente_hasta,
       v.estado_vigencia, v.derogada_por, v.fuente_url, v.fuente_descripcion, v.fuente_consultada_en,
       v.fuente_sha256, v.estado_verificacion, v.nota
  FROM normas_versiones v JOIN normas n ON n.id = v.norma_id
 ORDER BY v.norma_id, v.version DESC;

CREATE VIEW normas_articulos_vigentes WITH (security_invoker = true) AS
SELECT DISTINCT ON (a.norma_id, a.articulo) a.*
  FROM normas_articulos a
 ORDER BY a.norma_id, a.articulo, a.version DESC;

-- P-44: reglas cuyo artículo cambió, cuya norma ya no está vigente o que cambiaron desde el vínculo
CREATE VIEW reglas_por_revisar WITH (security_invoker = true) AS
WITH ultimo AS (
    SELECT DISTINCT ON (regla_codigo) * FROM reglas_articulos ORDER BY regla_codigo, vinculado_en DESC, id DESC
)
SELECT u.regla_codigo, r.version AS regla_version_actual, u.regla_version AS regla_version_vinculo,
       a.norma_id, a.articulo, a.version AS articulo_version_vinculo, av.version AS articulo_version_vigente,
       nv.estado_vigencia,
       CASE WHEN nv.estado_vigencia IN ('derogada', 'suspendida') THEN 'norma_no_vigente'
            WHEN av.id <> a.id THEN 'articulo_cambio'
            WHEN r.version <> u.regla_version THEN 'regla_cambio'
       END AS motivo
  FROM ultimo u
  JOIN auditoria_reglas r ON r.codigo = u.regla_codigo
  JOIN normas_articulos a ON a.id = u.articulo_id
  JOIN normas_articulos_vigentes av ON av.norma_id = a.norma_id AND av.articulo = a.articulo
  JOIN normas_vigentes nv ON nv.norma_id = a.norma_id
 WHERE nv.estado_vigencia IN ('derogada', 'suspendida') OR av.id <> a.id OR r.version <> u.regla_version;
"""

# Metadatos con fuente (ver la guía G-E5-05 para el origen de cada dato)
CARGA_NORMAS = r"""
INSERT INTO normas (codigo, tipo, numero, anio, emisor, titulo, ambito) VALUES
 ('MVCT-RES-0330-2017', 'resolucion', '0330', 2017, 'MVCT', NULL,
  ARRAY['agua_potable']),
 ('MVCT-RES-0799-2021', 'resolucion', '0799', 2021, NULL, 'por la cual se modifica la Resolución 0330 de 2017',
  ARRAY['agua_potable']),
 ('RES-0548-2022', 'resolucion', '0548', 2022, NULL,
  'por la cual se adiciona un artículo transitorio a la Resolución 799 de 2021', ARRAY['agua_potable']),
 ('CRA-RES-1032-2026', 'resolucion', '1032', 2026, 'CRA',
  NULL, ARRAY['tarifas', 'perdidas']),
 ('CRA-RES-1038-2026', 'resolucion', '1038', 2026, 'CRA',
  NULL, ARRAY['tarifas', 'perdidas']),
 ('LEY-1581-2012', 'ley', '1581', 2012, NULL, NULL, ARRAY['datos_personales']);

INSERT INTO normas_versiones (norma_id, version, fecha_expedicion, publicacion_oficial, vigente_desde, vigente_hasta,
    estado_vigencia, fuente_url, fuente_descripcion, fuente_consultada_en, fuente_sha256, estado_verificacion, nota)
SELECT n.id, 1, x.fecha::date, x.publicacion, x.desde::date, NULL, x.estado, x.url, x.descr, x.consulta::date,
       x.sha, x.verif, x.nota
  FROM (VALUES
   ('MVCT-RES-0330-2017', NULL, NULL, NULL, 'vigente_modificada',
    'https://normas.cra.gov.co/gestor/docs/pdf/resolucion_minviviendact_0330_2017.pdf',
    'Compilación de la CRA con notas de vigencia (incluye Res. 0799/2021, corrección Res. 0908/2021 y transitorio Res. 0548/2022)',
    '2026-12-04', '6a24cbf7ffc1a8f8214528e73693abdf79978a71e26ca057b59a15625bec5dda', 'pendiente_cotejo',
    'Metadatos de docs/normativa/RES_0330_2017_texto_literal.md. Fecha de expedición no está en el repositorio.'),
   ('MVCT-RES-0799-2021', NULL, 'Diario Oficial No. 51.895 de 21 de diciembre de 2021', NULL, 'vigente',
    'https://normas.cra.gov.co/gestor/docs/pdf/resolucion_minviviendact_0799_2021.pdf',
    'Texto de la Res. 0799 de 2021 (CRA), usado como contraste', NULL,
    '04d1703075c3272ede2153f3c4db432241d4229ad4a23f57a8dae1054ad45379', 'pendiente_cotejo',
    'Publicación según las notas de vigencia citadas en docs/normativa. Régimen de transición: art. 78 (Res. 0548/2022).'),
   ('RES-0548-2022', NULL, 'Diario Oficial No. 52.107 de 26 de julio de 2022', NULL, 'por_verificar',
    NULL, NULL, NULL, NULL, 'no_verificado',
    'Solo citada en las notas de vigencia de la compilación de la CRA; el texto no está en el repositorio.'),
   ('CRA-RES-1032-2026', '2026-03-24', NULL, '2026-07-01', 'por_verificar',
    'https://normas.cra.gov.co/Gestor/docs/resolucion_cra_1032_2026.htm', 'Gestor normativo de la CRA (R-FUE-C05)',
    '2026-12-12', NULL, 'pendiente_cotejo',
    'Fechas tomadas de AQUALITY_ROADMAP R-MER-04.01 ("se aplica desde el 1-jul-2026"); texto oficial no cotejado.'),
   ('CRA-RES-1038-2026', '2026-06-30', NULL, '2027-01-01', 'por_verificar',
    'https://normas.cra.gov.co/Gestor/docs/resolucion_cra_1038_2026.htm', 'Gestor normativo de la CRA (R-FUE-C09)',
    '2026-12-12', NULL, 'pendiente_cotejo',
    'Fechas tomadas de AQUALITY_ROADMAP R-MER-04.02 ("desde el 1-ene-2027"); texto oficial no cotejado.'),
   ('LEY-1581-2012', NULL, NULL, NULL, 'por_verificar', NULL, NULL, NULL, NULL, 'no_verificado',
    'Citada en AQUALITY_ROADMAP R-MER-04.07 sin URL de la ley; falta fuente oficial leída.')
  ) AS x(codigo, fecha, publicacion, desde, estado, url, descr, consulta, sha, verif, nota)
  JOIN normas n ON n.codigo = x.codigo;
"""

CARGA_VINCULOS = r"""
-- Artículo citado por el roadmap sin texto (R-MER-04.07)
INSERT INTO normas_articulos (norma_id, articulo, version, estado, nota)
SELECT id, 'Art. 26', 1, 'por_verificar', 'Transferencia internacional, citado en AQUALITY_ROADMAP R-MER-04.07; texto no leído.'
  FROM normas WHERE codigo = 'LEY-1581-2012';

-- Reglas normativas de la Res. 0330 → artículo de su campo `articulo` (p. ej. 'Art. 62 (mod. …)' → 'Art. 62')
INSERT INTO reglas_articulos (regla_codigo, articulo_id, regla_version, origen, nota)
SELECT r.codigo, a.id, r.version, 'migracion', 'Vínculo inicial por el campo articulo de la regla'
  FROM auditoria_reglas r
  JOIN normas_articulos a
    ON a.norma_id = (SELECT id FROM normas WHERE codigo = 'MVCT-RES-0330-2017')
   AND a.articulo = 'Art. ' || substring(r.articulo FROM '^Art\. ([0-9]+A?)')
 WHERE r.tipo_fuente = 'normativa' AND r.norma_referencia LIKE '%0330%'
 ORDER BY r.codigo;
"""


def upgrade() -> None:
    op.execute(SQL)
    op.execute(CARGA_NORMAS)
    conn = op.get_bind()
    driver = conn.connection.driver_connection
    assert driver is not None, "conexión del driver no disponible"
    with driver.cursor() as cur:  # el texto literal trae ':' y '%': sin parámetros
        cur.execute(CARGA_ARTICULOS.read_text(encoding="utf-8"))
    op.execute(CARGA_VINCULOS)
    op.execute(VISTAS)
    for t in TABLAS:
        op.execute(
            f"CREATE TRIGGER tr_{t}_inmutable BEFORE UPDATE OR DELETE ON {t} "
            "FOR EACH ROW EXECUTE FUNCTION registro_normativo_inmutable()"
        )
        op.execute(
            f"CREATE TRIGGER tr_{t}_sin_truncate BEFORE TRUNCATE ON {t} "
            "FOR EACH STATEMENT EXECUTE FUNCTION registro_normativo_inmutable()"
        )
        op.execute(f"CREATE TRIGGER tr_{t}_solo_personas BEFORE INSERT ON {t} FOR EACH ROW EXECUTE FUNCTION aq_solo_personas()")
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY aq_lectura ON {t} FOR SELECT TO aquality_rls USING (true)")
        op.execute(
            f"CREATE POLICY aq_escritura ON {t} FOR INSERT TO aquality_rls WITH CHECK ((SELECT aq_usuario_actual()) IS NOT NULL)"
        )
    # E0 (G-E0-21): aq_otorgar_rls() corre en cada arranque; las excepciones viven en aq_permisos_rls
    op.execute(
        "INSERT INTO aq_permisos_rls (tabla, permisos, motivo) SELECT t, '{SELECT,INSERT}', "
        "'E5 (F22, P-44): registro normativo inmutable; solo se agregan versiones' "
        "FROM unnest(ARRAY['normas', 'normas_versiones', 'normas_articulos', 'reglas_articulos']) t"
    )
    op.execute("SELECT aq_otorgar_rls()")
    op.execute(
        "CREATE TRIGGER tr_auditoria_reglas_solo_personas BEFORE INSERT OR UPDATE OR DELETE ON auditoria_reglas "
        "FOR EACH ROW EXECUTE FUNCTION aq_solo_personas()"
    )


def downgrade() -> None:
    """Deshace 9001 (la prueba de migración de F13 baja hasta 0014). En producción: restaurar un respaldo."""
    op.execute("""
        DELETE FROM aq_permisos_rls WHERE tabla IN ('normas', 'normas_versiones', 'normas_articulos', 'reglas_articulos');
        DROP TRIGGER tr_auditoria_reglas_solo_personas ON auditoria_reglas;
        DROP VIEW reglas_por_revisar;
        DROP VIEW normas_articulos_vigentes;
        DROP VIEW normas_vigentes;
        DROP TABLE reglas_articulos;
        DROP TABLE normas_articulos;
        DROP TABLE normas_versiones;
        DROP TABLE normas;
        DROP FUNCTION aq_solo_personas();
        DROP FUNCTION aq_sin_sesion_humana();
        DROP FUNCTION registro_normativo_inmutable();
    """)
