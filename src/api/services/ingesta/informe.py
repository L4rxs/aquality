# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Informe previo de un ``.inp`` y georreferencia final (F25).

El informe se arma **antes** de crear o reemplazar una red y dice, sin
inventar nada, qué se encontró y qué hará la plataforma con cada cosa:

- archivo: nombre, tamaño, SHA-256, codificación detectada;
- modelo: unidades de caudal, fórmula de pérdidas, modelo de demanda (DDA o
  PDA), pasos de tiempo, calidad;
- elementos: nudos, embalses, tanques, tuberías, válvulas por tipo, bombas,
  patrones, curvas, controles, reglas, emisores, fuentes de calidad;
- coordenadas: sistema detectado, candidatos si hay ambigüedad, coordenadas
  locales o ausentes, y nodos de referencia para los puntos de control;
- diagnóstico topológico (agregado por código, con ejemplos);
- sectores declarados en ``[TAGS]`` (paso 0A de F27);
- simulación de prueba con EPANET de la ventana más larga que usa la plataforma;
- si el título dice "demostración", la sugerencia de marcar la red como tal
  (el usuario confirma);
- ``respetado`` y ``no_soportado``: lo que se simula tal cual y lo que se
  aparta, se ignora o se adapta, con su efecto.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import tempfile
import time
from collections.abc import Callable, Sequence
from typing import Any

import networkx as nx

from api.services.ingesta import crs as crs_mod
from api.services.ingesta.lector import ModeloLeido, leer_inp
from api.services.ingesta.secciones import (
    SECCIONES_SOLO_DIBUJO,
    SECCIONES_SOLO_EPANET,
    ids_con_coordenadas,
    lineas_de,
)
from api.services.ingesta.sectores import aviso_tags_sin_comillas, resumen_sectores

logger = logging.getLogger(__name__)

LIMITE_EJEMPLOS = 20
MAX_BYTES_ID_EPANET = 31
PASO_RESULTADOS_S = 3600
PATRON_DEMOSTRACION = re.compile(r"\bdemostraci[oó]n\b|\bdemo\b", re.IGNORECASE)
# Avisa el avance del análisis: (etapa, porcentaje 0–100, mensaje para el usuario)
Progreso = Callable[[str, int, str], None]
MODELOS_DEMANDA = {"DD": "DDA", "DDA": "DDA", "PDD": "PDA", "PDA": "PDA"}
FORMULAS = {"H-W": "Hazen-Williams", "D-W": "Darcy-Weisbach", "C-M": "Chezy-Manning"}


def sha256_bytes(contenido: bytes) -> str:
    """SHA-256 en hexadecimal."""
    return hashlib.sha256(contenido).hexdigest()


def _horas(segundos: float | int | None) -> str | None:
    if segundos is None:
        return None
    s = int(segundos)
    return f"{s // 3600}:{(s % 3600) // 60:02d}"


# ─── Coordenadas ────────────────────────────────────────────────────────────


def puntos_del_modelo(leido: ModeloLeido) -> tuple[list[tuple[float, float]], set[str]]:
    """Coordenadas crudas de los nodos con fila en ``[COORDINATES]`` (más vértices) y esos ids."""
    wn = leido.wn
    con = ids_con_coordenadas(leido.seccionado) & set(wn.node_name_list)
    pts = [tuple(map(float, wn.get_node(n).coordinates)) for n in con]
    for enl in wn.link_name_list:
        pts.extend((float(v[0]), float(v[1])) for v in (getattr(wn.get_link(enl), "vertices", None) or []))
    return [(p[0], p[1]) for p in pts], con


def _nodos_referencia(leido: ModeloLeido, con: set[str]) -> list[dict[str, Any]]:
    """Nodos fáciles de ubicar en terreno (embalses y tanques) y los extremos de la red."""
    wn = leido.wn
    refs: list[str] = [n for n in list(wn.reservoir_name_list) + list(wn.tank_name_list) if n in con][:8]
    if con:
        coords = {n: wn.get_node(n).coordinates for n in con}
        for clave in (
            lambda n: coords[n][0],
            lambda n: -coords[n][0],
            lambda n: coords[n][1],
            lambda n: -coords[n][1],
        ):
            extremo = min(con, key=clave)
            if extremo not in refs:
                refs.append(extremo)
    return [
        {
            "id": n,
            "tipo": wn.get_node(n).node_type.lower(),
            "x": float(wn.get_node(n).coordinates[0]),
            "y": float(wn.get_node(n).coordinates[1]),
        }
        for n in refs
    ]


