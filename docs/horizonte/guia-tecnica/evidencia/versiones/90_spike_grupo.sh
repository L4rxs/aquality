#!/usr/bin/env bash
# Uso: spike_grupo.sh NN_nombre "codigo_python_de_import" paquete==ver [paquete==ver ...]
# Crea venv Python 3.14 aislado, instala versiones exactas, importa, mide tamaño y transitivas.
set -u
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
NOMBRE="$1"; CODIGO="$2"; shift 2
BASE=/home/claude/spikes/versiones/grupos/$NOMBRE
OUT=/home/claude/spikes/versiones/out/$NOMBRE.out.txt
mkdir -p "$BASE" /home/claude/spikes/versiones/out
cd "$BASE"
{
echo "# Spike VERSIONES — $NOMBRE"
echo "# Fecha: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "# Comando: uv venv --python 3.14 .venv && uv pip install --python .venv/bin/python $*"
rm -rf .venv
uv venv -q --python 3.14 .venv 2>&1
echo "# Python: $(.venv/bin/python -VV)"
echo "## Instalación"
INI=$(date +%s)
if uv pip install --python .venv/bin/python "$@" 2>&1 | tail -n 25; then :; fi
echo "# segundos de instalación: $(( $(date +%s) - INI ))"
echo "## Import"
.venv/bin/python -I -c "$CODIGO" 2>&1 | tail -n 30
echo "# código de salida del import: ${PIPESTATUS[0]}"
echo "## Peso"
echo "du -sh .venv/lib/python3.14/site-packages: $(du -sh .venv/lib/python3.14/site-packages | cut -f1)"
echo "du -sm (MB): $(du -sm .venv/lib/python3.14/site-packages | cut -f1)"
N=$(uv pip list --python .venv/bin/python 2>/dev/null | tail -n +3 | wc -l)
echo "uv pip list | tail -n +3 | wc -l (paquetes instalados, incluido el propio): $N"
echo "## Paquetes resueltos"
uv pip list --python .venv/bin/python 2>/dev/null | tail -n +3 | awk '{print $1"=="$2}' | tr '\n' ' '
echo
} > "$OUT" 2>&1
echo "listo $NOMBRE -> $OUT"
