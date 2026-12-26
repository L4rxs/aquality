# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Coordinate systems of the models: catalogue, detection and georeferencing.

**Catalogue** (`EPSG_CODES`): every current MAGNA-SIRGAS system in the EPSG database used by
pyproj, and WGS84:

- MAGNA-SIRGAS 2018 / Origen Nacional (EPSG:9377, the official one since Res. IGAC 471 de
  2020);
- the five Gauss-Krüger MAGNA-SIRGAS origins (EPSG:3114–3118) and their MAGNA-SIRGAS 2018
  equivalents (EPSG:11114–11118);
- the 32 urban grids (cartesian origins) MAGNA-SIRGAS of the capitals (EPSG:6244–6275);
- geographic: WGS84 (EPSG:4326), MAGNA-SIRGAS (4686) and MAGNA-SIRGAS 2018 (20046);
- UTM WGS84 of the zones that cover Colombia (EPSG:32617–32619, 32718, 32719).

Each code is checked against pyproj's database (`catalog()`): it exists, it is not
deprecated, its name is the expected one and its area of use touches Colombia. A test
watches it.

**Detection**: a system is a candidate if, with it, the whole model falls in Colombia and
inside the system's own area of use. Systems that leave the network in the same place
(within `EQUIVALENTS_TOL_M`; for example 3116 and 11116, or 4326 and 4686) are grouped as
equivalents: there is real ambiguity only if two different places remain, and then the user
chooses.

**Local coordinates**: without any candidate, the model is georeferenced with two or more
control points (model coordinate ↔ longitude/latitude) through a similarity transformation
(scale, rotation and translation) fitted by least squares in EPSG:9377; with three or more
points the residual of each one is reported.

**Without coordinates**: the network is imported and simulated, but it will have no map.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from pyproj import CRS, Geod, Transformer

# Continental and island Colombia (includes San Andrés and Malpelo with a margin).
BBOX_COLOMBIA = (-82.5, -4.5, -66.0, 13.6)
EQUIVALENTS_TOL_M = 10.0
AREA_MARGIN_DEG = 0.15  # a network may go slightly beyond the urban area of the origin
WORK_SRID = 9377  # metres, to fit the control points
_GEOD = Geod(ellps="WGS84")

