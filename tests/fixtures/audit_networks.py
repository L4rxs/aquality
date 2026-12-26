"""
Generadores de redes .inp para los tests de auditoría (Semana 3).

Coordenadas en EPSG:9377 (MAGNA-SIRGAS Origen Nacional, metros) alrededor de
Cereté; las longitudes declaradas coinciden con el trazado (incluido el tramo
curvo con [VERTICES]) para que el saneamiento no reporte inconsistencias.
"""

import math

X0, Y0 = 4691050.0, 2541076.0  # ≈ (-75.8100, 8.8860) en EPSG:4326
PATRON = "0.6 0.5 0.5 0.6 0.8 1.2 1.6 1.4 1.1 1.0 1.0 1.1 1.2 1.1 1.0 0.9 0.9 1.1 1.4 1.5 1.2 0.9 0.7 0.6"


def red_9377(
    carga_embalse=45.0,
    demanda_extra_lps=0.0,
    diam_final_mm=75,
    con_tanque=False,
    problemas=False,
    origen=(X0, Y0),
    nombre="Urbanizacion de prueba",
    sin_embalse=False,
):
    """
    sin_embalse=True: ampliación sin fuente propia; el primer nodo (J0) queda en
    `origen` para empalmar con un nodo de la red existente.
    """
    x0, y0 = origen
    fuente = "J0" if sin_embalse else "R1"
    nodos = {
        fuente: (x0, y0),
        "J1": (x0 + 300, y0),
        "J2": (x0 + 500, y0),
        "J3": (x0 + 700, y0 + 200),
        "J4": (x0 + 880, y0 + 200),
    }
    vert_t3 = [(x0 + 600, y0 + 10), (x0 + 680, y0 + 90)]  # tramo curvo J2→J3

    def dist(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    l_t3 = dist(nodos["J2"], vert_t3[0]) + dist(vert_t3[0], vert_t3[1]) + dist(vert_t3[1], nodos["J3"])
    juntas = ([("J0", 14, 0.0)] if sin_embalse else []) + [
        ("J1", 14, 0.5),
        ("J2", 13, 0.8),
        ("J3", 12, 0.6 + demanda_extra_lps),
        ("J4", 15, 0.4),
    ]
    tubos = [
        ("T1", fuente, "J1", 300, 150),
        ("T2", "J1", "J2", 200, 100),
        ("T3", "J2", "J3", round(l_t3, 2), 100),
        ("T4", "J3", "J4", 180, diam_final_mm),
    ]
    extra_j = []
    if con_tanque:
        nodos["TK1"] = (x0 + 500, y0 - 150)
        tubos.append(("T5", "J2", "TK1", 150, 100))
    if problemas:
        nodos["J9"] = (x0 + 2000, y0 + 2000)  # huérfano
        nodos["J7"] = (x0 + 3000, y0)
        nodos["J8"] = (x0 + 3100, y0)  # componente sin fuente
        extra_j += [("J9", 10, 0.1), ("J7", 10, 0.1), ("J8", 10, 0.1)]
        tubos += [("T7", "J7", "J8", 100, 100), ("T8", "J1", "J2", 0, 100), ("T9", "J3", "J4", 180, 0)]
    lin = [f"[TITLE]\n{nombre}\n", "[JUNCTIONS]\n;ID Elev Demand Pattern"]
    lin += [f" {i} {e} {d} P1" for i, e, d in juntas + extra_j]
    if not sin_embalse:
        lin += ["\n[RESERVOIRS]\n;ID Head", f" R1 {carga_embalse}"]
    if con_tanque:
        lin += ["\n[TANKS]\n;ID Elev InitLvl MinLvl MaxLvl Diam MinVol", " TK1 30 3 0.5 5 8 0"]
    lin += ["\n[PIPES]\n;ID N1 N2 Length Diam Rough Minor Status"]
    lin += [f" {i} {a} {b} {l} {d} 130 0 Open" for i, a, b, l, d in tubos]
    lin += [
        "\n[PATTERNS]",
        f" P1 {PATRON}",
        "\n[OPTIONS]\n Units LPS\n Headloss H-W",
        "\n[TIMES]\n Duration 24:00\n Hydraulic Timestep 1:00\n Pattern Timestep 1:00",
        "\n[COORDINATES]",
    ]
    lin += [f" {n} {x:.3f} {y:.3f}" for n, (x, y) in nodos.items()]
    lin += ["\n[VERTICES]"] + [f" T3 {x:.3f} {y:.3f}" for x, y in vert_t3]
    lin += ["\n[END]\n"]
    return "\n".join(lin).encode()
