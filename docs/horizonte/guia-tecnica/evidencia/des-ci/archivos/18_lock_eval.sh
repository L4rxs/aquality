#!/usr/bin/env bash
# Spike DES-CI 18: bloqueo propio del banco EVA con las MISMAS opciones que
# scripts/bloquear_dependencias.sh (F26): --generate-hashes --universal --python-version 3.14,
# sin -c requirements-api.lock (G-VER-15). Luego instalación con --require-hashes --no-deps
# en un venv limpio de CPython 3.14 e import de inspect_ai y openai, sin red para el banco.
set -euo pipefail
cd "$(dirname "$0")/../lock-eval"
{
  echo "# Archivo de bloqueo generado por scripts/bloquear_dependencias.sh (F26). No editar a mano."
  echo "# Python 3.14. Instalar con: pip install --require-hashes --no-deps -r requirements-eval.lock"
  uv pip compile --generate-hashes --universal --python-version 3.14 --no-header --quiet requirements-eval.txt
} > requirements-eval.lock
echo "requirements-eval.lock: $(grep -c '==' requirements-eval.lock) paquetes; $(wc -c < requirements-eval.lock) bytes"
grep -E '^(inspect-ai|openai|tiktoken|boto3|botocore|aiobotocore|pydantic|httpx|textual|debugpy)==' requirements-eval.lock || true
rm -rf .venv && uv venv -q --python 3.14 .venv
.venv/bin/python --version
uv pip install -q --python .venv/bin/python --require-hashes --no-deps -r requirements-eval.lock
.venv/bin/python -c 'import importlib.metadata as m, inspect_ai, openai; print("import OK: inspect_ai", m.version("inspect-ai"), "· openai", m.version("openai"))'
.venv/bin/python -m pip --version >/dev/null 2>&1 || true
uv pip check --python .venv/bin/python
du -sm .venv | awk '{print "venv:", $1, "MB"}'
echo "== ¿choca con el lock de la api? (mismo método que G-VER-14: -c requirements-api.lock)"
set +e
uv pip compile --universal --python-version 3.14 --no-header --quiet requirements-eval.txt \
  -c /home/claude/aquality/requirements-api.lock -o /dev/null 2>&1 | grep -E 'unsatisfiable|depends on' | head -3
set -e
