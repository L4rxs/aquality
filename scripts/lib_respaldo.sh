# shellcheck shell=bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Funciones comunes de respaldo y restauración (F7)
# ═══════════════════════════════════════════════════════════════
# Lo cargan scripts/respaldo.sh, scripts/restore.sh y
# scripts/prueba_restauracion.sh. No se ejecuta solo.
#
# Compose: se usa el `docker compose` estándar, así que valen COMPOSE_FILE y
# COMPOSE_PROJECT_NAME (por defecto docker-compose.prod.yml, proyecto
# `aquality`). Se ejecuta desde la raíz del repositorio desplegado, donde
# está el .env.
# ═══════════════════════════════════════════════════════════════

RAIZ_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ_REPO"

export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"

# Volúmenes respaldados (rutas dentro de la imagen api). Mismo orden y
# contenido que CARPETAS_RESPALDADAS en src/scripts/respaldo.py.
CARPETAS=(epanet/modelos epanet/calibrados epanet/auditoria reportes)

# Imagen del cliente S3 si `aws` no está instalado en el host
AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-amazon/aws-cli:2.17.0}"

info()  { printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*" >&2; }
falla() { printf '[%s] ERROR: %s\n' "$(date -u +%H:%M:%S)" "$*" >&2; exit 1; }

# Carga del .env solo las variables RESPALDO_* y AWS_* que no vengan ya en el
# entorno (el entorno manda). No ejecuta el .env como código.
cargar_config() {
  local archivo="${1:-.env}" linea clave valor
  [[ -f "$archivo" ]] || return 0
  while IFS= read -r linea || [[ -n "$linea" ]]; do
    [[ "$linea" =~ ^(RESPALDO_[A-Z0-9_]+|AWS_[A-Z0-9_]+)=(.*)$ ]] || continue
    clave="${BASH_REMATCH[1]}"
    valor="${BASH_REMATCH[2]}"
    valor="${valor%\"}"; valor="${valor#\"}"
    valor="${valor%\'}"; valor="${valor#\'}"
    [[ -n "${!clave+x}" ]] || export "$clave=$valor"
  done < "$archivo"
}

requiere() {
  local c
  for c in "$@"; do
    command -v "$c" >/dev/null 2>&1 || falla "falta el comando '$c' en el host"
  done
}

# Cliente S3: el `aws` del host o la imagen oficial (red del host, para MinIO local)
aws_s3() {
  local endpoint=()
  [[ -n "${RESPALDO_S3_ENDPOINT:-}" ]] && endpoint=(--endpoint-url "$RESPALDO_S3_ENDPOINT")
  if command -v aws >/dev/null 2>&1; then
    aws "${endpoint[@]}" s3 "$@"
  else
    docker run --rm -i --network host \
      -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN \
      -e AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}" \
      -v "${DIR_TRABAJO:-$PWD}:${DIR_TRABAJO:-$PWD}" -w "${DIR_TRABAJO:-$PWD}" \
      "$AWS_CLI_IMAGE" "${endpoint[@]}" s3 "$@"
  fi
}

# Comando dentro de la imagen api: en el contenedor que corre, o en uno
# temporal sin dependencias si la API está detenida.
en_api() {
  if docker compose ps --status running --services 2>/dev/null | grep -qx api; then
    docker compose exec -T api "$@"
  else
    docker compose run --rm --no-deps -T api "$@"
  fi
}

# Fecha (epoch) del nombre aquality_AAAAMMDDTHHMMSSZ.*
epoch_de_nombre() {
  local n="${1##*/}" t
  t="${n#aquality_}"; t="${t%%.*}"
  [[ "$t" =~ ^([0-9]{4})([0-9]{2})([0-9]{2})T([0-9]{2})([0-9]{2})([0-9]{2})Z$ ]] || return 1
  date -u -d "${BASH_REMATCH[1]}-${BASH_REMATCH[2]}-${BASH_REMATCH[3]}T${BASH_REMATCH[4]}:${BASH_REMATCH[5]}:${BASH_REMATCH[6]}Z" +%s
}
