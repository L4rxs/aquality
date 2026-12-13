#!/usr/bin/env bash
# Spike DES-CI 03b: lo que pasa SIN `local_certs` con un nombre que sí califica para un
# certificado público (p. ej. un dominio real resuelto por el DNS interno) y sin Internet.
set -euo pipefail
DIND=spk-des-dind
docker exec "$DIND" docker rm -f spk-des-caddy-acme >/dev/null 2>&1 || true
docker exec -w /spike "$DIND" docker run -d --name spk-des-caddy-acme --pull=never \
  --network spkdes_default -p 55483:443 -e DOMAIN=aquality.operador-ejemplo.com.co \
  -v /spike/Caddyfile:/etc/caddy/Caddyfile:ro -v /spike/global-vacio:/etc/caddy/global:ro \
  -v /spike/tls:/etc/caddy/tls:ro -v /spike/admin:/etc/caddy/admin:ro \
  caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 >/dev/null
sleep 25
echo "== logs (tls.obtain / tls.issuance / error), primeras líneas"
docker exec "$DIND" docker logs spk-des-caddy-acme 2>&1 | grep -E 'tls.obtain|tls.issuance|"level":"error"' | grep -Eo '"logger":"[a-z._]+","msg":"[^"]+"(,"[a-z_]+":"[^"]{0,90}")?' | head -8
echo "== handshake TLS en 55483 (no hay certificado que servir)"
IP=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$DIND")
curl --noproxy '*' -sS -k --resolve "aquality.operador-ejemplo.com.co:55483:$IP" https://aquality.operador-ejemplo.com.co:55483/health -o /dev/null 2>&1 | head -1 || true
docker exec "$DIND" docker rm -f spk-des-caddy-acme >/dev/null
