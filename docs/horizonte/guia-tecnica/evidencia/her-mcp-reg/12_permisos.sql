-- Permisos: lo que hace hoy src/scripts/migraciones.py:preparar_rls (L148-L160) en cada arranque,
-- más las dos líneas nuevas que propone la guía para REG.
SELECT aq_otorgar_rls();
-- NUEVO (E2/REG), junto al REVOKE de organizaciones que ya existe en preparar_rls (L157):
REVOKE UPDATE, DELETE, TRUNCATE ON registro_agente FROM aquality_rls;
REVOKE ALL ON registro_agente_cabeza FROM aquality_rls;
