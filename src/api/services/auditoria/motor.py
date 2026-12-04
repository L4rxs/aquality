# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Motor de auditoría normativa (Semana 3).

Escenarios (WNTR / EpanetSimulator, modo de demanda DD):
  1. estatico  — demanda 0 y tanques en nivel máximo → P_MAX_EST
  2. qmh       — hora de máximo consumo del proyecto (24 h) → P_MIN_DIN, V_MIN,
                 V_MAX; D_MIN se evalúa sobre el diseño
  3. eps72     — periodo extendido de 72 h → CONTINUIDAD_TANQUES, servicio
                 (presión ≤ 0) y EDAD_AGUA_MAX
  4. incendio  — INCENDIO_CAUDAL en el nudo más desfavorable de QMH →
                 INCENDIO_P_RESIDUAL
  5. empalme   — (ampliaciones) red existente sola vs. red existente + proyecto
                 → EMPALME_DELTA_MAX, usuarios existentes bajo P_MIN y, con dos
                 o más empalmes, la advertencia MALLA_DE_PASO (paso 0 de F26)

Además, sobre el diseño (sin simular): D_MIN y HIDRANTE_DIST_MAX (paso 0 de F26).

Reglas: una regla sin valor NO se evalúa (queda en reglas_no_evaluadas); una
violación de una regla 'confirmado' es 'incumple'; de una regla
'pendiente_revision_ingeniero' es 'advertencia'. Las ampliaciones se acoplan a
una COPIA en memoria de red_activa.inp, que solo se lee.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import tempfile
from typing import Any

from api.services.normativo import elegir_presion_minima

logger = logging.getLogger(__name__)

MODO = "DD (demanda fija, EPANET 2.2 vía WNTR)"
SEG = 3600
# Etiqueta de [TAGS] que marca un nudo como hidrante (sin distinguir mayúsculas)
ETIQUETAS_HIDRANTE = ("HIDRANTE", "HYDRANT")
# Caudal mínimo para considerar que un empalme entrega agua a la red pública
# (malla de paso): por debajo es ruido numérico del solucionador.
TOL_MALLA_PASO_LPS = 0.05
MALLA_DE_PASO = "MALLA_DE_PASO"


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


def _sev(regla: dict) -> str:
    return "incumple" if regla["estado_confirmacion"] == "confirmado" else "advertencia"


def regla_presion_minima(reglas: dict[str, dict], poblacion: int | None) -> dict | None:
    """Regla del Art. 61 que aplica según la población de diseño (ServicioNormativo, F5)."""
    return elegir_presion_minima(reglas, poblacion)


