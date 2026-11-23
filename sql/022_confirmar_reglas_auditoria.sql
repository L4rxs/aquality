-- =============================================================================
-- 022: Confirmación de los parámetros normativos pendientes (Semana 4)
-- =============================================================================
-- Los 7 parámetros que la migración 021 dejó SIN VALOR y en
-- 'pendiente_revision_ingeniero' pasan a 'confirmado' con los valores que el
-- equipo de ingeniería del proyecto aprobó para el piloto MinVivienda
-- (instrucción del 23-nov-2026). La procedencia queda en `nota`.
--
-- Solo actualiza reglas que sigan pendientes: si un ingeniero ya editó una
-- regla desde el panel "Reglas normativas", esta migración no la pisa.
-- Idempotente.
-- =============================================================================

UPDATE audit_rules AS r
SET valor_min           = v.valor_min,
    valor_max           = v.valor_max,
    estado_confirmacion = 'confirmado',
    nota                = v.nota,
    version             = r.version + 1,
    actualizado_en      = NOW()
FROM (VALUES
  ('V_MIN',               0.50::numeric, NULL::numeric,
   'Velocidad mínima 0,50 m/s en QMH, aprobada por ingeniería para el piloto (migración 022). Verificar contra la Res. 0330/2017 y la Res. 0799/2021 vigentes.'),
  ('V_MAX',               NULL,          3.00,
   'Velocidad máxima 3,00 m/s en QMH, aprobada por ingeniería para el piloto (migración 022). Verificar contra la Res. 0330/2017 y la Res. 0799/2021 vigentes.'),
  ('D_MIN',               75.0,          NULL,
   'Diámetro mínimo 75 mm (3") en red de distribución, aprobado por ingeniería para el piloto (migración 022). Se compara con el diámetro declarado en el .inp.'),
  ('INCENDIO_CAUDAL',     5.0,           NULL,
   'Caudal de incendio 5,0 L/s aplicado al nudo más desfavorable en QMH, aprobado por ingeniería para el piloto (migración 022).'),
  ('INCENDIO_P_RESIDUAL', 10.0,          NULL,
   'Presión residual mínima 10,0 mca en condición de incendio, aprobada por ingeniería para el piloto (migración 022).'),
  ('EDAD_AGUA_MAX',       NULL,          72.0,
   'Edad máxima del agua 72 h al final de la simulación extendida, aprobada por ingeniería para el piloto (migración 022).'),
  ('EMPALME_DELTA_MAX',   NULL,          2.0,
   'Caída máxima de 2,0 mca en usuarios existentes por el empalme, aprobada por ingeniería para el piloto (migración 022). Además, ningún usuario existente debe quedar bajo la presión mínima del Art. 61.')
) AS v(codigo, valor_min, valor_max, nota)
WHERE r.codigo = v.codigo
  AND r.estado_confirmacion = 'pendiente_revision_ingeniero';
