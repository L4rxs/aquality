# Avisos de terceros

Aquality es software propietario (ver `LICENSE`). Usa los componentes de terceros
listados aquí, cada uno bajo su propia licencia, que esta lista no modifica. El
archivo se genera con `scripts/generate_third_party_notices.py` (instrucciones en el
script); regenérelo al cambiar dependencias.

## Conclusión de la revisión de licencias (F10a)

Ninguna dependencia obliga a abrir el código de Aquality:

- **Bibliotecas enlazadas con el código** (Python de la API y los workers, JavaScript
  del frontend): todas son permisivas (MIT, BSD, Apache-2.0, ISC, PSF, 0BSD,
  CNRI-Python, Unlicense, BlueOak) o de copyleft débil por archivo o por biblioteca, que se usan sin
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
| Caddy | `caddy:2.11.9-alpine` | Apache-2.0 | |
| Grafana | `grafana/grafana:12.4.16` | AGPL-3.0 | Programa aparte y sin modificar; solo se le entregan archivos de configuración y tableros. Si se modifica Grafana o se ofrece a terceros por red, aplican sus obligaciones. Alternativa si se quiere evitar: quitar el servicio (es opcional). |
| Uptime Kuma | `louislam/uptime-kuma:2.5.13` | MIT | |
| Flower | (imagen `api`, perfil `monitoreo`) | BSD-3-Clause | |
| EPANET 2.2 | dentro de WNTR | MIT | Motor hidráulico usado por WNTR. |

- **Recursos incluidos que no son código** (F24a):

| Recurso | Dónde | Licencia | Observación |
|---|---|---|---|
| Atkinson Hyperlegible Next y Mono | `next/font` (interfaz) y glifos PBF en `frontend/aquality-web/public/map/glyphs/` (mapa) | SIL OFL 1.1 | Copyright 2020-2024 The Atkinson Hyperlegible Next / Mono Project Authors. Los glifos son una obra derivada de las fuentes y se distribuyen con `OFL.txt` en la misma carpeta; no se venden por separado. |
| Mapa base CARTO Dark Matter | servicio externo (`basemaps.cartocdn.com`) | Datos © OpenStreetMap (ODbL); estilo © CARTO | Exige la atribución "© OpenStreetMap © CARTO", visible en todas las pantallas con mapa (prueba E2E 19d). |

Recomendación (no es código): revisión de esta conclusión por un abogado antes de
la primera venta, junto con la licencia propietaria y el registro del software
ante la Dirección Nacional de Derecho de Autor (DNDA).

## Python (API, workers y simulación)

Incluye las dependencias transitivas; las marcadas *(desarrollo)* no van en ninguna imagen.

