#!/usr/bin/env bash
# Spike 02: PydanticAI 2.81.0 + servidor MCP propio (SDK mcp 2.3.0) + aprobación diferida entre procesos.
set -u
cd "$(dirname "$0")"
PY=.venv/bin/python
PUERTO=55421
echo "# fecha: $(date -u +%FT%TZ)"
echo "# python: $($PY --version)"
echo "# paquetes: $(uv pip list --python $PY 2>/dev/null | grep -E '^(pydantic-ai-slim|mcp|fastmcp-slim|openai|pydantic) ' | tr -s ' ' | tr '\n' ';')"
echo "# entorno: PYDANTIC_AI_NO_VERSION_CHECK=1 PYDANTIC_AI_NO_BANNER=1 (fijados en agente_spike.py)"
REG=$(mktemp); rm -f "$REG"; touch "$REG"
$PY servidor_mcp_spike.py $PUERTO "$REG" & SRV=$!
sleep 3
URL=http://127.0.0.1:$PUERTO/mcp
echo; echo "== 0. Sin token el servidor MCP responde 401 =="
curl -s -o /dev/null -w '%{http_code}\n' -X POST $URL -H 'content-type: application/json' -d '{}'
echo; echo "== 1. Proceso A: corre hasta pedir aprobación =="
$PY proceso_a_pide_aprobacion.py $URL /tmp/spk_orq_estado.json "$REG"
echo; echo "== 2. Proceso B (otro proceso): reanuda APROBANDO =="
cp "$REG" "$REG.antes"
$PY proceso_b_reanuda.py $URL /tmp/spk_orq_estado.json aprobar "$REG"
echo; echo "== 3. Proceso C (otro proceso, mismo estado guardado): reanuda RECHAZANDO =="
cp "$REG.antes" "$REG"
$PY proceso_b_reanuda.py $URL /tmp/spk_orq_estado.json rechazar "$REG"
echo; echo "== 4. Extracto del estado serializado (primeros 600 caracteres) =="
head -c 600 /tmp/spk_orq_estado.json; echo
kill $SRV; wait $SRV 2>/dev/null
rm -f "$REG" "$REG.antes"