def informe_coordenadas(leido: ModeloLeido) -> dict[str, Any]:
    """Estado de las coordenadas: detectado, ambiguo, locales o sin coordenadas."""
    puntos, con = puntos_del_modelo(leido)
    total = len(leido.wn.node_name_list)
    base: dict[str, Any] = {
        "nodos_con_coordenadas": len(con),
        "nodos_sin_coordenadas": total - len(con),
        "extension": None,
        "candidatos": [],
        "crs_detectado": None,
        "nodos_referencia": [],
    }
    if not crs_mod.coordenadas_utiles(puntos):
        base["estado"] = "sin_coordenadas"
        base["mensaje"] = "El modelo no tiene coordenadas: la red se importará y se simulará, pero no tendrá mapa."
        return base
    xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
    base["extension"] = {"xmin": min(xs), "ymin": min(ys), "xmax": max(xs), "ymax": max(ys)}
    base["nodos_referencia"] = _nodos_referencia(leido, con)
    cands = crs_mod.candidatos(puntos)
    base["candidatos"] = [c.como_dict() for c in cands]
    if len(cands) == 1:
        base["estado"] = "detectado"
        base["crs_detectado"] = cands[0].codigo
        base["mensaje"] = f"Sistema detectado: {cands[0].codigo} ({cands[0].nombre})."
    elif cands:
        base["estado"] = "ambiguo"
        base["mensaje"] = (
            f"Las coordenadas caen en Colombia con {len(cands)} sistemas distintos (en sitios distintos): "
            "elija el correcto."
        )
    else:
        base["estado"] = "locales"
        base["mensaje"] = (
            "Las coordenadas no corresponden a ningún sistema MAGNA-SIRGAS ni WGS84 en Colombia "
            "(coordenadas locales): georreferencie la red con dos o más puntos de control, o impórtela sin mapa."
        )
    if base["nodos_sin_coordenadas"]:
        base["mensaje"] += f" {base['nodos_sin_coordenadas']} nodos no tienen coordenadas y no se dibujarán."
    return base


def resolver_georreferencia(
    leido: ModeloLeido,
    crs: str | None = None,
    puntos_control: Sequence[dict[str, Any]] | None = None,
    sin_mapa: bool = False,
) -> dict[str, Any]:
    """
    Georreferencia final a partir de la decisión del usuario.

    Prioridad: puntos de control, sistema elegido, sistema detectado. Con
    coordenadas ambiguas o locales sin decisión lanza `crs_mod.ErrorCRS` con
    lo que falta. ``sin_mapa`` importa la red sin geometría a propósito.
    """
    puntos, _ = puntos_del_modelo(leido)
    if sin_mapa or not crs_mod.coordenadas_utiles(puntos):
        return {"metodo": "sin_coordenadas"}
    if puntos_control:
        wn = leido.wn
        completos: list[dict[str, Any]] = []
        for i, p in enumerate(puntos_control, start=1):
            q = dict(p)
            if q.get("nodo") is not None and (q.get("x") is None or q.get("y") is None):
                nodo = str(q["nodo"])
                if nodo not in wn.node_name_list:
                    raise crs_mod.ErrorCRS(f"Punto de control {i}: el nodo '{nodo}' no existe en el modelo")
                q["x"], q["y"] = (float(v) for v in wn.get_node(nodo).coordinates)
            completos.append(q)
        ajuste = crs_mod.ajustar_semejanza(crs_mod.leer_puntos(completos))
        georef = ajuste.como_dict()
        georef["puntos"] = completos
        transformar = crs_mod.transformador(georef)
        assert transformar is not None
        xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
        for x, y in crs_mod.muestra(list(zip(xs, ys, strict=True))):
            if not crs_mod.en_colombia(*transformar(x, y)):
                raise crs_mod.ErrorCRS(
                    "Con estos puntos de control la red queda fuera de Colombia: revise las coordenadas de los puntos"
                )
        return georef
    if crs:
        sistema = crs_mod.validar_elegido(crs, puntos)
        return {"metodo": "epsg", "crs": sistema.codigo}
    cands = crs_mod.candidatos(puntos)
    if len(cands) == 1:
        return {"metodo": "epsg", "crs": cands[0].codigo}
    if cands:
        raise crs_mod.ErrorCRS(
            "El sistema de coordenadas es ambiguo; elija uno de los candidatos",
            {"crs_candidatos": [c.codigo for c in cands], "requiere_crs": True},
        )
    raise crs_mod.ErrorCRS(
        "Coordenadas locales: indique dos o más puntos de control o confirme importar la red sin mapa",
        {"crs_candidatos": [], "requiere_puntos_control": True},
    )


