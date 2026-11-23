"""
Análisis de cierre de una tubería en el backend (F4).

Reemplaza el análisis que corría en el navegador con epanet-js (WASM), que
cortaba la red en 1000 nodos y tuberías y, en v9 (1592 nodos), devolvía un
resultado incompleto sin avisar. Aquí:

1. **Válvulas de aislamiento** (`buscar_aislamiento`, puerto de
   `findIsolationValves` de `src/lib/watermain/shutdownAnalysis.ts`, ahora
   sobre la topología real con networkx): desde los dos extremos de la tubería
   se recorre la red por tuberías abiertas; cada válvula o bomba que se
   encuentra es frontera del segmento. El tramo queda aislado con válvulas del
   modelo solo si hay frontera y el segmento no contiene una fuente (embalse o
   tanque). El TS de antes **inventaba** dos "válvulas virtuales" en los
   extremos; aquí, si el modelo no tiene válvulas que aíslen el tramo, se dice
   así y se cierra solo la tubería, rotulado como tal.
2. **Simulación** con WNTR (EpanetSimulator, EPANET 2.2) del modelo base y
   del modelo con los cierres, aplicados con `_aplicar_modificacion` de
   `api.tasks.scenarios` (LinkStatus.Closed, la misma lógica de los
   escenarios what-if).
3. **Resultado por nodo, para TODOS los nodos** del modelo: presión mínima
   base y con el cierre, peor Δ y su hora. Un nodo que queda sin camino a
   ninguna fuente se declara "sin servicio" por topología: su presión con el
   cierre es `None` (con demanda fija, EPANET devuelve en esos nodos valores
   sin sentido físico, del orden de -10⁶ mca, que no se muestran).

La presión mínima normativa viene de `audit_rules` (Art. 61, según la
población de la red), leída por `ServicioNormativo` (F5); no hay umbrales de presión fijos en este módulo. La
única constante es la tolerancia numérica para decir que la presión "cambió".
"""
from __future__ import annotations

import math
import os
from collections import deque
from typing import Any, Dict, Iterable, List, Optional, Set

# Diferencia que se considera ruido numérico entre dos simulaciones (mca).
# No es un umbral normativo: solo separa "sin cambio" de "con caída".
TOLERANCIA_MCA = 0.1

ESTADOS = ("sin_servicio", "bajo_minimo", "con_caida", "ya_bajo_minimo", "sin_cambio", "fuente")


def _r(valor: Optional[float], nd: int = 2) -> Optional[float]:
    if valor is None:
        return None
    v = float(valor)
    return None if math.isnan(v) or math.isinf(v) else round(v, nd)


def _tipo_enlace(link) -> str:
    return {"Pipe": "tuberia", "Valve": "valvula", "Pump": "bomba"}.get(link.link_type, link.link_type.lower())


def _cerrado_en_modelo(link) -> bool:
    from wntr.network import LinkStatus
    return link.initial_status == LinkStatus.Closed


