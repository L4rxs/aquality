#!/usr/bin/env bash
# Spike E5-10: pruebas de firma, aval y excepción del propio repo con las migraciones E0+E5 aplicadas.
# Uso: pytest_firma.sh <sin_parche|con_parche> [revisión destino; por defecto head]
#  Con 0025_vistas_bi se obtiene la línea base sin E5 (solo E0) para comparar fallos.
#  sin_parche: firma.reautenticar tal como está en f9e802d (no fija app.reautenticacion)
#  con_parche: firma.reautenticar fija app.reautenticacion (local a la transacción) tras validar la contraseña
set -uo pipefail
cd /home/claude/spikes/e5/repo
export PGPASSWORD=cambiar-en-instalacion
export DATABASE_URL=postgresql://aquality:cambiar-en-instalacion@localhost:55520/aquality
export REDIS_URL=redis://localhost:55521/0 APP_ENV=test PYTHONPATH=src:. RLS_POR_DEFECTO=sistema
export SECRET_KEY=$(python3 -c "import secrets;print(secrets.token_hex(32))")
export PATH=/home/claude/spikes/e5/bin:$PATH
PY=/home/claude/spikes/e5/.venv/bin/python
cp /home/claude/spikes/e5/firma/firma_original.py src/api/services/firma.py
if [ "$1" = "con_parche" ]; then patch -s -p1 < /home/claude/spikes/e5/firma/reautenticar.patch; fi
echo "## firma.reautenticar: $1"; grep -n "app.reautenticacion" src/api/services/firma.py || echo "(no fija app.reautenticacion)"
psql -h localhost -p 55520 -U aquality -d postgres -qc "DROP DATABASE IF EXISTS aquality WITH (FORCE)" -c "CREATE DATABASE aquality"
REV=${2:-head}; echo "alembic upgrade $REV"
$PY -m alembic upgrade "$REV" 2>&1 | grep -cE "Running upgrade" | sed 's/^/migraciones aplicadas: /'
$PY -c "import os; from scripts.migraciones import preparar_rls; print('preparar_rls', preparar_rls(os.environ['DATABASE_URL']))"
echo "## pytest tests/test_f27_firma.py tests/test_f27_aval.py tests/test_f24c_impacto.py tests/test_f27_reglas.py tests/test_f27b_acoplados.py tests/test_f24c_presion_baja.py tests/test_f10a_servicios.py"
$PY -m pytest -q -o addopts="" -p no:cacheprovider -W ignore::DeprecationWarning tests/test_f27_firma.py tests/test_f27_aval.py tests/test_f24c_impacto.py tests/test_f27_reglas.py tests/test_f27b_acoplados.py tests/test_f24c_presion_baja.py tests/test_f10a_servicios.py -rf 2>&1 > /tmp/e5_pytest_firma.log; grep -E "^FAILED|^ERROR tests|passed|failed" /tmp/e5_pytest_firma.log | sort | cut -c1-160; echo "líneas con firma_sin_reautenticacion en la salida: $(grep -c firma_sin_reautenticacion /tmp/e5_pytest_firma.log)"
cp /home/claude/spikes/e5/firma/firma_original.py src/api/services/firma.py
