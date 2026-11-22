-- =============================================================================
-- 019: Calibración como CANDIDATO con aprobación manual (Semana 2)
-- =============================================================================
-- El pipeline de calibración ya no sobrescribe red_activa.inp: genera un
-- candidato (epanet/calibrados/{codigo}/calibrado_{id}.inp) que solo se
-- promueve a modelo activo con POST /api/v1/calibracion/{id}/aprobar.
--
-- Estados:
--   ejecutando                 → pipeline en curso
--   pendiente_aprobacion       → validado contra mediciones (MAE < 5 mca y no
--                                empeora el modelo activo); espera aprobación
--   calibrado_solo_facturacion → ajustado con facturación, SIN mediciones de
--                                campo; aprobable solo con confirmación explícita
--   pechoso                    → empeora o MAE >= 5 mca; NO aprobable
--   error                      → falla técnica
--   aprobado                   → candidato promovido a red_activa.inp
--   exitoso                    → histórico (antes de la Semana 2)
-- Idempotente.
-- =============================================================================

ALTER TABLE calibraciones ALTER COLUMN estado TYPE VARCHAR(40);

ALTER TABLE calibraciones DROP CONSTRAINT IF EXISTS calibraciones_estado_check;
ALTER TABLE calibraciones ADD CONSTRAINT calibraciones_estado_check
    CHECK (estado IN ('borrador', 'ejecutando', 'exitoso', 'pechoso', 'error',
                      'calibrado_solo_facturacion', 'pendiente_aprobacion', 'aprobado'));

ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS archivo_inp_candidato TEXT;
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS inp_base_sha256 VARCHAR(64);
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS pares_validados INTEGER;
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS aprobado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL;
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS aprobado_en TIMESTAMP;
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS archivo_inp_respaldo_aprobacion TEXT;

COMMENT ON COLUMN calibraciones.archivo_inp_candidato IS
'Modelo calibrado candidato (no activo hasta su aprobación).';
COMMENT ON COLUMN calibraciones.inp_base_sha256 IS
'SHA-256 del red_activa.inp sobre el que se construyó el candidato. Si el modelo activo cambió, la aprobación se rechaza (candidato obsoleto).';
COMMENT ON COLUMN calibraciones.archivo_inp_respaldo_aprobacion IS
'Respaldo del red_activa.inp que fue reemplazado al aprobar.';
