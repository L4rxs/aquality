#!/usr/bin/env bash
# Base limpia (sin datos de las pruebas) para los esquemas y consultar_norma.
set -euo pipefail
cd /home/claude/spikes/e5/repo
export PGPASSWORD=cambiar-en-instalacion PYTHONPATH=src:.
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aq_e5_consulta
PY=/home/claude/spikes/e5/.venv/bin/python
psql -h localhost -p 55520 -U aquality -d postgres -qc "DROP DATABASE IF EXISTS aq_e5_consulta WITH (FORCE)" -c "CREATE DATABASE aq_e5_consulta"
$PY -m alembic upgrade head 2>&1 | grep -cE "Running upgrade" | sed 's/^/migraciones aplicadas: /'
$PY /home/claude/spikes/e5/esquemas_e5.py
