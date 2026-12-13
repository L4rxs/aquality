-- {{MIG:E3:1}}_asistente — downgrade
DROP VIEW IF EXISTS ia_nube_estado;
DROP TABLE IF EXISTS ia_nube_activaciones;
DROP FUNCTION IF EXISTS aq_ia_nube_solo_insercion();
DROP TABLE IF EXISTS asistente_aprobaciones;
DROP FUNCTION IF EXISTS aq_asistente_aprobacion_inmutable();
DROP TABLE IF EXISTS asistente_ejecuciones;
DROP TABLE IF EXISTS asistente_conversaciones;
