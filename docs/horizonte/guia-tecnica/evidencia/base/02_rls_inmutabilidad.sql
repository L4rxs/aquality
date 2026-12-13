-- Spike BASE 02: patrón RLS de 0017 e inmutabilidad de avales_reglas (0011).
-- Se ejecuta en la base de spike (no en producción). Todo dentro de transacciones con ROLLBACK.
-- Nota: TRUNCATE incluye revocaciones_aval porque tiene FK hacia avales_reglas.
\set ON_ERROR_STOP 0
\echo '== A. Tabla nueva con el patrón de 0017 (GRANT + ENABLE RLS + POLICY aq_aislamiento) =='
BEGIN;
CREATE TABLE spk_tabla_red (id serial PRIMARY KEY, red_id integer NOT NULL REFERENCES redes(id), valor text);
GRANT SELECT, INSERT, UPDATE, DELETE ON spk_tabla_red TO aquality_rls;
GRANT USAGE ON SEQUENCE spk_tabla_red_id_seq TO aquality_rls;
ALTER TABLE spk_tabla_red ENABLE ROW LEVEL SECURITY;
CREATE POLICY aq_aislamiento ON spk_tabla_red TO aquality_rls USING (red_id = ANY ((SELECT aq_redes_visibles())::integer[]));
INSERT INTO spk_tabla_red (red_id, valor) SELECT id, codigo FROM redes;
\echo 'A1 modo sistema (rol none): filas visibles'
SELECT count(*) FROM spk_tabla_red;
\echo 'A2 modo cerrado (rol aquality_rls, sin organizacion): filas visibles'
SELECT set_config('role','aquality_rls',true), set_config('app.organizacion_id','',true), set_config('app.usuario_id','',true) \gset
SELECT count(*) FROM spk_tabla_red;
\echo 'A3 modo organizacion=1: filas visibles'
SELECT set_config('app.organizacion_id','1',true) \gset
SELECT count(*) FROM spk_tabla_red;
\echo 'A4 modo organizacion=999 (inexistente): filas visibles'
SELECT set_config('app.organizacion_id','999',true) \gset
SELECT count(*) FROM spk_tabla_red;
ROLLBACK;

\echo '== B. Inmutabilidad de avales_reglas (disparador tr_avales_reglas_inmutable) =='
BEGIN;
INSERT INTO usuarios (rol_id, username, email, hashed_password, organizacion_id)
SELECT (SELECT min(id) FROM roles), 'spk_ing', 'spk@example.invalid', 'no-es-hash', 1;
INSERT INTO perfiles_profesionales (usuario_id, nombre_completo, profesion, matricula, matricula_expedida, consentimiento_en, finalidad_version, organizacion_id)
SELECT id, 'Spike', 'Ingeniería', 'SPK-0', current_date, now(), 'v1', 1 FROM usuarios WHERE username = 'spk_ing';
INSERT INTO avales_reglas (reglas_version, reglas, ingeniero_id, perfil_id, ingeniero, declaracion, organizacion_id)
SELECT 'R-spike', '{}'::jsonb, u.id, p.id, '{}'::jsonb, 'spike', 1
FROM usuarios u JOIN perfiles_profesionales p ON p.usuario_id = u.id WHERE u.username = 'spk_ing';
SELECT count(*) AS avales_insertados FROM avales_reglas;
SAVEPOINT s1;
\echo 'B1 UPDATE'
UPDATE avales_reglas SET declaracion = 'x';
ROLLBACK TO SAVEPOINT s1;
\echo 'B2 DELETE'
DELETE FROM avales_reglas;
ROLLBACK TO SAVEPOINT s1;
\echo 'B3 TRUNCATE (los disparadores FOR EACH ROW no se disparan)'
TRUNCATE avales_reglas, revocaciones_aval;
SELECT count(*) AS filas_tras_truncate FROM avales_reglas;
ROLLBACK;
