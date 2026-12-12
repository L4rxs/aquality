# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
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

La presión mínima normativa viene de `auditoria_reglas` (Art. 61, según la
población de la red), leída por `ServicioNormativo` (F5); no hay umbrales de presión fijos en este módulo. La
única constante es la tolerancia numérica para decir que la presión "cambió".

Clasificación (corregida en el paso 0 de F6, verificación de F4 en el PC del
usuario: al cerrar `P_MATRIZ_02` en Cereté, 17 nodos bajaron hasta −18 mca y
el resultado decía "0 sin servicio, 0 bajo el mínimo" porque ya estaban bajo
15 mca antes del cierre):

- `sin_servicio`: el nodo queda sin camino a una fuente (motivo `sin_fuente`)
  o su presión con el cierre es ≤ 0 mca en alguna hora (motivo
  `presion_nula`), **sea cual sea su presión base**. Solo se excluye el nodo
  que ya estaba en ≤ 0 mca sin el cierre y no empeora (no es atribuible).
- `bajo_minimo`: cumplía la mínima y con el cierre queda por debajo.
- `empeora_bajo_minimo`: ya estaba bajo la mínima antes del cierre y empeora
  más que el umbral de caída de `auditoria_reglas` (`CAIDA_CRITICA_OPERACION`). Se
  muestra como afectado ("ya bajo la mínima antes del cierre; empeora X mca").
  Sin esa regla, cualquier caída por encima de la tolerancia numérica cuenta
  como empeoramiento (no se supone un umbral) y el resultado lo dice.
- `con_caida`, `ya_bajo_minimo` (bajo la mínima y no empeora más que el
  umbral), `sin_cambio` y `fuente`.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import tempfile
from collections import deque
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger(__name__)

# Paso 0A de F27: el análisis solo necesita presiones del día de máximo
# consumo. Con calidad (AGE) y 72 h, una red de 5.000 nodos tardaba 84–131 s en
# el PC del usuario; sin calidad, en 24 h y con la simulación base reutilizada
# por versión del modelo, queda en pocos segundos (medición en el plan).
HORAS_ANALISIS = 24
# Caché de la simulación base: un .npz por huella del modelo (sin pickle). F27b (D-F11-3): por
# defecto junto a la caché de objetos del almacén (ALMACEN_CACHE_DIR), la misma carpeta donde el
# worker ya guarda la copia local del modelo activo.
DIR_CACHE_BASE = os.getenv("AQ_CACHE_CIERRE") or os.path.join(
    os.getenv("ALMACEN_CACHE_DIR") or os.path.join(tempfile.gettempdir(), "aquality_objetos"), "cierre_base"
)
VERSION_CACHE = "1"

# Diferencia que se considera ruido numérico entre dos simulaciones (mca).
# No es un umbral normativo: solo separa "sin cambio" de "con caída".
TOLERANCIA_MCA = 0.1

ESTADOS = ("sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida", "ya_bajo_minimo", "sin_cambio", "fuente")
# Estados que el cierre afecta (se listan y se dibujan con su forma ■/▲)
AFECTADOS = ("sin_servicio", "bajo_minimo", "empeora_bajo_minimo")


def _r(valor: float | None, nd: int = 2) -> float | None:
    if valor is None:
        return None
    v = float(valor)
    return None if math.isnan(v) or math.isinf(v) else round(v, nd)


def _tipo_enlace(link) -> str:
    return {"Pipe": "tuberia", "Valve": "valvula", "Pump": "bomba"}.get(link.link_type, link.link_type.lower())


def _cerrado_en_modelo(link) -> bool:
    from wntr.network import LinkStatus

    return link.initial_status == LinkStatus.Closed


