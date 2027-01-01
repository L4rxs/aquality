#!/usr/bin/env bash
# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
#
# Corre el banco de evaluación completo: siembra datos sintéticos, levanta una API y un worker propios, evalúa SIN
# salida a Internet y borra todo al terminar, incluso si se interrumpe.
#
#   bash tests/ai_evaluation/run_ci.sh             # corre y compara con los umbrales
#   bash tests/ai_evaluation/run_ci.sh --record    # vuelve a tomar las referencias de las herramientas
#   bash tests/ai_evaluation/run_ci.sh --fault cifra_inventada   # muestra el banco en rojo
#
# Necesita la base de pruebas ya inicializada (scripts.initialize_platform), Valkey y las variables de la API:
# DATABASE_URL, MIGRATIONS_DATABASE_URL, SECRET_KEY, REDIS_URL. Los intérpretes se eligen con:
#   APP_PYTHON   entorno de la aplicación (por defecto, python)
#   EVAL_PYTHON  entorno creado con requirements-eval.lock (por defecto, .venv-eval/bin/python)
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
root="$PWD"
app_python="${APP_PYTHON:-python}"
eval_python="$(realpath -s "${EVAL_PYTHON:-.venv-eval/bin/python}")"
summary="${EVA_SUMMARY:-$root/output/eva/summary.json}"

if [[ "${APP_ENV:-}" != "test" ]]; then
  echo "El banco crea y borra organizaciones: solo corre con APP_ENV=test." >&2
  exit 2
fi

mode="${1:-}"
work="$(mktemp -d "${TMPDIR:-/tmp}/aq_eva.XXXXXX")"
socket="$work/api.sock"
api_pid="" worker_pid="" bank_pid=""

# Base de Valkey propia: la cola y la caché del banco no se mezclan con las de otras pruebas
export REDIS_URL="${REDIS_URL%/*}/${EVA_REDIS_DB:-9}"
export PYTHONPATH="src:." PYTHONDONTWRITEBYTECODE=1
export ALMACEN_DIR="$work/store" ALMACEN_CACHE_DIR="$work/store_cache" AQ_CACHE_CIERRE="$work/shutdown_cache"
# Solo aquí: el banco hace cientos de llamadas seguidas. El límite del producto no cambia.
export MCP_CALLS_PER_MINUTE=100000
export MCP_ALLOWED_HOSTS="api:8000"
mkdir -p "$ALMACEN_DIR" "$ALMACEN_CACHE_DIR" "$AQ_CACHE_CIERRE" "$work/empty" "$(dirname "$summary")"

clear_queue() {
  "$app_python" -c 'import os, redis; redis.Redis.from_url(os.environ["REDIS_URL"]).flushdb()'
}

cleanup() {
  local code=$?
  trap - EXIT INT TERM
  set +e
  for pid in $bank_pid $worker_pid $api_pid; do kill "$pid" 2>/dev/null; done
  for pid in $bank_pid $worker_pid $api_pid; do wait "$pid" 2>/dev/null; done
  if ! "$app_python" -m tests.ai_evaluation.seed_environment delete >/dev/null 2>"$work/delete.log"; then
    echo "No se pudieron borrar los datos del banco:" >&2
    tail -n 20 "$work/delete.log" >&2
    [[ $code -eq 0 ]] && code=3
  fi
  clear_queue || { [[ $code -eq 0 ]] && code=3; }
  if [[ $code -eq 2 || $code -eq 3 ]]; then
    for log in api worker; do [[ -f "$work/$log.log" ]] && { echo "── $log" >&2; tail -n 30 "$work/$log.log" >&2; }; done
  fi
  rm -rf "$work"
  exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Sin tarjeta de red: el proceso solo alcanza la API por el socket Unix
without_network() {
  if unshare --net --map-current-user true 2>/dev/null; then
    exec unshare --net --map-current-user -- "$@"
  elif sudo -n true 2>/dev/null; then
    # Los equipos de GitHub no dejan crear espacios de red sin sudo; adentro se vuelve al usuario normal.
    # sudo limpia el entorno: se pasa a mano lo necesario.
    exec sudo -n unshare --net -- setpriv --reuid "$(id -u)" --regid "$(id -g)" --init-groups \
      env HOME="$HOME" TMPDIR="$TMPDIR" PYTHONPATH="$PYTHONPATH" PYTHONDONTWRITEBYTECODE=1 \
      LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" "$@"
  else
    echo "Este equipo no permite correr el banco sin red (unshare)." >&2
    return 2
  fi
}

echo "▸ Pruebas de los evaluadores y de las muestras"
"$eval_python" -m pytest --noconftest -q -p no:cacheprovider tests/ai_evaluation

echo "▸ Datos sintéticos"
clear_queue
"$app_python" -m tests.ai_evaluation.seed_environment delete >/dev/null 2>"$work/seed.log" ||
  { tail -n 20 "$work/seed.log" >&2; exit 2; }
# Trae las cuentas de servicio creadas al vuelo: vive en esta variable, nunca en un archivo
session="$("$app_python" -m tests.ai_evaluation.seed_environment create 2>"$work/seed.log")" ||
  { tail -n 20 "$work/seed.log" >&2; exit 2; }

echo "▸ API y worker"
"$app_python" -m uvicorn api.main:app --uds "$socket" --log-level warning >"$work/api.log" 2>&1 &
api_pid=$!
"$app_python" -m celery -A core.celery_app worker \
  --queues=celery,default,simulation_batch,simulation_interactive,simulation,ml,audit \
  --concurrency=2 --loglevel=warning >"$work/worker.log" 2>&1 &
worker_pid=$!
for _ in $(seq 1 60); do
  curl -fsS --noproxy '*' --unix-socket "$socket" http://api:8000/health >/dev/null 2>&1 && break
  kill -0 "$api_pid" 2>/dev/null || { echo "La API no arrancó." >&2; exit 2; }
  sleep 1
done

echo "▸ Banco"
if [[ "$mode" == "--record" ]]; then
  printf '%s' "$session" | "$eval_python" -m tests.ai_evaluation.record_references --socket "$socket"
  "$eval_python" -m tests.ai_evaluation.build_review_sheet
  exit 0
fi
# Desde una carpeta vacía: el arnés carga el primer .env que encuentre hacia arriba. En segundo plano, para que una
# interrupción se atienda de inmediato y se alcance a limpiar.
printf '%s' "$session" | (
  cd "$work/empty"
  export PYTHONPATH="$root/src:$root" TMPDIR="$work"
  without_network "$eval_python" -m tests.ai_evaluation.run_bank \
    --socket "$socket" --summary "$summary" --without-internet "$@"
) &
bank_pid=$!
code=0
wait "$bank_pid" || code=$?
bank_pid=""
exit "$code"
