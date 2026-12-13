#!/usr/bin/env bash
# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: ./correr_imagen.sh
# Versiones: docker 29.10.1, buildx v0.39.1
# Origen en el spike: imagen_partman/correr_imagen.sh
set -euo pipefail
cd "$(dirname "$0")"
echo "# $(date -u +%FT%TZ)  docker $(docker version --format '{{.Server.Version}}')  buildx $(docker buildx version | cut -d' ' -f2)"
echo "# comando: docker build -t spk-ser/postgis-partman:18-3.6-5.5.1 ."
docker build -q -t spk-ser/postgis-partman:18-3.6-5.5.1 . | sed 's/sha256:\(.\{12\}\).*/imagen sha256:\1…/'
docker rm -f spk-ser-img >/dev/null 2>&1 || true
docker run -d --name spk-ser-img --memory 512m -e POSTGRES_PASSWORD=cambiar-en-instalacion spk-ser/postgis-partman:18-3.6-5.5.1 >/dev/null
for i in $(seq 40); do docker exec spk-ser-img pg_isready -q -U postgres 2>/dev/null && break; sleep 1; done; sleep 2
docker exec spk-ser-img ls /usr/share/postgresql/18/extension/ | grep -c '^pg_partman' | sed 's/^/archivos pg_partman* en el directorio de extensiones: /'
docker exec spk-ser-img sh -c 'sha256sum /usr/share/postgresql/18/extension/pg_partman--5.5.1.sql | cut -c1-16' | sed 's/^/sha256 del SQL generado: /'
echo "sha256 del SQL del spike anterior (build_partman): $(sha256sum ../build_partman/pg_partman--5.5.1.sql | cut -c1-16)"
docker exec spk-ser-img psql -U postgres -Atc "CREATE SCHEMA partman" -c "CREATE EXTENSION pg_partman SCHEMA partman" -c "SELECT extname||' '||extversion FROM pg_extension ORDER BY 1" -c "SELECT version()" -c "SELECT count(*) FROM pg_proc WHERE pronamespace='partman'::regnamespace" -c "SELECT proname FROM pg_proc WHERE pronamespace='partman'::regnamespace AND proname IN ('create_partition','create_parent','run_maintenance','undo_partition') ORDER BY 1"
docker exec spk-ser-img sh -c 'ls /usr/lib/postgresql/18/lib | grep -c partman_bgw || true' | sed 's/^/bibliotecas pg_partman_bgw: /'
docker images spk-ser/postgis-partman:18-3.6-5.5.1 --format 'tamaño local: {{.Size}}'
docker rm -f spk-ser-img >/dev/null
