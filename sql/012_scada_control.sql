-- =============================================================================
-- Fase 10.4 Sprint 4: Tabla de comandos SCADA para tele-control
-- =============================================================================
-- Esta tabla registra todos los comandos de operación enviados desde el HMI:
-- - Apertura/cierre de válvulas
-- - Cada comando tiene simulación previa obligatoria
-- - Rollback automático si impacto > 10 mca negativo
-- =============================================================================

-- Tabla principal de comandos SCADA
CREATE TABLE IF NOT EXISTS comandos_scada (
    id SERIAL PRIMARY KEY,
    valvula_id VARCHAR(50) NOT NULL,
    estado_solicitado VARCHAR(20) NOT NULL CHECK (estado_solicitado IN ('open', 'closed')),
    escenario_temporal_id INTEGER REFERENCES escenarios(id) ON DELETE SET NULL,
    estado VARCHAR(30) NOT NULL DEFAULT 'pendiente_simulacion'
        CHECK (estado IN (
            'pendiente_simulacion',
            'simulacion_exitosa',
            'simulacion_fallida',
            'pendiente_aprobacion',
            'aprobado',
            'ejecutado',
            'rechazado',
            'rollback'
        )),
    simulacion_previa JSONB,
    riesgo_alto BOOLEAN DEFAULT FALSE,
    delta_max_negativo NUMERIC(8,4),
    nodos_afectados INTEGER DEFAULT 0,
    motivo_rechazo TEXT,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    simulado_en TIMESTAMPTZ,
    ejecutado_en TIMESTAMPTZ,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    municipio_id INTEGER NOT NULL REFERENCES municipios(id)
);

-- Índices para consultas frecuentes del HMI
CREATE INDEX IF NOT EXISTS idx_comandos_scada_estado
    ON comandos_scada(estado);

CREATE INDEX IF NOT EXISTS idx_comandos_scada_municipio
    ON comandos_scada(municipio_id, creado_en DESC);

CREATE INDEX IF NOT EXISTS idx_comandos_scada_valvula
    ON comandos_scada(valvula_id, creado_en DESC);

-- Comentarios para documentación
COMMENT ON TABLE comandos_scada IS 'Registro de comandos de tele-control SCADA enviados desde el HMI';
COMMENT ON COLUMN comandos_scada.estado IS 'Ciclo de vida: pendiente_simulacion → simulacion_exitosa → pendiente_aprobacion → aprobado → ejecutado';
COMMENT ON COLUMN comandos_scada.simulacion_previa IS 'Resultado JSON de simular_antes_de_operar: {nodos_afectados, delta_max, riesgo_alto}';
COMMENT ON COLUMN comandos_scada.riesgo_alto IS 'TRUE si delta_max_negativo > 10 mca (rollback automático)';
