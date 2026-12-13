-- Spike E0.6: tabla cuentas_servicio (revisión 0024)
\set VERBOSITY terse
\echo '== alcance fuera de la lista: lo rechaza el CHECK'
INSERT INTO cuentas_servicio (nombre, alcances, token_sha256, token_prefijo, creada_por)
VALUES ('integracion-x', '{telemetria:borrar}', repeat('a', 64), 'aqs_xxxx', 1);
\echo '== hash que no es hexadecimal de 64: lo rechaza el CHECK'
INSERT INTO cuentas_servicio (nombre, alcances, token_sha256, token_prefijo, creada_por)
VALUES ('integracion-x', '{telemetria:escribir}', 'no-es-hash', 'aqs_xxxx', 1);
\echo '== alta válida: la organización la completa el disparador desde creada_por'
INSERT INTO cuentas_servicio (nombre, alcances, token_sha256, token_prefijo, creada_por)
VALUES ('scada-planta', '{telemetria:escribir}', repeat('b', 64), 'aqs_bbbb', 1)
RETURNING id, organizacion_id, alcances, revocada_en;
\echo '== nombre repetido entre cuentas vigentes de la misma organización: índice único'
INSERT INTO cuentas_servicio (nombre, alcances, token_sha256, token_prefijo, creada_por)
VALUES (' SCADA-planta ', '{telemetria:escribir}', repeat('c', 64), 'aqs_cccc', 1);
\echo '== cambiar alcances o el hash: lo rechaza el disparador'
UPDATE cuentas_servicio SET alcances = '{telemetria:escribir,herramientas:calcular}' WHERE nombre = 'scada-planta';
UPDATE cuentas_servicio SET token_sha256 = repeat('d', 64) WHERE nombre = 'scada-planta';
\echo '== último uso: permitido'
UPDATE cuentas_servicio SET ultimo_uso_en = now() WHERE nombre = 'scada-planta' RETURNING id, ultimo_uso_en IS NOT NULL AS usado;
\echo '== revocar sin motivo: CHECK; revocar bien: permitido; volver a revocar o borrar: rechazado'
UPDATE cuentas_servicio SET revocada_en = now(), revocada_por = 1 WHERE nombre = 'scada-planta';
UPDATE cuentas_servicio SET revocada_en = now(), revocada_por = 1, motivo_revocacion = 'rotación de credencial' WHERE nombre = 'scada-planta' RETURNING id, revocada_en IS NOT NULL AS revocada;
UPDATE cuentas_servicio SET revocada_en = now(), motivo_revocacion = 'otra vez' WHERE nombre = 'scada-planta';
DELETE FROM cuentas_servicio WHERE nombre = 'scada-planta';
\echo '== RLS: con otra organización fijada la cuenta no se ve; con la suya sí'
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '999', true);
SELECT count(*) AS visibles_org_999 FROM cuentas_servicio;
ROLLBACK;
BEGIN;
SELECT set_config('role', 'aquality_rls', true), set_config('app.organizacion_id', '1', true);
SELECT count(*) AS visibles_org_1 FROM cuentas_servicio;
DELETE FROM cuentas_servicio;
ROLLBACK;
\echo '== permisos de aquality_rls (esperado: INSERT,SELECT,UPDATE)'
SELECT string_agg(privilege_type, ',' ORDER BY privilege_type) FROM information_schema.role_table_grants
 WHERE table_name = 'cuentas_servicio' AND grantee = 'aquality_rls';
