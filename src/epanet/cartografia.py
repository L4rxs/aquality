# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Datos de la cartografía de la red que salen de la simulación (F24a).

- **Caudal y velocidad por enlace** (``caudales_tuberia``): el caudal medio con
  signo de la ventana simulada (L/s; positivo de ``nodo_inicio`` a ``nodo_fin``,
  el sentido en que está dibujada la tubería) y la velocidad media en valor
  absoluto (m/s). El mapa anima el flujo con ellos. Sin simulación no hay fila
  y el mapa no dibuja flujo (no se inventa un sentido).
- **Atributos del modelo para la simbología** de redes importadas antes de F24a:
  tipo, estado inicial y consigna de las válvulas y la etiqueta ``[TAGS]`` de
  cada nudo. La importación nueva ya los guarda; aquí solo se completan los que
  faltan.

Cada vez que se escriben caudales cambia ``redes.teselas_version``: la URL de
las teselas cambia y ni Martin ni el navegador sirven el flujo anterior.
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

_COLUMNAS_CAUDALES = (
    ("tuberia_id", "text"),
    ("caudal_lps", "float8"),
    ("velocidad_ms", "float8"),
)


def caudales_medios(results: Any, desde_s: int, hasta_s: int) -> dict[str, tuple[float, float]]:
    """``{enlace: (caudal medio L/s con signo, velocidad media absoluta m/s)}`` en ``[desde_s, hasta_s)``.

    Si la ventana no tiene pasos (resultados más cortos), se usa toda la simulación.
    """
    caudal = results.link["flowrate"]
    velocidad = results.link.get("velocity")
    sel = (caudal.index >= desde_s) & (caudal.index < hasta_s)
    if not sel.any():
        sel = caudal.index >= 0
    q = caudal.loc[sel].mean(axis=0) * 1000.0  # m3/s -> L/s
    v = velocidad.loc[sel].abs().mean(axis=0) if velocidad is not None else None
    salida: dict[str, tuple[float, float]] = {}
    for enlace in caudal.columns:
        qe = float(q[enlace])
        ve = float(v[enlace]) if v is not None else 0.0
        if qe != qe or ve != ve:  # NaN: EPANET no dio valor; no se guarda
            continue
        salida[str(enlace)] = (qe, ve)
    return salida


def red_sin_caudales(db: Session, red_id: int) -> bool:
    """¿La red todavía no tiene ningún caudal guardado?"""
    return (
        db.execute(text("SELECT NOT EXISTS (SELECT 1 FROM caudales_tuberia WHERE red_id = :r)"), {"r": red_id}).scalar()
        is True
    )


def guardar_caudales(
    db: Session, red_id: int, simulacion_id: int | None, caudales: dict[str, tuple[float, float]]
) -> int:
    """Reemplaza los caudales de la red y cambia su ``teselas_version``. No confirma la transacción."""
    from api.core.copia import copiar_filas, crear_tabla_temporal

    db.execute(text("DELETE FROM caudales_tuberia WHERE red_id = :r"), {"r": red_id})
    if caudales:
        crear_tabla_temporal(db, "_carga_caudales", _COLUMNAS_CAUDALES)
        copiar_filas(db, "_carga_caudales", _COLUMNAS_CAUDALES, ((k, q, v) for k, (q, v) in caudales.items()))
        db.execute(
            text("""
            INSERT INTO caudales_tuberia (red_id, tuberia_id, caudal_lps, velocidad_ms, simulacion_id)
            SELECT :r, c.tuberia_id, c.caudal_lps, c.velocidad_ms, :s
              FROM _carga_caudales c
              JOIN tuberias t ON t.red_id = :r AND t.id = c.tuberia_id
        """),
            {"r": red_id, "s": simulacion_id or None},
        )
    db.execute(
        text(
            "UPDATE redes SET teselas_version = substr(md5(random()::text || clock_timestamp()::text), 1, 12) "
            "WHERE id = :r"
        ),
        {"r": red_id},
    )
    return len(caudales)


def completar_atributos(db: Session, red_id: int, wn: Any) -> dict[str, int]:
    """Completa tipo, estado y consigna de válvulas y etiquetas de nudos que falten (redes anteriores a F24a)."""
    from epanet.importer import _atributos_valvula, _etiqueta

    enlaces = []
    for nombre in list(wn.valve_name_list) + list(wn.pipe_name_list) + list(wn.pump_name_list):
        link = wn.get_link(nombre)
        tipo = str(link.link_type).lower()
        tv, estado, consigna = _atributos_valvula(link, tipo)
        if tv or estado or consigna is not None:
            enlaces.append({"r": red_id, "id": nombre, "tv": tv, "e": estado, "c": consigna})
    nudos = [{"r": red_id, "id": n, "et": _etiqueta(wn.get_node(n))} for n in wn.node_name_list]
    nudos = [n for n in nudos if n["et"]]
    if enlaces:
        db.execute(
            text("""
            UPDATE tuberias SET tipo_valvula = COALESCE(tipo_valvula, :tv),
                                estado_inicial = COALESCE(estado_inicial, :e),
                                consigna = COALESCE(consigna, :c)
             WHERE red_id = :r AND id = :id
               AND (tipo_valvula IS NULL OR estado_inicial IS NULL OR consigna IS NULL)
        """),
            enlaces,
        )
    if nudos:
        db.execute(
            text("UPDATE nodos SET etiqueta = :et WHERE red_id = :r AND id = :id AND etiqueta IS NULL"),
            nudos,
        )
    return {"enlaces": len(enlaces), "nudos": len(nudos)}


def actualizar_cartografia(
    db: Session,
    red_id: int,
    simulacion_id: int | None,
    wn: Any,
    results: Any,
    desde_s: int,
    hasta_s: int,
    ventana_reescrita: bool,
) -> int | None:
    """Escribe los caudales si se reescribió la ventana o la red no tiene; devuelve cuántos (``None``: no tocó nada)."""
    if not ventana_reescrita and not red_sin_caudales(db, red_id):
        return None
    if red_sin_caudales(db, red_id):
        completar_atributos(db, red_id, wn)
    n = guardar_caudales(db, red_id, simulacion_id, caudales_medios(results, desde_s, hasta_s))
    logger.info("Caudales del mapa: red=%s enlaces=%s simulacion=%s", red_id, n, simulacion_id)
    return n
