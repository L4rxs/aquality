# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: repositorio de modelos, identificadores visibles y versión del modelo en N2.

- ``modelos_version``: cada versión del modelo de una red (SHA-256 del ``.inp``,
  versión padre, origen, quién la aprobó, métricas y fecha). El archivo vive en
  el almacén de objetos con la clave ``modelos/<sha256>.inp``
  (``api.services.modelos``). El historial no se modifica (disparador); sí se
  borra en cascada con su red.
- ``municipios.modelo_version_id``: la versión activa. Promover un modelo es
  cambiar este puntero en una transacción con la fila de la red bloqueada
  (``ModelStore.promover``): la promoción es atómica y dos promociones
  concurrentes desde la misma base no pueden ganar las dos.
- ``calibraciones.modelo_version_id`` (versión que produjo la aprobación),
  ``mediciones_campo.modelo_version_id`` (versión activa cuando se comparó la
  medición) y ``confianza_nodo.modelo_version_id``: N2 y N3 solo cuentan para la
  versión activa; recargar o reemplazar una red los invalida.
- ``audit_runs.id_visible`` (``AUD-…``) y ``reportes_generados.id_visible``
  (``REP-…``): identificador **no secuencial** que va en el PDF, el nombre del
  archivo y la descarga. El ``id`` serial queda solo como clave interna: tras
  restaurar un respaldo, un número ya entregado no se reutiliza en un
  documento distinto (hallazgo de la verificación de F4).
- ``audit_runs.modelo_version_id``: versión del modelo operativo con que se
  acopló la auditoría.

La migración de los **datos** (los ``red_activa.inp`` actuales como primera
versión de cada red, sin cambiar su hash, y los PDF y archivos de los
volúmenes al almacén) la hace ``scripts.inicializar_plataforma`` en cada
arranque (``api.services.migracion_almacen``), porque necesita el almacén de
objetos y no solo la base.

Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0012_repositorio_modelos"
down_revision = "0011_aval_reglas"
branch_labels = None
depends_on = None

SQL = """
CREATE TABLE modelos_version (
    id BIGSERIAL PRIMARY KEY,
    red_id INTEGER NOT NULL REFERENCES municipios(id) ON DELETE CASCADE,
    -- Número de versión dentro de la red (1, 2, 3…); el id es global
    numero INTEGER NOT NULL CHECK (numero >= 1),
    sha256 CHAR(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    padre_id BIGINT REFERENCES modelos_version(id) ON DELETE SET NULL,
    origen VARCHAR(20) NOT NULL CHECK (origen IN ('importacion', 'reemplazo', 'calibracion', 'migracion')),
    aprobado_por INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    calibracion_id INTEGER REFERENCES calibraciones(id) ON DELETE SET NULL,
    metricas JSONB NOT NULL DEFAULT '{}'::jsonb,
    clave_objeto TEXT NOT NULL,
    tamano_bytes BIGINT NOT NULL CHECK (tamano_bytes >= 0),
    creado_en TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_modelos_version_red_numero UNIQUE (red_id, numero)
);
CREATE INDEX ix_modelos_version_red ON modelos_version (red_id, id DESC);
CREATE INDEX ix_modelos_version_sha ON modelos_version (sha256);
COMMENT ON TABLE modelos_version IS
    'F11: versiones del modelo .inp de cada red (archivo en el almacén de objetos: modelos/<sha256>.inp)';

CREATE FUNCTION modelos_version_inmutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.sha256 IS DISTINCT FROM OLD.sha256 OR NEW.red_id IS DISTINCT FROM OLD.red_id
       OR NEW.numero IS DISTINCT FROM OLD.numero
       OR NEW.origen IS DISTINCT FROM OLD.origen OR NEW.clave_objeto IS DISTINCT FROM OLD.clave_objeto
       OR NEW.creado_en IS DISTINCT FROM OLD.creado_en OR NEW.metricas IS DISTINCT FROM OLD.metricas
       OR NEW.tamano_bytes IS DISTINCT FROM OLD.tamano_bytes THEN
        RAISE EXCEPTION 'modelo_version_inmutable: una versión del modelo no se modifica'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
-- Solo se permiten los SET NULL de las claves foráneas (padre, aprobador o calibración borrados)
CREATE TRIGGER tr_modelos_version_inmutable BEFORE UPDATE ON modelos_version
    FOR EACH ROW EXECUTE FUNCTION modelos_version_inmutable();

ALTER TABLE municipios
    ADD COLUMN modelo_version_id BIGINT REFERENCES modelos_version(id) ON DELETE SET NULL;
COMMENT ON COLUMN municipios.modelo_version_id IS 'F11: versión activa del modelo de la red';

ALTER TABLE calibraciones
    ADD COLUMN modelo_version_id BIGINT REFERENCES modelos_version(id) ON DELETE SET NULL;
COMMENT ON COLUMN calibraciones.modelo_version_id IS 'F11: versión del modelo que produjo la aprobación';

ALTER TABLE mediciones_campo ADD COLUMN modelo_version_id BIGINT;
ALTER TABLE mediciones_campo ADD CONSTRAINT fk_mediciones_campo_modelo_version
    FOREIGN KEY (modelo_version_id) REFERENCES modelos_version(id) ON DELETE SET NULL;
COMMENT ON COLUMN mediciones_campo.modelo_version_id IS
    'F11: versión activa del modelo cuando se comparó la medición (N3 solo cuenta para esa versión)';

ALTER TABLE confianza_nodo ADD COLUMN modelo_version_id BIGINT;
COMMENT ON COLUMN confianza_nodo.modelo_version_id IS 'F11: versión del modelo con que se calculó el nivel';

ALTER TABLE audit_runs
    ADD COLUMN id_visible VARCHAR(20) NOT NULL
        DEFAULT ('AUD-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 12))),
    ADD COLUMN modelo_version_id BIGINT REFERENCES modelos_version(id) ON DELETE SET NULL;
ALTER TABLE audit_runs ADD CONSTRAINT uq_audit_runs_id_visible UNIQUE (id_visible);
COMMENT ON COLUMN audit_runs.id_visible IS
    'F11: identificador no secuencial del dictamen (PDF, archivo y descarga); id queda como clave interna';

ALTER TABLE reportes_generados
    ADD COLUMN id_visible VARCHAR(20) NOT NULL
        DEFAULT ('REP-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 12)));
ALTER TABLE reportes_generados ADD CONSTRAINT uq_reportes_generados_id_visible UNIQUE (id_visible);
COMMENT ON COLUMN reportes_generados.id_visible IS
    'F11: identificador no secuencial del reporte (PDF, archivo y descarga); id queda como clave interna';
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
