#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: ./correr_e2e.sh
# Versiones: conector: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1; API: Python 3.14.6; fastapi 0.165.1, starlette 1.10.0, pydantic 2.14.4, sqlalchemy 2.1.9, alembic 1.20.1, psycopg 3.3.9, pytest 9.2.0, httpx 0.29.0, uvicorn 0.55.0
# Origen en el spike: e2e/correr_e2e.sh
# Spike E4 e2e: servidor OPC UA de prueba -> lector de solo lectura (DMZ) -> POST /api/v1/telemetria/ingesta (repo_e4).
set -u
cd "$(dirname "$0")"
OPCPY=/home/claude/spikes/ing-ser/opcua/.venv/bin/python
APPPY=/home/claude/spikes/e0/.venv/bin/python
OPC=55464; API=55469
REPO=/home/claude/spikes/ing-ser/repo_e4
echo "# $(date -u +%FT%TZ)  conector: Python $($OPCPY -c 'import sys;print(sys.version.split()[0])') asyncua $($OPCPY -c 'import importlib.metadata as m;print(m.version("asyncua"))') httpx $($OPCPY -c 'import importlib.metadata as m;print(m.version("httpx"))')"
echo "# API: Python $($APPPY -c 'import sys;print(sys.version.split()[0])') fastapi $($APPPY -c 'import importlib.metadata as m;print(m.version("fastapi"))') uvicorn $($APPPY -c 'import importlib.metadata as m;print(m.version("uvicorn"))'); BD spk-ing-pg (ruta pg_partman)"
( cd $REPO && source env.sh && cd src && exec $APPPY -m uvicorn api.main:app --host 127.0.0.1 --port $API --log-level warning ) > /tmp/spk_e2e_api.log 2>&1 & APIP=$!
( cd /home/claude/spikes/ing-ser/opcua && exec $OPCPY servidor_prueba.py $OPC ) > /tmp/spk_e2e_opc.log 2>&1 & SRV=$!
export SPK_TOKEN=$(cd $REPO && source env.sh && cd src && PYTHONPATH=.:$PYTHONPATH $APPPY /home/claude/spikes/ing-ser/e2e/crear_cuenta.py crear 2>/dev/null | tail -1)
echo "# token de cuenta de servicio: prefijo ${SPK_TOKEN:0:4}… (resto no se imprime)"
for i in $(seq 40); do grep -q SERVIDOR_LISTO /tmp/spk_e2e_opc.log && curl -s -o /dev/null http://127.0.0.1:$API/docs && break; sleep 0.5; done
ANTES=$(docker exec spk-ing-pg psql -U aquality_app -d aquality -Atc "select count(*) from telemetria_raw where nodo_id='BQ_BELLA_VISTA' and calidad_origen is not null")
echo "filas con calidad_origen antes: $ANTES"
timeout 60 $OPCPY lector_a_aquality.py opc.tcp://127.0.0.1:$OPC/scada/ http://127.0.0.1:$API/api/v1/telemetria/ingesta 8 2>&1 | grep -v "^WARNING\|DeprecationWarning"
docker exec spk-ing-pg psql -U aquality_app -d aquality -Atc "select 'filas con calidad_origen después: '||count(*) from telemetria_raw where nodo_id='BQ_BELLA_VISTA' and calidad_origen is not null" \
  -c "select 'telemetria_lotes del conector: '||count(*)||' lotes, '||sum(aceptadas)||' aceptadas, '||sum(duplicadas)||' duplicadas' from telemetria_lotes where conector='spk-e2e/asyncua-2.2.0'"
grep -nE "write_|set_value|call_method|add_(node|variable|object|reference)|delete_nodes|set_writable" lector_a_aquality.py || echo "lector_a_aquality.py: 0 llamadas de escritura"
(cd $REPO && source env.sh && cd src && PYTHONPATH=.:$PYTHONPATH $APPPY /home/claude/spikes/ing-ser/e2e/crear_cuenta.py revocar 2>/dev/null | tail -1)
kill $APIP $SRV 2>/dev/null; wait 2>/dev/null
