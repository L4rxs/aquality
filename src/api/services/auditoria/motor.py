# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Motor de auditoría normativa (Semana 3).

Escenarios (WNTR / EpanetSimulator, modo de demanda DD):
  1. estatico  — demanda 0 y tanques en nivel máximo → P_MAX_EST
  2. qmh       — hora de máximo consumo del proyecto (24 h) → P_MIN_DIN, V_MIN,
                 V_MAX; D_MIN se evalúa sobre el diseño
  3. eps72     — periodo extendido de 72 h → CONTINUIDAD_TANQUES, servicio
                 (presión ≤ 0) y EDAD_AGUA_MAX
  4. incendio  — caudal de incendio por población (art. 70) en N hidrantes a la
                 vez (art. 70, por población y tipo de zona), en la zona más
                 desfavorable de QMH → INCENDIO_P_RESIDUAL (criterio)
  5. empalme   — (ampliaciones) A: red existente sola; B: con el proyecto. Impacto
                 incremental por usuario existente en la hora de máxima demanda
                 (F24c, D-M2-5: clases de caída y cruces de límite del art. 61) y,
                 con dos o más empalmes, la advertencia MALLA_DE_PASO (paso 0 de F26)

Además, sobre el diseño (sin simular): D_MIN, HIDRANTE_DIST_MAX (paso 0 de F26) y
el diámetro de los hidrantes (art. 72, F27).

Reglas: una regla sin valor NO se evalúa (queda en reglas_no_evaluadas). Desde
F27 solo una regla **normativa** de diseño, 'confirmado', produce 'incumple'
(y por tanto RECHAZADO); los criterios técnicos u operativos, las reglas
'pendiente_revision_ingeniero' y las de operación (lavado, art. 92A) producen
'advertencia'. ``Ctx.hallazgo`` lo impone para todo hallazgo.

Las presiones de los arts. 61 y 62 admiten tolerancias por área (bandas en
``auditoria_reglas.tolerancias``): el área de cada nudo es la mitad de la longitud de
sus tuberías (ver ``docs/normativa/RES_0330_2017_extractos.md``).

Las ampliaciones se acoplan a una COPIA en memoria de red_activa.inp, que solo
se lee.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import tempfile
from typing import Any

from api.services.normativo import elegir_presion_minima, elegir_regla

logger = logging.getLogger(__name__)

MODO = "DD (demanda fija, EPANET 2.2 vía WNTR)"
SEG = 3600
# Etiqueta de [TAGS] que marca un nudo como hidrante (sin distinguir mayúsculas)
ETIQUETAS_HIDRANTE = ("HIDRANTE", "HYDRANT")
# Caudal mínimo para considerar que un empalme entrega agua a la red pública
# (malla de paso): por debajo es ruido numérico del solucionador.
TOL_MALLA_PASO_LPS = 0.05
MALLA_DE_PASO = "MALLA_DE_PASO"
# Nudos sin servicio por un elemento cerrado del diseño (F27b, D-F11-10)
SIN_SERVICIO_POR_DISENO = "SIN_SERVICIO_POR_DISENO"
# Reglas normativas de operación: se informan, pero no rechazan un diseño (F27)
ESCENARIOS_DE_OPERACION = ("lavado", "operacion")
# Tipo de zona del proyecto → zona de las reglas de hidrantes (art. 70 y 71)
ZONA_HIDRANTES = {
    "residencial_unifamiliar": "unifamiliar",
    "residencial_multifamiliar": "densa",
    "comercial": "densa",
    "industrial": "densa",
    "publica": "densa",
}
ZONAS_RESIDENCIALES = ("residencial_unifamiliar", "residencial_multifamiliar")


# ─────────────────────────────── utilidades ───────────────────────────────


def _correr(wn, horas: float, calidad_edad: bool = False):
    import wntr

    wn.options.time.duration = int(horas * SEG)
    wn.options.time.hydraulic_timestep = SEG
    wn.options.time.report_timestep = SEG
    wn.options.time.quality_timestep = 300
    wn.options.quality.parameter = "AGE" if calidad_edad else "NONE"
    with tempfile.TemporaryDirectory(prefix="aq_audit_sim_") as d:
        return wntr.sim.EpanetSimulator(wn).run_sim(file_prefix=os.path.join(d, "a"))


def _regla(reglas: dict[str, dict], codigo: str) -> dict | None:
    r = reglas.get(codigo)
    return r if r and r.get("activo", True) else None


def puede_rechazar(regla: dict | None) -> bool:
    """Solo una regla normativa de diseño confirmada puede producir RECHAZADO (F27)."""
    if not regla:
        return False
    return (
        regla.get("tipo_fuente", "normativa") == "normativa"
        and regla.get("estado_confirmacion") == "confirmado"
        and regla.get("escenario") not in ESCENARIOS_DE_OPERACION
    )


def _sev(regla: dict) -> str:
    return "incumple" if puede_rechazar(regla) else "advertencia"


def areas_nudos(wn: Any) -> dict[str, float]:
    """Área de cada unión para las tolerancias: la mitad de la longitud de sus tuberías (m)."""
    area = {j: 0.0 for j in wn.junction_name_list}
    for nombre in wn.pipe_name_list:
        tubo = wn.get_link(nombre)
        mitad = float(tubo.length) / 2
        for extremo in (tubo.start_node_name, tubo.end_node_name):
            if extremo in area:
                area[extremo] += mitad
    return area


def evaluar_tolerancias(
    valores: dict[str, float], areas: dict[str, float], tolerancias: dict
) -> tuple[dict[str, tuple[str, int]], list[dict]]:
    """Clasifica cada nudo fuera del límite según las bandas por área (arts. 61 y 62; F27).

    ``tolerancias``: ``{"direccion": "min"|"max", "bandas": [{"limite", "fraccion_max"}]}``,
    la primera banda en el límite de la regla. Las bandas se anidan: la fracción del
    área más allá de cada límite no puede pasar de su ``fraccion_max``. Devuelve
    ``({nudo: (severidad, banda)}, resumen por banda)``: un nudo es ``incumple`` si
    alguna banda a la que pertenece supera su fracción; si no, ``advertencia``
    (dentro de la tolerancia). Sin área (sin tuberías) cada nudo pesa 1.
    """
    bandas = tolerancias.get("bandas") or []
    minimo = tolerancias.get("direccion", "min") == "min"
    peso = {n: areas.get(n, 0.0) for n in valores}
    if sum(peso.values()) <= 0:
        peso = {n: 1.0 for n in valores}
    total = sum(peso.values()) or 1.0

    def fuera(v: float, limite: float) -> bool:
        return v < limite if minimo else v > limite

    resumen = []
    for b in bandas:
        lim, fmax = float(b["limite"]), float(b["fraccion_max"])
        nudos = [n for n, v in valores.items() if fuera(v, lim)]
        frac = sum(peso[n] for n in nudos) / total
        resumen.append(
            {
                "limite": lim,
                "fraccion_max": fmax,
                "fraccion": round(frac, 4),
                "nudos": len(nudos),
                "cumple": frac <= fmax + 1e-9 and (fmax > 0 or not nudos),
            }
        )
    clasif: dict[str, tuple[str, int]] = {}
    for n, v in valores.items():
        pertenece = [i for i, b in enumerate(resumen) if fuera(v, b["limite"])]
        if not pertenece:
            continue
        sev = "incumple" if any(not resumen[i]["cumple"] for i in pertenece) else "advertencia"
        clasif[n] = (sev, max(pertenece))
    return clasif, resumen


def regla_presion_minima(reglas: dict[str, dict], poblacion: int | None) -> dict | None:
    """Regla del Art. 61 que aplica según la población de diseño (ServicioNormativo, F5)."""
    return elegir_presion_minima(reglas, poblacion)


class Ctx:
    """Estado compartido entre escenarios de una ejecución."""

    def __init__(
        self,
        reglas: dict[str, dict],
        coords: dict[str, tuple[float, float]],
        datos: dict | None = None,
    ):
        self.reglas = reglas
        self.coords = coords
        # Datos declarados del proyecto (F27): zona, tipo_zona, distancia_hidrantes_m, dotación, K1, K2…
        self.datos = datos or {}
        self.areas: dict[str, float] = {}
        self.hallazgos: list[dict] = []
        self.no_evaluadas: dict[str, str] = {}
        self.evaluadas: set = set()

    def hallazgo(self, escenario, regla, severidad, tipo, eid, valor, limite, unidad, hora, msg):
        lon, lat = self.coords.get(eid, (None, None))
        # F27: ningún criterio (ni regla pendiente o de operación) puede rechazar
        if severidad == "incumple" and not puede_rechazar(regla):
            severidad = "advertencia"
        self.hallazgos.append(
            {
                "escenario": escenario,
                "regla_codigo": regla["codigo"] if regla else None,
                "articulo": regla.get("articulo") if regla else None,
                "tipo_fuente": (regla.get("tipo_fuente") or "normativa") if regla else None,
                "severidad": severidad,
                "elemento_tipo": tipo,
                "elemento_id": eid,
                "valor": None if valor is None else round(float(valor), 4),
                "limite": None if limite is None else round(float(limite), 4),
                "unidad": unidad,
                "hora": hora,
                "mensaje": msg,
                "lon": lon,
                "lat": lat,
            }
        )

    def no_evaluada(self, codigo: str, motivo: str):
        self.no_evaluadas.setdefault(codigo, motivo)


# ─────────────────────────────── modelo a auditar ─────────────────────────


def _copiar_curva(wn_destino: Any, wn_origen: Any, nombre: str | None, mapa: dict[str, str]) -> str | None:
    """Copia una curva del proyecto a la red acoplada con un nombre corto (``PC{k}``); ``None`` si no hay."""
    if not nombre:
        return None
    clave = f"curve:{nombre}"
    if clave not in mapa:
        curva = wn_origen.get_curve(nombre)
        nuevo = f"PC{sum(1 for k in mapa if k.startswith('curve:'))}"
        wn_destino.add_curve(nuevo, curva.curve_type, [tuple(p) for p in curva.points])
        mapa[clave] = nuevo
    return mapa[clave]


