-- 016: constraint unico para idempotencia de simulaciones.
-- simulator.save_results_to_db() usa
--   ON CONFLICT (municipio_id, nodo_id, timestamp) DO NOTHING
-- pero la tabla no tenia ese constraint: cada INSERT fallaba con
-- "no unique constraint matching ON CONFLICT" (error silenciado en debug)
-- y las simulaciones guardaban 0 registros -> dashboards vacios pese a
-- simulaciones "exitosas". Sin este constraint el beat horario tampoco
-- poblara nunca resultados_simulacion.
--
-- Idempotente: no hace nada si ya existe un UNIQUE sobre esas columnas
-- (schema.sql ya lo trae en BDs frescas; re-ejecutar no debe fallar).
DO $$
BEGIN
    IF to_regclass('resultados_simulacion') IS NULL THEN
        RETURN;
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint c
        WHERE c.conrelid = 'resultados_simulacion'::regclass
          AND c.contype IN ('u', 'p')
          AND (
              SELECT array_agg(a.attname::text ORDER BY a.attname)
              FROM unnest(c.conkey) AS k(attnum)
              JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
          ) = ARRAY['municipio_id', 'nodo_id', 'timestamp']
    ) THEN
        ALTER TABLE resultados_simulacion
            ADD CONSTRAINT uq_resultados_municipio_nodo_ts
            UNIQUE (municipio_id, nodo_id, timestamp);
    END IF;
END $$;
