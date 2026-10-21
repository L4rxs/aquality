-- =============================================================================
-- BlueMetrics - Esquema de Base de Datos
-- MVP Base - Fase 0 "Core Digital Twin Local"
-- Version: 2.0
-- =============================================================================
-- Este esquema es compatible con PostgreSQL 15+ y PostGIS 3.3+
-- Ejecutar con: psql -U bmuser -d bluemetrics -f schema.sql
-- =============================================================================

-- =============================================================================
-- EXTENSIONES
-- =============================================================================

-- Habilitar extension PostGIS para manejo de datos geoespaciales
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- =============================================================================
-- TABLAS PRINCIPALES
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Tabla: municipios
-- Description: Catalogo de municipios del sistema hidraulico
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS municipios (
    id SERIAL PRIMARY KEY,
    codigo VARCHAR(50) UNIQUE NOT NULL,
    nombre VARCHAR(100) NOT NULL,
    departamento VARCHAR(100),
    poblacion INTEGER,
    bounding_box GEOMETRY(Polygon, 4326),
    activo BOOLEAN DEFAULT TRUE,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ DEFAULT NOW()
);

-- Index para busquedas por codigo
CREATE INDEX IF NOT EXISTS idx_municipios_codigo ON municipios(codigo);
CREATE INDEX IF NOT EXISTS idx_municipios_activo ON municipios(activo);

-- -----------------------------------------------------------------------------
-- Tabla: nodos
-- Description: Nodos de la red hidraulica (junctions, reservoirs, tanks)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS nodos (
    id VARCHAR(50) NOT NULL,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    tipo VARCHAR(20) NOT NULL CHECK (tipo IN ('junction', 'reservoir', 'tank')),
    elevacion NUMERIC(10, 4),
    demanda_base NUMERIC(10, 6),  -- En litros/segundo (l/s)
    demanda_patron VARCHAR(50),    -- Nombre del patron de demanda
    calidad_entrada NUMERIC(8, 4), -- Calidad del agua en entrada (cloro mg/L)
    descripcion TEXT,
    geom GEOMETRY(Point, 4326) NOT NULL,
    activo BOOLEAN DEFAULT TRUE,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (municipio_id, id)
);

-- Indices geoespaciales y de busqueda
CREATE INDEX IF NOT EXISTS idx_nodos_geom ON nodos USING GIST(geom);
CREATE INDEX IF NOT EXISTS idx_nodos_municipio ON nodos(municipio_id);
CREATE INDEX IF NOT EXISTS idx_nodos_tipo ON nodos(tipo);

-- -----------------------------------------------------------------------------
-- Tabla: tuberias
-- Description: Tuberias, valvulas y bombas de la red
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tuberias (
    id VARCHAR(50) NOT NULL,
    municipio_id INTEGER NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_inicio VARCHAR(50),
    nodo_fin VARCHAR(50),
    longitud_m NUMERIC(10, 2),
    diametro_mm NUMERIC(8, 2),
    diametro_pulgadas NUMERIC(6, 2),
    material VARCHAR(50),
    tipo VARCHAR(20) DEFAULT 'pipe' CHECK (tipo IN ('pipe', 'valve', 'pump')),
    rugosidad NUMERIC(10, 4),  -- Coeficiente Hazen-Williams o Darcy-Weisbach
    anio_instalacion INTEGER,
    roturas_historicas INTEGER DEFAULT 0,
    estado VARCHAR(20) DEFAULT 'activo' CHECK (estado IN ('activo', 'inactivo', 'mantenimiento')),
    geom GEOMETRY(LineString, 4326),
    activo BOOLEAN DEFAULT TRUE,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (municipio_id, id)
);

-- Indices
CREATE INDEX IF NOT EXISTS idx_tuberias_geom ON tuberias USING GIST(geom);
CREATE INDEX IF NOT EXISTS idx_tuberias_municipio ON tuberias(municipio_id);
CREATE INDEX IF NOT EXISTS idx_tuberias_material ON tuberias(material);

