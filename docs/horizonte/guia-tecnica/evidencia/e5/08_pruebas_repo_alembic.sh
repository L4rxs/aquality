#!/usr/bin/env bash
# Pruebas del propio repo que tocan la cadena Alembic, con las migraciones E0 (0021..0025) y E5 (9001..9003) añadidas.
set -uo pipefail
cd /home/claude/spikes/e5/repo
export PATH=/home/claude/spikes/e5/bin:$PATH   # pg_dump/pg_restore 18 del contenedor
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aquality PYTHONPATH=src:. RLS_POR_DEFECTO=sistema
export SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_hex(32))")   # aleatoria, solo para importar api.core.security
PY=/home/claude/spikes/e5/.venv/bin/python
echo "## pytest --noconftest tests/test_f13_organizaciones.py::TestMigracionF27b tests/test_f09_alembic.py"
$PY -m pytest -q --noconftest -p no:cacheprovider -W ignore::DeprecationWarning "tests/test_f13_organizaciones.py::TestMigracionF27b" tests/test_f09_alembic.py 2>&1 | tail -3
echo "## python -m scripts.comparar_esquemas --url-admin .../postgres (paso de CI)"
$PY -m scripts.comparar_esquemas --url-admin postgresql://aquality:cambiar-en-instalacion@localhost:55520/postgres 2>&1 | grep -v "DeprecationWarning\|warn_deprecated" | tail -5
