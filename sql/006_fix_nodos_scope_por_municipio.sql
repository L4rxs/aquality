-- =============================================================================
-- Ajuste de integridad: nodos por municipio (evita colisiones entre municipios)
-- =============================================================================

BEGIN;

-- 1) Remover FKs antiguas que apuntan solo a nodos(id)
ALTER TABLE IF EXISTS tuberias DROP CONSTRAINT IF EXISTS tuberias_nodo_inicio_fkey;
ALTER TABLE IF EXISTS tuberias DROP CONSTRAINT IF EXISTS tuberias_nodo_fin_fkey;
ALTER TABLE IF EXISTS resultados_simulacion DROP CONSTRAINT IF EXISTS resultados_simulacion_nodo_id_fkey;
ALTER TABLE IF EXISTS resultados_calidad DROP CONSTRAINT IF EXISTS resultados_calidad_nodo_id_fkey;

-- 2) Cambiar PK de nodos a alcance por municipio
ALTER TABLE IF EXISTS nodos DROP CONSTRAINT IF EXISTS nodos_pkey;
ALTER TABLE IF EXISTS nodos ADD CONSTRAINT nodos_pkey PRIMARY KEY (municipio_id, id);
CREATE INDEX IF NOT EXISTS idx_nodos_id ON nodos(id);

-- 3) Crear FKs compuestas municipio+nodo en resultados.
-- Nota: tuberias puede contener enlaces intermunicipales en algunos modelos,
-- por eso no se fuerza FK compuesta (municipio_id, nodo_inicio/nodo_fin).
ALTER TABLE IF EXISTS resultados_simulacion
    ADD CONSTRAINT resultados_simulacion_nodo_id_fkey
    FOREIGN KEY (municipio_id, nodo_id)
    REFERENCES nodos(municipio_id, id) ON DELETE CASCADE NOT VALID;

ALTER TABLE IF EXISTS resultados_calidad
    ADD CONSTRAINT resultados_calidad_nodo_id_fkey
    FOREIGN KEY (municipio_id, nodo_id)
    REFERENCES nodos(municipio_id, id) ON DELETE CASCADE NOT VALID;

-- 4) Corregir vista para evitar cruces entre municipios con mismo nodo_id
CREATE OR REPLACE VIEW vista_ultimos_resultados AS
SELECT DISTINCT ON (r.nodo_id, r.municipio_id)
    r.id,
    r.municipio_id,
    r.nodo_id,
    r.timestamp,
    r.presion,
    r.demanda,
    r.calidad,
    r.edad_agua,
    n.tipo AS nodo_tipo,
    n.elevacion,
    n.geom
FROM resultados_simulacion r
JOIN nodos n ON n.id = r.nodo_id AND n.municipio_id = r.municipio_id
ORDER BY r.nodo_id, r.municipio_id, r.timestamp DESC;

COMMIT;
