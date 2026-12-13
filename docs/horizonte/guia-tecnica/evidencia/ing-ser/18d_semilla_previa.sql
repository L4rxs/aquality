-- Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
-- Fecha: 2026-12-13
-- Comando: psql -d aq -f semilla_previa.sql (lo aplica 18b_correr_alembic_e4.sh tras 0020)
-- Versiones: PostgreSQL 18.6 (postgis) / 18.7 (timescaledb-ha)
-- Origen en el spike: alembic_e4/semilla_previa.sql
-- Spike E4: datos sintéticos en el esquema de 0020 ANTES de las migraciones de E4
-- (dos organizaciones, una red cada una, 3 nodos por red, lecturas en telemetria_raw con un
-- duplicado y una fila sin tipo_sensor, para probar la copia de la migración).
\set ON_ERROR_STOP on
INSERT INTO organizaciones (id, codigo, nombre) VALUES (2, 'org-b', 'Organización B');
SELECT setval('organizaciones_id_seq', 2);
INSERT INTO redes (id, codigo, nombre, organizacion_id) VALUES (101, 'red-a', 'Red A', 1), (102, 'red-b', 'Red B', 2);
INSERT INTO nodos (red_id, id, tipo) SELECT r, 'N' || n, 'junction' FROM (VALUES (101), (102)) v(r), generate_series(1, 3) n;
INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato)
SELECT r, 'N1', ts, 'presion', 30 + random(), 'valido'
  FROM (VALUES (101), (102)) v(r),
       generate_series(now() - interval '2 days', now() - interval '1 hour', interval '5 minutes') ts;
-- duplicado exacto de un punto-instante y fila sin tipo (no se copian)
INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor, calidad_dato)
SELECT red_id, nodo_id, "timestamp", tipo_sensor, valor + 1, calidad_dato
  FROM telemetria_raw WHERE red_id = 101 ORDER BY "timestamp" LIMIT 1;
INSERT INTO telemetria_raw (red_id, nodo_id, "timestamp", tipo_sensor, valor) VALUES (101, 'N2', now(), NULL, 1);
SELECT count(*) AS filas_previas FROM telemetria_raw;
