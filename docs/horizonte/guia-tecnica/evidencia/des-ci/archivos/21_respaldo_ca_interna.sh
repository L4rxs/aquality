#!/usr/bin/env bash
# Spike DES-CI 21: la CA interna de Caddy vive en el volumen de datos (/data/caddy/pki).
# a) recrear el contenedor con el MISMO volumen conserva la raíz (misma huella);
# b) con un volumen NUEVO, Caddy crea otra raíz (los clientes que confiaban en la
#    anterior dejan de confiar);
# c) restaurar un tar de /data/caddy/pki en un volumen nuevo recupera la raíz original.
# Sin red (--network none): local_certs no necesita salida.
set -euo pipefail
DIR="$(cd "$(dirname "$0")/../ca-respaldo" && pwd)"
IMG=caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0
limpiar() { docker rm -f spk-des-ca >/dev/null 2>&1 || true; }
arrancar() { limpiar; docker run -d --name spk-des-ca --network none --memory 256m -v "$DIR/Caddyfile:/etc/caddy/Caddyfile:ro" -v "$1:/data" "$IMG" >/dev/null
  for i in $(seq 30); do docker exec spk-des-ca test -f /data/caddy/pki/authorities/local/root.crt 2>/dev/null && break; sleep 1; done; sleep 2; }
huella() { docker exec spk-des-ca cat /data/caddy/pki/authorities/local/root.crt | openssl x509 -noout -fingerprint -sha256 | cut -d= -f2; }
for v in spk-des-ca-v1 spk-des-ca-v2 spk-des-ca-v3; do docker volume rm -f "$v" >/dev/null 2>&1 || true; done
echo "== a) volumen v1, primer arranque"; arrancar spk-des-ca-v1; H1=$(huella); echo "raíz v1: $H1"
docker exec spk-des-ca ls /data/caddy/certificates/local/ 2>/dev/null | head -3
echo "== a) recrear el contenedor con el mismo volumen"; arrancar spk-des-ca-v1; H1b=$(huella); echo "raíz v1 tras recrear: $H1b"; [ "$H1" = "$H1b" ] && echo "MISMA raíz (correcto)"
echo "== respaldo de /data/caddy/pki (tar a stdout; propuesta G-DES: cifrarlo con age como el resto del respaldo)"
docker exec spk-des-ca tar -C /data/caddy -cf - pki > /tmp/spk-des-pki.tar; echo "tar: $(tar -tf /tmp/spk-des-pki.tar | wc -l) entradas"
echo "== b) volumen nuevo v2 sin restaurar"; arrancar spk-des-ca-v2; H2=$(huella); echo "raíz v2: $H2"; [ "$H1" != "$H2" ] && echo "OTRA raíz (los clientes deben volver a confiar)"
echo "== c) volumen nuevo v3 con el tar restaurado antes de arrancar"
docker run --rm --network none -v spk-des-ca-v3:/data -v /tmp/spk-des-pki.tar:/pki.tar:ro "$IMG" sh -c 'mkdir -p /data/caddy && tar -C /data/caddy -xf /pki.tar'
arrancar spk-des-ca-v3; H3=$(huella); echo "raíz v3: $H3"; [ "$H1" = "$H3" ] && echo "MISMA raíz que v1 (restauración correcta)"
limpiar; rm -f /tmp/spk-des-pki.tar
for v in spk-des-ca-v1 spk-des-ca-v2 spk-des-ca-v3; do docker volume rm -f "$v" >/dev/null; done
