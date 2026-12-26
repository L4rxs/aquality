# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Sistemas de coordenadas de los modelos: catálogo, detección y georreferenciación.

**Catálogo** (`CODIGOS_EPSG`): todos los sistemas MAGNA-SIRGAS vigentes en la
base EPSG que usa pyproj y WGS84:

- MAGNA-SIRGAS 2018 / Origen Nacional (EPSG:9377, el oficial desde la
  Res. IGAC 471 de 2020);
- los cinco orígenes Gauss-Krüger MAGNA-SIRGAS (EPSG:3114–3118) y sus
  equivalentes MAGNA-SIRGAS 2018 (EPSG:11114–11118);
- las 32 cuadrículas urbanas (orígenes cartesianos) MAGNA-SIRGAS de capitales
  (EPSG:6244–6275);
- geográficas: WGS84 (EPSG:4326), MAGNA-SIRGAS (4686) y MAGNA-SIRGAS 2018
  (20046);
- UTM WGS84 de las zonas que cubren Colombia (EPSG:32617–32619, 32718, 32719).

Cada código se comprueba contra la base de pyproj (`catalogo()`): existe, no
está obsoleto, su nombre es el esperado y su área de uso toca Colombia. Un test
lo vigila.

**Detección**: un sistema es candidato si, con él, todo el modelo cae en
Colombia y dentro del área de uso del propio sistema. Los sistemas que dejan la
red en el mismo sitio (a menos de `TOL_EQUIVALENTES_M`; por ejemplo 3116 y
11116, o 4326 y 4686) se agrupan como equivalentes: solo hay ambigüedad real si
quedan dos sitios distintos, y entonces elige el usuario.

**Coordenadas locales**: sin ningún candidato, el modelo se georreferencia con
dos o más puntos de control (coordenada del modelo ↔ longitud/latitud) por una
transformación de semejanza (escala, giro y traslación) ajustada por mínimos
cuadrados en EPSG:9377; con tres o más puntos se informa el residuo de cada uno.

**Sin coordenadas**: la red se importa y se simula, pero no tendrá mapa.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from pyproj import CRS, Geod, Transformer

# Colombia continental e insular (incluye San Andrés y Malpelo con margen).
BBOX_COLOMBIA = (-82.5, -4.5, -66.0, 13.6)
TOL_EQUIVALENTES_M = 10.0
MARGEN_AREA_GRADOS = 0.15  # una red puede salirse un poco del área urbana del origen
SRID_TRABAJO = 9377  # metros, para ajustar los puntos de control
_GEOD = Geod(ellps="WGS84")

# Código → fragmento que debe aparecer en el nombre EPSG (se verifica con pyproj).
CODIGOS_EPSG: dict[int, str] = {
    9377: "MAGNA-SIRGAS 2018 / Origen-Nacional",
    3114: "MAGNA-SIRGAS / Colombia Far West zone",
    3115: "MAGNA-SIRGAS / Colombia West zone",
    3116: "MAGNA-SIRGAS / Colombia Bogota zone",
    3117: "MAGNA-SIRGAS / Colombia East Central zone",
    3118: "MAGNA-SIRGAS / Colombia East zone",
    11114: "MAGNA-SIRGAS 2018 / Colombia Far West zone",
    11115: "MAGNA-SIRGAS 2018 / Colombia West zone",
    11116: "MAGNA-SIRGAS 2018 / Colombia Bogota zone",
    11117: "MAGNA-SIRGAS 2018 / Colombia East Central zone",
    11118: "MAGNA-SIRGAS 2018 / Colombia East zone",
    6244: "Arauca urban grid",
    6245: "Armenia urban grid",
    6246: "Barranquilla urban grid",
    6247: "Bogota urban grid",
    6248: "Bucaramanga urban grid",
    6249: "Cali urban grid",
    6250: "Cartagena urban grid",
    6251: "Cucuta urban grid",
    6252: "Florencia urban grid",
    6253: "Ibague urban grid",
    6254: "Inirida urban grid",
    6255: "Leticia urban grid",
    6256: "Manizales urban grid",
    6257: "Medellin urban grid",
    6258: "Mitu urban grid",
    6259: "Mocoa urban grid",
    6260: "Monteria urban grid",
    6261: "Neiva urban grid",
    6262: "Pasto urban grid",
    6263: "Pereira urban grid",
    6264: "Popayan urban grid",
    6265: "Puerto Carreno urban grid",
    6266: "Quibdo urban grid",
    6267: "Riohacha urban grid",
    6268: "San Andres urban grid",
    6269: "San Jose del Guaviare urban grid",
    6270: "Santa Marta urban grid",
    6271: "Sucre urban grid",
    6272: "Tunja urban grid",
    6273: "Valledupar urban grid",
    6274: "Villavicencio urban grid",
    6275: "Yopal urban grid",
    4326: "WGS 84",
    4686: "MAGNA-SIRGAS",
    20046: "MAGNA-SIRGAS 2018",
    32617: "WGS 84 / UTM zone 17N",
    32618: "WGS 84 / UTM zone 18N",
    32619: "WGS 84 / UTM zone 19N",
    32718: "WGS 84 / UTM zone 18S",
    32719: "WGS 84 / UTM zone 19S",
}
# Orden de preferencia para elegir el representante de un grupo de equivalentes.
_PREFERENCIA = [4326, 9377, 3114, 3115, 3116, 3117, 3118, *range(6244, 6276)]


