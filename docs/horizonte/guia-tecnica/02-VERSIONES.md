# 02 — Matriz de versiones fijadas (área `VER`)

| Campo | Valor |
|---|---|
| ID del documento | `G-VER` (02-VERSIONES) |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` (rama `docs/roadmap-aquality`) |
| Estado | borrador para revisión |
| Archivo de datos | [`versiones.yaml`](versiones.yaml) (fuente estructurada de todas las tablas; validado en [EJECUTADO](evidencia/versiones/99_validacion_yaml.out.txt)) |

---

## G-VER-01 Alcance

Cumple: `R-CAT-01` (método y política de licencias), `R-CAT-02` a `R-CAT-06` (tecnologías candidatas), `R-ARQ-02.01` (tecnología por componente), `R-PRI-04` (funcionar sin Internet) y `R-PRI-06` (sin identificadores de modelos de IA).

Esta sección fija, para todo lo **actual** (código en `f9e802d`) y todo lo **nuevo** (candidatas del roadmap), la versión exacta, la licencia verificada, la fecha de publicación, la compatibilidad con Python 3.14 y Node 24, el peso de dependencias y la fuente. Otra IA debe poder programar con esta tabla **sin elegir versiones por su cuenta** (ver `G-VER-16`).

No decide `R-DEC-03`, `R-DEC-04` ni `R-DEC-05`: solo da la versión de cada opción (`G-VER-12`, `G-VER-13`, `G-VER-15`).

## G-VER-02 Método y niveles de evidencia

- **Versiones actuales**: leídas de los archivos de bloqueo y manifiestos del repositorio (solo lectura) [EJECUTADO](evidencia/versiones/01_pins_repo_python.out.txt), [EJECUTADO](evidencia/versiones/02_npm_lock_licencias.out.txt). Cada fila cita `[AQUALITY] archivo:línea`.
- **Versión estable más reciente de las nuevas**: PyPI JSON (`https://pypi.org/pypi/<pkg>/json`, se excluyen pre-releases y versiones retiradas), Docker Hub API, API del registro `ghcr.io`, npm registry. Consulta del 2026-12-12 [EJECUTADO](evidencia/versiones/06_pypi_metadatos.out.txt), [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt), [EJECUTADO](evidencia/versiones/80_npm_registro.out.txt).
- **Licencia**: (1) metadatos del wheel instalado con `importlib.metadata` (`License-Expression`, `License`, `Classifier`) [script](evidencia/versiones/91_meta.py); (2) archivo de licencia en el **tag** de la versión en `raw.githubusercontent.com` [EJECUTADO](evidencia/versiones/75_licencias_raw_tags.out.txt); (3) campo `license` de npm; (4) etiqueta `org.opencontainers.image.licenses` o archivos de licencia dentro de la imagen.
- **Python 3.14**: un venv `uv` aislado por paquete o grupo con CPython **3.14.6**, `uv pip install 'pkg==X.Y.Z'`, `import` e impresión de la versión [script](evidencia/versiones/90_spike_grupo.sh), [lista de grupos](evidencia/versiones/96_run_all.sh). Solo eso cuenta como `Py 3.14 = Sí` (`[EJECUTADO]`). La imagen `python:3.14-slim-trixie` trae hoy **3.14.11** [EJECUTADO](evidencia/versiones/76_imagenes_base_python_node.out.txt); no se repitió la prueba en esa versión de parche.
- **Peso**: `du -sm` de `site-packages` del venv con solo ese paquete (o el grupo indicado) y `uv pip list | wc -l` (transitivas = total − 1).
- **Compatibilidad con el bloqueo actual**: co-resolución de cada paquete nuevo con `requirements-core.txt` + `requirements-sim.txt` y `requirements-api.lock` como restricciones (`-c`), igual que hace `[AQUALITY] scripts/bloquear_dependencias.sh:44-45` para el worker ML [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt).
- **Límites de la sesión**: la API REST de GitHub (`gh api`) y `github.com` respondieron 403 (salvo las descargas de releases); `huggingface.co`, `apt.postgresql.org` y el host de capas de `ghcr.io` (`pkg-containers.githubusercontent.com`) están bloqueados; Node local es 22.23.5. Lo que dependía de eso queda `[NO VERIFICADO]` con su causa.

**Columna "¿Apta para producto propietario?"** (política de `R-CAT-01`): **Sí** = MIT, BSD, Apache-2.0, ISC, PSF, PostgreSQL. **Con condiciones** = LGPL usada como biblioteca sin modificar; MPL-2.0; EPL/EDL dual; TSL; imágenes que empaquetan binarios de terceros con términos propios. **NO** = GPL, AGPL, SSPL, RSAL, BSL (Business Source), EUPL, FSL, sin licencia o licencias de modelo con límites. **NO significa que no se puede incorporar, enlazar ni modificar dentro del código propietario.** No anula por sí solo un uso actual como **servicio aparte sin modificar** (PostGIS, Grafana), que ya está documentado en `[AQUALITY] THIRD_PARTY_NOTICES.md:28-39` y requiere revisión legal (ver hallazgos).

## G-VER-03 Tabla resumen

Todas las nuevas y las actuales principales. El detalle completo (135 filas) está en `G-VER-04` a `G-VER-13` y en [`versiones.yaml`](versiones.yaml).

| Componente | Estado | Área | Versión | Licencia | ¿Apta? | Py 3.14 | Fuente |
|---|---|---|---|---|---|---|---|
| `fastapi` | actual | base | `0.165.1` | MIT | Sí | Sí | PyPI |
| `pydantic` | actual | base | `2.14.4` | MIT | Sí | Sí | PyPI |
| `sqlalchemy` | actual | base | `2.1.9` | MIT | Sí | Sí | PyPI |
| `psycopg` | actual | base | `3.3.9` | LGPL-3.0-only | Con condiciones | Sí | PyPI |
| `celery` | actual | base | `5.7.0` | BSD-3-Clause | Sí | Sí | PyPI |
| `redis` | actual | base | `8.2.0` | MIT | Sí | Sí | PyPI |
| `certifi` | actual | base | `2026.11.20` | MPL-2.0 | Con condiciones | Sí | PyPI |
| `pandas` | actual | base | `2.3.3` | BSD-3-Clause | Sí | Sí | PyPI |
| `numpy` | actual | base | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | Sí | Sí | PyPI |
| `scipy` | actual | base | `1.18.1` | BSD-3-Clause | Sí | Sí | PyPI |
| `wntr` | actual | base | `1.5.0` | BSD-3-Clause | Sí | Sí | PyPI |
| `six` | actual | base | `1.17.0` | MIT | Sí | Sí | PyPI |
| `torch` | actual | base | `2.15.0+cpu` | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clau | Sí | No verif. | PyPI |
| `next` | actual | base | `16.2.6` | MIT | Sí | — | npm |
| `react` | actual | base | `19.2.4` | MIT | Sí | — | npm |
| `maplibre-gl` | actual | base | `5.24.0` | BSD-3-Clause | Sí | — | npm |
| `@tanstack/react-query` | actual | base | `5.100.14` | MIT | Sí | — | npm |
| `zustand` | actual | base | `5.0.14` | MIT | Sí | — | npm |
| `sharp` | actual | base | `0.34.5` | Apache-2.0 | Con condiciones | — | npm |
| `vitest` | actual | base | `3.2.7` | MIT | Sí | — | npm |
| `@playwright/test` | actual | base | `1.60.0` | Apache-2.0 | Sí | — | npm |
| `typescript` | actual | base | `5.9.3` | Apache-2.0 | Sí | — | npm |
| `typescript` | actual | base | `6.0.3` | Apache-2.0 | Sí | — | npm |
| `postgis/postgis` | actual | base | `18-3.6` | PostgreSQL AND GPL-2.0-or-later | **NO** | — | Registro de contenedores |
| `valkey/valkey` | actual | base | `9.0.8-alpine` | BSD-3-Clause | Sí | — | Registro de contenedores |
| `grafana/grafana` | actual | base | `12.4.16` | AGPL-3.0-only | **NO** | — | Registro de contenedores |
| `ghcr.io/maplibre/martin` | actual | base | `1.16.1` | MIT OR Apache-2.0 | Sí | — | Registro de contenedores |
| `chrislusf/seaweedfs` | actual | base | `4.56` | Apache-2.0 | Sí | — | Registro de contenedores |
| `caddy` | actual | base | `2.11.9-alpine` | Apache-2.0 | Sí | — | Registro de contenedores |
| `louislam/uptime-kuma` | actual | base | `2.5.13` | MIT | Sí | — | Registro de contenedores |
| `python` | actual | base | `3.14-slim-trixie` | PSF-2.0 | Sí | — | Registro de contenedores |
| `node` | actual | base | `24.23.0-alpine` | MIT | Sí | — | Registro de contenedores |
| `mcr.microsoft.com/playwright` | actual | base | `v1.60.0-noble` | Apache-2.0 | Sí | — | Registro de contenedores |
| `redis` | actual | base | `7.4.12-alpine` | RSALv2 OR SSPL-1.0 | **NO** | — | Registro de contenedores |
| `mcp` | nueva | MCP | `2.3.0` | MIT | Sí | Sí | PyPI |
| `Especificación MCP` | nueva | MCP | `2026-07-28` | Apache-2.0 | Sí | — | Especificación |
| `fastmcp` | nueva | MCP | `4.2.9` | Apache-2.0 | Sí | Sí | PyPI |
| `pydantic-ai-slim[openai,mcp]` | nueva | ORQ | `2.81.0` | MIT | Sí | Sí | PyPI |
| `pydantic-ai` | nueva | ORQ | `2.81.0` | MIT | Sí | Sí | PyPI |
| `openai` | nueva | ORQ | `3.68.0` | Apache-2.0 | Sí | Sí | PyPI |
| `langgraph` | nueva | ORQ | `1.3.3` | MIT | Sí | Sí | PyPI |
| `inspect-ai` | nueva | EVA | `0.3.297` | MIT | Sí | Sí | PyPI |
| `presidio-analyzer` | nueva | SEU | `2.2.366` | MIT | Con condiciones | Sí | PyPI |
| `presidio-anonymizer` | nueva | SEU | `2.2.366` | MIT | Con condiciones | Sí | PyPI |
| `spacy` | nueva | SEU | `3.8.21` | MIT | Sí | Sí | PyPI |
| `Modelo de spaCy en español (es_core_news_sm / _md / _lg; es_dep_news_trf)` | nueva | SEU | `3.8.0` | GPL-3.0 | **NO** | Sí | PyPI |
| `stanza` | nueva | SEU | `1.15.1` | Apache-2.0 | Con condiciones | No verif. | PyPI |
| `statsforecast` | nueva | ANA | `2.1.1` | Apache-2.0 | Sí | Sí | PyPI |
| `mlforecast` | nueva | ANA | `1.1.0` | Apache-2.0 | Sí | Sí | PyPI |
| `utilsforecast` | nueva | ANA | `0.2.17` | Apache-2.0 | Sí | Sí | PyPI |
| `coreforecast` | nueva | ANA | `0.0.20` | Apache-2.0 | Sí | Sí | PyPI |
| `lightgbm` | nueva | ANA | `4.7.0` | MIT | Sí | Sí | PyPI |
| `scikit-learn` | nueva | ANA | `1.10.0` | BSD-3-Clause | Sí | Sí | PyPI |
| `epanet-plus` | nueva | ANA | `0.3.3` | MIT | Sí | Sí | PyPI |
| `asyncua` | nueva | ING | `2.2.0` | LGPL-3.0-or-later | Con condiciones | Sí | PyPI |
| `aiomqtt` | nueva | ING | `2.5.1` | BSD-3-Clause | Sí | Sí | PyPI |
| `paho-mqtt` | nueva | ING | `2.2.0` | EPL-2.0 OR BSD-3-Clause | Con condiciones | Sí | PyPI |
| `pymodbus` | nueva | ING | `3.16.3` | BSD-3-Clause | Sí | Sí | PyPI |
| `pyomo` | nueva | ANA | `6.11.0` | BSD-3-Clause | Sí | Sí | PyPI |
| `highspy` | nueva | ANA | `1.16.1` | MIT | Sí | Sí | PyPI |
| `ortools` | nueva | ANA | `9.15.6755` | Apache-2.0 | Sí | Sí | PyPI |
| `pymoo` | nueva | ANA | `0.6.2` | Apache-2.0 | Sí | Sí | PyPI |
| `chama` | nueva | ANA | `0.3.0` | BSD-3-Clause | Sí | Sí | PyPI |
| `epyt-flow` | nueva | ANA | `0.17.5` | MIT | Sí | Sí | PyPI |
| `vllm` | nueva | MOD | `0.35.0` | Apache-2.0 | Sí | No verif. | PyPI |
| `eclipse-mosquitto` | nueva | ING | `2.0.23` | EPL-2.0 OR BSD-3-Clause | Con condiciones | — | Registro de contenedores |
| `telegraf` | nueva | ING | `1.40.4-alpine` | MIT | Sí | — | Registro de contenedores |
| `timescale/timescaledb-ha` | nueva | SER | `pg18.7-ts2.32.3 (= pg18` | Apache-2.0 AND LicenseRef-Timescale | Con condiciones | — | Registro de contenedores |
| `timescaledb (extensión)` | nueva | SER | `2.32.3` | Apache-2.0 | Con condiciones | — | Extensión PostgreSQL |
| `pg_partman (extensión)` | nueva | SER | `5.5.1` | PostgreSQL | Sí | — | Extensión PostgreSQL |
| `ollama/ollama` | nueva | MOD | `0.40.22` | MIT | Con condiciones | — | Registro de contenedores |
| `ghcr.io/ggml-org/llama.cpp` | nueva | MOD | `server-b13209` | MIT | Sí | — | Registro de contenedores |
| `vllm/vllm-openai` | nueva | MOD | `v0.35.0` | Apache-2.0 | Sí | — | Registro de contenedores |

