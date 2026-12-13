-- Spike E0.3: la misma tesela forjada (?org=B) leída como dueño (lo que hace Martin hoy)
-- y como aquality_rls con la organización A fijada (lo que haría la API).
\set VERBOSITY terse
INSERT INTO organizaciones (codigo, nombre) VALUES ('spike_b', 'Organización B (spike)') RETURNING id AS org_b \gset
INSERT INTO redes (codigo, nombre, organizacion_id) VALUES ('spike_red_b', 'Red B', :org_b) RETURNING id AS red_b \gset
INSERT INTO nodos (id, red_id, tipo, geom) VALUES ('B-T1', :red_b, 'tank', ST_SetSRID(ST_MakePoint(-75.8800, 8.7500), 4326));
-- tesela z=14 que contiene el punto
SELECT floor((-75.88 + 180) / 360 * 2^14)::int AS tx,
       floor((1 - ln(tan(radians(8.75)) + 1 / cos(radians(8.75))) / pi()) / 2 * 2^14)::int AS ty \gset
\echo '== como dueño (rol de conexión de Martin hoy), usuario de la org 1 pide ?org=B'
SELECT current_user, :org_b AS org_b, length(mvt_red_nodos(14, :tx, :ty, json_build_object('org', :org_b))) AS bytes_tesela;
\echo '== como aquality_rls con app.organizacion_id = 1 (la API con la RLS de la petición)'
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
SELECT current_user, length(mvt_red_nodos(14, :tx, :ty, json_build_object('org', :org_b))) AS bytes_tesela_forjada;
SELECT length(mvt_red_nodos(14, :tx, :ty, json_build_object('red', :red_b))) AS bytes_tesela_forjada_por_red;
ROLLBACK;
\echo '== control: como aquality_rls con la org B, la tesela sí trae el nodo'
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', :'org_b', true);
SELECT length(mvt_red_nodos(14, :tx, :ty, json_build_object('org', :org_b))) AS bytes_tesela_propia;
ROLLBACK;
-- limpieza
DELETE FROM nodos WHERE red_id = :red_b; DELETE FROM redes WHERE id = :red_b; DELETE FROM organizaciones WHERE id = :org_b;