class ErrorCRS(ValueError):
    """Sistema de coordenadas o georreferenciación inválidos."""

    def __init__(self, mensaje: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(mensaje)
        self.extra = extra or {}


@dataclass(frozen=True)
class SistemaCoordenadas:
    """Un sistema del catálogo, con su nombre y área de uso según pyproj."""

    codigo: str  # "EPSG:9377"
    epsg: int
    nombre: str
    geografico: bool
    area: tuple[float, float, float, float]  # oeste, sur, este, norte
    area_nombre: str


@lru_cache(maxsize=1)
def catalogo() -> dict[str, SistemaCoordenadas]:
    """Catálogo verificado contra pyproj (ver el docstring del módulo)."""
    salida: dict[str, SistemaCoordenadas] = {}
    for epsg, esperado in CODIGOS_EPSG.items():
        crs = CRS.from_epsg(epsg)
        if crs.is_deprecated:
            raise RuntimeError(f"EPSG:{epsg} está obsoleto en la base de pyproj")
        if esperado not in crs.name:
            raise RuntimeError(f"EPSG:{epsg} es '{crs.name}', no '{esperado}'")
        aou = crs.area_of_use
        if aou is None:
            raise RuntimeError(f"EPSG:{epsg} no tiene área de uso en pyproj")
        salida[f"EPSG:{epsg}"] = SistemaCoordenadas(
            codigo=f"EPSG:{epsg}",
            epsg=epsg,
            nombre=crs.name,
            geografico=crs.is_geographic,
            area=(aou.west, aou.south, aou.east, aou.north),
            area_nombre=aou.name,
        )
    return salida


def normalizar_codigo(codigo: str) -> str:
    """'9377', 'epsg:9377', 'EPSG 9377' o 'EPSG:9377' → 'EPSG:9377'."""
    c = codigo.strip().upper()
    m = re.fullmatch(r"(?:EPSG\s*[:\s]\s*)?(\d+)", c)
    return f"EPSG:{m.group(1)}" if m else c


@lru_cache(maxsize=64)
def _a_wgs84(codigo: str) -> Transformer:
    return Transformer.from_crs(codigo, "EPSG:4326", always_xy=True)


def a_wgs84(codigo: str) -> Callable[[float, float], tuple[float, float]]:
    """Función (x, y) del sistema ``codigo`` → (lon, lat) WGS84."""
    if codigo == "EPSG:4326":
        return lambda x, y: (float(x), float(y))
    t = _a_wgs84(codigo)

    def transformar(x: float, y: float) -> tuple[float, float]:
        lon, lat = t.transform(x, y)
        return float(lon), float(lat)

    return transformar


def en_colombia(lon: float, lat: float) -> bool:
    """True si el punto cae en el rectángulo de Colombia."""
    return BBOX_COLOMBIA[0] <= lon <= BBOX_COLOMBIA[2] and BBOX_COLOMBIA[1] <= lat <= BBOX_COLOMBIA[3]


def _en_area(sistema: SistemaCoordenadas, lon: float, lat: float) -> bool:
    o, s, e, n = sistema.area
    m = MARGEN_AREA_GRADOS
    return o - m <= lon <= e + m and s - m <= lat <= n + m


def muestra(puntos: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Esquinas del rectángulo envolvente y centro: bastan para decidir la plausibilidad."""
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return [(x0, y0), (x1, y1), (x0, y1), (x1, y0), ((x0 + x1) / 2, (y0 + y1) / 2)]


def coordenadas_utiles(puntos: Sequence[tuple[float, float]]) -> bool:
    """False si no hay puntos o todos son el mismo (p. ej. todos en 0,0)."""
    return len({(round(x, 6), round(y, 6)) for x, y in puntos}) > 1


def _plausible(sistema: SistemaCoordenadas, pts: Iterable[tuple[float, float]]) -> tuple[float, float] | None:
    """Centro (lon, lat) si todos los puntos caen en Colombia y en el área del sistema."""
    if sistema.geografico:
        transformar: Callable[[float, float], tuple[float, float]] = lambda x, y: (float(x), float(y))  # noqa: E731
    else:
        transformar = a_wgs84(sistema.codigo)
    proyectados = []
    for x, y in pts:
        try:
            lon, lat = transformar(x, y)
        except Exception:  # noqa: BLE001 - pyproj lanza varios tipos ante puntos fuera de dominio
            return None
        if not (math.isfinite(lon) and math.isfinite(lat)):
            return None
        if not (en_colombia(lon, lat) and _en_area(sistema, lon, lat)):
            return None
        proyectados.append((lon, lat))
    return proyectados[-1]


@dataclass(frozen=True)
class Candidato:
    """Sitio donde quedaría la red con un sistema (y sus equivalentes)."""

    codigo: str
    nombre: str
    equivalentes: tuple[str, ...]
    centro: tuple[float, float]  # lon, lat
    area_nombre: str

    def como_dict(self) -> dict[str, Any]:
        """Forma JSON para el informe previo."""
        return {
            "codigo": self.codigo,
            "nombre": self.nombre,
            "equivalentes": list(self.equivalentes),
            "centro": {"lon": round(self.centro[0], 6), "lat": round(self.centro[1], 6)},
            "area": self.area_nombre,
        }


def _orden(codigo: str) -> int:
    epsg = int(codigo.split(":")[1])
    return _PREFERENCIA.index(epsg) if epsg in _PREFERENCIA else len(_PREFERENCIA) + epsg


def candidatos(puntos: Sequence[tuple[float, float]]) -> list[Candidato]:
    """Sistemas del catálogo con los que la red cae en Colombia, agrupados por sitio."""
    if not coordenadas_utiles(puntos):
        return []
    pts = muestra(puntos)
    plausibles: list[tuple[SistemaCoordenadas, tuple[float, float]]] = []
    for sistema in sorted(catalogo().values(), key=lambda s: _orden(s.codigo)):
        centro = _plausible(sistema, pts)
        if centro is not None:
            plausibles.append((sistema, centro))
    grupos: list[list[tuple[SistemaCoordenadas, tuple[float, float]]]] = []
    for sistema, centro in plausibles:
        for grupo in grupos:
            c0 = grupo[0][1]
            if _GEOD.inv(c0[0], c0[1], centro[0], centro[1])[2] <= TOL_EQUIVALENTES_M:
                grupo.append((sistema, centro))
                break
        else:
            grupos.append([(sistema, centro)])
    return [
        Candidato(
            codigo=g[0][0].codigo,
            nombre=g[0][0].nombre,
            equivalentes=tuple(s.codigo for s, _ in g[1:]),
            centro=g[0][1],
            area_nombre=g[0][0].area_nombre,
        )
        for g in grupos
    ]


def validar_elegido(codigo: str, puntos: Sequence[tuple[float, float]]) -> SistemaCoordenadas:
    """Sistema elegido por el usuario: debe estar en el catálogo y dejar la red en Colombia."""
    codigo = normalizar_codigo(codigo)
    sistema = catalogo().get(codigo)
    if sistema is None:
        raise ErrorCRS(
            f"Sistema de coordenadas no soportado: {codigo}. Use uno de los MAGNA-SIRGAS o WGS84 del catálogo, "
            "o georreferencie con puntos de control.",
            {"crs_soportados": sorted(catalogo(), key=_orden)},
        )
    if _plausible(sistema, muestra(puntos)) is None:
        raise ErrorCRS(
            f"Con {codigo} ({sistema.nombre}) las coordenadas del modelo caen fuera de Colombia o de su área de uso",
            {"crs_candidatos": [c.codigo for c in candidatos(puntos)]},
        )
    return sistema


# ─── Puntos de control (coordenadas locales) ────────────────────────────────


@dataclass(frozen=True)
class PuntoControl:
    """Coordenada del modelo (x, y) y su ubicación real (lon, lat WGS84)."""

    x: float
    y: float
    lon: float
    lat: float


@dataclass(frozen=True)
class AjusteSemejanza:
    """Semejanza 2D modelo → EPSG:9377: E = a·x − b·y + tx, N = b·x + a·y + ty."""

    a: float
    b: float
    tx: float
    ty: float
    escala: float
    giro_grados: float
    residuos_m: tuple[float, ...]
    rms_m: float | None  # None con solo 2 puntos (sin comprobación)

    def como_dict(self) -> dict[str, Any]:
        """Forma JSON (se guarda en la red para reimportar igual)."""
        return {
            "metodo": "puntos_control",
            "crs_trabajo": f"EPSG:{SRID_TRABAJO}",
            "parametros": {"a": self.a, "b": self.b, "tx": self.tx, "ty": self.ty},
            "escala": self.escala,
            "giro_grados": self.giro_grados,
            "residuos_m": list(self.residuos_m),
            "rms_m": self.rms_m,
        }


def leer_puntos(datos: Sequence[dict[str, Any]]) -> list[PuntoControl]:
    """Valida la lista de puntos que manda el cliente."""
    puntos: list[PuntoControl] = []
    for i, d in enumerate(datos, start=1):
        try:
            p = PuntoControl(float(d["x"]), float(d["y"]), float(d["lon"]), float(d["lat"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise ErrorCRS(f"Punto de control {i}: faltan x, y, lon o lat numéricos") from exc
        if not all(math.isfinite(v) for v in (p.x, p.y, p.lon, p.lat)):
            raise ErrorCRS(f"Punto de control {i}: valores no numéricos")
        if not en_colombia(p.lon, p.lat):
            raise ErrorCRS(f"Punto de control {i}: la longitud/latitud ({p.lon}, {p.lat}) no está en Colombia")
        puntos.append(p)
    return puntos


def ajustar_semejanza(puntos: Sequence[PuntoControl]) -> AjusteSemejanza:
    """Mínimos cuadrados de la semejanza 2D (necesita dos o más puntos distintos)."""
    if len(puntos) < 2:
        raise ErrorCRS("La georreferenciación asistida necesita al menos dos puntos de control")
    a_9377 = Transformer.from_crs("EPSG:4326", f"EPSG:{SRID_TRABAJO}", always_xy=True)
    destino = [tuple(map(float, a_9377.transform(p.lon, p.lat))) for p in puntos]
    n = len(puntos)
    mx = sum(p.x for p in puntos) / n
    my = sum(p.y for p in puntos) / n
    me = sum(d[0] for d in destino) / n
    mn = sum(d[1] for d in destino) / n
    sxx = sum((p.x - mx) ** 2 + (p.y - my) ** 2 for p in puntos)
    if sxx == 0:
        raise ErrorCRS("Los puntos de control tienen la misma coordenada del modelo")
    # Fórmulas cerradas de la semejanza (Helmert 2D de 4 parámetros)
    sa = sum((p.x - mx) * (d[0] - me) + (p.y - my) * (d[1] - mn) for p, d in zip(puntos, destino, strict=True))
    sb = sum((p.x - mx) * (d[1] - mn) - (p.y - my) * (d[0] - me) for p, d in zip(puntos, destino, strict=True))
    a = sa / sxx
    b = sb / sxx
    tx = me - a * mx + b * my
    ty = mn - b * mx - a * my
    escala = math.hypot(a, b)
    if escala == 0:
        raise ErrorCRS("Los puntos de control no definen una transformación (todos en el mismo lugar)")
    residuos = []
    for p, d in zip(puntos, destino, strict=True):
        e = a * p.x - b * p.y + tx
        nn = b * p.x + a * p.y + ty
        residuos.append(round(math.hypot(e - d[0], nn - d[1]), 3))
    rms = math.sqrt(sum(r * r for r in residuos) / n) if n >= 3 else None
    return AjusteSemejanza(
        a=a,
        b=b,
        tx=tx,
        ty=ty,
        escala=escala,
        giro_grados=math.degrees(math.atan2(b, a)),
        residuos_m=tuple(residuos),
        rms_m=round(rms, 3) if rms is not None else None,
    )


# ─── Georreferencia guardada en la red ──────────────────────────────────────


def transformador(georreferencia: dict[str, Any] | None) -> Callable[[float, float], tuple[float, float]] | None:
    """
    Función modelo → (lon, lat) para una georreferencia guardada.

    ``None`` (redes anteriores a F25) se interpreta como WGS84, como siempre; un
    método ``sin_coordenadas`` devuelve ``None`` (la red no se dibuja).
    """
    if georreferencia is None:
        return a_wgs84("EPSG:4326")
    metodo = georreferencia.get("metodo")
    if metodo == "epsg":
        return a_wgs84(normalizar_codigo(str(georreferencia["crs"])))
    if metodo == "puntos_control":
        p = georreferencia["parametros"]
        a, b, tx, ty = float(p["a"]), float(p["b"]), float(p["tx"]), float(p["ty"])
        a_wgs = a_wgs84(str(georreferencia.get("crs_trabajo", f"EPSG:{SRID_TRABAJO}")))

        def local(x: float, y: float) -> tuple[float, float]:
            return a_wgs(a * x - b * y + tx, b * x + a * y + ty)

        return local
    if metodo == "sin_coordenadas":
        return None
    raise ErrorCRS(f"Método de georreferenciación desconocido: {metodo}")


def crs_origen(georreferencia: dict[str, Any] | None) -> str | None:
    """Texto corto del sistema de origen para guardar en la red."""
    if georreferencia is None:
        return None
    metodo = georreferencia.get("metodo")
    if metodo == "epsg":
        return normalizar_codigo(str(georreferencia["crs"]))
    if metodo == "puntos_control":
        return "LOCAL"
    return "SIN_COORDENADAS"
