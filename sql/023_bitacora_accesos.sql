-- =============================================================================
-- 023: Bitácora de accesos y acciones sensibles (F2, seguridad de acceso)
-- =============================================================================
-- Registra, con usuario, IP y fecha:
--   - inicios de sesión (correctos, fallidos y bloqueados por exceso de intentos),
--     cierres de sesión, renovaciones rechazadas y cambios de contraseña;
--   - acciones sensibles: aprobar una calibración, editar reglas normativas y
--     órdenes de telecontrol (solicitar, aprobar, rechazar).
-- Solo se inserta; la API no expone edición ni borrado.
-- Idempotente.
-- =============================================================================

CREATE TABLE IF NOT EXISTS bitacora_accesos (
    id          BIGSERIAL PRIMARY KEY,
    fecha       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    usuario_id  INTEGER      REFERENCES usuarios(id) ON DELETE SET NULL,
    -- Usuario tal como se escribió en el login (puede no existir)
    username    VARCHAR(150),
    ip          VARCHAR(64),
    accion      VARCHAR(60)  NOT NULL,
    exito       BOOLEAN      NOT NULL DEFAULT TRUE,
    recurso     VARCHAR(200),
    detalle     JSONB
);

CREATE INDEX IF NOT EXISTS idx_bitacora_accesos_fecha   ON bitacora_accesos (fecha DESC);
CREATE INDEX IF NOT EXISTS idx_bitacora_accesos_usuario ON bitacora_accesos (usuario_id, fecha DESC);
CREATE INDEX IF NOT EXISTS idx_bitacora_accesos_accion  ON bitacora_accesos (accion, fecha DESC);

COMMENT ON TABLE bitacora_accesos IS
    'F2: inicios de sesión y acciones sensibles (calibración, reglas, telecontrol) con usuario, IP y fecha';
