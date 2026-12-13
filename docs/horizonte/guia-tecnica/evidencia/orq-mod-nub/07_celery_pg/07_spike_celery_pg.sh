#!/usr/bin/env bash
# Spike 07: cola Celery `agentes` + PostgreSQL 18 (postgis/postgis:18-3.6) + Valkey 9.0.8 + MCP + aprobación con reautenticación.
set -u; cd "$(dirname "$0")"; PY=/home/claude/spikes/orq-mod-nub/.venv/bin/python; CEL=/home/claude/spikes/orq-mod-nub/.venv/bin/celery
echo "# fecha: $(date -u +%FT%TZ)"; echo "# python: $($PY --version)"
echo "# paquetes: $(uv pip list --python $PY 2>/dev/null | grep -E '^(pydantic-ai-slim|mcp|celery|redis|psycopg|psycopg-binary) ' | tr -s ' ' | tr '\n' ';')"
docker rm -f spk-orq-pg spk-orq-valkey >/dev/null 2>&1
docker run -d --name spk-orq-pg --memory 1g -e POSTGRES_PASSWORD=cambiar-en-instalacion -p 127.0.0.1:55423:5432 postgis/postgis:18-3.6 >/dev/null
docker run -d --name spk-orq-valkey --memory 256m -p 127.0.0.1:55424:6379 valkey/valkey:9.0.8-alpine >/dev/null
for i in $(seq 1 40); do docker exec spk-orq-pg pg_isready -U postgres -q && break; sleep 1; done; sleep 2
echo "# postgres: $(docker exec spk-orq-pg psql -U postgres -tAc 'select version()' | cut -c1-40)"
P="docker exec -i spk-orq-pg psql -U postgres -v ON_ERROR_STOP=1 -q"
echo "== migración: base mínima + upgrade + downgrade + upgrade =="
$P < 00_base_minima.sql && $P < 01_mig_E3_1_asistente.sql && $P < 02_mig_E3_1_asistente_down.sql && $P < 01_mig_E3_1_asistente.sql && echo "upgrade/downgrade/upgrade OK"
$P -c "\dt asistente_*" -c "\dt ia_nube_*"
export SPK_DSN="postgresql://postgres:cambiar-en-instalacion@127.0.0.1:55423/postgres" SPK_BROKER="redis://127.0.0.1:55424/0" SPK_URL_MCP="http://127.0.0.1:55421/mcp"
export PYDANTIC_AI_NO_VERSION_CHECK=1 PYDANTIC_AI_NO_BANNER=1 FASTMCP_CHECK_FOR_UPDATES=off
REG=$(mktemp)
$PY ../servidor_mcp_spike.py 55421 "$REG" >/dev/null 2>&1 & SMCP=$!
$CEL -A tareas_spike worker --queues=agentes --concurrency=1 --pool=prefork --loglevel=warning --max-tasks-per-child=20 > /tmp/spk_orq_worker.log 2>&1 & W=$!
sleep 6
$PY conductor.py
echo; echo "== ejecuciones registradas por el servidor MCP (por flujo: aprobado = 2, rechazado = 1) =="
cut -c1-120 "$REG"
kill $W $SMCP; wait 2>/dev/null
echo "== errores en el log del worker: $(grep -ci 'error\|traceback' /tmp/spk_orq_worker.log) =="
docker rm -f spk-orq-pg spk-orq-valkey >/dev/null; rm -f "$REG"; echo "limpio: $(docker ps -a --filter name=spk-orq -q | wc -l)"
