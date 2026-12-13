#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: ./correr_opcua.sh
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/correr_opcua.sh
# Spike ING-a: servidor OPC UA de prueba + endpoint FastAPI + lector de solo lectura.
set -u
cd "$(dirname "$0")"
PY=.venv/bin/python
OPC=55464; API=55465
export SPK_TOKEN=$($PY -c 'import secrets;print(secrets.token_urlsafe(32))')
export SPK_TOKEN_SHA256=$(printf %s "$SPK_TOKEN" | sha256sum | cut -d' ' -f1)
echo "# $(date -u +%FT%TZ)  Python $($PY -c 'import sys;print(sys.version.split()[0])')  asyncua $($PY -c 'import importlib.metadata as m;print(m.version("asyncua"))')  fastapi $($PY -c 'import importlib.metadata as m;print(m.version("fastapi"))')  httpx $($PY -c 'import importlib.metadata as m;print(m.version("httpx"))')  cryptography $($PY -c 'import importlib.metadata as m;print(m.version("cryptography"))')"
echo "# token: generado al vuelo; el endpoint solo conoce su SHA-256 (prefijo ${SPK_TOKEN_SHA256:0:8}…)"
$PY gen_cert_cliente.py
$PY servidor_prueba.py $OPC > /tmp/spk_opc_srv.log 2>&1 & SRV=$!
.venv/bin/uvicorn endpoint_prueba:app --host 127.0.0.1 --port $API --log-level warning > /tmp/spk_api.log 2>&1 & APIP=$!
for i in $(seq 30); do grep -q SERVIDOR_LISTO /tmp/spk_opc_srv.log && break; sleep 0.5; done
grep SERVIDOR_LISTO /tmp/spk_opc_srv.log
sleep 1
echo "== 1. lector de solo lectura: lee, se suscribe, empuja lotes =="
timeout 60 $PY lector_solo_lectura.py opc.tcp://127.0.0.1:$OPC/scada/ http://127.0.0.1:$API/api/v1/telemetria/lotes 8 2>&1 | grep -v "^WARNING\|DeprecationWarning"
echo "== 2. prueba negativa de escritura =="
timeout 60 $PY prueba_escritura.py opc.tcp://127.0.0.1:$OPC/scada/ 2>&1 | grep -E "lector|operador|sin cifrado"
echo "== 3. grep de llamadas de escritura en el lector =="
grep -nE "write_|set_value|call_method|add_(node|variable|object|reference)|delete_nodes|set_writable" lector_solo_lectura.py || echo "lector_solo_lectura.py: 0 coincidencias de escritura"
kill $SRV $APIP 2>/dev/null; wait 2>/dev/null
echo "== log del servidor (rechazos) =="
grep -iE "denied|BadUserAccess|error" /tmp/spk_opc_srv.log | sort | uniq -c | head
