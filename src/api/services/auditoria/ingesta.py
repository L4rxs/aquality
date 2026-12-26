# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Ingesta y saneamiento topológico de proyectos de auditoría (Semana 3).

Todo ocurre EN MEMORIA: el archivo se lee en un directorio temporal, se
diagnostica y solo después (y si no hay bloqueantes) el router lo persiste en
el directorio de auditoría, nunca en epanet/modelos/.

- Lectura y CRS (F25): el mismo servicio único de ingesta que "Añadir red"
  (`api.services.ingesta`): codificación detectada, secciones no soportadas
  apartadas, catálogo MAGNA-SIRGAS/WGS84 verificado contra pyproj y
  georreferenciación por puntos de control. Si hay más de un candidato
  plausible (los orígenes Gauss-Krüger comparten falso este/norte) el usuario
  debe elegir.
- Geometría: cada tramo conserva sus [VERTICES]; las longitudes geométricas se
  calculan geodésicamente (WGS84) sobre la polilínea reproyectada.
"""

from __future__ import annotations

import hashlib
import logging
import math
from collections import defaultdict
from typing import Any

import networkx as nx
from pyproj import Geod
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.services.ingesta import crs as crs_mod
from api.services.ingesta.lector import ErrorLectura, ModeloLeido, leer_inp

logger = logging.getLogger(__name__)

CRS_SOPORTADOS = tuple(sorted(crs_mod.catalogo()))
BBOX_COLOMBIA = crs_mod.BBOX_COLOMBIA
TOL_LONGITUD = 0.10  # 10 % entre longitud declarada y geométrica
TOL_NODOS_COINCIDENTES_M = 0.5
MAX_BYTES = 20 * 1024 * 1024
# Paso 0 de F26: con 5 m aparecieron 3 empalmes falsos en una red densa
# (cerete_demo_v10) y con 2 m exactamente los declarados. Cada candidato lleva
# su distancia para que el usuario decida; el radio se puede ampliar por petición.
RADIO_EMPALME_POR_DEFECTO_M = 2.0
_GEOD = Geod(ellps="WGS84")


class IngestaError(ValueError):
    def __init__(self, mensaje: str, http_status: int = 422, extra: dict[str, Any] | None = None):
        super().__init__(mensaje)
        self.http_status = http_status
        self.extra = extra or {}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def escanear_tuberias_texto(texto: str) -> list[dict[str, Any]]:
    """
    Revisión de [PIPES] sobre el texto crudo. EPANET rechaza el archivo completo
    (Error 200) ante un diámetro o rugosidad no positivos sin decir dónde; esto
    permite reportar el tramo y el valor exactos.
    """
    problemas: list[dict[str, Any]] = []
    en_pipes = False
    for linea in texto.splitlines():
        t = linea.split(";")[0].strip()
        if not t:
            continue
        if t.startswith("["):
            en_pipes = t.upper() == "[PIPES]"
            continue
        if not en_pipes:
            continue
        partes = t.split()
        if len(partes) < 6:
            problemas.append(
                {
                    "codigo": "TUBERIA_INCOMPLETA",
                    "severidad": "bloqueante",
                    "elemento_tipo": "tuberia",
                    "elemento_id": partes[0],
                    "mensaje": "Línea de tubería incompleta (faltan longitud, diámetro o rugosidad)",
                    "valor": None,
                }
            )
            continue
        tid = partes[0]
        for idx, codigo, nombre in (
            (3, "LONGITUD_NO_POSITIVA", "Longitud"),
            (4, "DIAMETRO_NO_POSITIVO", "Diámetro"),
            (5, "RUGOSIDAD_NO_POSITIVA", "Rugosidad"),
        ):
            try:
                v = float(partes[idx])
            except ValueError:
                v = float("nan")
            if not (v > 0):
                problemas.append(
                    {
                        "codigo": codigo,
                        "severidad": "bloqueante",
                        "elemento_tipo": "tuberia",
                        "elemento_id": tid,
                        "mensaje": f"{nombre} nula, negativa o no numérica",
                        "valor": None if math.isnan(v) else v,
                    }
                )
    return problemas


def leer_modelo(contenido: bytes) -> ModeloLeido:
    """Lectura común (F25) con los límites de la auditoría; errores como `IngestaError`."""
    try:
        return leer_inp(contenido, MAX_BYTES)
    except ErrorLectura as exc:
        if exc.http_status == 400:
            raise IngestaError(str(exc), 400) from exc
        # Paso 0 de F26: cada identificador demasiado largo sale en el informe
        # previo (diagnóstico) con su sección y línea, no solo en el mensaje.
        problemas = [
            {
                "codigo": "ID_LARGO_EPANET",
                "severidad": "bloqueante",
                "elemento_tipo": "tuberia" if x["seccion"] in ("[PIPES]", "[PUMPS]", "[VALVES]") else "nodo",
                "elemento_id": x["id"],
                "mensaje": f"Identificador de {x['caracteres']} caracteres en {x['seccion']} (línea {x['linea']}): "
                "EPANET admite hasta 31",
                "valor": x["caracteres"],
            }
            for x in exc.extra.get("identificadores_largos", [])
        ] or escanear_tuberias_texto(contenido.decode("latin-1"))
        if problemas:
            raise IngestaError(
                str(exc)
                if exc.extra.get("identificadores_largos")
                else "El modelo tiene errores que impiden simularlo; corríjalos y vuelva a cargarlo",
                422,
                {
                    "diagnostico": {
                        "problemas": problemas,
                        "bloqueantes": len(problemas),
                        "advertencias": 0,
                        "apto_para_auditoria": False,
                    }
                },
            ) from exc
        raise IngestaError(str(exc), 422, exc.extra) from exc


def puntos_de_json(texto: str | None) -> list[dict[str, Any]] | None:
    """Puntos de control enviados como JSON en un formulario (None si no vienen)."""
    if not texto:
        return None
    import json

    try:
        datos = json.loads(texto)
    except ValueError as exc:
        raise IngestaError("puntos_control debe ser una lista JSON de puntos", 422) from exc
    if not isinstance(datos, list):
        raise IngestaError("puntos_control debe ser una lista JSON de puntos", 422)
    return datos


def cargar_modelo(contenido: bytes) -> Any:
    """Modelo WNTR desde bytes (codificación detectada, servicio único de ingesta)."""
    return leer_modelo(contenido).wn


def _todas_las_coordenadas(wn: Any) -> list[tuple[float, float]]:
    pts = [tuple(wn.get_node(n).coordinates) for n in wn.node_name_list]
    for enl in wn.link_name_list:
        pts.extend(tuple(v) for v in (getattr(wn.get_link(enl), "vertices", None) or []))
    return [(float(x), float(y)) for x, y in pts]


def candidatos_crs(puntos: list[tuple[float, float]]) -> list[str]:
    """Sistemas del catálogo con los que todo el modelo cae en Colombia (uno por sitio)."""
    return [c.codigo for c in crs_mod.candidatos(puntos)]


def resolver_crs(wn: Any, crs_solicitado: str | None) -> tuple[str, bool, list[str]]:
    puntos = _todas_las_coordenadas(wn)
    cands = candidatos_crs(puntos)
    if crs_solicitado:
        try:
            sistema = crs_mod.validar_elegido(crs_solicitado, puntos)
        except crs_mod.ErrorCRS as exc:
            raise IngestaError(str(exc), 422, {"crs_candidatos": cands, **exc.extra}) from exc
        return sistema.codigo, False, cands
    if len(cands) == 1:
        return cands[0], True, cands
    if not cands:
        raise IngestaError(
            "No se reconoce el sistema de coordenadas: con ningún sistema MAGNA-SIRGAS o WGS84 el modelo cae en "
            "Colombia. Georreferéncielo con puntos de control.",
            422,
            {"crs_candidatos": [], "requiere_puntos_control": True},
        )
    raise IngestaError(
        "El sistema de coordenadas es ambiguo; elija uno de los candidatos",
        422,
        {"crs_candidatos": cands, "requiere_crs": True},
    )


def construir_geojson(wn: Any, crs: str, georreferencia: dict[str, Any] | None = None) -> dict[str, Any]:
    """Nodos y tramos en EPSG:4326 conservando los vértices de cada tramo."""
    proj = crs_mod.transformador(georreferencia or {"metodo": "epsg", "crs": crs})
    if proj is None:
        raise IngestaError("El modelo no tiene coordenadas: no se puede auditar sobre el mapa", 422)

    feats = []
    for n in wn.node_name_list:
        nodo = wn.get_node(n)
        lon, lat = proj(*nodo.coordinates)
        props = {"id": n, "elemento": "nodo", "tipo": nodo.node_type.lower()}
        if nodo.node_type == "Junction":
            props["elevacion_m"] = float(nodo.elevation)
            tsl = nodo.demand_timeseries_list
            props["demanda_base_lps"] = float(tsl[0].base_value) * 1000 if tsl and len(tsl) else 0.0
        elif nodo.node_type == "Tank":
            props["elevacion_m"] = float(nodo.elevation)
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": props})
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        a, b = wn.get_node(link.start_node_name), wn.get_node(link.end_node_name)
        crudos = (
            [tuple(a.coordinates)]
            + [tuple(v) for v in (getattr(link, "vertices", None) or [])]
            + [tuple(b.coordinates)]
        )
        coords = [list(proj(x, y)) for x, y in crudos]
        geo_len = sum(
            _GEOD.inv(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])[2] for i in range(len(coords) - 1)
        )
        props = {
            "id": enl,
            "elemento": "tuberia",
            "tipo": str(link.link_type).lower(),
            "nodo_inicio": link.start_node_name,
            "nodo_fin": link.end_node_name,
            "n_vertices": len(crudos) - 2,
            "longitud_geometrica_m": round(geo_len, 2),
        }
        if link.link_type == "Pipe":
            props.update(
                longitud_m=float(link.length), diametro_mm=float(link.diameter) * 1000, rugosidad=float(link.roughness)
            )
        feats.append(
            {"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords}, "properties": props}
        )
    return {"type": "FeatureCollection", "features": feats}


def detectar_empalmes(db: Session, red_id: int, geojson: dict[str, Any], radio_m: float) -> list[dict[str, Any]]:
    """Nodo existente más cercano (≤ radio) a cada nodo del proyecto, vía PostGIS."""
    pts = [
        (f["properties"]["id"], f["geometry"]["coordinates"])
        for f in geojson["features"]
        if f["properties"]["elemento"] == "nodo"
    ]
    if not pts:
        return []
    rows = db.execute(
        text("""
            SELECT p.id_proyecto, e.id AS nodo_existente, e.dist
            FROM unnest(CAST(:ids AS text[]), CAST(:lons AS float8[]), CAST(:lats AS float8[]))
                 AS p(id_proyecto, lon, lat)
            CROSS JOIN LATERAL (
                SELECT n.id, ST_Distance(n.geom::geography,
                                         ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography) AS dist
                FROM nodes n
                WHERE n.network_id = :m AND n.is_active AND n.geom IS NOT NULL
                  AND ST_DWithin(n.geom::geography,
                                 ST_SetSRID(ST_MakePoint(p.lon, p.lat), 4326)::geography, :r)
                ORDER BY dist LIMIT 1
            ) e
            ORDER BY e.dist
        """),
        {
            "ids": [p[0] for p in pts],
            "lons": [p[1][0] for p in pts],
            "lats": [p[1][1] for p in pts],
            "m": red_id,
            "r": radio_m,
        },
    ).fetchall()
    return [
        {"nodo_proyecto": r[0], "nodo_existente": r[1], "distancia_m": round(float(r[2]), 2), "confirmado": False}
        for r in rows
    ]


# Nudos de la red existente que se listan como demanda posiblemente reemplazada (D-F11-8)
MAX_DEMANDA_EXISTENTE = 500


def detectar_demanda_existente(
    db: Session, red_id: int, geojson: dict[str, Any], radio_m: float
) -> list[dict[str, Any]]:
    """Nudos de la red existente con demanda dentro del área del proyecto (F27b, D-F11-8).

    El área es la envolvente convexa de los nudos del proyecto con un margen igual
    al radio de empalme (incluye los nudos de empalme). Es una propuesta: el
    usuario confirma cuáles atiende ahora el proyecto; ninguno viene confirmado.
    """
    pts = [f["geometry"]["coordinates"] for f in geojson["features"] if f["properties"]["elemento"] == "nodo"]
    if not pts:
        return []
    rows = db.execute(
        text("""
            WITH area AS (
                SELECT ST_ConvexHull(ST_Collect(ST_SetSRID(ST_MakePoint(t.lon, t.lat), 4326))) AS g
                FROM unnest(CAST(:lons AS float8[]), CAST(:lats AS float8[])) AS t(lon, lat)
            )
            SELECT n.id, n.base_demand AS demanda_base
            FROM nodes n, area
            WHERE n.network_id = :m AND n.is_active AND n.type = 'junction' AND n.geom IS NOT NULL
              AND COALESCE(n.base_demand, 0) > 0
              AND ST_DWithin(n.geom::geography, area.g::geography, :r)
            ORDER BY n.base_demand DESC, n.id
            LIMIT :lim
        """),
        {
            "lons": [p[0] for p in pts],
            "lats": [p[1] for p in pts],
            "m": red_id,
            "r": radio_m,
            "lim": MAX_DEMANDA_EXISTENTE,
        },
    ).fetchall()
    return [{"nodo": r[0], "demanda_lps": round(float(r[1]), 4), "confirmado": False} for r in rows]


def demanda_proyecto_lps(wn: Any) -> float:
    """Demanda base total de las uniones del proyecto (L/s), para compararla con la existente."""
    total = 0.0
    for j in wn.junction_name_list:
        tsl = wn.get_node(j).demand_timeseries_list
        total += sum(float(ts.base_value) for ts in tsl) if tsl else 0.0
    return round(total * 1000, 4)


def diagnosticar(wn: Any, geojson: dict[str, Any], tipo: str, empalmes: list[dict[str, Any]]) -> dict[str, Any]:
    """Saneamiento topológico: bloqueantes impiden auditar; advertencias se reportan."""
    problemas: list[dict[str, Any]] = []

    def add(
        codigo: str,
        severidad: str,
        elemento_tipo: str,
        elemento_id: str | None,
        mensaje: str,
        valor: Any = None,
    ) -> None:
        problemas.append(
            {
                "codigo": codigo,
                "severidad": severidad,
                "elemento_tipo": elemento_tipo,
                "elemento_id": elemento_id,
                "mensaje": mensaje,
                "valor": valor,
            }
        )

    g = nx.Graph()
    g.add_nodes_from(wn.node_name_list)
    for enl in wn.link_name_list:
        link = wn.get_link(enl)
        g.add_edge(link.start_node_name, link.end_node_name)

    # Nodos sin ninguna conexión
    for n in wn.node_name_list:
        if g.degree(n) == 0:
            add("NODO_HUERFANO", "bloqueante", "nodo", n, "Nodo sin ninguna tubería conectada")

    # Componentes sin fuente (embalse o tanque) ni empalme a la red existente
    fuentes = set(wn.reservoir_name_list) | set(wn.tank_name_list)
    con_empalme = {e["nodo_proyecto"] for e in empalmes}
    componentes = [c for c in nx.connected_components(g) if len(c) > 1]
    for comp in sorted(componentes, key=len, reverse=True):
        if comp & fuentes:
            continue
        if tipo == "ampliacion" and comp & con_empalme:
            continue
        muestra = sorted(comp)[:5]
        add(
            "COMPONENTE_SIN_FUENTE",
            "bloqueante",
            "componente",
            ",".join(muestra),
            f"Componente aislado de {len(comp)} nodos sin embalse, tanque"
            + (" ni empalme con la red existente" if tipo == "ampliacion" else ""),
            len(comp),
        )

    feats = {
        f["properties"]["id"]: f["properties"] for f in geojson["features"] if f["properties"]["elemento"] == "tuberia"
    }
    for enl in wn.pipe_name_list:
        p = wn.get_link(enl)
        if not (p.length > 0):
            add("LONGITUD_NO_POSITIVA", "bloqueante", "tuberia", enl, "Longitud nula o negativa", float(p.length))
        if not (p.diameter > 0) or math.isnan(p.diameter):
            add(
                "DIAMETRO_NO_POSITIVO",
                "bloqueante",
                "tuberia",
                enl,
                "Diámetro nulo o negativo",
                float(p.diameter) * 1000,
            )
        if not (p.roughness > 0):
            add("RUGOSIDAD_NO_POSITIVA", "bloqueante", "tuberia", enl, "Rugosidad nula o negativa", float(p.roughness))
        geo = feats.get(enl, {}).get("longitud_geometrica_m")
        if p.length > 0 and geo and geo > 0.5 and abs(p.length - geo) / geo > TOL_LONGITUD:
            add(
                "LONGITUD_INCONSISTENTE",
                "advertencia",
                "tuberia",
                enl,
                f"Longitud declarada {p.length:.1f} m vs geométrica {geo:.1f} m (> {int(TOL_LONGITUD * 100)} %)",
                float(p.length),
            )

    cota_cero = [j for j in wn.junction_name_list if float(wn.get_node(j).elevation) == 0.0]
    if cota_cero and len(cota_cero) == len(wn.junction_name_list):
        # F27b: sin ninguna elevación no es "un dato que falta en un nudo"; se dice una vez, primero
        add(
            "COTA_CERO_EN_TODOS",
            "advertencia",
            "red",
            None,
            f"Los {len(cota_cero)} nudos tienen cota 0 m: el modelo no trae elevaciones y las presiones "
            "calculadas no corresponden al terreno",
        )
    for j in cota_cero:
        add("COTA_CERO", "advertencia", "nodo", j, "Cota igual a 0 m: verificar si falta el dato")

    # Nodos casi coincidentes y no conectados entre sí (posible empalme olvidado)
    coords = {
        f["properties"]["id"]: f["geometry"]["coordinates"]
        for f in geojson["features"]
        if f["properties"]["elemento"] == "nodo"
    }
    celdas = defaultdict(list)
    for n, (lon, lat) in coords.items():
        celdas[(round(lon, 5), round(lat, 5))].append(n)
    vistos = set()
    for grupo in celdas.values():
        for i in range(len(grupo)):
            for k in range(i + 1, len(grupo)):
                a, b = grupo[i], grupo[k]
                d = _GEOD.inv(*coords[a], *coords[b])[2]
                if d < TOL_NODOS_COINCIDENTES_M and not g.has_edge(a, b) and (a, b) not in vistos:
                    vistos.add((a, b))
                    add(
                        "NODOS_COINCIDENTES",
                        "advertencia",
                        "nodo",
                        f"{a},{b}",
                        f"Nodos a {d:.2f} m sin tubería entre ellos (¿empalme olvidado?)",
                        round(d, 3),
                    )

    if tipo == "ampliacion":
        # F27b (D-F11-6): lo que no se pueda acoplar se dice aquí, antes de crear el proyecto
        from api.services.auditoria.motor import elementos_no_acoplables

        for f in elementos_no_acoplables(wn):
            add(
                "ELEMENTO_NO_ACOPLABLE",
                "bloqueante",
                "tuberia",
                f["elemento_id"],
                f"{f['tipo']} que no se puede acoplar con la red existente: {f['motivo']}",
            )

    if tipo == "ampliacion" and not empalmes:
        add(
            "SIN_EMPALMES",
            "bloqueante",
            "proyecto",
            "-",
            "Ampliación sin ningún nodo cercano a la red existente: no se puede acoplar",
        )

    bloq = sum(1 for p in problemas if p["severidad"] == "bloqueante")
    return {
        "resumen": {
            "nodos": len(wn.node_name_list),
            "nudos": len(wn.junction_name_list),
            "embalses": len(wn.reservoir_name_list),
            "tanques": len(wn.tank_name_list),
            "tuberias": len(wn.pipe_name_list),
            "valvulas": len(wn.valve_name_list),
            "bombas": len(wn.pump_name_list),
            "componentes": len(componentes),
            "tramos_con_vertices": sum(1 for f in feats.values() if f.get("n_vertices", 0) > 0),
            "unidades": str(wn.options.hydraulic.inpfile_units),
            "formula_perdidas": str(wn.options.hydraulic.headloss),
        },
        "problemas": problemas,
        "bloqueantes": bloq,
        "advertencias": len(problemas) - bloq,
        "apto_para_auditoria": bloq == 0,
    }


def analizar(
    db: Session,
    contenido: bytes,
    tipo: str,
    crs: str | None,
    red_objetivo_id: int | None,
    radio_empalme_m: float,
    puntos_control: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Pipeline completo en memoria. No escribe nada."""
    if tipo not in ("diseno_nuevo", "ampliacion"):
        raise IngestaError("tipo debe ser 'diseno_nuevo' o 'ampliacion'", 422)
    if tipo == "ampliacion" and not red_objetivo_id:
        raise IngestaError("Una ampliación requiere la red existente (red_objetivo_id)", 422)
    if (
        red_objetivo_id
        and not db.execute(text("SELECT 1 FROM networks WHERE id = :m"), {"m": red_objetivo_id}).fetchone()
    ):
        raise IngestaError("La red existente indicada no existe", 404)

    leido = leer_modelo(contenido)
    wn = leido.wn
    georreferencia = None
    if puntos_control:
        from api.services.ingesta.informe import resolver_georreferencia

        try:
            georreferencia = resolver_georreferencia(leido, puntos_control=puntos_control)
        except crs_mod.ErrorCRS as exc:
            raise IngestaError(str(exc), 422, exc.extra) from exc
        candidatos: list[str] = []
        crs_origen, detectado = "LOCAL", False
    else:
        crs_origen, detectado, candidatos = resolver_crs(wn, crs)
    geojson = construir_geojson(wn, crs_origen, georreferencia)
    empalmes = detectar_empalmes(db, red_objetivo_id, geojson, radio_empalme_m) if red_objetivo_id else []
    demanda_existente = (
        detectar_demanda_existente(db, red_objetivo_id, geojson, radio_empalme_m)
        if tipo == "ampliacion" and red_objetivo_id
        else []
    )
    diag = diagnosticar(wn, geojson, tipo, empalmes)
    diag["resumen"]["demanda_proyecto_lps"] = demanda_proyecto_lps(wn)
    diag["resumen"]["demanda_existente_en_area_lps"] = round(sum(d["demanda_lps"] for d in demanda_existente), 4)
    if tipo == "ampliacion":
        # F24c (D-M2-5): el límite del art. 61 sobre los usuarios existentes sale de la población de
        # diseño del sistema existente; sin ella queda como parámetro por confirmar (no se supone).
        pob = db.execute(
            text("SELECT population AS poblacion FROM networks WHERE id = :m"), {"m": red_objetivo_id}
        ).scalar()
        if pob is None:
            diag["problemas"].append(
                {
                    "codigo": "POBLACION_SISTEMA_POR_CONFIRMAR",
                    "severidad": "advertencia",
                    "elemento_tipo": "red",
                    "elemento_id": str(red_objetivo_id),
                    "mensaje": "Parámetro por confirmar: la red existente no declara su población de diseño; sin ella no "
                    "se elige el límite del art. 61 (15 o 10 mca) para los usuarios existentes y el impacto queda sin "
                    "evaluar. Regístrela en la red antes de auditar.",
                    "valor": None,
                }
            )
            diag["advertencias"] = diag.get("advertencias", 0) + 1
    return {
        "sha256": sha256_bytes(contenido),
        "crs": {
            "origen": crs_origen,
            "detectado": detectado,
            "candidatos": candidatos,
            "georreferencia": georreferencia,
            "codificacion": leido.decodificado.codificacion,
        },
        "diagnostico": diag,
        "empalmes": empalmes,
        "demanda_existente": demanda_existente,
        "geojson": geojson,
        "unidades": diag["resumen"]["unidades"],
        "formula_perdidas": diag["resumen"]["formula_perdidas"],
    }