def _agregar_enlace(wn: Any, wn_proyecto: Any, link: Any, lid: str, mapa: dict[str, str]) -> None:
    """Agrega a la red acoplada una tubería, válvula o bomba del proyecto con su estado y ajuste (D-F11-6).

    Las válvulas (PRV, PSV, PBV, FCV, TCV y GPV) conservan diámetro, consigna,
    pérdida menor y estado inicial (una válvula cerrada sigue cerrada); las
    tuberías, su válvula de retención; las bombas, su curva o potencia y su
    patrón de velocidad. Lanza ``ValueError`` con el tipo si no se puede acoplar.
    """
    a, b = mapa[link.start_node_name], mapa[link.end_node_name]
    tipo = link.link_type
    if tipo == "Pipe":
        wn.add_pipe(
            lid,
            a,
            b,
            length=link.length,
            diameter=link.diameter,
            roughness=link.roughness,
            minor_loss=link.minor_loss,
            initial_status=link.initial_status,
            check_valve=bool(getattr(link, "check_valve", False)),
        )
    elif tipo == "Valve":
        if link.valve_type == "GPV":
            consigna: Any = _copiar_curva(wn, wn_proyecto, link.headloss_curve_name, mapa)
        else:
            consigna = link.initial_setting
        wn.add_valve(
            lid,
            a,
            b,
            diameter=link.diameter,
            valve_type=link.valve_type,
            minor_loss=link.minor_loss,
            initial_setting=consigna,
            initial_status=link.initial_status,
        )
    elif tipo == "Pump":
        patron = mapa.get(f"pattern:{link.speed_pattern_name}") if link.speed_pattern_name else None
        if link.pump_type == "HEAD":
            parametro: Any = _copiar_curva(wn, wn_proyecto, link.pump_curve_name, mapa)
        else:
            parametro = link.power
        wn.add_pump(
            lid,
            a,
            b,
            pump_type=link.pump_type,
            pump_parameter=parametro,
            speed=link.base_speed,
            pattern=patron,
            initial_status=link.initial_status,
        )
    else:
        raise ValueError(f"El acople con la red existente no admite {tipo} ({link.name})")


def elementos_no_acoplables(wn_proyecto: Any) -> list[dict[str, str]]:
    """Enlaces del proyecto que el acople no sabe copiar (D-F11-6): se informan en el informe previo.

    Se prueba de verdad: cada enlace se copia a una red vacía con sus dos nudos.
    Hoy se acoplan tuberías, válvulas de todos los tipos y bombas; la lista
    queda vacía salvo un tipo nuevo o un dato que WNTR no acepte.
    """
    import wntr

    fallas: list[dict[str, str]] = []
    for enl in wn_proyecto.link_name_list:
        link = wn_proyecto.get_link(enl)
        prueba = wntr.network.WaterNetworkModel()
        mapa: dict[str, str] = {link.start_node_name: "A", link.end_node_name: "B"}
        for k, nombre in enumerate(wn_proyecto.pattern_name_list):
            prueba.add_pattern(f"PP{k}", list(wn_proyecto.get_pattern(nombre).multipliers))
            mapa[f"pattern:{nombre}"] = f"PP{k}"
        prueba.add_junction("A")
        prueba.add_junction("B")
        try:
            _agregar_enlace(prueba, wn_proyecto, link, "L", mapa)
        except Exception as exc:  # noqa: BLE001 — cualquier rechazo de WNTR se informa en el informe previo
            fallas.append({"elemento_id": enl, "tipo": str(link.link_type), "motivo": str(exc)[:200]})
    return fallas


def modelo_acoplado(wn_existente, wn_proyecto, empalmes: list[dict], demanda_reemplazada: list[str] | None = None):
    """
    Copia de la red existente + elementos del proyecto con IDs cortos
    (EPANET admite 31 caracteres) y tuberías de empalme. Devuelve
    (wn, mapa_proyecto{id_original: id_modelo}, supuestos).

    ``demanda_reemplazada`` (D-F11-8): nudos de la red existente cuya demanda
    atiende ahora el proyecto, confirmados por el usuario; en la copia su
    demanda base queda en 0 para no contarla dos veces. ``red_activa.inp`` no se toca.
    """
    wn = copy.deepcopy(wn_existente)
    mapa: dict[str, str] = {}
    supuestos: list[str] = []

    if demanda_reemplazada:
        quitada = 0.0
        presentes = [n for n in demanda_reemplazada if n in wn.junction_name_list]
        for n in presentes:
            for ts in wn.get_node(n).demand_timeseries_list:
                quitada += float(ts.base_value)
                ts.base_value = 0.0
        faltan = sorted(set(demanda_reemplazada) - set(presentes))
        supuestos.append(
            f"Demanda existente reemplazada por el proyecto (confirmada por el usuario): {len(presentes)} nudos, "
            f"{quitada * 1000:.2f} L/s de demanda base descontados en la copia de la red existente "
            f"({', '.join(presentes[:20])}{'…' if len(presentes) > 20 else ''})."
            + (f" No están en el modelo activo: {', '.join(faltan[:10])}." if faltan else "")
        )

    for k, nombre in enumerate(wn_proyecto.pattern_name_list):
        pat = wn_proyecto.get_pattern(nombre)
        wn.add_pattern(f"PP{k}", list(pat.multipliers))
        mapa[f"pattern:{nombre}"] = f"PP{k}"
    if wn_proyecto.options.time.pattern_timestep != wn.options.time.pattern_timestep:
        supuestos.append(
            "El paso de los patrones del proyecto difiere del de la red existente; se usó el de la red existente."
        )

    for k, n in enumerate(wn_proyecto.node_name_list):
        nodo = wn_proyecto.get_node(n)
        nid = f"PN{k}"
        mapa[n] = nid
        if nodo.node_type == "Junction":
            tsl = nodo.demand_timeseries_list
            base = float(tsl[0].base_value) if tsl and len(tsl) else 0.0
            pat = mapa.get(f"pattern:{tsl[0].pattern_name}") if tsl and len(tsl) and tsl[0].pattern_name else None
            wn.add_junction(
                nid, base_demand=base, demand_pattern=pat, elevation=nodo.elevation, coordinates=nodo.coordinates
            )
        elif nodo.node_type == "Reservoir":
            wn.add_reservoir(nid, base_head=nodo.base_head, coordinates=nodo.coordinates)
        elif nodo.node_type == "Tank":
            wn.add_tank(
                nid,
                elevation=nodo.elevation,
                init_level=nodo.init_level,
                min_level=nodo.min_level,
                max_level=nodo.max_level,
                diameter=nodo.diameter,
                min_vol=nodo.min_vol,
                coordinates=nodo.coordinates,
            )

    for k, enl in enumerate(wn_proyecto.link_name_list):
        link = wn_proyecto.get_link(enl)
        lid = f"PL{k}"
        mapa[enl] = lid
        _agregar_enlace(wn, wn_proyecto, link, lid, mapa)
    estados = {"closed": "cerrada", "open": "abierta", "active": "activa con su consigna"}
    valvulas = [
        f"{v} ({wn_proyecto.get_link(v).valve_type}, "
        f"{estados.get(str(wn_proyecto.get_link(v).initial_status).lower(), str(wn_proyecto.get_link(v).initial_status))})"
        for v in wn_proyecto.valve_name_list
    ]
    if valvulas:
        supuestos.append(
            "Válvulas del proyecto acopladas con su tipo, consigna, pérdida y estado: " + ", ".join(valvulas[:20]) + "."
        )

    for k, e in enumerate([e for e in empalmes if e.get("confirmado")]):
        np_, ne = e["nodo_proyecto"], e["nodo_existente"]
        if ne not in wn.node_name_list:
            raise ValueError(f"El nodo existente {ne} del empalme no está en el modelo activo")
        # D-F11-6: el tramo de referencia puede ser una válvula (tiene diámetro) si es lo único en el nudo
        incid = [wn_proyecto.get_link(x) for x in wn_proyecto.get_links_for_node(np_)]
        tubos = [x for x in incid if x.link_type == "Pipe"]
        con_diametro = tubos or [x for x in incid if x.link_type == "Valve"]
        ref = max(con_diametro, key=lambda p: p.diameter) if con_diametro else None
        diam = ref.diameter if ref else 0.1
        rug = max(tubos, key=lambda p: p.diameter).roughness if tubos else 120
        wn.add_pipe(f"PE{k}", ne, mapa[np_], length=max(float(e["distancia_m"]), 1.0), diameter=diam, roughness=rug)
        supuestos.append(
            f"Empalme {np_}↔{ne}: tubería de {max(float(e['distancia_m']), 1.0):.1f} m, "
            f"diámetro {diam * 1000:.0f} mm y C={rug:.0f} tomados del tramo del proyecto más grande en ese nodo."
        )
    return wn, mapa, supuestos


def sin_servicio_por_diseno(wn: Any) -> set[str]:
    """Uniones sin camino a un embalse o tanque cuando se quitan los enlaces cerrados (D-F11-10).

    Un nudo detrás de un empalme o una válvula cerrados por diseño no recibe agua
    a propósito: su presión no es un incumplimiento. Solo cuenta el estado
    inicial del ``.inp`` (``Closed``); los controles no se evalúan.
    """
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        if str(link.initial_status).upper() in ("CLOSED", "0", "LINKSTATUS.CLOSED"):
            continue
        g.add_edge(link.start_node_name, link.end_node_name)
    fuentes = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    alcanzados: set[str] = set()
    for comp in nx.connected_components(g):
        if comp & fuentes:
            alcanzados |= comp
    return {j for j in wn.junction_name_list if j not in alcanzados}


def _demanda_base(nodo: Any) -> float:
    """Suma de las demandas base de una unión (m³/s); 0 si no tiene."""
    tsl = nodo.demand_timeseries_list
    return sum(float(ts.base_value) for ts in tsl) if tsl else 0.0


def frontera_del_proyecto(wn_proyecto: Any, empalmes: list[dict], excluir: set[str] | list[str]) -> list[str]:
    """Uniones del proyecto que son frontera y no usuarios (D-M2-6, F24c).

    Se excluyen de las presiones del proyecto (estática, QMH e incendio) y se informan aparte:

    1. los nudos de empalme confirmados (``nodo_proyecto``) **sin demanda**: su presión es la de
       la red existente o la lámina del tanque al que se unen, y su efecto ya se mide en el
       escenario de empalme, en el nudo existente;
    2. en general, las uniones sin demanda cuyo único camino a una fuente pasa por la red
       existente o por un tanque o embalse sin atravesar a ningún usuario del proyecto. Se mide
       así: en el grafo del proyecto con sus enlaces abiertos y sin tanques ni embalses, la
       componente de la unión no tiene ninguna unión con demanda.

    Interpretaciones declaradas: un nudo de empalme **con** demanda sigue siendo un usuario y se
    evalúa; si el proyecto no declara demanda en ninguna unión, la regla 2 no se aplica (si no,
    no quedaría nada que evaluar). ``excluir``: nudos ya excluidos (sin servicio por diseño).
    """
    import networkx as nx

    excluir = set(excluir)
    juntas = [j for j in wn_proyecto.junction_name_list if j not in excluir]
    con_demanda = {j for j in juntas if _demanda_base(wn_proyecto.get_node(j)) > 0}
    sin_demanda = set(juntas) - con_demanda
    frontera = {e["nodo_proyecto"] for e in empalmes if e.get("confirmado")} & sin_demanda
    if con_demanda:
        g = nx.Graph()
        g.add_nodes_from(juntas)
        for enl in wn_proyecto.link_name_list:
            link = wn_proyecto.get_link(enl)
            if str(link.initial_status).upper() in ("CLOSED", "0", "LINKSTATUS.CLOSED"):
                continue
            a, b = link.start_node_name, link.end_node_name
            if a in g and b in g:
                g.add_edge(a, b)
        for comp in nx.connected_components(g):
            if not comp & con_demanda:
                frontera |= comp & sin_demanda
    return sorted(frontera)


