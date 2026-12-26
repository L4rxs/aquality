# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F11: performance of /auditoria when a project is reopened (F0.5 finding).

In F0.5 the findings took about 5–12 s to be drawn when a project was reopened. Here the server's
part is measured with a project of 2,500 nodes and thousands of findings: the time and size of the
two responses the screen asks for when reopening (``GET /auditoria/proyectos/{id}``, with the
GeoJSON of the network, and ``GET …/auditorias/{run}``, with the findings). The thresholds are loose
(they detect a gross regression, they do not measure the computer); the values are printed for the
record of the phase and for F13. The MapLibre part is measured in the browser (F11 record in the
plan).
"""

from __future__ import annotations

import json
import sys
import time

from tests.test_audit import _audit, _auth, isolated_audit  # noqa: F401

SIDE = 50  # 50 × 50 = 2,500 nodes, ~4,900 pipes
X0, Y0 = 4691050.0, 2541076.0  # EPSG:9377 (Cereté)


def large_network(side: int = SIDE) -> str:
    """Grid in EPSG:9377 with a low reservoir: almost every node misses the minimum pressure."""
    lines = ["[TITLE]", "Malla de rendimiento F11", "", "[JUNCTIONS]"]
    for i in range(side):
        for j in range(side):
            lines.append(f"J{i}_{j}\t{10 + (i + j) * 0.05:.2f}\t0.02")
    lines += ["", "[RESERVOIRS]", "R1\t22", "", "[PIPES]"]
    k = 0
    for i in range(side):
        for j in range(side):
            if j + 1 < side:
                k += 1
                lines.append(f"P{k}\tJ{i}_{j}\tJ{i}_{j + 1}\t50\t110\t130\t0\tOpen")
            if i + 1 < side:
                k += 1
                lines.append(f"P{k}\tJ{i}_{j}\tJ{i + 1}_{j}\t50\t110\t130\t0\tOpen")
    lines.append(f"P{k + 1}\tR1\tJ0_0\t30\t200\t130\t0\tOpen")
    lines += ["", "[OPTIONS]", "Units LPS", "Headloss H-W", "", "[TIMES]", "Duration 0", "", "[COORDINATES]"]
    lines.append(f"R1\t{X0 - 40:.2f}\t{Y0 - 40:.2f}")
    for i in range(side):
        for j in range(side):
            lines.append(f"J{i}_{j}\t{X0 + j * 30:.2f}\t{Y0 + i * 30:.2f}")
    lines += ["", "[END]", ""]
    return "\n".join(lines)


def _measure(client, url, token, times=3):
    timings, size, body = [], 0, None
    for _ in range(times):
        t = time.perf_counter()
        r = client.get(url, headers=_auth(token))
        timings.append(time.perf_counter() - t)
        assert r.status_code == 200, r.text[:300]
        size, body = len(r.content), r.json()
    return min(timings), size, body


def test_reopen_large_project(client, admin_token, isolated_audit):  # noqa: F811
    r = client.post(
        "/api/v1/auditoria/proyectos",
        headers=_auth(admin_token),
        data={"nombre": "Rendimiento F11", "tipo": "diseno_nuevo", "poblacion_diseno": "20000"},
        files={"file": ("malla.inp", large_network(), "text/plain")},
    )
    assert r.status_code == 201, r.text[:500]
    pid = r.json()["id"]
    t = time.perf_counter()
    res = _audit(client, admin_token, pid)
    t_audit = time.perf_counter() - t

    t_project, b_project, project = _measure(client, f"/api/v1/auditoria/proyectos/{pid}", admin_token)
    t_res, b_res, res = _measure(client, f"/api/v1/auditoria/proyectos/{pid}/auditorias/{res['id']}", admin_token)
    junctions = len(
        [f for f in (project.get("geojson_red") or {}).get("features", []) if f["geometry"]["type"] == "Point"]
    )
    findings = len(res["hallazgos"])
    measurement = {
        "nudos": junctions,
        "hallazgos": findings,
        "auditar_s": round(t_audit, 2),
        "proyecto_s": round(t_project, 3),
        "proyecto_mb": round(b_project / 1e6, 2),
        "resultado_s": round(t_res, 3),
        "resultado_mb": round(b_res / 1e6, 2),
    }
    sys.stdout.write(f"\nMEDICION_F11_AUDITORIA {json.dumps(measurement)}\n")
    assert junctions >= SIDE * SIDE and findings >= SIDE * SIDE / 2
    # Loose thresholds: a gross regression (e.g. one query per finding) breaks them
    assert t_project < 5 and t_res < 5, measurement
    assert b_project < 20e6 and b_res < 20e6, measurement
