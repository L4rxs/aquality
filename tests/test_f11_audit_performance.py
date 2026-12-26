# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: rendimiento de /auditoria al reabrir un proyecto (hallazgo de F0.5).

En F0.5 los hallazgos tardaban unos 5–12 s en dibujarse al reabrir un
proyecto. Aquí se mide la parte del servidor con un proyecto de 2 500 nudos
y miles de hallazgos: el tiempo y el tamaño de las dos respuestas que pide la
pantalla al reabrir (``GET /auditoria/proyectos/{id}``, con el GeoJSON de la
red, y ``GET …/auditorias/{run}``, con los hallazgos). Los umbrales son
holgados (detectan una regresión grosera, no miden el equipo); los valores se
imprimen para el registro de la fase y para F13. La parte de MapLibre se mide
en el navegador (registro de F11 en el plan).
"""

from __future__ import annotations

import json
import sys
import time

from tests.test_auditoria import _auditar, _auth, auditoria_aislada  # noqa: F401

LADO = 50  # 50 × 50 = 2 500 nudos, ~4 900 tuberías
X0, Y0 = 4691050.0, 2541076.0  # EPSG:9377 (Cereté)


def red_grande(lado: int = LADO) -> str:
    """Malla en EPSG:9377 con un embalse bajo: casi todos los nudos incumplen la presión mínima."""
    lineas = ["[TITLE]", "Malla de rendimiento F11", "", "[JUNCTIONS]"]
    for i in range(lado):
        for j in range(lado):
            lineas.append(f"J{i}_{j}\t{10 + (i + j) * 0.05:.2f}\t0.02")
    lineas += ["", "[RESERVOIRS]", "R1\t22", "", "[PIPES]"]
    k = 0
    for i in range(lado):
        for j in range(lado):
            if j + 1 < lado:
                k += 1
                lineas.append(f"P{k}\tJ{i}_{j}\tJ{i}_{j + 1}\t50\t110\t130\t0\tOpen")
            if i + 1 < lado:
                k += 1
                lineas.append(f"P{k}\tJ{i}_{j}\tJ{i + 1}_{j}\t50\t110\t130\t0\tOpen")
    lineas.append(f"P{k + 1}\tR1\tJ0_0\t30\t200\t130\t0\tOpen")
    lineas += ["", "[OPTIONS]", "Units LPS", "Headloss H-W", "", "[TIMES]", "Duration 0", "", "[COORDINATES]"]
    lineas.append(f"R1\t{X0 - 40:.2f}\t{Y0 - 40:.2f}")
    for i in range(lado):
        for j in range(lado):
            lineas.append(f"J{i}_{j}\t{X0 + j * 30:.2f}\t{Y0 + i * 30:.2f}")
    lineas += ["", "[END]", ""]
    return "\n".join(lineas)


def _medir(client, url, token, veces=3):
    tiempos, tamano, cuerpo = [], 0, None
    for _ in range(veces):
        t = time.perf_counter()
        r = client.get(url, headers=_auth(token))
        tiempos.append(time.perf_counter() - t)
        assert r.status_code == 200, r.text[:300]
        tamano, cuerpo = len(r.content), r.json()
    return min(tiempos), tamano, cuerpo


def test_reabrir_proyecto_grande(client, admin_token, auditoria_aislada):  # noqa: F811
    r = client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(admin_token),
        data={"nombre": "Rendimiento F11", "tipo": "diseno_nuevo", "poblacion_diseno": "20000"},
        files={"file": ("malla.inp", red_grande(), "text/plain")},
    )
    assert r.status_code == 201, r.text[:500]
    pid = r.json()["id"]
    t = time.perf_counter()
    res = _auditar(client, admin_token, pid)
    t_auditar = time.perf_counter() - t

    t_proy, b_proy, proy = _medir(client, f"/api/v1/auditoria/proyectos/{pid}", admin_token)
    t_res, b_res, res = _medir(client, f"/api/v1/auditoria/proyectos/{pid}/auditorias/{res['id']}", admin_token)
    nudos = len([f for f in (proy.get("geojson_red") or {}).get("features", []) if f["geometry"]["type"] == "Point"])
    hallazgos = len(res["hallazgos"])
    medicion = {
        "nudos": nudos,
        "hallazgos": hallazgos,
        "auditar_s": round(t_auditar, 2),
        "proyecto_s": round(t_proy, 3),
        "proyecto_mb": round(b_proy / 1e6, 2),
        "resultado_s": round(t_res, 3),
        "resultado_mb": round(b_res / 1e6, 2),
    }
    sys.stdout.write(f"\nMEDICION_F11_AUDITORIA {json.dumps(medicion)}\n")
    assert nudos >= LADO * LADO and hallazgos >= LADO * LADO / 2
    # Umbrales holgados: una regresión grosera (p. ej. una consulta por hallazgo) los rompe
    assert t_proy < 5 and t_res < 5, medicion
    assert b_proy < 20e6 and b_res < 20e6, medicion
