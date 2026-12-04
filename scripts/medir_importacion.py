# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Mide la importación, la simulación y la carga del mapa de una red (F25).

Crea una red temporal, la carga como lo haría "Añadir red" (informe previo,
importación, simulación de 24 h) y mide la carga de datos del mapa:

- ``GET /red/nodos`` paginado completo (lo que usan la capa de confianza,
  campo y visitas), medido en el servicio;
- válvulas y bombas paginadas (telecontrol);
- si ``MARTIN_URL`` está definida (p. ej. ``http://localhost:3000``), las
  teselas vectoriales de ``mvt_nodos`` y ``mvt_tuberias`` que cubren la red en
  el zoom de encuadre.

Al terminar borra la red temporal. Escribe un JSON con los tiempos.

Uso::

    python scripts/medir_importacion.py tests/corpus/descargas/BWSN_Network_2.inp
    python scripts/medir_importacion.py modelo.inp --crs EPSG:9377

Las redes con coordenadas locales se ubican con dos puntos de control en un
recuadro de unos 4 km en Montería (solo para medir).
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


def _tesela(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def _medir_martin(url: str, caja: tuple[float, float, float, float], z: int) -> dict[str, Any]:
    x0, y1 = _tesela(caja[0], caja[1], z)
    x1, y0 = _tesela(caja[2], caja[3], z)
    salida: dict[str, Any] = {"zoom": z, "teselas": (x1 - x0 + 1) * (y1 - y0 + 1)}
    for capa in ("mvt_nodos", "mvt_tuberias"):
        inicio, total = time.perf_counter(), 0
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                with urllib.request.urlopen(f"{url}/{capa}/{z}/{x}/{y}", timeout=60) as r:  # noqa: S310
                    total += len(r.read())
        salida[capa] = {"segundos": round(time.perf_counter() - inicio, 3), "bytes": total}
    return salida


def medir(ruta: Path, crs_elegido: str | None, continuar_desbalanceado: bool = False) -> dict[str, Any]:
    from api.core.database import SessionLocal
    from api.services import red_hidraulica
    from api.services.ingesta import crs
    from api.services.ingesta.informe import construir_informe, puntos_del_modelo, resolver_georreferencia
    from api.services.ingesta.lector import leer_inp
    from epanet.importer import importar
    from epanet.simulator import simulate_municipio

    contenido = ruta.read_bytes()
    r: dict[str, Any] = {"archivo": ruta.name, "bytes": len(contenido)}
    if continuar_desbalanceado:
        # Solo para medir: una copia con UNBALANCED CONTINUE 10 (el modelo original no se toca)
        texto = contenido.decode("utf-8", errors="replace")
        texto = "\n".join(
            "Unbalanced Continue 10" if ln.strip().lower().startswith("unbalanced") else ln for ln in texto.splitlines()
        )
        contenido = texto.encode("utf-8")
        r["nota"] = "Medido con una copia en UNBALANCED CONTINUE 10 (el original tiene UNBALANCED STOP)"

    t = time.perf_counter()
    informe = construir_informe(contenido, ruta.name)
    r["informe_previo_s"] = round(time.perf_counter() - t, 3)
    r["elementos"] = {k: v for k, v in informe["elementos"].items() if isinstance(v, int)}

    leido = leer_inp(contenido)
    estado = informe["coordenadas"]["estado"]
    puntos = None
    if estado == "locales":
        pts, _ = puntos_del_modelo(leido)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        puntos = [
            {"x": min(xs), "y": min(ys), "lon": -75.90, "lat": 8.74},
            {"x": max(xs), "y": min(ys), "lon": -75.86, "lat": 8.74},
        ]
    crs_usado = crs_elegido or informe["coordenadas"]["crs_detectado"]
    geo = resolver_georreferencia(leido, crs_usado, puntos, estado == "sin_coordenadas")

    codigo = f"medicion_{int(time.time())}"
    with tempfile.TemporaryDirectory(prefix="aq_medir_") as tmp:
        import epanet.simulator as simulador

        carpeta = Path(tmp) / codigo
        carpeta.mkdir()
        archivo = carpeta / "red_activa.inp"
        archivo.write_text(leido.texto_wntr, encoding="utf-8")
        original = simulador.get_default_inp_path
        simulador.get_default_inp_path = lambda c: Path(tmp) / c / "red_activa.inp"  # type: ignore[assignment]
        db = SessionLocal()
        red_id = None
        try:
            red_id = db.execute(
                text("""
                INSERT INTO municipios (codigo, nombre, activo, crs_origen, georreferencia)
                VALUES (:c, :n, TRUE, :o, CAST(:g AS JSONB)) RETURNING id
            """),
                {"c": codigo, "n": f"Medición {ruta.stem}", "o": crs.crs_origen(geo), "g": json.dumps(geo)},
            ).scalar_one()
            db.commit()

            t = time.perf_counter()
            r["importacion"] = importar(str(archivo), codigo, recreate=True, db=db)
            db.commit()
            r["importacion_s"] = round(time.perf_counter() - t, 3)

            t = time.perf_counter()
            sim = simulate_municipio(codigo, db=db)
            db.commit()
            r["simulacion_24h_s"] = round(time.perf_counter() - t, 3)
            r["simulacion"] = {k: v for k, v in sim.items() if isinstance(v, (int, float, str))}

            t, paginas, nodos, cursor = time.perf_counter(), 0, 0, None
            while True:
                pagina = red_hidraulica.nodos(db, red_id, None, 5000, 0, cursor)
                paginas, nodos, cursor = paginas + 1, nodos + pagina["count"], pagina["siguiente"]
                if cursor is None:
                    break
            r["mapa_nodos_paginados"] = {
                "segundos": round(time.perf_counter() - t, 3),
                "paginas": paginas,
                "nodos": nodos,
            }

            t = time.perf_counter()
            disp = red_hidraulica.tuberias(db, red_id, None, "valve,pump", 5000, None)
            r["telecontrol_valvulas_bombas"] = {"segundos": round(time.perf_counter() - t, 3), "enlaces": disp["count"]}

            caja = db.execute(
                text("""
                SELECT ST_XMin(ST_Extent(geom)), ST_YMin(ST_Extent(geom)), ST_XMax(ST_Extent(geom)),
                       ST_YMax(ST_Extent(geom)) FROM nodos WHERE municipio_id = :m
            """),
                {"m": red_id},
            ).one()
            martin = os.environ.get("MARTIN_URL")
            if martin and caja[0] is not None:
                r["martin"] = _medir_martin(martin.rstrip("/"), tuple(float(v) for v in caja), 14)  # type: ignore[arg-type]
            elif not martin:
                r["martin"] = "MARTIN_URL no definida: teselas no medidas"
        finally:
            simulador.get_default_inp_path = original  # type: ignore[assignment]
            db.rollback()
            if red_id is not None:
                for tabla in (
                    "resultados_simulacion",
                    "confianza_nodo",
                    "simulaciones",
                    "nodos",
                    "tuberias",
                    "patrones_demanda",
                ):
                    db.execute(text(f"DELETE FROM {tabla} WHERE municipio_id = :m"), {"m": red_id})  # noqa: S608
                db.execute(text("DELETE FROM municipios WHERE id = :m"), {"m": red_id})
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
    resultado = medir(args.inp, args.crs, args.continuar_desbalanceado)
    sys.stdout.write(json.dumps(resultado, indent=2, ensure_ascii=False, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
