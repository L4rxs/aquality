#!/usr/bin/env bash
set -u; cd "$(dirname "$0")"; PY=.venv/bin/python
echo "# fecha: $(date -u +%FT%TZ)"; echo "# python: $($PY --version)"
echo "# paquetes: $(uv pip list --python $PY 2>/dev/null | grep -E '^(pydantic-ai-slim|mcp|openai|fastapi|uvicorn) ' | tr -s ' ' | tr '\n' ';')"
R1=$(mktemp); R2=$(mktemp)
$PY servidor_mcp_spike.py 55421 "$R1" >/dev/null 2>&1 & S1=$!
$PY stub_openai.py 55422 "$R2" & S2=$!
sleep 3
$PY 04_cableado_openai_compatible.py http://127.0.0.1:55422/v1 http://127.0.0.1:55421/mcp "$R2"
echo "ejecuciones MCP: $(wc -l < "$R1")"
kill $S1 $S2; wait 2>/dev/null; rm -f "$R1" "$R2"
