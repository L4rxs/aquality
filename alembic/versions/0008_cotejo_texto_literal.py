# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F27: cotejo de las reglas con el texto literal de la Res. 0330 de 2017.

El usuario entregó el 5-dic-2026 ``docs/normativa/RES_0330_2017_texto_literal.md``
(compilación de la CRA, cotejada con la Res. 0799 de 2021). Esta revisión:

- cambia ``texto_citado`` por el texto literal de cada regla normativa y marca
  ``texto_literal_cotejado = TRUE`` donde la cifra coincide con el texto;
- confirma (``estado_confirmacion = 'confirmado'``) la dotación (art. 43), K1/K2
  (art. 47 par. 2) y las pérdidas (art. 44): el texto respalda sus cifras;
- da valor al diámetro del hidrante (art. 72): 75 mm en zona residencial con
  menos de 200 hab/ha, 100 mm en zona comercial, industrial o residencial de
  alta densidad (tuberías de hasta 150 mm) y 150 mm en tuberías de 150 mm o más;
- añade a ``audit_projects`` el diámetro de hidrante y la densidad que declara
  el proyecto (opcionales).

Las cifras de presión, diámetro mínimo, incendio, hidrantes y lavado ya
coincidían: solo cambia la cita. Cada regla tocada sube su ``version``.
Solo hacia adelante.
"""

from __future__ import annotations

from alembic import op

revision = "0008_cotejo_texto_literal"
down_revision = "0007_reglas_tipo_fuente"
branch_labels = None
depends_on = None

FUENTE = "Res. 0330 de 2017, texto literal (docs/normativa/RES_0330_2017_texto_literal.md): "

ART_43 = (
    FUENTE + "art. 43: «se deberá utilizar un valor de dotación que no supere los máximos establecidos en la "
    "Tabla 1»: > 2000 m s. n. m. 120; 1000 – 2000 m s. n. m. 130; < 1000 m s. n. m. 140 L/hab*día."
)
ART_44 = FUENTE + "art. 44, parágrafo: «El porcentaje de pérdidas técnicas máximas […] no deberá superar el 25%»."
ART_47 = (
    FUENTE + "art. 47, parágrafo 2: «Para poblaciones menores o iguales de 12.500 habitantes […] en ningún caso "
    "el factor K1 será superior a 1.3 ni el factor K2 superior a 1.6. Para poblaciones mayores de 12.500 "
    "habitantes […] K1 será superior a 1.2 ni el factor K2 superior a 1.5»."
)
ART_61 = (
    FUENTE + "art. 61: «La presión dinámica mínima en la red de distribución debe ser de 10 m.c.a. en sistemas "
    "con poblaciones de diseño de hasta 12.500 habitantes. Para poblaciones de diseño de más de 12.500 "
    "habitantes la presión dinámica mínima debe ser de 15 m.c.a.» Parágrafo: hasta el 10 % del área con "
    "≥ 8 / 12 m.c.a. y hasta el 5 % con ≥ 5 / 10 m.c.a."
)
ART_62 = (
    FUENTE + "art. 62 (mod. art. 17 Res. 0799/2021): «para sistemas nuevos u optimizaciones, la presión "
    "estática máxima debe ser de 50 m.c.a.» Parágrafo: hasta el 10 % del área de la zona de presión sin "
    "sobrepasar 55 m.c.a. y hasta el 5 % sin sobrepasar 60 m.c.a."
)
ART_63 = (
    FUENTE + "art. 63 (mod. art. 76 Res. 0799/2021): «El diámetro mínimo en las redes de distribución no "
    "deberá ser inferior a 75 mm para sectores urbanos, mientras que para sectores rurales no deberán ser "
    "inferiores a 50 ms [sic: mm en el texto de 2017]. En caso contrario, se deben realizar los cálculos "
    "necesarios que permitan garantizar que, con el diámetro interno real de la tubería seleccionada, se "
    "cumplan las condiciones mínimas establecidas.»"
)
ART_70_CAUDAL = (
    FUENTE + "art. 70, num. 1: «Para sistemas con poblaciones de diseño menores de 12.500 habitantes, los "
    "hidrantes […] deben descargar como mínimo un caudal de 5 L/s. Para poblaciones de diseño mayores, […] "
    "como mínimo un caudal de 10 L/s.»"
)
ART_70_N = (
    FUENTE + "art. 70, nums. 2–4: municipios < 12.500 hab.: mínimo un (1) hidrante; 12.500–60.000 hab.: tres (3) "
    "en zonas residenciales densas, multifamiliares, comerciales e industriales y uno en unifamiliares; "
    "> 60.000 hab.: tres (3) y dos (2)."
)
ART_71 = (
    FUENTE + "art. 71: «La distancia máxima entre hidrantes debe ser de 300 m para zonas residenciales. Para "
    "zonas públicas, comerciales o industriales, la distancia máxima entre hidrantes debe ser determinada por "
    "el cuerpo de bomberos local, o en su defecto, por la entidad prestadora del servicio de acueducto.»"
)
ART_72 = (
    FUENTE + "art. 72: «los diámetros mínimos de los hidrantes […] deben ser de 75 mm en zonas residenciales con "
    "densidades menores de 200 Hab/Ha y 100 mm en sectores comerciales e industriales, o zonas residenciales "
    "con alta densidad, para tuberías de hasta 150 mm de diámetro. Para tuberías con diámetros superiores o "
    "iguales que 150 mm, los hidrantes deben tener un diámetro de 150 mm.»"
)
ART_92A = (
    FUENTE + "art. 92A (adicionado por el art. 24 Res. 0799/2021): «La velocidad para remoción de biopelículas y "
    "depósitos inorgánicos al interior de las tuberías de la red de distribución no será inferior a 1.8 m/s.»"
)
SIN_VELOCIDAD = (
    "Texto literal cotejado (5-dic-2026): la Res. 0330 no fija velocidades de diseño en la red de distribución; "
    "la velocidad mínima de 0,5 m/s del art. 56 es para aducciones y conducciones. Valor aprobado por "
    "ingeniería: solo produce observaciones."
)
SIN_RESIDUAL = (
    "Texto literal cotejado (5-dic-2026): la Res. 0330 no fija presión residual en incendio (el art. 57 num. 6 "
    "remite a los arts. 70, 71 y 72, que no la fijan): solo observación."
)


def _q(s: str) -> str:
    return s.replace("'", "''")


def _cita(codigos: tuple[str, ...], texto: str, extra: str = "") -> str:
    lista = ", ".join(f"'{c}'" for c in codigos)
    return (
        f"UPDATE audit_rules SET texto_citado = '{_q(texto)}', texto_literal_cotejado = TRUE{extra}, "
        f"version = version + 1, actualizado_en = NOW() WHERE codigo IN ({lista});"
    )


CONFIRMA = ", estado_confirmacion = 'confirmado', nota = 'Cifra cotejada con el texto literal (5-dic-2026).'"

SQL = "\n".join(
    [
        _cita(("DOTACION_MAX_BAJA", "DOTACION_MAX_MEDIA", "DOTACION_MAX_ALTA"), ART_43, CONFIRMA),
        _cita(("PERDIDAS_MAX",), ART_44, CONFIRMA + ", articulo = 'Art. 44 par.'"),
        _cita(("K1_MAX_HASTA_12500", "K1_MAX_MAS_12500", "K2_MAX_HASTA_12500", "K2_MAX_MAS_12500"), ART_47, CONFIRMA),
        _cita(("P_MIN_DIN_HASTA_12500", "P_MIN_DIN_MAS_12500"), ART_61),
        _cita(("P_MAX_EST",), ART_62),
        _cita(("D_MIN", "D_MIN_RURAL"), ART_63),
        _cita(("INCENDIO_CAUDAL", "INCENDIO_CAUDAL_MAS_12500"), ART_70_CAUDAL),
        _cita(
            (
                "HIDR_SIMUL_HASTA_12500",
                "HIDR_SIMUL_12500_60000_DENSA",
                "HIDR_SIMUL_12500_60000_UNIF",
                "HIDR_SIMUL_MAS_60000_DENSA",
                "HIDR_SIMUL_MAS_60000_UNIF",
            ),
            ART_70_N,
        ),
        _cita(("HIDRANTE_DIST_MAX",), ART_71),
        _cita(("LAVADO_V_MIN",), ART_92A),
        f"UPDATE audit_rules SET justificacion = '{_q(SIN_VELOCIDAD)}', version = version + 1, "
        "actualizado_en = NOW() WHERE codigo IN ('V_MIN', 'V_MAX');",
        f"UPDATE audit_rules SET justificacion = '{_q(SIN_RESIDUAL)}', version = version + 1, "
        "actualizado_en = NOW() WHERE codigo = 'INCENDIO_P_RESIDUAL';",
        # Art. 72: la regla existente pasa a ser la de 75 mm (residencial de baja densidad)
        f"""UPDATE audit_rules SET nombre = 'Diámetro mínimo del hidrante (residencial < 200 hab/ha, tubería < 150 mm)',
               valor_min = 75, unidad = 'mm', zona = 'unifamiliar', escenario = 'diseno',
               estado_confirmacion = 'confirmado', activo = TRUE, texto_citado = '{_q(ART_72)}',
               texto_literal_cotejado = TRUE,
               nota = 'Se compara con el diámetro de hidrante que declara el proyecto.',
               version = version + 1, actualizado_en = NOW()
         WHERE codigo = 'HIDRANTE_DIAMETRO';""",
        f"""INSERT INTO audit_rules (codigo, nombre, norma_referencia, articulo, parametro, escenario, valor_min,
                                    unidad, estado_confirmacion, nota, tipo_fuente, texto_citado,
                                    texto_literal_cotejado, zona) VALUES
            ('HIDRANTE_DIAMETRO_DENSA',
             'Diámetro mínimo del hidrante (comercial, industrial o residencial de alta densidad, tubería < 150 mm)',
             'Res. 0330 de 2017 (MVCT)', 'Art. 72', 'diametro_hidrante', 'diseno', 100, 'mm', 'confirmado',
             'Se compara con el diámetro de hidrante que declara el proyecto.', 'normativa', '{_q(ART_72)}',
             TRUE, 'densa'),
            ('HIDRANTE_DIAMETRO_TUB150', 'Diámetro mínimo del hidrante (tubería de 150 mm o más)',
             'Res. 0330 de 2017 (MVCT)', 'Art. 72', 'diametro_hidrante_tub150', 'diseno', 150, 'mm', 'confirmado',
             'Se compara con el diámetro de hidrante que declara el proyecto.', 'normativa', '{_q(ART_72)}',
             TRUE, NULL);""",
        """ALTER TABLE audit_projects
            ADD COLUMN diametro_hidrante_mm NUMERIC(6,1)
                CHECK (diametro_hidrante_mm IS NULL OR diametro_hidrante_mm > 0),
            ADD COLUMN densidad_hab_ha NUMERIC(8,2) CHECK (densidad_hab_ha IS NULL OR densidad_hab_ha > 0);""",
        "COMMENT ON COLUMN audit_projects.diametro_hidrante_mm IS 'F27: diámetro de los hidrantes del proyecto (art. 72)';",
        "COMMENT ON COLUMN audit_projects.densidad_hab_ha IS 'F27: densidad de la zona residencial (art. 72, umbral de 200 hab/ha)';",
    ]
)


def upgrade() -> None:
    op.execute(SQL)


def downgrade() -> None:
    """Las revisiones solo avanzan: para volver atrás se restaura un respaldo (F7)."""
    raise NotImplementedError("Las revisiones solo avanzan: restaure un respaldo anterior (guía de respaldos).")