# ─────────────────────────────── escenarios ───────────────────────────────


def _presiones_con_tolerancia(
    ctx: Ctx, escenario: str, regla: dict, vals: dict[str, float], hora: float | None, texto: str
) -> dict[str, Any] | None:
    """Hallazgos de presión mínima o máxima con las tolerancias por área de la regla (arts. 61 y 62).

    ``texto``: "Presión dinámica … en QMH" o "Presión estática". Sin tolerancias,
    todo nudo fuera del límite es un hallazgo con la severidad de la regla.
    Devuelve el resumen por banda (va al escenario y al dictamen) o ``None``.
    """
    minimo = regla.get("valor_min") is not None
    lim = float(regla["valor_min"] if minimo else regla["valor_max"])
    art = regla.get("articulo") or regla["codigo"]
    tol = regla.get("tolerancias")
    if isinstance(tol, str):
        tol = json.loads(tol)
    if tol and tol.get("bandas"):
        clasif, resumen = evaluar_tolerancias(vals, ctx.areas, tol)
    else:
        clasif = {n: (_sev(regla), 0) for n, p in vals.items() if (p < lim if minimo else p > lim)}
        resumen = None
    for nid in sorted(clasif, key=lambda n: vals[n] if minimo else -vals[n]):
        sev, banda = clasif[nid]
        p = vals[nid]
        if sev == "incumple":
            sev = _sev(regla)
        relacion = "bajo el mínimo" if minimo else "sobre el máximo"
        msg = f"{texto} {p:.2f} mca {relacion} de {lim:.0f} mca"
        if resumen:
            b = resumen[banda]
            signo = "bajo" if minimo else "sobre"
            estado = "fuera de" if sev == "incumple" else "dentro de"
            msg += (
                f"; {estado} la tolerancia del {art}: {b['fraccion'] * 100:.1f} % del área {signo} "
                f"{b['limite']:.0f} mca (máx. {b['fraccion_max'] * 100:.0f} %)"
            )
        ctx.hallazgo(escenario, regla, sev, "nodo", nid, p, lim, "mca", hora, msg)
    return {"medida_area": "Σ L/2 de las tuberías de cada unión", "bandas": resumen} if resumen else None


def esc_estatico(ctx: Ctx, wn, nodos: dict[str, str]) -> dict:
    regla = _regla(ctx.reglas, "P_MAX_EST")
    w = copy.deepcopy(wn)
    for j in w.junction_name_list:
        for ts in w.get_node(j).demand_timeseries_list:
            ts.base_value = 0.0
    for t in w.tank_name_list:
        tk = w.get_node(t)
        tk.init_level = tk.max_level
    pres = _correr(w, 0).node["pressure"].iloc[0]
    vals = {orig: float(pres[mid]) for orig, mid in nodos.items()}
    res: dict[str, Any] = {
        "estado": "ejecutado",
        "presion_max_mca": round(max(vals.values()), 3) if vals else None,
        "descripcion": "Demanda nula y tanques en nivel máximo.",
    }
    if not regla or regla.get("valor_max") is None:
        ctx.no_evaluada("P_MAX_EST", "Regla sin valor máximo definido")
        return res
    ctx.evaluadas.add("P_MAX_EST")
    tolerancia = _presiones_con_tolerancia(ctx, "estatico", regla, vals, 0, "Presión estática")
    if tolerancia:
        res["tolerancia"] = tolerancia
    return res


def esc_qmh(
    ctx: Ctx,
    wn,
    nodos: dict[str, str],
    tubos: dict[str, str],
    poblacion,
    diametros_mm,
    frontera: dict[str, str] | None = None,
) -> dict:
    r = _correr(copy.deepcopy(wn), 24)
    dem = r.node["demand"][list(nodos.values())].sum(axis=1)
    t_qmh = int(dem.idxmax())
    pres = r.node["pressure"].loc[t_qmh]
    vel = r.link["velocity"].loc[t_qmh]
    hora = t_qmh / SEG
    vals_p = {o: float(pres[m]) for o, m in nodos.items()}
    vals_v = {o: abs(float(vel[m])) for o, m in tubos.items()}
    res = {
        "estado": "ejecutado",
        "hora_qmh": hora,
        "demanda_qmh_lps": round(float(dem.loc[t_qmh]) * 1000, 3),
        "presion_min_mca": round(min(vals_p.values()), 3) if vals_p else None,
        "velocidad_max_ms": round(max(vals_v.values()), 3) if vals_v else None,
        "presiones_negativas": sum(1 for p in vals_p.values() if p < 0),
        "_t_qmh": t_qmh,
        "_presiones": vals_p,
    }
    if frontera:
        # D-M2-6: los nudos frontera no son usuarios; su presión se informa aparte
        res["_presiones_frontera"] = {o: round(float(pres[m]), 3) for o, m in frontera.items()}
    if res["presiones_negativas"]:
        res["nota"] = (
            "Hay presiones negativas: en modo DD EPANET no limita la demanda; "
            "indican déficit real de presión, no un valor físico."
        )

    pmin = regla_presion_minima(ctx.reglas, poblacion)
    if pmin is None or pmin.get("valor_min") is None:
        ctx.no_evaluada("P_MIN_DIN", "Sin población de diseño o regla sin valor")
    else:
        ctx.evaluadas.add(pmin["codigo"])
        tolerancia = _presiones_con_tolerancia(
            ctx, "qmh", pmin, vals_p, hora, f"Presión dinámica en QMH (hora {hora:.0f}):"
        )
        if tolerancia:
            res["tolerancia"] = tolerancia

    for cod, campo, cmp_, txt in (
        ("V_MIN", "valor_min", lambda v, lim: v < lim, "bajo el mínimo"),
        ("V_MAX", "valor_max", lambda v, lim: v > lim, "sobre el máximo"),
    ):
        regla = _regla(ctx.reglas, cod)
        if not regla or regla.get(campo) is None:
            ctx.no_evaluada(cod, "Regla sin valor definido (pendiente del ingeniero civil)")
            continue
        ctx.evaluadas.add(cod)
        lim = float(regla[campo])
        for lid, v in vals_v.items():
            if cmp_(v, lim):
                ctx.hallazgo(
                    "qmh",
                    regla,
                    _sev(regla),
                    "tuberia",
                    lid,
                    v,
                    lim,
                    "m/s",
                    hora,
                    f"Velocidad {v:.2f} m/s {txt} de {lim:.2f} m/s en QMH",
                )

    diametro_minimo(ctx, diametros_mm)
    return res


def diametro_minimo(ctx: Ctx, diametros_mm: dict[str, float]) -> None:
    """Diámetro mínimo según la zona del proyecto (art. 63 mod. 0799: urbana o rural; F27).

    Si el proyecto no declara la zona se aplica el mínimo urbano (el más
    exigente), pero solo como observación, y el mensaje lo dice.
    """
    zona = ctx.datos.get("zona")
    regla = elegir_regla(ctx.reglas, "diametro", "diseno", zona=zona or "urbana")
    if not regla or regla.get("valor_min") is None:
        ctx.no_evaluada("D_MIN", "Regla sin valor definido para la zona del proyecto")
        return
    ctx.evaluadas.add(regla["codigo"])
    lim = float(regla["valor_min"])
    nota = "" if zona else " (el proyecto no declara si es zona urbana o rural: se aplicó el mínimo urbano)"
    for lid, d in diametros_mm.items():
        if d < lim:
            ctx.hallazgo(
                "diseno",
                regla,
                _sev(regla) if zona else "advertencia",
                "tuberia",
                lid,
                d,
                lim,
                "mm",
                None,
                f"Diámetro {d:.0f} mm menor que el mínimo de {lim:.0f} mm{nota}",
            )


def es_hidrante(nodo: Any) -> bool:
    """Un nudo es hidrante si su etiqueta de [TAGS] dice HIDRANTE (o HYDRANT)."""
    etiqueta = str(getattr(nodo, "tag", None) or "").upper()
    return any(e in etiqueta for e in ETIQUETAS_HIDRANTE)


def distancias_a_hidrantes(wn_proyecto: Any) -> tuple[list[str], dict[str, float]]:
    """Hidrantes del proyecto y distancia por la red (m) de cada nudo al más cercano.

    Dijkstra multifuente sobre las tuberías del proyecto, con su longitud
    declarada; válvulas y bombas cuentan con longitud 0. Un nudo sin camino a
    ningún hidrante queda con distancia infinita.
    """
    import networkx as nx

    hidrantes = [j for j in wn_proyecto.junction_name_list if es_hidrante(wn_proyecto.get_node(j))]
    g = _grafo(wn_proyecto)
    dist: dict[str, float] = {j: float("inf") for j in wn_proyecto.junction_name_list}
    if hidrantes:
        alcanzados = nx.multi_source_dijkstra_path_length(g, hidrantes, weight="largo")
        for j in dist:
            if j in alcanzados:
                dist[j] = float(alcanzados[j])
    return hidrantes, dist


INTERPRETACION_ART71 = (
    "Art. 71 (separación entre hidrantes): la distancia se mide por la red (suma de las longitudes de tubería, "
    "lectura más exigente que la línea recta) entre hidrantes consecutivos: el árbol de expansión mínima de los "
    "hidrantes del proyecto no puede tener tramos mayores que la distancia máxima. Solo cuentan los hidrantes del "
    "proyecto. Sin hidrantes en más tubería que esa distancia, el proyecto incumple (arts. 70 num. 2 y 71). La "
    "cobertura de cada nudo (la mitad de la distancia) es un criterio técnico: solo produce observaciones."
)