| Paquete | Versión | Licencia | Fuente |
|---|---|---|---|
| adagio | 0.2.6 | Apache Software License; Apache-2.0 | http://github.com/fugue-project/adagio |
| aiofile | 3.14.0 | Apache-2.0 | https://github.com/mosquito/aiofile |
| aiohappyeyeballs | 2.7.1 | PSF-2.0; Python Software Foundation License | https://github.com/aio-libs/aiohappyeyeballs |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | https://github.com/aio-libs/aiohttp |
| aiosignal | 1.4.0 | Apache 2.0; Apache Software License | https://github.com/aio-libs/aiosignal |
| alembic | 1.20.1 | MIT | https://alembic.sqlalchemy.org |
| amqp | 5.4.2 | BSD; BSD License | http://github.com/celery/py-amqp |
| annotated-doc | 0.0.7 | MIT | https://github.com/fastapi/annotated-doc |
| annotated-types | 0.8.0 | MIT | https://github.com/annotated-types/annotated-types |
| anyio | 4.16.0 | MIT | https://anyio.readthedocs.io/en/stable/versionhistory.html |
| attrs | 26.1.0 | MIT | https://www.attrs.org/en/stable/changelog.html |
| Authlib | 1.10.0 | BSD-3-Clause | https://github.com/authlib/authlib |
| azure-core | 1.41.0 | MIT | https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/core/azure-core |
| azure-identity | 1.27.1 | MIT | https://github.com/Azure/azure-sdk-for-python |
| azure-storage-blob | 12.31.1 | MIT License | https://github.com/Azure/azure-sdk-for-python/tree/main/sdk/storage/azure-storage-blob |
| bcrypt | 5.1.0 | Apache-2.0 | https://github.com/pyca/bcrypt/ |
| beartype | 0.23.1 | MIT |  |
| billiard | 4.3.2 | BSD; BSD License | https://github.com/celery/billiard |
| boto3 | 1.44.19 | Apache-2.0 | https://github.com/boto/boto3 |
| botocore | 1.44.19 | Apache-2.0 | https://github.com/boto/botocore |
| cachetools | 8.0.5 | MIT | https://github.com/tkem/cachetools/ |
| caio | 1.0.1 | Apache-2.0 |  |
| celery | 5.7.0 | BSD-3-Clause | https://docs.celeryq.dev/ |
| certifi | 2026.11.20 | MPL-2.0; Mozilla Public License 2.0 (MPL 2.0) | https://github.com/certifi/python-certifi |
| cffi | 2.1.1 | MIT-0 | https://cffi.readthedocs.io/en/latest/whatsnew.html |
| charset-normalizer | 3.5.3 | MIT | https://github.com/jawah/charset_normalizer/blob/master/CHANGELOG.md |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click/ |
| click-didyoumean | 0.3.1 | MIT; MIT License | https://github.com/click-contrib/click-didyoumean |
| click-plugins | 1.1.1.2 | BSD License; New BSD | https://github.com/click-contrib/click-plugins |
| click-repl | 0.4.1 | MIT | https://github.com/click-contrib/click-repl |
| cloudpickle | 3.1.3 | BSD-3-Clause | https://github.com/cloudpipe/cloudpickle |
| colorlog | 6.12.0 | MIT License | https://github.com/borntyping/python-colorlog |
| contourpy | 1.4.0 | BSD-3-Clause | https://github.com/contourpy/contourpy |
| coreforecast | 0.0.20 | Apache Software License; Apache-2.0 | https://nixtla.github.io/coreforecast |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | https://github.com/pyca/cryptography |
| cycler | 0.12.1 | BSD License; Copyright (c) 2015, matplotlib project | https://matplotlib.org/cycler/ |
| dnspython | 2.9.2 | ISC | https://www.dnspython.org |
| email-validator | 2.4.0 | The Unlicense (Unlicense); Unlicense | https://github.com/JoshData/python-email-validator |
| exceptiongroup | 1.3.2 | MIT License | https://github.com/agronholm/exceptiongroup/blob/main/CHANGES.rst |
| fastapi | 0.165.1 | MIT | https://github.com/fastapi/fastapi |
| fastmcp-slim | 4.2.5 | Apache-2.0 | https://gofastmcp.com |
| filelock (desarrollo) | 4.3.2 | MIT | https://github.com/tox-dev/filelock |
| flower | 2.2.0 | BSD; BSD License | https://github.com/mher/flower |
| fonttools | 4.69.1 | MIT | http://github.com/fonttools/fonttools |
| formulaic | 1.2.2 | MIT | https://github.com/matthewwardrop/formulaic |
| frozenlist | 1.8.0 | Apache-2.0 | https://github.com/aio-libs/frozenlist |
| fsspec | 2026.9.0 | BSD-3-Clause | https://github.com/fsspec/filesystem_spec |
| fugue | 0.9.9 | Apache-2.0 | http://github.com/fugue-project/fugue |
| genai-prices | 0.4.2 | MIT | https://github.com/pydantic/genai-prices |
| griffelib | 2.5.0 | ISC | https://mkdocstrings.github.io/griffe |
| h11 | 0.16.0 | MIT; MIT License | https://github.com/python-hyper/h11 |
| holidays | 0.109 | MIT | https://github.com/vacanza/holidays/ |
| httpcore2 | 2.18.4 | BSD-3-Clause | https://github.com/pydantic/httpx2 |
| httptools | 0.9.0 | MIT | https://github.com/MagicStack/httptools |
| httpx2 | 2.18.4 | BSD-3-Clause AND MIT | https://github.com/pydantic/httpx2 |
| humanize | 4.17.0 | MIT | https://github.com/python-humanize/humanize |
| idna | 3.21 | BSD-3-Clause | https://github.com/kjd/idna |
| interface_meta | 2.0.1 | MIT | https://github.com/matthewwardrop/interface_meta |
| isodate | 0.7.2 | BSD License; Copyright (c) 2021, Hugo van Kemenade and contributors | https://github.com/gweis/isodate/ |
| Jinja2 | 3.1.6 | BSD License | https://github.com/pallets/jinja/ |
| jiter | 0.21.0 | MIT | https://pydantic.dev/docs/jiter/ |
| jmespath | 1.1.0 | MIT; MIT License | https://github.com/jmespath/jmespath.py |
| joblib | 1.6.0 | BSD-3-Clause | https://joblib.readthedocs.io |
| joserfc | 1.8.0 | BSD License; BSD-3-Clause | https://github.com/authlib/joserfc |
| jsonschema | 4.26.0 | MIT | https://github.com/python-jsonschema/jsonschema |
| jsonschema-specifications | 2025.9.1 | MIT | https://github.com/python-jsonschema/jsonschema-specifications |
| kiwisolver | 1.5.1 | ========================= | https://github.com/nucleic/kiwi |
| kombu | 5.7.0 | BSD-3-Clause | https://kombu.readthedocs.io |
| lightning-utilities | 0.15.3 | Apache-2.0 | https://github.com/Lightning-AI/utilities |
| llvmlite | 0.50.0 | BSD-2-Clause AND Apache-2.0 WITH LLVM-exception | http://llvmlite.readthedocs.io |
| logfire-api | 6.3.0 | MIT |  |
| Mako | 1.4.3 | MIT | https://www.makotemplates.org/ |
| markdown-it-py | 4.4.0 | MIT License | https://github.com/executablebooks/markdown-it-py |
| MarkupSafe | 3.0.4 | BSD-3-Clause | https://github.com/pallets/markupsafe/ |
| matplotlib | 3.11.2 | License agreement for matplotlib versions 1.3.0 and later | https://matplotlib.org |
| mcp | 2.3.0 | MIT; MIT License | https://modelcontextprotocol.io |
| mcp-types | 2.3.0 | MIT; MIT License | https://modelcontextprotocol.io |
| mdurl | 0.1.2 | MIT License | https://github.com/executablebooks/mdurl |
| mlforecast | 1.1.0 | Apache Software License; Apache Software License 2.0 | https://github.com/Nixtla/mlforecast |
| mpmath | 1.3.0 | BSD; BSD License | http://mpmath.org/ |
| msal | 1.39.0 | MIT; MIT License | https://github.com/AzureAD/microsoft-authentication-library-for-python |
| msal-extensions | 1.3.1 | MIT License | https://github.com/AzureAD/microsoft-authentication-extensions-for-python/releases |
| msgpack | 1.2.4 | Apache-2.0 | https://msgpack.org/ |
| multidict | 7.2.1 | Apache-2.0 | https://github.com/aio-libs/multidict |
| narwhals | 2.30.0 | MIT | https://github.com/narwhals-dev/narwhals |
| networkx | 3.7 | BSD-3-Clause | https://networkx.org/ |
| neuralforecast | 3.4.0 | Apache Software License; Apache-2.0 | https://github.com/Nixtla/neuralforecast/ |
| numba | 0.68.1 | BSD; BSD License | https://numba.pydata.org |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | https://numpy.org |
| openai | 3.77.0 | Apache-2.0 | https://github.com/openai/openai-python |
| opentelemetry-api | 1.45.3 | Apache-2.0 | https://github.com/open-telemetry/opentelemetry-python/tree/main/opentelemetry-api |
| optuna | 5.1.0 | MIT License | https://optuna.org/ |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause | https://github.com/pypa/packaging |
| pandas | 2.3.3 | BSD 3-Clause License | https://pandas.pydata.org |
| patsy | 1.0.3 | 2-clause BSD; BSD License | https://github.com/pydata/patsy |
| pillow | 13.0.0 | MIT-CMU | https://python-pillow.org |
| platformdirs | 4.14.9 | MIT | https://github.com/tox-dev/platformdirs |
| prometheus_client | 0.26.0 | Apache-2.0 AND BSD-2-Clause | https://github.com/prometheus/client_python |
| prompt_toolkit | 3.0.53 | BSD License | https://github.com/prompt-toolkit/python-prompt-toolkit |
| propcache | 0.5.4 | Apache-2.0 | https://github.com/aio-libs/propcache |
| protobuf | 7.36.2 | 3-Clause BSD License | https://developers.google.com/protocol-buffers/ |
| psycopg | 3.3.9 | LGPL-3.0-only | https://psycopg.org/ |
| psycopg-binary | 3.3.9 | LGPL-3.0-only | https://psycopg.org/ |
| py-key-value-aio | 0.5.0 | Apache-2.0 |  |
| pyarrow | 26.0.1 | Apache-2.0 | https://arrow.apache.org/ |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| pydantic | 2.14.4 | MIT | https://github.com/pydantic/pydantic |
| pydantic-ai-slim | 2.81.0 | MIT | https://github.com/pydantic/pydantic-ai/tree/main/pydantic_ai_slim |
| pydantic-graph | 2.81.0 | MIT | https://pydantic.dev/docs/ai/graph/graph/ |
| pydantic-settings | 2.16.4 | MIT | https://github.com/pydantic/pydantic-settings |
| pydantic_core | 2.50.5 | MIT | https://github.com/pydantic |
| Pygments | 2.21.0 | BSD-2-Clause | https://pygments.org |
| PyJWT | 2.15.1 | MIT | https://github.com/jpadilla/pyjwt |
| pyparsing | 3.3.3 | MIT | https://github.com/pyparsing/pyparsing/ |
| pyproj | 3.8.0 | MIT | https://pyproj4.github.io/pyproj/ |
| python-dateutil | 2.9.0post0 | Apache Software License; BSD License; Dual License | https://github.com/dateutil/dateutil |
| python-dotenv | 1.2.4 | BSD-3-Clause | https://github.com/theskumar/python-dotenv |
| python-multipart | 0.0.34 | Apache-2.0 | https://github.com/Kludex/python-multipart |
| pytorch-lightning | 2.6.6 | Apache Software License; Apache-2.0 | https://github.com/Lightning-AI/lightning |
| pytz | 2026.6 | MIT; MIT License | http://pythonhosted.org/pytz |
| PyYAML (desarrollo) | 6.0.4 | MIT; MIT License | https://pyyaml.org/ |
| ray | 2.60.1 | Apache 2.0 | https://github.com/ray-project/ray |
| redis | 8.2.0 | MIT | https://github.com/redis/redis-py |
| referencing | 0.37.0 | MIT | https://github.com/python-jsonschema/referencing |
| regex | 2026.12.32 | Apache-2.0 AND CNRI-Python | https://github.com/mrabarnett/mrab-regex |
| reportlab | 5.1.3 | BSD License; BSD license (see license.txt for details), Copyright (c) 2000-2025, ReportLab Inc. | https://www.reportlab.com/ |
| requests | 2.34.2 | Apache Software License; Apache-2.0 | https://github.com/psf/requests |
| rich | 15.0.0 | MIT; MIT License | https://github.com/Textualize/rich |
| rpds-py | 2026.9.1 | MIT | https://github.com/crate-py/rpds |
| s3transfer | 0.19.3 | Apache License 2.0; Apache Software License | https://github.com/boto/s3transfer |
| safetensors | 0.8.0 | Apache Software License | https://github.com/huggingface/safetensors |
| scikit-learn | 1.9.1 | BSD-3-Clause | https://scikit-learn.org |
| scipy | 1.18.1 | BSD License; Copyright (c) 2001-2002 Enthought, Inc. 2003, SciPy Developers. | https://scipy.org/ |
| setuptools | 84.2.1 | MIT | https://github.com/pypa/setuptools |
| six | 1.17.0 | MIT; MIT License | https://github.com/benjaminp/six |
| sniffio | 1.3.1 | Apache Software License; MIT License; MIT OR Apache-2.0 | https://github.com/python-trio/sniffio |
| SQLAlchemy | 2.1.9 | MIT | https://www.sqlalchemy.org |
| sse-starlette | 5.0.1 | BSD-3-Clause | https://github.com/sysid/sse-starlette |
| starlette | 1.10.0 | BSD-3-Clause | https://github.com/Kludex/starlette |
| statsforecast | 2.1.1 | Apache Software License; Apache Software License 2.0 | https://github.com/Nixtla/statsforecast/ |
| statsmodels | 0.15.0 | BSD-3-Clause | https://www.statsmodels.org |
| structlog | 26.1.0 | MIT OR Apache-2.0 | https://github.com/hynek/structlog/blob/main/CHANGELOG.md |
| stumpy | 1.14.1 | BSD-3-Clause | https://github.com/stumpy-dev/stumpy |
| sympy | 1.14.0 | BSD; BSD License | https://sympy.org |
| tensorboardX | 2.6.5 | MIT | https://github.com/lanpa/tensorboardX |
| threadpoolctl | 3.8.0 | BSD-3-Clause | https://github.com/joblib/threadpoolctl |
| tiktoken | 0.14.0 | MIT License | https://github.com/openai/tiktoken |
| torch | 2.15.0+cpu | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib | https://pytorch.org |
| torchmetrics | 1.9.0 | Apache Software License; Apache-2.0 | https://github.com/Lightning-AI/torchmetrics |
| tornado | 6.6.2 | Apache Software License; Apache-2.0 | http://www.tornadoweb.org/ |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | https://tqdm.github.io |
| triad | 1.0.4 | Apache-2.0 | http://github.com/fugue-project/triad |
| truststore | 0.10.5 | MIT | https://github.com/sethmlarson/truststore |
| typing-inspection | 0.4.5 | MIT | https://github.com/pydantic/typing-inspection |
| typing_extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| tzdata | 2026.6 | Apache-2.0 | https://github.com/python/tzdata |
| tzlocal | 5.4.5 | MIT | https://github.com/regebro/tzlocal/blob/master/CHANGES.txt |
| urllib3 | 2.8.0 | MIT | https://github.com/urllib3/urllib3/blob/main/CHANGES.rst |
| utilsforecast | 0.2.17 | Apache Software License; Apache Software License 2.0 | https://github.com/Nixtla/utilsforecast |
| uvicorn | 0.55.0 | BSD-3-Clause | https://uvicorn.dev/ |
| uvloop | 0.23.0 | Apache Software License; MIT License |  |
| vine | 5.1.0 | BSD; BSD License | https://github.com/celery/vine |
| watchfiles | 1.3.0 | MIT; MIT License | https://github.com/samuelcolvin/watchfiles |
| websockets | 17.4 | BSD-3-Clause | https://github.com/python-websockets/websockets |
| wntr | 1.5.0 | Revised BSD | https://github.com/USEPA/WNTR |
| wrapt | 2.5.2 | BSD-2-Clause | https://github.com/GrahamDumpleton/wrapt |
| yarl | 1.25.1 | Apache-2.0 | https://github.com/aio-libs/yarl |