## G-VER-04 Actuales — Python, imagen `api` (`requirements-api.lock`)

`[AQUALITY] requirements-api.lock` (83 paquetes) instalado completo con `uv pip install --require-hashes --no-deps -r requirements-api.lock` en Python 3.14.6: instala, importa (`import wntr.sim.aml, pandas, numpy` → `wntr 1.5.0 pandas 2.3.3 numpy 2.5.5`), pesa **544 MB** [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt). Licencias de los 83 paquetes en la misma evidencia. La única licencia no permisiva enlazada es LGPL (`psycopg`) y MPL-2.0 (`certifi`), ya declaradas en `[AQUALITY] THIRD_PARTY_NOTICES.md:16-20`.

| Paquete | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Publicada | Fijada en `[AQUALITY]` | Evidencia |
|---|---|---|---|---|---|---|---|
| `fastapi` | `0.165.1` | MIT | Sí | Sí | 2026-12-03 | `requirements-api.lock:552 (origen: requirements-core.txt:32)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `uvicorn` | `0.55.0` | BSD-3-Clause | Sí | Sí | 2026-11-28 | `requirements-api.lock:2043 (origen: requirements-core.txt:33)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `starlette` | `1.10.0` | BSD-3-Clause | Sí | Sí | 2026-10-24 | `requirements-api.lock:1948 (origen: transitiva de fastapi)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pydantic` | `2.14.4` | MIT | Sí | Sí | 2026-11-19 | `requirements-api.lock:1460 (origen: requirements-core.txt:28)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pydantic-core` | `2.50.5` | MIT | Sí | Sí | 2026-11-19 | `requirements-api.lock:1467 (origen: transitiva de pydantic)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pydantic-settings` | `2.16.4` | MIT | Sí | Sí | 2026-12-03 | `requirements-api.lock:1609 (origen: requirements-core.txt:29)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `sqlalchemy` | `2.1.9` | MIT | Sí | Sí | 2026-11-16 | `requirements-api.lock:1872 (origen: requirements-core.txt:16)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `psycopg` | `3.3.9` | LGPL-3.0-only | Con condiciones: LGPL: usar como biblioteca sin modificar, reemplazable sin recompilar; ya documentado en THIRD_PARTY_NOTICES.md:16-18 | Sí | 2026-11-12 | `requirements-api.lock:1384 (origen: requirements-core.txt:15)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `psycopg-binary` | `3.3.9` | LGPL-3.0-only | Con condiciones: Igual que psycopg (binario precompilado de la misma biblioteca) | Sí | 2026-11-12 | `requirements-api.lock:1388 (origen: requirements-core.txt:15 (extra binary))` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `alembic` | `1.20.1` | MIT | Sí | Sí | 2026-10-22 | `requirements-api.lock:3 (origen: requirements-core.txt:18)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `celery` | `5.7.0` | BSD-3-Clause | Sí | Sí | 2026-11-05 | `requirements-api.lock:100 (origen: requirements-core.txt:39)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `kombu` | `5.7.0` | BSD-3-Clause | Sí | Sí | 2026-11-03 | `requirements-api.lock:914 (origen: transitiva de celery)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `redis` | `8.2.0` | MIT | Sí: Es el cliente Python (MIT); no confundir con el servidor Redis 7.4+ (RSALv2/SSPLv1) | Sí | 2026-11-23 | `requirements-api.lock:1782 (origen: requirements-core.txt:42)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `flower` | `2.2.0` | BSD-3-Clause | Sí: Metadatos dicen 'BSD' + clasificador BSD License | Sí | 2026-09-22 | `requirements-api.lock:556 (origen: requirements-core.txt:41)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `boto3` | `1.44.19` | Apache-2.0 | Sí | Sí | 2026-12-04 | `requirements-api.lock:90 (origen: requirements-core.txt:46)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `azure-storage-blob` | `12.31.1` | MIT | Sí | Sí | 2026-10-29 | `requirements-api.lock:36 (origen: requirements-core.txt:47)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `azure-identity` | `1.27.1` | MIT | Sí | Sí | 2026-12-01 | `requirements-api.lock:32 (origen: requirements-core.txt:48)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pyjwt` | `2.15.1` | MIT | Sí | Sí | 2026-09-28 | `requirements-api.lock:1613 (origen: requirements-core.txt:52)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `bcrypt` | `5.1.0` | Apache-2.0 | Sí | Sí | 2026-12-01 | `requirements-api.lock:40 (origen: requirements-core.txt:53)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `cryptography` | `50.0.2` | Apache-2.0 OR BSD-3-Clause | Sí | Sí | 2026-09-30 | `requirements-api.lock:483 (origen: transitiva (azure-identity, msal, pyjwt))` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `structlog` | `26.1.0` | MIT OR Apache-2.0 | Sí | Sí | 2026-06-06 | `requirements-api.lock:1952 (origen: requirements-core.txt:56)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `requests` | `2.34.2` | Apache-2.0 | Sí | Sí | 2026-05-14 | `requirements-api.lock:1792 (origen: requirements-core.txt:58)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `python-multipart` | `0.0.34` | Apache-2.0 | Sí | Sí | 2026-11-16 | `requirements-api.lock:1695 (origen: requirements-core.txt:35)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `python-dotenv` | `1.2.4` | BSD-3-Clause | Sí | Sí | 2026-10-01 | `requirements-api.lock:1688 (origen: requirements-core.txt:27)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `certifi` | `2026.11.20` | MPL-2.0 | Con condiciones: MPL-2.0: copyleft por archivo; solo obliga si se modifican sus archivos (THIRD_PARTY_NOTICES.md:19-20) | Sí | 2026-11-20 | `requirements-api.lock:106 (origen: transitiva de requests)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pandas` | `2.3.3` | BSD-3-Clause | Sí: Versión estable más reciente: 3.1.2 (2026-11-30); el repo se queda en 2.3.x a propósito (requirements-core.txt:20-21) y statsforecast 2.1.1 exige pandas<3 | Sí | 2025-09-29 | `requirements-api.lock:1230 (origen: requirements-core.txt:23)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `numpy` | `2.5.5` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | Sí | Sí | 2026-11-15 | `requirements-api.lock:1146 (origen: requirements-core.txt:24)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `scipy` | `1.18.1` | BSD-3-Clause | Sí: Metadatos: texto de licencia BSD + clasificador 'BSD License' | Sí | 2026-08-21 | `requirements-api.lock:1803 (origen: transitiva de wntr)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `matplotlib` | `3.11.2` | LicenseRef-Matplotlib (basada en PSF) | Sí: Licencia propia de matplotlib, permisiva, derivada de la PSF | Sí | 2026-09-11 | `requirements-api.lock:1075 (origen: transitiva de wntr)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `networkx` | `3.7` | BSD-3-Clause | Sí | Sí | 2026-09-21 | `requirements-api.lock:1140 (origen: requirements-sim.txt:17)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pyproj` | `3.8.0` | MIT | Sí | Sí | 2026-09-05 | `requirements-api.lock:1623 (origen: requirements-sim.txt:18)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `reportlab` | `5.1.3` | BSD-3-Clause | Sí: Metadatos: 'BSD license (see license.txt)' | Sí | 2026-12-01 | `requirements-api.lock:1788 (origen: requirements-sim.txt:21)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `wntr` | `1.5.0` | BSD-3-Clause | Sí: Revised BSD. PyPI solo publica sdist: se compila en la imagen (Dockerfile.prod:23-24). Importa 'six' sin declararlo | Sí | 2026-07-01 | `requirements-api.lock:2339 (origen: requirements-sim.txt:12)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `six` | `1.17.0` | MIT | Sí: Declarado a mano porque wntr lo importa sin declararlo (ver 04_wntr_sin_six) | Sí | 2024-12-04 | `requirements-api.lock:1866 (origen: requirements-sim.txt:14)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pillow` | `13.0.0` | MIT-CMU | Sí | Sí | 2026-10-16 | `requirements-api.lock:1289 (origen: transitiva de matplotlib/reportlab)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `prometheus-client` | `0.26.0` | Apache-2.0 AND BSD-2-Clause | Sí | Sí | 2026-07-24 | `requirements-api.lock:1376 (origen: transitiva de flower)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `opentelemetry-api` | `1.45.3` | Apache-2.0 | Sí | Sí | 2026-12-01 | `requirements-api.lock:1220 (origen: transitiva)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `uvloop` | `0.23.0` | MIT OR Apache-2.0 | Sí | Sí | 2026-10-01 | `requirements-api.lock:2047 (origen: transitiva de uvicorn[standard])` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |
| `pyyaml` | `6.0.4` | MIT | Sí | Sí | 2026-11-20 | `requirements-api.lock:1705 (origen: transitiva (uvicorn[standard]); directa en requirements-dev.txt:11)` | [EJECUTADO](evidencia/versiones/03_actuales_api_lock_py314.out.txt) |

## G-VER-05 Actuales — Python, worker ML y desarrollo

PyTorch, `neuralforecast`, `ray` y `pytorch-lightning` no se reinstalaron (el brief prohíbe instalar PyTorch completo): su fila es `[DOC]` de PyPI JSON. `stumpy`, `utilsforecast`, `scikit-learn` y `numba` sí [EJECUTADO](evidencia/versiones/08_actuales_ml_sin_torch.out.txt); las herramientas de desarrollo también [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt).

