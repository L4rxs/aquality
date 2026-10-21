-- Permite que distintas redes reutilicen IDs de enlaces EPANET.
-- importer.py hace upsert con ON CONFLICT (municipio_id, id).
BEGIN;

ALTER TABLE tuberias DROP CONSTRAINT IF EXISTS tuberias_pkey;
ALTER TABLE tuberias
    ADD CONSTRAINT tuberias_pkey PRIMARY KEY (municipio_id, id);

COMMIT;
