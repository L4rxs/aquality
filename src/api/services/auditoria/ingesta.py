# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Ingesta y saneamiento topológico de proyectos de auditoría (Semana 3).

Todo ocurre EN MEMORIA: el archivo se lee en un directorio temporal, se
diagnostica y solo después (y si no hay bloqueantes) el router lo persiste en
el directorio de auditoría, nunca en epanet/modelos/.

- CRS: se detecta por plausibilidad geográfica (las coordenadas reproyectadas
  deben caer en Colombia). EPSG:4326, 9377 (MAGNA-SIRGAS Origen Nacional),
  3116 (Bogotá) y 3115 (Oeste). Si hay más de un candidato plausible (3116 y
  3115 comparten falso este/norte) el usuario debe elegir.
- Geometría: cada tramo conserva sus [VERTICES]; las longitudes geométricas se
  calculan geodésicamente (WGS84) sobre la polilínea reproyectada.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import tempfile
from collections import defaultdict
from typing import Any

import networkx as nx
from pyproj import Geod, Transformer
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

CRS_SOPORTADOS = ("EPSG:4326", "EPSG:9377", "EPSG:3116", "EPSG:3115")
# Colombia continental e insular (incluye San Andrés y Malpelo con margen)
BBOX_COLOMBIA = (-82.5, -4.5, -66.0, 13.6)
TOL_LONGITUD = 0.10  # 10 % entre longitud declarada y geométrica
TOL_NODOS_COINCIDENTES_M = 0.5
MAX_BYTES = 20 * 1024 * 1024
_GEOD = Geod(ellps="WGS84")


class IngestaError(ValueError):
    def __init__(self, mensaje: str, http_status: int = 422, extra: dict | None = None):
        super().__init__(mensaje)
        self.http_status = http_status
        self.extra = extra or {}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def escanear_tuberias_texto(texto: str) -> list[dict]:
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


