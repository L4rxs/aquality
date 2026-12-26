# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
Downloads the public corpus of EPANET networks (F25) and checks each file.

The public networks are not versioned (their data licences do not allow redistributing them,
or it could not be verified that they do): this script fetches them from their source, checks
the SHA-256 fixed in ``manifiesto.json`` and leaves them in ``tests/corpus/descargas/``
(ignored by git). If a source changes or does not answer, it says so; it never invents a file.

Usage::

    python tests/corpus/download.py                 # downloads what is missing
    python tests/corpus/download.py --solo ky10 net1
    CORPUS_OBLIGATORIO=1 python tests/corpus/download.py   # fails if something is missing (CI)

It only uses the standard library.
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

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "manifiesto.json"
DESTINATION = HERE / "descargas"
WHEELS_CACHE = DESTINATION / ".ruedas"
RETRIES = 3
USER_AGENT = "aquality-corpus/1.0"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _fetch(url: str) -> bytes:
    """GET with retries and growing waits (network errors or 5xx)."""
    last: Exception | None = None
    for attempt in range(RETRIES):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=60) as r:  # noqa: S310 - fixed URL of the manifest
                return bytes(r.read())
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                raise
            last = exc
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = exc
        time.sleep(2**attempt)
    assert last is not None
    raise last


def load_manifest() -> dict[str, Any]:
    return dict(json.loads(MANIFEST.read_text(encoding="utf-8")))


def path(entry: dict[str, Any]) -> Path:
    return DESTINATION / str(entry["archivo"])


def _wheel(source: dict[str, Any]) -> bytes:
    """The PyPI wheel (zip), checked and cached."""
    WHEELS_CACHE.mkdir(parents=True, exist_ok=True)
    cache = WHEELS_CACHE / f"{source['sha256']}.whl"
    if cache.exists() and _sha256(cache.read_bytes()) == source["sha256"]:
        return cache.read_bytes()
    data = _fetch(source["url"])
    if _sha256(data) != source["sha256"]:
        raise ValueError(f"la rueda {source['url']} no tiene el SHA-256 fijado")
    cache.write_bytes(data)
    return data


def get(entry: dict[str, Any], sources: dict[str, Any]) -> bytes:
    """Content of the file according to its origin: direct URL or member of a wheel."""
    source = entry["origen"]
    if "url" in source:
        return _fetch(source["url"])
    wheel = sources[source["fuente"]]
    with zipfile.ZipFile(io.BytesIO(_wheel(wheel))) as z:
        return z.read(source["miembro"])


def download(only: set[str] | None = None) -> dict[str, str]:
    """Downloads and checks; returns ``{id: 'ok' | 'en caché' | reason of the failure}``."""
    manifest = load_manifest()
    DESTINATION.mkdir(parents=True, exist_ok=True)
    status: dict[str, str] = {}
    for entry in manifest["redes"]:
        ident = entry["id"]
        if only and ident not in only:
            continue
        destination = path(entry)
        if destination.exists() and _sha256(destination.read_bytes()) == entry["sha256"]:
            status[ident] = "en caché"
            continue
        try:
            data = get(entry, manifest.get("fuentes", {}))
        except Exception as exc:  # noqa: BLE001 - it is reported per file and goes on with the rest
            status[ident] = f"no se pudo descargar: {type(exc).__name__}: {exc}"
            continue
        if _sha256(data) != entry["sha256"]:
            status[ident] = f"SHA-256 distinto (la fuente cambió): {_sha256(data)}"
            continue
        destination.write_bytes(data)
        status[ident] = "ok"
    return status


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Corpus público de redes EPANET: descarga con SHA-256 fijo.")
    p.add_argument("--solo", nargs="*", help="ids del manifiesto")
    args = p.parse_args(argv)
    status = download(set(args.solo) if args.solo else None)
    failures = {k: v for k, v in status.items() if v not in ("ok", "en caché")}
    for ident, e in status.items():
        sys.stdout.write(f"{'FALLO' if ident in failures else 'OK   '} {ident}: {e}\n")
    sys.stdout.write(f"{len(status) - len(failures)} de {len(status)} archivos disponibles en {DESTINATION}\n")
    if failures and os.environ.get("CORPUS_OBLIGATORIO") == "1":
        sys.stderr.write("CORPUS_OBLIGATORIO=1 y faltan archivos del corpus.\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
