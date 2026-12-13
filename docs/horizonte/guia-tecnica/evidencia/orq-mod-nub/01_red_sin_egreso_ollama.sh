#!/usr/bin/env bash
# Spike ORQ-MOD-NUB 01: red Docker sin egreso (internal: true) + Ollama sin modelo y sin nube.
# Demuestra:
#   a) un contenedor en una red --internal NO sale a Internet (DNS y TCP fallan);
#   b) SI habla con otro contenedor de la misma red (Ollama /api/version);
#   c) con OLLAMA_NO_CLOUD=1 Ollama registra "Ollama cloud disabled: true" y omite el refresco
#      de recomendaciones contra ollama.com; sin la variable, lo intenta (y falla por la red interna);
#   d) publicar un puerto (-p) de un contenedor que SOLO está en una red internal no expone nada al host;
#   e) `ollama pull` falla por red (no se descargan pesos).
set -u
IMG_OLLAMA="ollama/ollama:0.40.22"
IMG_CURL="curlimages/curl:8.24.0"
RED="spk-orq-int"
echo "# fecha: $(date -u +%FT%TZ)"
echo "# docker: $(docker version --format '{{.Server.Version}}')"
echo "# imagen ollama: $(docker image inspect $IMG_OLLAMA --format '{{index .RepoDigests 0}}')"
docker pull -q "$IMG_CURL" >/dev/null && echo "# imagen curl: $(docker image inspect $IMG_CURL --format '{{index .RepoDigests 0}}')"

limpiar() { docker rm -f spk-orq-ollama spk-orq-ollama-nube spk-orq-curl >/dev/null 2>&1; docker network rm "$RED" >/dev/null 2>&1; }
limpiar

echo; echo "== 1. Red interna (sin egreso) =="
docker network create --internal "$RED"
docker network inspect "$RED" --format 'Internal={{.Internal}} Driver={{.Driver}}'

echo; echo "== 2. Ollama con OLLAMA_NO_CLOUD=1, --memory 2g, -p 127.0.0.1:55420:11434, solo en la red interna =="
docker run -d --name spk-orq-ollama --network "$RED" --memory 2g \
  -e OLLAMA_NO_CLOUD=1 -e OLLAMA_DEBUG=1 -e OLLAMA_HOST=0.0.0.0:11434 \
  -p 127.0.0.1:55420:11434 "$IMG_OLLAMA" >/dev/null
sleep 6
docker inspect spk-orq-ollama --format 'HostConfig.Memory={{.HostConfig.Memory}} Redes={{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}} Puertos={{json .NetworkSettings.Ports}}'

echo; echo "== 3. Desde otro contenedor de la red interna: GET /api/version y /v1/models =="
docker run --rm --name spk-orq-curl --network "$RED" "$IMG_CURL" -sS --max-time 5 http://spk-orq-ollama:11434/api/version; echo
docker run --rm --network "$RED" "$IMG_CURL" -sS --max-time 5 http://spk-orq-ollama:11434/v1/models; echo
docker run --rm --network "$RED" "$IMG_CURL" -sS --max-time 5 http://spk-orq-ollama:11434/api/tags; echo

echo; echo "== 4. Desde la red interna hacia Internet (debe fallar) =="
docker run --rm --network "$RED" "$IMG_CURL" -sS --max-time 8 -o /dev/null -w '%{http_code}\n' https://ollama.com/ ; echo "exit=$?"
docker run --rm --network "$RED" "$IMG_CURL" -sS --max-time 8 -o /dev/null -w '%{http_code}\n' https://1.1.1.1/ ; echo "exit=$?"

echo; echo "== 5. Puerto publicado desde el host (contenedor solo en red internal) =="
curl -sS --max-time 5 http://127.0.0.1:55420/api/version; echo "exit=$?"

echo; echo "== 6. ollama pull dentro de la red interna (debe fallar por red; no se descargan pesos) =="
docker exec spk-orq-ollama ollama pull modelo-inexistente-de-prueba 2>&1 | tail -3; echo "exit=${PIPESTATUS[0]}"

echo; echo "== 7. Log de arranque de Ollama CON OLLAMA_NO_CLOUD=1 (líneas relevantes) =="
docker logs spk-orq-ollama 2>&1 | grep -iE "cloud|recommendation|ollama.com|dial tcp|lookup|Listening|inference compute|OLLAMA_NO_CLOUD" | sed -E 's/"OLLAMA_[A-Z_]+":[^ ]*//g' | cut -c1-300 | head -20

echo; echo "== 8. Contraste: Ollama SIN OLLAMA_NO_CLOUD en la misma red interna =="
docker run -d --name spk-orq-ollama-nube --network "$RED" --memory 2g -e OLLAMA_DEBUG=1 "$IMG_OLLAMA" >/dev/null
sleep 10
docker logs spk-orq-ollama-nube 2>&1 | grep -iE "cloud disabled|recommendation|ollama.com|dial tcp|lookup" | cut -c1-300 | head -10

echo; echo "== 9. Uso de memoria del contenedor sin modelo cargado =="
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' spk-orq-ollama spk-orq-ollama-nube

limpiar
echo; echo "== Limpieza hecha: $(docker ps -a --filter name=spk-orq --format '{{.Names}}' | wc -l) contenedores spk-orq restantes =="
