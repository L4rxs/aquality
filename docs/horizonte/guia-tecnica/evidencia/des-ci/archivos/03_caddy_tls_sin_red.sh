#!/usr/bin/env bash
# Spike DES-CI 03: Caddy 2.11.9 (imagen del repo, cargada desde el paquete) sirve HTTPS
# en el daemon sin Internet (spk-des-dind, red --internal):
#   55480 → Caddyfile del repo + `local_certs` (CA interna de Caddy, sin ACME)
#   55481 → Caddyfile del repo + `tls cert key` con un certificado "del operador" (sintético)
set -euo pipefail
DIR="$(cd "${1:?carpeta caddy-spike}" && pwd)"
DIND=spk-des-dind
NOMBRE=aquality.operador.internal
docker exec "$DIND" rm -rf /spike && docker exec "$DIND" mkdir -p /spike
docker cp "$DIR/." "$DIND:/spike/"
echo "== compose config (valida el YAML) y up sin descargas (--pull never)"
docker exec -w /spike "$DIND" docker compose config --quiet && echo "config OK"
docker exec -w /spike "$DIND" docker compose up -d --pull never 2>&1 | tail -5
sleep 6
docker exec -w /spike "$DIND" docker compose ps --format '{{.Name}} {{.Status}} {{.Ports}}'
echo "== logs de spk-des-caddy (CA interna): líneas con pki/tls/acme/error"
docker exec "$DIND" docker logs spk-des-caddy 2>&1 | grep -Eio '"logger":"[a-z._]+"[^}]{0,160}' | grep -Ei 'pki|tls|acme|error|warn' | head -20
echo "== ¿algún intento ACME? (debe ser 0)"
docker exec "$DIND" sh -c 'docker logs spk-des-caddy 2>&1 | grep -ci "acme-v02\|letsencrypt\|zerossl" || true'
echo "== raíz de la CA interna (ruta del volumen de datos de Caddy)"
docker exec "$DIND" docker exec spk-des-caddy ls /data/caddy/pki/authorities/local/
docker exec "$DIND" docker exec spk-des-caddy cat /data/caddy/pki/authorities/local/root.crt > "$DIR/../raiz-interna.crt"
openssl x509 -in "$DIR/../raiz-interna.crt" -noout -subject -issuer -dates
IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$DIND")
echo "== cliente en la LAN del operador (anfitrión → $IP), DNS interno simulado con --resolve"
echo "-- 55480 (local_certs), verificando con la raíz interna:"
curl --noproxy "*" -sS --resolve "$NOMBRE:55480:$IP" --cacert "$DIR/../raiz-interna.crt" "https://$NOMBRE:55480/health" -w '\nHTTP %{http_code} · TLS %{ssl_verify_result} (0 = verificado)\n'
echo "-- certificado servido en 55480:"
echo | openssl s_client -connect "$IP:55480" -servername "$NOMBRE" 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
echo "-- 55480 sin la raíz (debe fallar la verificación):"
curl --noproxy "*" -sS --resolve "$NOMBRE:55480:$IP" "https://$NOMBRE:55480/health" -o /dev/null 2>&1 | head -1 || true
echo "-- 55481 (certificado del operador), verificando con la CA del operador:"
curl --noproxy "*" -sS --resolve "$NOMBRE:55481:$IP" --cacert "$DIR/certs/ca.crt" "https://$NOMBRE:55481/health" -w '\nHTTP %{http_code} · TLS %{ssl_verify_result}\n'
echo | openssl s_client -connect "$IP:55481" -servername "$NOMBRE" 2>/dev/null | openssl x509 -noout -subject -issuer
echo "-- cabeceras de seguridad del Caddyfile del repo en 55480:"
curl --noproxy "*" -sS -o /dev/null -D - --resolve "$NOMBRE:55480:$IP" --cacert "$DIR/../raiz-interna.crt" "https://$NOMBRE:55480/" | grep -Ei 'strict-transport|x-frame|x-content|referrer|HTTP/'
echo "-- 55482 (HTTP) redirige a HTTPS:"
curl --noproxy "*" -sS -o /dev/null -w 'HTTP %{http_code} → %{redirect_url}\n' --resolve "$NOMBRE:55482:$IP" "http://$NOMBRE:55482/health"
echo "== egreso desde el contenedor Caddy (debe fallar)"
docker exec "$DIND" docker exec spk-des-caddy sh -c 'wget -q -T 5 -O /dev/null https://acme-v02.api.letsencrypt.org/directory && echo "EGRESO: sí" || echo "EGRESO: no (correcto)"'
