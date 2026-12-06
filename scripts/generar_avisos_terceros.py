#!/usr/bin/env python3
"""Genera THIRD_PARTY_NOTICES.md con las licencias de las dependencias.

Uso (desde la raíz, con el entorno de Python y los node_modules instalados):

    # Desde F26, dentro de la imagen `worker-ml` (= `api` + IA: todo lo que se distribuye):
    docker run --rm -u root aquality/worker-ml:VERSION sh -c \
      'pip install -q pip-licenses==6.0.1 >/dev/null && pip-licenses --format=json --with-urls' > /tmp/py.json
    (cd frontend/aquality-web && npx license-checker-rseidelsohn@4 --production --json) > /tmp/web.json
    (cd frontend/aquality-landing && npx license-checker-rseidelsohn@4 --production --json) > /tmp/landing.json
    python scripts/generar_avisos_terceros.py /tmp/py.json /tmp/web.json /tmp/landing.json

Falla (código 1) si encuentra una licencia de copyleft fuerte (GPL o AGPL) en
una dependencia que se distribuye enlazada con el código de Aquality.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]

# Paquetes que solo existen en un entorno local con PyTorch de CUDA; las imágenes
# instalan PyTorch de CPU (TORCH_INDEX_URL en Dockerfile.prod) y no los llevan.
EXCLUIR_PY = re.compile(r"^(nvidia-.*|cuda-.*|triton|pip-licenses|prettytable|wcwidth)$", re.I)
# Herramientas de desarrollo y pruebas: no van en ninguna imagen.
DESARROLLO_PY = {
    "pytest",
    "pluggy",
    "iniconfig",
    "httpx",
    "pyyaml",
    "ruff",
    "mypy",
    "mypy-extensions",
    "pre-commit",
    "pytest-cov",
    "coverage",
    "types-pyyaml",
    "types-redis",
    "types-requests",
    "nodeenv",
    "identify",
    "cfgv",
    "virtualenv",
    "distlib",
    "filelock",
    "platformdirs",
    "pathspec",
    "librt",
}
COPYLEFT_FUERTE = re.compile(r"\b(A?GPL)(?!.*LGPL)|GNU General Public|Affero", re.I)


def fila(nombre: str, version: str, licencia: str, url: str) -> str:
    url = url if url and url != "UNKNOWN" else ""
    return f"| {nombre} | {version} | {licencia} | {url} |"


def python(ruta: str) -> tuple[list[str], list[str]]:
    filas, alertas = [], []
    for p in sorted(json.loads(Path(ruta).read_text()), key=lambda p: p["Name"].lower()):
        if EXCLUIR_PY.match(p["Name"]):
            continue
        # Algunos paquetes (pandas 2.3) ponen el texto completo de la licencia en
        # los metadatos: basta su primera línea ("BSD 3-Clause License").
        lic = p["License"].strip().splitlines()[0].strip() if p["License"].strip() else "UNKNOWN"
        if p["Name"].lower() == "wntr" and lic == "UNKNOWN":
            lic = "Revised BSD"
        ambito = " (desarrollo)" if p["Name"].lower() in DESARROLLO_PY else ""
        filas.append(fila(p["Name"] + ambito, p["Version"], lic, p.get("URL", "")))
        if COPYLEFT_FUERTE.search(lic) and not ambito:
            alertas.append(f"{p['Name']}: {lic}")
    return filas, alertas


def npm(ruta: str, propio: str) -> tuple[list[str], list[str]]:
    filas, alertas = [], []
    for clave, v in sorted(json.loads(Path(ruta).read_text()).items()):
        nombre, _, version = clave.rpartition("@")
        if nombre == propio:
            continue
        lic = v.get("licenses", "UNKNOWN")
        lic = " / ".join(lic) if isinstance(lic, list) else str(lic)
        if nombre == "@mapbox/jsonlint-lines-primitives" and lic == "UNKNOWN":
            lic = "MIT"
        filas.append(fila(nombre, version, lic, v.get("repository", "")))
        if COPYLEFT_FUERTE.search(lic):
            alertas.append(f"{nombre}: {lic}")
    return filas, alertas


CABECERA = """# Avisos de terceros

Aquality es software propietario (ver `LICENSE`). Usa los componentes de terceros
listados aquí, cada uno bajo su propia licencia, que esta lista no modifica. El
archivo se genera con `scripts/generar_avisos_terceros.py` (instrucciones en el
script); regenérelo al cambiar dependencias.

## Conclusión de la revisión de licencias (F10a)

Ninguna dependencia obliga a abrir el código de Aquality:

