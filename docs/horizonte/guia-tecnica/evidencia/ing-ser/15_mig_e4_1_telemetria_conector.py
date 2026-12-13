# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: alembic upgrade head (ver 18b_correr_alembic_e4.sh)
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: alembic_e4/alembic/versions/e401_telemetria_conector.py
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""E4 (F18): puntos de telemetría, registro de lotes de ingesta y cierre de alertas con motivo.

- ``puntos_telemetria``: cada punto que el conector del operador empuja (código acordado con
  el operador, p. ej. el nombre del tag) asociado a un nodo y un tipo de medida, con su unidad
  de origen y los límites de calidad (rango físico, salto máximo, periodo esperado). La RLS es
  la de las tablas por red (0016).
- ``telemetria_lotes``: un registro por lote recibido (cuenta de servicio, conteos de
  aceptadas / duplicadas / rechazadas, rango de tiempo y retraso). Alimenta la pantalla de
  estado de la ingesta. ``id_lote`` (opcional, del conector) hace idempotente el reenvío de un
  lote completo.
- ``alertas``: tipos ``ingesta_detenida`` y ``calidad_dato``; cierre con resultado y motivo
  (R-AUT-02.07). La restricción es NOT VALID: no se revisan las alertas atendidas antes.
- ``aq_permisos_rls`` (de E0.2): ``telemetria_lotes`` queda con SELECT e INSERT para
  ``aquality_rls`` (un lote recibido no se corrige ni se borra desde la API).

