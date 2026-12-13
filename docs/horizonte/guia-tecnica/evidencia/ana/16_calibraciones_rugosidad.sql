-- Spike ANA/E1 (16): columnas de calibraciones y calibracion_grupos_rugosidad sobre el esquema real (0029). Datos sintéticos.
\pset footer off
INSERT INTO organizaciones (codigo, nombre) VALUES ('spk-cal', 'spk-cal');
INSERT INTO redes (codigo, nombre, organizacion_id) SELECT 'red-spk-cal', 'red-spk-cal', id FROM organizaciones WHERE codigo = 'spk-cal';
-- 1) el pipeline actual inserta sin tocar las columnas nuevas: queda tipo = 'demanda'
INSERT INTO calibraciones (red_id, periodo_mes, periodo_ano, estado) SELECT id, 11, 2026, 'pendiente_aprobacion' FROM redes WHERE codigo = 'red-spk-cal';
SELECT id, tipo, calibracion_base_id FROM calibraciones ORDER BY id;
-- 2) candidato de rugosidad que parte del candidato de demanda
INSERT INTO calibraciones (red_id, periodo_mes, periodo_ano, estado, tipo, calibracion_base_id, mae_antes, mae_despues, mae_reservados, pares_validados, pares_reservados)
SELECT red_id, periodo_mes, periodo_ano, 'pendiente_aprobacion', 'rugosidad', id, 0.212, 0.157, 0.171, 8, 4 FROM calibraciones WHERE tipo = 'demanda';
-- 3) una calibración de demanda con base: rechazada
INSERT INTO calibraciones (red_id, periodo_mes, periodo_ano, tipo, calibracion_base_id) SELECT red_id, 11, 2026, 'demanda', id FROM calibraciones WHERE tipo = 'rugosidad';
-- 4) tipo desconocido: rechazado
INSERT INTO calibraciones (red_id, periodo_mes, periodo_ano, tipo) SELECT id, 11, 2026, 'demanda_y_rugosidad' FROM redes WHERE codigo = 'red-spk-cal';
-- 5) grupos (cifras del spike 03, Net3 sintético) con el rol aquality_rls en el contexto de la organización
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', (SELECT id::text FROM organizaciones WHERE codigo = 'spk-cal'), true);
INSERT INTO calibracion_grupos_rugosidad (calibracion_id, red_id, grupo, criterio, n_tuberias, factor, identificable, sensibilidad_m)
SELECT c.id, c.red_id, g.grupo, g.criterio::jsonb, g.n, g.f, g.ident, g.sens
  FROM calibraciones c, (VALUES ('G1_pequenas', '{"diametro_max_pulg": 8.5}', 25, 0.731, true, 0.027),
                                ('G2_medianas', '{"diametro_min_pulg": 8.5, "diametro_max_pulg": 16.5}', 64, 0.935, true, 0.112),
                                ('G3_grandes', '{"diametro_min_pulg": 16.5, "excluye_desde_pulg": 90}', 25, 0.999, true, 0.707)) AS g(grupo, criterio, n, f, ident, sens)
 WHERE c.tipo = 'rugosidad';
SELECT grupo, n_tuberias, factor, identificable, sensibilidad_m FROM calibracion_grupos_rugosidad ORDER BY grupo;
COMMIT;
-- 6) otra organización no los ve
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
SELECT 'organización 1 ve grupos: ' || count(*) FROM calibracion_grupos_rugosidad;
COMMIT;
