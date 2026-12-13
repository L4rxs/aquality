#!/usr/bin/env bash
# Como tests/test_f13_organizaciones.py: bajar desde head (con los datos que dejaron las pruebas) y volver a subir.
set -euo pipefail
cd /home/claude/spikes/e5/repo
export PGPASSWORD=cambiar-en-instalacion
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aquality
PY=/home/claude/spikes/e5/.venv/bin/python
export PYTHONPATH=src:.
echo "## filas antes de bajar"; psql -h localhost -p 55520 -U aquality -d aquality -Atc "select 'borradores_agente', count(*) from borradores_agente union all select 'ordenes', count(*) from ordenes union all select 'normas_articulos', count(*) from normas_articulos"
echo "## alembic downgrade 0020_presion_baja_alarma"; $PY -m alembic downgrade 0020_presion_baja_alarma 2>&1 | grep -E "Running downgrade" | sed 's/^.*Running/Running/'
docker exec spk-e5-pg pg_dump -U aquality -d aquality -s --no-owner --no-privileges > /tmp/e5_esquema_bajado.sql
echo "## diferencias de esquema: 0020 original vs 0020 tras bajar (diff -u, solo líneas +/-)"
{ diff -u /tmp/e5_esquema_0020.sql /tmp/e5_esquema_bajado.sql || true; } | grep -E '^[+-]' | grep -vE '^(\+\+\+|---|[+-]\\(un)?restrict )' || echo "(sin diferencias)"
echo "## alembic downgrade 0014_gestion_usuarios"; $PY -m alembic downgrade 0014_gestion_usuarios 2>&1 | grep -cE "Running downgrade" | sed 's/^/pasos de bajada: /'
echo "## alembic upgrade head (las filas de ordenes que dejó la bajada hacen abortar 9003 a propósito)"
$PY -m alembic upgrade head 2>&1 | grep -E "Running upgrade|RaiseException" | sed 's/^.*Running/Running/' | cut -c1-120 || true
$PY -m alembic current 2>&1 | tail -1
echo "## se exportan/vacían las órdenes de prueba y se vuelve a subir"
psql -h localhost -p 55520 -U aquality -d aquality -Atc "DELETE FROM ordenes RETURNING id"
$PY -m alembic upgrade head 2>&1 | grep -E "Running upgrade" | sed 's/^.*Running/Running/' | cut -c1-120
$PY -m alembic current 2>&1 | tail -1
