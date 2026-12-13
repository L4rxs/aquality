-- Esquema MÍNIMO que imita lo que la migración E3 necesita de Aquality (f9e802d):
-- organizaciones, usuarios, redes, rol aquality_rls y las funciones aq_org_actual()/aq_usuario_actual()
-- de alembic/versions/0016_organizaciones_rls.py (mismas firmas). NO es el esquema real.
CREATE TABLE organizaciones (id serial PRIMARY KEY, nombre text NOT NULL);
CREATE TABLE usuarios (id serial PRIMARY KEY, username text UNIQUE NOT NULL, rol text NOT NULL,
                       organizacion_id integer NOT NULL REFERENCES organizaciones(id));
CREATE TABLE redes (id serial PRIMARY KEY, organizacion_id integer NOT NULL REFERENCES organizaciones(id), nombre text);
CREATE FUNCTION aq_org_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.organizacion_id', true), '')::integer $$;
CREATE FUNCTION aq_usuario_actual() RETURNS integer LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT NULLIF(current_setting('app.usuario_id', true), '')::integer $$;
CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS;
INSERT INTO organizaciones (nombre) VALUES ('Org A'), ('Org B');
INSERT INTO usuarios (username, rol, organizacion_id) VALUES ('ing_a', 'ingeniero', 1), ('admin_a', 'admin', 1), ('ing_b', 'ingeniero', 2);
INSERT INTO redes (organizacion_id, nombre) VALUES (1, 'Red 9 sintética'), (2, 'Red B');