def _regla_distancia_hidrantes(ctx: Ctx) -> tuple[dict | None, str, str]:
    """Regla del art. 71 según el tipo de zona: (regla, severidad, nota); ``None`` si no se puede evaluar."""
    regla = _regla(ctx.reglas, "HIDRANTE_DIST_MAX")
    tipo_zona = ctx.datos.get("tipo_zona")
    nota = ""
    if tipo_zona and tipo_zona not in ZONAS_RESIDENCIALES:
        # F27, art. 71: fuera de zona residencial manda el valor del cuerpo de bomberos o del prestador
        d_proyecto = ctx.datos.get("distancia_hidrantes_m")
        if d_proyecto is None:
            ctx.no_evaluada(
                "HIDRANTE_DIST_MAX",
                f"Zona {tipo_zona.replace('_', ' ')}: falta la distancia entre hidrantes del cuerpo de bomberos "
                "o del prestador (art. 71)",
            )
            return None, "", ""
        regla = {
            **(regla or {"codigo": "HIDRANTE_DIST_MAX", "articulo": "Art. 71", "estado_confirmacion": "confirmado"}),
            "valor_max": float(d_proyecto),
            "zona": tipo_zona,
            "tipo_fuente": "normativa",
        }
        nota = " (valor del cuerpo de bomberos o del prestador declarado en el proyecto)"
    if not regla or regla.get("valor_max") is None:
        ctx.no_evaluada("HIDRANTE_DIST_MAX", "Regla sin valor definido (pendiente del ingeniero civil)")
        return None, "", ""
    if not tipo_zona:
        nota = " (el proyecto no declara el tipo de zona: se aplicó la distancia residencial, como observación)"
    return regla, (_sev(regla) if tipo_zona else "advertencia"), nota


def separacion_hidrantes(wn_proyecto: Any, hidrantes: list[str]) -> list[tuple[str, str, float]]:
    """Tramos del árbol de expansión mínima de los hidrantes, con su distancia por la red (D-F11-7).

    Devuelve ``(hidrante_a, hidrante_b, metros)``; los hidrantes sin camino entre
    sí (partes del proyecto no conectadas) no forman tramo.
    """
    import networkx as nx

    g = _grafo(wn_proyecto)
    completo = nx.Graph()
    completo.add_nodes_from(hidrantes)
    for h in hidrantes:
        dist = nx.single_source_dijkstra_path_length(g, h, weight="largo")
        for otro in hidrantes:
            if otro != h and otro in dist:
                completo.add_edge(h, otro, largo=float(dist[otro]))
    arbol = nx.minimum_spanning_tree(completo, weight="largo")
    return sorted(((a, b, float(d["largo"])) for a, b, d in arbol.edges(data=True)), key=lambda t: (-t[2], t[0]))


def regla_hidrantes(ctx: Ctx, wn_proyecto: Any) -> dict[str, Any]:
    """Hidrantes del diseño: separación normativa (art. 71) y cobertura como criterio (D-F11-7).

    ``HIDRANTE_DIST_MAX`` (normativa): ningún tramo entre hidrantes consecutivos
    (árbol de expansión mínima, distancias por la red) supera la distancia
    máxima; sin hidrantes y con más tubería que esa distancia, un hallazgo.
    ``HIDRANTE_COBERTURA`` (criterio técnico): ningún nudo a más de su valor
    (150 m) del hidrante más cercano; solo observaciones.
    """
    regla, sev_regla, nota = _regla_distancia_hidrantes(ctx)
    if regla is None:
        return {"evaluada": False}
    ctx.evaluadas.add("HIDRANTE_DIST_MAX")
    d_max = float(regla["valor_max"])
    hidrantes, dist = distancias_a_hidrantes(wn_proyecto)
    longitud = sum(float(wn_proyecto.get_link(p).length) for p in wn_proyecto.pipe_name_list)
    res: dict[str, Any] = {
        "evaluada": True,
        "hidrantes": len(hidrantes),
        "distancia_max_m": d_max,
        "tramos_excedidos": 0,
        "faltantes": 0,
        "interpretacion": INTERPRETACION_ART71,
    }
    if not hidrantes:
        if longitud > d_max:
            res["faltantes"] = 1
            ctx.hallazgo(
                "diseno",
                regla,
                sev_regla,
                "proyecto",
                "-",
                longitud,
                d_max,
                "m",
                None,
                f"El proyecto no declara hidrantes ([TAGS] NODE <id> HIDRANTE) en {longitud:.0f} m de tubería; "
                f"la distancia máxima entre hidrantes es {d_max:.0f} m (arts. 70 num. 2 y 71){nota}",
            )
        return res

    tramos = separacion_hidrantes(wn_proyecto, hidrantes)
    res["separacion_max_m"] = round(tramos[0][2], 1) if tramos else None
    for a, b, metros in tramos:
        if metros <= d_max + 1e-6:
            continue
        res["tramos_excedidos"] += 1
        ctx.hallazgo(
            "diseno",
            regla,
            sev_regla,
            "nodo",
            b,
            metros,
            d_max,
            "m",
            None,
            f"Hidrante {b} a {metros:.0f} m por la red del hidrante más cercano ({a}); la distancia máxima entre "
            f"hidrantes es {d_max:.0f} m{nota}",
        )
    res["cobertura"] = cobertura_hidrantes(ctx, wn_proyecto, dist)
    return res


def cobertura_hidrantes(ctx: Ctx, wn_proyecto: Any, dist: dict[str, float]) -> dict[str, Any]:
    """``HIDRANTE_COBERTURA`` (criterio técnico, D-F11-7): nudos lejos del hidrante más cercano.

    Cada zona conexa de nudos a más del valor de la regla produce una
    observación en su nudo más alejado. Nunca rechaza.
    """
    import networkx as nx

    regla = _regla(ctx.reglas, "HIDRANTE_COBERTURA")
    if not regla or regla.get("valor_max") is None:
        ctx.no_evaluada("HIDRANTE_COBERTURA", "Criterio de cobertura sin valor")
        return {"evaluada": False}
    ctx.evaluadas.add("HIDRANTE_COBERTURA")
    radio = float(regla["valor_max"])
    lejanos = {j for j, d in dist.items() if d > radio}
    g = nx.Graph()
    g.add_nodes_from(lejanos)
    for enl in wn_proyecto.link_name_list:
        link = wn_proyecto.get_link(enl)
        if link.start_node_name in lejanos and link.end_node_name in lejanos:
            g.add_edge(link.start_node_name, link.end_node_name)
    zonas = 0
    for zona in sorted(nx.connected_components(g), key=lambda z: sorted(z)[0]):
        peor = max(sorted(zona), key=lambda j: dist[j])
        d = dist[peor]
        zonas += 1
        texto = (
            "sin camino a ningún hidrante" if d == float("inf") else f"a {d:.0f} m por la red del hidrante más cercano"
        )
        ctx.hallazgo(
            "diseno",
            regla,
            "advertencia",
            "nodo",
            peor,
            None if d == float("inf") else d,
            radio,
            "m",
            None,
            f"Cobertura de hidrantes: el nudo queda {texto} (criterio técnico de {radio:.0f} m, no lo fija la norma)"
            + (f"; la zona tiene {len(zona)} nudos" if len(zona) > 1 else ""),
        )
    return {"evaluada": True, "radio_m": radio, "zonas_lejanas": zonas}


# Art. 72: a partir de este diámetro de tubería el hidrante debe ser de 150 mm
TUBERIA_HIDRANTE_150_MM = 150.0
DENSIDAD_ALTA_HAB_HA = 200.0


def _zona_diametro_hidrante(datos: dict) -> tuple[str, str]:
    """Zona del art. 72 ('unifamiliar' = residencial < 200 hab/ha, 'densa' = el resto) y el supuesto, si lo hay."""
    tipo_zona = datos.get("tipo_zona")
    densidad = datos.get("densidad_hab_ha")
    if tipo_zona in ("comercial", "industrial"):
        return "densa", ""
    if tipo_zona in ZONAS_RESIDENCIALES:
        if densidad is not None:
            return ("unifamiliar" if float(densidad) < DENSIDAD_ALTA_HAB_HA else "densa"), ""
        zona = "unifamiliar" if tipo_zona == "residencial_unifamiliar" else "densa"
        return zona, (
            " (el proyecto no declara la densidad: se supuso "
            + ("menor" if zona == "unifamiliar" else "mayor o igual")
            + " de 200 hab/ha, como observación)"
        )
    if tipo_zona == "publica":
        return (
            "densa",
            " (el art. 72 no nombra la zona pública: se aplicó el valor de zonas comerciales, como observación)",
        )
    return "densa", " (el proyecto no declara el tipo de zona: se aplicó el valor más exigente, como observación)"


def diametro_hidrante(ctx: Ctx, wn_proyecto: Any) -> dict[str, Any]:
    """Diámetro mínimo de los hidrantes (art. 72; F27) frente al que declara el proyecto.

    El mínimo depende de la zona (75 mm residencial < 200 hab/ha; 100 mm comercial,
    industrial o residencial densa) y de la tubería mayor a la que se conecta el
    hidrante (150 mm si es de 150 mm o más). Sin hidrantes, o sin el diámetro
    declarado, la regla queda sin evaluar: nunca se supone un valor.
    """
    hidrantes = [j for j in wn_proyecto.junction_name_list if es_hidrante(wn_proyecto.get_node(j))]
    if not hidrantes:
        ctx.no_evaluada("HIDRANTE_DIAMETRO", "El proyecto no declara hidrantes")
        return {"evaluada": False}
    declarado = ctx.datos.get("diametro_hidrante_mm")
    if declarado is None:
        ctx.no_evaluada("HIDRANTE_DIAMETRO", "El proyecto no declara el diámetro de sus hidrantes (art. 72)")
        return {"evaluada": False}
    declarado = float(declarado)
    zona, supuesto = _zona_diametro_hidrante(ctx.datos)
    tuberia_max: dict[str, float] = {h: 0.0 for h in hidrantes}
    for nombre in wn_proyecto.pipe_name_list:
        tubo = wn_proyecto.get_link(nombre)
        for extremo in (tubo.start_node_name, tubo.end_node_name):
            if extremo in tuberia_max:
                tuberia_max[extremo] = max(tuberia_max[extremo], float(tubo.diameter) * 1000)
    res: dict[str, Any] = {"evaluada": True, "declarado_mm": declarado, "hidrantes": len(hidrantes), "faltantes": 0}
    for h in hidrantes:
        if tuberia_max[h] >= TUBERIA_HIDRANTE_150_MM - 0.5:
            regla, nota = elegir_regla(ctx.reglas, "diametro_hidrante_tub150", "diseno"), ""
        else:
            regla, nota = elegir_regla(ctx.reglas, "diametro_hidrante", "diseno", zona=zona), supuesto
        if not regla or regla.get("valor_min") is None:
            ctx.no_evaluada("HIDRANTE_DIAMETRO", "Regla del art. 72 sin valor para la zona del proyecto")
            continue
        ctx.evaluadas.add(regla["codigo"])
        lim = float(regla["valor_min"])
        if declarado < lim:
            res["faltantes"] += 1
            ctx.hallazgo(
                "diseno",
                regla,
                "advertencia" if nota else _sev(regla),
                "nodo",
                h,
                declarado,
                lim,
                "mm",
                None,
                f"Hidrante de {declarado:.0f} mm menor que el mínimo de {lim:.0f} mm del art. 72 "
                f"(tubería de {tuberia_max[h]:.0f} mm){nota}",
            )
    return res


