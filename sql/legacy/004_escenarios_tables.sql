-- =============================================
-- Fase 4B: Tablas para Escenarios Hidráulicos What-If
-- Ejecutar: docker exec -i bm_postgres psql -U bmuser -d bluemetrics < sql/004_escenarios_tables.sql
-- Fecha: 2026-05
-- =============================================

-- =============================================
-- TABLA 1: ESCENARIOS (Header del escenario)
-- =============================================
CREATE TABLE IF NOT EXISTS escenarios (
    id SERIAL PRIMARY KEY,
    municipio_id INTEGER REFERENCES municipios(id),
    nombre VARCHAR(200) NOT NULL,
    descripcion TEXT,
    creado_por INTEGER REFERENCES usuarios(id),
    estado VARCHAR(20) DEFAULT 'borrador'
        CHECK (estado IN ('borrador', 'simulando', 'completado', 'error')),
    archivo_inp_escenario TEXT,
    tarea_celery_id VARCHAR(200),
    creado_en TIMESTAMPTZ DEFAULT NOW(),
    simulado_en TIMESTAMPTZ,
    notas_resultado TEXT
);

CREATE INDEX IF NOT EXISTS idx_escenarios_municipio ON escenarios(municipio_id);
CREATE INDEX IF NOT EXISTS idx_escenarios_estado ON escenarios(estado);

COMMENT ON TABLE escenarios IS
'Escenarios hipotéticos what-if para análisis de sensibilidad hidráulica.';


-- =============================================
-- TABLA 2: MODIFICACIONES ESCENARIO (Detalle)
-- =============================================
CREATE TABLE IF NOT EXISTS modificaciones_escenario (
    id SERIAL PRIMARY KEY,
    escenario_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE,
    tipo VARCHAR(30) NOT NULL,
    elemento_id VARCHAR(50) NOT NULL,
    parametros JSONB NOT NULL DEFAULT '{}',
    descripcion TEXT,
    creada_en TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_modif_escenario ON modificaciones_escenario(escenario_id);

COMMENT ON TABLE modificaciones_escenario IS
'Modificaciones aplicadas a un escenario (válvulas, tuberías, demandas).';

COMMENT ON COLUMN modificaciones_escenario.tipo IS
'Tipos válidos: cerrar_valvula, abrir_valvula, cambiar_diametro, cambiar_rugosidad, agregar_demanda, quitar_demanda, cambiar_elevacion, cerrar_bomba';


-- =============================================
-- TABLA 3: RESULTADOS ESCENARIO (Delta presión)
-- =============================================
CREATE TABLE IF NOT EXISTS resultados_escenario (
    id BIGSERIAL PRIMARY KEY,
    escenario_id INTEGER REFERENCES escenarios(id) ON DELETE CASCADE,
    nodo_id VARCHAR(50) NOT NULL,
    hora_simulacion INTEGER NOT NULL,
    presion_base_mca NUMERIC(10,4),
    presion_modificada_mca NUMERIC(10,4),
    presion_delta_mca NUMERIC(10,4),
    alerta_generada BOOLEAN DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_res_esc_escenario ON resultados_escenario(escenario_id);
CREATE INDEX IF NOT EXISTS idx_res_esc_nodo ON resultados_escenario(escenario_id, nodo_id);
CREATE INDEX IF NOT EXISTS idx_res_esc_delta ON resultados_escenario(escenario_id, presion_delta_mca);

COMMENT ON TABLE resultados_escenario IS
'Resultados de simulación por nodo con delta vs modelo base. presion_delta > 0 = mejora.';


-- =============================================
-- Verificación
-- =============================================
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_name IN ('escenarios', 'modificaciones_escenario', 'resultados_escenario')
ORDER BY table_name;
