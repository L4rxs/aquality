#!/usr/bin/env bash
# Spike DES-CI 23: fijar por digest las imágenes PROPIAS sin tocar docker-compose.prod.yml.
# Se genera un archivo de override (docker-compose.paquete.yml) con `image: …@sha256:<id>` y
# `pull_policy: never` para cada servicio que usa una imagen ${IMAGE_REGISTRY}/…, y se valida
# la combinación con `docker compose config` (no arranca nada). Ids: los de las imágenes
# construidas en los spikes 07 (api) y 11 (frontend). worker-ml no se construyó: queda fuera.
set -euo pipefail
cd "$(dirname "$0")/../override"
git -C /home/claude/aquality archive f9e802d docker-compose.prod.yml Caddyfile | tar -x
export POSTGRES_PASSWORD=cambiar-en-instalacion SECRET_KEY=cambiar-en-instalacion GRAFANA_ADMIN_PASSWORD=cambiar-en-instalacion VERSION=10.0.0
API_ID=$(docker image inspect --format '{{.Id}}' spk-des/aquality-api:f9e802d)
FRONT_ID=$(docker image inspect --format '{{.Id}}' spk-des/aquality-frontend:f9e802d)
docker compose -f docker-compose.prod.yml --profile monitoreo config --format json > base.json
python3 - "$API_ID" "$FRONT_ID" <<'PY'
import json, sys
api_id, front_id = sys.argv[1], sys.argv[2]
cfg = json.load(open("base.json"))
lineas = ["# Generado por el empaquetado (G-DES-04). Fija por digest las imágenes propias.", "services:"]
for nombre, s in sorted(cfg["services"].items()):
    img = s.get("image", "")
    if img.startswith("aquality/api:"):
        dig = api_id
    elif img.startswith("aquality/frontend:"):
        dig = front_id
    else:
        continue
    lineas += [f"  {nombre}:", f"    image: {img}@{dig}", "    pull_policy: never"]
open("docker-compose.paquete.yml", "w").write("\n".join(lineas) + "\n")
PY
cat docker-compose.paquete.yml
echo "== docker compose -f docker-compose.prod.yml -f docker-compose.paquete.yml --profile monitoreo config"
docker compose -f docker-compose.prod.yml -f docker-compose.paquete.yml --profile monitoreo config --format json > final.json
python3 - <<'PY'
import json
c = json.load(open("final.json"))["services"]
for n, s in sorted(c.items()):
    print(f"{n:24s} {s.get('image','')[:95]}  pull_policy={s.get('pull_policy','(por defecto)')}")
sin = [n for n, s in c.items() if "@sha256:" not in s.get("image", "")]
print("servicios sin digest:", sin or "ninguno")
PY
echo "== COMPOSE_FILE con ':' (como lo aceptan respaldo.sh y restore.sh, GUIA_BACKUP_RESTORE §4)"
COMPOSE_FILE=docker-compose.prod.yml:docker-compose.paquete.yml docker compose config --quiet && echo "config OK con COMPOSE_FILE"
rm -f base.json final.json