class Ctx:
    """Estado compartido entre escenarios de una ejecución."""

    def __init__(self, reglas: dict[str, dict], coords: dict[str, tuple[float, float]]):
        self.reglas = reglas
        self.coords = coords
        self.hallazgos: list[dict] = []
        self.no_evaluadas: dict[str, str] = {}
        self.evaluadas: set = set()

    def hallazgo(self, escenario, regla, severidad, tipo, eid, valor, limite, unidad, hora, msg):
        lon, lat = self.coords.get(eid, (None, None))
        self.hallazgos.append(
            {
                "escenario": escenario,
                "regla_codigo": regla["codigo"] if regla else None,
                "articulo": regla.get("articulo") if regla else None,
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


def modelo_acoplado(wn_existente, wn_proyecto, empalmes: list[dict]):
    """
    Copia de la red existente + elementos del proyecto con IDs cortos
    (EPANET admite 31 caracteres) y tuberías de empalme. Devuelve
    (wn, mapa_proyecto{id_original: id_modelo}, supuestos).
    """
    wn = copy.deepcopy(wn_existente)
    mapa: dict[str, str] = {}
    supuestos: list[str] = []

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
        if link.link_type != "Pipe":
            raise ValueError(f"El acople con la red existente aún no admite {link.link_type} ({enl}); solo tuberías")
        lid = f"PL{k}"
        mapa[enl] = lid
        wn.add_pipe(
            lid,
            mapa[link.start_node_name],
            mapa[link.end_node_name],
            length=link.length,
            diameter=link.diameter,
            roughness=link.roughness,
            minor_loss=link.minor_loss,
            initial_status=link.initial_status,
        )

    for k, e in enumerate([e for e in empalmes if e.get("confirmado")]):
        np_, ne = e["nodo_proyecto"], e["nodo_existente"]
        if ne not in wn.node_name_list:
            raise ValueError(f"El nodo existente {ne} del empalme no está en el modelo activo")
        incid = [
            wn_proyecto.get_link(x)
            for x in wn_proyecto.get_links_for_node(np_)
            if wn_proyecto.get_link(x).link_type == "Pipe"
        ]
        ref = max(incid, key=lambda p: p.diameter) if incid else None
        diam = ref.diameter if ref else 0.1
        rug = ref.roughness if ref else 120
        wn.add_pipe(f"PE{k}", ne, mapa[np_], length=max(float(e["distancia_m"]), 1.0), diameter=diam, roughness=rug)
        supuestos.append(
            f"Empalme {np_}↔{ne}: tubería de {max(float(e['distancia_m']), 1.0):.1f} m, "
            f"diámetro {diam * 1000:.0f} mm y C={rug:.0f} tomados del tramo del proyecto más grande en ese nodo."
        )
    return wn, mapa, supuestos


# ─────────────────────────────── escenarios ───────────────────────────────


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
    res = {
        "estado": "ejecutado",
        "presion_max_mca": round(max(vals.values()), 3) if vals else None,
        "descripcion": "Demanda nula y tanques en nivel máximo.",
    }
    if not regla or regla.get("valor_max") is None:
        ctx.no_evaluada("P_MAX_EST", "Regla sin valor máximo definido")
        return res
    ctx.evaluadas.add("P_MAX_EST")
    lim = float(regla["valor_max"])
    for nid, p in vals.items():
        if p > lim:
            ctx.hallazgo(
                "estatico",
                regla,
                _sev(regla),
                "nodo",
                nid,
                p,
                lim,
                "mca",
                0,
                f"Presión estática {p:.2f} mca supera el máximo de {lim:.0f} mca",
            )
    return res


def esc_qmh(ctx: Ctx, wn, nodos: dict[str, str], tubos: dict[str, str], poblacion, diametros_mm) -> dict:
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
        lim = float(pmin["valor_min"])
        for nid, p in vals_p.items():
            if p < lim:
                ctx.hallazgo(
                    "qmh",
                    pmin,
                    _sev(pmin),
                    "nodo",
                    nid,
                    p,
                    lim,
                    "mca",
                    hora,
                    f"Presión dinámica {p:.2f} mca en QMH (hora {hora:.0f}) bajo el mínimo de {lim:.0f} mca",
                )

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

    regla = _regla(ctx.reglas, "D_MIN")
    if not regla or regla.get("valor_min") is None:
        ctx.no_evaluada("D_MIN", "Regla sin valor definido (pendiente del ingeniero civil)")
    else:
        ctx.evaluadas.add("D_MIN")
        lim = float(regla["valor_min"])
        for lid, d in diametros_mm.items():
            if d < lim:
                ctx.hallazgo(
                    "diseno",
                    regla,
                    _sev(regla),
                    "tuberia",
                    lid,
                    d,
                    lim,
                    "mm",
                    None,
                    f"Diámetro {d:.0f} mm menor que el mínimo de {lim:.0f} mm",
                )
    return res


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
    g = nx.Graph()
    g.add_nodes_from(wn_proyecto.node_name_list)
    for enl in wn_proyecto.link_name_list:
        link = wn_proyecto.get_link(enl)
        largo = float(link.length) if link.link_type == "Pipe" else 0.0
        a, b = link.start_node_name, link.end_node_name
        if not g.has_edge(a, b) or g[a][b]["largo"] > largo:
            g.add_edge(a, b, largo=largo)
    dist: dict[str, float] = {j: float("inf") for j in wn_proyecto.junction_name_list}
    if hidrantes:
        alcanzados = nx.multi_source_dijkstra_path_length(g, hidrantes, weight="largo")
        for j in dist:
            if j in alcanzados:
                dist[j] = float(alcanzados[j])
    return hidrantes, dist


def regla_hidrantes(ctx: Ctx, wn_proyecto: Any) -> dict[str, Any]:
    """HIDRANTE_DIST_MAX (paso 0 de F26): cobertura de hidrantes del diseño.

    Con hidrantes separados a lo sumo ``D`` metros por la red, ningún nudo queda
    a más de ``D/2`` del hidrante más cercano. Cada zona conexa de nudos que no
    cumple produce un hallazgo "falta un hidrante" en su nudo más alejado; un
    proyecto sin hidrantes (y con más de ``D/2`` de tubería) produce uno solo.
    """
    regla = _regla(ctx.reglas, "HIDRANTE_DIST_MAX")
    if not regla or regla.get("valor_max") is None:
        ctx.no_evaluada("HIDRANTE_DIST_MAX", "Regla sin valor definido (pendiente del ingeniero civil)")
        return {"evaluada": False}
    ctx.evaluadas.add("HIDRANTE_DIST_MAX")
    d_max = float(regla["valor_max"])
    radio = d_max / 2
    hidrantes, dist = distancias_a_hidrantes(wn_proyecto)
    longitud = sum(float(wn_proyecto.get_link(p).length) for p in wn_proyecto.pipe_name_list)
    res: dict[str, Any] = {"evaluada": True, "hidrantes": len(hidrantes), "faltantes": 0}
    if not hidrantes:
        if longitud > radio:
            res["faltantes"] = 1
            ctx.hallazgo(
                "diseno",
                regla,
                _sev(regla),
                "proyecto",
                "-",
                longitud,
                d_max,
                "m",
                None,
                f"El proyecto no declara hidrantes ([TAGS] NODE <id> HIDRANTE) en {longitud:.0f} m de tubería; "
                f"la distancia máxima entre hidrantes es {d_max:.0f} m",
            )
        return res

    import networkx as nx

    lejanos = {j for j, d in dist.items() if d > radio}
    g = nx.Graph()
    g.add_nodes_from(lejanos)
    for enl in wn_proyecto.link_name_list:
        link = wn_proyecto.get_link(enl)
        if link.start_node_name in lejanos and link.end_node_name in lejanos:
            g.add_edge(link.start_node_name, link.end_node_name)
    for zona in sorted(nx.connected_components(g), key=lambda z: sorted(z)[0]):
        peor = max(sorted(zona), key=lambda j: dist[j])
        d = dist[peor]
        res["faltantes"] += 1
        texto = (
            "sin camino a ningún hidrante" if d == float("inf") else f"a {d:.0f} m por la red del hidrante más cercano"
        )
        ctx.hallazgo(
            "diseno",
            regla,
            _sev(regla),
            "nodo",
            peor,
            None if d == float("inf") else d,
            radio,
            "m",
            None,
            f"Falta un hidrante: el nudo queda {texto} (máx. {radio:.0f} m, hidrantes a ≤ {d_max:.0f} m entre sí)"
            + (f"; la zona sin cubrir tiene {len(zona)} nudos" if len(zona) > 1 else ""),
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


def esc_incendio(ctx: Ctx, wn, nodos: dict[str, str], t_qmh: int, presiones_qmh: dict[str, float]) -> dict:
    rc, rp = _regla(ctx.reglas, "INCENDIO_CAUDAL"), _regla(ctx.reglas, "INCENDIO_P_RESIDUAL")
    if not rc or rc.get("valor_min") is None or not rp or rp.get("valor_min") is None:
        ctx.no_evaluada("INCENDIO_P_RESIDUAL", "Falta el caudal de incendio o la presión residual (pendientes)")
        return {"estado": "omitido", "motivo": "Parámetros de incendio sin definir"}
    critico = min(presiones_qmh, key=lambda n: presiones_qmh[n])
    q_lps = float(rc["valor_min"])
    w = copy.deepcopy(wn)
    w.get_node(nodos[critico]).add_demand(q_lps / 1000.0, None, "incendio")
    r = _correr(w, t_qmh / SEG)
    pres = r.node["pressure"].iloc[-1]
    vals = {o: float(pres[m]) for o, m in nodos.items()}
    ctx.evaluadas.add("INCENDIO_P_RESIDUAL")
    lim = float(rp["valor_min"])
    # Rechaza solo si el caudal Y la presión residual están confirmados
    sev = "incumple" if _sev(rc) == _sev(rp) == "incumple" else "advertencia"
    for nid, p in vals.items():
        if p < lim:
            ctx.hallazgo(
                "incendio",
                rp,
                sev,
                "nodo",
                nid,
                p,
                lim,
                "mca",
                t_qmh / SEG,
                f"Con {q_lps:.1f} L/s de incendio en {critico}, presión residual {p:.2f} mca < {lim:.0f} mca",
            )
    return {
        "estado": "ejecutado",
        "nodo_critico": critico,
        "caudal_incendio_lps": q_lps,
        "presion_residual_min_mca": round(min(vals.values()), 3),
        "hora": t_qmh / SEG,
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
        {"codigo": MALLA_DE_PASO, "articulo": None},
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
    exist = list(wn_existente.junction_name_list)
    solo = _correr(copy.deepcopy(wn_existente), 24)
    dem = solo.node["demand"][exist].sum(axis=1)
    t = int(dem.idxmax())
    p_solo = solo.node["pressure"].loc[t][exist]
    acop = _correr(copy.deepcopy(wn_acoplado), 24)
    p_acop = acop.node["pressure"].loc[t][exist]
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

    regla_d = _regla(ctx.reglas, "EMPALME_DELTA_MAX")
    if not regla_d or regla_d.get("valor_max") is None:
        ctx.no_evaluada("EMPALME_DELTA_MAX", "Umbral de caída de presión sin definir (pendiente)")
    else:
        ctx.evaluadas.add("EMPALME_DELTA_MAX")
        lim = float(regla_d["valor_max"])
        for n, d in delta.items():
            if -d > lim:
                ctx.hallazgo(
                    "empalme",
                    regla_d,
                    _sev(regla_d),
                    "red_existente",
                    n,
                    float(-d),
                    lim,
                    "mca",
                    t / SEG,
                    f"El proyecto reduce {-d:.2f} mca la presión de este usuario existente (máx. {lim:.1f})",
                )

    pmin = regla_presion_minima(ctx.reglas, poblacion_existente)
    if pmin is None or pmin.get("valor_min") is None:
        ctx.no_evaluada("EMPALME_P_MIN", "Sin población registrada de la red existente para elegir el Art. 61")
    else:
        lim = float(pmin["valor_min"])
        afectados = [n for n in exist if p_solo[n] >= lim > p_acop[n]]
        for n in afectados:
            ctx.hallazgo(
                "empalme",
                pmin,
                _sev(pmin),
                "red_existente",
                n,
                float(p_acop[n]),
                lim,
                "mca",
                t / SEG,
                f"Usuario existente pasa de {p_solo[n]:.2f} a {p_acop[n]:.2f} mca por el proyecto (mín. {lim:.0f})",
            )
        res["usuarios_bajo_minimo_por_proyecto"] = len(afectados)
    return res


# ─────────────────────────────── orquestación ─────────────────────────────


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
) -> dict:
    import wntr

    wn_p = wntr.network.WaterNetworkModel(ruta_proyecto)
    ctx = Ctx(reglas, coords)
    supuestos: list[str] = []

    for p in diagnostico.get("problemas", []):
        if p["severidad"] == "advertencia":
            ctx.hallazgos.append(
                {
                    "escenario": "topologia",
                    "regla_codigo": p["codigo"],
                    "articulo": None,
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
        wn, mapa, supuestos = modelo_acoplado(wn_e, wn_p, empalmes)
    else:
        wn_e, wn = None, wn_p
        mapa = {n: n for n in wn_p.node_name_list + wn_p.link_name_list}

    nodos = {j: mapa[j] for j in wn_p.junction_name_list}
    tubos = {enl: mapa[enl] for enl in wn_p.pipe_name_list}
    tanques = {t: mapa[t] for t in wn_p.tank_name_list}
    diametros = {enl: float(wn_p.get_link(enl).diameter) * 1000 for enl in wn_p.pipe_name_list}

    escenarios: dict[str, dict] = {}
    for nombre, fn in (
        ("estatico", lambda: esc_estatico(ctx, wn, nodos)),
        ("qmh", lambda: esc_qmh(ctx, wn, nodos, tubos, poblacion, diametros)),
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

    q = escenarios.get("qmh", {})
    try:
        escenarios["eps72"] = esc_eps72(ctx, wn, nodos, tanques)
    except Exception as exc:
        logger.warning("Auditoría: el escenario EPS 72 h falló; queda como error en el dictamen", exc_info=True)
        escenarios["eps72"] = {"estado": "error", "motivo": str(exc)[:300]}
    if q.get("estado") == "ejecutado":
        try:
            escenarios["incendio"] = esc_incendio(ctx, wn, nodos, q["_t_qmh"], q["_presiones"])
        except Exception as exc:
            logger.warning("Auditoría: el escenario de incendio falló; queda como error en el dictamen", exc_info=True)
            escenarios["incendio"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        escenarios["incendio"] = {"estado": "omitido", "motivo": "QMH no se ejecutó"}
    if tipo == "ampliacion":
        try:
            escenarios["empalme"] = esc_empalme(ctx, wn_e, wn, poblacion_existente, empalmes)
        except Exception as exc:
            logger.warning("Auditoría: el escenario de empalme falló; queda como error en el dictamen", exc_info=True)
            escenarios["empalme"] = {"estado": "error", "motivo": str(exc)[:300]}
    else:
        escenarios["empalme"] = {"estado": "no_aplica", "motivo": "Diseño nuevo sin red existente"}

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
    }
    return {"modo": MODO, "escenarios": escenarios, "hallazgos": ctx.hallazgos, "resumen": resumen, "veredicto": v}
