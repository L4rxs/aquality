#!/usr/bin/env bash
# Ollama en la red bridge por defecto SOLO para alcanzarlo desde el host en 127.0.0.1:55420 (sin pesos).
set -u; cd "$(dirname "$0")"; PY=.venv/bin/python
echo "# fecha: $(date -u +%FT%TZ)"; echo "# imagen: $(docker image inspect ollama/ollama:0.40.22 --format '{{index .RepoDigests 0}}')"
docker rm -f spk-orq-ollama >/dev/null 2>&1
docker run -d --name spk-orq-ollama --memory 2g -e OLLAMA_NO_CLOUD=1 -p 127.0.0.1:55420:11434 ollama/ollama:0.40.22 >/dev/null
sleep 5
echo "GET /api/version -> $(curl -s http://127.0.0.1:55420/api/version)"
echo "GET /v1/models   -> $(curl -s http://127.0.0.1:55420/v1/models)"
echo "POST /v1/chat/completions (modelo inexistente) -> $(curl -s http://127.0.0.1:55420/v1/chat/completions -d '{"model":"modelo-no-instalado","messages":[{"role":"user","content":"hola"}]}')"
$PY 05_ollama_real_sin_modelo.py http://127.0.0.1:55420/v1
docker logs spk-orq-ollama 2>&1 | grep -E "cloud disabled|Listening" | cut -c1-160
docker rm -f spk-orq-ollama >/dev/null; echo "limpio: $(docker ps -a --filter name=spk-orq -q | wc -l)"
