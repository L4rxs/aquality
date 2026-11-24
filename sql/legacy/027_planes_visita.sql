-- =============================================================================
-- 027: Planes de visita de campo preparados desde la oficina (F12)
-- =============================================================================
-- No hay app offline ni PWA (PLAN_MAESTRO §1.2): la oficina (ingeniero o
-- admin) prepara la visita y la cuadrilla solo ejecuta. El plan lista los
-- puntos a medir con el porqué de cada uno, la presión esperada SIMULADA a la
-- hora prevista de la visita con su banda Monte Carlo (o "Sin simulación para
-- esa hora"), el instrumento y el acceso. Sale en PDF y en un enlace de solo
-- lectura con un token aleatorio limitado al plan, con vencimiento y
-- revocable. Las lecturas se registran en /campo contra el plan.
--
-- Nombres nuevos con "red" (no "municipio", §1.2): `red_id` referencia
-- municipios(id) hasta el renombre de F13. Idempotente.
-- =============================================================================

CREATE TABLE IF NOT EXISTS planes_visita (
    id                     SERIAL PRIMARY KEY,
    red_id                 INTEGER      NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    nombre                 VARCHAR(160) NOT NULL,
    fecha_visita           TIMESTAMPTZ  NOT NULL,
    notas                  TEXT,
    estado                 VARCHAR(20)  NOT NULL DEFAULT 'abierto'
                               CHECK (estado IN ('abierto', 'cerrado')),
    -- Simulación del modelo activo a la hora prevista (tarea simular_plan_visita)
    simulacion_estado      VARCHAR(20)  NOT NULL DEFAULT 'pendiente'
                               CHECK (simulacion_estado IN ('pendiente', 'ejecutando', 'lista', 'error')),
    simulacion_task_id     VARCHAR(60),
    simulacion_hora        SMALLINT,
    simulacion_modelo_sha256 VARCHAR(64),
    simulacion_supuestos   JSONB,
    simulacion_error       TEXT,
    simulacion_en          TIMESTAMPTZ,
    -- Confianza de la red al crear el plan y resumen al cerrarlo
    confianza_inicial      JSONB,
    resumen_cierre         JSONB,
    creado_por             INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    actualizado_en         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    cerrado_por            INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    cerrado_en             TIMESTAMPTZ
);
COMMENT ON TABLE planes_visita IS
'F12: plan de visita de campo preparado en la oficina. La cuadrilla mide; las lecturas se registran en /campo contra el plan.';
COMMENT ON COLUMN planes_visita.simulacion_hora IS
'Hora local (America/Bogota) de fecha_visita simulada con el modelo activo (hora del patrón del .inp).';
CREATE INDEX IF NOT EXISTS idx_planes_visita_red ON planes_visita (red_id, creado_en DESC);
CREATE UNIQUE INDEX IF NOT EXISTS uq_planes_visita_task ON planes_visita (simulacion_task_id)
    WHERE simulacion_task_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS planes_visita_puntos (
    id                  SERIAL PRIMARY KEY,
    plan_id             INTEGER     NOT NULL REFERENCES planes_visita(id) ON DELETE CASCADE,
    red_id              INTEGER     NOT NULL,
    nodo_id             VARCHAR(50) NOT NULL,
    orden               INTEGER     NOT NULL DEFAULT 0,
    origen              VARCHAR(10) NOT NULL CHECK (origen IN ('sugerido', 'manual')),
    -- Por qué se sugirió: lista de {tipo, texto, ...} (confianza, banda,
    -- auditoría, alerta, cierre). Un punto manual puede no tener motivos.
    motivos             JSONB       NOT NULL DEFAULT '[]'::jsonb,
    acceso              TEXT,
    instrumento         VARCHAR(120) NOT NULL DEFAULT 'Manómetro',
    nivel_inicial       SMALLINT,
    -- Presión esperada simulada a la hora de la visita y su banda (p05–p95)
    presion_esperada_mca NUMERIC(10,4),
    banda_min_mca       NUMERIC(10,4),
    banda_max_mca       NUMERIC(10,4),
    creado_en           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (plan_id, nodo_id),
    FOREIGN KEY (red_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_planes_visita_puntos_plan ON planes_visita_puntos (plan_id, orden);

-- Enlace de solo lectura para el celular de la cuadrilla. Se guarda solo el
-- SHA-256 del token (el token se entrega una vez y viaja en el fragmento #
-- de la URL, que el navegador no envía al servidor ni queda en los logs).
CREATE TABLE IF NOT EXISTS planes_visita_enlaces (
    id             SERIAL PRIMARY KEY,
    plan_id        INTEGER     NOT NULL REFERENCES planes_visita(id) ON DELETE CASCADE,
    token_sha256   CHAR(64)    NOT NULL UNIQUE,
    creado_por     INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    vence_en       TIMESTAMPTZ NOT NULL,
    revocado_por   INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    revocado_en    TIMESTAMPTZ,
    ultimo_uso_en  TIMESTAMPTZ,
    usos           INTEGER     NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_planes_visita_enlaces_plan ON planes_visita_enlaces (plan_id);

-- Lecturas registradas contra un plan (por la cuadrilla o transcritas)
ALTER TABLE mediciones_campo
    ADD COLUMN IF NOT EXISTS plan_visita_id INTEGER REFERENCES planes_visita(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_med_campo_plan ON mediciones_campo (plan_visita_id, nodo_id)
    WHERE plan_visita_id IS NOT NULL;
