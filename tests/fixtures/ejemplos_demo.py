"""
Redes de ejemplo para la demostración del piloto (Semana 4).

Genera los archivos de epanet/ejemplos/ (que se versionan) y los usan los
tests. Coordenadas en EPSG:9377 alrededor de Cereté; longitudes declaradas
iguales a la geometría (incluido un tramo curvo con [VERTICES]).

Dimensionado para cumplir las reglas confirmadas en la migración 022 con una
población de diseño de 2 900 hab (≈ 5 L/s medios a 150 L/hab·día):
  - todos los tramos ≥ 75 mm y con 0,5–3,0 m/s en la hora de máximo consumo;
  - presión estática ≤ 50 mca y dinámica ≥ 10 mca (Art. 61, ≤ 12 500 hab);
  - 5 L/s de incendio en el nudo más desfavorable con ≥ 10 mca residuales;
  - hidrantes ([TAGS] NODE Jn HIDRANTE) en los cinco nudos, a menos de 300 m entre
    sí por la red (art. 71, separación entre hidrantes; F27b).

La variante "rechazado" reduce el tramo final T4 a 50 mm (falla controlada).
"""

import math

X0, Y0 = 4691050.0, 2541076.0  # ≈ (-75.8100, 8.8860) en EPSG:4326
PATRON = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"
POBLACION_DEMO = 2900
# F27: lo que el guion declara al cargar los ejemplos: zona urbana residencial
# unifamiliar y los valores de diseño del proyecto (Cereté, ~15 m s. n. m.; K2 = 1,6
# es el pico del patrón PATRON del ejemplo).
DATOS_DEMO = {
    "zona": "urbana",
    "tipo_zona": "residencial_unifamiliar",
    "dotacion_neta": "120",
    "altitud_msnm": "15",
    "k1": "1.3",
    "k2": "1.6",
    "perdidas_pct": "20",
    # Art. 72: zona residencial de baja densidad y tuberías < 150 mm → hidrantes de 75 mm
    "diametro_hidrante_mm": "75",
    "densidad_hab_ha": "120",
}


def red_demo(diam_t4_mm: int = 75, nombre: str = "Urbanizacion El Prado - etapa 1") -> bytes:
    x0, y0 = X0, Y0
    nodos = {
        "R1": (x0, y0),
        "J1": (x0 + 300, y0),
        "J2": (x0 + 500, y0),
        "J3": (x0 + 680, y0 + 170),
        "J4": (x0 + 880, y0 + 200),
        "J5": (x0 + 300, y0 - 250),
    }
    # F27b: el tramo curvo J2→J3 mide ~275 m; antes medía 325 m y, con el art. 71 leído como
    # separación entre hidrantes (≤ 300 m), el ejemplo limpio habría incumplido
    vert_t3 = [(x0 + 580, y0 + 10), (x0 + 650, y0 + 80)]

    def d(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def largo(a, b, vert=()):
        pts = [nodos[a], *vert, nodos[b]]
        return round(sum(d(pts[i], pts[i + 1]) for i in range(len(pts) - 1)), 2)

    # (id, elevación m, demanda base L/s)
    juntas = [("J1", 14, 0.5), ("J2", 13, 0.8), ("J3", 12, 1.2), ("J4", 15, 1.5), ("J5", 16, 1.5)]
    tubos = [
        ("T1", "R1", "J1", largo("R1", "J1"), 100),
        ("T2", "J1", "J2", largo("J1", "J2"), 100),
        ("T3", "J2", "J3", largo("J2", "J3", vert_t3), 100),
        ("T4", "J3", "J4", largo("J3", "J4"), diam_t4_mm),
        ("T5", "J1", "J5", largo("J1", "J5"), 75),
    ]
    lin = [f"[TITLE]\n{nombre}\n", "[JUNCTIONS]\n;ID Elev Demand Pattern"]
    lin += [f" {i} {e} {q} P1" for i, e, q in juntas]
    lin += ["\n[RESERVOIRS]\n;ID Head", " R1 58"]
    lin += ["\n[PIPES]\n;ID N1 N2 Length Diam Rough Minor Status"]
    lin += [f" {i} {a} {b} {l} {dm} 140 0 Open" for i, a, b, l, dm in tubos]
    lin += [
        "\n[PATTERNS]",
        f" P1 {PATRON}",
        "\n[OPTIONS]\n Units LPS\n Headloss H-W",
        "\n[TIMES]\n Duration 24:00\n Hydraulic Timestep 1:00\n Pattern Timestep 1:00",
        "\n[COORDINATES]",
    ]
    lin += [f" {n} {x:.3f} {y:.3f}" for n, (x, y) in nodos.items()]
    lin += ["\n[VERTICES]"] + [f" T3 {x:.3f} {y:.3f}" for x, y in vert_t3]
    lin += ["\n[TAGS]"] + [f" NODE {i} HIDRANTE" for i, _, _ in juntas]
    lin += ["\n[END]\n"]
    return "\n".join(lin).encode()
