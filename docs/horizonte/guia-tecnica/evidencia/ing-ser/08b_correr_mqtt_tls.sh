#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: ./correr_mqtt_tls.sh
# Versiones: Python 3.14.6; aiomqtt 2.5.1, paho-mqtt 2.2.0; broker eclipse-mosquitto:2.0.23@sha256:6a332cc7a8dbe011cbc076180cbb76b37c6f0f55809682ea08e7980ef0112ad9
# Origen en el spike: mqtt2/correr_mqtt_tls.sh
# Spike ING-b2: Mosquitto 2.0.23 (digest fijado en 02-VERSIONES) con TLS + ACL. Puerto 55466.
set -u
cd "$(dirname "$0")"
IMG=eclipse-mosquitto:2.0.23@sha256:6a332cc7a8dbe011cbc076180cbb76b37c6f0f55809682ea08e7980ef0112ad9
PY=/home/claude/spikes/ing-ser/mqtt/.venv/bin/python
docker rm -f spk-ing-mosq2 >/dev/null 2>&1
rm -f conf/passwd; touch conf/passwd
docker run --rm -v "$PWD/conf:/c" "$IMG" sh -c 'mosquitto_passwd -b /c/passwd dmz_red101 cambiar-en-instalacion && mosquitto_passwd -b /c/passwd aquality_ingesta cambiar-en-instalacion && chmod 0700 /c/passwd /c/acl && chown mosquitto:mosquitto /c/passwd /c/acl' 2>&1 | grep -viE 'warning|chmod'
mkdir -p conf/tls && cp tls/ca.crt tls/servidor.crt tls/servidor.key conf/tls/
docker run -d --name spk-ing-mosq2 --memory 256m -p 55466:8883 -v "$PWD/conf:/mosquitto/config" "$IMG" >/dev/null
sleep 2
echo "# $(date -u +%FT%TZ)  imagen $IMG"
echo "# $(docker exec spk-ing-mosq2 mosquitto -h 2>&1 | head -1)"
echo "# Python $($PY -c 'import sys;print(sys.version.split()[0])')  aiomqtt $($PY -c 'import importlib.metadata as m;print(m.version("aiomqtt"))')  paho-mqtt $($PY -c 'import importlib.metadata as m;print(m.version("paho-mqtt"))')  $(openssl version | cut -d' ' -f1-2)"
echo "# comando: $PY prueba_mqtt_tls.py 55466 tls/ca.crt"
timeout 90 $PY prueba_mqtt_tls.py 55466 tls/ca.crt 2>&1
echo "== log del broker (filtrado) =="
docker logs spk-ing-mosq2 2>&1 | grep -iE "not authori|denied|error|OpenSSL|protocol|version 2" | sed -E 's/^[0-9]+: //' | sort | uniq -c | head -20
echo "== passwd: solo usuario y prefijo del algoritmo =="
sed -E 's/^([^:]+):(\$[0-9]+\$).*/\1:\2<resto omitido>/' conf/passwd
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' spk-ing-mosq2
docker rm -f spk-ing-mosq2 >/dev/null
rm -rf conf/tls conf/passwd