# ─── Modelo, elementos y fidelidad ──────────────────────────────────────────


def _opciones(wn: Any) -> dict[str, Any]:
    hid = wn.options.hydraulic
    tiempo = wn.options.time
    calidad = wn.options.quality
    modelo_demanda = MODELOS_DEMANDA.get(str(hid.demand_model).upper(), str(hid.demand_model))
    formula = str(hid.headloss).upper()
    return {
        "unidades_caudal": str(hid.inpfile_units).upper(),
        "formula_perdidas": formula,
        "formula_nombre": FORMULAS.get(formula, formula),
        "modelo_demanda": modelo_demanda,
        "pdd": (
            {
                "presion_minima": hid.minimum_pressure,
                "presion_requerida": hid.required_pressure,
                "exponente": hid.pressure_exponent,
            }
            if modelo_demanda == "PDA"
            else None
        ),
        "multiplicador_demanda": hid.demand_multiplier,
        "exponente_emisores": hid.emitter_exponent,
        "tiempos": {
            "duracion_s": tiempo.duration,
            "paso_hidraulico_s": tiempo.hydraulic_timestep,
            "paso_patron_s": tiempo.pattern_timestep,
            "paso_reporte_s": tiempo.report_timestep,
            "inicio_reporte_s": tiempo.report_start,
            "paso_calidad_s": tiempo.quality_timestep,
            "hora_inicio_s": tiempo.start_clocktime,
            "duracion": _horas(tiempo.duration),
            "paso_hidraulico": _horas(tiempo.hydraulic_timestep),
        },
        "calidad": {"parametro": str(calidad.parameter).upper(), "quimico": calidad.chemical_name or None},
    }


def _elementos(leido: ModeloLeido) -> dict[str, Any]:
    wn = leido.wn
    sec = leido.seccionado
    emisores = sum(1 for j in wn.junction_name_list if (wn.get_node(j).emitter_coefficient or 0) > 0)
    multiples = sum(1 for j in wn.junction_name_list if len(wn.get_node(j).demand_timeseries_list) > 1)
    reglas = sum(1 for _, d in sec.secciones.get("[RULES]", []) if d.upper().startswith("RULE"))
    valvulas: dict[str, int] = {}
    for v in wn.valve_name_list:
        t = str(wn.get_link(v).valve_type).upper()
        valvulas[t] = valvulas.get(t, 0) + 1
    return {
        "nudos": len(wn.junction_name_list),
        "embalses": len(wn.reservoir_name_list),
        "tanques": len(wn.tank_name_list),
        "tuberias": len(wn.pipe_name_list),
        "valvulas": len(wn.valve_name_list),
        "valvulas_por_tipo": valvulas,
        "bombas": len(wn.pump_name_list),
        "patrones": len(wn.pattern_name_list),
        "curvas": len(wn.curve_name_list),
        "controles": lineas_de(sec, "[CONTROLS]"),
        "reglas": reglas,
        "emisores": emisores,
        "nudos_con_varias_demandas": multiples,
        "fuentes_calidad": len(wn.source_name_list),
        "tramos_con_vertices": sum(1 for e in wn.link_name_list if getattr(wn.get_link(e), "vertices", None)),
    }