def cargar_modelo(contenido: bytes):
    """WNTR desde bytes vía archivo temporal (WNTR solo lee rutas)."""
    import wntr

    if not contenido:
        raise IngestaError("El archivo está vacío", 400)
    if len(contenido) > MAX_BYTES:
        raise IngestaError("El archivo supera 20 MB", 400)
    texto = contenido.decode("utf-8", errors="ignore").upper()
    if "[JUNCTIONS]" not in texto or "[PIPES]" not in texto:
        raise IngestaError("No es un modelo EPANET: faltan las secciones [JUNCTIONS] y [PIPES]", 400)
    with tempfile.TemporaryDirectory(prefix="aq_audit_in_") as d:
        ruta = os.path.join(d, "proyecto.inp")
        with open(ruta, "wb") as f:
            f.write(contenido)
        try:
            return wntr.network.WaterNetworkModel(ruta)
        except Exception as exc:
            problemas = escanear_tuberias_texto(contenido.decode("utf-8", errors="ignore"))
            if problemas:
                raise IngestaError(
                    "El modelo tiene errores que impiden simularlo; corríjalos y vuelva a cargarlo",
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
            raise IngestaError(f"El .inp no pudo leerse con EPANET/WNTR: {exc}", 422) from exc


def _todas_las_coordenadas(wn) -> list[tuple[float, float]]:
    pts = [tuple(wn.get_node(n).coordinates) for n in wn.node_name_list]
    for enl in wn.link_name_list:
        pts.extend(tuple(v) for v in (getattr(wn.get_link(enl), "vertices", None) or []))
    return [(float(x), float(y)) for x, y in pts]


def _en_colombia(lon: float, lat: float) -> bool:
    return BBOX_COLOMBIA[0] <= lon <= BBOX_COLOMBIA[2] and BBOX_COLOMBIA[1] <= lat <= BBOX_COLOMBIA[3]


def candidatos_crs(puntos: list[tuple[float, float]]) -> list[str]:
    """CRS soportados en los que TODAS las coordenadas caen en Colombia."""
    if not puntos:
        return []
    xs, ys = [p[0] for p in puntos], [p[1] for p in puntos]
    esquinas = [(min(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys)), (max(xs), min(ys))]
    out = []
    for crs in CRS_SOPORTADOS:
        if crs == "EPSG:4326":
            ok = all(_en_colombia(x, y) for x, y in esquinas)
        else:
            t = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
            try:
                ok = all(_en_colombia(*t.transform(x, y)) for x, y in esquinas)
            except Exception:
                logger.warning("No se pudo transformar las esquinas del modelo con el CRS candidato", exc_info=True)
                ok = False
        if ok:
            out.append(crs)
    return out


def resolver_crs(wn, crs_solicitado: str | None) -> tuple[str, bool, list[str]]:
    puntos = _todas_las_coordenadas(wn)
    cands = candidatos_crs(puntos)
    if crs_solicitado:
        crs_solicitado = crs_solicitado.upper().strip()
        if crs_solicitado not in CRS_SOPORTADOS:
            raise IngestaError(f"CRS no soportado: {crs_solicitado}. Use uno de {list(CRS_SOPORTADOS)}", 422)
        if crs_solicitado not in cands:
            raise IngestaError(
                f"Con {crs_solicitado} las coordenadas del modelo caen fuera de Colombia",
                422,
                {"crs_candidatos": cands},
            )
        return crs_solicitado, False, cands
    if len(cands) == 1:
        return cands[0], True, cands
    if not cands:
        raise IngestaError(
            "No se reconoce el sistema de coordenadas: con ningún CRS soportado el modelo cae en Colombia "
            f"({list(CRS_SOPORTADOS)})",
            422,
            {"crs_candidatos": []},
        )
    raise IngestaError(
        "El sistema de coordenadas es ambiguo; elija uno de los candidatos",
        422,
        {"crs_candidatos": cands, "requiere_crs": True},
    )


def construir_geojson(wn, crs: str) -> dict:
    """Nodos y tramos en EPSG:4326 conservando los vértices de cada tramo."""
    t = None if crs == "EPSG:4326" else Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    proj = (lambda x, y: (float(x), float(y))) if t is None else (lambda x, y: tuple(map(float, t.transform(x, y))))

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


def detectar_empalmes(db: Session, municipio_id: int, geojson: dict, radio_m: float) -> list[dict]:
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
                FROM nodos n
                WHERE n.municipio_id = :m AND n.activo AND n.geom IS NOT NULL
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
            "m": municipio_id,
            "r": radio_m,
        },
    ).fetchall()
    return [
        {"nodo_proyecto": r[0], "nodo_existente": r[1], "distancia_m": round(float(r[2]), 2), "confirmado": False}
        for r in rows
    ]


def diagnosticar(wn, geojson: dict, tipo: str, empalmes: list[dict]) -> dict:
    """Saneamiento topológico: bloqueantes impiden auditar; advertencias se reportan."""
    problemas: list[dict] = []

    def add(codigo, severidad, elemento_tipo, elemento_id, mensaje, valor=None):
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

    for j in wn.junction_name_list:
        if float(wn.get_node(j).elevation) == 0.0:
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
    target_municipio_id: int | None,
    radio_empalme_m: float,
) -> dict:
    """Pipeline completo en memoria. No escribe nada."""
    if tipo not in ("diseno_nuevo", "ampliacion"):
        raise IngestaError("tipo debe ser 'diseno_nuevo' o 'ampliacion'", 422)
    if tipo == "ampliacion" and not target_municipio_id:
        raise IngestaError("Una ampliación requiere la red existente (target_municipio_id)", 422)
    if (
        target_municipio_id
        and not db.execute(text("SELECT 1 FROM municipios WHERE id = :m"), {"m": target_municipio_id}).fetchone()
    ):
        raise IngestaError("La red existente indicada no existe", 404)

    wn = cargar_modelo(contenido)
    crs_origen, detectado, candidatos = resolver_crs(wn, crs)
    geojson = construir_geojson(wn, crs_origen)
    empalmes = detectar_empalmes(db, target_municipio_id, geojson, radio_empalme_m) if target_municipio_id else []
    diag = diagnosticar(wn, geojson, tipo, empalmes)
    return {
        "sha256": sha256_bytes(contenido),
        "crs": {"origen": crs_origen, "detectado": detectado, "candidatos": candidatos},
        "diagnostico": diag,
        "empalmes": empalmes,
        "geojson": geojson,
        "unidades": diag["resumen"]["unidades"],
        "formula_perdidas": diag["resumen"]["formula_perdidas"],
    }