def buscar_aislamiento(wn, tuberia_id: str) -> Dict[str, Any]:
    """
    Busca, en la topología real del modelo, las válvulas que aíslan la tubería.

    Devuelve el modo (`valvulas_del_modelo` o `solo_tuberia`), los elementos
    que se cierran en realidad, el segmento que queda aislado y un mensaje
    para el usuario. Nunca agrega válvulas que no estén en el modelo.
    """
    if tuberia_id not in wn.link_name_list:
        raise ValueError(f"La tubería '{tuberia_id}' no existe en el modelo de la red")
    tubo = wn.get_link(tuberia_id)
    if tubo.link_type != "Pipe":
        raise ValueError(f"'{tuberia_id}' es una {_tipo_enlace(tubo)}, no una tubería")

    grafo = wn.to_graph().to_undirected()
    segmento_nodos: Set[str] = {tubo.start_node_name, tubo.end_node_name}
    segmento_tubos: Set[str] = {tuberia_id}
    frontera: Dict[str, Any] = {}
    cola = deque(segmento_nodos)
    while cola:
        nodo = cola.popleft()
        for _, vecino, nombre in grafo.edges(nodo, keys=True):
            if nombre in segmento_tubos or nombre in frontera:
                continue
            enlace = wn.get_link(nombre)
            if enlace.link_type in ("Valve", "Pump"):
                frontera[nombre] = enlace
                continue
            if _cerrado_en_modelo(enlace):
                continue  # ya cerrada en el modelo: no conduce agua
            segmento_tubos.add(nombre)
            if vecino not in segmento_nodos:
                segmento_nodos.add(vecino)
                cola.append(vecino)

    fuentes = sorted(n for n in segmento_nodos if wn.get_node(n).node_type in ("Reservoir", "Tank"))
    valvulas = [
        {"id": n, "tipo": _tipo_enlace(e), "nodo_inicio": e.start_node_name, "nodo_fin": e.end_node_name}
        for n, e in sorted(frontera.items())
    ]

    if frontera and not fuentes:
        cerrados = [dict(v, motivo=("válvula de aislamiento del modelo" if v["tipo"] == "valvula"
                                    else "bomba del modelo en el límite del segmento (se apaga)"))
                    for v in valvulas]
        mensaje = (
            f"Se cierran {len(cerrados)} elementos del modelo que aíslan la tubería {tuberia_id}: "
            + ", ".join(f"{v['tipo']} {v['id']}" for v in cerrados)
            + f". Queda aislado un segmento de {len(segmento_nodos)} nodos y {len(segmento_tubos)} tuberías."
        )
        return {
            "modo": "valvulas_del_modelo",
            "frontera": valvulas,
            "elementos_cerrados": cerrados,
            "segmento": {"nodos": sorted(segmento_nodos), "tuberias": sorted(segmento_tubos)},
            "fuentes_en_segmento": [],
            "mensaje": mensaje,
        }

    if wn.num_valves == 0:
        causa = "El modelo de la red no tiene válvulas"
    elif not frontera:
        causa = "Ninguna válvula del modelo rodea la tubería"
    else:
        causa = ("Las válvulas del modelo no aíslan la tubería: desde ella se llega a "
                 + ", ".join(fuentes[:5]) + (" …" if len(fuentes) > 5 else "")
                 + " sin pasar por una válvula")
    cerrados = [{
        "id": tuberia_id, "tipo": "tuberia",
        "nodo_inicio": tubo.start_node_name, "nodo_fin": tubo.end_node_name,
        "motivo": "cierre de la tubería sola (no hay válvulas del modelo que la aíslen)",
    }]
    mensaje = (
        f"{causa}. Se simuló cerrando solo la tubería {tuberia_id}, como si hubiera válvulas en sus "
        f"dos extremos ({tubo.start_node_name} y {tubo.end_node_name}); esas válvulas no están en el "
        "modelo y hay que ubicar en campo las que existan."
    )
    return {
        "modo": "solo_tuberia",
        "frontera": valvulas,
        "elementos_cerrados": cerrados,
        "segmento": {"nodos": sorted({tubo.start_node_name, tubo.end_node_name}), "tuberias": [tuberia_id]},
        "fuentes_en_segmento": fuentes,
        "mensaje": mensaje,
    }


def nodos_sin_fuente(wn, cerrados: Iterable[str]) -> Set[str]:
    """Nodos sin ningún camino a un embalse o tanque por enlaces abiertos."""
    import networkx as nx

    cerrados = set(cerrados)
    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for nombre, enlace in wn.links():
        if nombre in cerrados or _cerrado_en_modelo(enlace):
            continue
        g.add_edge(enlace.start_node_name, enlace.end_node_name)
    con_fuente: Set[str] = set()
    for fuente in list(wn.reservoir_name_list) + list(wn.tank_name_list):
        if fuente not in con_fuente:
            con_fuente |= nx.node_connected_component(g, fuente)
    return set(wn.node_name_list) - con_fuente


def _demanda_base_ls(nodo) -> Optional[float]:
    lista = getattr(nodo, "demand_timeseries_list", None)
    if lista is None:
        return None
    return sum(float(d.base_value) for d in lista) * 1000.0  # m3/s → L/s