def _fidelidad(leido: ModeloLeido, opciones: dict[str, Any], elementos: dict[str, Any]) -> dict[str, list[Any]]:
    """Qué se respeta tal cual y qué no se soporta o se adapta (con su efecto)."""
    respetado: list[str] = []
    no_soportado: list[dict[str, str]] = []

    def ns(elemento: str, detalle: str, efecto: str) -> None:
        no_soportado.append({"elemento": elemento, "detalle": detalle, "efecto": efecto})

    respetado.append(
        f"Unidades {opciones['unidades_caudal']} y fórmula {opciones['formula_nombre']}: la plataforma "
        "convierte todo a SI (l/s, m, mm, mca) sin cambiar el modelo."
    )
    if opciones["modelo_demanda"] == "PDA":
        respetado.append("Demanda dependiente de la presión (PDA) con los parámetros del modelo.")
    else:
        respetado.append("Demanda fija (DDA), como indica el modelo.")
    for clave, singular, plural in (
        ("controles", "control simple", "controles simples"),
        ("reglas", "regla", "reglas"),
        ("curvas", "curva", "curvas"),
        ("emisores", "emisor (fuga dependiente de la presión)", "emisores (fugas dependientes de la presión)"),
        ("fuentes_calidad", "fuente de calidad", "fuentes de calidad"),
    ):
        if elementos[clave]:
            respetado.append(f"{elementos[clave]} {singular if elementos[clave] == 1 else plural}.")
    if elementos["valvulas_por_tipo"]:
        tipos = ", ".join(f"{t} {n}" for t, n in sorted(elementos["valvulas_por_tipo"].items()))
        respetado.append(f"Válvulas de todos los tipos del modelo: {tipos}.")
    if elementos["valvulas"]:
        respetado.append(
            f"Válvulas ({elementos['valvulas']}): EPANET no define su longitud ni su rugosidad; "
            "la ficha dirá «Sin datos»."
        )
    if elementos["bombas"]:
        respetado.append(
            f"Bombas ({elementos['bombas']}): EPANET no define su longitud, diámetro ni rugosidad; "
            "la ficha dirá «Sin datos»."
        )
    parametro = opciones["calidad"]["parametro"]
    if parametro in ("AGE", "CHEMICAL", "TRACE"):
        respetado.append(f"Calidad del agua ({parametro}): se simula y se guarda cada hora.")
    if elementos["nudos_con_varias_demandas"]:
        respetado.append(
            f"{elementos['nudos_con_varias_demandas']} nudos con varias categorías de demanda: se simulan todas; "
            "la tabla de nodos guarda la suma."
        )

    for seccion, lineas in leido.seccionado.ignoradas.items():
        ns(
            seccion,
            SECCIONES_SOLO_EPANET.get(seccion, "Sección que EPANET 2.2/WNTR no reconoce."),
            f"Se ignora ({lineas} {'línea' if lineas == 1 else 'líneas'} de datos); el resto del modelo se importa.",
        )
    for ap in leido.lineas_apartadas:
        ns(
            f"{ap['seccion']} línea {ap['linea']}",
            f"«{ap['texto']}»: {ap['motivo']}",
            "Se ignora esa línea (opción no soportada por EPANET 2.2/WNTR).",
        )
    for seccion in SECCIONES_SOLO_DIBUJO:
        if lineas_de(leido.seccionado, seccion):
            ns(seccion, "Solo dibujo en EPANET (etiquetas, fondo o etiquetas de clasificación).", "No se usa.")
    if lineas_de(leido.seccionado, "[ENERGY]"):
        ns("[ENERGY]", "Precios y eficiencias de energía.", "Se simula, pero Aquality no informa costos de energía.")
    t = opciones["tiempos"]
    if (t["duracion_s"] or 0) != 24 * 3600:
        ns(
            "Duración",
            f"El modelo pide {t['duracion'] or '0:00'} h.",
            "Aquality simula ventanas móviles de 24 h desde la hora 0 del patrón (resultados horarios).",
        )
    else:
        respetado.append("Duración de 24 h.")
    if 0 < (t["paso_hidraulico_s"] or 0) < PASO_RESULTADOS_S:
        respetado.append(f"Paso hidráulico de {t['paso_hidraulico']} h (los resultados se guardan cada hora).")
    if (t["paso_hidraulico_s"] or 0) > PASO_RESULTADOS_S:
        ns(
            "Paso hidráulico",
            f"El modelo usa {t['paso_hidraulico']} h.",
            "Se reduce a 1 h para guardar resultados cada hora (como hace EPANET con el paso de reporte).",
        )
    if t["paso_reporte_s"] != PASO_RESULTADOS_S or (t["inicio_reporte_s"] or 0) != 0:
        ns(
            "Reporte",
            f"Paso de reporte {_horas(t['paso_reporte_s'])} h desde {_horas(t['inicio_reporte_s'])} h.",
            "Los resultados se guardan cada hora desde la hora 0; los pasos hidráulicos del modelo se conservan.",
        )
    largos = [
        n
        for n in list(leido.wn.node_name_list) + list(leido.wn.link_name_list)
        if len(n.encode("utf-8")) > MAX_BYTES_ID_EPANET
    ]
    if largos:
        ns(
            "Identificadores",
            f"{len(largos)} identificadores pasan de {MAX_BYTES_ID_EPANET} bytes en UTF-8 (p. ej. {largos[0]}).",
            "EPANET los admite hasta 31 caracteres; la simulación puede fallar: revise la simulación de prueba.",
        )
    if leido.avisos_wntr:
        ns("Avisos de lectura", "; ".join(leido.avisos_wntr[:5]), "Revise que el modelo diga lo esperado.")
    return {"respetado": respetado, "no_soportado": no_soportado}


