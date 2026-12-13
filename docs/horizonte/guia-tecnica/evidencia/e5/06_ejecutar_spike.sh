#!/usr/bin/env bash
# Spike E5: base nueva → cadena Alembic del repo (0001..0020) → E0 (0021..0025, de evidencia/e0/migraciones) → E5 (9001..9003) → rol RLS → pruebas.
set -euo pipefail
cd /home/claude/spikes/e5/repo
export PGPASSWORD=cambiar-en-instalacion
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aquality
PY=/home/claude/spikes/e5/.venv/bin/python
export PYTHONPATH=src:.
psql -h localhost -p 55520 -U aquality -d postgres -qc "DROP DATABASE IF EXISTS aquality WITH (FORCE)" -c "CREATE DATABASE aquality"
echo "## alembic upgrade 0020_presion_baja_alarma"; $PY -m alembic upgrade 0020_presion_baja_alarma 2>&1 | tail -1
docker exec spk-e5-pg pg_dump -U aquality -d aquality -s --no-owner --no-privileges > /tmp/e5_esquema_0020.sql
echo "## alembic upgrade head (E0: 0021..0025; E5: 9001, 9002, 9003)"; $PY -m alembic upgrade head 2>&1 | grep -E "Running upgrade" | sed 's/^.*Running/Running/'
echo "## preparar_rls (src/scripts/migraciones.py)"; $PY -c "import os; from scripts.migraciones import preparar_rls; print(preparar_rls(os.environ['DATABASE_URL']))"
echo "## alembic current"; $PY -m alembic current 2>&1 | tail -1
echo "## pruebas"; $PY /home/claude/spikes/e5/pruebas_e5.py
