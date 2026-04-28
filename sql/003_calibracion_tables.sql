-- =============================================================================
-- BlueMetrics - Migración 003: Tablas de Calibración Automática (Fase 3B)
-- =============================================================================
-- Ejecutar con:
--   docker exec -i bm-postgres psql -U bmuser -d bluemetrics < sql/003_calibracion_tables.sql
--
-- O localmente (si PostgreSQL está accesible en localhost):
--   psql -U bmuser -d bluemetrics -f sql/003_calibracion_tables.sql
--
-- Idempotente: usa CREATE TABLE IF NOT EXISTS / CREATE INDEX IF NOT EXISTS
-- Prerequisito: schema.sql (001) y tablas de seguridad (002) ya aplicadas.
-- =============================================================================


-- =============================================================================
-- TABLA 1: DATOS DE FACTURACION
-- Almacena los consumos brutos subidos desde CSV.
-- Usado como entrada y trazabilidad del pipeline.
-- =============================================================================

CREATE TABLE IF NOT EXISTS datos_facturacion (
    id              SERIAL PRIMARY KEY,
    municipio_id    INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    conexion_id     VARCHAR(50) NOT NULL,           -- Ej: CRT-0001-A.3
    periodo_mes     INTEGER CHECK (periodo_mes BETWEEN 1 AND 12),
    periodo_ano     INTEGER NOT NULL,
    consumo_m3      NUMERIC(10,2) CHECK (consumo_m3 >= 0),
    latitud         NUMERIC(10,6),                  -- WGS84 (opcional)
    longitud        NUMERIC(10,6),                  -- WGS84 (opcional)
    nodo_epanet_id  VARCHAR(50),                    -- Llenado en Etapa 2 del pipeline
    fuente          VARCHAR(50) DEFAULT 'csv_upload',
    cargado_en      TIMESTAMP DEFAULT NOW(),

    -- Constraint único para soportar multi-municipio y re-carga sin duplicados
    UNIQUE (municipio_id, conexion_id, periodo_ano, periodo_mes)
);

-- Índices para búsquedas frecuentes del pipeline
CREATE INDEX IF NOT EXISTS idx_facturacion_conexion
    ON datos_facturacion(conexion_id);

CREATE INDEX IF NOT EXISTS idx_facturacion_periodo
    ON datos_facturacion(periodo_ano, periodo_mes);

CREATE INDEX IF NOT EXISTS idx_facturacion_nodo
    ON datos_facturacion(nodo_epanet_id);

CREATE INDEX IF NOT EXISTS idx_facturacion_municipio
    ON datos_facturacion(municipio_id);

COMMENT ON TABLE datos_facturacion IS
'Datos de consumo facturado por conexión (cliente). Entrada del pipeline de calibración EPANET.';

COMMENT ON COLUMN datos_facturacion.nodo_epanet_id IS
'ID del nodo EPANET más cercano (radio 100m via ST_DWithin). NULL si sin coordenadas.';


-- =============================================================================
-- TABLA 2: CALIBRACIONES
-- Registro de cada ejecución del pipeline (cabecera).
-- =============================================================================

CREATE TABLE IF NOT EXISTS calibraciones (
    id                  SERIAL PRIMARY KEY,
    municipio_id        INTEGER REFERENCES municipios(id) ON DELETE CASCADE,
    periodo_mes         INTEGER NOT NULL,
    periodo_ano         INTEGER NOT NULL,
    nodos_ajustados     INTEGER DEFAULT 0,
    mae_antes           NUMERIC(10,4),              -- MAE antes de calibrar (mca); NULL si sin histórico
    mae_despues         NUMERIC(10,4),              -- MAE después de calibrar (mca)
    factor_promedio     NUMERIC(10,4),              -- Promedio de factores aplicados
    estado              VARCHAR(20) DEFAULT 'borrador'
                            CHECK (estado IN ('borrador', 'ejecutando', 'exitoso', 'pechoso', 'error')),
    archivo_inp_anterior TEXT,                      -- Ruta al backup del .inp pre-calibración
    ejecutado_por       INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en           TIMESTAMP DEFAULT NOW(),
    completado_en       TIMESTAMP                   -- NULL mientras está en proceso
);

CREATE INDEX IF NOT EXISTS idx_calibraciones_municipio
    ON calibraciones(municipio_id);

CREATE INDEX IF NOT EXISTS idx_calibraciones_periodo
    ON calibraciones(periodo_ano, periodo_mes);

CREATE INDEX IF NOT EXISTS idx_calibraciones_estado
    ON calibraciones(estado);

COMMENT ON TABLE calibraciones IS
'Registro maestro de cada ejecución del pipeline de calibración automática. MAE y estado de calidad.';

COMMENT ON COLUMN calibraciones.mae_antes IS
'Error Absoluto Medio de presiones ANTES de calibrar (mca). Referencia de presiones históricas últimos 7 días.';

COMMENT ON COLUMN calibraciones.mae_despues IS
'Error Absoluto Medio de presiones DESPUÉS de calibrar (mca). Umbral de aceptación: < 5 mca.';

COMMENT ON COLUMN calibraciones.estado IS
'borrador=creado, ejecutando=en proceso, exitoso=MAE<5mca, pechoso=MAE>=5mca (revertido), error=falla técnica.';


-- =============================================================================
-- TABLA 3: NODOS AJUSTADOS
-- Detalle de cada nodo modificado en una calibración.
-- =============================================================================

CREATE TABLE IF NOT EXISTS nodos_ajustados (
    id                      SERIAL PRIMARY KEY,
    calibracion_id          INTEGER REFERENCES calibraciones(id) ON DELETE CASCADE,
    nodo_id                 VARCHAR(50) NOT NULL,   -- ID EPANET (ej: J-001)
    demanda_antes           NUMERIC(10,6),          -- Demanda base ANTES (L/s)
    demanda_despues         NUMERIC(10,6),          -- Demanda base DESPUÉS (L/s)
    factor_aplicado         NUMERIC(10,4),          -- Factor limitado [0.3, 3.0]
    presion_media_antes     NUMERIC(10,2),          -- Presión promedio antes (mca) - opcional
    presion_media_despues   NUMERIC(10,2),          -- Presión promedio después (mca) - opcional
    creado_en               TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_nodos_ajustados_cal
    ON nodos_ajustados(calibracion_id);

CREATE INDEX IF NOT EXISTS idx_nodos_ajustados_nodo
    ON nodos_ajustados(nodo_id);

COMMENT ON TABLE nodos_ajustados IS
'Detalle de cada nodo EPANET ajustado en una calibración. Permite auditoría y rollback.';

COMMENT ON COLUMN nodos_ajustados.factor_aplicado IS
'Factor de ajuste efectivamente aplicado al modelo. Rango limitado [0.3, 3.0] según Persona §1 Etapa 4.';


-- =============================================================================
-- VERIFICACIÓN FINAL
-- =============================================================================

DO $$
BEGIN
    RAISE NOTICE '✅ Migración 003 completada:';
    RAISE NOTICE '   - datos_facturacion: %', (SELECT COUNT(*) FROM datos_facturacion);
    RAISE NOTICE '   - calibraciones:     %', (SELECT COUNT(*) FROM calibraciones);
    RAISE NOTICE '   - nodos_ajustados:   %', (SELECT COUNT(*) FROM nodos_ajustados);
END
$$;