def buscar_aislamiento(wn, tuberia_id: str) -> dict[str, Any]:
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
    segmento_nodos: set[str] = {tubo.start_node_name, tubo.end_node_name}
    segmento_tubos: set[str] = {tuberia_id}
    frontera: dict[str, Any] = {}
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

    # Fuentes a las que se llega desde la tubería sin pasar por una válvula o
    # bomba. Si el modelo no tiene válvulas que aíslen el tramo, ese recorrido
    # cubre la red entera: estas fuentes NO son "del tramo" (paso 0 de F6:
    # se nombraba TORRE_DIST como fuente del tramo de P_MATRIZ_02).
    fuentes = sorted(n for n in segmento_nodos if wn.get_node(n).node_type in ("Reservoir", "Tank"))
    valvulas = [
        {"id": n, "tipo": _tipo_enlace(e), "nodo_inicio": e.start_node_name, "nodo_fin": e.end_node_name}
        for n, e in sorted(frontera.items())
    ]

    if frontera and not fuentes:
        cerrados = [
            dict(
                v,
                motivo=(
                    "válvula de aislamiento del modelo"
                    if v["tipo"] == "valvula"
                    else "bomba del modelo en el límite del segmento (se apaga)"
                ),
            )
            for v in valvulas
        ]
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
            "fuentes_alcanzables_sin_valvula": [],
            "mensaje": mensaje,
        }

    if wn.num_valves == 0:
        causa = "El modelo de la red no tiene válvulas"
    elif not frontera:
        causa = "Ninguna válvula del modelo rodea la tubería"
    else:
        causa = (
            "Las válvulas del modelo no aíslan la tubería: desde ella se llega a "
            + ", ".join(fuentes[:5])
            + (" …" if len(fuentes) > 5 else "")
            + " sin pasar por una válvula"
        )
    cerrados = [
        {
            "id": tuberia_id,
            "tipo": "tuberia",
            "nodo_inicio": tubo.start_node_name,
            "nodo_fin": tubo.end_node_name,
            "motivo": "cierre de la tubería sola (no hay válvulas del modelo que la aíslen)",
        }
    ]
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
        # El tramo que se cierra es solo la tubería: su segmento son sus dos
        # extremos, y una fuente es "del tramo" solo si es uno de ellos.
        "fuentes_en_segmento": sorted(
            n for n in (tubo.start_node_name, tubo.end_node_name) if wn.get_node(n).node_type in ("Reservoir", "Tank")
        ),
        "fuentes_alcanzables_sin_valvula": fuentes,
        "mensaje": mensaje,
    }


def nodos_sin_fuente(wn, cerrados: Iterable[str]) -> set[str]:
    """Nodos sin ningún camino a un embalse o tanque por enlaces abiertos."""
    import networkx as nx

    cerrados = set(cerrados)
    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for nombre, enlace in wn.links():
        if nombre in cerrados or _cerrado_en_modelo(enlace):
            continue
        g.add_edge(enlace.start_node_name, enlace.end_node_name)
    con_fuente: set[str] = set()
    for fuente in list(wn.reservoir_name_list) + list(wn.tank_name_list):
        if fuente not in con_fuente:
            con_fuente |= nx.node_connected_component(g, fuente)
    return set(wn.node_name_list) - con_fuente


def _demanda_base_ls(nodo) -> float | None:
    lista = getattr(nodo, "demand_timeseries_list", None)
    if lista is None:
        return None
    return sum(float(d.base_value) for d in lista) * 1000.0  # m3/s → L/s


def clasificar_nodo(
    pb: float | None, pc: float | None, d: float | None, presion_minima: float | None, caida_umbral: float | None
) -> tuple:
    """
    Estado de un nodo de consumo con servicio por topología (función pura).

    ``pb``/``pc``: presión mínima base y con el cierre (mca); ``d``: peor Δ
    (negativo si baja); ``caida_umbral``: caída positiva de `auditoria_reglas`
    (`CAIDA_CRITICA_OPERACION`) o None. Devuelve ``(estado, motivo)``.
    """
    empeora = d is not None and d <= -TOLERANCIA_MCA
    if pc is not None and pc <= 0 and (pb is None or pb > 0 or empeora):
        return "sin_servicio", "presion_nula"
    if presion_minima is not None and pb is not None and pb < presion_minima:
        umbral = caida_umbral if caida_umbral is not None else TOLERANCIA_MCA
        if d is not None and -d > umbral:
            return "empeora_bajo_minimo", None
        return "ya_bajo_minimo", None
    if presion_minima is not None and pc is not None and pc < presion_minima:
        return "bajo_minimo", None
    if empeora:
        return "con_caida", None
    return "sin_cambio", None


def preparar_para_presiones(wn: Any) -> dict[str, Any]:
    """Deja el modelo listo para un análisis de presiones: sin calidad y a lo sumo 24 h.

    Devuelve lo que se cambió (va al resultado: el usuario ve que no se simuló
    la calidad ni más allá del primer día).
    """
    cambios: dict[str, Any] = {}
    calidad = str(wn.options.quality.parameter or "NONE").upper()
    if calidad != "NONE":
        cambios["calidad_omitida"] = calidad
        wn.options.quality.parameter = "NONE"
    duracion = float(wn.options.time.duration or 0)
    if duracion > HORAS_ANALISIS * 3600:
        cambios["duracion_modelo_h"] = round(duracion / 3600, 2)
        wn.options.time.duration = HORAS_ANALISIS * 3600
    return cambios


