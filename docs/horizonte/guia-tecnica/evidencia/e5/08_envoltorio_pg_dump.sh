#!/usr/bin/env bash
# Envoltorio del spike: el cliente local es 16 y el servidor 18; se usa el pg_dump 18 del contenedor.
args=()
for a in "$@"; do args+=("${a/localhost:55520/localhost:5432}"); done
exec docker exec -i spk-e5-pg pg_dump "${args[@]}"
