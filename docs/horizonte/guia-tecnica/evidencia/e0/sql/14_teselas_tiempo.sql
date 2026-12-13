-- Spike E0.3: costo de generar la tesela en la base, como dueño y como aquality_rls (red 1, z=14)
\timing on
SELECT floor((ST_X(c) + 180) / 360 * 2^14)::int AS tx,
       floor((1 - ln(tan(radians(ST_Y(c))) + 1 / cos(radians(ST_Y(c)))) / pi()) / 2 * 2^14)::int AS ty
  FROM (SELECT ST_Centroid(ST_Collect(geom)) AS c FROM nodos WHERE red_id = 1) s \gset
SELECT length(mvt_red_nodos(14, :tx, :ty, '{"red": 1}')) AS bytes_nodos_dueno;
SELECT length(mvt_red_tuberias(14, :tx, :ty, '{"red": 1}')) AS bytes_tuberias_dueno;
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
SELECT length(mvt_red_nodos(14, :tx, :ty, '{"red": 1}')) AS bytes_nodos_rls;
SELECT length(mvt_red_tuberias(14, :tx, :ty, '{"red": 1}')) AS bytes_tuberias_rls;
ROLLBACK;
