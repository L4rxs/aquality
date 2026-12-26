# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Fixture de telemetría de PRUEBA (F24b): siembra 24 h de promedios de 5 min
ficticios en `telemetry_averages` para una red, con los casos que el módulo
de Telemetría debe mostrar (normal, bajo la banda, sin conexión, caudal y
cloro). Solo para pruebas, capturas y la regresión visual: nunca en
producción.

Las filas sembradas llevan ``muestras = -1`` (un promedio real nunca tiene
muestras negativas), así que se reconocen y se borran sin tocar lecturas reales.

    python -m scripts.sembrar_telemetria_prueba --red 1          # siembra (reemplaza la anterior)
    python -m scripts.sembrar_telemetria_prueba --red 1 --limpiar
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

MUESTRAS_FIXTURE = -1
VENTANA = timedelta(minutes=5)
HORAS = 24


def _forma(caso: str, t_h: float, minimo: float) -> float | None:
    """Valor del caso a `t_h` horas del inicio de la ventana de 24 h (determinista)."""
    onda = math.sin(2 * math.pi * t_h / 24)
    if caso == "presion_normal":
        return round(minimo + 12 + 3 * onda, 2)
    if caso == "presion_cae":
        # Normal hasta las últimas 3 h; luego baja por debajo de la mínima.
        return round(minimo + 8 + 2 * onda if t_h < 21 else minimo + 8 - (t_h - 21) * 4.2, 2)
    if caso == "presion_cortada":
        # El sensor deja de reportar 4 h antes del final.
        return None if t_h >= 20 else round(minimo + 10 + 2 * onda, 2)
    if caso == "caudal":
        return round(60 + 10 * math.sin(2 * math.pi * (t_h - 6) / 24), 2)
    if caso == "cloro_normal":
        return round(0.6 + 0.08 * onda, 3)
    if caso == "cloro_bajo_borde":
        return round(0.26 + 0.03 * onda, 3)
    raise ValueError(caso)


CASOS: list[tuple[str, str]] = [
    ("presion", "presion_normal"),
    ("presion", "presion_cae"),
    ("presion", "presion_cortada"),
    ("caudal", "caudal"),
    ("cloro", "cloro_normal"),
    ("cloro", "cloro_bajo_borde"),
]


def limpiar(db: Session, red_id: int) -> int:
    """Borra solo las filas sembradas por este fixture."""
    n = db.execute(
        text("DELETE FROM telemetry_averages WHERE network_id = :r AND samples = :m"),
        {"r": red_id, "m": MUESTRAS_FIXTURE},
    ).rowcount
    return int(n or 0)


def sembrar(db: Session, red_id: int, ahora: datetime | None = None) -> dict[str, Any]:
    """Reemplaza la telemetría de prueba de la red. Devuelve los sensores sembrados."""
    from api.services.regulatory import RegulatoryService

    ahora = (ahora or datetime.now(UTC)).replace(second=0, microsecond=0)
    ahora = ahora - timedelta(minutes=ahora.minute % 5)
    inicio = ahora - timedelta(hours=HORAS)
    limpiar(db, red_id)

    # Nudos de consumo de la red, en orden estable: el fixture sirve para cualquier red.
    nodos = [
        r[0]
        for r in db.execute(
            text("""
            SELECT id FROM nodes
             WHERE network_id = :r AND geom IS NOT NULL AND lower(type) IN ('junction', 'nudo', 'union')
             ORDER BY id LIMIT :n
        """),
            {"r": red_id, "n": len(CASOS)},
        )
    ]
    if len(nodos) < len(CASOS):
        raise RuntimeError(f"La red {red_id} no tiene {len(CASOS)} nudos con coordenadas para la telemetría de prueba")

    minimo = float(RegulatoryService(db).network_pressure_thresholds(red_id)["minima"]["valor"])
    filas = []
    for (tipo, caso), nodo in zip(CASOS, nodos, strict=True):
        t = inicio
        while t < ahora:
            valor = _forma(caso, (t - inicio).total_seconds() / 3600, minimo)
            if valor is not None:
                filas.append({
                    "r": red_id, "n": nodo, "i": t, "f": t + VENTANA, "t": tipo,
                    "v": valor, "vmin": valor, "vmax": valor, "m": MUESTRAS_FIXTURE,
                })  # fmt: skip
            t += VENTANA
    db.execute(
        text("""
        INSERT INTO telemetry_averages
               (network_id, node_id, window_start, window_end, sensor_type, mean_value, min_value, max_value, samples)
        VALUES (:r, :n, :i, :f, :t, :v, :vmin, :vmax, :m)
    """),
        filas,
    )
    return {
        "red_id": red_id,
        "filas": len(filas),
        "sensores": [{"nodo_id": n, "tipo": t, "caso": c} for (t, c), n in zip(CASOS, nodos, strict=True)],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--red", type=int, required=True, help="id de la red")
    p.add_argument("--limpiar", action="store_true", help="solo borra la telemetría de prueba")
    args = p.parse_args(argv)
    if os.getenv("APP_ENV", "").lower() == "production":
        print("❌ La telemetría de prueba no se siembra en producción (APP_ENV=production).", file=sys.stderr)
        return 2

    from api.core import rls
    from api.core.database import SessionLocal

    rls.use_defaults(rls.SYSTEM)
    db = SessionLocal()
    try:
        if args.limpiar:
            print(f"Borradas {limpiar(db, args.red)} filas de telemetría de prueba de la red {args.red}")
        else:
            r = sembrar(db, args.red)
            print(f"Sembradas {r['filas']} filas de telemetría de PRUEBA en la red {args.red}:")
            for s in r["sensores"]:
                print(f"  {s['nodo_id']:<24} {s['tipo']:<8} {s['caso']}")
        db.commit()
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
