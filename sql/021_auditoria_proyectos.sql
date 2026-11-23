-- =============================================================================
-- 021: Auditoría e interventoría de proyectos nuevos y ampliaciones (Semana 3)
-- =============================================================================
-- Tablas SEPARADAS de la red operativa (municipios, nodos, tuberias): un
-- proyecto auditado nunca escribe en ellas ni en epanet/modelos/. Una
-- ampliación referencia su red destino con target_municipio_id y se acopla a
-- una COPIA en memoria del modelo existente solo durante la simulación.
-- Idempotente.
-- =============================================================================

CREATE TABLE IF NOT EXISTS audit_projects (
    id                   SERIAL PRIMARY KEY,
    nombre               VARCHAR(200) NOT NULL,
    tipo                 VARCHAR(20)  NOT NULL CHECK (tipo IN ('diseno_nuevo', 'ampliacion')),
    target_municipio_id  INTEGER REFERENCES municipios(id) ON DELETE SET NULL,
    poblacion_diseno     INTEGER CHECK (poblacion_diseno IS NULL OR poblacion_diseno > 0),
    contratista          VARCHAR(200),
    interventor          VARCHAR(200),
    archivo_nombre       VARCHAR(255) NOT NULL,
    archivo_sha256       VARCHAR(64)  NOT NULL,
    archivo_ruta         TEXT         NOT NULL,
    crs_origen           VARCHAR(20)  NOT NULL,
    crs_detectado        BOOLEAN      NOT NULL,
    unidades_inp         VARCHAR(10),
    formula_perdidas     VARCHAR(10),
    n_nodos              INTEGER,
    n_tuberias           INTEGER,
    diagnostico          JSONB        NOT NULL,
    geojson_red          JSONB        NOT NULL,
    empalmes             JSONB        NOT NULL DEFAULT '[]'::jsonb,
    radio_empalme_m      NUMERIC(8,2),
    estado               VARCHAR(20)  NOT NULL DEFAULT 'cargado'
                             CHECK (estado IN ('cargado', 'auditando', 'auditado', 'error')),
    creado_por           INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CHECK (tipo = 'diseno_nuevo' OR target_municipio_id IS NOT NULL)
);
COMMENT ON TABLE audit_projects IS
'Proyectos de red nueva o ampliación sometidos a auditoría normativa. Aislados de la red operativa.';
COMMENT ON COLUMN audit_projects.geojson_red IS
'Nodos y tuberías del proyecto en EPSG:4326 (reproyectados desde crs_origen), con los vértices reales de cada tramo.';

-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_rules (
    id                   SERIAL PRIMARY KEY,
    codigo               VARCHAR(40)  NOT NULL UNIQUE,
    nombre               VARCHAR(200) NOT NULL,
    norma_referencia     VARCHAR(200) NOT NULL,
    articulo             VARCHAR(60),
    parametro            VARCHAR(60)  NOT NULL,
    escenario            VARCHAR(20)  NOT NULL
                             CHECK (escenario IN ('estatico', 'qmh', 'eps72', 'incendio', 'empalme', 'diseno')),
    valor_min            NUMERIC(12,4),
    valor_max            NUMERIC(12,4),
    unidad               VARCHAR(20)  NOT NULL,
    poblacion_min        INTEGER,
    poblacion_max        INTEGER,
    estado_confirmacion  VARCHAR(30)  NOT NULL
                             CHECK (estado_confirmacion IN ('confirmado', 'pendiente_revision_ingeniero')),
    nota                 TEXT,
    activo               BOOLEAN      NOT NULL DEFAULT TRUE,
    version              INTEGER      NOT NULL DEFAULT 1,
    actualizado_por      INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    actualizado_en       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
COMMENT ON TABLE audit_rules IS
'Criterios normativos editables. Una regla sin valor no se evalúa; una regla pendiente_revision_ingeniero no puede producir un rechazo.';

-- Precarga. Solo los valores verificados en la fuente van como confirmados;
-- el resto queda SIN VALOR para que el ingeniero civil lo defina.
INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                         valor_min, valor_max, unidad, poblacion_min, poblacion_max,
                         estado_confirmacion, nota)