- **Bibliotecas enlazadas con el código** (Python de la API y los workers, JavaScript
  del frontend): todas son permisivas (MIT, BSD, Apache-2.0, ISC, PSF, 0BSD,
  BlueOak) o de copyleft débil por archivo o por biblioteca, que se usan sin
  modificar:
  - `psycopg` y `psycopg-binary` (LGPL-3.0, driver de PostgreSQL desde F10b): se
    cargan como biblioteca sin modificar; se pueden reemplazar por otra versión sin
    recompilar Aquality;
  - `certifi`, `tqdm` y `lightningcss` (MPL-2.0): copyleft por archivo, solo obliga a
    publicar cambios hechos a esos mismos archivos (no se modifican);
  - `@img/sharp-libvips-*` (LGPL-3.0, binario de libvips que usa Next.js para
    imágenes): biblioteca dinámica sin modificar;
  - `caniuse-lite` (CC-BY-4.0, datos de compatibilidad de navegadores): exige
    atribución, que da este archivo.
- **Ninguna dependencia GPL ni AGPL** está enlazada con el código de Aquality (el
  generador falla si aparece una).
- **Servicios que corren como programas aparte** (contenedores oficiales sin
  modificar, comunicados por red; no son obras derivadas de Aquality):

| Componente | Imagen | Licencia | Observación |
|---|---|---|---|
| PostgreSQL | `postgis/postgis:18-3.6` | PostgreSQL License | |
| PostGIS | `postgis/postgis:18-3.6` | GPL-2.0-or-later | Extensión dentro del servidor de base de datos, sin modificar. Al distribuir la imagen (por ejemplo, el paquete fuera de línea de F20) se acompaña de su aviso y del enlace al código fuente. |
| Valkey | `valkey/valkey:9.0.8-alpine` | BSD-3-Clause | Desde F26 es el broker de los compose (fijado por digest), en lugar de `redis:7.2-alpine`. El CI prueba también `redis:7.4-alpine` (RSALv2/SSPLv1) solo para garantizar compatibilidad con Redis gestionado en la nube; esa imagen no se distribuye. |
| Martin | `ghcr.io/maplibre/martin:1.16.1` | MIT / Apache-2.0 | |
| Caddy | `caddy:2.11.9-alpine` | Apache-2.0 | |
| Grafana | `grafana/grafana:12.4.16` | AGPL-3.0 | Programa aparte y sin modificar; solo se le entregan archivos de configuración y tableros. Si se modifica Grafana o se ofrece a terceros por red, aplican sus obligaciones. Alternativa si se quiere evitar: quitar el servicio (es opcional). |
| Uptime Kuma | `louislam/uptime-kuma:2.5.13` | MIT | |
| Flower | (imagen `api`, perfil `monitoreo`) | BSD-3-Clause | |
| EPANET 2.2 | dentro de WNTR | MIT | Motor hidráulico usado por WNTR. |

- **Recursos incluidos que no son código** (F24a):

| Recurso | Dónde | Licencia | Observación |
|---|---|---|---|
| Atkinson Hyperlegible Next y Mono | `next/font` (interfaz) y glifos PBF en `frontend/aquality-web/public/mapa/glifos/` (mapa) | SIL OFL 1.1 | Copyright 2020-2024 The Atkinson Hyperlegible Next / Mono Project Authors. Los glifos son una obra derivada de las fuentes y se distribuyen con `OFL.txt` en la misma carpeta; no se venden por separado. |
| Mapa base CARTO Dark Matter | servicio externo (`basemaps.cartocdn.com`) | Datos © OpenStreetMap (ODbL); estilo © CARTO | Exige la atribución "© OpenStreetMap © CARTO", visible en todas las pantallas con mapa (prueba E2E 19d). |

Recomendación (no es código): revisión de esta conclusión por un abogado antes de
la primera venta, junto con la licencia propietaria y el registro del software
ante la Dirección Nacional de Derecho de Autor (DNDA).
"""


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__)
        return 2
    py, a1 = python(sys.argv[1])
    web, a2 = npm(sys.argv[2], "aquality-web")
    landing, a3 = npm(sys.argv[3], "aquality-landing")
    tabla = "| Paquete | Versión | Licencia | Fuente |\n|---|---|---|---|"
    texto = (
        CABECERA
        + "\n## Python (API, workers y simulación)\n\n"
        + "Incluye las dependencias transitivas; las marcadas *(desarrollo)* no van en ninguna imagen.\n\n"
        + tabla
        + "\n"
        + "\n".join(py)
        + "\n"
        + "\n## Frontend de la plataforma (`frontend/aquality-web`, producción)\n\n"
        + tabla
        + "\n"
        + "\n".join(web)
        + "\n"
        + "\n## Página de presentación (`frontend/aquality-landing`, producción)\n\n"
        + tabla
        + "\n"
        + "\n".join(landing)
        + "\n"
    )
    (RAIZ / "THIRD_PARTY_NOTICES.md").write_text(texto, encoding="utf-8")
    alertas = a1 + a2 + a3
    for a in alertas:
        print(f"Copyleft fuerte: {a}", file=sys.stderr)
    return 1 if alertas else 0


if __name__ == "__main__":
    sys.exit(main())
