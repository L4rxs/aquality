-- 016: constraint unico para idempotencia de simulaciones.
-- simulator.save_results_to_db() usa
--   ON CONFLICT (municipio_id, nodo_id, timestamp) DO NOTHING
-- pero la tabla no tenia ese constraint: cada INSERT fallaba con
-- "no unique constraint matching ON CONFLICT" (error silenciado en debug)
-- y las simulaciones guardaban 0 registros -> dashboards vacios pese a
-- simulaciones "exitosas". Sin este constraint el beat horario tampoco
-- poblara nunca resultados_simulacion.
ALTER TABLE IF EXISTS resultados_simulacion
    ADD CONSTRAINT uq_resultados_municipio_nodo_ts
    UNIQUE (municipio_id, nodo_id, timestamp);
