#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: ./correr.sh partman 55461 spk-ser-partman | ./correr.sh tsdb 55462 spk-ser-tsdb
# Versiones: Python 3.14.6; alembic 1.20.1, sqlalchemy 2.1.9, psycopg 3.3.9
# Origen en el spike: alembic_e4/correr.sh
# Spike E4: base aq limpia -> cadena real 0001-0020 -> semilla -> 0021-0025 de E0 (evidencia e0) + {{MIG:E4:1}} + {{MIG:E4:2}} de la ruta -> verificación
# Uso: ./correr.sh partman 55461 spk-ser-partman | ./correr.sh tsdb 55462 spk-ser-tsdb
set -euo pipefail
RUTA=$1; PUERTO=$2; CONT=$3
cd "$(dirname "$0")"
PY=/home/claude/spikes/ing-ser/ser/.venv/bin/python
export DATABASE_URL=postgresql://postgres:cambiar-en-instalacion@127.0.0.1:$PUERTO/aq
docker exec "$CONT" psql -U postgres -qc "DROP DATABASE IF EXISTS aq WITH (FORCE)" -c "CREATE DATABASE aq"
rm -f alembic/versions/e402_*.py
$PY -m alembic upgrade 0020_presion_baja_alarma 2>&1 | tail -1
docker cp semilla_previa.sql "$CONT":/tmp/ && docker exec "$CONT" psql -U postgres -d aq -q -f /tmp/semilla_previa.sql
cp rutas/$RUTA/e402_*.py alembic/versions/
$PY -m alembic upgrade head 2>&1 | grep -E "Running upgrade (0020|002[1-5]|e4)|rror" | cut -c1-160
rm -f alembic/versions/e402_*.py
$PY verificar_e4.py "$RUTA" "$PUERTO"
