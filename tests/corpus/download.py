# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Descarga el corpus público de redes EPANET (F25) y verifica cada archivo.

Las redes públicas no se versionan (sus licencias de datos no permiten, o no
se pudo verificar que permitan, redistribuirlas): este script las baja de su
fuente, comprueba el SHA-256 fijado en ``manifiesto.json`` y las deja en
``tests/corpus/descargas/`` (ignorada por git). Si una fuente cambia o no
responde, lo dice; nunca inventa un archivo.

Uso::

    python tests/corpus/descargar.py                 # descarga lo que falte
    python tests/corpus/descargar.py --solo ky10 net1
    CORPUS_OBLIGATORIO=1 python tests/corpus/descargar.py   # falla si falta algo (CI)

Solo usa la biblioteca estándar.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

AQUI = Path(__file__).resolve().parent
MANIFIESTO = AQUI / "manifiesto.json"
DESTINO = AQUI / "descargas"
CACHE_RUEDAS = DESTINO / ".ruedas"
REINTENTOS = 3
AGENTE = "aquality-corpus/1.0"


def _sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _bajar(url: str) -> bytes:
    """GET con reintentos y espera creciente (errores de red o 5xx)."""
    ultimo: Exception | None = None
    for intento in range(REINTENTOS):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
            with urllib.request.urlopen(peticion, timeout=60) as r:  # noqa: S310 - URL fija del manifiesto
                return bytes(r.read())
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                raise
            ultimo = exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            ultimo = exc
        time.sleep(2**intento)
    assert ultimo is not None
    raise ultimo


def cargar_manifiesto() -> dict[str, Any]:
    return dict(json.loads(MANIFIESTO.read_text(encoding="utf-8")))


def ruta(entrada: dict[str, Any]) -> Path:
    return DESTINO / str(entrada["archivo"])


def _rueda(fuente: dict[str, Any]) -> bytes:
    """La rueda (zip) de PyPI, verificada y guardada en caché."""
    CACHE_RUEDAS.mkdir(parents=True, exist_ok=True)
    cache = CACHE_RUEDAS / f"{fuente['sha256']}.whl"
    if cache.exists() and _sha256(cache.read_bytes()) == fuente["sha256"]:
        return cache.read_bytes()
    datos = _bajar(fuente["url"])
    if _sha256(datos) != fuente["sha256"]:
        raise ValueError(f"la rueda {fuente['url']} no tiene el SHA-256 fijado")
    cache.write_bytes(datos)
    return datos


def obtener(entrada: dict[str, Any], fuentes: dict[str, Any]) -> bytes:
    """Contenido del archivo según su origen: URL directa o miembro de una rueda."""
    origen = entrada["origen"]
    if "url" in origen:
        return _bajar(origen["url"])
    fuente = fuentes[origen["fuente"]]
    with zipfile.ZipFile(io.BytesIO(_rueda(fuente))) as z:
        return z.read(origen["miembro"])


def descargar(solo: set[str] | None = None) -> dict[str, str]:
    """Descarga y verifica; devuelve ``{id: 'ok' | 'en caché' | motivo del fallo}``."""
    manifiesto = cargar_manifiesto()
    DESTINO.mkdir(parents=True, exist_ok=True)
    estado: dict[str, str] = {}
    for entrada in manifiesto["redes"]:
        ident = entrada["id"]
        if solo and ident not in solo:
            continue
        destino = ruta(entrada)
        if destino.exists() and _sha256(destino.read_bytes()) == entrada["sha256"]:
            estado[ident] = "en caché"
            continue
        try:
            datos = obtener(entrada, manifiesto.get("fuentes", {}))
        except Exception as exc:  # noqa: BLE001 - se informa por archivo y se sigue con los demás
            estado[ident] = f"no se pudo descargar: {type(exc).__name__}: {exc}"
            continue
        if _sha256(datos) != entrada["sha256"]:
            estado[ident] = f"SHA-256 distinto (la fuente cambió): {_sha256(datos)}"
            continue
        destino.write_bytes(datos)
        estado[ident] = "ok"
    return estado


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("--solo", nargs="*", help="ids del manifiesto")
    args = p.parse_args(argv)
    estado = descargar(set(args.solo) if args.solo else None)
    fallos = {k: v for k, v in estado.items() if v not in ("ok", "en caché")}
    for ident, e in estado.items():
        sys.stdout.write(f"{'FALLO' if ident in fallos else 'OK   '} {ident}: {e}\n")
    sys.stdout.write(f"{len(estado) - len(fallos)} de {len(estado)} archivos disponibles en {DESTINO}\n")
    if fallos and os.environ.get("CORPUS_OBLIGATORIO") == "1":
        sys.stderr.write("CORPUS_OBLIGATORIO=1 y faltan archivos del corpus.\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
