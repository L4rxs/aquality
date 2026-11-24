-- =============================================================================
-- 026: Pantalla de calibración (F6)
-- =============================================================================
-- 1. nodos_ajustados guarda el factor calculado y si se limitó al rango
--    [0,3; 3,0]: la pantalla compara el candidato con el modelo activo y
--    muestra qué factores se aplicaron tal cual y cuáles se recortaron.
-- 2. calibraciones guarda la advertencia del pipeline, la huella del candidato
--    y la del modelo que quedó activo al aprobar (historial de versiones), y la
--    frase de confirmación escrita al aprobar sin validación de campo.
-- 3. Umbrales de validación de campo (|medido − simulado|) que vivían fijos en
--    el frontend (2 y 5 mca, Semana 2) y en el resumen de campo: pasan a
--    audit_rules (escenario 'operacion'), editables en "Reglas normativas".
--    Se cargan con el valor heredado y pendientes de revisión del ingeniero.
-- Idempotente.
-- =============================================================================

ALTER TABLE nodos_ajustados ADD COLUMN IF NOT EXISTS factor_calculado NUMERIC(14,4);
ALTER TABLE nodos_ajustados ADD COLUMN IF NOT EXISTS fue_limitado BOOLEAN;

COMMENT ON COLUMN nodos_ajustados.factor_calculado IS
'F6: factor demanda facturada / demanda del modelo antes de limitarlo al rango [0,3; 3,0]. NULL en calibraciones anteriores a F6.';
COMMENT ON COLUMN nodos_ajustados.fue_limitado IS
'F6: TRUE si el factor calculado se recortó al rango [0,3; 3,0]. NULL en calibraciones anteriores a F6.';

ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS advertencia TEXT;
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS candidato_sha256 VARCHAR(64);
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS modelo_aprobado_sha256 VARCHAR(64);
ALTER TABLE calibraciones ADD COLUMN IF NOT EXISTS confirmacion_texto TEXT;

COMMENT ON COLUMN calibraciones.advertencia IS
'F6: advertencia del pipeline (sin mediciones, MAE alto, error de simulación) tal como se mostró al usuario.';
COMMENT ON COLUMN calibraciones.candidato_sha256 IS
'F6: SHA-256 del candidato al generarlo.';
COMMENT ON COLUMN calibraciones.modelo_aprobado_sha256 IS
'F6: SHA-256 de red_activa.inp justo después de aprobar (historial de versiones del modelo).';
COMMENT ON COLUMN calibraciones.confirmacion_texto IS
'F6: frase escrita por quien aprobó un candidato calibrado_solo_facturacion (sin validación de campo).';

INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario,
                         valor_min, valor_max, unidad, poblacion_min, poblacion_max,
                         estado_confirmacion, nota)
VALUES
  ('VALIDACION_DELTA_ADVERTENCIA', 'Diferencia medido − simulado que se marca como advertencia (▲)',
   'Criterio de operación del prestador', NULL, 'delta_medido_simulado', 'operacion', NULL, 2, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero',
   'Valor que el frontend usaba fijo desde la Semana 2 (2 mca): |medido − simulado| mayor que este valor se marca ▲ en /campo y en la capa de confianza. No es una presión de servicio. Confirmar con el ingeniero civil.'),
  ('VALIDACION_DELTA_ALARMA', 'Diferencia medido − simulado que se marca como alarma (■)',
   'Criterio de operación del prestador', NULL, 'delta_medido_simulado', 'operacion', NULL, 5, 'mca', NULL, NULL,
   'pendiente_revision_ingeniero',
   'Valor que el frontend usaba fijo desde la Semana 2 (5 mca): |medido − simulado| mayor que este valor se marca ■ en /campo y en la capa de confianza. No es una presión de servicio. Confirmar con el ingeniero civil.')
ON CONFLICT (codigo) DO NOTHING;
