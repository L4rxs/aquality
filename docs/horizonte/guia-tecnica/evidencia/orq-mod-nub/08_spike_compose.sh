#!/usr/bin/env bash
set -u; cd "$(dirname "$0")"
echo "# fecha: $(date -u +%FT%TZ)"; echo "# docker compose: $(docker compose version --short)"
echo "== config sin perfil (el servicio modelo NO arranca por defecto) =="; docker compose -f 08_compose.spike.yml config --services
echo "== config con --profile modelo =="; docker compose -f 08_compose.spike.yml --profile modelo config --services
docker compose -f 08_compose.spike.yml --profile modelo up -d --wait 2>&1 | tail -3
docker network inspect spkorq_aq_modelo --format 'aq_modelo Internal={{.Internal}}'
echo "== worker -> modelo (red interna) =="; docker compose -f 08_compose.spike.yml exec -T worker-agentes curl -sS --max-time 5 http://modelo:11434/api/version; echo
echo "== modelo -> Internet (debe fallar) =="; docker compose -f 08_compose.spike.yml exec -T modelo ollama pull modelo-inexistente-de-prueba 2>&1 | tail -1
echo "== worker -> Internet por la red default (la tiene; el aislamiento del worker es otro control, ver G-E3) =="; docker compose -f 08_compose.spike.yml exec -T worker-agentes curl -sS --max-time 8 -o /dev/null -w '%{http_code}\n' https://hub.docker.com/ 2>&1 | tail -1
echo "== límite de memoria efectivo del modelo =="; docker inspect spkorq-modelo-1 --format 'Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}}'
docker compose -f 08_compose.spike.yml --profile modelo logs modelo 2>&1 | grep -E "cloud disabled" | cut -c1-120
docker compose -f 08_compose.spike.yml --profile modelo down -v 2>&1 | tail -1
echo "limpio: $(docker ps -a --filter name=spkorq -q | wc -l)"
