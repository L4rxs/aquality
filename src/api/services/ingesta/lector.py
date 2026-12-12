# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Carga de un ``.inp`` con WNTR a partir de sus bytes, sin perder información.

1. Decodifica con la codificación detectada (`codificacion`).
2. Quita las secciones que WNTR no lee (`secciones.seccionar`).
3. Escribe el texto en UTF-8 en un directorio temporal (WNTR solo lee rutas y
   siempre en UTF-8) y lo carga.
4. Si WNTR rechaza una línea de una sección de configuración (``[OPTIONS]``,
   ``[TIMES]``, ``[REPORT]``, ``[ENERGY]``), por ejemplo una opción de EPANET
   2.3, la línea se aparta, se declara y se vuelve a intentar. Un error en la
   topología (nudos, tuberías, válvulas…) no se esquiva: se informa con su
   número de línea.

El texto resultante (``texto_wntr``) es el que se guarda como modelo activo:
el simulador y el resto de la plataforma lo leen con WNTR sin sorpresas.
"""

from __future__ import annotations

import logging
import os
import re
import tempfile
import warnings
from dataclasses import dataclass, field
from typing import Any

from api.services.ingesta.codificacion import TextoDecodificado, decodificar
from api.services.ingesta.secciones import TextoSeccionado, quitar_linea, seccionar
from api.services.ingesta.sectores import aplicar_tags

logger = logging.getLogger(__name__)

MAX_BYTES = 50 * 1024 * 1024
SECCIONES_REINTENTABLES = ("[OPTIONS]", "[TIMES]", "[REPORT]", "[ENERGY]")
MAX_REINTENTOS = 25
_RE_LINEA = re.compile(r"at line (\d+)")
# Límite de EPANET 2.2 (y de WNTR) para los identificadores, en bytes UTF-8.
MAX_BYTES_ID_EPANET = 31
# Secciones cuyo primer campo es el identificador de un elemento, patrón o curva
SECCIONES_CON_ID = (
    "[JUNCTIONS]",
    "[RESERVOIRS]",
    "[TANKS]",
    "[PIPES]",
    "[PUMPS]",
    "[VALVES]",
    "[PATTERNS]",
    "[CURVES]",
)


class ErrorLectura(ValueError):
    """El archivo no es un modelo EPANET que se pueda leer."""

    def __init__(self, mensaje: str, http_status: int = 422, extra: dict[str, Any] | None = None) -> None:
        super().__init__(mensaje)
        self.http_status = http_status
        self.extra = extra or {}


@dataclass
class ModeloLeido:
    """Modelo WNTR y todo lo que hizo falta para leerlo."""

    wn: Any
    decodificado: TextoDecodificado
    seccionado: TextoSeccionado
    texto_wntr: str
    lineas_apartadas: list[dict[str, Any]] = field(default_factory=list)
    avisos_wntr: list[str] = field(default_factory=list)
    # F24a: etiquetas de [TAGS] con espacios sin comillas (ver ingesta.sectores.aplicar_tags)
    tags_sin_comillas: list[dict[str, Any]] = field(default_factory=list)


# Avisos que WNTR emite al leer cualquier modelo de ese tipo y que no indican
# nada del archivo (p. ej. al leer D-W, porque arranca en H-W y luego cambia).
_AVISOS_SIN_EFECTO = ("will not change the units of the roughness coefficient",)


def _aviso_sin_efecto(aviso: str) -> bool:
    return any(t in aviso for t in _AVISOS_SIN_EFECTO)


def _traducir_avisos(avisos: list[str]) -> list[str]:
    """Avisos de WNTR en español y sin rutas temporales."""
    curvas = [a.split('"')[1] for a in avisos if a.startswith("Curve was not used:") and a.count('"') >= 2]
    salida = [
        a for a in avisos if not a.startswith("Curve was not used:") and not a.startswith("Not all curves were used")
    ]
    if curvas:
        ejemplos = ", ".join(curvas[:5]) + ("…" if len(curvas) > 5 else "")
        salida.insert(
            0,
            f"{len(curvas)} {'curva definida que el modelo no usa' if len(curvas) == 1 else 'curvas definidas que el modelo no usa'} "
            f"({ejemplos}); se conservan sin tipo",
        )
    return salida


class _Recolector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.mensajes: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.mensajes.append(record.getMessage())


def validar_bytes(contenido: bytes, max_bytes: int = MAX_BYTES) -> None:
    """Archivo no vacío, dentro del límite y con las secciones mínimas de EPANET."""
    if not contenido:
        raise ErrorLectura("El archivo está vacío", 400)
    if len(contenido) > max_bytes:
        raise ErrorLectura(f"El archivo supera {max_bytes // (1024 * 1024)} MB", 400)


def identificadores_largos(seccionado: TextoSeccionado) -> list[dict[str, Any]]:
    """Identificadores de más de 31 bytes (límite de EPANET), con su sección y línea.

    WNTR los rechaza con un mensaje en inglés que no dice cuáles son (paso 0 de
    F26): se buscan antes para que el informe previo los liste.
    """
    vistos: dict[str, dict[str, Any]] = {}
    for seccion in SECCIONES_CON_ID:
        for num, linea in seccionado.secciones.get(seccion, []):
            campos = linea.split(";", 1)[0].split()
            if not campos or campos[0].startswith("["):
                continue
            eid = campos[0]
            if len(eid.encode("utf-8")) > MAX_BYTES_ID_EPANET and eid not in vistos:
                vistos[eid] = {"id": eid, "caracteres": len(eid), "seccion": seccion, "linea": num}
    return list(vistos.values())


def _cargar(texto: str) -> Any:
    import wntr

    with tempfile.TemporaryDirectory(prefix="aq_ingesta_") as d:
        ruta = os.path.join(d, "modelo.inp")
        with open(ruta, "w", encoding="utf-8", newline="\n") as f:
            f.write(texto)
        return wntr.network.WaterNetworkModel(ruta)


def _linea_del_error(exc: BaseException) -> int | None:
    for e in (exc, exc.__cause__, exc.__context__):
        if e is not None:
            m = _RE_LINEA.search(str(e))
            if m:
                return int(m.group(1))
    return None


def leer_inp(contenido: bytes, max_bytes: int = MAX_BYTES) -> ModeloLeido:
    """Lee ``contenido`` (bytes de un ``.inp``) y devuelve el modelo con su trazabilidad."""
    validar_bytes(contenido, max_bytes)
    decodificado = decodificar(contenido)
    seccionado = seccionar(decodificado.texto)
    if "[JUNCTIONS]" not in seccionado.secciones or "[PIPES]" not in seccionado.secciones:
        raise ErrorLectura("No es un modelo EPANET: faltan las secciones [JUNCTIONS] y [PIPES]", 400)
    largos = identificadores_largos(seccionado)
    if largos:
        ejemplos = ", ".join(f"{x['id']} ({x['caracteres']}, línea {x['linea']})" for x in largos[:5])
        raise ErrorLectura(
            f"{len(largos)} identificador{'es' if len(largos) > 1 else ''} pasa{'n' if len(largos) > 1 else ''} de "
            f"{MAX_BYTES_ID_EPANET} caracteres, el límite de EPANET: {ejemplos}"
            + (f" y {len(largos) - 5} más" if len(largos) > 5 else "")
            + ". Acórtelos en el modelo y vuelva a subirlo.",
            422,
            {"identificadores_largos": largos},
        )
    seccion_de_linea = {num: sec for sec, filas in seccionado.secciones.items() for num, _ in filas}
    lineas = decodificado.texto.splitlines()

    texto = seccionado.texto_saneado
    apartadas: list[dict[str, Any]] = []
    recolector = _Recolector()
    registro_wntr = logging.getLogger("wntr")
    registro_wntr.addHandler(recolector)
    try:
        with warnings.catch_warnings(record=True) as capturados:
            warnings.simplefilter("always")
            for _ in range(MAX_REINTENTOS + 1):
                try:
                    wn = _cargar(texto)
                    break
                except Exception as exc:  # noqa: BLE001 - WNTR lanza varios tipos; se traduce a ErrorLectura
                    num = _linea_del_error(exc)
                    seccion = seccion_de_linea.get(num) if num is not None else None
                    if num is not None and seccion in SECCIONES_REINTENTABLES and len(apartadas) < MAX_REINTENTOS:
                        apartadas.append(
                            {
                                "linea": num,
                                "seccion": seccion,
                                "texto": lineas[num - 1].strip() if num <= len(lineas) else "",
                                "motivo": str(exc.__cause__ or exc).splitlines()[0],
                            }
                        )
                        texto = quitar_linea(texto, num)
                        continue
                    detalle = str(exc.__cause__ or exc)
                    extra: dict[str, Any] = {"error_epanet": detalle}
                    if num is not None:
                        extra["linea"] = num
                        extra["texto_linea"] = lineas[num - 1].strip() if num <= len(lineas) else ""
                        extra["seccion"] = seccion
                    raise ErrorLectura(
                        "El .inp no pudo leerse con EPANET/WNTR"
                        + (f" (línea {num}, {seccion})" if num is not None else "")
                        + f": {detalle.splitlines()[0]}",
                        422,
                        extra,
                    ) from exc
            avisos = [str(w.message) for w in capturados]
    finally:
        registro_wntr.removeHandler(recolector)
    tags_sin_comillas = aplicar_tags(wn, seccionado)
    return ModeloLeido(
        wn=wn,
        decodificado=decodificado,
        seccionado=seccionado,
        texto_wntr=texto,
        lineas_apartadas=apartadas,
        avisos_wntr=_traducir_avisos(
            [a for a in dict.fromkeys(avisos + recolector.mensajes) if not _aviso_sin_efecto(a)]
        ),
        tags_sin_comillas=tags_sin_comillas,
    )
