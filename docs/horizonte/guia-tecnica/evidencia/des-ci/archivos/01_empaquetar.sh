#!/usr/bin/env bash
# Spike DES-CI 01: paquete de imágenes sin Internet (docker save | gzip + SHA-256).
# Imágenes: las de terceros fijadas en docker-compose.prod.yml de Aquality (f9e802d).
set -euo pipefail
PAQ="${1:?carpeta del paquete}"
mkdir -p "$PAQ/imagenes"
declare -A IMAGENES=(
  [caddy]="caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0"
  [valkey]="valkey/valkey:9.0.8-alpine@sha256:139d21c97b1a956e42e29b1e4ede4752a6ff52d1a0db9ef0ff4954a570f23976"
  [postgis]="postgis/postgis:18-3.6@sha256:4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4"
)
: > "$PAQ/imagenes.lst"
for nombre in caddy valkey postgis; do
  ref="${IMAGENES[$nombre]}"
  etiqueta="${ref%@*}"
  docker pull -q "$ref" >/dev/null
  # Un pull por digest no deja etiqueta: se etiqueta para que `docker load` la recree.
  docker tag "$ref" "$etiqueta"
  id=$(docker image inspect --format '{{.Id}}' "$etiqueta")
  echo "== $nombre: $etiqueta  id=$id"
  inicio=$(date +%s)
  docker save "$etiqueta" | gzip -1 > "$PAQ/imagenes/$nombre.tar.gz"
  echo "   guardada en $(( $(date +%s) - inicio )) s; tamaño $(du -h "$PAQ/imagenes/$nombre.tar.gz" | cut -f1)"
  printf '%s\t%s\t%s\n' "$nombre" "$ref" "$id" >> "$PAQ/imagenes.lst"
done
( cd "$PAQ" && sha256sum imagenes/*.tar.gz imagenes.lst > SHA256SUMS )
echo "== SHA256SUMS"; cat "$PAQ/SHA256SUMS"
echo "== verificación"; ( cd "$PAQ" && sha256sum -c SHA256SUMS )
echo "== total"; du -sh "$PAQ/imagenes"
echo "== tamaño sin comprimir según docker image inspect (bytes)"
for nombre in caddy valkey postgis; do
  ref="${IMAGENES[$nombre]}"; etiqueta="${ref%@*}"
  echo "$nombre $(docker image inspect --format '{{.Size}}' "$etiqueta")"
done
