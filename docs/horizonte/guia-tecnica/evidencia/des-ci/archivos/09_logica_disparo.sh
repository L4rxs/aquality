#!/usr/bin/env bash
# Spike DES-CI 09: qué trabajos corren con cada evento, según el motor de expresiones de
# act 0.2.99, sobre una copia del ci.yml propuesto con los mismos on/concurrency/needs/if
# y cada trabajo reducido a `echo` (ci-logica/). Ejecutores en el anfitrión (-self-hosted).
set -uo pipefail
ACT="${1:?act}"; EVENTOS="${2:?carpeta de eventos}"
for f in "$EVENTOS"/*.json; do
  base=$(basename "$f" .json)
  case "$base" in
    6_*) ev=push ;; 7_*) ev=workflow_dispatch ;; *) ev=pull_request ;;
  esac
  corren=$("$ACT" "$ev" -e "$f" -P ubuntu-latest=-self-hosted --no-cache-server 2>&1 \
    | grep -oE 'CORRE [a-z0-9-]+' | sort -u | awk '{print $2}' | tr '\n' ' ')
  echo "$base ($ev): ${corren:-(ninguno)}"
done
