# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Measures the import, the simulation and the map load of a network (F25).

It creates a temporary network, loads it as "Añadir red" would (preliminary report,
import, 24 h simulation) and measures the load of the map data:

- the full paginated ``GET /network-elements/nodes`` (used by the confidence layer, field
  measurements and visits), measured in the service;
- paginated valves and pumps (remote control);
- if ``MARTIN_URL`` is set (e.g. ``http://localhost:3000``), the vector tiles of
  ``mvt_nodos`` and ``mvt_tuberias`` that cover the network at the framing zoom.

It deletes the temporary network at the end and writes a JSON with the timings.

Usage::

    python scripts/measure_import.py tests/corpus/descargas/BWSN_Network_2.inp
    python scripts/measure_import.py modelo.inp --crs EPSG:9377

Networks with local coordinates are placed with two control points in a box of about
4 km in Montería (only to measure).
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from sqlalchemy import text

logger = logging.getLogger("medir_importacion")


def _tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def _measure_martin(url: str, network_id: int, box: tuple[float, float, float, float], z: int) -> dict[str, Any]:
    x0, y1 = _tile(box[0], box[1], z)
    x1, y0 = _tile(box[2], box[3], z)
    output: dict[str, Any] = {"zoom": z, "teselas": (x1 - x0 + 1) * (y1 - y0 + 1)}
    for layer in ("mvt_network_nodes", "mvt_network_pipes"):
        start, total = time.perf_counter(), 0
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                with urllib.request.urlopen(f"{url}/{layer}/{z}/{x}/{y}?network={network_id}", timeout=60) as r:  # noqa: S310
                    total += len(r.read())
        output[layer] = {"segundos": round(time.perf_counter() - start, 3), "bytes": total}
    return output


def measure(path: Path, chosen_crs: str | None, continue_unbalanced: bool = False) -> dict[str, Any]:
    from api.core.database import SessionLocal
    from api.services import hydraulic_network
    from api.services.ingestion import crs
    from api.services.ingestion.import_report import build_report, model_points, resolve_georeference
    from api.services.ingestion.reader import read_inp
    from epanet.importer import import_network
    from epanet.simulator import simulate_network

    content = path.read_bytes()
    r: dict[str, Any] = {"archivo": path.name, "bytes": len(content)}
    if continue_unbalanced:
        # Only to measure: a copy with UNBALANCED CONTINUE 10 (the original model is not touched)
        text_value = content.decode("utf-8", errors="replace")
        text_value = "\n".join(
            "Unbalanced Continue 10" if ln.strip().lower().startswith("unbalanced") else ln
            for ln in text_value.splitlines()
        )
        content = text_value.encode("utf-8")
        r["nota"] = "Medido con una copia en UNBALANCED CONTINUE 10 (el original tiene UNBALANCED STOP)"

    t = time.perf_counter()
    report = build_report(content, path.name)
    r["informe_previo_s"] = round(time.perf_counter() - t, 3)
    r["elementos"] = {k: v for k, v in report["elementos"].items() if isinstance(v, int)}

    parsed = read_inp(content)
    status = report["coordenadas"]["estado"]
    points = None
    if status == "locales":
        pts, _ = model_points(parsed)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        points = [
            {"x": min(xs), "y": min(ys), "lon": -75.90, "lat": 8.74},
            {"x": max(xs), "y": min(ys), "lon": -75.86, "lat": 8.74},
        ]
    used_crs = chosen_crs or report["coordenadas"]["crs_detectado"]
    geo = resolve_georeference(parsed, used_crs, points, status == "sin_coordenadas")

    code = f"medicion_{int(time.time())}"
    with tempfile.TemporaryDirectory(prefix="aq_medir_") as tmp:
        import epanet.simulator as simulator

        folder = Path(tmp) / code
        folder.mkdir()
        file = folder / "red_activa.inp"
        file.write_text(parsed.wntr_text, encoding="utf-8")
        original = simulator.get_default_inp_path
        simulator.get_default_inp_path = lambda c: Path(tmp) / c / "red_activa.inp"  # type: ignore[assignment]
        db = SessionLocal()
        network_id = None
        try:
            network_id = db.execute(
                text("""
                INSERT INTO networks (code, name, is_active, source_crs, georeference)
                VALUES (:c, :n, TRUE, :o, CAST(:g AS JSONB)) RETURNING id
            """),
                {"c": code, "n": f"Medición {path.stem}", "o": crs.source_crs(geo), "g": json.dumps(geo)},
            ).scalar_one()
            db.commit()

            t = time.perf_counter()
            r["importacion"] = import_network(str(file), code, recreate=True, db=db)
            db.commit()
            r["importacion_s"] = round(time.perf_counter() - t, 3)

            t = time.perf_counter()
            sim = simulate_network(code, db=db)
            db.commit()
            r["simulacion_24h_s"] = round(time.perf_counter() - t, 3)
            r["simulacion"] = {k: v for k, v in sim.items() if isinstance(v, (int, float, str))}

            t, pages, nodes, cursor = time.perf_counter(), 0, 0, None
            while True:
                page = hydraulic_network.nodes(db, network_id, None, 5000, 0, cursor)
                pages, nodes, cursor = pages + 1, nodes + page["count"], page["next"]
                if cursor is None:
                    break
            r["mapa_nodos_paginados"] = {
                "segundos": round(time.perf_counter() - t, 3),
                "paginas": pages,
                "nodos": nodes,
            }

            t = time.perf_counter()
            disp = hydraulic_network.pipes(db, network_id, None, "valve,pump", 5000, None)
            r["telecontrol_valvulas_bombas"] = {"segundos": round(time.perf_counter() - t, 3), "enlaces": disp["count"]}

            box = db.execute(
                text("""
                SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)), ST_XMax(ST_Extent(geom)),
                       ST_YMax(ST_Extent(geom)) FROM nodes WHERE network_id = :m
            """),
                {"m": network_id},
            ).one()
            martin = os.environ.get("MARTIN_URL")
            if martin and box[0] is not None:
                r["martin"] = _measure_martin(martin.rstrip("/"), network_id, tuple(float(v) for v in box), 14)  # type: ignore[arg-type]
            elif not martin:
                r["martin"] = "MARTIN_URL no definida: teselas no medidas"
        finally:
            simulator.get_default_inp_path = original  # type: ignore[assignment]
            db.rollback()
            if network_id is not None:
                for table in (
                    "simulation_results",
                    "node_confidence",
                    "simulations",
                    "nodes",
                    "pipes",
                    "demand_patterns",
                ):
                    db.execute(text(f"DELETE FROM {table} WHERE network_id = :m"), {"m": network_id})  # noqa: S608
                db.execute(text("DELETE FROM networks WHERE id = :m"), {"m": network_id})
                db.commit()
            db.close()
    return r


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.WARNING)
    p = argparse.ArgumentParser(description="Mide importación, simulación y mapa de una red (F25)")
    p.add_argument("inp", type=Path)
    p.add_argument("--crs", help="Sistema de coordenadas si el informe lo pide (p. ej. EPSG:3116)")
    p.add_argument(
        "--continuar-desbalanceado",
        action="store_true",
        help="Medir una copia con UNBALANCED CONTINUE 10 (para modelos que EPANET detiene)",
    )
    args = p.parse_args(argv)
    result = measure(args.inp, args.crs, args.continuar_desbalanceado)
    sys.stdout.write(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
