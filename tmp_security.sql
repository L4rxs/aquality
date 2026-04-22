-- ============================================================
-- TABLA ROLES (RBAC - Role-Based Access Control)
-- ============================================================

CREATE TABLE IF NOT EXISTS roles (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(50) UNIQUE NOT NULL,
    descripcion TEXT,
    permisos JSONB DEFAULT '[]'::jsonb,
    creado_en TIMESTAMP DEFAULT NOW()
);

-- Insertar roles semilla (solo si no existen)
INSERT INTO roles (nombre, descripcion, permisos) VALUES
    ('admin', 'Acceso total al sistema', '["*"]'),
    ('gerencia', 'KPIs, reportes, visualización', '["/kpis","/reportes","/red"]'),
    ('ingeniero', 'Calibración, escenarios, configuración red', '["/calibracion","/escenarios","/red"]'),
    ('cuadrilla', 'Órdenes de trabajo, alertas', '["/ordenes","/alertas"]')
ON CONFLICT (nombre) DO NOTHING;

-- ============================================================
-- TABLA USUARIOS
-- ============================================================

CREATE TABLE IF NOT EXISTS usuarios (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    rol_id INTEGER NOT NULL DEFAULT 4 REFERENCES roles(id),
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE,
    nombre_completo VARCHAR(100),
    hashed_password VARCHAR(200) NOT NULL,
    activo BOOLEAN DEFAULT TRUE,
    ultimo_login TIMESTAMP,
    creado_en TIMESTAMP DEFAULT NOW()
);

-- Índice para búsquedas rápidas por username
CREATE INDEX IF NOT EXISTS idx_usuarios_username ON usuarios(username);
