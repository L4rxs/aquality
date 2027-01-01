#!/usr/bin/env bash
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
# =============================================================================
# Genera los archivos de bloqueo de Python (F26): versiones exactas y huellas
# SHA-256 de todas las dependencias, directas y transitivas. Un bloqueo por imagen,
# más el de CI y el del banco de evaluación:
#
#   requirements-api.lock        imagen `api` (API, workers, init, beat, flower)
#                                = requirements-core.txt + requirements-sim.txt
#   requirements-worker-ml.lock  imagen `worker-ml` = lo anterior + requirements-ml.txt
#                                (PyTorch CPU); las versiones compartidas son las
#                                mismas que en requirements-api.lock
#   requirements-dev.lock        CI y desarrollo = todo + requirements-dev.txt
#   requirements-eval.lock       banco de evaluación de IA (E2c), en su propio entorno
#                                virtual: sin `-c`, no comparte versiones con los demás
#                                ni va en ninguna imagen
#
# Los rangos solo viven en los requirements-*.txt (archivos de origen). Para
# subir una versión: cambiar el rango, correr este script y revisar el diff.
# Las imágenes instalan con `pip install --require-hashes` (Dockerfile.prod).
#
# Uso: scripts/bloquear_dependencias.sh            # regenera los cuatro
#      scripts/bloquear_dependencias.sh --upgrade  # además sube a lo último del rango
# Requiere uv (https://docs.astral.sh/uv/).
# =============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON_VERSION="3.14"
TORCH_INDEX_URL="${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cpu}"
EXTRA=("$@")
COMUNES=(--generate-hashes --universal --python-version "$PYTHON_VERSION" --no-header --quiet)

compilar() {
  local salida="$1"; shift
  # uv conserva las versiones que ya están en el archivo de salida (salvo con --upgrade): agregar una
  # dependencia no sube las demás. Por eso se le da una copia del bloqueo actual, no una salida vacía.
  if [[ -f "$salida" ]]; then cp "$salida" "$salida.tmp"; else rm -f "$salida.tmp"; fi
  uv pip compile "${COMUNES[@]}" "${EXTRA[@]}" --output-file "$salida.tmp" "$@" >/dev/null
  {
    echo "# Archivo de bloqueo generado por scripts/bloquear_dependencias.sh (F26). No editar a mano."
    echo "# Python $PYTHON_VERSION. Instalar con: pip install --require-hashes --no-deps -r $salida"
    cat "$salida.tmp"
  } > "$salida.nuevo"
  rm -f "$salida.tmp"
  mv "$salida.nuevo" "$salida"
  echo "$salida: $(grep -c '==' "$salida") paquetes"
}

compilar requirements-api.lock requirements-core.txt requirements-sim.txt
# PyTorch del índice de CPU (evita ~4 GB de CUDA); el resto queda con las
# versiones de la imagen api (restricciones).
compilar requirements-worker-ml.lock --extra-index-url "$TORCH_INDEX_URL" --index-strategy unsafe-best-match \
  -c requirements-api.lock requirements-core.txt requirements-sim.txt requirements-ml.txt
compilar requirements-dev.lock --extra-index-url "$TORCH_INDEX_URL" --index-strategy unsafe-best-match \
  -c requirements-worker-ml.lock requirements-core.txt requirements-sim.txt requirements-ml.txt requirements-dev.txt
# Aislado a propósito: ni restringe a los otros tres ni ellos a él.
compilar requirements-eval.lock requirements-eval.txt