| Paquete | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Publicada | Fijada en `[AQUALITY]` | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `torch` | `2.15.0+cpu` | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | Sí: BSL-1.0 aquí es Boost Software License (permisiva), no Business Source License | No verif. | 2026-10-28 | `requirements-worker-ml.lock:3289 (origen: requirements-ml.txt:9)` | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | No instalado en este spike (PyTorch excluido por recursos); PyPI publica rueda cp314. Licencia de PyPI JSON |
| `neuralforecast` | `3.4.0` | Apache-2.0 | Sí | No verif. | 2026-11-24 | `requirements-worker-ml.lock:1903 (origen: requirements-ml.txt:10)` | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | No instalado en este spike (PyTorch excluido por recursos); PyPI publica rueda cp314. Licencia de PyPI JSON |
| `stumpy` | `1.14.1` | BSD-3-Clause | Sí | Sí | 2026-02-08 | `requirements-worker-ml.lock:3260 (origen: requirements-ml.txt:11)` | [EJECUTADO](evidencia/versiones/08_actuales_ml_sin_torch.out.txt) | Instalado e importado en Python 3.14.6 (versión fijada, resolución libre de transitivas) |
| `utilsforecast` | `0.2.17` | Apache-2.0 | Sí | Sí | 2026-10-05 | `requirements-worker-ml.lock:3429 (origen: requirements-ml.txt:12)` | [EJECUTADO](evidencia/versiones/08_actuales_ml_sin_torch.out.txt) | Instalado e importado en Python 3.14.6 (versión fijada, resolución libre de transitivas) |
| `scikit-learn` | `1.9.1` | BSD-3-Clause | Sí: Estable más reciente: 1.10.0 (2026-12-09) | Sí | 2026-09-10 | `requirements-worker-ml.lock:3046 (origen: requirements-ml.txt:13)` | [EJECUTADO](evidencia/versiones/08_actuales_ml_sin_torch.out.txt) | Instalado e importado en Python 3.14.6 (versión fijada, resolución libre de transitivas) |
| `numba` | `0.68.1` | BSD-2-Clause | Sí: Metadatos: 'BSD' + clasificador BSD License | Sí | 2026-10-27 | `requirements-worker-ml.lock:1907 (origen: transitiva de stumpy)` | [EJECUTADO](evidencia/versiones/08_actuales_ml_sin_torch.out.txt) | Instalado e importado en Python 3.14.6 (versión fijada, resolución libre de transitivas) |
| `ray` | `2.60.1` | Apache-2.0 | Sí | No verif. | 2026-11-23 | `requirements-worker-ml.lock:2843 (origen: transitiva de neuralforecast)` | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | No instalado en este spike (PyTorch excluido por recursos); PyPI publica rueda cp314. Licencia de PyPI JSON |
| `pytorch-lightning` | `2.6.6` | Apache-2.0 | Sí | No verif. | 2026-09-10 | `requirements-worker-ml.lock:2750 (origen: transitiva de neuralforecast)` | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | No instalado en este spike (PyTorch excluido por recursos); PyPI publica rueda cp314. Licencia de PyPI JSON |
| `pytest` | `9.2.0` | MIT | Sí | Sí | 2026-10-27 | `requirements-dev.lock:3197 (origen: requirements-dev.txt:7)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |
| `pytest-cov` | `7.1.0` | MIT | Sí | Sí | 2026-03-21 | `requirements-dev.lock:3203 (origen: requirements-dev.txt:8)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |
| `httpx` | `0.29.0` | BSD-3-Clause | Sí | Sí | 2026-11-26 | `requirements-dev.lock:1390 (origen: requirements-dev.txt:9)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |
| `ruff` | `0.17.6` | MIT | Sí | Sí | 2026-11-19 | `requirements-dev.lock:3514 (origen: requirements-dev.txt:13)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |
| `mypy` | `2.4.1` | MIT | Sí | Sí | 2026-10-28 | `requirements-dev.lock:2259 (origen: requirements-dev.txt:14)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |
| `pre-commit` | `4.7.0` | MIT | Sí | Sí | 2026-10-12 | `requirements-dev.lock:2657 (origen: requirements-dev.txt:15)` | [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | Solo CI y desarrollo; no va en imágenes de producción |

## G-VER-06 Actuales — npm (`frontend/aquality-web` y `frontend/aquality-landing`)

Versiones resueltas en `package-lock.json` (lockfileVersion 3; 977 paquetes en la web y 207 en la landing). Licencias de todo el árbol: solo aparecen como no permisivas `@img/sharp-libvips-*` (LGPL-3.0-or-later, producción, vía `sharp` opcional de `next`), `lightningcss` y `axe-core` (MPL-2.0, desarrollo en la web; producción en la landing) y un paquete sin campo de licencia (`@mapbox/jsonlint-lines-primitives` 2.0.2) [EJECUTADO](evidencia/versiones/02_npm_lock_licencias.out.txt). Ninguna GPL/AGPL. Node 24 no se ejecutó (Node local 22.23.5); `engines.node` del repo pide `>=24 <25` (`[AQUALITY] frontend/aquality-web/package.json:57`) y el CI usa Node 24 (`[AQUALITY] .github/workflows/ci.yml:79`).

| Paquete | Versión resuelta | Licencia (SPDX) | ¿Apta propietario? | Node 24 | Publicada | Fijada en `[AQUALITY]` | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `next` | `16.2.6` | MIT | Sí | No verif. | 2026-05-07 | `frontend/aquality-web/package.json:30; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Fijado exacto en package.json; última 16.5.1; engines: node >=20.9.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `react` | `19.2.4` | MIT | Sí | No verif. | 2026-01-26 | `frontend/aquality-web/package.json:32; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Fijado exacto; la landing resuelve 19.2.7 (inconsistencia menor); engines: node >=0.10.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `react-dom` | `19.2.4` | MIT | Sí | No verif. | 2026-01-26 | `frontend/aquality-web/package.json:33; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `maplibre-gl` | `5.24.0` | BSD-3-Clause | Sí | No verif. | 2026-04-23 | `frontend/aquality-web/package.json:29; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Rango ^5.24.0; última 6.22.0 (mayor); engines: node >=16.14.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@tanstack/react-query` | `5.100.14` | MIT | Sí | No verif. | 2026-05-23 | `frontend/aquality-web/package.json:16; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@tanstack/react-table` | `8.21.3` | MIT | Sí | No verif. | 2025-04-14 | `frontend/aquality-web/package.json:17; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: node >=12. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@tanstack/react-virtual` | `3.13.26` | MIT | Sí | No verif. | 2026-05-25 | `frontend/aquality-web/package.json:18; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `zustand` | `5.0.14` | MIT | Sí | No verif. | 2026-05-28 | `frontend/aquality-web/package.json:38; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: node >=12.20.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `axios` | `1.16.1` | MIT | Sí | No verif. | 2026-05-13 | `frontend/aquality-web/package.json:20; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `echarts` | `6.1.0` | Apache-2.0 | Sí | No verif. | 2026-05-19 | `frontend/aquality-web/package.json:25; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `echarts-for-react` | `3.0.6` | MIT | Sí | No verif. | 2026-01-21 | `frontend/aquality-web/package.json:26; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `framer-motion` | `12.40.0` | MIT | Sí | No verif. | 2026-05-21 | `frontend/aquality-web/package.json:27; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | La landing resuelve 12.42.2; engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@base-ui/react` | `1.5.0` | MIT | Sí | No verif. | 2026-05-19 | `frontend/aquality-web/package.json:15; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: node >=14.0.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `shadcn` | `4.8.2` | MIT | Sí | No verif. | 2026-05-27 | `frontend/aquality-web/package.json:34; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `lucide-react` | `1.17.0` | ISC | Sí | No verif. | 2026-05-28 | `frontend/aquality-web/package.json:28; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `date-fns` | `4.3.0` | MIT | Sí | No verif. | 2026-05-22 | `frontend/aquality-web/package.json:24; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `tailwindcss` | `4.3.0` | MIT | Sí | No verif. | 2026-05-08 | `frontend/aquality-web/package.json:52; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | La landing resuelve 4.3.1; engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@types/maplibre-gl` | `1.13.2` | MIT | Sí | No verif. | 2021-07-08 | `frontend/aquality-web/package.json:19; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Tipos de la API 1.x de 2021; maplibre-gl 5 trae sus propios tipos: candidato a retirar (hallazgo); engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `sharp` | `0.34.5` | Apache-2.0 | Con condiciones: Arrastra @img/sharp-libvips-* 1.2.4 (LGPL-3.0-or-later), biblioteca dinámica sin modificar (THIRD_PARTY_NOTICES.md:21-22) | No verif. | 2025-11-06 | `transitiva opcional de next; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: node ^18.17.0 \|\| ^20.3.0 \|\| >=21.0.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `vitest` | `3.2.7` | MIT | Sí | No verif. | 2026-07-06 | `frontend/aquality-web/package.json:54; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Desarrollo; última 5.1.2; engines: node ^18 \|\| ^20 \|\| >=22. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@vitest/coverage-v8` | `3.2.7` | MIT | Sí | No verif. | 2026-07-06 | `frontend/aquality-web/package.json:48; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Desarrollo; engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `@playwright/test` | `1.60.0` | Apache-2.0 | Sí | No verif. | 2026-05-11 | `frontend/aquality-web/package.json:41; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Desarrollo/E2E; la imagen E2E fija v1.60.0 (e2e/contenedor.sh:16); engines: node >=18. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `typescript` | `5.9.3` | Apache-2.0 | Sí | No verif. | 2025-09-30 | `frontend/aquality-web/package.json:53; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Rango ^5; la landing usa 6.0.3; engines: node >=14.17. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `eslint` | `9.39.4` | MIT | Sí | No verif. | 2026-03-06 | `frontend/aquality-web/package.json:49; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | npm la marca 'deprecated: This version is no longer supported' (hallazgo); la landing usa 10.5.0; engines: node ^18.18.0 \|\| ^20.9.0 \|\| >=21.1.0. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `eslint-config-next` | `16.2.6` | MIT | Sí | No verif. | 2026-05-07 | `frontend/aquality-web/package.json:50; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | engines: sin declarar. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `jsdom` | `26.1.0` | MIT | Sí | No verif. | 2025-04-13 | `frontend/aquality-web/package.json:51; versión resuelta en frontend/aquality-web/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Desarrollo; engines: node >=18. Node 24 no ejecutado aquí (la sesión tiene Node 22.23.5); el CI usa Node 24 (.github/workflows/ci.yml:79) |
| `react` | `19.2.7` | MIT | Sí | No verif. | 2026-06-01 | `frontend/aquality-landing/package.json:15; resuelta en frontend/aquality-landing/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Landing. engines: node >=0.10.0 |
| `vite` | `8.0.16` | MIT | Sí | No verif. | 2026-06-01 | `frontend/aquality-landing/package.json:31; resuelta en frontend/aquality-landing/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Landing. engines: node ^20.19.0 \|\| >=22.12.0 |
| `typescript` | `6.0.3` | Apache-2.0 | Sí | No verif. | 2026-04-16 | `frontend/aquality-landing/package.json:29; resuelta en frontend/aquality-landing/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Landing. engines: node >=14.17 |
| `eslint` | `10.5.0` | MIT | Sí | No verif. | 2026-06-12 | `frontend/aquality-landing/package.json:25; resuelta en frontend/aquality-landing/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Landing. engines: node ^20.19.0 \|\| ^22.13.0 \|\| >=24 |
| `@vitejs/plugin-react` | `6.0.2` | MIT | Sí | No verif. | 2026-05-14 | `frontend/aquality-landing/package.json:24; resuelta en frontend/aquality-landing/package-lock.json` | [DOC](evidencia/versiones/80_npm_registro.out.txt) | Landing. engines: node ^20.19.0 \|\| >=22.12.0 |

## G-VER-07 Actuales — imágenes de contenedor

Digests comparados con Docker Hub / `ghcr.io` / `mcr.microsoft.com` [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt), [EJECUTADO](evidencia/versiones/71_imagenes_ghcr_mcr.out.txt); versiones dentro de las imágenes descargadas con `docker run --rm` [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt); licencias en el tag [EJECUTADO](evidencia/versiones/75_licencias_raw_tags.out.txt).

| Imagen | Etiqueta@digest | Licencia | ¿Apta propietario? | Publicada (Docker Hub) | Fijada en `[AQUALITY]` | Evidencia | Notas |
|---|---|---|---|---|---|---|---|
| `postgis/postgis` | `18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4` | PostgreSQL AND GPL-2.0-or-later | **NO**: PostGIS es GPL-2.0-or-later: no se puede enlazar ni modificar dentro del código propietario. Su uso actual como servidor aparte sin modificar está documentado (THIRD_PARTY_NOTICES.md:33) y exige acompañar aviso y enlace al código fuente al distribuir la imagen; revisión legal recomendada | 2026-10-26 | `docker-compose.yml:9; docker-compose.prod.yml:128; .github/workflows/ci.yml:41 (sin digest)` | [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt) | Dentro: PostgreSQL 18.6, PostGIS 3.6.4 (paquetes PGDG). No trae pg_partman |
| `valkey/valkey` | `9.0.8-alpine@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976` | BSD-3-Clause | Sí | 2026-12-05 (fecha de la etiqueta republicada; la del digest fijado no se obtuvo) | `docker-compose.yml:41; docker-compose.prod.yml:169; .github/workflows/ci.yml:34 (sin digest)` | [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt) | valkey-server v=9.0.8. Docker Hub volvió a publicar la etiqueta el 2026-12-05 con otro digest (sha256:872ac731…); el compose sigue fijado al digest anterior |
| `grafana/grafana` | `12.4.16@sha256:982fa6bf18cc38280a30bf08c3b673486067d4805b25a9d4756688a689a993c7` | AGPL-3.0-only | **NO**: AGPL-3.0: no incorporable ni modificable en el producto propietario. Uso actual: programa aparte sin modificar y opcional (THIRD_PARTY_NOTICES.md:37); si se modifica o se ofrece por red a terceros aplican sus obligaciones | 2026-11-24 | `docker-compose.yml:352; docker-compose.prod.yml:518` | [DOC](evidencia/versiones/70_imagenes_hub.out.txt) | Digest de Docker Hub coincide con el fijado |
| `ghcr.io/maplibre/martin` | `1.16.1@sha256:59902019bf9038926ff0c71174237d6852e64c457830a6349abe7090be8818ca` | MIT OR Apache-2.0 | Sí | no_verificado | `docker-compose.yml:389; docker-compose.prod.yml:440` | [DOC](evidencia/versiones/71_imagenes_ghcr_mcr.out.txt) | Digest del índice en ghcr coincide con el fijado. Fecha y ejecución no verificadas: las capas de ghcr.io se sirven desde un host bloqueado en la sesión |
| `chrislusf/seaweedfs` | `4.56@sha256:01e431db4f26c46be5c9a038e52931e7a067066b4d1fa3cbf08f720481f8466d` | Apache-2.0 | Sí | 2026-11-30 | `docker-compose.prod.yml:193` | [DOC](evidencia/versiones/70_imagenes_hub.out.txt) | No aparece en la tabla de servicios de THIRD_PARTY_NOTICES.md (hallazgo) |
| `caddy` | `2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0` | Apache-2.0 | Sí | 2026-11-13 | `docker-compose.prod.yml:489` | [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt) | caddy version → v2.11.9 |
| `louislam/uptime-kuma` | `2.5.13@sha256:d4cc60d8f4f2b103425ae4206ddbb2f2cc8f01b3280c7b9f9b4f1a5dc9eb279e` | MIT | Sí | 2026-12-01 | `docker-compose.prod.yml:555` | [DOC](evidencia/versiones/70_imagenes_hub.out.txt) |  |
| `python` | `3.14-slim-trixie` | PSF-2.0 | Sí: Licencia de CPython; paquetes Debian con sus licencias | 2026-12-11 | `Dockerfile:7,21; Dockerfile.prod:25 (etiqueta sin digest)` | [EJECUTADO](evidencia/versiones/76_imagenes_base_python_node.out.txt) | Dentro hoy: Python 3.14.11 sobre Debian 13.8. La etiqueta flota (sin digest): cada build puede traer otro parche |
| `node` | `24.23.0-alpine` | MIT | Sí: Licencia de Node.js; paquetes Alpine con sus licencias | 2026-12-04 | `frontend/aquality-web/Dockerfile:3,14 (sin digest)` | [EJECUTADO](evidencia/versiones/76_imagenes_base_python_node.out.txt) | Dentro: node v24.23.0, npm 11.21.3, Alpine 3.25.0 |
| `node` | `24.23.0-trixie-slim` | MIT | Sí | 2026-12-01 | `frontend/aquality-web/Dockerfile.dev:3 (sin digest)` | [DOC](evidencia/versiones/70_imagenes_hub.out.txt) | Solo desarrollo |
| `mcr.microsoft.com/playwright` | `v1.60.0-noble@sha256:9bd26ad900bb5e0f4dee75839e957a89ae89c2b7ab1e76050e559790e946b948` | Apache-2.0 | Sí: Solo pruebas E2E; no se distribuye | 2026-05-11 | `frontend/aquality-web/e2e/contenedor.sh:16` | [DOC](evidencia/versiones/71_imagenes_ghcr_mcr.out.txt) | Digest del índice coincide; fecha = created de la config linux/amd64 |
| `redis` | `7.4.12-alpine` | RSALv2 OR SSPL-1.0 | **NO**: Redis 7.4+ es RSALv2/SSPLv1: no apto para empaquetar. Solo se usa en la matriz del CI para probar compatibilidad con Redis gestionado; no se distribuye (THIRD_PARTY_NOTICES.md:34) | 2026-11-12 | `.github/workflows/ci.yml:35` | [DOC](evidencia/versiones/75_licencias_raw_tags.out.txt) |  |

## G-VER-08 Nuevas — `MCP` y `ORQ`

Cumple `R-ARQ-02.01` (componentes `MCP`, `ORQ`) y `R-CAT-06`.

- `mcp==2.3.0` es la última estable (2026-10-02) y coincide con el roadmap. En v2 el import de v1 falla con un mensaje explícito: `No module named 'mcp.server.fastmcp'. This is mcp 2.x, where FastMCP was renamed to MCPServer (from mcp.server.mcpserver import MCPServer)` [EJECUTADO](evidencia/versiones/10_mcp.out.txt).
- Especificación vigente **2026-07-28**: `mcp-types 2.3.0` declara `LATEST_PROTOCOL_VERSION = 2026-07-28` y la rama `main` del repositorio de la especificación tiene `schema/2026-07-28/schema.ts` con la misma constante [EJECUTADO](evidencia/versiones/18_mcp_especificacion.out.txt).
- `pydantic-ai-slim[openai,mcp]==2.81.0`: el módulo `pydantic_ai.providers` incluye `ollama`, `vllm` y `openai_compatible`; el modelo `pydantic_ai.models.openai.OpenAIChatModel` importa sin red. El extra `openai` es el que sirve para Ollama, vLLM y `llama-server` (todos con API compatible OpenAI). En esta versión la integración MCP de PydanticAI se llama `MCPToolset` / `MCPToolsetClient` / `load_mcp_toolsets` (`__all__` del módulo `pydantic_ai.mcp`; no hay nombres `MCPServer*`) [EJECUTADO](evidencia/versiones/19_pydantic_ai_api_mcp.out.txt), [EJECUTADO](evidencia/versiones/12_pydantic_ai_slim_openai_mcp.out.txt). Usar `-slim`: el paquete `pydantic-ai` completo añade SDK de proveedores en la nube y `logfire` (149 paquetes al co-resolver) sin necesidad [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt).

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `mcp` | `2.3.0` | MIT | Sí | Sí | 39 MB / 27 | 2026-10-02 | [EJECUTADO](evidencia/versiones/10_mcp.out.txt) | Coincide con el roadmap. En v2 no existe mcp.server.fastmcp: la clase es MCPServer (from mcp.server.mcpserver import MCPServer). Cabe en requirements-api.lock sin mover versiones (05_compat) |
| `Especificación MCP` | `2026-07-28` | Apache-2.0 (contribuciones nuevas) / MIT (contribuciones sin reliciencia); documentación CC-BY-4.0 según el roadmap | Sí: Es una especificación que se implementa, no código que se incorpora | — | — | 2026-07-28 (identificador de versión) | [EJECUTADO](evidencia/versiones/18_mcp_especificacion.out.txt) | mcp-types 2.3.0 declara LATEST_PROTOCOL_VERSION = 2026-07-28 y DEFAULT_NEGOTIATED_VERSION = 2025-03-26 |
| `fastmcp` | `4.2.9` | Apache-2.0 | Sí | Sí | 70 MB / 60 | 2026-12-12 | [EJECUTADO](evidencia/versiones/11_fastmcp.out.txt) | Solo referencia (roadmap). Publicada el mismo día de la consulta: muy cambiante |

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `pydantic-ai-slim[openai,mcp]` | `2.81.0` | MIT | Sí | Sí | 130 MB / 59 | 2026-12-11 | [EJECUTADO](evidencia/versiones/12_pydantic_ai_slim_openai_mcp.out.txt) | Recomendado sobre pydantic-ai completo. El extra openai sirve para Ollama/vLLM/llama.cpp con API compatible OpenAI (proveedores ollama, vllm y openai_compatible presentes). Arrastra mcp 2.3.0, fastmcp-slim 4.2.5, openai 3.68.0, tiktoken 0.14.0. La API MCP del paquete es MCPToolset (no hay clases MCPServer*). Cabe en el lock api (05_compat) |
| `pydantic-ai` | `2.81.0` | MIT | Sí: No recomendado: arrastra SDK de varios proveedores en la nube y logfire (telemetría) que no se usan (R-PRI-04) | Sí | 181 MB / 93 | 2026-12-11 | [EJECUTADO](evidencia/versiones/13_pydantic_ai_completo.out.txt) | Paquete completo: 149 paquetes al co-resolver con el lock api (anthropic, google-genai, logfire, opentelemetry-sdk…) |
| `openai` | `3.68.0` | Apache-2.0 | Sí | Sí | — | 2026-12-12 | [EJECUTADO](evidencia/versiones/12_pydantic_ai_slim_openai_mcp.out.txt) | Transitiva de pydantic-ai-slim[openai]; cliente HTTP genérico, no implica usar la nube |
| `langgraph` | `1.3.3` | MIT | Sí | Sí | 68 MB / 37 | 2026-12-12 | [EJECUTADO](evidencia/versiones/14_langgraph.out.txt) | Alternativa (solo versión/licencia). Arrastra langsmith (cliente de servicio en la nube) |

## G-VER-09 Nuevas — `EVA` y `SEU`

Cumple `R-ARQ-02.01` (componentes `EVA`, `SEU`), `R-PRI-03`.

- `inspect-ai==0.3.297` instala e importa en 3.14 [EJECUTADO](evidencia/versiones/15_inspect_ai.out.txt), **pero no se puede añadir a `requirements-api.lock`**: `inspect-ai>=0.3.297 depends on aiobotocore>=2.18.0 and boto3==1.44.19 depends on botocore==1.44.19 … your requirements are unsatisfiable` [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt). Va en un bloqueo aparte solo para CI (`G-VER-15`).
- `presidio-analyzer==2.2.366` exige `numpy>=1.19.0,<2.5.0`; el bloqueo fija `numpy==2.5.5`: **no cabe en la imagen `api`** sin bajar numpy [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt).
- **Modelos de spaCy en español: GPL-3.0.** `compatibility.json` de `explosion/spacy-models` lista para spaCy 3.8 los modelos españoles pequeño, mediano, grande y transformer, todos en 3.8.0, y sus `meta.json` dicen `'license': 'GNU GPL 3.0'`, con fuente de entrenamiento `UD Spanish AnCora v2.8` (GPL 3.0) [EJECUTADO](evidencia/versiones/60_spacy_modelos_es_licencia.out.txt). El modelo pequeño instalado en 3.14 reporta `Metadata License: GNU GPL 3.0` y `meta.license: GNU GPL 3.0`; además el generador de avisos del repo lo rechazaría (`[AQUALITY] scripts/generar_avisos_terceros.py:55`, la expresión marca `'GNU GPL 3.0' → copyleft fuerte`) [EJECUTADO](evidencia/versiones/61_spacy_modelo_es_sm_instalado.out.txt). Conclusión: **no se empaquetan**. `spacy` en sí es MIT y `spacy.blank('es')` tokeniza sin modelo [EJECUTADO](evidencia/versiones/17_spacy.out.txt). El roadmap ya define `SEU` como "código propio con pruebas" (`R-ARQ-02.01`), lo que es coherente con este hallazgo.
- `stanza==1.15.1` (Apache-2.0) no se instaló: exige `torch>=1.13.0` y descarga modelos de `huggingface.co` (bloqueado); la licencia de sus modelos españoles queda `[NO VERIFICADO]` [DOC](evidencia/versiones/06_pypi_metadatos.out.txt).

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `inspect-ai` | `0.3.297` | MIT | Sí | Sí | 255 MB / 78 | 2026-12-09 | [EJECUTADO](evidencia/versiones/15_inspect_ai.out.txt) | NO cabe en requirements-api.lock: exige aiobotocore → botocore 1.43.x, incompatible con boto3==1.44.19 (05_compat). Debe ir en un lock propio de evaluación (G-VER-15). Arrastra tiktoken, textual, debugpy |

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `presidio-analyzer` | `2.2.366` | MIT | Con condiciones: Licencia MIT, pero (1) exige numpy<2.5.0 y el lock fija numpy 2.5.5 (no cabe en requirements-api.lock); (2) el reconocimiento de nombres en español con spaCy requiere un modelo español, y los de spaCy son GPL-3.0 | Sí | 233 MB / 55 | 2026-10-27 | [EJECUTADO](evidencia/versiones/16_presidio.out.txt) | El roadmap define SEU como 'código propio con pruebas'; Presidio es solo candidato. requires_python <3.15. URL de proyecto declarada en PyPI: github.com/data-privacy-stack/presidio |
| `presidio-anonymizer` | `2.2.366` | MIT | Con condiciones: Mismas condiciones que presidio-analyzer (se instalan juntos) | Sí | — | 2026-10-27 | [EJECUTADO](evidencia/versiones/16_presidio.out.txt) |  |
| `spacy` | `3.8.21` | MIT | Sí: El paquete es MIT; los modelos en español NO (ver fila siguiente) | Sí | 179 MB / 44 | 2026-12-09 | [EJECUTADO](evidencia/versiones/17_spacy.out.txt) | Rueda cp314. spacy.blank('es') funciona sin modelo (solo tokenizador). Cabe en el lock api (05_compat) |
| `Modelo de spaCy en español (es_core_news_sm / _md / _lg; es_dep_news_trf)` | `3.8.0` | GPL-3.0 (meta.json: 'GNU GPL 3.0'; fuente de entrenamiento UD Spanish AnCora v2.8 GPL-3.0) | **NO**: GPL-3.0 en los cuatro modelos españoles compatibles con spaCy 3.8 (sm, md, lg y trf). No se empaqueta ni se distribuye con el producto. Además el generador de avisos del repo falla al ver 'GPL' (scripts/generar_avisos_terceros.py:55) | Sí | — / 0 | no_verificado | [EJECUTADO](evidencia/versiones/60_spacy_modelos_es_licencia.out.txt) | Rueda de 13 MB del modelo pequeño instalada e importada en 3.14 (61_spacy_modelo_es_sm_instalado) y luego desinstalada; metadatos instalados: License 'GNU GPL 3.0'. Fecha de publicación de la release no verificada (la API de GitHub no está disponible en la sesión) |
| `stanza` | `1.15.1` | Apache-2.0 | Con condiciones: Código Apache-2.0, pero exige torch y descarga sus modelos desde huggingface.co (bloqueado aquí); licencia de los modelos españoles no verificada | No verif. | — / 12 | 2026-11-14 | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | [DOC] solo: no se instaló porque arrastra PyTorch (12 dependencias núcleo, entre ellas torch>=1.13.0 y huggingface-hub) |

## G-VER-10 Nuevas — `ANA` (analítica no generativa) y optimización

Cumple `R-ARQ-02.01` (componente `ANA`), `R-CAT-02`, `R-CAT-03`, `R-CAT-04`.

- `statsforecast==2.1.1`, `mlforecast==1.1.0` + `lightgbm==4.7.0`, `epanet-plus==0.3.3` y `scikit-learn` (1.9.1 o 1.10.0) **caben en `requirements-api.lock` sin mover ninguna versión**, también todos juntos con `mcp` y `pydantic-ai-slim` (146 paquetes) [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt).
- `statsforecast 2.1.1` declara `pandas<3.0.0`: es compatible con el `pandas 2.3.3` fijado y es una razón más para no pasar a pandas 3.x (`[AQUALITY] requirements-core.txt:20-23`) [DOC](evidencia/versiones/06_pypi_metadatos.out.txt).
- `numpy`/`scipy`/`pandas` resueltos al co-instalar: los del bloqueo (`2.5.5` / `1.18.1` / `2.3.3`).
- Pyomo, HiGHS, OR-Tools, pymoo, Chama y EPyT-Flow: instalan en 3.14, pero ninguna etapa E0–E6 los necesita; se tratan como **I+D** fuera de las imágenes (roadmap `R-CAT-03`, `R-CAT-04`).

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `statsforecast` | `2.1.1` | Apache-2.0 | Sí | Sí | 477 MB / 25 | 2026-07-16 | [EJECUTADO](evidencia/versiones/20_statsforecast.out.txt) | Exige pandas<3.0.0 (compatible con el pandas 2.3.3 fijado). Arrastra statsmodels 0.15.0, pyarrow 26.0.1, fugue. Ya no depende de numba. Cabe en el lock api |
| `mlforecast` | `1.1.0` | Apache-2.0 | Sí | Sí | 323 MB / 25 | 2026-07-10 | [EJECUTADO](evidencia/versiones/21_mlforecast_lightgbm.out.txt) | Medido junto con lightgbm 4.7.0. Arrastra optuna 5.1.0 y scikit-learn. Cabe en el lock api |
| `utilsforecast` | `0.2.17` | Apache-2.0 | Sí | Sí | — | 2026-10-05 | [EJECUTADO](evidencia/versiones/21_mlforecast_lightgbm.out.txt) | Ya fijada en requirements-worker-ml.lock:3429; transitiva de statsforecast y mlforecast |
| `coreforecast` | `0.0.20` | Apache-2.0 | Sí | Sí | — | 2026-11-03 | [EJECUTADO](evidencia/versiones/20_statsforecast.out.txt) | Transitiva (rueda cp314); versión 0.0.x |
| `lightgbm` | `4.7.0` | MIT | Sí | Sí | — | 2026-07-18 | [EJECUTADO](evidencia/versiones/21_mlforecast_lightgbm.out.txt) | Rueda py3-none-manylinux (binario sin ABI de CPython) |
| `scikit-learn` | `1.10.0` | BSD-3-Clause | Sí | Sí | 213 MB / 6 | 2026-12-09 | [EJECUTADO](evidencia/versiones/22_scikit_learn.out.txt) | Estable más reciente; el repo fija 1.9.1 en el lock ML. Ambas caben en el lock api |
| `epanet-plus` | `0.3.3` | MIT | Sí | Sí | 110 MB / 3 | 2026-11-27 | [EJECUTADO](evidencia/versiones/23_epanet_plus.out.txt) | EPANET 2.3 + MSX. Rueda cp314. Arrastra sympy y mpmath. Cabe en el lock api |
| `pyomo` | `6.11.0` | BSD-3-Clause | Sí | Sí | 97 MB / 2 | 2026-11-19 | [EJECUTADO](evidencia/versiones/40_pyomo_highspy.out.txt) | Optimización: fuera de las etapas E0–E6 del asistente; marcar como I+D hasta que una etapa lo pida. Medido con highspy 1.16.1; SolverFactory('appsi_highs').available() = True |
| `highspy` | `1.16.1` | MIT | Sí | Sí | — | 2026-12-02 | [EJECUTADO](evidencia/versiones/40_pyomo_highspy.out.txt) | Solver HiGHS (MIP/LP) para Pyomo y Chama |
| `ortools` | `9.15.6755` | Apache-2.0 | Sí | Sí | 196 MB / 8 | 2026-01-14 | [EJECUTADO](evidencia/versiones/41_ortools.out.txt) | I+D (alternativa a Pyomo). Arrastra protobuf 6.33.6; en resolución libre trae pandas 3.1.2, con el lock api cabe con pandas 2.3.3 |
| `pymoo` | `0.6.2` | Apache-2.0 | Sí | Sí | 288 MB / 23 | 2026-06-28 | [EJECUTADO](evidencia/versiones/42_pymoo.out.txt) | I+D. Arrastra matplotlib, autograd, cma |
| `chama` | `0.3.0` | BSD-3-Clause | Sí: Poco mantenimiento (última versión 2023-11-27); usar en worker aislado | Sí | 277 MB / 6 | 2023-11-27 | [EJECUTADO](evidencia/versiones/43_chama.out.txt) | I+D. Puro Python; importa en 3.14. No declara wntr como dependencia |
| `epyt-flow` | `0.17.5` | MIT | Sí: Solo I+D en entorno separado (roadmap); descarga datos de un host externo | Sí | 539 MB / 41 | 2026-12-03 | [EJECUTADO](evidencia/versiones/44_epyt_flow.out.txt) | requires_python '!=3.14.1,>=3.10'. Arrastra geopandas, falcon, scikit-learn 1.10.0 |

## G-VER-11 Nuevas — `ING` (ingesta OT de solo lectura)

Cumple `R-ARQ-02.01` (componente `ING`), `R-CAT-05`, `R-AUT-04`.

`asyncua` va **del lado del operador** (DMZ), no en las imágenes de Aquality. `aiomqtt`/`paho-mqtt`/`pymodbus` caben en el bloqueo `api` (05_compat). Mosquitto y Telegraf se ejecutaron (`mosquitto version 2.0.23`; `Telegraf 1.40.4` con entradas `opcua`, `modbus`, `mqtt_consumer` y salida `postgresql`) [EJECUTADO](evidencia/versiones/74_mosquitto_telegraf.out.txt); sus imágenes se borraron después.

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `asyncua` | `2.2.0` | LGPL-3.0-or-later | Con condiciones: LGPL: importar sin modificar; se instala del lado del operador (DMZ), no en Aquality | Sí | 45 MB / 11 | 2026-12-06 | [EJECUTADO](evidencia/versiones/30_asyncua.out.txt) | Arrastra cryptography 51.0.1 en resolución libre; con el lock api resuelve a 50.0.2 (05_compat) |
| `aiomqtt` | `2.5.1` | BSD-3-Clause | Sí | Sí | 1 MB / 1 | 2026-03-05 | [EJECUTADO](evidencia/versiones/31_mqtt.out.txt) | Medido junto con paho-mqtt 2.2.0 |
| `paho-mqtt` | `2.2.0` | EPL-2.0 OR BSD-3-Clause | Con condiciones: Licencia dual: usar bajo BSD-3-Clause (EDL-1.0) y conservar avisos | Sí | — / 0 | 2026-11-04 | [EJECUTADO](evidencia/versiones/31_mqtt.out.txt) |  |
| `pymodbus` | `3.16.3` | BSD-3-Clause | Sí | Sí | 2 MB / 0 | 2026-12-04 | [EJECUTADO](evidencia/versiones/32_pymodbus.out.txt) | Sin dependencias |
| `eclipse-mosquitto` | `2.0.23@sha256:6a332cc7a8dbe011cbc076180cbb76b37c6f0f55809682ea08e7980ef0112ad9` | EPL-2.0 OR BSD-3-Clause | Con condiciones: Dual EPL-2.0 / EDL-1.0 (texto BSD-3-Clause): usar bajo EDL-1.0 y conservar avisos (/usr/share/licenses/mosquitto/) | — | — | 2026-11-17 | [EJECUTADO](evidencia/versiones/74_mosquitto_telegraf.out.txt) | mosquitto version 2.0.23; la etiqueta -openssl apunta al mismo digest; 8 MB comprimida |
| `telegraf` | `1.40.4-alpine@sha256:cf86d98a43dc341ef551f0ed9e7d0e77363ef8be1de2fb6de4fb4103fb415da1` | MIT | Sí | — | — | 2026-11-26 | [EJECUTADO](evidencia/versiones/74_mosquitto_telegraf.out.txt) | Opcional, en el borde del operador. Trae entradas opcua, modbus, mqtt_consumer y salidas postgresql, http. 100 MB comprimida |

## G-VER-12 Nuevas — `SER` (series de tiempo; `R-DEC-04` abierta)

Cumple `R-CAT-05`; documenta las dos opciones de `R-DEC-04` sin decidir.

- Ninguna de las dos imágenes trae `pg_partman`: `postgis/postgis:18-3.6` tiene PostgreSQL 18.6 y PostGIS 3.6.4 y 0 archivos `partman`; `timescale/timescaledb-ha:pg18` tiene PostgreSQL 18.7, `timescaledb` 2.32.3, `timescaledb_toolkit` 1.30.0, PostGIS 3.7.0 y `vectorscale` 0.9.1, y ningún `pg_partman.control` [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt).
- `timescaledb-ha:pg18` instala `timescaledb-tsl-<ver>.so` para todas las versiones (módulo bajo Timescale License); Docker Hub publica la variante `pg18.7-ts2.32.3-oss` [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt). El `LICENSE` del tag 2.32.3: "The shared object binaries that contain `-tsl` in their name are licensed under the Timescale License" [EJECUTADO](evidencia/versiones/73_pg_partman_timescaledb_fuentes.out.txt).
- `pg_partman`: la rama por defecto es `development` con `default_version = '5.5.1'` (la rama `master` está congelada en 5.1.0); existe la etiqueta `v5.5.1` y no `v5.6.0`; 5.5.0 corrige CVE-2026-61781 y CVE-2026-61817 a 61822 [EJECUTADO](evidencia/versiones/73_pg_partman_timescaledb_fuentes.out.txt).

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `timescale/timescaledb-ha` | `pg18.7-ts2.32.3 (= pg18@sha256:861802f3d46d81490052e5a5f01be902ea4a276e90e7644164b13338483120b2)` | Apache-2.0 AND LicenseRef-Timescale (TSL) AND GPL-2.0-or-later (PostGIS) AND PostgreSQL | Con condiciones: Trae los módulos timescaledb-tsl-*.so (Timescale License: prohíbe ofrecerlo como DBaaS y que el cliente modifique el esquema por DDL de Timescale) y timescaledb_toolkit; incluye PostGIS 3.7.0 (GPL). Existe la variante '-oss' (pg18.7-ts2.32.3-oss) solo Apache-2.0. Decisión R-DEC-04 con revisión legal | — | — | 2026-12-10 | [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt) | PostgreSQL 18.7 (Ubuntu 22.04 PGDG), timescaledb 2.32.3, toolkit 1.30.0, PostGIS 3.7.0, vectorscale 0.9.1, Patroni 4.1.5, pgBackRest 2.60.1; sin pg_partman. 841 MB comprimida / 4,07 GB local. Base distinta de postgis/postgis:18-3.6 (Debian, PostGIS 3.6.4) |
| `timescaledb (extensión)` | `2.32.3` | Apache-2.0 (fuera de tsl/) + LicenseRef-Timescale (tsl/) | Con condiciones: Los binarios con '-tsl' en el nombre están bajo la Timescale License (LICENSE del tag 2.32.3) | — | — | 2026-12-10 | [DOC](evidencia/versiones/73_pg_partman_timescaledb_fuentes.out.txt) | Soporte PG 16/17/18 según CHANGELOG 2.29.0 (roadmap R-CAT-05). Imagen ligera alternativa: timescale/timescaledb:2.32.3-pg18 (2026-12-10) |
| `pg_partman (extensión)` | `5.5.1` | PostgreSQL | Sí: Usar ≥ 5.5.0: corrige CVE-2026-61781, 61817–61822 (inyección SQL / escalamiento de privilegios) | — | — | no_verificado | [DOC](evidencia/versiones/73_pg_partman_timescaledb_fuentes.out.txt) | Versión de la rama por defecto 'development' (pg_partman.control default_version = '5.5.1'; la rama master está en 5.1.0). No viene en postgis/postgis:18-3.6 ni en timescaledb-ha:pg18. Paquete PGDG postgresql-18-partman: NO VERIFICADO (apt.postgresql.org bloqueado en la sesión). Fecha de la etiqueta no verificada (API de GitHub no disponible) |

### SI R-DEC-04 = pg_partman

- Extensión `pg_partman` **5.5.1** (PostgreSQL License), mínimo 5.5.0 por las CVE.
- Imagen: derivar de la fijada `postgis/postgis:18-3.6@sha256:4a43e3c3…` (`[AQUALITY] docker-compose.yml:9`), que ya tiene configurado el repositorio PGDG (`deb … apt.postgresql.org/pub/repos/apt trixie-pgdg main 18`) [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt), e instalar el paquete PGDG de pg_partman para PostgreSQL 18. **Nombre exacto y versión del paquete apt `[NO VERIFICADO]`**: `apt.postgresql.org` está bloqueado en la sesión. Hace falta: `docker run --rm postgis/postgis:18-3.6@sha256:4a43… sh -c 'apt-get update && apt-cache policy postgresql-18-partman'` con red, y fijar la versión que salga (`=<versión>`). Alternativa sin apt: compilar el tag `v5.5.1` con PGXS (`[NO VERIFICADO]`: no se probó compilar).
- Lo detalla el subagente de series de tiempo (área `SER`).

### SI R-DEC-04 = TimescaleDB

- Extensión `timescaledb` **2.32.3**. Imagen `timescale/timescaledb-ha:pg18.7-ts2.32.3` fijada por digest (hoy `pg18` = `sha256:861802f3…`) **o** su variante Apache-only `pg18.7-ts2.32.3-oss` (sin compresión columnar, agregados continuos ni políticas, que son TSL — `R-CAT-05`). Digest de la variante `-oss`: `[NO VERIFICADO]` (no se descargó).
- Ojo: cambia la base del servidor de base de datos (Ubuntu 22.04 en lugar de Debian 13; PostGIS 3.7.0 en lugar de 3.6.4). Las migraciones con PostGIS deben probarse en esa imagen.
- Alternativa ligera: `timescale/timescaledb:2.32.3-pg18` (2026-12-10) [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt); no trae PostGIS según su propósito `[NO VERIFICADO]`.
- Requiere la revisión legal de la TSL que pide `R-DEC-04`.

## G-VER-13 Nuevas — `MOD` (servidor de modelo local; `R-DEC-03` abierta)

Cumple `R-ARQ-02.01` (componente `MOD`), `R-CAT-06`, `R-PRI-04`, `R-PRI-06` (ningún identificador de modelo en esta guía).

- Ollama **0.40.22** es la última etiqueta (2026-12-11); `ollama --version` dentro de la imagen informa `client version is 0.40.22`. La imagen pesa 3,46 GB comprimida (amd64) y 8,56 GB descomprimida porque trae 4,4 GB de bibliotecas en `/usr/lib/ollama` (CUDA v12 y v13, cuDNN, MLX) con sus archivos de licencia [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt).
- `llama.cpp`: la etiqueta móvil `ghcr.io/ggml-org/llama.cpp:server` apunta hoy al mismo índice que `server-b13209` (`sha256:1eef6a3a…`), la más alta entre 14.277 etiquetas [EJECUTADO](evidencia/versiones/71_imagenes_ghcr_mcr.out.txt); variantes (`server`, `server-cuda`, `server-cuda13`, `server-rocm`, `server-vulkan`…) según `docs/docker.md` del tag b13209 [EJECUTADO](evidencia/versiones/77_llama_cpp_docker_md.out.txt). No se pudo ejecutar (capas en host bloqueado).
- vLLM **0.35.0** (PyPI 2026-12-08; imagen `vllm/vllm-openai:v0.35.0` 2026-12-09), Apache-2.0, `requires_python <3.15`, 78 dependencias núcleo: solo `[DOC]`, no instalado.

| Componente | Versión | Licencia (SPDX) | ¿Apta propietario? | Py 3.14 | Peso MB / transitivas | Publicada | Evidencia | Notas |
|---|---|---|---|---|---|---|---|---|
| `vllm` | `0.35.0` | Apache-2.0 | Sí: Solo con GPU (roadmap); requires_python <3.15 | No verif. | — / 78 | 2026-12-08 | [DOC](evidencia/versiones/06_pypi_metadatos.out.txt) | [DOC] solo, no instalado (prohibido por recursos). Rueda abi3. 78 dependencias núcleo (transformers, huggingface_hub, torch…). Imagen vllm/vllm-openai:v0.35.0 (2026-12-09, 70_imagenes_hub) |
| `ollama/ollama` | `0.40.22@sha256:d7edb5650ebf7affccf385e66c64dd65c73bb4d49b8d56f9d1250f5873ffcc06` | MIT (Ollama) + licencias de terceros incluidas (llama.cpp MIT, CUDA/cuDNN de NVIDIA, MLX…) | Con condiciones: Ollama es MIT, pero la imagen trae 4,4 GB en /usr/lib/ollama con bibliotecas CUDA v12/v13 y cuDNN (CUDNN_LICENSE.txt): revisar los términos de NVIDIA antes de redistribuir la imagen en un paquete fuera de línea. Forzar OLLAMA_NO_CLOUD=1 (roadmap) | — | — | 2026-12-11 | [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt) | ollama --version → 0.40.22. 3,46 GB comprimida (amd64) / 8,56 GB local |
| `ghcr.io/ggml-org/llama.cpp` | `server-b13209@sha256:1eef6a3a759a0c400eb31cd67ce1a2b881be9fb5f0e1d35368909d2f14fd3316` | MIT | Sí | — | — | no_verificado | [DOC](evidencia/versiones/71_imagenes_ghcr_mcr.out.txt) | La etiqueta móvil :server apunta hoy al mismo digest que server-b13209 (la más alta de 14.277 etiquetas). Imagen documentada en docs/docker.md ('only includes the llama-server executable'). No se pudo descargar ni ejecutar (capas en host bloqueado) |
| `vllm/vllm-openai` | `v0.35.0` | Apache-2.0 | Sí: Solo con GPU (R-DEC-03). No descargada | — | — | 2026-12-09 | [DOC](evidencia/versiones/70_imagenes_hub.out.txt) | [DOC]; digest no registrado |

### SI R-DEC-03 = servidor del operador o equipo nuevo sin GPU

- `ollama/ollama:0.40.22@sha256:d7edb565…` o `ghcr.io/ggml-org/llama.cpp:server-b13209@sha256:1eef6a3a…` (CPU). Para `llama.cpp` con CPU basta la variante `server` (las `-cuda`, `-rocm` son para GPU) [EJECUTADO](evidencia/versiones/77_llama_cpp_docker_md.out.txt).
- Con Ollama: `OLLAMA_NO_CLOUD=1` obligatorio (roadmap `R-CAT-06`); lo verifica el subagente `MOD`.

### SI R-DEC-03 = GPU

- `vllm/vllm-openai:v0.35.0` (fijar por digest al adoptarlo: hoy `[NO VERIFICADO]`) o las variantes `server-cuda` / `server-cuda13` de `llama.cpp` [EJECUTADO](evidencia/versiones/77_llama_cpp_docker_md.out.txt) u Ollama con GPU (misma imagen 0.40.22, que ya trae CUDA).
- Revisar los términos de redistribución de las bibliotecas de NVIDIA que traen las imágenes si se distribuyen en un paquete fuera de línea.

## G-VER-14 Compatibilidad de lo nuevo con el bloqueo actual

Resultado de `uv pip compile --python-version 3.14 --python-platform x86_64-manylinux_2_28 requirements-core.txt requirements-sim.txt nuevo.in -c restricciones_api_lock.txt` [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt) ([script](evidencia/versiones/93_compat.sh)):

| Grupo nuevo | ¿Cabe en `requirements-api.lock` sin mover versiones? | Paquetes totales (lock actual: 83) | Causa si no cabe |
|---|---|---|---|
| `mcp==2.3.0` | Sí | 94 | — |
| `fastmcp==4.2.9` | Sí | 120 | — |
| `pydantic-ai-slim[openai,mcp]==2.81.0` | Sí | 120 | — |
| `pydantic-ai==2.81.0` | Sí (no recomendado) | 149 | — |
| `langgraph==1.3.3` | Sí | 106 | — |
| `inspect-ai==0.3.297` | **No** | — | `aiobotocore` exige `botocore` 1.43.x; el lock fija `boto3==1.44.19` → `botocore==1.44.19` |
| `presidio-analyzer/anonymizer==2.2.366` | **No** | — | `numpy<2.5.0`; el lock fija `numpy==2.5.5` |
| `spacy==3.8.21` | Sí | 111 | — |
| `statsforecast==2.1.1` | Sí | 100 | — |
| `mlforecast==1.1.0` + `lightgbm==4.7.0` | Sí | 96 | — |
| `scikit-learn==1.9.1` / `1.10.0` | Sí | 88 | — |
| `epanet-plus==0.3.3` | Sí | 86 | — |
| `asyncua==2.2.0` | Sí | 86 | — |
| `aiomqtt==2.5.1` + `paho-mqtt==2.2.0` | Sí | 85 | — |
| `pymodbus==3.16.3` | Sí | 84 | — |
| `pyomo==6.11.0` + `highspy==1.16.1` | Sí | 85 | — |
| `ortools==9.15.6755` | Sí | 87 | — |
| `pymoo==0.6.2` | Sí | 93 | — |
| `chama==0.3.0` | Sí | 85 | — |
| `epyt-flow==0.17.5` | Sí | 105 | — |
| `mcp` + `pydantic-ai-slim[openai,mcp]` + `statsforecast` + `mlforecast` + `lightgbm` + `epanet-plus` juntos | Sí | 146 | — |

## G-VER-15 Reglas de fijación (dónde se fija cada cosa)

Patrón actual del repositorio, que se mantiene:

- **Python**: rangos solo en los archivos de origen `requirements-*.txt`; versiones exactas con huellas SHA-256 en los `.lock`, generados con `scripts/bloquear_dependencias.sh` (`[AQUALITY] scripts/bloquear_dependencias.sh:14-16` y `:41-47`). Las imágenes instalan con `pip install --require-hashes --no-deps -r requirements-api.lock` (`[AQUALITY] Dockerfile.prod:36`). Un bloqueo por imagen: `requirements-api.lock` (api y workers), `requirements-worker-ml.lock`, `requirements-dev.lock` (CI) (`[AQUALITY] requirements.txt:7-9`).
- **npm**: `next`, `react`, `react-dom` y `eslint-config-next` exactos en `package.json` (`[AQUALITY] frontend/aquality-web/package.json:30,32,33,50`); el resto con rango y versión resuelta en `package-lock.json`.
- **Imágenes**: `etiqueta@sha256:<digest>` en `docker-compose.yml` y `docker-compose.prod.yml` (p. ej. `[AQUALITY] docker-compose.yml:9`). **Excepciones actuales sin digest**: `python:3.14-slim-trixie` (`[AQUALITY] Dockerfile:7,21`, `Dockerfile.prod:25`), `node:24.23.0-alpine` (`[AQUALITY] frontend/aquality-web/Dockerfile:3,14`), `node:24.23.0-trixie-slim` (`Dockerfile.dev:3`) y los servicios del CI (`[AQUALITY] .github/workflows/ci.yml:34-35,41`).

Dónde va cada componente nuevo `[ESTIMACIÓN]` (lo concretan los subagentes de cada área; aquí solo se garantiza que las versiones son compatibles):

| Componente | Archivo de origen (rangos) | Bloqueo / imagen | Base de la regla |
|---|---|---|---|
| `MCP`, `ORQ` (`mcp==2.3.0`, `pydantic-ai-slim[openai,mcp]==2.81.0`) | nuevo `requirements-agentes.txt` (o dentro de `requirements-core.txt`, lo decide HER/MCP/ORQ) | `requirements-api.lock` (añadir el archivo a la línea 41 de `bloquear_dependencias.sh`); imagen `api` (cola `agentes`) | Cabe sin mover versiones (`G-VER-14`) |
| `ANA` (`statsforecast==2.1.1`, `mlforecast==1.1.0`, `lightgbm==4.7.0`, `epanet-plus==0.3.3`) | nuevo `requirements-ana.txt` | `requirements-api.lock`; worker `simulacion_batch` | Cabe sin mover versiones |
| `ING` del lado de Aquality (`aiomqtt`, `paho-mqtt`, `pymodbus` si se usan) | `requirements-core.txt` o nuevo `requirements-ing.txt` | `requirements-api.lock` | Cabe |
| `ING` del lado del operador (`asyncua==2.2.0`, Telegraf, Mosquitto) | fuera del repositorio del producto o en un paquete de referencia con su propio bloqueo | imagen o venv del operador; `eclipse-mosquitto:2.0.23@sha256:6a332cc7…`, `telegraf:1.40.4-alpine@sha256:cf86d98a…` | `R-ARQ-02.01`: sin credenciales OT en Aquality |
| `EVA` (`inspect-ai==0.3.297`) | nuevo `requirements-eval.txt` | nuevo `requirements-eval.lock` compilado **sin** `-c requirements-api.lock`; solo en un job de CI; nunca en imágenes | No cabe en el lock api (`G-VER-14`) |
| `SEU` | código propio (roadmap); si se usara Presidio, proceso y bloqueo aparte por `numpy<2.5`; **ningún modelo de spaCy en español** | — | GPL-3.0 (`G-VER-09`) |
| `MOD` | — | servicio nuevo en compose con `etiqueta@digest` (`G-VER-13`) | Patrón de imágenes |
| `SER` | — | imagen derivada de `postgis/postgis` o imagen `timescaledb-ha` con digest (`G-VER-12`) | `R-DEC-04` |
| I+D (`pyomo`, `highspy`, `ortools`, `pymoo`, `chama`, `epyt-flow`) | `requirements-id.txt` fuera de las imágenes | venv o contenedor separado | Roadmap: I+D separado del núcleo |

### SI R-DEC-05 = servidor del operador

Las mismas versiones y digests. Como debe funcionar sin Internet (`R-PRI-04`), las imágenes se transportan por digest (paquete fuera de línea); al distribuirlas se acompaña el aviso y enlace al código fuente de PostGIS (`[AQUALITY] THIRD_PARTY_NOTICES.md:33`) y, si se incluyen, la revisión de las bibliotecas de NVIDIA de la imagen de Ollama (`G-VER-13`).

### SI R-DEC-05 = servidor de Aquality con dominio (nube)

Las mismas versiones y digests. La variante TSL de TimescaleDB no debe ofrecerse como base de datos como servicio a terceros (TSL, `R-CAT-05`); Grafana (AGPL) expuesto por red a terceros activa sus obligaciones (`[AQUALITY] THIRD_PARTY_NOTICES.md:37`).

## G-VER-16 Política: la IA no cambia versiones fijadas

Cumple `R-PRI-01` (por extensión: lo determinista no lo decide un modelo), `R-PRI-05` y `R-PRI-06`.

1. Una IA que programe con esta guía **no edita** números de versión, rangos, huellas ni digests en `requirements-*.txt`, `*.lock`, `package.json`, `package-lock.json`, `Dockerfile*`, `docker-compose*.yml` ni `.github/workflows/*.yml`, salvo que el paso de la guía que está ejecutando lo indique con la versión exacta de [`versiones.yaml`](versiones.yaml).
2. **No añade** paquetes, imágenes ni extensiones que no estén en `versiones.yaml`. No usa `latest` ni etiquetas móviles (`:server`, `:pg18`) sin digest.
3. No corre `scripts/bloquear_dependencias.sh --upgrade` ni `npm update`/`npm install <pkg>@latest`. Solo `scripts/bloquear_dependencias.sh` sin `--upgrade` cuando el paso añade un archivo de origen ya previsto, y revisa que el diff de los `.lock` existentes no mueva ninguna versión (la co-resolución de `G-VER-14` muestra que no hace falta).
4. Si una versión fijada falla (no instala, no importa, rompe una prueba), **se detiene y lo reporta** con el error literal; no prueba otra versión por su cuenta.
5. Todo cambio de versión lo hace una persona en un PR propio que: actualiza el archivo de origen, regenera los bloqueos, actualiza `versiones.yaml` y esta tabla, regenera `THIRD_PARTY_NOTICES.md` con `scripts/generar_avisos_terceros.py` (que falla ante GPL/AGPL, `[AQUALITY] scripts/generar_avisos_terceros.py:13,55`) y deja evidencia de instalación en Python 3.14.
6. Ningún modelo de IA (pesos) se fija aquí ni en el repositorio (`R-PRI-06`); los modelos se describen por familia y licencia en la configuración de la instalación.

## G-VER-17 Lo que no instala en Python 3.14 y licencias problemáticas

**No instala en Python 3.14**: ningún paquete probado falló. Todos los grupos de `G-VER-08` a `G-VER-11` (22 spikes) y todo lo actual probado (el bloqueo `api` completo, las herramientas de desarrollo y el ML sin PyTorch) instalan e importan en CPython 3.14.6. Notas:

- `wntr==1.5.0` y el bloqueo actual: PyPI solo publica sdist de `wntr` (se compila; `[AQUALITY] Dockerfile.prod:23-24`). Con resolución libre **`import wntr` falla** (`ModuleNotFoundError: No module named 'six'`) porque `python-dateutil` 4.0.0 ya no arrastra `six`; con `six==1.17.0` declarado (como hace `[AQUALITY] requirements-sim.txt:13-14`) importa [EJECUTADO](evidencia/versiones/04_wntr_sin_six.out.txt).
- `epyt-flow==0.17.5` excluye solo `3.14.1` (`requires_python '!=3.14.1,>=3.10'`); `presidio-*` y `vllm` piden `<3.15`.
- No instalados por diseño (`[NO VERIFICADO]` en 3.14): `torch`, `neuralforecast`, `ray`, `pytorch-lightning` (actuales del worker ML), `stanza`, `vllm`.

**No caben en el bloqueo actual** (`G-VER-14`): `inspect-ai` (boto3/botocore) y `presidio-*` (numpy<2.5).

**Licencias problemáticas** (apta = NO o con condiciones relevantes):

| Componente | Licencia | Estado | Qué hacer |
|---|---|---|---|
| Modelos de spaCy en español 3.8.0 (los cuatro) | GPL-3.0 | nueva | **No usar** en el producto (`G-VER-09`) |
| `postgis/postgis:18-3.6` (PostGIS) | GPL-2.0-or-later | actual | Servicio aparte sin modificar; aviso y código fuente al distribuir; revisión legal |
| `grafana/grafana:12.4.16` | AGPL-3.0 | actual | Opcional; sin modificar; no ofrecer a terceros sin cumplir AGPL; revisión legal |
| `redis:7.4.12-alpine` | RSALv2 / SSPLv1 | actual (solo CI) | No empaquetar (ya no se empaqueta) |
| `timescale/timescaledb-ha:pg18` y `timescaledb` (módulo `-tsl`) | Apache-2.0 + TSL (+ PostGIS GPL) | nueva | `R-DEC-04` con revisión legal; variante `-oss` sin TSL |
| `ollama/ollama:0.40.22` | MIT + bibliotecas NVIDIA | nueva | Revisar términos de NVIDIA antes de redistribuir la imagen |
| `asyncua==2.2.0` | LGPL-3.0-or-later | nueva | Solo en la DMZ del operador, sin modificar |
| `psycopg`/`psycopg-binary` 3.3.9 | LGPL-3.0-only | actual | Biblioteca sin modificar (ya documentado) |
| `@img/sharp-libvips-*` 1.2.4 | LGPL-3.0-or-later | actual | Biblioteca dinámica sin modificar (ya documentado) |
| `certifi`, `lightningcss`, `axe-core` | MPL-2.0 | actual | Copyleft por archivo; no modificar |
| `eclipse-mosquitto:2.0.23`, `paho-mqtt==2.2.0` | EPL-2.0 OR BSD-3-Clause | nueva | Usar bajo la opción BSD/EDL |
| `presidio-*`, `stanza` | MIT / Apache-2.0 (código) | nueva | El problema son los modelos de idioma que necesitan (GPL o no verificados) |

---

## G-VER-18 Versiones añadidas al integrar las etapas

Estas versiones aparecieron al escribir las etapas (03 a 09) y el transversal (10), después de cerrar `G-VER-03`. Siguen las reglas de `G-VER-15` y `G-VER-16`.

| Componente | Versión | Licencia | Apta | Dónde se usa | Evidencia |
|---|---|---|---|---|---|
| `holidays` (PyPI) | `0.109` | MIT (`license_expression` de PyPI; publicada 2026-11-17) | Sí | ANA, festivos de Colombia como variable exógena. **No usar 0.110**: choca con Celery 5.7.0 por `python-dateutil` (`H-ANA-01`) | [EJECUTADO](evidencia/ana/08_lock_api_analitica.out.txt); [DOC: https://pypi.org/pypi/holidays/0.109/json , consultado 2026-12-13] |
| `actionlint` | `1.7.12` | MIT | Sí | CI: validar los flujos de GitHub Actions (`make flujos`, `G-CI-06`) | [EJECUTADO](evidencia/des-ci/08_actionlint.out.txt) |
| Acciones de GitHub fijadas por SHA (paso 1 y paso 2 node24) | ver `G-CI-04` | `[NO VERIFICADO]` (`gh api` dio 403) | — | CI | [EJECUTADO](evidencia/des-ci/04_versiones_acciones.out.txt) |
| `requirements-eval.lock` (inspect-ai `0.3.297`, cliente compatible con OpenAI `3.68.0`) | lock propio, 85 paquetes | MIT (inspect-ai); ver `G-VER-09` | Sí | Banco EVA, solo en CI y en local, nunca en las imágenes | [EJECUTADO](evidencia/des-ci/18_lock_eval.out.txt) |

**Precisión sobre `asyncua`.** `G-VER-11` lo ubica del lado del operador. `G-ING-07` (parte 5 de `10-TRANSVERSAL.md`) diseña el conector como una imagen que entrega Aquality: en ese caso Aquality **distribuye** asyncua (LGPL-3.0-or-later) y debe ir en `THIRD_PARTY_NOTICES.md`, sin modificarlo (`G-HAL-01`).

## Hallazgos para 11-HALLAZGOS

**Contradicciones o correcciones al roadmap (con fuente):**

1. `R-CAT-02` (WNTR) recomienda "fijar `wntr==1.5.0` y declarar `six`": **ya está hecho** en `f9e802d` (`[AQUALITY] requirements-sim.txt:12-14`, `requirements-api.lock:1866`). La causa es más concreta que "PyPI no lo declara": con `python-dateutil` 4.0.0 (resolución libre) `six` desaparece del entorno y `import wntr` falla en `wntr/epanet/io.py:18` [EJECUTADO](evidencia/versiones/04_wntr_sin_six.out.txt). No quitar `six` del archivo de origen.
2. `R-CAT-06` midió con Python 3.13: "`mcp` … 57 MB y 31 paquetes" y "PydanticAI 179 MB con openai y mcp". En Python 3.14.6: `mcp==2.3.0` **39 MB y 28 paquetes**; `pydantic-ai-slim[openai,mcp]==2.81.0` **130 MB y 60 paquetes**; `pydantic-ai==2.81.0` completo **181 MB y 94** [EJECUTADO](evidencia/versiones/10_mcp.out.txt), [EJECUTADO](evidencia/versiones/12_pydantic_ai_slim_openai_mcp.out.txt), [EJECUTADO](evidencia/versiones/13_pydantic_ai_completo.out.txt).
3. `R-ARQ-02.01` (`EVA`) dice que inspect_ai "corre en CI": **no puede ir en el mismo entorno que la API** (`boto3==1.44.19` vs `aiobotocore`→`botocore` 1.43.x) [EJECUTADO](evidencia/versiones/05_compat_lock_api.out.txt). Necesita bloqueo propio (`G-VER-15`).
4. `R-CAT-01` no cubre licencias de **modelos de NLP no generativos**: los modelos de spaCy en español son GPL-3.0 [EJECUTADO](evidencia/versiones/60_spacy_modelos_es_licencia.out.txt). Afecta a cualquier diseño de `SEU` basado en Presidio + spaCy en español; además `presidio-analyzer` exige `numpy<2.5.0`.
5. `R-CAT-05` (pg_partman) cita "particionado nativo desde 5.0.1"; la versión vigente es **5.5.1** y 5.5.0 corrige siete CVE de inyección SQL / escalamiento de privilegios: fijar ≥ 5.5.0 [EJECUTADO](evidencia/versiones/73_pg_partman_timescaledb_fuentes.out.txt). Ni `postgis/postgis:18-3.6` ni `timescaledb-ha:pg18` la traen.
6. `R-CAT-05` (TimescaleDB) no menciona que existe la imagen **`-oss`** (`pg18.7-ts2.32.3-oss`) sin TSL, ni que `timescaledb-ha` cambia la base (Ubuntu 22.04, PostGIS 3.7.0) respecto de la imagen actual (Debian 13, PostGIS 3.6.4) [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt), [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt). Información para `R-DEC-04`; no se reabre la decisión.
7. `R-CAT-06` (Ollama, MIT): la imagen oficial trae bibliotecas CUDA y cuDNN de NVIDIA (4,4 GB en `/usr/lib/ollama`, con `CUDNN_LICENSE.txt`) [EJECUTADO](evidencia/versiones/72_imagenes_locales.out.txt): su redistribución en un paquete fuera de línea requiere revisar esos términos.

**Hallazgos sobre el código actual:**

8. `chrislusf/seaweedfs:4.56` (`[AQUALITY] docker-compose.prod.yml:193`, Apache-2.0) **no está** en la tabla de servicios de `THIRD_PARTY_NOTICES.md` (`grep -i seaweed` vacío).
9. Imágenes base sin digest: `python:3.14-slim-trixie` (hoy trae Python 3.14.11) y `node:24.23.0-*`, más los servicios del CI; el resto del stack sí fija digest [EJECUTADO](evidencia/versiones/76_imagenes_base_python_node.out.txt).
10. `valkey/valkey:9.0.8-alpine` se republicó en Docker Hub el 2026-12-05 con otro digest (`sha256:872ac731…`); el compose sigue en `sha256:139d21c9…` [EJECUTADO](evidencia/versiones/70_imagenes_hub.out.txt). Fijar por digest es correcto; hay que revisar periódicamente los parches.
11. npm: `eslint@9.39.4` está marcado por npm como "This version is no longer supported"; `@types/maplibre-gl@1.13.2` son tipos de 2021 para maplibre 1.x (maplibre-gl 5 trae sus tipos); la web y la landing divergen (react 19.2.4/19.2.7, TypeScript 5.9.3/6.0.3, eslint 9/10) [EJECUTADO](evidencia/versiones/80_npm_registro.out.txt).
12. La etiqueta `ghcr.io/ggml-org/llama.cpp:server` es móvil (hoy = `server-b13209`); fijar siempre `server-bNNNN@sha256`.
13. PyPI declara para `presidio-analyzer` 2.2.366 la URL de proyecto `github.com/data-privacy-stack/presidio`, distinta de `microsoft/presidio` [EJECUTADO](evidencia/versiones/06_pypi_metadatos.out.txt). Verificar la procedencia antes de adoptarlo.
14. `pydantic-ai-slim[openai]` e `inspect-ai` arrastran `tiktoken 0.14.0`. Si descarga archivos de codificación en el primer uso, rompería `R-PRI-04`: `[NO VERIFICADO]` (lo debe probar ORQ/EVA con la red cortada).

**`[NO VERIFICADO]` (causa y qué haría falta):**

- Node 24: la sesión tiene Node 22.23.5. Hace falta `npm ci && npx vitest run` dentro de `node:24.23.0-alpine`.
- `torch`, `neuralforecast`, `ray`, `pytorch-lightning`, `stanza`, `vllm` en 3.14: no instalados por recursos. Hace falta instalar `requirements-worker-ml.lock` en un entorno con espacio (el CI del repo ya lo hace con 3.14).
- `ghcr.io/maplibre/martin` y `llama.cpp`: no ejecutados ni con fecha (capas en `pkg-containers.githubusercontent.com`, bloqueado).
- Paquete PGDG de pg_partman para PG18 (nombre y versión): `apt.postgresql.org` bloqueado.
- Fechas de publicación de `pg_partman v5.5.1`, de las releases de los modelos de spaCy y de `llama.cpp b13209`: la API de GitHub no respondió.
- Licencia de los modelos españoles de Stanza: `huggingface.co` bloqueado.
- Digest de `timescaledb-ha:pg18.7-ts2.32.3-oss` y de `vllm/vllm-openai:v0.35.0`: no se consultaron.
- Términos de redistribución de las bibliotecas NVIDIA en la imagen de Ollama: requieren lectura legal.

**Preguntas para el usuario:**

- ¿Se encarga la revisión legal de TSL (TimescaleDB), AGPL (Grafana) y GPL (PostGIS) antes de la primera venta, como ya recomienda `THIRD_PARTY_NOTICES.md`?
- ¿Se acepta un bloqueo separado `requirements-eval.lock` solo para CI (inspect-ai)?
- ¿Se mantiene Grafana (AGPL, opcional) en el paquete que se entrega al operador?

**Preguntas para el ingeniero:** ninguna sobre versiones.

## Versiones usadas

Este archivo **es** la matriz de versiones: las 135 filas están en `G-VER-04` a `G-VER-13` y en [`versiones.yaml`](versiones.yaml). Herramientas usadas para producirla:

| Herramienta | Versión | Licencia verificada y dónde | Fuente |
|---|---|---|---|
| CPython | 3.14.6 | PSF-2.0 [DOC: https://docs.python.org/3/license.html , consultado 2026-12-12] | `uv` (instalación local) |
| uv | 0.11.32 | no verificada (herramienta del entorno, no del producto) | entorno de la sesión |
| PyYAML (validación) | 6.0.4 | MIT, `importlib.metadata` [EJECUTADO](evidencia/versiones/07_actuales_dev_herramientas.out.txt) | PyPI |
| packaging (consulta PyPI) | resuelta por `uv` sin fijar | no verificada (solo script de consulta) | PyPI |
| Docker / buildx | buildx v0.39.1 | no aplica | entorno de la sesión |
| Node | 22.23.5 (no 24) | no aplica | entorno de la sesión |