def esc_eps72(ctx: Ctx, wn, nodos: dict[str, str], tanques: dict[str, str]) -> dict:
    w = copy.deepcopy(wn)
    r = _correr(w, 72, calidad_edad=True)
    pres = r.node["pressure"]
    edad_h = r.node["quality"] / SEG
    res = {"estado": "ejecutado", "horas": 72}

    regla_c = _regla(ctx.reglas, "CONTINUIDAD_TANQUES")
    if regla_c:
        ctx.evaluadas.add("CONTINUIDAD_TANQUES")
        for orig, mid in tanques.items():
            tk = w.get_node(mid)
            niveles = r.node["head"][mid] - tk.elevation
            vacio = niveles[niveles <= tk.min_level + 1e-3]
            if len(vacio):
                h = float(vacio.index[0]) / SEG
                ctx.hallazgo(
                    "eps72",
                    regla_c,
                    _sev(regla_c),
                    "tanque",
                    orig,
                    float(niveles.min()),
                    float(tk.min_level),
                    "m",
                    h,
                    f"El tanque llega a su nivel mínimo en la hora {h:.0f} de 72",
                )
        sin_servicio = 0
        for orig, mid in nodos.items():
            neg = pres[mid][pres[mid] <= 0]
            if len(neg):
                sin_servicio += 1
                h = float(neg.index[0]) / SEG
                ctx.hallazgo(
                    "eps72",
                    regla_c,
                    _sev(regla_c),
                    "nodo",
                    orig,
                    float(pres[mid].min()),
                    0.0,
                    "mca",
                    h,
                    f"Sin servicio (presión ≤ 0) desde la hora {h:.0f} de la simulación de 72 h",
                )
        res["nodos_sin_servicio"] = sin_servicio
    res["edad_max_h"] = round(float(edad_h[list(nodos.values())].iloc[-1].max()), 2) if nodos else None

    regla_e = _regla(ctx.reglas, "EDAD_AGUA_MAX")
    if not regla_e or regla_e.get("valor_max") is None:
        ctx.no_evaluada("EDAD_AGUA_MAX", "Regla sin valor definido (pendiente)")
    else:
        ctx.evaluadas.add("EDAD_AGUA_MAX")
        lim = float(regla_e["valor_max"])
        for orig, mid in nodos.items():
            e = float(edad_h[mid].iloc[-1])
            if e > lim:
                ctx.hallazgo(
                    "eps72",
                    regla_e,
                    _sev(regla_e),
                    "nodo",
                    orig,
                    e,
                    lim,
                    "h",
                    72,
                    f"Edad del agua {e:.1f} h al final de 72 h supera {lim:.0f} h",
                )
    return res


def _grafo(wn: Any) -> Any:
    """Grafo no dirigido de la red con la longitud de cada tubería (válvulas y bombas: 0)."""
    import networkx as nx

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        largo = float(link.length) if link.link_type == "Pipe" else 0.0
        a, b = link.start_node_name, link.end_node_name
        if not g.has_edge(a, b) or g[a][b]["largo"] > largo:
            g.add_edge(a, b, largo=largo)
    return g


def hidrantes_de_incendio(wn_proyecto: Any, presiones_qmh: dict[str, float], n: int) -> tuple[list[str], str]:
    """Los ``n`` puntos donde se abre el incendio, en la zona más desfavorable (F27).

    Si el proyecto declara hidrantes ([TAGS] HIDRANTE): el de menor presión en
    QMH y los ``n − 1`` hidrantes más cercanos a él por la red. Si no declara
    ninguno: el nudo de menor presión y los ``n − 1`` nudos más cercanos. Devuelve
    (nudos, criterio en texto para el dictamen).
    """
    import networkx as nx

    hidrantes = [j for j in wn_proyecto.junction_name_list if es_hidrante(wn_proyecto.get_node(j))]
    candidatos = [h for h in hidrantes if h in presiones_qmh] or list(presiones_qmh)
    peor = min(candidatos, key=lambda c: (presiones_qmh[c], c))
    dist = nx.single_source_dijkstra_path_length(_grafo(wn_proyecto), peor, weight="largo")
    cercanos = sorted((c for c in candidatos if c in dist), key=lambda c: (dist[c], c))[: max(n, 1)]
    tipo = "hidrantes declarados" if hidrantes else "nudos (el proyecto no declara hidrantes)"
    return cercanos, f"{len(cercanos)} {tipo}: el de menor presión en QMH ({peor}) y los más cercanos por la red"


def esc_incendio(ctx: Ctx, wn, wn_proyecto, nodos: dict[str, str], t_qmh: int, presiones_qmh: dict[str, float]) -> dict:
    """Incendio con N hidrantes a la vez en la hora de máximo consumo (F27, art. 70).

    El caudal por hidrante y el número de hidrantes simultáneos salen de las
    reglas por población y tipo de zona. La presión residual es un criterio
    técnico (la norma no la fija): solo produce observaciones.
    """
    poblacion = ctx.datos.get("poblacion")
    tipo_zona = ctx.datos.get("tipo_zona")
    rc = elegir_regla(ctx.reglas, "caudal_incendio", "incendio", poblacion=poblacion)
    rp = _regla(ctx.reglas, "INCENDIO_P_RESIDUAL")
    if not rc or rc.get("valor_min") is None or not rp or rp.get("valor_min") is None:
        motivo = (
            "Sin población de diseño para elegir el caudal de incendio (art. 70)"
            if rc is None and poblacion is None
            else "Falta el caudal de incendio o la presión residual (pendientes)"
        )
        ctx.no_evaluada("INCENDIO_P_RESIDUAL", motivo)
        return {"estado": "omitido", "motivo": motivo}
    supuestos: list[str] = []
    zona_h = ZONA_HIDRANTES.get(tipo_zona or "")
    rn = elegir_regla(ctx.reglas, "hidrantes_simultaneos", "incendio", poblacion=poblacion, zona=zona_h)
    if rn is None and tipo_zona is None:
        rn = elegir_regla(ctx.reglas, "hidrantes_simultaneos", "incendio", poblacion=poblacion, zona="densa")
        if rn is not None:
            supuestos.append("El proyecto no declara el tipo de zona: se usó el número de hidrantes de zona densa.")
    if rn is None or rn.get("valor_min") is None:
        n = 1
        supuestos.append("Sin regla de hidrantes simultáneos aplicable (art. 70): se simuló un hidrante.")
    else:
        n = int(float(rn["valor_min"]))
        ctx.evaluadas.add(rn["codigo"])
    q_lps = float(rc["valor_min"])
    puntos, criterio = hidrantes_de_incendio(wn_proyecto, presiones_qmh, n)
    if len(puntos) < n:
        supuestos.append(f"El proyecto solo tiene {len(puntos)} puntos posibles para {n} hidrantes simultáneos.")
    w = copy.deepcopy(wn)
    for punto in puntos:
        w.get_node(nodos[punto]).add_demand(q_lps / 1000.0, None, "incendio")
    r = _correr(w, t_qmh / SEG)
    pres = r.node["pressure"].iloc[-1]
    vals = {o: float(pres[m]) for o, m in nodos.items()}
    ctx.evaluadas.add(rc["codigo"])
    ctx.evaluadas.add("INCENDIO_P_RESIDUAL")
    lim = float(rp["valor_min"])
    lista = ", ".join(puntos)
    for nid, p in vals.items():
        if p < lim:
            ctx.hallazgo(
                "incendio",
                rp,
                _sev(rp),
                "nodo",
                nid,
                p,
                lim,
                "mca",
                t_qmh / SEG,
                f"Con {len(puntos)} × {q_lps:.1f} L/s de incendio ({lista}), presión residual {p:.2f} mca "
                f"< {lim:.0f} mca (criterio técnico)",
            )
    return {
        "estado": "ejecutado",
        "nodo_critico": puntos[0] if puntos else None,
        "hidrantes": puntos,
        "hidrantes_simultaneos": n,
        "caudal_incendio_lps": q_lps,
        "caudal_total_lps": round(q_lps * len(puntos), 3),
        "criterio": criterio,
        "regla_caudal": rc["codigo"],
        "regla_hidrantes": rn["codigo"] if rn else None,
        "supuestos": supuestos,
        "interpretacion": (
            "La norma dice que el caudal de incendio no es adicional al máximo horario; el motor lo suma en la "
            "hora de máximo consumo (criterio más exigente). Interpretación a confirmar por el ingeniero firmante."
        ),
        "presion_residual_min_mca": round(min(vals.values()), 3),
        "hora": t_qmh / SEG,
    }


# Comprobaciones de valores declarados por el proyecto (F27): (regla, campo, texto, unidad, selector)
DECLARADOS = (
    ("dotacion_neta", "dotacion_neta", "Dotación neta declarada", "L/hab·día", "altitud"),
    ("k1", "k1", "Coeficiente K1 declarado", "", "poblacion"),
    ("k2", "k2", "Coeficiente K2 declarado", "", "poblacion"),
    ("perdidas", "perdidas_pct", "Pérdidas técnicas de diseño declaradas", "%", None),
)
# Puntos de lavado que se simulan como máximo (uno por simulación)
MAX_PUNTOS_LAVADO = 30


