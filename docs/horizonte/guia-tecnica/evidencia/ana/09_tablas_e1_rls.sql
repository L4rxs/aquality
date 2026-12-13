-- Spike ANA: tablas nuevas de E1 con la política RLS del repositorio (patrón TABLAS_POR_RED de
-- alembic/versions/0016_organizaciones_rls.py). Se aplica sobre un esquema MÍNIMO de apoyo
-- (organizaciones, redes, usuarios_redes y las funciones aq_* copiadas de 0016), no sobre la
-- cadena Alembic completa. Datos: sintéticos.
\set ON_ERROR_STOP on
SELECT version();

-- ── Apoyo mínimo copiado de 0016 (solo lo que usa la política) ──
CREATE ROLE aquality_rls NOLOGIN;
CREATE TABLE organizaciones (id SERIAL PRIMARY KEY, codigo VARCHAR(63) NOT NULL UNIQUE);
CREATE TABLE redes (id SERIAL PRIMARY KEY, organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id), codigo VARCHAR(50));
CREATE TABLE usuarios (id SERIAL PRIMARY KEY);
CREATE TABLE usuarios_redes (usuario_id INTEGER NOT NULL, red_id INTEGER NOT NULL, PRIMARY KEY (usuario_id, red_id));
CREATE TABLE sectores_hidraulicos (id SERIAL PRIMARY KEY, red_id INTEGER REFERENCES redes(id), nombre VARCHAR(100) NOT NULL);
CREATE TABLE calibraciones (id SERIAL PRIMARY KEY, red_id INTEGER REFERENCES redes(id));
CREATE TABLE predicciones_demanda (id BIGSERIAL PRIMARY KEY, nodo_id VARCHAR(50) NOT NULL, "timestamp" TIMESTAMPTZ NOT NULL DEFAULT now(),
    demanda_predicha NUMERIC(10,4) NOT NULL, horizonte_horas INTEGER NOT NULL DEFAULT 1, modelo VARCHAR(100) NOT NULL DEFAULT 'nhits',
    red_id INTEGER, creado_en TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE detecciones_anomalias (id BIGSERIAL PRIMARY KEY, nodo_id VARCHAR(50) NOT NULL, "timestamp" TIMESTAMPTZ NOT NULL DEFAULT now(),
    anomaly_score NUMERIC(10,6) NOT NULL, is_anomaly BOOLEAN NOT NULL DEFAULT false, umbral NUMERIC(10,6) NOT NULL DEFAULT 3.0,
    metrica VARCHAR(50) NOT NULL DEFAULT 'presion', red_id INTEGER, creado_en TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE FUNCTION aq_org_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.organizacion_id', true), '')::integer $$;
CREATE FUNCTION aq_usuario_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.usuario_id', true), '')::integer $$;
CREATE FUNCTION aq_redes_visibles() RETURNS integer[] LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
    SELECT COALESCE(array_agg(r.id ORDER BY r.id), '{}') FROM redes r
     WHERE r.organizacion_id = aq_org_actual()
       AND (NOT EXISTS (SELECT 1 FROM usuarios_redes ur WHERE ur.usuario_id = aq_usuario_actual())
            OR r.id IN (SELECT ur.red_id FROM usuarios_redes ur WHERE ur.usuario_id = aq_usuario_actual())) $$;

-- ── {{MIG:E1:1}}: corridas de pronóstico y enlace con predicciones_demanda ──
CREATE TABLE pronostico_corridas (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    sector_id INTEGER REFERENCES sectores_hidraulicos(id) ON DELETE SET NULL,
    serie_id VARCHAR(100) NOT NULL,
    tipo_serie VARCHAR(20) NOT NULL CHECK (tipo_serie IN ('sensor_caudal', 'sector')),
    fuente_datos VARCHAR(30) NOT NULL DEFAULT 'telemetria' CHECK (fuente_datos IN ('telemetria')),
    modelo VARCHAR(50) NOT NULL,
    modelo_base VARCHAR(50) NOT NULL,
    horizonte_horas INTEGER NOT NULL CHECK (horizonte_horas > 0),
    ventanas_validacion INTEGER NOT NULL CHECK (ventanas_validacion > 0),
    metricas JSONB NOT NULL,
    supera_base BOOLEAN NOT NULL,
    n_observaciones INTEGER NOT NULL,
    datos_desde TIMESTAMPTZ NOT NULL,
    datos_hasta TIMESTAMPTZ NOT NULL,
    versiones JSONB NOT NULL,
    task_id VARCHAR(60),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_pronostico_corridas_red_serie ON pronostico_corridas (red_id, serie_id, creado_en DESC);
COMMENT ON TABLE pronostico_corridas IS 'E1 (F14): una corrida de pronóstico por serie, con su error medido en el periodo reservado frente a la línea base';
ALTER TABLE predicciones_demanda ADD COLUMN corrida_id BIGINT REFERENCES pronostico_corridas(id) ON DELETE CASCADE;
CREATE INDEX idx_pred_demanda_corrida ON predicciones_demanda (corrida_id);

-- ── {{MIG:E1:2}}: detección por residuo/CUSUM y caudal mínimo nocturno ──
ALTER TABLE detecciones_anomalias
    ADD COLUMN metodo VARCHAR(30),
    ADD COLUMN parametros JSONB,
    ADD COLUMN evidencia JSONB,
    ADD CONSTRAINT ck_detecciones_metodo CHECK (metodo IS NULL OR metodo IN ('cusum_residuo', 'cusum_mnf', 'matrix_profile'));
CREATE TABLE caudal_minimo_nocturno (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    serie_id VARCHAR(100) NOT NULL,
    noche DATE NOT NULL,
    mnf_ls NUMERIC(12,4) NOT NULL,
    hora_minimo TIMESTAMPTZ NOT NULL,
    horas_con_dato SMALLINT NOT NULL,
    ventana VARCHAR(20) NOT NULL,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (red_id, serie_id, noche)
);

-- ── {{MIG:E1:3}}: calibración de rugosidad por grupos ──
ALTER TABLE calibraciones
    ADD COLUMN tipo VARCHAR(20) NOT NULL DEFAULT 'demanda' CHECK (tipo IN ('demanda', 'rugosidad')),
    ADD COLUMN calibracion_base_id INTEGER REFERENCES calibraciones(id),
    ADD COLUMN mae_reservados NUMERIC(10,4);
CREATE TABLE calibracion_grupos_rugosidad (
    id BIGSERIAL PRIMARY KEY,
    calibracion_id INTEGER NOT NULL REFERENCES calibraciones(id) ON DELETE CASCADE,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    grupo VARCHAR(80) NOT NULL,
    criterio JSONB NOT NULL,
    n_tuberias INTEGER NOT NULL,
    factor NUMERIC(8,4) NOT NULL,
    c_min_aplicado NUMERIC(8,2),
    c_max_aplicado NUMERIC(8,2),
    sensibilidad_m NUMERIC(10,4),
    UNIQUE (calibracion_id, grupo)
);

-- ── {{MIG:E1:4}}: balance en IPUF con datos agregados (sin datos de suscriptores individuales) ──
CREATE TABLE balance_ipuf (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
    sector_id INTEGER REFERENCES sectores_hidraulicos(id) ON DELETE SET NULL,
    periodo_inicio DATE NOT NULL,
    periodo_fin DATE NOT NULL CHECK (periodo_fin > periodo_inicio),
    volumen_entrada_m3 NUMERIC(14,2) NOT NULL CHECK (volumen_entrada_m3 >= 0),
    fuente_entrada VARCHAR(30) NOT NULL CHECK (fuente_entrada IN ('macromedicion')),
    volumen_facturado_m3 NUMERIC(14,2) NOT NULL CHECK (volumen_facturado_m3 >= 0),
    suscriptores_facturados INTEGER NOT NULL CHECK (suscriptores_facturados > 0),
    ipuf NUMERIC(10,4),
    ipuf_referencia NUMERIC(10,4),
    regla_referencia VARCHAR(40),
    formula_version VARCHAR(40),
    cargado_por INTEGER,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ── RLS: misma política que las tablas por red de 0016 ──
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['pronostico_corridas','predicciones_demanda','detecciones_anomalias','caudal_minimo_nocturno',
                           'calibracion_grupos_rugosidad','balance_ipuf']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY aq_aislamiento ON %I TO aquality_rls USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]))', t);
    EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON %I TO aquality_rls', t);
  END LOOP;
END $$;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO aquality_rls;
GRANT SELECT ON redes, usuarios_redes TO aquality_rls;

-- ── Datos sintéticos: dos organizaciones, una red cada una ──
INSERT INTO organizaciones (codigo) VALUES ('org-a'), ('org-b');
INSERT INTO redes (organizacion_id, codigo) VALUES (1, 'red_a'), (2, 'red_b');
INSERT INTO pronostico_corridas (red_id, serie_id, tipo_serie, modelo, modelo_base, horizonte_horas, ventanas_validacion,
                                 metricas, supera_base, n_observaciones, datos_desde, datos_hasta, versiones)
VALUES (1, '1:Q-entrada', 'sensor_caudal', 'MSTL', 'SeasonalNaive168', 24, 7, '{"mae": 1.6, "mase": 0.71}', true, 2880,
        '2026-01-05', '2026-05-04', '{"statsforecast": "2.1.1"}'),
       (2, '2:Q-entrada', 'sensor_caudal', 'MSTL', 'SeasonalNaive168', 24, 7, '{"mae": 1.1, "mase": 0.76}', true, 2880,
        '2026-01-05', '2026-05-04', '{"statsforecast": "2.1.1"}');
INSERT INTO balance_ipuf (red_id, periodo_inicio, periodo_fin, volumen_entrada_m3, fuente_entrada, volumen_facturado_m3, suscriptores_facturados)
VALUES (1, '2026-01-01', '2027-01-01', 1000000, 'macromedicion', 700000, 5000),
       (2, '2026-01-01', '2027-01-01', 500000, 'macromedicion', 400000, 2000);

-- ── Prueba de aislamiento: organización 1 con el rol RLS ──
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
SELECT 'org1 ve corridas de redes' AS prueba, array_agg(DISTINCT red_id) AS redes FROM pronostico_corridas;
SELECT 'org1 ve balances de redes' AS prueba, array_agg(DISTINCT red_id) AS redes FROM balance_ipuf;
-- insertar en una red de otra organización debe fallar (WITH CHECK implícito = USING)
SAVEPOINT s;
\set ON_ERROR_STOP off
INSERT INTO balance_ipuf (red_id, periodo_inicio, periodo_fin, volumen_entrada_m3, fuente_entrada, volumen_facturado_m3, suscriptores_facturados)
VALUES (2, '2026-01-01', '2027-01-01', 1, 'macromedicion', 1, 1);
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT s;
COMMIT;
-- ── Sin organización (modo "cerrado"): cero filas ──
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '', true);
SELECT 'cerrado ve' AS prueba, count(*) AS filas FROM pronostico_corridas;
COMMIT;
