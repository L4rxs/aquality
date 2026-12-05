# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27: tipo de fuente de cada regla, reglas por población y por zona, y datos del proyecto.

Revisión del 5-dic-2026: la plataforma trataba como "norma" valores que la
Res. 0330 de 2017 no fija. Desde aquí:

- ``audit_rules.tipo_fuente``: ``normativa`` (con artículo), ``criterio_tecnico``
  o ``criterio_operativo`` (con justificación). Solo una regla normativa de
  diseño puede producir RECHAZADO (el motor lo impone en un solo sitio).
- ``texto_citado`` y ``texto_literal_cotejado``: mientras el texto literal de
  la norma no se coteje (``docs/normativa/RES_0330_2017_extractos.md``), la
  cita es la precisión del usuario y la marca queda en FALSE.
- ``zona``, ``altitud_min_m``/``altitud_max_m``: reglas por zona (urbana o
  rural; residencial; unifamiliar o densa) y por altitud (dotación).
- ``tolerancias``: bandas por área de los arts. 61 y 62
  (``{"direccion", "medida", "bandas": [{"limite", "fraccion_max"}]}``).
- Reglas nuevas: diámetro mínimo rural, caudal de incendio por población,
  hidrantes en uso simultáneo (art. 70), diámetro del hidrante (art. 72, sin
  valor e inactiva hasta tener el texto), dotación (art. 43), K1/K2 (art. 47 par. 2),
  pérdidas (art. 44) y velocidad de lavado (art. 92A, de operación).
- ``audit_findings.tipo_fuente``: el de la regla de cada hallazgo.
- ``audit_projects``: zona (urbana/rural), tipo de zona, distancia entre
  hidrantes que fija el cuerpo de bomberos para zonas no residenciales, y los
  valores de diseño que declara el proyecto (dotación, K1, K2, pérdidas,
  altitud). Todos opcionales: los proyectos anteriores siguen auditándose.

Cada regla cambiada sube su ``version``. Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0007_reglas_tipo_fuente"
down_revision = "0006_importacion_asincrona"
branch_labels = None
depends_on = None

PRECISION = "Precisión del usuario (5-dic-2026), pendiente de cotejo con el texto literal: "
SIN_VELOCIDAD = (
    "La Res. 0330 no fija velocidades de diseño en la red de distribución (precisión del usuario, 5-dic-2026). "
    "Valor aprobado por ingeniería: solo produce observaciones."
)