def comprobaciones_declaradas(ctx: Ctx) -> dict[str, Any]:
    """Dotación (art. 43), K1/K2 (art. 47 par. 2) y pérdidas (art. 44) declaradas por el proyecto (F27).

    Si el proyecto no declara el valor (o la altitud para la dotación), la regla
    queda "no evaluada" con el motivo: nunca se supone un valor.
    """
    res: dict[str, Any] = {}
    for parametro, campo, texto, unidad, selector in DECLARADOS:
        valor = ctx.datos.get(campo)
        if selector == "altitud":
            altitud = ctx.datos.get("altitud_msnm")
            regla = elegir_regla(ctx.reglas, parametro, "declarado", altitud=altitud)
            falta = "la dotación neta" if valor is None else ("la altitud" if altitud is None else None)
        elif selector == "poblacion":
            regla = elegir_regla(ctx.reglas, parametro, "declarado", poblacion=ctx.datos.get("poblacion"))
            falta = texto.lower().replace(" declarado", "") if valor is None else None
        else:
            regla = elegir_regla(ctx.reglas, parametro, "declarado")
            falta = "las pérdidas técnicas de diseño" if valor is None else None
        codigo = regla["codigo"] if regla else parametro.upper()
        if falta or valor is None:
            ctx.no_evaluada(codigo, f"El proyecto no declara {falta or texto.lower()}")
            continue
        if not regla or regla.get("valor_max") is None:
            ctx.no_evaluada(codigo, "Sin regla aplicable con valor")
            continue
        ctx.evaluadas.add(codigo)
        lim = float(regla["valor_max"])
        valor = float(valor)
        res[campo] = {"valor": valor, "limite": lim, "regla": codigo}
        if valor > lim:
            ctx.hallazgo(
                "diseno",
                regla,
                _sev(regla),
                "proyecto",
                "-",
                valor,
                lim,
                unidad or None,
                None,
                f"{texto} {valor:g}{(' ' + unidad) if unidad else ''} supera el máximo de {lim:g} "
                f"({regla.get('articulo')})",
            )
    return res


def comprobacion_lavado(ctx: Ctx, wn, wn_proyecto, nodos: dict[str, str], tubos: dict[str, str]) -> dict[str, Any]:
    """¿Puede la red alcanzar 1,8 m/s para lavado (art. 92A, regla de operación; F27)?

    En la hora de menor consumo se abre, uno a la vez, cada hidrante del proyecto
    (o cada punta muerta si no declara hidrantes) con el caudal que da 1,8 m/s en
    la tubería más grande que llega a él. Si la presión en ese punto queda
    negativa, la red no puede entregar ese caudal: observación (no rechaza un
    diseño). A lo sumo ``MAX_PUNTOS_LAVADO`` puntos; si hay más, se dice.
    """
    import math

    regla = _regla(ctx.reglas, "LAVADO_V_MIN")
    if not regla or regla.get("valor_min") is None:
        ctx.no_evaluada("LAVADO_V_MIN", "Regla de lavado sin valor")
        return {"estado": "omitido"}
    v_lavado = float(regla["valor_min"])
    hidrantes = [j for j in wn_proyecto.junction_name_list if es_hidrante(wn_proyecto.get_node(j)) and j in nodos]
    puntas = [j for j in nodos if len(wn_proyecto.get_links_for_node(j)) == 1]
    candidatos = hidrantes or puntas
    if not candidatos:
        ctx.no_evaluada("LAVADO_V_MIN", "El proyecto no tiene hidrantes ni puntas muertas donde lavar")
        return {"estado": "omitido"}
    puntos = sorted(candidatos)[:MAX_PUNTOS_LAVADO]
    base = _correr(copy.deepcopy(wn), 24)
    t_min = int(base.node["demand"][list(nodos.values())].sum(axis=1).idxmin())
    ctx.evaluadas.add("LAVADO_V_MIN")
    sin_capacidad = []
    for punto in puntos:
        tubos_punto = [
            wn_proyecto.get_link(x)
            for x in wn_proyecto.get_links_for_node(punto)
            if wn_proyecto.get_link(x).link_type == "Pipe"
        ]
        if not tubos_punto:
            continue
        diametro = max(float(t.diameter) for t in tubos_punto)
        q = v_lavado * math.pi * diametro**2 / 4  # m³/s
        w = copy.deepcopy(wn)
        w.get_node(nodos[punto]).add_demand(q, None, "lavado")
        p = float(_correr(w, t_min / SEG).node["pressure"].iloc[-1][nodos[punto]])
        if p < 0:
            sin_capacidad.append(punto)
            ctx.hallazgo(
                "lavado",
                regla,
                _sev(regla),
                "nodo",
                punto,
                p,
                0.0,
                "mca",
                t_min / SEG,
                f"Para lavar a {v_lavado:g} m/s la tubería de {diametro * 1000:.0f} mm de {punto} hacen falta "
                f"{q * 1000:.1f} L/s; con ese caudal la presión queda en {p:.1f} mca (art. 92A, regla de operación)",
            )
    return {
        "estado": "ejecutado",
        "puntos": len(puntos),
        "puntos_omitidos": max(0, len(candidatos) - len(puntos)),
        "sin_capacidad": sin_capacidad,
        "hora": t_min / SEG,
        "criterio": (
            f"{'Hidrantes' if hidrantes else 'Puntas muertas'} abiertos de uno en uno en la hora de menor consumo "
            f"con el caudal de {v_lavado:g} m/s en su tubería más grande"
        ),
    }


def malla_de_paso(ctx: Ctx, flujos_empalme: Any, empalmes: list[dict]) -> dict[str, Any] | None:
    """Advierte si el proyecto queda atravesado por caudal de la red pública (paso 0 de F26).

    ``flujos_empalme``: caudal (m³/s, DataFrame tiempo × tubería ``PE{k}``) de las
    tuberías de empalme, positivo de la red existente hacia el proyecto. Si en
    algún instante un empalme entrega agua a la red pública mientras otro la
    recibe, el agua pública pasa por el proyecto ("malla de paso"): el proyecto
    debería tener un solo empalme o válvulas de retención.
    """
    confirmados = [e for e in empalmes if e.get("confirmado")]
    if len(confirmados) < 2 or flujos_empalme is None or flujos_empalme.empty:
        return None
    q = flujos_empalme * 1000.0  # L/s
    entrada = q.clip(lower=0).sum(axis=1)
    salida = (-q).clip(lower=0).sum(axis=1)
    paso = entrada.combine(salida, min)
    if float(paso.max()) <= TOL_MALLA_PASO_LPS:
        return {"detectada": False}
    t = paso.idxmax()
    q_max = float(paso.loc[t])
    hora = float(t) / SEG
    salidas = [c for c in q.columns if float(q.loc[t, c]) < -TOL_MALLA_PASO_LPS]
    columna = salidas[0] if salidas else q.columns[0]
    empalme = confirmados[int(str(columna)[2:])]
    ctx.hallazgo(
        "empalme",
        {"codigo": MALLA_DE_PASO, "articulo": None, "tipo_fuente": "criterio_tecnico"},
        "advertencia",
        "nodo",
        empalme["nodo_proyecto"],
        q_max,
        TOL_MALLA_PASO_LPS,
        "L/s",
        hora,
        f"Malla de paso: {q_max:.2f} L/s de la red pública entran por un empalme y salen por "
        f"{empalme['nodo_proyecto']}↔{empalme['nodo_existente']} (hora {hora:.0f}). "
        "Use un solo empalme o instale válvulas de retención.",
    )
    return {"detectada": True, "caudal_paso_max_lps": round(q_max, 3), "hora": hora}


def esc_empalme(
    ctx: Ctx, wn_existente, wn_acoplado, poblacion_existente: int | None, empalmes: list[dict] | None = None
) -> dict:
    """Escenario A (red existente sola) frente a B (con el proyecto), mismas condiciones (F24c, D-M2-5).

    La comparación se hace en la hora de máxima demanda de la red existente (la condición
    crítica de diseño); el promedio diario y el mínimo del periodo se informan aparte, sin
    decidir el veredicto.
    """
    exist = list(wn_existente.junction_name_list)
    solo = _correr(copy.deepcopy(wn_existente), 24)
    dem = solo.node["demand"][exist].sum(axis=1)
    t = int(dem.idxmax())
    serie_a = solo.node["pressure"][exist]
    acop = _correr(copy.deepcopy(wn_acoplado), 24)
    serie_b = acop.node["pressure"][exist]
    p_solo = serie_a.loc[t]
    p_acop = serie_b.loc[t]
    delta = p_acop - p_solo
    res = {
        "estado": "ejecutado",
        "hora": t / SEG,
        "usuarios_existentes": len(exist),
        "caida_max_mca": round(float(-delta.min()), 3) if len(delta) else 0.0,
    }
    pe = [c for c in acop.link["flowrate"].columns if str(c).startswith("PE")]
    malla = malla_de_paso(ctx, acop.link["flowrate"][pe] if pe else None, empalmes or [])
    if malla is not None:
        res["malla_de_paso"] = malla

    pmin = regla_presion_minima(ctx.reglas, poblacion_existente)
    if pmin is None or pmin.get("valor_min") is None:
        ctx.no_evaluada(
            "EMPALME_P_MIN",
            "Población de diseño del sistema existente por confirmar: sin ella no se elige el límite del art. 61",
        )
    else:
        res.update(
            impacto_incremental(
                ctx,
                pmin,
                {n: float(p_solo[n]) for n in exist},
                {n: float(p_acop[n]) for n in exist},
                areas_nudos(wn_existente),
                t / SEG,
                indicadores={
                    n: (
                        float(serie_a[n].mean()),
                        float(serie_a[n].min()),
                        float(serie_b[n].mean()),
                        float(serie_b[n].min()),
                    )
                    for n in exist
                },
            )
        )
    return res


# F24c (D-M2-5): umbrales técnicos de la caída en usuarios existentes (criterio del ingeniero civil
# revisor; editables por versión del conjunto de reglas). Si una regla falta, se usa este valor y
# se declara como no evaluada.
UMBRALES_CAIDA = {
    "EMPALME_CAIDA_MENOR": 0.05,
    "EMPALME_CAIDA_REVISION": 0.10,
    "EMPALME_CAIDA_SIGNIFICATIVA": 0.30,
}
CLASES_CAIDA = ("despreciable", "menor", "requiere_revision", "significativa")
EXCEPCION_USUARIOS_EXISTENTES = "EMPALME_USUARIOS_EXISTENTES"

INTERPRETACION_EMPALME_ART61 = (
    "Criterio técnico del ingeniero civil revisor (F24c), no concepto jurídico: se separa el cumplimiento normativo "
    "del impacto incremental. El art. 61 se verifica en los nudos de consumo del proyecto, en la hora de máxima "
    "demanda y con las tolerancias por área. Sobre los usuarios existentes se comparan A (sin el proyecto) y B "
    "(con el proyecto) en la misma hora: el déficit que ya existía en A es de la red existente y se informa "
    "aparte; la variación es del proyecto. Todo usuario que pasa de >= a < un límite del art. 61 se marca, sea "
    "cual sea la caída. Rechaza solo llevar a un usuario por debajo del límite absoluto (la última banda del "
    "art. 61) con una caída mayor o igual al umbral de revisión."
)


def _umbrales_caida(ctx: Ctx) -> dict[str, float]:
    out = {}
    for cod, defecto in UMBRALES_CAIDA.items():
        r = _regla(ctx.reglas, cod)
        if r and r.get("valor_max") is not None:
            ctx.evaluadas.add(cod)
            out[cod] = float(r["valor_max"])
        else:
            ctx.no_evaluada(cod, f"Umbral técnico sin definir: se usa {defecto:.2f} m (criterio del revisor)")
            out[cod] = defecto
    return out