# ─── Diagnóstico topológico y simulación de prueba ──────────────────────────


def _diagnostico(leido: ModeloLeido, coordenadas: dict[str, Any]) -> dict[str, Any]:
    """Problemas agregados por código (con ejemplos); bloqueantes y advertencias."""
    wn = leido.wn
    grupos: dict[str, dict[str, Any]] = {}

    def add(codigo: str, severidad: str, mensaje: str, elemento: str) -> None:
        g = grupos.setdefault(codigo, {"codigo": codigo, "severidad": severidad, "mensaje": mensaje, "total": 0})
        g["total"] += 1
        g.setdefault("ejemplos", [])
        if len(g["ejemplos"]) < LIMITE_EJEMPLOS:
            g["ejemplos"].append(elemento)

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for e in wn.link_name_list:
        link = wn.get_link(e)
        g.add_edge(link.start_node_name, link.end_node_name)
    for n in wn.node_name_list:
        if g.degree(n) == 0:
            add("NODO_HUERFANO", "advertencia", "Nodo sin ningún enlace", n)
    fuentes = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    if not fuentes:
        add("SIN_FUENTE", "bloqueante", "El modelo no tiene embalses ni tanques", "-")
    for comp in nx.connected_components(g):
        if len(comp) > 1 and not comp & fuentes and fuentes:
            add(
                "COMPONENTE_SIN_FUENTE",
                "advertencia",
                "Grupo de nodos sin embalse ni tanque (queda sin agua)",
                f"{len(comp)} nodos: {', '.join(sorted(comp)[:3])}",
            )
    for e in wn.pipe_name_list:
        p = wn.get_link(e)
        if not (p.length > 0):
            add("LONGITUD_NO_POSITIVA", "bloqueante", "Longitud nula o negativa", e)
        if not (p.diameter > 0) or math.isnan(p.diameter):
            add("DIAMETRO_NO_POSITIVO", "bloqueante", "Diámetro nulo o negativo", e)
        if not (p.roughness > 0):
            add("RUGOSIDAD_NO_POSITIVA", "bloqueante", "Rugosidad nula o negativa", e)
    for e in wn.valve_name_list:
        if not (wn.get_link(e).diameter > 0):
            add("VALVULA_SIN_DIAMETRO", "advertencia", "Válvula sin diámetro: quedará «Sin datos»", e)
    cota_cero = [j for j in wn.junction_name_list if float(wn.get_node(j).elevation) == 0.0]
    if cota_cero and len(cota_cero) == len(wn.junction_name_list):
        # F27b: un modelo sin elevaciones no es "unos nudos sin dato": las presiones que calcule
        # EPANET no corresponden al terreno. Se dice una vez y con claridad.
        add(
            "COTA_CERO_EN_TODOS",
            "advertencia",
            f"Los {len(cota_cero)} nudos tienen cota 0 m: el modelo no trae elevaciones y las presiones "
            "calculadas no corresponden al terreno. Cargue las cotas antes de usar presiones o alertas",
            "todos los nudos",
        )
    else:
        for j in cota_cero:
            add("COTA_CERO", "advertencia", "Cota igual a 0 m: verificar si falta el dato", j)
    if coordenadas["nodos_sin_coordenadas"] and coordenadas["estado"] != "sin_coordenadas":
        con = ids_con_coordenadas(leido.seccionado)
        for n in wn.node_name_list:
            if n not in con:
                add("NODO_SIN_COORDENADAS", "advertencia", "Nodo sin coordenadas: no se dibujará", n)
    problemas = sorted(grupos.values(), key=lambda p: (p["severidad"] != "bloqueante", p["codigo"]))
    bloq = sum(1 for p in problemas if p["severidad"] == "bloqueante")
    return {
        "problemas": problemas,
        "bloqueantes": bloq,
        "advertencias": len(problemas) - bloq,
        "componentes": nx.number_connected_components(g),
    }