-- =============================================================================
-- TABLAS DE SIMULACION
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Tabla: patrones_demanda
-- Description: Patrones horarios de demanda (multiplicadores)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patrones_demanda (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    nombre VARCHAR(50) NOT NULL,
    tipo VARCHAR(20) DEFAULT 'residencial' CHECK (tipo IN ('residencial', 'comercial', 'industrial', 'mixto')),
    multipliers JSONB NOT NULL,  -- Array de 24 multiplicadores [0.4, 0.35, ...]
    activo BOOLEAN DEFAULT TRUE,
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(municipio_id, nombre)
);
-- Tabla: simulaciones
-- Description: Catalogo de simulaciones ejecutadas
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS simulaciones (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    duracion_horas INTEGER,
    tipo VARCHAR(30) DEFAULT 'steady' CHECK (tipo IN ('steady', 'extended', 'quality', 'fire_flow')),
    archivo_inp VARCHAR(500),
    parametros JSONB,  -- Configuracion de simulacion
    nodos_simulados INTEGER,
    estado VARCHAR(20) DEFAULT 'completada' CHECK (estado IN ('en_proceso', 'completada', 'error', 'cancelada')),
    error_mensaje TEXT,
    ejecutada_en TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_simulaciones_municipio ON simulaciones(municipio_id);
CREATE INDEX IF NOT EXISTS idx_simulaciones_timestamp ON simulaciones(timestamp DESC);

-- -----------------------------------------------------------------------------
-- -----------------------------------------------------------------------------
-- Tabla: resultados_simulacion
-- Description: Resultados horarios de simulacion hidraulica
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS resultados_simulacion (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50),
    simulacion_id INTEGER REFERENCES simulaciones(id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    presion NUMERIC(10, 4),         -- Presion en metros de columna de agua (mca)
    demanda NUMERIC(12, 6),          -- Demanda en litros/segundo (l/s)
    calidad NUMERIC(10, 6),          -- Calidad del agua (cloro residual mg/L)
    edad_agua NUMERIC(10, 4),        -- Edad del agua en horas
    caudal_entrada NUMERIC(12, 6),   -- Para tanques y embalses
    nivel NUMERIC(10, 4),            -- Nivel de tanque (metros)
    FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE,
    -- Requerido por save_results_to_db(): ON CONFLICT (municipio_id, nodo_id, timestamp)
    UNIQUE (municipio_id, nodo_id, timestamp)
);

-- Indices optimizados para consultas frecuentes
CREATE INDEX IF NOT EXISTS idx_resultados_ts ON resultados_simulacion(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_resultados_nodo_ts ON resultados_simulacion(nodo_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_resultados_municipio ON resultados_simulacion(municipio_id);
CREATE INDEX IF NOT EXISTS idx_resultados_simulacion ON resultados_simulacion(simulacion_id);

-- Particionamiento por tiempo (opcional, para bases grandes)
-- CREATE INDEX IF NOT EXISTS idx_resultados_timestamp ON resultados_simulacion USING BRIN(timestamp);

-- -----------------------------------------------------------------------------
-- Tabla: resultados_calidad
-- Description: Resultados de simulacion de calidad del agua
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS resultados_calidad (
    id BIGSERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50),
    timestamp TIMESTAMPTZ NOT NULL,
    cloro_residual NUMERIC(8, 4),
    edad_agua_horas NUMERIC(8, 2),
    trazador NUMERIC(10, 4),
    cumple_norma BOOLEAN,
    tipo_alerta VARCHAR(30),
    FOREIGN KEY (municipio_id, nodo_id) REFERENCES nodos(municipio_id, id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_calidad_timestamp ON resultados_calidad(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_calidad_nodo ON resultados_calidad(nodo_id, timestamp DESC);

-- =============================================================================
-- TABLAS DE ALERTAS
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Tabla: alertas
-- Description: Registro de alertas generadas por el sistema
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alertas (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50),
    tipo VARCHAR(50) NOT NULL CHECK (tipo IN ('presion_baja', 'presion_alta', 'calidad', 'edad_agua', 'demanda_anomala', 'rotura_probable')),
    severidad VARCHAR(20) NOT NULL CHECK (severidad IN ('info', 'warning', 'critical')),
    umbral_utilizado NUMERIC(10, 4),
    valor_actual NUMERIC(10, 4),
    descripcion TEXT,
    accion_sugerida TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    leida_en TIMESTAMPTZ,
    atendida_en TIMESTAMPTZ,
    atendida_por VARCHAR(100),
    activa BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_alertas_municipio ON alertas(municipio_id);
CREATE INDEX IF NOT EXISTS idx_alertas_timestamp ON alertas(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_alertas_activa ON alertas(activa, created_at DESC);

-- -----------------------------------------------------------------------------
-- Tabla: configuracion_alertas
-- Description: Parametros de configuracion de alertas
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS configuracion_alertas (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    tipo VARCHAR(50) NOT NULL,
    umbral_min NUMERIC(10, 4),
    umbral_max NUMERIC(10, 4),
    habilitado BOOLEAN DEFAULT TRUE,
    enviar_email BOOLEAN DEFAULT FALSE,
    enviar_sms BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(municipio_id, tipo)
);

-- =============================================================================
-- TABLAS DE CATALOGO Y CONFIGURACION
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Tabla: roles
-- Description: Roles del sistema para control de acceso
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(50) UNIQUE NOT NULL,
    descripcion TEXT,
    permisos JSONB
);

-- -----------------------------------------------------------------------------
-- Tabla: cuadrillas
-- Description: Cuadrillas de mantenimiento
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cuadrillas (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    nombre VARCHAR(100) NOT NULL,
    supervisor VARCHAR(100),
    telefono VARCHAR(20),
    activa BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- Tabla: ordenes
-- Description: Ordenes de trabajo generadas
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ordenes (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    alerta_id INTEGER REFERENCES alertas(id) ON DELETE SET NULL,
    cuadrilla_id INTEGER REFERENCES cuadrillas(id),
    titulo VARCHAR(200) NOT NULL,
    descripcion TEXT,
    prioridad VARCHAR(20) DEFAULT 'normal' CHECK (prioridad IN ('baja', 'normal', 'alta', 'critica')),
    estado VARCHAR(30) DEFAULT 'pendiente' CHECK (estado IN ('pendiente', 'asignada', 'en_proceso', 'completada', 'cancelada')),
    nodo_id VARCHAR(50),
    geom GEOMETRY(Point, 4326),
    foto_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    assigned_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ordenes_estado ON ordenes(estado);
CREATE INDEX IF NOT EXISTS idx_ordenes_municipio ON ordenes(municipio_id);
CREATE INDEX IF NOT EXISTS idx_ordenes_prioridad ON ordenes(prioridad);

-- =============================================================================
-- DATOS INICIALES - MUNICIPIOS
-- =============================================================================

INSERT INTO municipios (codigo, nombre, departamento, poblacion, bounding_box, activo)
VALUES
    ('cerete', 'Cerete', 'Cordoba', 85000, ST_MakeEnvelope(-75.83, 8.87, -75.78, 8.92, 4326), true),
    ('cienaga_de_oro', 'Cienaga de Oro', 'Cordoba', 45000, ST_MakeEnvelope(-75.63, 8.88, -75.57, 8.94, 4326), true),
    ('sahagun', 'Sahagun', 'Cordoba', 90000, ST_MakeEnvelope(-75.45, 8.93, -75.40, 8.98, 4326), true),
    ('san_carlos', 'San Carlos', 'Cordoba', 22000, ST_MakeEnvelope(-75.73, 8.76, -75.68, 8.80, 4326), true)
ON CONFLICT (codigo) DO UPDATE SET
    nombre = EXCLUDED.nombre,
    poblacion = EXCLUDED.poblacion,
    bounding_box = EXCLUDED.bounding_box,
    actualizado_en = NOW();

-- =============================================================================
-- DATOS INICIALES - ROLES
-- =============================================================================

INSERT INTO roles (nombre, descripcion, permisos) VALUES
    ('admin', 'Acceso total al sistema', '["*"]'),
    ('gerencia', 'Visualizacion y reportes', '["/kpis", "/simulacion/*", "/red/*"]'),
    ('ingeniero', 'Calibracion y escenarios', '["/calibracion/*", "/escenarios/*", "/red/*"]'),
    ('operador', 'Operacion diaria', '["/simulacion/ver", "/alertas/*"]')
ON CONFLICT (nombre) DO NOTHING;

-- =============================================================================
-- DATOS INICIALES - CONFIGURACION DE ALERTAS
-- =============================================================================

INSERT INTO configuracion_alertas (municipio_id, tipo, umbral_min, umbral_max, habilitado)
SELECT
    m.id,
    'presion_baja',
    10,
    NULL,
    true
FROM municipios m
ON CONFLICT (municipio_id, tipo) DO NOTHING;

INSERT INTO configuracion_alertas (municipio_id, tipo, umbral_min, umbral_max, habilitado)
SELECT
    m.id,
    'presion_alta',
    NULL,
    70,
    true
FROM municipios m
ON CONFLICT (municipio_id, tipo) DO NOTHING;

INSERT INTO configuracion_alertas (municipio_id, tipo, umbral_min, umbral_max, habilitado)
SELECT
    m.id,
    'calidad',
    0.2,
    2.0,
    true
FROM municipios m
ON CONFLICT (municipio_id, tipo) DO NOTHING;

-- =============================================================================
-- DATOS INICIALES - PATRONES DE DEMANDA
-- =============================================================================

-- Patron tipico residencial colombiano
INSERT INTO patrones_demanda (municipio_id, nombre, tipo, multipliers, activo)
SELECT
    m.id,
    'residencial',
    'residencial',
    '[0.40, 0.35, 0.30, 0.25, 0.28, 0.45, 0.80, 1.60, 1.80, 1.50, 1.20, 1.10, 1.30, 1.20, 1.00, 0.90, 0.95, 1.10, 1.40, 1.60, 1.50, 1.30, 1.00, 0.70]'::jsonb,
    true
FROM municipios m
ON CONFLICT (municipio_id, nombre) DO NOTHING;

-- =============================================================================
-- FUNCIONES Y TRIGGERS
-- =============================================================================

-- Funcion para actualizar timestamp
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.actualizado_en = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger para actualizar timestamp en municipios
DROP TRIGGER IF EXISTS update_municipios_updated_at ON municipios;
CREATE TRIGGER update_municipios_updated_at
    BEFORE UPDATE ON municipios
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();

-- =============================================================================
-- VISTAS UTILES
-- =============================================================================

-- Vista: Ultimo resultado por nodo
CREATE OR REPLACE VIEW vista_ultimos_resultados AS
SELECT DISTINCT ON (r.nodo_id)
    r.id,
    r.municipio_id,
    r.nodo_id,
    r.timestamp,
    r.presion,
    r.demanda,
    r.calidad,
    r.edad_agua,
    n.tipo AS nodo_tipo,
    n.elevacion,
    n.geom
FROM resultados_simulacion r
JOIN nodos n ON n.id = r.nodo_id AND n.municipio_id = r.municipio_id
ORDER BY r.nodo_id, r.timestamp DESC;

-- Vista: Nodos con presion critica
CREATE OR REPLACE VIEW vista_nodos_criticos AS
SELECT
    v.municipio_id,
    v.nodo_id,
    v.presion,
    v.nodo_tipo,
    v.elevacion,
    ST_X(v.geom) AS longitud,
    ST_Y(v.geom) AS latitud,
    CASE
        WHEN v.presion < 10 THEN 'critica_baja'
        WHEN v.presion > 70 THEN 'critica_alta'
        ELSE 'normal'
    END AS estado_presion
FROM vista_ultimos_resultados v;

-- Vista: Resumen por municipio
CREATE OR REPLACE VIEW vista_resumen_municipio AS
SELECT
    m.id AS municipio_id,
    m.codigo,
    m.nombre,
    COUNT(DISTINCT n.id) AS total_nodos,
    COUNT(DISTINCT t.id) AS total_tuberias,
    COUNT(DISTINCT r.nodo_id) AS nodos_simulados,
    ROUND(AVG(v.presion)::numeric, 2) AS presion_promedio,
    MIN(v.presion) AS presion_min,
    MAX(v.presion) AS presion_max,
    COUNT(DISTINCT CASE WHEN v.presion < 10 THEN v.nodo_id END) AS nodos_presion_baja,
    MAX(v.timestamp) AS ultima_simulacion
FROM municipios m
LEFT JOIN nodos n ON n.municipio_id = m.id
LEFT JOIN tuberias t ON t.municipio_id = m.id
LEFT JOIN vista_ultimos_resultados v ON v.municipio_id = m.id
LEFT JOIN resultados_simulacion r ON r.municipio_id = m.id
GROUP BY m.id, m.codigo, m.nombre;

-- =============================================================================
-- PERMISOS
-- =============================================================================

-- Nota: Ejecutar como superusuario (postgres) si bmuser no es superuser
-- GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO bmuser;
-- GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO bmuser;
-- GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO bmuser;

-- =============================================================================
-- VERIFICACION
-- =============================================================================

-- Tablas creadas
SELECT 'Tablas creadas:' AS info;
SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' ORDER BY table_name;

-- Municipios cargados
SELECT 'Municipios cargados:' AS info;
SELECT codigo, nombre, poblacion, activo FROM municipios ORDER BY id;

-- Extension PostGIS
SELECT 'PostGIS version:' AS info, PostGIS_Version() AS version;

-- =============================================================================
-- FIN DEL ESQUEMA
-- =============================================================================