# Code → fragment that must appear in the EPSG name (checked with pyproj).
EPSG_CODES: dict[int, str] = {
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
# Order of preference to choose the representative of a group of equivalents.
_PREFERENCE = [4326, 9377, 3114, 3115, 3116, 3117, 3118, *range(6244, 6276)]


class CrsError(ValueError):
    """Invalid coordinate system or georeferencing."""

    def __init__(self, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.extra = extra or {}


@dataclass(frozen=True)
class CoordinateSystem:
    """A system of the catalogue, with its name and area of use according to pyproj."""

    code: str  # "EPSG:9377"
    epsg: int
    name: str
    geographic: bool
    area: tuple[float, float, float, float]  # oeste, sur, este, norte
    area_name: str


@lru_cache(maxsize=1)
def catalog() -> dict[str, CoordinateSystem]:
    """Catalogue checked against pyproj (see the module's docstring)."""
    output: dict[str, CoordinateSystem] = {}
    for epsg, expected in EPSG_CODES.items():
        crs = CRS.from_epsg(epsg)
        if crs.is_deprecated:
            raise RuntimeError(f"EPSG:{epsg} está obsoleto en la base de pyproj")
        if expected not in crs.name:
            raise RuntimeError(f"EPSG:{epsg} es '{crs.name}', no '{expected}'")
        aou = crs.area_of_use
        if aou is None:
            raise RuntimeError(f"EPSG:{epsg} no tiene área de uso en pyproj")
        output[f"EPSG:{epsg}"] = CoordinateSystem(
            code=f"EPSG:{epsg}",
            epsg=epsg,
            name=crs.name,
            geographic=crs.is_geographic,
            area=(aou.west, aou.south, aou.east, aou.north),
            area_name=aou.name,
        )
    return output


def normalize_code(code: str) -> str:
    """'9377', 'epsg:9377', 'EPSG 9377' or 'EPSG:9377' → 'EPSG:9377'."""
    c = code.strip().upper()
    m = re.fullmatch(r"(?:EPSG\s*[:\s]\s*)?(\d+)", c)
    return f"EPSG:{m.group(1)}" if m else c


@lru_cache(maxsize=64)
def _to_wgs84(code: str) -> Transformer:
    return Transformer.from_crs(code, "EPSG:4326", always_xy=True)


def to_wgs84(code: str) -> Callable[[float, float], tuple[float, float]]:
    """Function (x, y) of the system ``code`` → (lon, lat) WGS84."""
    if code == "EPSG:4326":
        return lambda x, y: (float(x), float(y))
    t = _to_wgs84(code)

    def transform(x: float, y: float) -> tuple[float, float]:
        lon, lat = t.transform(x, y)
        return float(lon), float(lat)

    return transform


def in_colombia(lon: float, lat: float) -> bool:
    """True if the point falls in Colombia's rectangle."""
    return BBOX_COLOMBIA[0] <= lon <= BBOX_COLOMBIA[2] and BBOX_COLOMBIA[1] <= lat <= BBOX_COLOMBIA[3]


def _in_area(system: CoordinateSystem, lon: float, lat: float) -> bool:
    o, s, e, n = system.area
    m = AREA_MARGIN_DEG
    return o - m <= lon <= e + m and s - m <= lat <= n + m


def sample(points: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """Corners of the bounding rectangle and centre: enough to decide plausibility."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return [(x0, y0), (x1, y1), (x0, y1), (x1, y0), ((x0 + x1) / 2, (y0 + y1) / 2)]


def usable_coordinates(points: Sequence[tuple[float, float]]) -> bool:
    """False if there are no points or they are all the same (e.g. all at 0,0)."""
    return len({(round(x, 6), round(y, 6)) for x, y in points}) > 1


def _plausible(system: CoordinateSystem, pts: Iterable[tuple[float, float]]) -> tuple[float, float] | None:
    """Centre (lon, lat) if every point falls in Colombia and in the system's area."""
    if system.geographic:
        transform: Callable[[float, float], tuple[float, float]] = lambda x, y: (float(x), float(y))  # noqa: E731
    else:
        transform = to_wgs84(system.code)
    projected = []
    for x, y in pts:
        try:
            lon, lat = transform(x, y)
        except Exception:  # noqa: BLE001 - pyproj raises several types for points outside its domain
            return None
        if not (math.isfinite(lon) and math.isfinite(lat)):
            return None
        if not (in_colombia(lon, lat) and _in_area(system, lon, lat)):
            return None
        projected.append((lon, lat))
    return projected[-1]


@dataclass(frozen=True)
class Candidate:
    """Place where the network would be with a system (and its equivalents)."""

    code: str
    name: str
    equivalents: tuple[str, ...]
    center: tuple[float, float]  # lon, lat
    area_name: str

    def as_dict(self) -> dict[str, Any]:
        """JSON form for the preliminary report."""
        return {
            "codigo": self.code,
            "nombre": self.name,
            "equivalentes": list(self.equivalents),
            "centro": {"lon": round(self.center[0], 6), "lat": round(self.center[1], 6)},
            "area": self.area_name,
        }


def _order(code: str) -> int:
    epsg = int(code.split(":")[1])
    return _PREFERENCE.index(epsg) if epsg in _PREFERENCE else len(_PREFERENCE) + epsg


def candidates(points: Sequence[tuple[float, float]]) -> list[Candidate]:
    """Systems of the catalogue that place the network in Colombia, grouped by location."""
    if not usable_coordinates(points):
        return []
    pts = sample(points)
    plausible_items: list[tuple[CoordinateSystem, tuple[float, float]]] = []
    for system in sorted(catalog().values(), key=lambda s: _order(s.code)):
        center = _plausible(system, pts)
        if center is not None:
            plausible_items.append((system, center))
    groups: list[list[tuple[CoordinateSystem, tuple[float, float]]]] = []
    for system, center in plausible_items:
        for group in groups:
            c0 = group[0][1]
            if _GEOD.inv(c0[0], c0[1], center[0], center[1])[2] <= EQUIVALENTS_TOL_M:
                group.append((system, center))
                break
        else:
            groups.append([(system, center)])
    return [
        Candidate(
            code=g[0][0].code,
            name=g[0][0].name,
            equivalents=tuple(s.code for s, _ in g[1:]),
            center=g[0][1],
            area_name=g[0][0].area_name,
        )
        for g in groups
    ]


def validate_chosen(code: str, points: Sequence[tuple[float, float]]) -> CoordinateSystem:
    """System chosen by the user: it must be in the catalogue and place the network in Colombia."""
    code = normalize_code(code)
    system = catalog().get(code)
    if system is None:
        raise CrsError(
            f"Sistema de coordenadas no soportado: {code}. Use uno de los MAGNA-SIRGAS o WGS84 del catálogo, "
            "o georreferencie con puntos de control.",
            {"crs_soportados": sorted(catalog(), key=_order)},
        )
    if _plausible(system, sample(points)) is None:
        raise CrsError(
            f"Con {code} ({system.name}) las coordenadas del modelo caen fuera de Colombia o de su área de uso",
            {"crs_candidatos": [c.code for c in candidates(points)]},
        )
    return system


# ─── Control points (local coordinates) ─────────────────────────────────────


@dataclass(frozen=True)
class ControlPoint:
    """Model coordinate (x, y) and its real location (lon, lat WGS84)."""

    x: float
    y: float
    lon: float
    lat: float


@dataclass(frozen=True)
class SimilarityFit:
    """2D similarity model → EPSG:9377: E = a·x − b·y + tx, N = b·x + a·y + ty."""

    a: float
    b: float
    tx: float
    ty: float
    scale: float
    rotation_deg: float
    residuals_m: tuple[float, ...]
    rms_m: float | None  # None with only 2 points (unchecked)

    def as_dict(self) -> dict[str, Any]:
        """JSON form (stored in the network so it is reimported the same way)."""
        return {
            "metodo": "puntos_control",
            "crs_trabajo": f"EPSG:{WORK_SRID}",
            "parametros": {"a": self.a, "b": self.b, "tx": self.tx, "ty": self.ty},
            "escala": self.scale,
            "giro_grados": self.rotation_deg,
            "residuos_m": list(self.residuals_m),
            "rms_m": self.rms_m,
        }


def read_points(data: Sequence[dict[str, Any]]) -> list[ControlPoint]:
    """Validates the list of points sent by the client."""
    points: list[ControlPoint] = []
    for i, d in enumerate(data, start=1):
        try:
            p = ControlPoint(float(d["x"]), float(d["y"]), float(d["lon"]), float(d["lat"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise CrsError(f"Punto de control {i}: faltan x, y, lon o lat numéricos") from exc
        if not all(math.isfinite(v) for v in (p.x, p.y, p.lon, p.lat)):
            raise CrsError(f"Punto de control {i}: valores no numéricos")
        if not in_colombia(p.lon, p.lat):
            raise CrsError(f"Punto de control {i}: la longitud/latitud ({p.lon}, {p.lat}) no está en Colombia")
        points.append(p)
    return points


def fit_similarity(points: Sequence[ControlPoint]) -> SimilarityFit:
    """Least squares of the 2D similarity (needs two or more different points)."""
    if len(points) < 2:
        raise CrsError("La georreferenciación asistida necesita al menos dos puntos de control")
    a_9377 = Transformer.from_crs("EPSG:4326", f"EPSG:{WORK_SRID}", always_xy=True)
    destination = [tuple(map(float, a_9377.transform(p.lon, p.lat))) for p in points]
    n = len(points)
    mx = sum(p.x for p in points) / n
    my = sum(p.y for p in points) / n
    me = sum(d[0] for d in destination) / n
    mn = sum(d[1] for d in destination) / n
    sxx = sum((p.x - mx) ** 2 + (p.y - my) ** 2 for p in points)
    if sxx == 0:
        raise CrsError("Los puntos de control tienen la misma coordenada del modelo")
    # Closed-form formulas of the similarity (4-parameter 2D Helmert)
    sa = sum((p.x - mx) * (d[0] - me) + (p.y - my) * (d[1] - mn) for p, d in zip(points, destination, strict=True))
    sb = sum((p.x - mx) * (d[1] - mn) - (p.y - my) * (d[0] - me) for p, d in zip(points, destination, strict=True))
    a = sa / sxx
    b = sb / sxx
    tx = me - a * mx + b * my
    ty = mn - b * mx - a * my
    scale = math.hypot(a, b)
    if scale == 0:
        raise CrsError("Los puntos de control no definen una transformación (todos en el mismo lugar)")
    residuals = []
    for p, d in zip(points, destination, strict=True):
        e = a * p.x - b * p.y + tx
        nn = b * p.x + a * p.y + ty
        residuals.append(round(math.hypot(e - d[0], nn - d[1]), 3))
    rms = math.sqrt(sum(r * r for r in residuals) / n) if n >= 3 else None
    return SimilarityFit(
        a=a,
        b=b,
        tx=tx,
        ty=ty,
        scale=scale,
        rotation_deg=math.degrees(math.atan2(b, a)),
        residuals_m=tuple(residuals),
        rms_m=round(rms, 3) if rms is not None else None,
    )


# ─── Georeference stored in the network ─────────────────────────────────────


def transformer(georeference: dict[str, Any] | None) -> Callable[[float, float], tuple[float, float]] | None:
    """
    Function model → (lon, lat) for a stored georeference.

    ``None`` (networks from before F25) is read as WGS84, as always; a ``sin_coordenadas``
    method returns ``None`` (the network is not drawn).
    """
    if georeference is None:
        return to_wgs84("EPSG:4326")
    method = georeference.get("metodo")
    if method == "epsg":
        return to_wgs84(normalize_code(str(georeference["crs"])))
    if method == "puntos_control":
        p = georeference["parametros"]
        a, b, tx, ty = float(p["a"]), float(p["b"]), float(p["tx"]), float(p["ty"])
        to_wgs = to_wgs84(str(georeference.get("crs_trabajo", f"EPSG:{WORK_SRID}")))

        def local(x: float, y: float) -> tuple[float, float]:
            return to_wgs(a * x - b * y + tx, b * x + a * y + ty)

        return local
    if method == "sin_coordenadas":
        return None
    raise CrsError(f"Método de georreferenciación desconocido: {method}")


def source_crs(georeference: dict[str, Any] | None) -> str | None:
    """Short text of the source system, to store in the network."""
    if georeference is None:
        return None
    method = georeference.get("metodo")
    if method == "epsg":
        return normalize_code(str(georeference["crs"]))
    if method == "puntos_control":
        return "LOCAL"
    return "SIN_COORDENADAS"