def simulacion_prueba(wn: Any) -> dict[str, Any]:
    """
    Simula con EPANET las 48 h más largas que usa la plataforma (ventana móvil).

    Así se detecta antes de crear la red un modelo que EPANET detiene (p. ej.
    ``UNBALANCED STOP``) o que no converge en alguna hora. Los tiempos del
    modelo se dejan como estaban.
    """
    from epanet.simulator import VENTANA_MAXIMA_H, SimulationError, ajustar_tiempos, correr_epanet

    t = wn.options.time
    guardado = (t.duration, t.hydraulic_timestep, t.report_timestep, t.report_start)
    inicio = time.perf_counter()
    sin_convergencia: list[str] = []
    try:
        ajustar_tiempos(wn, VENTANA_MAXIMA_H)
        with tempfile.TemporaryDirectory(prefix="aq_prueba_") as d:
            resultados, sin_convergencia = correr_epanet(wn, d)
        ok = resultados.node["pressure"].shape[0] > 0
        mensaje = f"EPANET resolvió {VENTANA_MAXIMA_H} h del modelo." if ok else "EPANET no devolvió resultados."
        if ok and sin_convergencia:
            mensaje += f" Sin convergencia en: {', '.join(sin_convergencia[:5])} (revise el modelo)."
    except SimulationError as exc:
        ok, mensaje = False, str(exc)
    except Exception as exc:  # noqa: BLE001 - EPANET lanza varios tipos; se informa el mensaje
        logger.warning("Simulación de prueba fallida", exc_info=True)
        ok, mensaje = False, f"EPANET no pudo resolver el modelo: {str(exc).splitlines()[0]}"
    finally:
        t.duration, t.hydraulic_timestep, t.report_timestep, t.report_start = guardado
    return {
        "ok": ok,
        "mensaje": mensaje,
        "horas": VENTANA_MAXIMA_H,
        "sin_convergencia": sin_convergencia,
        "segundos": round(time.perf_counter() - inicio, 3),
    }


LARGO_MAXIMO_NOMBRE = 100  # el de ``schemas.redes`` (columna de la red)


def _nombre_completo(leido: ModeloLeido, nombre_archivo: str) -> str:
    titulo = leido.seccionado.secciones.get("[TITLE]", [])
    if titulo and titulo[0][1].strip():
        return titulo[0][1].strip()
    base = os.path.splitext(os.path.basename(nombre_archivo or "red"))[0]
    return base.replace("_", " ").strip() or "Red"


def nombre_sugerido(leido: ModeloLeido, nombre_archivo: str) -> str:
    """Primera línea de ``[TITLE]`` o el nombre del archivo sin extensión (hasta 100 caracteres)."""
    return _nombre_completo(leido, nombre_archivo)[:LARGO_MAXIMO_NOMBRE].rstrip()


