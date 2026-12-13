#!/usr/bin/env bash
# Spike DES-CI 16: una imagen PROPIA construida localmente (nunca subida a un registro)
# se fija por digest y se arranca sin red. Imagen: la api de Aquality construida en el
# spike 07 (Dockerfile.prod, etapa api, f9e802d). Se re-etiqueta como aquality/api:spike.
# Pasos: docker save | gzip, SHA256SUMS, daemon docker:29-dind en red --internal,
# docker load, docker run --pull=never por etiqueta@digest, compose con pull_policy: never,
# y prueba negativa con un digest alterado.
set -euo pipefail
PAQ="$(cd "${1:?carpeta del paquete}" && pwd)"
RED=spk-des-sinred; DIND=spk-des-dind
docker tag spk-des/aquality-api:f9e802d aquality/api:spike
ID=$(docker image inspect --format '{{.Id}}' aquality/api:spike)
echo "== imagen local aquality/api:spike  id=$ID"
echo "== RepoDigests (en el almacén containerd una imagen local también los tiene, sin haberse subido): $(docker image inspect --format '{{json .RepoDigests}}' aquality/api:spike)"
mkdir -p "$PAQ/imagenes"
docker save aquality/api:spike | gzip -1 > "$PAQ/imagenes/api.tar.gz"
printf 'api\taquality/api:spike@%s\t%s\n' "$ID" "$ID" > "$PAQ/imagenes.lst"
( cd "$PAQ" && sha256sum imagenes/api.tar.gz imagenes.lst > SHA256SUMS && cat SHA256SUMS )
docker rm -f "$DIND" >/dev/null 2>&1 || true
docker network inspect "$RED" >/dev/null 2>&1 || docker network create --internal "$RED" >/dev/null
echo "== red $RED: internal=$(docker network inspect -f '{{.Internal}}' "$RED")"
docker run -d --privileged --name "$DIND" --network "$RED" --memory 3g -e DOCKER_TLS_CERTDIR= docker:29-dind >/dev/null
for i in $(seq 60); do docker exec "$DIND" docker info >/dev/null 2>&1 && break; sleep 1; done
echo "== daemon interno $(docker exec "$DIND" docker version --format '{{.Server.Version}}'); store $(docker exec "$DIND" docker info --format '{{.DriverStatus}}')"
docker exec "$DIND" sh -c 'wget -q -T 5 -O /dev/null https://registry-1.docker.io/v2/ && echo "EGRESO: sí (mal)" || echo "EGRESO: no (correcto)"'
docker exec "$DIND" mkdir -p /paquete
docker cp "$PAQ/." "$DIND:/paquete/"
docker exec -w /paquete "$DIND" sha256sum -c SHA256SUMS
docker exec "$DIND" sh -c 'gunzip -c /paquete/imagenes/api.tar.gz | docker load'
CARGADO=$(docker exec "$DIND" docker image inspect --format '{{.Id}}' aquality/api:spike)
[ "$CARGADO" = "$ID" ] && echo "id cargado igual: $CARGADO" || { echo "DISTINTO: $CARGADO"; exit 1; }
echo "== docker run --pull=never por etiqueta@digest"
docker exec "$DIND" docker run --rm --pull=never "aquality/api:spike@$ID" python --version
echo "== compose con image: etiqueta@digest y pull_policy: never"
docker exec "$DIND" mkdir -p /c
docker exec -i "$DIND" sh -c 'cat > /c/compose.yml' <<YML
name: spkdes16
services:
  api:
    image: aquality/api:spike@$ID
    pull_policy: never
    command: ["python", "-c", "import sys; print('compose OK', sys.version.split()[0])"]
YML
docker exec -w /c "$DIND" docker compose config --quiet && echo "config OK"
docker exec -w /c "$DIND" docker compose up --abort-on-container-exit 2>&1 | grep -E 'compose OK|exited with code' || true
docker exec -w /c "$DIND" docker compose down >/dev/null 2>&1 || true
echo "== prueba negativa: digest alterado (último dígito cambiado)"
MALO="${ID%?}0"; [ "$MALO" = "$ID" ] && MALO="${ID%?}1"
docker exec "$DIND" docker run --rm --pull=never "aquality/api:spike@$MALO" python --version 2>&1 | grep -v "^Run" | tail -2 || true
docker rm -f "$DIND" >/dev/null