Revisión: {{MIG:E4:1}}_telemetria_conector  (en el spike: e401_telemetria_conector)
Anterior: la última revisión de E0–E3     (en el spike: 0025_vistas_bi, migraciones de E0 tomadas de su evidencia)
"""

from alembic import op

revision = "e401_telemetria_conector"
down_revision = "0025_vistas_bi"
branch_labels = None
depends_on = None

POLITICA_RED = "red_id = ANY ((SELECT aq_redes_visibles())::integer[])"
TIPOS_ALERTA = (
    "presion_baja presion_alta calidad edad_agua demanda_anomala rotura_probable desviacion_telemetria "
    "patron_atipico"
).split()
TIPOS_NUEVOS = ["ingesta_detenida", "calidad_dato"]


def _lista(valores: list[str]) -> str:
    return ", ".join(f"'{v}'" for v in valores)


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE puntos_telemetria (
            id SERIAL PRIMARY KEY,
            red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
            nodo_id VARCHAR(50) NOT NULL,
            tipo_sensor VARCHAR(20) NOT NULL,
            codigo VARCHAR(100) NOT NULL,
            unidad_origen VARCHAR(10) NOT NULL,
            rango_min NUMERIC(10,4),
            rango_max NUMERIC(10,4),
            salto_max NUMERIC(10,4),
            periodo_esperado_s INTEGER NOT NULL DEFAULT 300,
            activo BOOLEAN NOT NULL DEFAULT TRUE,
            creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_puntos_telemetria_nodo FOREIGN KEY (red_id, nodo_id)
                REFERENCES nodos(red_id, id) ON DELETE CASCADE,
            CONSTRAINT uq_puntos_telemetria_codigo UNIQUE (red_id, codigo),
            CONSTRAINT uq_puntos_telemetria_nodo_tipo UNIQUE (red_id, nodo_id, tipo_sensor),
            CONSTRAINT ck_puntos_telemetria_tipo CHECK (tipo_sensor IN ('presion', 'caudal', 'cloro')),
            CONSTRAINT ck_puntos_telemetria_unidad CHECK (unidad_origen IN ('mca', 'kPa', 'bar', 'psi', 'L/s', 'm3/h', 'mg/L')),
            CONSTRAINT ck_puntos_telemetria_periodo CHECK (periodo_esperado_s BETWEEN 1 AND 86400)
        );
        COMMENT ON TABLE puntos_telemetria IS
            'E4 (F18): puntos que empuja el conector del operador; codigo = identificador acordado (tag)';
        ALTER TABLE puntos_telemetria ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON puntos_telemetria TO aquality_rls USING ({POLITICA_RED});

        CREATE TABLE telemetria_lotes (
            id BIGSERIAL PRIMARY KEY,
            organizacion_id INTEGER NOT NULL REFERENCES organizaciones(id),
            red_id INTEGER NOT NULL REFERENCES redes(id) ON DELETE CASCADE,
            cuenta_servicio_id INTEGER REFERENCES cuentas_servicio(id) ON DELETE SET NULL,
            id_lote UUID,
            conector VARCHAR(100),
            recibido_en TIMESTAMPTZ NOT NULL DEFAULT now(),
            lecturas INTEGER NOT NULL,
            aceptadas INTEGER NOT NULL,
            duplicadas INTEGER NOT NULL,
            rechazadas INTEGER NOT NULL,
            marcadas INTEGER NOT NULL DEFAULT 0,
            ts_min TIMESTAMPTZ,
            ts_max TIMESTAMPTZ,
            retraso_max_s INTEGER,
            errores JSONB,
            CONSTRAINT uq_telemetria_lotes_id_lote UNIQUE (organizacion_id, id_lote)
        );
        COMMENT ON TABLE telemetria_lotes IS
            'E4 (F18): un registro por lote de ingesta (conteos, rango de tiempo y retraso)';
        CREATE INDEX idx_telemetria_lotes_red_recibido ON telemetria_lotes (red_id, recibido_en DESC);
        CREATE TRIGGER aq_completar_organizacion BEFORE INSERT ON telemetria_lotes
            FOR EACH ROW EXECUTE FUNCTION aq_completar_organizacion('red_id', 'redes', 'org');
        ALTER TABLE telemetria_lotes ENABLE ROW LEVEL SECURITY;
        CREATE POLICY aq_aislamiento ON telemetria_lotes TO aquality_rls
            USING (organizacion_id = (SELECT aq_org_actual())
                   AND red_id = ANY ((SELECT aq_redes_visibles())::integer[]));

        ALTER TABLE alertas DROP CONSTRAINT alertas_tipo_check;
        ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check
            CHECK (tipo IN ({_lista(TIPOS_ALERTA + TIPOS_NUEVOS)}));
        ALTER TABLE alertas
            ADD COLUMN cierre_resultado VARCHAR(20),
            ADD COLUMN cierre_motivo TEXT,
            ADD COLUMN cerrada_por_id INTEGER REFERENCES usuarios(id) ON DELETE RESTRICT;  -- SET NULL rompería el CHECK de cierre
        ALTER TABLE alertas ADD CONSTRAINT ck_alertas_cierre_resultado
            CHECK (cierre_resultado IN ('atendida', 'descartada', 'falsa_alarma'));
        -- R-AUT-02.07: toda alerta cerrada desde E4 lleva resultado, motivo y persona
        ALTER TABLE alertas ADD CONSTRAINT ck_alertas_cierre_con_motivo
            CHECK (atendida_en IS NULL
                   OR (cierre_resultado IS NOT NULL AND coalesce(length(btrim(cierre_motivo)), 0) >= 10
                       AND cerrada_por_id IS NOT NULL)) NOT VALID;

        INSERT INTO aq_permisos_rls (tabla, permisos, motivo) VALUES
            ('telemetria_lotes', '{{SELECT,INSERT}}', 'E4: registro de lotes de ingesta; no se corrige ni se borra');
    """)
    op.execute("SELECT aq_otorgar_rls()")


def downgrade() -> None:
    op.execute(f"""
        DELETE FROM aq_permisos_rls WHERE tabla = 'telemetria_lotes';
        ALTER TABLE alertas DROP CONSTRAINT ck_alertas_cierre_con_motivo;
        ALTER TABLE alertas DROP CONSTRAINT ck_alertas_cierre_resultado;
        ALTER TABLE alertas DROP COLUMN cerrada_por_id, DROP COLUMN cierre_motivo, DROP COLUMN cierre_resultado;
        ALTER TABLE alertas DROP CONSTRAINT alertas_tipo_check;
        ALTER TABLE alertas ADD CONSTRAINT alertas_tipo_check CHECK (tipo IN ({_lista(TIPOS_ALERTA)}));
        DROP TABLE telemetria_lotes;
        DROP TABLE puntos_telemetria;
    """)
