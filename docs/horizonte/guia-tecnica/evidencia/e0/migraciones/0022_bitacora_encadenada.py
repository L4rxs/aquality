# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E0.2 (opcional, preparación de REG): ``bitacora_accesos`` encadenada por hash SHA-256.

- ``cadena_pos`` (orden de la cadena, único), ``hash_anterior`` y ``hash_fila``
  (SHA-256 en hexadecimal, 64 caracteres). La primera fila enlaza con 64 ceros.
- ``aq_hash_bitacora(...)``: SHA-256 de ``hash_anterior || '|' ||`` un JSON canónico de
  la fila (``id``, ``fecha`` en UTC con microsegundos, ``username``, ``ip``, ``accion``,
  ``exito``, ``recurso``, ``detalle``, ``organizacion_id``). ``usuario_id`` no entra:
  el ``ON DELETE SET NULL`` de ``usuarios`` lo puede poner en NULL (revisión 0021) y
  ``username`` ya identifica a la persona.
- Disparador ``tr_bitacora_accesos_cadena`` (BEFORE INSERT, después de
  ``aq_completar_organizacion`` por orden alfabético): toma un candado de transacción
  (``pg_advisory_xact_lock``) para que dos inserciones no enlacen con la misma fila.
- ``aq_verificar_bitacora()``: devuelve las filas cuyo enlace o hash no cuadra (vacía
  = cadena íntegra).
- Las filas anteriores se encadenan en orden de ``id``.

``downgrade()`` quita columnas, funciones y disparador.
"""

from __future__ import annotations

from alembic import op

revision = "0022_bitacora_encadenada"
down_revision = "0021_bitacora_inmutable"
branch_labels = None
depends_on = None

SQL = """
ALTER TABLE bitacora_accesos
    ADD COLUMN cadena_pos BIGINT,
    ADD COLUMN hash_anterior CHAR(64),
    ADD COLUMN hash_fila CHAR(64);

CREATE FUNCTION aq_hash_bitacora(
    p_hash_anterior text, p_id bigint, p_fecha timestamptz, p_username text, p_ip text, p_accion text,
    p_exito boolean, p_recurso text, p_detalle jsonb, p_organizacion_id integer
) RETURNS char(64) LANGUAGE sql STABLE PARALLEL SAFE AS $$
    SELECT encode(sha256(convert_to(
        p_hash_anterior || '|' || jsonb_build_object(
            'id', p_id,
            'fecha', to_char(p_fecha AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
            'username', p_username,
            'ip', p_ip,
            'accion', p_accion,
            'exito', p_exito,
            'recurso', p_recurso,
            'detalle', p_detalle,
            'organizacion_id', p_organizacion_id
        )::text, 'UTF8')), 'hex')
$$;
COMMENT ON FUNCTION aq_hash_bitacora(text, bigint, timestamptz, text, text, text, boolean, text, jsonb, integer) IS
    'E0.2: SHA-256 de una fila de bitacora_accesos encadenada con la anterior (sin usuario_id)';

-- Filas anteriores: se encadenan en orden de id (el disparador de inmutabilidad se
-- suspende solo dentro de esta transacción de migración)
ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable;
DO $$
DECLARE
    b record;
    previo char(64) := repeat('0', 64);
    pos bigint := 0;
BEGIN
    FOR b IN SELECT * FROM bitacora_accesos ORDER BY id LOOP
        pos := pos + 1;
        UPDATE bitacora_accesos
           SET cadena_pos = pos, hash_anterior = previo,
               hash_fila = aq_hash_bitacora(previo, b.id, b.fecha, b.username, b.ip, b.accion, b.exito,
                                            b.recurso, b.detalle, b.organizacion_id)
         WHERE id = b.id
        RETURNING hash_fila INTO previo;
    END LOOP;
END $$;
ALTER TABLE bitacora_accesos ENABLE TRIGGER tr_bitacora_accesos_inmutable;

ALTER TABLE bitacora_accesos
    ALTER COLUMN cadena_pos SET NOT NULL,
    ALTER COLUMN hash_anterior SET NOT NULL,
    ALTER COLUMN hash_fila SET NOT NULL;
CREATE UNIQUE INDEX uq_bitacora_accesos_cadena ON bitacora_accesos (cadena_pos);

-- SECURITY DEFINER: la última fila de la cadena puede ser de otra organización (RLS)
CREATE FUNCTION bitacora_accesos_encadenar() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path = public, pg_temp AS $$
DECLARE
    ult record;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtext('aq_bitacora_accesos_cadena'));
    SELECT cadena_pos, hash_fila INTO ult FROM bitacora_accesos ORDER BY cadena_pos DESC LIMIT 1;
    NEW.cadena_pos := COALESCE(ult.cadena_pos, 0) + 1;
    NEW.hash_anterior := COALESCE(ult.hash_fila, repeat('0', 64));
    NEW.hash_fila := aq_hash_bitacora(NEW.hash_anterior, NEW.id, NEW.fecha, NEW.username, NEW.ip, NEW.accion,
                                      NEW.exito, NEW.recurso, NEW.detalle, NEW.organizacion_id);
    RETURN NEW;
END $$;
CREATE TRIGGER tr_bitacora_accesos_cadena
    BEFORE INSERT ON bitacora_accesos
    FOR EACH ROW EXECUTE FUNCTION bitacora_accesos_encadenar();

CREATE FUNCTION aq_verificar_bitacora() RETURNS TABLE (cadena_pos bigint, id bigint, problema text)
    LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
    SELECT v.cadena_pos, v.id,
           CASE WHEN v.hash_anterior <> COALESCE(v.previo, repeat('0', 64)) THEN 'enlace roto'
                ELSE 'hash alterado' END
      FROM (
        SELECT b.cadena_pos, b.id, b.hash_anterior, b.hash_fila,
               lag(b.hash_fila) OVER (ORDER BY b.cadena_pos) AS previo,
               aq_hash_bitacora(b.hash_anterior, b.id, b.fecha, b.username, b.ip, b.accion, b.exito,
                                b.recurso, b.detalle, b.organizacion_id) AS calculado
          FROM bitacora_accesos b
      ) v
     WHERE v.hash_anterior <> COALESCE(v.previo, repeat('0', 64)) OR v.hash_fila <> v.calculado
     ORDER BY v.cadena_pos
$$;
REVOKE ALL ON FUNCTION aq_verificar_bitacora() FROM PUBLIC;
COMMENT ON FUNCTION aq_verificar_bitacora() IS
    'E0.2: filas de bitacora_accesos cuyo enlace o hash no cuadra (vacía = cadena íntegra)';
COMMENT ON COLUMN bitacora_accesos.hash_fila IS 'E0.2: SHA-256 (hex) de hash_anterior y la fila (aq_hash_bitacora)';
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    op.execute("""
        DROP FUNCTION aq_verificar_bitacora();
        DROP TRIGGER tr_bitacora_accesos_cadena ON bitacora_accesos;
        DROP FUNCTION bitacora_accesos_encadenar();
        DROP INDEX uq_bitacora_accesos_cadena;
        ALTER TABLE bitacora_accesos DROP COLUMN hash_fila, DROP COLUMN hash_anterior, DROP COLUMN cadena_pos;
        DROP FUNCTION aq_hash_bitacora(text, bigint, timestamptz, text, text, text, boolean, text, jsonb, integer);
    """)