VALUES
  ('P_MIN_DIN_HASTA_12500', 'Presión dinámica mínima (población ≤ 12.500 hab.)',
   'Res. 0330 de 2017 (MVCT)', 'Art. 61', 'presion', 'qmh', 10, NULL, 'mca', NULL, 12500,
   'confirmado', 'Verificada en concepto SSPD 0000069 de 2020.'),
  ('P_MIN_DIN_MAS_12500', 'Presión dinámica mínima (población > 12.500 hab.)',
   'Res. 0330 de 2017 (MVCT)', 'Art. 61', 'presion', 'qmh', 15, NULL, 'mca', 12501, NULL,
   'confirmado', 'Verificada en concepto SSPD 0000069 de 2020.'),
  ('P_MAX_EST', 'Presión estática máxima',
   'Res. 0330 de 2017 (MVCT)', 'Art. 62', 'presion', 'estatico', NULL, 50, 'mca', NULL, NULL,
   'confirmado', 'Sistemas nuevos u optimizaciones; el parágrafo admite excepciones en áreas limitadas.'),
  ('V_MIN', 'Velocidad mínima en tuberías (QMH)',
   'Res. 0330 de 2017 / Res. 0799 de 2021', NULL, 'velocidad', 'qmh', NULL, NULL, 'm/s', NULL, NULL,
   'pendiente_revision_ingeniero', 'Definir valor y artículo vigente con el ingeniero civil responsable.'),
  ('V_MAX', 'Velocidad máxima en tuberías (QMH)',
   'Res. 0330 de 2017 / Res. 0799 de 2021', NULL, 'velocidad', 'qmh', NULL, NULL, 'm/s', NULL, NULL,
   'pendiente_revision_ingeniero', 'Definir valor y artículo vigente con el ingeniero civil responsable.'),
  ('D_MIN', 'Diámetro interno mínimo en red de distribución',
   'Res. 0330 de 2017 (MVCT)', 'Art. 63', 'diametro', 'diseno', NULL, NULL, 'mm', NULL, NULL,
   'pendiente_revision_ingeniero', 'Valor según nivel de complejidad y zona; confirmar contra el texto consolidado.'),
  ('INCENDIO_CAUDAL', 'Caudal de incendio aplicado al nodo más desfavorable',
   'Res. 0330 de 2017 / NSR-10', NULL, 'caudal_incendio', 'incendio', NULL, NULL, 'L/s', NULL, NULL,
   'pendiente_revision_ingeniero', 'Parámetro del escenario de incendio; sin valor el escenario no se ejecuta.'),
  ('INCENDIO_P_RESIDUAL', 'Presión residual mínima en condición de incendio',
   'Res. 0330 de 2017 / NSR-10', NULL, 'presion', 'incendio', NULL, NULL, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero', 'Definir con el ingeniero civil responsable.'),
  ('EDAD_AGUA_MAX', 'Edad máxima del agua (EPS 72 h)',
   'Criterio de calidad del prestador', NULL, 'edad_agua', 'eps72', NULL, NULL, 'h', NULL, NULL,
   'pendiente_revision_ingeniero', 'Definir con el prestador y el ingeniero civil.'),
  ('CONTINUIDAD_TANQUES', 'Continuidad: ningún tanque se vacía en 72 h',
   'Criterio de interventoría', NULL, 'nivel_tanque', 'eps72', NULL, NULL, 'm', NULL, NULL,
   'confirmado', 'Se evalúa contra el nivel mínimo declarado de cada tanque en el modelo.'),
  ('EMPALME_DELTA_MAX', 'Caída de presión máxima admisible en usuarios existentes',
   'Criterio de interventoría', NULL, 'delta_presion', 'empalme', NULL, NULL, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero', 'Definir el umbral con el prestador. Además, ningún usuario existente debe quedar bajo la presión mínima del Art. 61.')
ON CONFLICT (codigo) DO NOTHING;

-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_runs (
    id               SERIAL PRIMARY KEY,
    project_id       INTEGER NOT NULL REFERENCES audit_projects(id) ON DELETE CASCADE,
    estado           VARCHAR(20) NOT NULL DEFAULT 'pendiente'
                         CHECK (estado IN ('pendiente', 'ejecutando', 'completado', 'error')),
    task_id          VARCHAR(60),
    modo_hidraulico  VARCHAR(80),
    reglas_snapshot  JSONB,
    escenarios       JSONB,
    resumen          JSONB,
    veredicto        VARCHAR(30) CHECK (veredicto IS NULL OR veredicto IN
                         ('APROBADO', 'APROBADO_CON_OBSERVACIONES', 'RECHAZADO')),
    huella_sha256    VARCHAR(64),
    pdf_ruta         TEXT,
    pdf_sha256       VARCHAR(64),
    error            TEXT,
    iniciado_por     INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    iniciado_en      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completado_en    TIMESTAMPTZ
);
COMMENT ON COLUMN audit_runs.huella_sha256 IS
'SHA-256 del contenido canónico del dictamen (reglas, escenarios, hallazgos, veredicto). Se imprime en el PDF y su QR.';
COMMENT ON COLUMN audit_runs.pdf_sha256 IS 'SHA-256 del archivo PDF generado (no puede ir dentro del propio PDF).';
CREATE INDEX IF NOT EXISTS idx_audit_runs_project ON audit_runs (project_id, iniciado_en DESC);
CREATE INDEX IF NOT EXISTS idx_audit_runs_huella ON audit_runs (huella_sha256);

-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_findings (
    id             BIGSERIAL PRIMARY KEY,
    run_id         INTEGER NOT NULL REFERENCES audit_runs(id) ON DELETE CASCADE,
    project_id     INTEGER NOT NULL REFERENCES audit_projects(id) ON DELETE CASCADE,
    escenario      VARCHAR(20) NOT NULL,
    regla_codigo   VARCHAR(40),
    articulo       VARCHAR(60),
    severidad      VARCHAR(20) NOT NULL CHECK (severidad IN ('incumple', 'advertencia', 'informativo')),
    elemento_tipo  VARCHAR(20) NOT NULL,
    elemento_id    VARCHAR(80) NOT NULL,
    valor          NUMERIC(14,4),
    limite         NUMERIC(14,4),
    unidad         VARCHAR(20),
    hora           NUMERIC(8,2),
    mensaje        TEXT NOT NULL,
    lon            DOUBLE PRECISION,
    lat            DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_audit_findings_run ON audit_findings (run_id, severidad);
