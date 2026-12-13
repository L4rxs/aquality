#!/usr/bin/env bash
# Spike DES-CI 02: "servidor del operador sin Internet" simulado con un daemon Docker
# aparte (docker:29-dind) en una red --internal (sin salida). Se le pasa el paquete por
# `docker cp`, se verifica el SHA-256, se carga con `docker load` y se arranca un
# contenedor por digest con --pull=never.
set -euo pipefail
PAQ="$(cd "${1:?carpeta del paquete}" && pwd)"
RED=spk-des-sinred
DIND=spk-des-dind
docker rm -f "$DIND" >/dev/null 2>&1 || true
docker network rm "$RED" >/dev/null 2>&1 || true
docker network create --internal "$RED" >/dev/null
echo "== red $RED: internal=$(docker network inspect -f '{{.Internal}}' "$RED")"
docker run -d --privileged --name "$DIND" --network "$RED" --memory 3g \
  -e DOCKER_TLS_CERTDIR= docker:29-dind >/dev/null
for i in $(seq 60); do docker exec "$DIND" docker info >/dev/null 2>&1 && break; sleep 1; done
echo "== daemon interno: $(docker exec "$DIND" docker version --format '{{.Server.Version}}'); store: $(docker exec "$DIND" docker info --format '{{.DriverStatus}}')"
echo "== prueba de egreso desde el daemon interno (debe fallar)"
if docker exec "$DIND" docker pull -q alpine:3.22 2>&1 | tail -1; then :; fi
docker exec "$DIND" sh -c 'wget -q -T 5 -O /dev/null https://registry-1.docker.io/v2/ && echo "EGRESO: SÍ (mal)" || echo "EGRESO: no (correcto)"'
echo "== copiar paquete"
docker exec "$DIND" mkdir -p /paquete
docker cp "$PAQ/." "$DIND:/paquete/"
echo "== verificar integridad dentro del servidor sin red"
docker exec -w /paquete "$DIND" sha256sum -c SHA256SUMS
echo "== docker load"
for f in caddy valkey postgis; do
  docker exec "$DIND" sh -c "gunzip -c /paquete/imagenes/$f.tar.gz | docker load"
done
echo "== imágenes cargadas (id = digest del índice en el almacén containerd)"
docker exec "$DIND" docker images --digests --format '{{.Repository}}:{{.Tag}} {{.Digest}} {{.ID}}'
echo "== comparar con imagenes.lst"
while IFS=$'\t' read -r nombre ref id; do
  etiqueta="${ref%@*}"
  cargado=$(docker exec "$DIND" docker image inspect --format '{{.Id}}' "$etiqueta")
  [ "$cargado" = "$id" ] && echo "$nombre: id igual ($id)" || { echo "$nombre: DISTINTO $cargado vs $id"; exit 1; }
done < "$PAQ/imagenes.lst"
echo "== arrancar por referencia etiqueta@digest con --pull=never (como en el compose)"
docker exec "$DIND" docker run --rm --pull=never \
  valkey/valkey:9.0.8-alpine@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976 valkey-server --version
docker exec "$DIND" docker run --rm --pull=never \
  postgis/postgis:18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4 postgres --version