def clase_caida(caida: float, umbrales: dict[str, float]) -> str:
    """Clase de la caída de presión (m) según los umbrales técnicos (bordes: el mayor manda)."""
    if caida > umbrales["EMPALME_CAIDA_SIGNIFICATIVA"]:
        return "significativa"
    if caida >= umbrales["EMPALME_CAIDA_REVISION"]:
        return "requiere_revision"
    if caida >= umbrales["EMPALME_CAIDA_MENOR"]:
        return "menor"
    return "despreciable"


def ordenar_usuarios_impacto(usuarios: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Orden de la tabla de impacto (F24d, D-M2b-3, ADR 0017).

    Primero, todos los usuarios que cruzan un límite, del límite más bajo que cruzan al más
    alto y, dentro de cada uno, de mayor a menor caída; después, el resto de mayor a menor
    caída. Un umbral de variación nunca saca a un cruce del principio de la lista.
    """

    def clave(f: dict[str, Any]) -> tuple[int, float, float, str]:
        cruza = f.get("cruza") or []
        return (0 if cruza else 1, min(cruza) if cruza else 0.0, float(f["variacion_m"]), str(f["nudo"]))

    return sorted(usuarios, key=clave)


def cruces_por_limite(usuarios: list[dict[str, Any]], limites: list[float]) -> list[dict[str, Any]]:
    """Usuarios que cruzan cada límite, del absoluto al más alto (un usuario puede estar en varios)."""
    out = []
    for limite in sorted(limites):
        nudos = [u for u in usuarios if limite in (u.get("cruza") or [])]
        caidas = [-float(u["variacion_m"]) for u in nudos]
        out.append(
            {
                "limite": limite,
                "usuarios": len(nudos),
                "nudos": [u["nudo"] for u in nudos],
                "caida_min_m": round(min(caidas), 3) if caidas else None,
                "caida_max_m": round(max(caidas), 3) if caidas else None,
            }
        )
    return out


def impacto_incremental(
    ctx: Ctx,
    pmin: dict,
    p_solo: dict[str, float],
    p_acop: dict[str, float],
    areas: dict[str, float],
    hora: float,
    indicadores: dict[str, tuple[float, float, float, float]] | None = None,
) -> dict[str, Any]:
    """Impacto incremental del proyecto sobre los usuarios existentes (F24c, D-M2-5).

    Por usuario: presión A y B en la hora de máxima demanda, variación absoluta y
    porcentual, clase de la caída y límites del art. 61 que cruza (de >= a <). Los
    límites y el absoluto (la última banda) son normativos; los umbrales de la caída,
    criterio técnico. Hallazgos:

    - cruza el absoluto con caída >= revisión → ``incumple`` (art. 61): RECHAZADO,
      admite una excepción justificada del ingeniero firmante;
    - cruza un límite con caída menor que revisión, o cae >= revisión sin quedar bajo
      el absoluto (o ya estaba bajo él en A) → ``advertencia`` (revisión técnica).

    Una caída despreciable o menor que no cruza ningún límite no produce hallazgo.
    """
    lim = float(pmin["valor_min"])
    art = pmin.get("articulo") or pmin["codigo"]
    tol = pmin.get("tolerancias")
    if isinstance(tol, str):
        tol = json.loads(tol)
    bandas = [(float(b["limite"]), float(b["fraccion_max"])) for b in (tol or {}).get("bandas") or []] or [(lim, 0.0)]
    limites = [b[0] for b in bandas]
    absoluto = min(limites)
    umb = _umbrales_caida(ctx)
    revision = umb["EMPALME_CAIDA_REVISION"]
    peso = {n: areas.get(n, 0.0) for n in p_solo}
    if sum(peso.values()) <= 0:
        peso = {n: 1.0 for n in p_solo}
    total = sum(peso.values()) or 1.0

    # Área de cada banda. F24d (D-M2b-3): el aumento es el área NUEVA que el proyecto lleva bajo el
    # límite (>= en A y < en B), no la resta neta de porcentajes: si otros usuarios suben, la resta
    # neta puede salir negativa aunque el proyecto lleve a alguien bajo el límite. La resta neta se
    # informa aparte como ``variacion_neta``.
    resumen_bandas = []
    for limite, fmax in bandas:
        a = sum(peso[n] for n in p_solo if p_solo[n] < limite) / total
        b = sum(peso[n] for n in p_solo if p_acop[n] < limite) / total
        llevados = [n for n in p_solo if p_solo[n] >= limite > p_acop[n]]
        nueva = sum(peso[n] for n in llevados) / total
        resumen_bandas.append(
            {
                "limite": limite,
                "fraccion_max": fmax,
                "fraccion_sin_proyecto": round(a, 4),
                "fraccion_con_proyecto": round(b, 4),
                "aumento_por_proyecto": round(nueva, 6),
                "variacion_neta": round(b - a, 4),
                "llevados_por_proyecto": len(llevados),
                "fraccion_llevada": round(nueva, 6),
            }
        )

    conteo = dict.fromkeys(CLASES_CAIDA, 0)
    usuarios: list[dict[str, Any]] = []
    rechazan: list[str] = []
    for n in p_solo:
        pa, pb = p_solo[n], p_acop[n]
        caida = pa - pb
        clase = clase_caida(caida, umb) if caida > 0 else "despreciable"
        conteo[clase] += 1
        cruces = [L for L in limites if pa >= L > pb]
        bajo_absoluto = pb < absoluto
        if not cruces and clase in ("despreciable", "menor"):
            continue
        fila: dict[str, Any] = {
            "nudo": n,
            "presion_a": round(pa, 3),
            "presion_b": round(pb, 3),
            "variacion_m": round(pb - pa, 3),
            "variacion_pct": round((pb - pa) / pa * 100, 2) if abs(pa) > 1e-9 else None,
            "clase": clase,
            "cruza": cruces,
            "deficit_previo": pa < lim,
        }
        if indicadores and n in indicadores:
            ma, mina, mb, minb = indicadores[n]
            fila.update(
                {
                    "media_a": round(ma, 3),
                    "minimo_a": round(mina, 3),
                    "media_b": round(mb, 3),
                    "minimo_b": round(minb, 3),
                }
            )
        if absoluto in cruces and caida >= revision:
            fila["resultado"] = "rechaza"
            rechazan.append(n)
            ctx.hallazgo(
                "empalme",
                pmin,
                _sev(pmin),
                "red_existente",
                n,
                pb,
                absoluto,
                "mca",
                hora,
                f"El proyecto lleva a este usuario existente de {pa:.2f} a {pb:.2f} mca (caída {caida:.2f} m, "
                f">= {revision:.2f} m), por debajo del límite absoluto de {absoluto:.0f} mca del {art}: requiere "
                "corrección (o una excepción justificada del ingeniero firmante)",
            )
        else:
            fila["resultado"] = "revision_tecnica"
            if cruces:
                texto = (
                    f"Cambio de condición normativa: el usuario existente pasa de {pa:.2f} a {pb:.2f} mca y cruza "
                    f"{', '.join(f'{c:.0f}' for c in cruces)} mca ({art}) con una caída de {caida:.2f} m "
                    f"({clase.replace('_', ' ')}): requiere revisión técnica"
                )
            elif bajo_absoluto:
                texto = (
                    f"El usuario existente ya estaba bajo {absoluto:.0f} mca sin el proyecto ({pa:.2f} mca) y baja "
                    f"{caida:.2f} m más ({pb:.2f} mca): empeora un déficit preexistente; requiere revisión técnica"
                )
            else:
                texto = (
                    f"Caída de {caida:.2f} m ({clase.replace('_', ' ')}) en un usuario existente ({pa:.2f} → "
                    f"{pb:.2f} mca) sin quedar bajo {absoluto:.0f} mca: requiere revisión técnica"
                )
            ctx.hallazgo(
                "empalme",
                {
                    "codigo": "EMPALME_CAIDA_REVISION",
                    "articulo": art if cruces else None,
                    "tipo_fuente": "criterio_tecnico",
                },
                "advertencia",
                "red_existente",
                n,
                pb,
                min(cruces) if cruces else None,
                "mca",
                hora,
                texto,
            )
        usuarios.append(fila)
    usuarios = ordenar_usuarios_impacto(usuarios)
    previos = [n for n in p_solo if p_solo[n] < lim]
    return {
        "usuarios_bajo_minimo_por_proyecto": sum(1 for n in p_solo if p_solo[n] >= lim > p_acop[n]),
        "usuarios_bajo_minimo_antes_del_proyecto": len(previos),
        "impacto_existentes": {
            "criterio": "F24c: cumplimiento normativo separado del impacto incremental (A sin proyecto, B con él)",
            "hora": hora,
            "limites_mca": limites,
            "limite_absoluto_mca": absoluto,
            "umbrales_caida_m": {
                "menor": umb["EMPALME_CAIDA_MENOR"],
                "requiere_revision": umb["EMPALME_CAIDA_REVISION"],
                "significativa": umb["EMPALME_CAIDA_SIGNIFICATIVA"],
            },
            "conteo_por_clase": conteo,
            # F24d (D-M2b-3): sin tope. Los que cruzan un límite van primero y completos.
            "usuarios": usuarios,
            "usuarios_listados_de": len(usuarios),
            "cruces_por_limite": cruces_por_limite(usuarios, limites),
            "rechazan": len(rechazan),
            "excepcion_posible": bool(rechazan),
            "deficit_preexistente": {
                "usuarios": len(previos),
                "fraccion_area": round(sum(peso[n] for n in previos) / total, 4),
                "nudos": sorted(previos, key=lambda x: p_solo[x])[:50],
            },
            "bandas": resumen_bandas,
            "medida_area": "Σ L/2 de las tuberías de cada unión de la red existente",
            "indicadores": "Promedio diario y mínimo del periodo simulado (24 h) en A y en B: informativos",
            "interpretacion": INTERPRETACION_EMPALME_ART61,
        },
    }


# ─────────────────────────────── orquestación ─────────────────────────────


def registrar_sin_servicio(ctx: Ctx, wn_proyecto: Any, aislados: list[str]) -> dict[str, Any] | None:
    """Marca los nudos sin servicio por diseño (D-F11-10); los que tienen demanda, como observación."""
    if not aislados:
        return None
    con_demanda = []
    for j in aislados:
        tsl = wn_proyecto.get_node(j).demand_timeseries_list
        base = sum(float(ts.base_value) for ts in tsl) if tsl else 0.0
        if base > 0:
            con_demanda.append(j)
            ctx.hallazgo(
                "diseno",
                {"codigo": SIN_SERVICIO_POR_DISENO, "articulo": None, "tipo_fuente": "criterio_tecnico"},
                "advertencia",
                "nodo",
                j,
                base * 1000,
                None,
                "L/s",
                None,
                f"El nudo tiene {base * 1000:.2f} L/s de demanda y queda sin servicio por un elemento cerrado del "
                "diseño: revise si el cierre es intencional",
            )
    return {
        "estado": "no_aplica",
        "nudos": aislados,
        "con_demanda": con_demanda,
        "motivo": "Nudos detrás de un empalme o una válvula cerrados por diseño: sus presiones no se evalúan",
    }


def interpretaciones(escenarios: dict[str, dict], tipo: str) -> list[str]:
    """Interpretaciones de la norma que aplicó esta auditoría (F27 y F27b), para el dictamen y el firmante."""
    out = [INTERPRETACION_ART71]
    if tipo == "ampliacion":
        out.append(INTERPRETACION_EMPALME_ART61)
    return out


def veredicto(
    hallazgos: list[dict], reglas: dict[str, dict], no_evaluadas: dict[str, str], escenarios: dict[str, dict]
) -> str:
    if any(h["severidad"] == "incumple" for h in hallazgos):
        return "RECHAZADO"
    pendientes = any(r["estado_confirmacion"] != "confirmado" and r.get("activo", True) for r in reglas.values())
    omitidos = any(e.get("estado") != "ejecutado" for e in escenarios.values())
    if hallazgos or no_evaluadas or pendientes or omitidos:
        return "APROBADO_CON_OBSERVACIONES"
    return "APROBADO"


def huella(contenido: dict) -> str:
    canon = json.dumps(contenido, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def auditar(
    ruta_proyecto: str,
    tipo: str,
    poblacion: int | None,
    reglas: dict[str, dict],
    coords: dict[str, tuple[float, float]],
    diagnostico: dict,
    empalmes: list[dict],
    ruta_existente: str | None = None,
    poblacion_existente: int | None = None,
    datos: dict | None = None,
    demanda_reemplazada: list[str] | None = None,
) -> dict:
    """Audita un proyecto. ``datos``: lo que declara el proyecto (F27): zona, tipo_zona,
    distancia_hidrantes_m, dotacion_neta, k1, k2, perdidas_pct, altitud_msnm,
    diametro_hidrante_mm y densidad_hab_ha. ``demanda_reemplazada`` (F27b, D-F11-8):
    nudos de la red existente cuya demanda atiende el proyecto, confirmados por el usuario."""
    import wntr

    wn_p = wntr.network.WaterNetworkModel(ruta_proyecto)
    ctx = Ctx(reglas, coords, {**(datos or {}), "poblacion": poblacion})
    ctx.areas = areas_nudos(wn_p)
    supuestos: list[str] = []

    for p in diagnostico.get("problemas", []):
        if p["severidad"] == "advertencia":
            ctx.hallazgos.append(
                {
                    "escenario": "topologia",
                    "regla_codigo": p["codigo"],
                    "articulo": None,
                    "tipo_fuente": "criterio_tecnico",
                    "severidad": "advertencia",
                    "elemento_tipo": p["elemento_tipo"],
                    "elemento_id": p["elemento_id"],
                    "valor": p.get("valor"),
                    "limite": None,
                    "unidad": None,
                    "hora": None,
                    "mensaje": p["mensaje"],
                    "lon": coords.get(p["elemento_id"], (None, None))[0],
                    "lat": coords.get(p["elemento_id"], (None, None))[1],
                }
            )

    if tipo == "ampliacion":
        wn_e = wntr.network.WaterNetworkModel(ruta_existente)  # solo lectura
        wn, mapa, supuestos = modelo_acoplado(wn_e, wn_p, empalmes, demanda_reemplazada)
    else:
        wn_e, wn = None, wn_p
        mapa = {n: n for n in wn_p.node_name_list + wn_p.link_name_list}

    # D-F11-10: los nudos sin camino a una fuente por un elemento cerrado no se evalúan por presión
    aislados_modelo = sin_servicio_por_diseno(wn)
    aislados = sorted(j for j in wn_p.junction_name_list if mapa[j] in aislados_modelo)
    sin_servicio = registrar_sin_servicio(ctx, wn_p, aislados)
    if aislados:
        supuestos.append(
            f"{len(aislados)} nudos del proyecto quedan sin servicio por un elemento cerrado del diseño "
            f"({', '.join(aislados[:15])}{'…' if len(aislados) > 15 else ''}): no se evalúan sus presiones."
        )
    frontera = frontera_del_proyecto(wn_p, empalmes if tipo == "ampliacion" else [], aislados)
    if frontera:
        supuestos.append(
            f"{len(frontera)} nudos del proyecto son frontera, no usuarios (empalmes sin demanda o uniones sin "
            f"demanda que solo se alimentan por la red existente o un tanque): {', '.join(frontera[:15])}"
            f"{'…' if len(frontera) > 15 else ''}. Se excluyen de las presiones del proyecto (estática, QMH e "
            "incendio) y se informan aparte; su efecto se mide en el escenario de empalme."
        )
    nodos = {j: mapa[j] for j in wn_p.junction_name_list if j not in aislados}
    nodos_presion = {j: m for j, m in nodos.items() if j not in frontera}
    nodos_frontera = {j: nodos[j] for j in frontera}
    tubos = {enl: mapa[enl] for enl in wn_p.pipe_name_list}
    tanques = {t: mapa[t] for t in wn_p.tank_name_list}
    diametros = {enl: float(wn_p.get_link(enl).diameter) * 1000 for enl in wn_p.pipe_name_list}

    escenarios: dict[str, dict] = {}
    for nombre, fn in (
        ("estatico", lambda: esc_estatico(ctx, wn, nodos_presion)),
        ("qmh", lambda: esc_qmh(ctx, wn, nodos_presion, tubos, poblacion, diametros, nodos_frontera)),
    ):
        try:
            escenarios[nombre] = fn()
        except Exception as exc:
            logger.exception("Escenario %s falló", nombre)
            escenarios[nombre] = {"estado": "error", "motivo": str(exc)[:300]}

    try:
        regla_hidrantes(ctx, wn_p)
    except Exception:
        logger.warning("Auditoría: la revisión de hidrantes falló; queda sin evaluar", exc_info=True)
        ctx.no_evaluada("HIDRANTE_DIST_MAX", "No se pudo revisar la cobertura de hidrantes")

    try:
        diametro_hidrante(ctx, wn_p)
    except Exception:
        logger.warning("Auditoría: la revisión del diámetro de hidrantes falló; queda sin evaluar", exc_info=True)
        ctx.no_evaluada("HIDRANTE_DIAMETRO", "No se pudo revisar el diámetro de los hidrantes")

    q = escenarios.get("qmh", {})
    try:
        escenarios["eps72"] = esc_eps72(ctx, wn, nodos, tanques)
    except Exception as exc:
        logger.warning("Auditoría: el escenario EPS 72 h falló; queda como error en el dictamen", exc_info=True)
        escenarios["eps72"] = {"estado": "error", "motivo": str(exc)[:300]}
    if q.get("estado") == "ejecutado":
        try:
            escenarios["incendio"] = esc_incendio(ctx, wn, wn_p, nodos_presion, q["_t_qmh"], q["_presiones"])
        except Exception as exc:
            logger.warning("Auditoría: el escenario de incendio falló; queda como error en el dictamen", exc_info=True)
            escenarios["incendio"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        escenarios["incendio"] = {"estado": "omitido", "motivo": "QMH no se ejecutó"}
    try:
        escenarios["diseno_declarado"] = {"estado": "ejecutado", **comprobaciones_declaradas(ctx)}
    except Exception as exc:
        logger.warning("Auditoría: las comprobaciones declaradas fallaron", exc_info=True)
        escenarios["diseno_declarado"] = {"estado": "error", "motivo": str(exc)[:300]}
    try:
        escenarios["lavado"] = comprobacion_lavado(ctx, wn, wn_p, nodos, tubos)
    except Exception as exc:
        logger.warning("Auditoría: la comprobación de lavado falló; queda como error en el dictamen", exc_info=True)
        escenarios["lavado"] = {"estado": "error", "motivo": str(exc)[:300]}
    if tipo == "ampliacion":
        try:
            escenarios["empalme"] = esc_empalme(ctx, wn_e, wn, poblacion_existente, empalmes)
        except Exception as exc:
            logger.warning("Auditoría: el escenario de empalme falló; queda como error en el dictamen", exc_info=True)
            escenarios["empalme"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        escenarios["empalme"] = {"estado": "no_aplica", "motivo": "Diseño nuevo sin red existente"}

    if sin_servicio:
        escenarios["sin_servicio_por_diseno"] = sin_servicio
    if frontera:
        escenarios["frontera_proyecto"] = {
            "estado": "no_aplica",
            "nudos": frontera,
            "presiones_qmh_mca": q.get("_presiones_frontera", {}),
            "motivo": "Nudos de empalme o de conexión sin demanda: no son usuarios del proyecto; sus presiones "
            "se informan aquí y no se evalúan contra el art. 61",
        }
    for e in escenarios.values():
        for k in [k for k in e if k.startswith("_")]:
            e.pop(k)

    aplicables = {k: v for k, v in escenarios.items() if v.get("estado") != "no_aplica"}
    v = veredicto(ctx.hallazgos, reglas, ctx.no_evaluadas, aplicables)
    resumen = {
        "incumplimientos": sum(1 for h in ctx.hallazgos if h["severidad"] == "incumple"),
        "advertencias": sum(1 for h in ctx.hallazgos if h["severidad"] == "advertencia"),
        "reglas_evaluadas": sorted(ctx.evaluadas),
        "reglas_no_evaluadas": ctx.no_evaluadas,
        "reglas_pendientes": sorted(
            c for c, r in reglas.items() if r["estado_confirmacion"] != "confirmado" and r.get("activo", True)
        ),
        "supuestos": supuestos,
        "interpretaciones": interpretaciones(escenarios, tipo),
    }
    # F24c (D-M2-5): la excepción justificada solo cabe si todo lo que rechaza son usuarios existentes
    incumple = [h for h in ctx.hallazgos if h["severidad"] == "incumple"]
    resumen["excepcion_posible"] = bool(incumple) and all(
        h["escenario"] == "empalme" and h["elemento_tipo"] == "red_existente" for h in incumple
    )
    return {"modo": MODO, "escenarios": escenarios, "hallazgos": ctx.hallazgos, "resumen": resumen, "veredicto": v}