def aviso_nombre(leido: ModeloLeido, nombre_archivo: str) -> dict[str, Any] | None:
    """F27b: si el nombre sugerido se recortó, el informe lo dice (antes se cortaba sin avisar)."""
    completo = _nombre_completo(leido, nombre_archivo)
    if len(completo) <= LARGO_MAXIMO_NOMBRE:
        return None
    return {
        "codigo": "NOMBRE_RECORTADO",
        "severidad": "advertencia",
        "mensaje": (
            f"El nombre del modelo tiene {len(completo)} caracteres y la red admite {LARGO_MAXIMO_NOMBRE}: "
            "se propone recortado. Revíselo antes de confirmar"
        ),
        "total": 1,
        "ejemplos": [completo[:200]],
    }


def sugiere_demostracion(leido: ModeloLeido) -> bool:
    """¿El título del modelo dice "demostración" (o "demo")? Solo propone la casilla; el usuario confirma."""
    titulo = " ".join(t for _, t in leido.seccionado.secciones.get("[TITLE]", []))
    return bool(PATRON_DEMOSTRACION.search(titulo))


def _sin_progreso(etapa: str, porcentaje: int, mensaje: str) -> None:
    """Progreso por defecto: solo el log."""


def construir_informe(
    contenido: bytes,
    nombre_archivo: str,
    leido: ModeloLeido | None = None,
    progreso: Progreso | None = None,
) -> dict[str, Any]:
    """Lee el archivo y arma el informe previo completo (no escribe nada).

    ``progreso`` recibe cada etapa (lectura, coordenadas, diagnóstico,
    simulación de prueba) para que la tarea asíncrona la muestre; cada etapa
    queda además en el log con su duración.
    """
    avisar = progreso or _sin_progreso
    inicio = time.perf_counter()

    def etapa(nombre: str, porcentaje: int, mensaje: str) -> None:
        logger.info(
            "Informe previo %s: %s (%s %%, %.1f s)", nombre_archivo, nombre, porcentaje, time.perf_counter() - inicio
        )
        avisar(nombre, porcentaje, mensaje)

    if leido is None:
        etapa("lectura", 5, "Leyendo el archivo (codificación, secciones y modelo)")
        leido = leer_inp(contenido)
    opciones = _opciones(leido.wn)
    elementos = _elementos(leido)
    etapa("coordenadas", 20, f"Detectando el sistema de coordenadas de {len(leido.wn.node_name_list)} nodos")
    coordenadas = informe_coordenadas(leido)
    etapa("diagnostico", 35, "Diagnóstico topológico y sectores")
    diagnostico = _diagnostico(leido, coordenadas)
    recorte = aviso_nombre(leido, nombre_archivo)
    if recorte:
        diagnostico["problemas"].append(recorte)
        diagnostico["advertencias"] += 1
    etiquetas = aviso_tags_sin_comillas(leido.tags_sin_comillas)
    if etiquetas:
        diagnostico["problemas"].append(etiquetas)
        diagnostico["advertencias"] += 1
    sectores = resumen_sectores(leido.wn)
    etapa("simulacion", 45, "Simulación de prueba con EPANET (la ventana más larga que usa la plataforma)")
    prueba = simulacion_prueba(leido.wn)
    fidelidad = _fidelidad(leido, opciones, elementos)
    apto = diagnostico["bloqueantes"] == 0 and prueba["ok"]
    etapa("listo", 100, "Informe previo listo")
    return {
        "archivo": {
            "nombre": nombre_archivo,
            "bytes": len(contenido),
            "sha256": sha256_bytes(contenido),
            "codificacion": leido.decodificado.codificacion,
            "codificacion_detalle": leido.decodificado.detalle,
            "lineas": leido.decodificado.texto.count("\n") + 1,
            "normalizado_utf8": leido.decodificado.codificacion != "UTF-8"
            or leido.decodificado.bom
            or bool(leido.seccionado.ignoradas)
            or bool(leido.lineas_apartadas),
        },
        "nombre_sugerido": nombre_sugerido(leido, nombre_archivo),
        "modelo": opciones,
        "elementos": elementos,
        "coordenadas": coordenadas,
        "diagnostico": diagnostico,
        "sectores": sectores,
        "simulacion_prueba": prueba,
        "sugerir_demostracion": sugiere_demostracion(leido),
        "segundos_analisis": round(time.perf_counter() - inicio, 2),
        "respetado": fidelidad["respetado"],
        "no_soportado": fidelidad["no_soportado"],
        "apto": apto,
    }