## Frontend de la plataforma (`frontend/aquality-web`, producción)

| Paquete | Versión | Licencia | Fuente |
|---|---|---|---|
| @babel/code-frame | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/compat-data | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/core | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/generator | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-annotate-as-pure | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-compilation-targets | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-create-class-features-plugin | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-globals | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-member-expression-to-functions | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-module-imports | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-module-transforms | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-optimise-call-expression | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-plugin-utils | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-replace-supers | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-skip-transparent-expression-wrappers | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-string-parser | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-validator-identifier | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helper-validator-option | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/helpers | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/parser | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/plugin-syntax-jsx | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/plugin-syntax-typescript | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/plugin-transform-modules-commonjs | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/plugin-transform-typescript | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/preset-typescript | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/runtime | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/template | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/traverse | 7.29.7 | MIT | https://github.com/babel/babel |
| @babel/types | 7.29.7 | MIT | https://github.com/babel/babel |
| @base-ui/react | 1.5.0 | MIT | https://github.com/mui/base-ui |
| @base-ui/utils | 0.2.9 | MIT | https://github.com/mui/base-ui |
| @dotenvx/dotenvx | 1.69.1 | BSD-3-Clause | https://github.com/dotenvx/dotenvx |
| @ecies/ciphers | 0.2.6 | MIT | https://github.com/ecies/js-ciphers |
| @floating-ui/core | 1.7.5 | MIT | https://github.com/floating-ui/floating-ui |
| @floating-ui/dom | 1.7.6 | MIT | https://github.com/floating-ui/floating-ui |
| @floating-ui/react-dom | 2.1.8 | MIT | https://github.com/floating-ui/floating-ui |
| @floating-ui/utils | 0.2.11 | MIT | https://github.com/floating-ui/floating-ui |
| @hono/node-server | 1.19.14 | MIT | https://github.com/honojs/node-server |
| @img/colour | 1.1.0 | MIT | https://github.com/lovell/colour |
| @img/sharp-libvips-linux-x64 | 1.2.4 | LGPL-3.0-or-later | https://github.com/lovell/sharp-libvips |
| @img/sharp-libvips-linuxmusl-x64 | 1.2.4 | LGPL-3.0-or-later | https://github.com/lovell/sharp-libvips |
| @img/sharp-linux-x64 | 0.34.5 | Apache-2.0 | https://github.com/lovell/sharp |
| @img/sharp-linuxmusl-x64 | 0.34.5 | Apache-2.0 | https://github.com/lovell/sharp |
| @inquirer/ansi | 2.0.6 | MIT | https://github.com/SBoudrias/Inquirer.js |
| @inquirer/confirm | 6.1.0 | MIT | https://github.com/SBoudrias/Inquirer.js |
| @inquirer/core | 11.2.0 | MIT | https://github.com/SBoudrias/Inquirer.js |
| @inquirer/figures | 2.0.6 | MIT | https://github.com/SBoudrias/Inquirer.js |
| @inquirer/type | 4.0.6 | MIT | https://github.com/SBoudrias/Inquirer.js |
| @jridgewell/gen-mapping | 0.3.13 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/remapping | 2.3.5 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/resolve-uri | 3.1.2 | MIT | https://github.com/jridgewell/resolve-uri |
| @jridgewell/sourcemap-codec | 1.5.5 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/trace-mapping | 0.3.31 | MIT | https://github.com/jridgewell/sourcemaps |
| @mapbox/jsonlint-lines-primitives | 2.0.2 | MIT | https://github.com/mapbox/jsonlint |
| @mapbox/point-geometry | 1.1.0 | ISC | https://github.com/mapbox/point-geometry |
| @mapbox/tiny-sdf | 2.2.0 | BSD-2-Clause | https://github.com/mapbox/tiny-sdf |
| @mapbox/unitbezier | 0.0.1 | BSD-2-Clause | https://github.com/mapbox/unitbezier |
| @mapbox/vector-tile | 2.0.5 | BSD-3-Clause | https://github.com/mapbox/vector-tile-js |
| @mapbox/whoots-js | 3.1.0 | ISC | https://github.com/mapbox/whoots-js |
| @maplibre/geojson-vt | 5.0.4 | ISC | https://github.com/maplibre/geojson-vt |
| @maplibre/geojson-vt | 6.1.0 | ISC | https://github.com/maplibre/geojson-vt |
| @maplibre/maplibre-gl-style-spec | 24.8.5 | ISC | https://github.com/maplibre/maplibre-style-spec |
| @maplibre/mlt | 1.1.11 | (MIT OR Apache-2.0) | https://github.com/maplibre/maplibre-tile-spec |
| @maplibre/vt-pbf | 4.3.0 | MIT | https://github.com/maplibre/vt-pbf |
| @modelcontextprotocol/sdk | 1.29.0 | MIT | https://github.com/modelcontextprotocol/typescript-sdk |
| @mswjs/interceptors | 0.41.9 | MIT | https://github.com/mswjs/interceptors |
| @next/env | 16.2.6 | MIT | https://github.com/vercel/next.js |
| @next/swc-linux-x64-gnu | 16.2.6 | MIT | https://github.com/vercel/next.js |
| @next/swc-linux-x64-musl | 16.2.6 | MIT | https://github.com/vercel/next.js |
| @noble/ciphers | 1.3.0 | MIT | https://github.com/paulmillr/noble-ciphers |
| @noble/curves | 1.9.7 | MIT | https://github.com/paulmillr/noble-curves |
| @noble/hashes | 1.8.0 | MIT | https://github.com/paulmillr/noble-hashes |
| @nodelib/fs.scandir | 2.1.5 | MIT | https://github.com/nodelib/nodelib.git#master |
| @nodelib/fs.stat | 2.0.5 | MIT | https://github.com/nodelib/nodelib.git#master |
| @nodelib/fs.walk | 1.2.8 | MIT | https://github.com/nodelib/nodelib.git#master |
| @open-draft/deferred-promise | 2.2.0 | MIT | https://github.com/open-draft/deferred-promise |
| @open-draft/deferred-promise | 3.0.0 | MIT | https://github.com/open-draft/deferred-promise |
| @open-draft/logger | 0.3.0 | MIT | https://github.com/open-draft/logger |
| @open-draft/until | 2.1.0 | MIT | https://github.com/open-draft/until |
| @playwright/test | 1.60.0 | Apache-2.0 | https://github.com/microsoft/playwright |
| @radix-ui/primitive | 1.1.3 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-compose-refs | 1.1.2 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-context | 1.1.2 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-dialog | 1.1.15 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-dismissable-layer | 1.1.11 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-focus-guards | 1.1.3 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-focus-scope | 1.1.7 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-id | 1.1.1 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-portal | 1.1.9 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-presence | 1.1.5 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-primitive | 2.1.3 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-primitive | 2.1.4 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-slot | 1.2.3 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-slot | 1.2.4 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-use-callback-ref | 1.1.1 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-use-controllable-state | 1.2.2 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-use-effect-event | 0.0.2 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-use-escape-keydown | 1.1.1 | MIT | https://github.com/radix-ui/primitives |
| @radix-ui/react-use-layout-effect | 1.1.1 | MIT | https://github.com/radix-ui/primitives |
| @sec-ant/readable-stream | 0.4.1 | MIT | https://github.com/Sec-ant/readable-stream |
| @sindresorhus/merge-streams | 4.0.0 | MIT | https://github.com/sindresorhus/merge-streams |
| @swc/helpers | 0.5.15 | Apache-2.0 | https://github.com/swc-project/swc |
| @tanstack/query-core | 5.100.14 | MIT | https://github.com/TanStack/query |
| @tanstack/react-query | 5.100.14 | MIT | https://github.com/TanStack/query |
| @tanstack/react-table | 8.21.3 | MIT | https://github.com/TanStack/table |
| @tanstack/react-virtual | 3.13.26 | MIT | https://github.com/TanStack/virtual |
| @tanstack/table-core | 8.21.3 | MIT | https://github.com/TanStack/table |
| @tanstack/virtual-core | 3.16.0 | MIT | https://github.com/TanStack/virtual |
| @ts-morph/common | 0.27.0 | MIT | https://github.com/dsherret/ts-morph |
| @types/geojson | 7946.0.16 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/maplibre-gl | 1.13.2 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/node | 24.19.4 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/react-dom | 19.2.3 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/react | 19.2.15 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/set-cookie-parser | 2.4.10 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/statuses | 2.0.6 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/supercluster | 7.1.3 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| @types/validate-npm-package-name | 4.0.2 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| accepts | 2.0.0 | MIT | https://github.com/jshttp/accepts |
| agent-base | 6.0.2 | MIT | https://github.com/TooTallNate/node-agent-base |
| agent-base | 7.1.4 | MIT | https://github.com/TooTallNate/proxy-agents |
| ajv-formats | 3.0.1 | MIT | https://github.com/ajv-validator/ajv-formats |
| ajv | 8.20.0 | MIT | https://github.com/ajv-validator/ajv |
| ansi-colors | 4.1.3 | MIT | https://github.com/doowb/ansi-colors |
| ansi-regex | 5.0.1 | MIT | https://github.com/chalk/ansi-regex |
| ansi-regex | 6.2.2 | MIT | https://github.com/chalk/ansi-regex |
| ansi-styles | 4.3.0 | MIT | https://github.com/chalk/ansi-styles |
| argparse | 2.0.1 | Python-2.0 | https://github.com/nodeca/argparse |
| aria-hidden | 1.2.6 | MIT | https://github.com/theKashey/aria-hidden |
| ast-types | 0.16.1 | MIT | https://github.com/benjamn/ast-types |
| asynckit | 0.4.0 | MIT | https://github.com/alexindigo/asynckit |
| axios | 1.16.1 | MIT | https://github.com/axios/axios |
| balanced-match | 4.0.4 | MIT | https://github.com/juliangruber/balanced-match |
| baseline-browser-mapping | 2.10.32 | Apache-2.0 | https://github.com/web-platform-dx/baseline-browser-mapping |
| body-parser | 2.2.2 | MIT | https://github.com/expressjs/body-parser |
| brace-expansion | 5.0.6 | MIT | https://github.com/juliangruber/brace-expansion |
| braces | 3.0.3 | MIT | https://github.com/micromatch/braces |
| browserslist | 4.28.2 | MIT | https://github.com/browserslist/browserslist |
| bundle-name | 4.1.0 | MIT | https://github.com/sindresorhus/bundle-name |
| bytes | 3.1.2 | MIT | https://github.com/visionmedia/bytes.js |
| call-bind-apply-helpers | 1.0.2 | MIT | https://github.com/ljharb/call-bind-apply-helpers |
| call-bound | 1.0.4 | MIT | https://github.com/ljharb/call-bound |
| callsites | 3.1.0 | MIT | https://github.com/sindresorhus/callsites |
| caniuse-lite | 1.0.30001793 | CC-BY-4.0 | https://github.com/browserslist/caniuse-lite |
| chalk | 5.6.2 | MIT | https://github.com/chalk/chalk |
| class-variance-authority | 0.7.1 | Apache-2.0 | https://github.com/joe-bell/cva |
| cli-cursor | 5.0.0 | MIT | https://github.com/sindresorhus/cli-cursor |
| cli-spinners | 2.9.2 | MIT | https://github.com/sindresorhus/cli-spinners |
| cli-width | 4.1.0 | ISC | https://github.com/knownasilya/cli-width |
| client-only | 0.0.1 | MIT |  |
| cliui | 8.0.1 | ISC | https://github.com/yargs/cliui |
| clsx | 2.1.1 | MIT | https://github.com/lukeed/clsx |
| cmdk | 1.1.1 | MIT | https://github.com/pacocoursey/cmdk |
| code-block-writer | 13.0.3 | MIT | https://github.com/dsherret/code-block-writer |
| color-convert | 2.0.1 | MIT | https://github.com/Qix-/color-convert |
| color-name | 1.1.4 | MIT | https://github.com/colorjs/color-name |
| combined-stream | 1.0.8 | MIT | https://github.com/felixge/node-combined-stream |
| commander | 11.1.0 | MIT | https://github.com/tj/commander.js |
| commander | 14.0.3 | MIT | https://github.com/tj/commander.js |
| content-disposition | 1.1.0 | MIT | https://github.com/jshttp/content-disposition |
| content-type | 1.0.5 | MIT | https://github.com/jshttp/content-type |
| content-type | 2.0.0 | MIT | https://github.com/jshttp/content-type |
| convert-source-map | 2.0.0 | MIT | https://github.com/thlorenz/convert-source-map |
| cookie-signature | 1.2.2 | MIT | https://github.com/visionmedia/node-cookie-signature |
| cookie | 0.7.2 | MIT | https://github.com/jshttp/cookie |
| cookie | 1.1.1 | MIT | https://github.com/jshttp/cookie |
| cors | 2.8.6 | MIT | https://github.com/expressjs/cors |
| cosmiconfig | 9.0.1 | MIT | https://github.com/cosmiconfig/cosmiconfig |
| cross-spawn | 7.0.6 | MIT | https://github.com/moxystudio/node-cross-spawn |
| cssesc | 3.0.0 | MIT | https://github.com/mathiasbynens/cssesc |
| csstype | 3.2.3 | MIT | https://github.com/frenic/csstype |
| data-uri-to-buffer | 4.0.1 | MIT | https://github.com/TooTallNate/node-data-uri-to-buffer |
| date-fns | 4.3.0 | MIT | https://github.com/date-fns/date-fns |
| debug | 4.4.3 | MIT | https://github.com/debug-js/debug |
| dedent | 1.7.2 | MIT | https://github.com/dmnd/dedent |
| deepmerge | 4.3.1 | MIT | https://github.com/TehShrike/deepmerge |
| default-browser-id | 5.0.1 | MIT | https://github.com/sindresorhus/default-browser-id |
| default-browser | 5.5.0 | MIT | https://github.com/sindresorhus/default-browser |
| define-lazy-prop | 3.0.0 | MIT | https://github.com/sindresorhus/define-lazy-prop |
| delayed-stream | 1.0.0 | MIT | https://github.com/felixge/node-delayed-stream |
| depd | 2.0.0 | MIT | https://github.com/dougwilson/nodejs-depd |
| detect-libc | 2.1.2 | Apache-2.0 | https://github.com/lovell/detect-libc |
| detect-node-es | 1.1.0 | MIT | https://github.com/thekashey/detect-node |
| diff | 8.0.4 | BSD-3-Clause | https://github.com/kpdecker/jsdiff |
| dotenv | 17.4.2 | BSD-2-Clause | https://github.com/motdotla/dotenv |
| dunder-proto | 1.0.1 | MIT | https://github.com/es-shims/dunder-proto |
| earcut | 3.0.2 | ISC | https://github.com/mapbox/earcut |
| echarts-for-react | 3.0.6 | MIT | https://github.com/hustcc/echarts-for-react |
| echarts | 6.1.0 | Apache-2.0 | https://github.com/apache/echarts |
| eciesjs | 0.4.18 | MIT | https://github.com/ecies/js |
| ee-first | 1.1.1 | MIT | https://github.com/jonathanong/ee-first |
| electron-to-chromium | 1.5.363 | ISC | https://github.com/Kilian/electron-to-chromium |
| emoji-regex | 10.6.0 | MIT | https://github.com/mathiasbynens/emoji-regex |
| emoji-regex | 8.0.0 | MIT | https://github.com/mathiasbynens/emoji-regex |
| encodeurl | 2.0.0 | MIT | https://github.com/pillarjs/encodeurl |
| enquirer | 2.4.1 | MIT | https://github.com/enquirer/enquirer |
| env-paths | 2.2.1 | MIT | https://github.com/sindresorhus/env-paths |
| error-ex | 1.3.4 | MIT | https://github.com/qix-/node-error-ex |
| es-define-property | 1.0.1 | MIT | https://github.com/ljharb/es-define-property |
| es-errors | 1.3.0 | MIT | https://github.com/ljharb/es-errors |
| es-object-atoms | 1.1.2 | MIT | https://github.com/ljharb/es-object-atoms |
| es-set-tostringtag | 2.1.0 | MIT | https://github.com/es-shims/es-set-tostringtag |
| escalade | 3.2.0 | MIT | https://github.com/lukeed/escalade |
| escape-html | 1.0.3 | MIT | https://github.com/component/escape-html |
| esprima | 4.0.1 | BSD-2-Clause | https://github.com/jquery/esprima |
| etag | 1.8.1 | MIT | https://github.com/jshttp/etag |
| eventsource-parser | 3.1.0 | MIT | https://github.com/rexxars/eventsource-parser |
| eventsource | 3.0.7 | MIT | git://git@github.com/EventSource/eventsource |
| execa | 5.1.1 | MIT | https://github.com/sindresorhus/execa |
| execa | 9.6.1 | MIT | https://github.com/sindresorhus/execa |
| express-rate-limit | 8.5.2 | MIT | https://github.com/express-rate-limit/express-rate-limit |
| express | 5.2.1 | MIT | https://github.com/expressjs/express |
| fast-deep-equal | 3.1.3 | MIT | https://github.com/epoberezkin/fast-deep-equal |
| fast-glob | 3.3.3 | MIT | https://github.com/mrmlnc/fast-glob |
| fast-string-truncated-width | 3.0.3 | MIT | https://github.com/fabiospampinato/fast-string-truncated-width |
| fast-string-width | 3.0.2 | MIT | https://github.com/fabiospampinato/fast-string-width |
| fast-uri | 3.1.2 | BSD-3-Clause | https://github.com/fastify/fast-uri |
| fast-wrap-ansi | 0.2.2 | MIT | https://github.com/43081j/fast-wrap-ansi |
| fastq | 1.20.1 | ISC | https://github.com/mcollina/fastq |
| fdir | 6.5.0 | MIT | https://github.com/thecodrr/fdir |
| fetch-blob | 3.2.0 | MIT | https://github.com/node-fetch/fetch-blob |
| figures | 6.1.0 | MIT | https://github.com/sindresorhus/figures |
| fill-range | 7.1.1 | MIT | https://github.com/jonschlinkert/fill-range |
| finalhandler | 2.1.1 | MIT | https://github.com/pillarjs/finalhandler |
| follow-redirects | 1.16.0 | MIT | https://github.com/follow-redirects/follow-redirects |
| form-data | 4.0.5 | MIT | https://github.com/form-data/form-data |
| formdata-polyfill | 4.0.10 | MIT | git+https://jimmywarting@github.com/jimmywarting/FormData |
| forwarded | 0.2.0 | MIT | https://github.com/jshttp/forwarded |
| framer-motion | 12.40.0 | MIT | https://github.com/motiondivision/motion |
| fresh | 2.0.0 | MIT | https://github.com/jshttp/fresh |
| fs-extra | 11.3.5 | MIT | https://github.com/jprichardson/node-fs-extra |
| function-bind | 1.1.2 | MIT | https://github.com/Raynos/function-bind |
| fuzzysort | 3.1.0 | MIT | https://github.com/farzher/fuzzysort |
| gensync | 1.0.0-beta.2 | MIT | https://github.com/loganfsmyth/gensync |
| get-caller-file | 2.0.5 | ISC | https://github.com/stefanpenner/get-caller-file |
| get-east-asian-width | 1.6.0 | MIT | https://github.com/sindresorhus/get-east-asian-width |
| get-intrinsic | 1.3.0 | MIT | https://github.com/ljharb/get-intrinsic |
| get-nonce | 1.0.1 | MIT | https://github.com/theKashey/get-nonce |
| get-own-enumerable-keys | 1.0.0 | MIT | https://github.com/sindresorhus/get-own-enumerable-keys |
| get-proto | 1.0.1 | MIT | https://github.com/ljharb/get-proto |
| get-stream | 6.0.1 | MIT | https://github.com/sindresorhus/get-stream |
| get-stream | 9.0.1 | MIT | https://github.com/sindresorhus/get-stream |
| gl-matrix | 3.4.4 | MIT | https://github.com/toji/gl-matrix |
| glob-parent | 5.1.2 | ISC | https://github.com/gulpjs/glob-parent |
| gopd | 1.2.0 | MIT | https://github.com/ljharb/gopd |
| graceful-fs | 4.2.11 | ISC | https://github.com/isaacs/node-graceful-fs |
| graphql | 16.14.0 | MIT | https://github.com/graphql/graphql-js |
| has-symbols | 1.1.0 | MIT | https://github.com/inspect-js/has-symbols |
| has-tostringtag | 1.0.2 | MIT | https://github.com/inspect-js/has-tostringtag |
| hasown | 2.0.4 | MIT | https://github.com/inspect-js/hasOwn |
| headers-polyfill | 5.0.1 | MIT | https://github.com/mswjs/headers-polyfill |
| hono | 4.12.23 | MIT | https://github.com/honojs/hono |
| http-errors | 2.0.1 | MIT | https://github.com/jshttp/http-errors |
| https-proxy-agent | 5.0.1 | MIT | https://github.com/TooTallNate/node-https-proxy-agent |
| https-proxy-agent | 7.0.6 | MIT | https://github.com/TooTallNate/proxy-agents |
| human-signals | 2.1.0 | Apache-2.0 | https://github.com/ehmicky/human-signals |
| human-signals | 8.0.1 | Apache-2.0 | https://github.com/ehmicky/human-signals |
| iconv-lite | 0.7.2 | MIT | https://github.com/pillarjs/iconv-lite |
| ignore | 5.3.2 | MIT | https://github.com/kaelzhang/node-ignore |
| import-fresh | 3.3.1 | MIT | https://github.com/sindresorhus/import-fresh |
| inherits | 2.0.4 | ISC | https://github.com/isaacs/inherits |
| ip-address | 10.2.0 | MIT | https://github.com/beaugunderson/ip-address |
| ipaddr.js | 1.9.1 | MIT | https://github.com/whitequark/ipaddr.js |
| is-arrayish | 0.2.1 | MIT | https://github.com/qix-/node-is-arrayish |
| is-docker | 3.0.0 | MIT | https://github.com/sindresorhus/is-docker |
| is-extglob | 2.1.1 | MIT | https://github.com/jonschlinkert/is-extglob |
| is-fullwidth-code-point | 3.0.0 | MIT | https://github.com/sindresorhus/is-fullwidth-code-point |
| is-glob | 4.0.3 | MIT | https://github.com/micromatch/is-glob |
| is-in-ssh | 1.0.0 | MIT | https://github.com/sindresorhus/is-in-ssh |
| is-inside-container | 1.0.0 | MIT | https://github.com/sindresorhus/is-inside-container |
| is-interactive | 2.0.0 | MIT | https://github.com/sindresorhus/is-interactive |
| is-node-process | 1.2.0 | MIT | https://github.com/mswjs/is-node-process |
| is-number | 7.0.0 | MIT | https://github.com/jonschlinkert/is-number |
| is-obj | 3.0.0 | MIT | https://github.com/sindresorhus/is-obj |
| is-plain-obj | 4.1.0 | MIT | https://github.com/sindresorhus/is-plain-obj |
| is-promise | 4.0.0 | MIT | https://github.com/then/is-promise |
| is-regexp | 3.1.0 | MIT | https://github.com/sindresorhus/is-regexp |
| is-stream | 2.0.1 | MIT | https://github.com/sindresorhus/is-stream |
| is-stream | 4.0.1 | MIT | https://github.com/sindresorhus/is-stream |
| is-unicode-supported | 1.3.0 | MIT | https://github.com/sindresorhus/is-unicode-supported |
| is-unicode-supported | 2.1.0 | MIT | https://github.com/sindresorhus/is-unicode-supported |
| is-wsl | 3.1.1 | MIT | https://github.com/sindresorhus/is-wsl |
| isexe | 2.0.0 | ISC | https://github.com/isaacs/isexe |
| isexe | 3.1.5 | BlueOak-1.0.0 | https://github.com/isaacs/isexe |
| jose | 6.2.3 | MIT | https://github.com/panva/jose |
| js-tokens | 4.0.0 | MIT | https://github.com/lydell/js-tokens |
| js-yaml | 4.1.1 | MIT | https://github.com/nodeca/js-yaml |
| jsesc | 3.1.0 | MIT | https://github.com/mathiasbynens/jsesc |
| json-parse-even-better-errors | 2.3.1 | MIT | https://github.com/npm/json-parse-even-better-errors |
| json-schema-traverse | 1.0.0 | MIT | https://github.com/epoberezkin/json-schema-traverse |
| json-schema-typed | 8.0.2 | BSD-2-Clause | https://github.com/RemyRylan/json-schema-typed |
| json-stringify-pretty-compact | 4.0.0 | MIT | https://github.com/lydell/json-stringify-pretty-compact |
| json5 | 2.2.3 | MIT | https://github.com/json5/json5 |
| jsonfile | 6.2.1 | MIT | https://github.com/jprichardson/node-jsonfile |
| kdbush | 4.1.0 | ISC | https://github.com/mourner/kdbush |
| kleur | 3.0.3 | MIT | https://github.com/lukeed/kleur |
| kleur | 4.1.5 | MIT | https://github.com/lukeed/kleur |
| lines-and-columns | 1.2.4 | MIT | https://github.com/eventualbuddha/lines-and-columns |
| log-symbols | 6.0.0 | MIT | https://github.com/sindresorhus/log-symbols |
| lru-cache | 5.1.1 | ISC | https://github.com/isaacs/node-lru-cache |
| lucide-react | 1.17.0 | ISC | https://github.com/lucide-icons/lucide |
| maplibre-gl | 5.24.0 | BSD-3-Clause | https://github.com/maplibre/maplibre-gl-js |
| math-intrinsics | 1.1.0 | MIT | https://github.com/es-shims/math-intrinsics |
| media-typer | 1.1.0 | MIT | https://github.com/jshttp/media-typer |
| merge-descriptors | 2.0.0 | MIT | https://github.com/sindresorhus/merge-descriptors |
| merge-stream | 2.0.0 | MIT | https://github.com/grncdr/merge-stream |
| merge2 | 1.4.1 | MIT | https://github.com/teambition/merge2 |
| micromatch | 4.0.8 | MIT | https://github.com/micromatch/micromatch |
| mime-db | 1.52.0 | MIT | https://github.com/jshttp/mime-db |
| mime-db | 1.54.0 | MIT | https://github.com/jshttp/mime-db |
| mime-types | 2.1.35 | MIT | https://github.com/jshttp/mime-types |
| mime-types | 3.0.2 | MIT | https://github.com/jshttp/mime-types |
| mimic-fn | 2.1.0 | MIT | https://github.com/sindresorhus/mimic-fn |
| mimic-function | 5.0.1 | MIT | https://github.com/sindresorhus/mimic-function |
| minimatch | 10.2.5 | BlueOak-1.0.0 | https://github.com/isaacs/minimatch |
| minimist | 1.2.8 | MIT | https://github.com/minimistjs/minimist |
| motion-dom | 12.40.0 | MIT | https://github.com/motiondivision/motion |
| motion-utils | 12.39.0 | MIT | https://github.com/motiondivision/motion |
| ms | 2.1.3 | MIT | https://github.com/vercel/ms |
| msw | 2.14.6 | MIT | https://github.com/mswjs/msw |
| murmurhash-js | 1.0.0 | MIT | https://github.com/mikolalysenko/murmurhash-js |
| mute-stream | 4.0.0 | ISC | https://github.com/npm/mute-stream |
| nanoid | 3.3.12 | MIT | https://github.com/ai/nanoid |
| negotiator | 1.0.0 | MIT | https://github.com/jshttp/negotiator |
| next-themes | 0.4.6 | MIT | https://github.com/pacocoursey/next-themes |
| next | 16.2.6 | MIT | https://github.com/vercel/next.js |
| node-domexception | 1.0.0 | MIT | https://github.com/jimmywarting/node-domexception |
| node-fetch | 3.3.2 | MIT | https://github.com/node-fetch/node-fetch |
| node-releases | 2.0.46 | MIT | https://github.com/chicoxyzzy/node-releases |
| npm-run-path | 4.0.1 | MIT | https://github.com/sindresorhus/npm-run-path |
| npm-run-path | 6.0.0 | MIT | https://github.com/sindresorhus/npm-run-path |
| object-assign | 4.1.1 | MIT | https://github.com/sindresorhus/object-assign |
| object-inspect | 1.13.4 | MIT | https://github.com/inspect-js/object-inspect |
| object-treeify | 1.1.33 | MIT | https://github.com/blackflux/object-treeify |
| on-finished | 2.4.1 | MIT | https://github.com/jshttp/on-finished |
| once | 1.4.0 | ISC | https://github.com/isaacs/once |
| onetime | 5.1.2 | MIT | https://github.com/sindresorhus/onetime |
| onetime | 7.0.0 | MIT | https://github.com/sindresorhus/onetime |
| open | 11.0.0 | MIT | https://github.com/sindresorhus/open |
| ora | 8.2.0 | MIT | https://github.com/sindresorhus/ora |
| outvariant | 1.4.3 | MIT | https://github.com/open-draft/outvariant |
| parent-module | 1.0.1 | MIT | https://github.com/sindresorhus/parent-module |
| parse-json | 5.2.0 | MIT | https://github.com/sindresorhus/parse-json |
| parse-ms | 4.0.0 | MIT | https://github.com/sindresorhus/parse-ms |
| parseurl | 1.3.3 | MIT | https://github.com/pillarjs/parseurl |
| path-browserify | 1.0.1 | MIT | https://github.com/browserify/path-browserify |
| path-key | 3.1.1 | MIT | https://github.com/sindresorhus/path-key |
| path-key | 4.0.0 | MIT | https://github.com/sindresorhus/path-key |
| path-to-regexp | 6.3.0 | MIT | https://github.com/pillarjs/path-to-regexp |
| path-to-regexp | 8.4.2 | MIT | https://github.com/pillarjs/path-to-regexp |
| pbf | 4.0.2 | BSD-3-Clause | https://github.com/mapbox/pbf |
| picocolors | 1.1.1 | ISC | https://github.com/alexeyraspopov/picocolors |
| picomatch | 2.3.2 | MIT | https://github.com/micromatch/picomatch |
| picomatch | 4.0.4 | MIT | https://github.com/micromatch/picomatch |
| pkce-challenge | 5.0.1 | MIT | https://github.com/crouchcd/pkce-challenge |
| playwright-core | 1.60.0 | Apache-2.0 | https://github.com/microsoft/playwright |
| playwright | 1.60.0 | Apache-2.0 | https://github.com/microsoft/playwright |
| postcss-selector-parser | 7.1.1 | MIT | https://github.com/postcss/postcss-selector-parser |
| postcss | 8.4.31 | MIT | https://github.com/postcss/postcss |
| postcss | 8.5.15 | MIT | https://github.com/postcss/postcss |
| potpack | 2.1.0 | ISC | https://github.com/mapbox/potpack |
| powershell-utils | 0.1.0 | MIT | https://github.com/sindresorhus/powershell-utils |
| pretty-ms | 9.3.0 | MIT | https://github.com/sindresorhus/pretty-ms |
| prompts | 2.4.2 | MIT | https://github.com/terkelg/prompts |
| protocol-buffers-schema | 3.6.1 | MIT | https://github.com/mafintosh/protocol-buffers-schema |
| proxy-addr | 2.0.7 | MIT | https://github.com/jshttp/proxy-addr |
| proxy-from-env | 2.1.0 | MIT | https://github.com/Rob--W/proxy-from-env |
| qs | 6.15.2 | BSD-3-Clause | https://github.com/ljharb/qs |
| queue-microtask | 1.2.3 | MIT | https://github.com/feross/queue-microtask |
| quickselect | 3.0.0 | ISC | https://github.com/mourner/quickselect |
| range-parser | 1.2.1 | MIT | https://github.com/jshttp/range-parser |
| raw-body | 3.0.2 | MIT | https://github.com/stream-utils/raw-body |
| react-dom | 19.2.4 | MIT | https://github.com/facebook/react |
| react-remove-scroll-bar | 2.3.8 | MIT | https://github.com/theKashey/react-remove-scroll-bar |
| react-remove-scroll | 2.7.2 | MIT | https://github.com/theKashey/react-remove-scroll |
| react-style-singleton | 2.2.3 | MIT | https://github.com/theKashey/react-style-singleton |
| react | 19.2.4 | MIT | https://github.com/facebook/react |
| recast | 0.23.11 | MIT | https://github.com/benjamn/recast |
| require-directory | 2.1.1 | MIT | https://github.com/troygoode/node-require-directory |
| require-from-string | 2.0.2 | MIT | https://github.com/floatdrop/require-from-string |
| reselect | 5.2.0 | MIT | https://github.com/reduxjs/reselect |
| resolve-from | 4.0.0 | MIT | https://github.com/sindresorhus/resolve-from |
| resolve-protobuf-schema | 2.1.0 | MIT | https://github.com/mafintosh/resolve-protobuf-schema |
| restore-cursor | 5.1.0 | MIT | https://github.com/sindresorhus/restore-cursor |
| rettime | 0.11.11 | MIT | https://github.com/kettanaito/rettime |
| reusify | 1.1.0 | MIT | https://github.com/mcollina/reusify |
| router | 2.2.0 | MIT | https://github.com/pillarjs/router |
| run-applescript | 7.1.0 | MIT | https://github.com/sindresorhus/run-applescript |
| run-parallel | 1.2.0 | MIT | https://github.com/feross/run-parallel |
| safer-buffer | 2.1.2 | MIT | https://github.com/ChALkeR/safer-buffer |
| scheduler | 0.27.0 | MIT | https://github.com/facebook/react |
| semver | 6.3.1 | ISC | https://github.com/npm/node-semver |
| semver | 7.8.1 | ISC | https://github.com/npm/node-semver |
| send | 1.2.1 | MIT | https://github.com/pillarjs/send |
| serve-static | 2.2.1 | MIT | https://github.com/expressjs/serve-static |
| set-cookie-parser | 3.1.0 | MIT | https://github.com/nfriedly/set-cookie-parser |
| setprototypeof | 1.2.0 | ISC | https://github.com/wesleytodd/setprototypeof |
| shadcn | 4.8.2 | MIT | https://github.com/shadcn-ui/ui |
| sharp | 0.34.5 | Apache-2.0 | https://github.com/lovell/sharp |
| shebang-command | 2.0.0 | MIT | https://github.com/kevva/shebang-command |
| shebang-regex | 3.0.0 | MIT | https://github.com/sindresorhus/shebang-regex |
| side-channel-list | 1.0.1 | MIT | https://github.com/ljharb/side-channel-list |
| side-channel-map | 1.0.1 | MIT | https://github.com/ljharb/side-channel-map |
| side-channel-weakmap | 1.0.2 | MIT | https://github.com/ljharb/side-channel-weakmap |
| side-channel | 1.1.0 | MIT | https://github.com/ljharb/side-channel |
| signal-exit | 3.0.7 | ISC | https://github.com/tapjs/signal-exit |
| signal-exit | 4.1.0 | ISC | https://github.com/tapjs/signal-exit |
| sisteransi | 1.0.5 | MIT | https://github.com/terkelg/sisteransi |
| size-sensor | 1.0.3 | ISC | https://github.com/hustcc/size-sensor |
| sonner | 2.0.7 | MIT | https://github.com/emilkowalski/sonner |
| source-map-js | 1.2.1 | BSD-3-Clause | https://github.com/7rulnik/source-map-js |
| source-map | 0.6.1 | BSD-3-Clause | https://github.com/mozilla/source-map |
| statuses | 2.0.2 | MIT | https://github.com/jshttp/statuses |
| stdin-discarder | 0.2.2 | MIT | https://github.com/sindresorhus/stdin-discarder |
| strict-event-emitter | 0.5.1 | MIT | https://github.com/open-draft/strict-event-emitter |
| string-width | 4.2.3 | MIT | https://github.com/sindresorhus/string-width |
| string-width | 7.2.0 | MIT | https://github.com/sindresorhus/string-width |
| stringify-object | 5.0.0 | BSD-2-Clause | https://github.com/yeoman/stringify-object |
| strip-ansi | 6.0.1 | MIT | https://github.com/chalk/strip-ansi |
| strip-ansi | 7.2.0 | MIT | https://github.com/chalk/strip-ansi |
| strip-bom | 3.0.0 | MIT | https://github.com/sindresorhus/strip-bom |
| strip-final-newline | 2.0.0 | MIT | https://github.com/sindresorhus/strip-final-newline |
| strip-final-newline | 4.0.0 | MIT | https://github.com/sindresorhus/strip-final-newline |
| styled-jsx | 5.1.6 | MIT | https://github.com/vercel/styled-jsx |
| supercluster | 8.0.1 | ISC | https://github.com/mapbox/supercluster |
| tagged-tag | 1.0.0 | MIT | https://github.com/sindresorhus/tagged-tag |
| tailwind-merge | 3.6.0 | MIT | https://github.com/dcastil/tailwind-merge |
| tiny-invariant | 1.3.3 | MIT | https://github.com/alexreardon/tiny-invariant |
| tinyqueue | 3.0.0 | ISC | https://github.com/mourner/tinyqueue |
| tldts-core | 7.4.1 | MIT | https://github.com/remusao/tldts |
| tldts | 7.4.0 | MIT | https://github.com/remusao/tldts |
| to-regex-range | 5.0.1 | MIT | https://github.com/micromatch/to-regex-range |
| toidentifier | 1.0.1 | MIT | https://github.com/component/toidentifier |
| tough-cookie | 6.0.1 | BSD-3-Clause | https://github.com/salesforce/tough-cookie |
| ts-morph | 26.0.0 | MIT | https://github.com/dsherret/ts-morph |
| tsconfig-paths | 4.2.0 | MIT | https://github.com/dividab/tsconfig-paths |
| tslib | 2.3.0 | 0BSD | https://github.com/Microsoft/tslib |
| tslib | 2.8.1 | 0BSD | https://github.com/Microsoft/tslib |
| tw-animate-css | 1.4.0 | MIT | https://github.com/Wombosvideo/tw-animate-css |
| type-fest | 5.6.0 | (MIT OR CC0-1.0) | https://github.com/sindresorhus/type-fest |
| type-is | 2.1.0 | MIT | https://github.com/jshttp/type-is |
| typescript | 5.9.3 | Apache-2.0 | https://github.com/microsoft/TypeScript |
| undici-types | 7.24.6 | MIT | https://github.com/nodejs/undici |
| unicorn-magic | 0.3.0 | MIT | https://github.com/sindresorhus/unicorn-magic |
| universalify | 2.0.1 | MIT | https://github.com/RyanZim/universalify |
| unpipe | 1.0.0 | MIT | https://github.com/stream-utils/unpipe |
| until-async | 3.0.2 | MIT | https://github.com/kettanaito/until-async |
| update-browserslist-db | 1.2.3 | MIT | https://github.com/browserslist/update-db |
| use-callback-ref | 1.3.3 | MIT | https://github.com/theKashey/use-callback-ref |
| use-sidecar | 1.1.3 | MIT | https://github.com/theKashey/use-sidecar |
| use-sync-external-store | 1.6.0 | MIT | https://github.com/facebook/react |
| util-deprecate | 1.0.2 | MIT | https://github.com/TooTallNate/util-deprecate |
| validate-npm-package-name | 7.0.2 | ISC | https://github.com/npm/validate-npm-package-name |
| vary | 1.1.2 | MIT | https://github.com/jshttp/vary |
| web-streams-polyfill | 3.3.3 | MIT | https://github.com/MattiasBuelens/web-streams-polyfill |
| which | 2.0.2 | ISC | https://github.com/isaacs/node-which |
| which | 4.0.0 | ISC | https://github.com/npm/node-which |
| wrap-ansi | 7.0.0 | MIT | https://github.com/chalk/wrap-ansi |
| wrappy | 1.0.2 | ISC | https://github.com/npm/wrappy |
| wsl-utils | 0.3.1 | MIT | https://github.com/sindresorhus/wsl-utils |
| y18n | 5.0.8 | ISC | https://github.com/yargs/y18n |
| yallist | 3.1.1 | ISC | https://github.com/isaacs/yallist |
| yargs-parser | 21.1.1 | ISC | https://github.com/yargs/yargs-parser |
| yargs | 17.7.2 | MIT | https://github.com/yargs/yargs |
| yocto-spinner | 1.2.0 | MIT | https://github.com/sindresorhus/yocto-spinner |
| yoctocolors | 2.1.2 | MIT | https://github.com/sindresorhus/yoctocolors |
| zod-to-json-schema | 3.25.2 | ISC | https://github.com/StefanTerdell/zod-to-json-schema |
| zod | 3.25.76 | MIT | https://github.com/colinhacks/zod |
| zod | 4.4.3 | MIT | https://github.com/colinhacks/zod |
| zrender | 6.1.0 | BSD-3-Clause | https://github.com/ecomfe/zrender |
| zustand | 5.0.14 | MIT | https://github.com/pmndrs/zustand |