def analizar_cierre(inp_path: str, tuberia_id: str, presion_minima: Optional[float],
                    dir_trabajo: str) -> Dict[str, Any]:
    """
    Simula la red base y la red con el cierre, y clasifica cada nodo.

    ``inp_path`` es una copia del modelo activo (nunca el ``red_activa.inp``:
    no se escribe en él). ``presion_minima`` es la de `audit_rules` o None si
    la red no tiene población para elegir la regla.
    """
    import numpy as np
    import wntr
    from wntr.network import WaterNetworkModel
    from wntr.sim import EpanetSimulator

    from api.tasks.scenarios import _aplicar_modificacion

    wn_base = WaterNetworkModel(inp_path)
    aislamiento = buscar_aislamiento(wn_base, tuberia_id)

    wn_cierre = WaterNetworkModel(inp_path)
    for elem in aislamiento["elementos_cerrados"]:
        tipo = {"tuberia": "cerrar_tuberia", "valvula": "cerrar_valvula", "bomba": "cerrar_bomba"}[elem["tipo"]]
        _aplicar_modificacion(wn_cierre, tipo, elem["id"], {})
    ids_cerrados = [e["id"] for e in aislamiento["elementos_cerrados"]]
    sin_fuente = nodos_sin_fuente(wn_cierre, ids_cerrados)

    res_base = EpanetSimulator(wn_base).run_sim(file_prefix=os.path.join(dir_trabajo, "base"))
    res_cierre = EpanetSimulator(wn_cierre).run_sim(file_prefix=os.path.join(dir_trabajo, "cierre"))
    p_base = res_base.node["pressure"]
    p_cierre = res_cierre.node["pressure"].reindex(index=p_base.index, columns=p_base.columns)

    delta = p_cierre - p_base
    base_min = p_base.min()
    cierre_min = p_cierre.min()
    delta_min = delta.min()
    idx_peor = delta.idxmin()  # segundos de simulación del peor Δ
    horas = np.asarray(p_base.index, dtype=float) / 3600.0

    nodos: List[Dict[str, Any]] = []
    conteo = {e: 0 for e in ESTADOS}
    demanda_sin_servicio = 0.0
    caidas: List[float] = []
    for nombre in wn_base.node_name_list:
        nodo = wn_base.get_node(nombre)
        es_fuente = nodo.node_type in ("Reservoir", "Tank")
        pb = _r(base_min.get(nombre))
        if nombre in sin_fuente:
            estado = "sin_servicio"
            pc = d = hora = None
            dem = _demanda_base_ls(nodo)
            if dem:
                demanda_sin_servicio += dem
        else:
            pc = _r(cierre_min.get(nombre))
            d = _r(delta_min.get(nombre))
            seg = idx_peor.get(nombre)
            hora = _r(float(seg) / 3600.0, 2) if seg is not None and not (isinstance(seg, float) and math.isnan(seg)) else None
            if es_fuente:
                estado = "fuente"
            elif presion_minima is not None and pb is not None and pb < presion_minima:
                estado = "ya_bajo_minimo"
            elif presion_minima is not None and pc is not None and pc < presion_minima:
                estado = "bajo_minimo"
            elif d is not None and d <= -TOLERANCIA_MCA:
                estado = "con_caida"
            else:
                estado = "sin_cambio"
            if not es_fuente and d is not None:
                caidas.append(d)
        conteo[estado] += 1
        nodos.append({
            "id": nombre,
            "tipo_nodo": nodo.node_type.lower(),
            "estado": estado,
            "presion_base_min_mca": pb,
            "presion_cierre_min_mca": pc,
            "delta_peor_mca": d,
            "hora_peor_h": hora,
        })

    peores = [c for c in caidas if c <= -TOLERANCIA_MCA]
    return {
        "aislamiento": aislamiento,
        "presion_minima_mca": presion_minima,
        "resumen": {
            "total_nodos": len(nodos),
            "nodos_en_modelo": wn_base.num_nodes,
            "por_estado": conteo,
            "demanda_sin_servicio_ls": _r(demanda_sin_servicio, 3),
            "caida_maxima_mca": _r(min(caidas)) if caidas else None,
            "caida_promedio_afectados_mca": _r(sum(peores) / len(peores)) if peores else None,
            # Nodos con servicio cuya presión baja con el cierre, estén o no ya
            # bajo el mínimo antes (por_estado los separa)
            "nodos_con_caida": len(peores),
        },
        "simulacion": {
            "motor": f"EPANET 2.2 (WNTR {wntr.__version__})",
            "modelo_demanda": wn_base.options.hydraulic.demand_model,
            "duracion_h": _r(float(horas[-1]) if len(horas) else 0.0),
            "pasos": int(len(horas)),
        },
        "nodos": nodos,
    }
