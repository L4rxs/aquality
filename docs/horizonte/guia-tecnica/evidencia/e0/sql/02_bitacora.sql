-- Spike E0.2: bitácora inmutable y encadenada (revisiones 0021 y 0022)
\set VERBOSITY terse
\echo '== permisos de aquality_rls sobre bitacora_accesos (esperado: ar)'
SELECT grantee, string_agg(privilege_type, ',' ORDER BY privilege_type) FROM information_schema.role_table_grants
 WHERE table_name = 'bitacora_accesos' AND grantee = 'aquality_rls' GROUP BY grantee;
\echo '== el init vuelve a llamar aq_otorgar_rls(): los permisos no vuelven'
SELECT aq_otorgar_rls();
SELECT grantee, string_agg(privilege_type, ',' ORDER BY privilege_type) FROM information_schema.role_table_grants
 WHERE table_name = 'bitacora_accesos' AND grantee = 'aquality_rls' GROUP BY grantee;
\echo '== como aquality_rls (organización 1): INSERT funciona; UPDATE y DELETE fallan por permiso'
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
INSERT INTO bitacora_accesos (username, accion, detalle) VALUES ('spike_rls', 'spike_e0', '{"n": 1}') RETURNING id, organizacion_id, cadena_pos, left(hash_anterior, 12) AS ant, left(hash_fila, 12) AS fila;
COMMIT;
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
UPDATE bitacora_accesos SET accion = 'alterada' WHERE username = 'spike_rls';
ROLLBACK;
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
DELETE FROM bitacora_accesos WHERE username = 'spike_rls';
ROLLBACK;
\echo '== como dueño del esquema (modo sistema): el disparador rechaza UPDATE, DELETE y TRUNCATE'
UPDATE bitacora_accesos SET accion = 'alterada' WHERE username = 'spike_rls';
DELETE FROM bitacora_accesos WHERE username = 'spike_rls';
TRUNCATE bitacora_accesos;
\echo '== ON DELETE SET NULL de usuarios sigue funcionando (única excepción)'
INSERT INTO usuarios (username, email, hashed_password, nombre_completo, rol_id, activo, organizacion_id)
VALUES ('spike_borrable', 'spike_borrable@prueba.local', 'x', 'Spike E0', 4, true, 1) RETURNING id AS uid \gset
INSERT INTO bitacora_accesos (usuario_id, username, accion) VALUES (:uid, 'spike_borrable', 'spike_e0_fk');
DELETE FROM usuarios WHERE id = :uid;
SELECT usuario_id, username, accion FROM bitacora_accesos WHERE username = 'spike_borrable';
\echo '== cadena íntegra (esperado: 0 filas)'
SELECT count(*) AS filas, max(cadena_pos) AS ultima_pos FROM bitacora_accesos;
SELECT * FROM aq_verificar_bitacora();
\echo '== alteración con el disparador suspendido (dueño): la verificación la detecta'
BEGIN;
ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable;
UPDATE bitacora_accesos SET detalle = '{"n": 2}' WHERE username = 'spike_rls';
SELECT * FROM aq_verificar_bitacora();
ROLLBACK;
