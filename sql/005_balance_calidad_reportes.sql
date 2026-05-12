-- ═══════════════════════════════════════════════════════════════
-- BLUEMETRICS FASE 6: BALANCE HÍDRICO + CALIDAD + REPORTES
-- ═══════════════════════════════════════════════════════════════

-- 1. SECTORES HIDRÁULICOS
CREATE TABLE IF NOT EXISTS sectores_hidraulicos (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    nombre VARCHAR(100) NOT NULL,
    geom GEOMETRY(Polygon, 4326),
    nodo_entrada VARCHAR(50),
    activo BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (municipio_id, nodo_entrada) REFERENCES nodos(municipio_id, id)
);
CREATE INDEX IF NOT EXISTS idx_sectores_geom ON sectores_hidraulicos USING GIST(geom);

-- 2. BALANCE HÍDRICO
CREATE TABLE IF NOT EXISTS balance_hidrico (
    id BIGSERIAL PRIMARY KEY,
    sector_id INTEGER REFERENCES sectores_hidraulicos(id),
    timestamp TIMESTAMPTZ NOT NULL,
    caudal_entrada_ls NUMERIC(10,4),
    caudal_facturado_ls NUMERIC(10,4),
    caudal_perdido_ls NUMERIC(10,4),
    ianc_pct NUMERIC(6,2),
    alerta_regulatoria BOOLEAN DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS idx_balance_ts ON balance_hidrico(timestamp DESC);

-- 3. CONFIGURACIÓN DE CALIDAD
CREATE TABLE IF NOT EXISTS configuracion_calidad (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) UNIQUE,
    cloro_dosis_entrada NUMERIC(8,4) DEFAULT 1.0,
    cloro_min_admisible NUMERIC(8,4) DEFAULT 0.2,
    cloro_max_admisible NUMERIC(8,4) DEFAULT 2.0,
    edad_agua_max_horas INTEGER DEFAULT 72,
    constante_decaimiento NUMERIC(8,6) DEFAULT 0.5
);

INSERT INTO configuracion_calidad (municipio_id, cloro_dosis_entrada)
SELECT id, 1.0 FROM municipios
ON CONFLICT (municipio_id) DO NOTHING;

-- 4. RESULTADOS DE CALIDAD
CREATE TABLE IF NOT EXISTS resultados_calidad (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    nodo_id VARCHAR(50),
    timestamp TIMESTAMPTZ NOT NULL,
    cloro_residual NUMERIC(8,4),
    edad_agua_horas NUMERIC(8,2),
    cumple_norma BOOLEAN,
    tipo_alerta VARCHAR(30),
    FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id)
);
CREATE INDEX IF NOT EXISTS idx_calidad_ts ON resultados_calidad(timestamp DESC);

-- 5. PLANTILLAS DE REPORTES
CREATE TABLE IF NOT EXISTS plantillas_reportes (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    tipo VARCHAR(50) CHECK (tipo IN ('semanal','mensual','trimestral','anual')),
    formato VARCHAR(20) DEFAULT 'pdf',
    activa BOOLEAN DEFAULT TRUE
);

INSERT INTO plantillas_reportes (nombre, tipo) VALUES
('Reporte SSPD Semanal', 'semanal'),
('Reporte SSPD Mensual', 'mensual')
ON CONFLICT DO NOTHING;

-- 6. REPORTES GENERADOS
CREATE TABLE IF NOT EXISTS reportes_generados (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    plantilla_id INTEGER REFERENCES plantillas_reportes(id),
    periodo_inicio DATE NOT NULL,
    periodo_fin DATE NOT NULL,
    generado_en TIMESTAMPTZ DEFAULT NOW(),
    ruta_archivo TEXT,
    indicadores_snapshot JSONB
);
