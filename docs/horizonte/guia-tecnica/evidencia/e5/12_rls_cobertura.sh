#!/usr/bin/env bash
# Spike E5-12: la prueba existente de cobertura de RLS sigue pasando con las tablas E5 (base en head tras 10c).
cd /home/claude/spikes/e5/repo
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aquality REDIS_URL=redis://localhost:55521/0 APP_ENV=test PYTHONPATH=src:. RLS_POR_DEFECTO=sistema
export SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_hex(32))")
PY=/home/claude/spikes/e5/.venv/bin/python
$PY -m alembic current 2>&1 | tail -1
$PY -m pytest -q -o addopts="" -p no:cacheprovider -W ignore::DeprecationWarning "tests/test_f13_organizaciones.py::TestEsquema::test_toda_tabla_con_datos_de_organizacion_tiene_rls" 2>&1 | tail -1