SQL = rf"""
ALTER TABLE audit_rules
    ADD COLUMN tipo_fuente VARCHAR(20) NOT NULL DEFAULT 'criterio_tecnico'
        CHECK (tipo_fuente IN ('normativa', 'criterio_tecnico', 'criterio_operativo')),
    ADD COLUMN texto_citado TEXT,
    ADD COLUMN texto_literal_cotejado BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN justificacion TEXT,
    ADD COLUMN zona VARCHAR(20)
        CHECK (zona IS NULL OR zona IN ('urbana', 'rural', 'residencial', 'unifamiliar', 'densa')),
    ADD COLUMN altitud_min_m NUMERIC(8,2),
    ADD COLUMN altitud_max_m NUMERIC(8,2),
    ADD COLUMN tolerancias JSONB;

COMMENT ON COLUMN audit_rules.tipo_fuente IS
    'F27: normativa (con artículo; puede rechazar) / criterio_tecnico / criterio_operativo (justificación; solo observa)';
COMMENT ON COLUMN audit_rules.texto_literal_cotejado IS
    'F27: TRUE cuando el valor se cotejó con el texto literal de docs/normativa/RES_0330_2017_extractos.md';
COMMENT ON COLUMN audit_rules.tolerancias IS
    'F27: bandas por área (arts. 61 y 62): {{direccion, medida, bandas:[{{limite, fraccion_max}}]}}';

ALTER TABLE audit_rules DROP CONSTRAINT audit_rules_escenario_check;
ALTER TABLE audit_rules ADD CONSTRAINT audit_rules_escenario_check CHECK (escenario IN
    ('estatico', 'qmh', 'eps72', 'incendio', 'empalme', 'diseno', 'operacion', 'declarado', 'lavado'));

-- ── Reglas existentes ─────────────────────────────────────────────
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 61',
       texto_citado = '{PRECISION}presión mínima 10/15 mca, con tolerancias por área (hasta el 10 % con ≥ 8/12 y hasta el 5 % con ≥ 5/10).',
       tolerancias = '{{"direccion": "min", "medida": "area_longitud",
                        "bandas": [{{"limite": 10, "fraccion_max": 0.10}}, {{"limite": 8, "fraccion_max": 0.05}},
                                   {{"limite": 5, "fraccion_max": 0.0}}]}}'::jsonb,
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'P_MIN_DIN_HASTA_12500';
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 61',
       texto_citado = '{PRECISION}presión mínima 10/15 mca, con tolerancias por área (hasta el 10 % con ≥ 8/12 y hasta el 5 % con ≥ 5/10).',
       tolerancias = '{{"direccion": "min", "medida": "area_longitud",
                        "bandas": [{{"limite": 15, "fraccion_max": 0.10}}, {{"limite": 12, "fraccion_max": 0.05}},
                                   {{"limite": 10, "fraccion_max": 0.0}}]}}'::jsonb,
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'P_MIN_DIN_MAS_12500';
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 62 (mod. Res. 0799/2021)',
       norma_referencia = 'Res. 0330 de 2017 (MVCT), mod. Res. 0799 de 2021',
       texto_citado = '{PRECISION}50 mca, con 10 % hasta 55 y 5 % hasta 60.',
       tolerancias = '{{"direccion": "max", "medida": "area_longitud",
                        "bandas": [{{"limite": 50, "fraccion_max": 0.10}}, {{"limite": 55, "fraccion_max": 0.05}},
                                   {{"limite": 60, "fraccion_max": 0.0}}]}}'::jsonb,
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'P_MAX_EST';
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico', articulo = NULL,
       norma_referencia = 'Criterio técnico de diseño', justificacion = '{SIN_VELOCIDAD}',
       version = version + 1, actualizado_en = NOW()
 WHERE codigo IN ('V_MIN', 'V_MAX');
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 63 (mod. Res. 0799/2021)', zona = 'urbana',
       nombre = 'Diámetro interno mínimo en red de distribución (zona urbana)',
       norma_referencia = 'Res. 0330 de 2017 (MVCT), mod. Res. 0799 de 2021',
       texto_citado = 'Decisión del plan (5-dic-2026): 75 mm urbano y 50 mm rural. Sin texto literal ni precisión.',
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'D_MIN';
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 70', poblacion_max = 12500,
       nombre = 'Caudal de incendio por hidrante (población ≤ 12.500 hab.)',
       norma_referencia = 'Res. 0330 de 2017 (MVCT)',
       texto_citado = '{PRECISION}el caudal de hidrantes está en el art. 70, por población del municipio y tipo de zona. '
                      'Cifras (5 / 10 L/s) de la decisión del plan, sin cotejar.',
       nota = 'F27: el caudal depende de la población (5 L/s hasta 12.500 hab., 10 L/s por encima). '
              'Reemplaza el valor único de la migración 022.',
       aviso_revision = NULL, version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'INCENDIO_CAUDAL';
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico', articulo = NULL, norma_referencia = 'Criterio técnico de diseño',
       justificacion = 'La Res. 0330 no fija la presión residual en incendio (precisión del usuario, 5-dic-2026): solo observación.',
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'INCENDIO_P_RESIDUAL';
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico',
       justificacion = 'Criterio de calidad del prestador; la norma no fija una edad máxima del agua: solo observación.'
 WHERE codigo = 'EDAD_AGUA_MAX';
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico',
       justificacion = 'Criterio de interventoría (continuidad de 72 h con el nivel mínimo declarado): solo observación.'
 WHERE codigo = 'CONTINUIDAD_TANQUES';
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico',
       justificacion = 'Criterio de interventoría. La protección normativa es que ningún usuario existente quede bajo la '
                       'presión mínima del art. 61 por el proyecto (eso sí rechaza).'
 WHERE codigo = 'EMPALME_DELTA_MAX';
UPDATE audit_rules SET tipo_fuente = 'criterio_operativo',
       justificacion = 'Criterio de operación del prestador (escenarios y telecontrol); no se evalúa en la auditoría de proyectos.'
 WHERE codigo IN ('CAIDA_CRITICA_OPERACION', 'CAIDA_RIESGO_TELECONTROL');
UPDATE audit_rules SET tipo_fuente = 'criterio_tecnico',
       justificacion = 'Criterio técnico de calibración (validación de campo); no se evalúa en la auditoría de proyectos.'
 WHERE codigo IN ('VALIDACION_DELTA_ADVERTENCIA', 'VALIDACION_DELTA_ALARMA');
UPDATE audit_rules SET tipo_fuente = 'normativa', articulo = 'Art. 71', zona = 'residencial',
       nombre = 'Distancia máxima entre hidrantes (zona residencial)', estado_confirmacion = 'confirmado',
       texto_citado = '{PRECISION}distancia de 300 m solo en zona residencial (art. 71). En zona comercial, pública o '
                      'industrial manda el valor del cuerpo de bomberos o del prestador, declarado en el proyecto.',
       version = version + 1, actualizado_en = NOW()
 WHERE codigo = 'HIDRANTE_DIST_MAX';

-- ── Reglas nuevas ─────────────────────────────────────────────────
INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario, valor_min, valor_max,
                         unidad, poblacion_min, poblacion_max, estado_confirmacion, nota, tipo_fuente,
                         texto_citado, zona, altitud_min_m, altitud_max_m) VALUES
('D_MIN_RURAL', 'Diámetro interno mínimo en red de distribución (zona rural)',
 'Res. 0330 de 2017 (MVCT), mod. Res. 0799 de 2021', 'Art. 63 (mod. Res. 0799/2021)', 'diametro', 'diseno',
 50, NULL, 'mm', NULL, NULL, 'confirmado', NULL, 'normativa',
 'Decisión del plan (5-dic-2026): 75 mm urbano y 50 mm rural. Sin texto literal ni precisión.', 'rural', NULL, NULL),
('INCENDIO_CAUDAL_MAS_12500', 'Caudal de incendio por hidrante (población > 12.500 hab.)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'caudal_incendio', 'incendio', 10, NULL, 'L/s', 12501, NULL,
 'confirmado', NULL, 'normativa',
 '{PRECISION}el caudal de hidrantes está en el art. 70, por población del municipio y tipo de zona. '
 'Cifras (5 / 10 L/s) de la decisión del plan, sin cotejar.', NULL, NULL, NULL),
('HIDR_SIMUL_HASTA_12500', 'Hidrantes en uso simultáneo (población < 12.500 hab.)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'hidrantes_simultaneos', 'incendio', 1, NULL, 'hidrantes', NULL, 12499,
 'confirmado', NULL, 'normativa', '{PRECISION}menos de 12.500 → 1.', NULL, NULL, NULL),
('HIDR_SIMUL_12500_60000_DENSA', 'Hidrantes en uso simultáneo (12.500–60.000 hab., zona densa o comercial)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'hidrantes_simultaneos', 'incendio', 3, NULL, 'hidrantes', 12500, 60000,
 'confirmado', NULL, 'normativa', '{PRECISION}12.500–60.000 → 3 en zonas densas o comerciales y 1 en unifamiliares.',
 'densa', NULL, NULL),
('HIDR_SIMUL_12500_60000_UNIF', 'Hidrantes en uso simultáneo (12.500–60.000 hab., zona unifamiliar)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'hidrantes_simultaneos', 'incendio', 1, NULL, 'hidrantes', 12500, 60000,
 'confirmado', NULL, 'normativa', '{PRECISION}12.500–60.000 → 3 en zonas densas o comerciales y 1 en unifamiliares.',
 'unifamiliar', NULL, NULL),
('HIDR_SIMUL_MAS_60000_DENSA', 'Hidrantes en uso simultáneo (> 60.000 hab., zona densa o comercial)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'hidrantes_simultaneos', 'incendio', 3, NULL, 'hidrantes', 60001, NULL,
 'confirmado', NULL, 'normativa', '{PRECISION}más de 60.000 → 3 y 2.', 'densa', NULL, NULL),
('HIDR_SIMUL_MAS_60000_UNIF', 'Hidrantes en uso simultáneo (> 60.000 hab., zona unifamiliar)',
 'Res. 0330 de 2017 (MVCT)', 'Art. 70', 'hidrantes_simultaneos', 'incendio', 2, NULL, 'hidrantes', 60001, NULL,
 'confirmado', NULL, 'normativa', '{PRECISION}más de 60.000 → 3 y 2.', 'unifamiliar', NULL, NULL),
('HIDRANTE_DIAMETRO', 'Diámetro de la tubería del hidrante', 'Res. 0330 de 2017 (MVCT)', 'Art. 72',
 'diametro_hidrante', 'diseno', NULL, NULL, 'mm', NULL, NULL, 'pendiente_revision_ingeniero',
 'Sin valor hasta tener el texto literal del art. 72: no se evalúa.', 'normativa',
 '{PRECISION}diámetro del hidrante según el art. 72 (sin cifra).', NULL, NULL, NULL),
('DOTACION_MAX_BAJA', 'Dotación neta máxima (< 1.000 m s. n. m.)', 'Res. 0330 de 2017 (MVCT)', 'Art. 43',
 'dotacion_neta', 'declarado', NULL, 140, 'L/hab·día', NULL, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 'Decisión del plan (5-dic-2026). Sin texto literal ni precisión.', NULL, NULL, 1000),
('DOTACION_MAX_MEDIA', 'Dotación neta máxima (1.000–2.000 m s. n. m.)', 'Res. 0330 de 2017 (MVCT)', 'Art. 43',
 'dotacion_neta', 'declarado', NULL, 130, 'L/hab·día', NULL, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 'Decisión del plan (5-dic-2026). Sin texto literal ni precisión.', NULL, 1000, 2000),
('DOTACION_MAX_ALTA', 'Dotación neta máxima (> 2.000 m s. n. m.)', 'Res. 0330 de 2017 (MVCT)', 'Art. 43',
 'dotacion_neta', 'declarado', NULL, 120, 'L/hab·día', NULL, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 'Decisión del plan (5-dic-2026). Sin texto literal ni precisión.', NULL, 2000, NULL),
('K1_MAX_HASTA_12500', 'Coeficiente K1 máximo (población ≤ 12.500 hab.)', 'Res. 0330 de 2017 (MVCT)',
 'Art. 47 par. 2', 'k1', 'declarado', NULL, 1.3, '—', NULL, 12500, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 '{PRECISION}K1 y K2 en el art. 47, parágrafo 2 (sin cifras).', NULL, NULL, NULL),
('K1_MAX_MAS_12500', 'Coeficiente K1 máximo (población > 12.500 hab.)', 'Res. 0330 de 2017 (MVCT)',
 'Art. 47 par. 2', 'k1', 'declarado', NULL, 1.2, '—', 12501, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 '{PRECISION}K1 y K2 en el art. 47, parágrafo 2 (sin cifras).', NULL, NULL, NULL),
('K2_MAX_HASTA_12500', 'Coeficiente K2 máximo (población ≤ 12.500 hab.)', 'Res. 0330 de 2017 (MVCT)',
 'Art. 47 par. 2', 'k2', 'declarado', NULL, 1.6, '—', NULL, 12500, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 '{PRECISION}K1 y K2 en el art. 47, parágrafo 2 (sin cifras).', NULL, NULL, NULL),
('K2_MAX_MAS_12500', 'Coeficiente K2 máximo (población > 12.500 hab.)', 'Res. 0330 de 2017 (MVCT)',
 'Art. 47 par. 2', 'k2', 'declarado', NULL, 1.5, '—', 12501, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 '{PRECISION}K1 y K2 en el art. 47, parágrafo 2 (sin cifras).', NULL, NULL, NULL),
('PERDIDAS_MAX', 'Pérdidas técnicas máximas de diseño', 'Res. 0330 de 2017 (MVCT)', 'Art. 44',
 'perdidas', 'declarado', NULL, 25, '%', NULL, NULL, 'pendiente_revision_ingeniero',
 'Cifra de la decisión del plan, sin cotejar: observación hasta cotejarla.', 'normativa',
 'Decisión del plan (5-dic-2026). Sin texto literal ni precisión.', NULL, NULL, NULL),
('LAVADO_V_MIN', 'Velocidad alcanzable para lavado de la red', 'Res. 0330 de 2017, adicionado por Res. 0799 de 2021',
 'Art. 92A (Res. 0799/2021)', 'velocidad_lavado', 'lavado', 1.8, NULL, 'm/s', NULL, NULL, 'confirmado',
 'Regla de operación: la red debe poder alcanzar 1,8 m/s para lavado; produce observaciones, no rechaza un diseño.',
 'normativa', '{PRECISION}art. 92A (adicionado por la 0799): velocidad ≥ 1,8 m/s para lavado, que es una regla de operación.',
 NULL, NULL, NULL);

-- Sin cifra no hay nada que evaluar: inactiva hasta tener el texto literal del art. 72
-- (una regla activa sin confirmar dejaría todo dictamen "con observaciones").
UPDATE audit_rules SET activo = FALSE WHERE codigo = 'HIDRANTE_DIAMETRO';

ALTER TABLE audit_rules ADD CONSTRAINT ck_audit_rules_normativa_articulo
    CHECK (tipo_fuente <> 'normativa' OR articulo IS NOT NULL);
ALTER TABLE audit_rules ADD CONSTRAINT ck_audit_rules_criterio_justificado
    CHECK (tipo_fuente = 'normativa' OR justificacion IS NOT NULL);

-- Cada hallazgo guarda el tipo de fuente de su regla (el dictamen y la pantalla lo muestran)
ALTER TABLE audit_findings ADD COLUMN tipo_fuente VARCHAR(20)
    CHECK (tipo_fuente IS NULL OR tipo_fuente IN ('normativa', 'criterio_tecnico', 'criterio_operativo'));

-- ── Datos del proyecto ────────────────────────────────────────────
ALTER TABLE audit_projects
    ADD COLUMN zona VARCHAR(10) CHECK (zona IS NULL OR zona IN ('urbana', 'rural')),
    ADD COLUMN tipo_zona VARCHAR(30) CHECK (tipo_zona IS NULL OR tipo_zona IN
        ('residencial_unifamiliar', 'residencial_multifamiliar', 'comercial', 'industrial', 'publica')),
    ADD COLUMN distancia_hidrantes_m NUMERIC(8,2) CHECK (distancia_hidrantes_m IS NULL OR distancia_hidrantes_m > 0),
    ADD COLUMN dotacion_neta NUMERIC(8,2) CHECK (dotacion_neta IS NULL OR dotacion_neta > 0),
    ADD COLUMN k1 NUMERIC(5,3) CHECK (k1 IS NULL OR k1 > 0),
    ADD COLUMN k2 NUMERIC(5,3) CHECK (k2 IS NULL OR k2 > 0),
    ADD COLUMN perdidas_pct NUMERIC(5,2) CHECK (perdidas_pct IS NULL OR (perdidas_pct >= 0 AND perdidas_pct < 100)),
    ADD COLUMN altitud_msnm NUMERIC(8,2);
COMMENT ON COLUMN audit_projects.distancia_hidrantes_m IS
    'F27: distancia entre hidrantes del cuerpo de bomberos o del prestador (zonas comercial, pública o industrial; art. 71)';
"""


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
