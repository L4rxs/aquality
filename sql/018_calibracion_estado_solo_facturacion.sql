-- =============================================================================
-- 018: estado 'calibrado_solo_facturacion' en calibraciones (Semana 1, R2)
-- =============================================================================
-- Una calibración que solo ajusta demandas con facturación, sin mediciones de
-- presión reales para contrastar, NO es una validación hidráulica. Antes se
-- marcaba 'exitoso' comparando el modelo contra su propia salida simulada.
-- Idempotente.
-- =============================================================================

-- 'calibrado_solo_facturacion' (26 car.) no cabe en el VARCHAR(20) original
ALTER TABLE calibraciones ALTER COLUMN estado TYPE VARCHAR(40);

ALTER TABLE calibraciones DROP CONSTRAINT IF EXISTS calibraciones_estado_check;
ALTER TABLE calibraciones ADD CONSTRAINT calibraciones_estado_check
    CHECK (estado IN ('borrador', 'ejecutando', 'exitoso', 'pechoso', 'error',
                      'calibrado_solo_facturacion'));

COMMENT ON COLUMN calibraciones.estado IS
'borrador=creado, ejecutando=en proceso, exitoso=validado contra mediciones (MAE<5mca), '
'calibrado_solo_facturacion=demandas ajustadas sin mediciones de campo (NO validado), '
'pechoso=MAE>=5mca o peor que el modelo previo (revertido), error=falla técnica.';