# F24d (D-M2b-6): la caché vive en un volumen (AQ_CACHE_CIERRE) y sobrevive a las
# actualizaciones; por eso la huella incluye la versión de WNTR (y de su EPANET): con otro
# motor se vuelve a simular. Se conservan las más recientes.
MAX_CACHE_BASE = int(os.getenv("AQ_CACHE_CIERRE_MAX", "24"))


def _version_motor() -> str:
    import wntr

    return f"wntr-{wntr.__version__}"


def _podar_cache(directorio: str, conservar: int = MAX_CACHE_BASE) -> None:
    """Deja solo las ``conservar`` simulaciones base más recientes (modelos anteriores)."""
    try:
        archivos = sorted(
            (os.path.join(directorio, f) for f in os.listdir(directorio) if f.endswith(".npz") and ".tmp." not in f),
            key=os.path.getmtime,
            reverse=True,
        )
        for viejo in archivos[conservar:]:
            os.remove(viejo)
    except OSError:
        logger.warning("No se pudo podar la caché de la simulación base en %s", directorio, exc_info=True)


def _huella_modelo(inp_path: str) -> str:
    h = hashlib.sha256(f"{VERSION_CACHE}|{_version_motor()}".encode())
    with open(inp_path, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def presiones_base(wn_base: Any, inp_path: str, dir_trabajo: str) -> tuple[Any, bool]:
    """Presiones de la red sin cierre; se reutilizan mientras el modelo no cambie.

    La clave es la huella SHA-256 del ``.inp`` (la copia de ``red_activa.inp``
    que hace la tarea): un modelo promovido nuevo tiene otra huella y se vuelve
    a simular. Se guarda un ``.npz`` sin objetos de Python (``allow_pickle``
    desactivado). Devuelve (DataFrame tiempo × nodo, si salió de la caché).
    """
    import numpy as np
    import pandas as pd
    from wntr.sim import EpanetSimulator

    ruta = os.path.join(DIR_CACHE_BASE, f"{_huella_modelo(inp_path)}.npz")
    if os.path.exists(ruta):
        try:
            os.utime(ruta)  # la más usada no se poda
            with np.load(ruta, allow_pickle=False) as z:
                return pd.DataFrame(z["valores"], index=z["tiempos"], columns=z["nodos"].astype(str)), True
        except Exception:
            logger.warning("Caché de la simulación base ilegible (%s); se vuelve a simular", ruta, exc_info=True)
    p = EpanetSimulator(wn_base).run_sim(file_prefix=os.path.join(dir_trabajo, "base")).node["pressure"]
    try:
        os.makedirs(DIR_CACHE_BASE, exist_ok=True)
        temporal = f"{ruta}.{os.getpid()}.tmp.npz"
        np.savez(
            temporal,
            valores=p.to_numpy(dtype=float),
            tiempos=np.asarray(p.index, dtype=float),
            nodos=np.asarray([str(c) for c in p.columns]),
        )
        os.replace(temporal, ruta)
        _podar_cache(DIR_CACHE_BASE)
    except OSError:
        logger.warning("No se pudo guardar la caché de la simulación base en %s", DIR_CACHE_BASE, exc_info=True)
    return p, False


def analizar_cierre(
    inp_path: str, tuberia_id: str, presion_minima: float | None, dir_trabajo: str, caida_umbral: float | None = None
) -> dict[str, Any]:
    """
    Simula la red base y la red con el cierre, y clasifica cada nodo.

    ``inp_path`` es una copia del modelo activo (nunca el ``red_activa.inp``:
    no se escribe en él). ``presion_minima`` es la de `auditoria_reglas` o None si
    la red no tiene población para elegir la regla. ``caida_umbral`` es la
    caída de `CAIDA_CRITICA_OPERACION` (mca, positiva) o None si la regla no
    tiene valor.
    """
    import time

    import numpy as np
    import wntr
    from wntr.network import WaterNetworkModel
    from wntr.sim import EpanetSimulator

    from api.tasks.scenarios import _aplicar_modificacion

    # F27b (D-F11-3): desglose de tiempos en el resultado y en el log, para saber dónde se va el tiempo
    tiempos: dict[str, float] = {}
    t_inicio = time.perf_counter()
    wn_base = WaterNetworkModel(inp_path)
    aislamiento = buscar_aislamiento(wn_base, tuberia_id)
    ajustes = preparar_para_presiones(wn_base)

    wn_cierre = WaterNetworkModel(inp_path)
    preparar_para_presiones(wn_cierre)
    for elem in aislamiento["elementos_cerrados"]:
        tipo = {"tuberia": "cerrar_tuberia", "valvula": "cerrar_valvula", "bomba": "cerrar_bomba"}[elem["tipo"]]
        _aplicar_modificacion(wn_cierre, tipo, elem["id"], {})
    ids_cerrados = [e["id"] for e in aislamiento["elementos_cerrados"]]
    sin_fuente = nodos_sin_fuente(wn_cierre, ids_cerrados)
    tiempos["lectura_y_aislamiento"] = round(time.perf_counter() - t_inicio, 2)

    t0 = time.perf_counter()
    p_base, base_reutilizada = presiones_base(wn_base, inp_path, dir_trabajo)
    t_base = time.perf_counter() - t0
    res_cierre = EpanetSimulator(wn_cierre).run_sim(file_prefix=os.path.join(dir_trabajo, "cierre"))
    t_cierre = time.perf_counter() - t0 - t_base
    p_cierre = res_cierre.node["pressure"].reindex(index=p_base.index, columns=p_base.columns)

    delta = p_cierre - p_base
    base_min = p_base.min()
    cierre_min = p_cierre.min()
    delta_min = delta.min()
    idx_peor = delta.idxmin()  # segundos de simulación del peor Δ
    horas = np.asarray(p_base.index, dtype=float) / 3600.0

    nodos: list[dict[str, Any]] = []
    conteo = {e: 0 for e in ESTADOS}
    demanda_sin_servicio = 0.0
    caidas: list[float] = []
    for nombre in wn_base.node_name_list:
        nodo = wn_base.get_node(nombre)
        es_fuente = nodo.node_type in ("Reservoir", "Tank")
        pb = _r(base_min.get(nombre))
        motivo = None
        if nombre in sin_fuente:
            estado, motivo = "sin_servicio", "sin_fuente"
            pc = d = hora = None
        else:
            pc = _r(cierre_min.get(nombre))
            d = _r(delta_min.get(nombre))
            seg = idx_peor.get(nombre)
            hora = (
                _r(float(seg) / 3600.0, 2)
                if seg is not None and not (isinstance(seg, float) and math.isnan(seg))
                else None
            )
            if es_fuente:
                estado = "fuente"
            else:
                estado, motivo = clasificar_nodo(pb, pc, d, presion_minima, caida_umbral)
            if not es_fuente and d is not None:
                caidas.append(d)
        if estado == "sin_servicio":
            dem = _demanda_base_ls(nodo)
            if dem:
                demanda_sin_servicio += dem
        conteo[estado] += 1
        nodos.append(
            {
                "id": nombre,
                "tipo_nodo": nodo.node_type.lower(),
                "estado": estado,
                # sin_servicio: "sin_fuente" (topología) o "presion_nula" (≤ 0 mca con el cierre)
                "motivo_estado": motivo,
                "presion_base_min_mca": pb,
                "presion_cierre_min_mca": pc,
                "delta_peor_mca": d,
                "hora_peor_h": hora,
            }
        )

    peores = [c for c in caidas if c <= -TOLERANCIA_MCA]
    return {
        "aislamiento": aislamiento,
        "presion_minima_mca": presion_minima,
        "caida_umbral_mca": caida_umbral,
        "resumen": {
            "total_nodos": len(nodos),
            "nodos_en_modelo": wn_base.num_nodes,
            "por_estado": conteo,
            "afectados": sum(conteo[e] for e in AFECTADOS),
            "sin_servicio_por_presion_nula": sum(1 for n in nodos if n["motivo_estado"] == "presion_nula"),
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
            # Paso 0A de F27: solo presiones del primer día; la base se reutiliza por versión del modelo
            "calidad_omitida": ajustes.get("calidad_omitida"),
            "duracion_modelo_h": ajustes.get("duracion_modelo_h"),
            "base_reutilizada": base_reutilizada,
            "segundos_base": round(t_base, 2),
            "segundos_cierre": round(t_cierre, 2),
            "segundos": {
                **tiempos,
                "base": round(t_base, 2),
                "cierre": round(t_cierre, 2),
                "total_motor": round(time.perf_counter() - t_inicio, 2),
            },
        },
        "nodos": nodos,
    }