## Página de presentación (`frontend/aquality-landing`, producción)

| Paquete | Versión | Licencia | Fuente |
|---|---|---|---|
| @jridgewell/gen-mapping | 0.3.13 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/remapping | 2.3.5 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/resolve-uri | 3.1.2 | MIT | https://github.com/jridgewell/resolve-uri |
| @jridgewell/sourcemap-codec | 1.5.5 | MIT | https://github.com/jridgewell/sourcemaps |
| @jridgewell/trace-mapping | 0.3.31 | MIT | https://github.com/jridgewell/sourcemaps |
| @oxc-project/types | 0.133.0 | MIT | https://github.com/oxc-project/oxc |
| @rolldown/binding-linux-x64-gnu | 1.0.3 | MIT | https://github.com/rolldown/rolldown |
| @rolldown/binding-linux-x64-musl | 1.0.3 | MIT | https://github.com/rolldown/rolldown |
| @rolldown/pluginutils | 1.0.1 | MIT | https://github.com/rolldown/plugins |
| @tailwindcss/node | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| @tailwindcss/oxide-linux-x64-gnu | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| @tailwindcss/oxide-linux-x64-musl | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| @tailwindcss/oxide | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| @tailwindcss/vite | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| @types/node | 24.13.2 | MIT | https://github.com/DefinitelyTyped/DefinitelyTyped |
| detect-libc | 2.1.2 | Apache-2.0 | https://github.com/lovell/detect-libc |
| enhanced-resolve | 5.21.6 | MIT | https://github.com/webpack/enhanced-resolve |
| fdir | 6.5.0 | MIT | https://github.com/thecodrr/fdir |
| framer-motion | 12.42.2 | MIT | https://github.com/motiondivision/motion |
| graceful-fs | 4.2.11 | ISC | https://github.com/isaacs/node-graceful-fs |
| jiti | 2.7.0 | MIT | https://github.com/unjs/jiti |
| lightningcss-linux-x64-gnu | 1.32.0 | MPL-2.0 | https://github.com/parcel-bundler/lightningcss |
| lightningcss-linux-x64-musl | 1.32.0 | MPL-2.0 | https://github.com/parcel-bundler/lightningcss |
| lightningcss | 1.32.0 | MPL-2.0 | https://github.com/parcel-bundler/lightningcss |
| magic-string | 0.30.21 | MIT | https://github.com/Rich-Harris/magic-string |
| motion-dom | 12.42.2 | MIT | https://github.com/motiondivision/motion |
| motion-utils | 12.39.0 | MIT | https://github.com/motiondivision/motion |
| nanoid | 3.3.12 | MIT | https://github.com/ai/nanoid |
| picocolors | 1.1.1 | ISC | https://github.com/alexeyraspopov/picocolors |
| picomatch | 4.0.4 | MIT | https://github.com/micromatch/picomatch |
| postcss | 8.5.15 | MIT | https://github.com/postcss/postcss |
| react-dom | 19.2.7 | MIT | https://github.com/facebook/react |
| react | 19.2.7 | MIT | https://github.com/facebook/react |
| rolldown | 1.0.3 | MIT | https://github.com/rolldown/rolldown |
| scheduler | 0.27.0 | MIT | https://github.com/facebook/react |
| source-map-js | 1.2.1 | BSD-3-Clause | https://github.com/7rulnik/source-map-js |
| tailwindcss | 4.3.1 | MIT | https://github.com/tailwindlabs/tailwindcss |
| tapable | 2.3.3 | MIT | https://github.com/webpack/tapable |
| tinyglobby | 0.2.17 | MIT | https://github.com/SuperchupuDev/tinyglobby |
| tslib | 2.8.1 | 0BSD | https://github.com/Microsoft/tslib |
| undici-types | 7.18.2 | MIT | https://github.com/nodejs/undici |
| vite | 8.0.16 | MIT | https://github.com/vitejs/vite |
