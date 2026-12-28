# shellcheck shell=bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Funciones comunes de respaldo y restauración (F7)
# ═══════════════════════════════════════════════════════════════
# Lo cargan scripts/respaldo.sh, scripts/restore.sh y
# scripts/prueba_restauracion.sh. No se ejecuta solo.
#
# Compose: SIEMPRE el de producción, docker-compose.prod.yml, salvo que
# COMPOSE_FILE diga otra cosa (varios archivos separados por ':'), y el
# proyecto de COMPOSE_PROJECT_NAME o, si no está, el `name:` del compose
# (`aquality`). Todos los comandos pasan por `dc`, que pone -f y -p de forma
# explícita: no dependen de que `docker compose` lea el entorno ni de que
# exista un docker-compose.yml (el de desarrollo) en la carpeta (F0.5: la
# restauración en sitio usó el compose de desarrollo y abortó con
# "no such service: api"). Se ejecuta desde la raíz del repositorio
# desplegado, donde está el .env.
# ═══════════════════════════════════════════════════════════════

RAIZ_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ_REPO"

export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"

# docker compose con los archivos y el proyecto explícitos. Se arma en cada
# llamada: prueba_restauracion.sh cambia COMPOSE_FILE y COMPOSE_PROJECT_NAME
# después de cargar este archivo.
dc() {
  local args=() f archivos
  IFS=':' read -r -a archivos <<< "${COMPOSE_FILE:-docker-compose.prod.yml}"
  for f in "${archivos[@]}"; do
    [[ -n "$f" ]] && args+=(-f "$f")
  done
  [[ -n "${COMPOSE_PROJECT_NAME:-}" ]] && args+=(-p "$COMPOSE_PROJECT_NAME")
  docker compose "${args[@]}" "$@"
}

# Nombre del proyecto efectivo (para mensajes y el manifiesto)
proyecto_compose() {
  if [[ -n "${COMPOSE_PROJECT_NAME:-}" ]]; then
    echo "$COMPOSE_PROJECT_NAME"
  else
    dc config 2>/dev/null | sed -n 's/^name: *//p' | head -n1
  fi
}

# Falla si el compose elegido no es el de producción (sin servicio api,
# como el docker-compose.yml de desarrollo, cuyo servicio se llama `app`).
validar_compose() {
  local f servicios motivo
  if ! servicios="$(dc config --services 2>/dev/null)"; then
    # E0b: el motivo que da compose dice qué variable falta en el .env (p. ej. REDIS_PASSWORD)
    motivo="$(dc config --services 2>&1 >/dev/null | grep -v 'level=warning' | tail -n 1 || true)"
    falla "docker compose no puede leer COMPOSE_FILE=$COMPOSE_FILE: ${motivo:-falta el .env o un archivo}"
  fi
  for f in postgres redis api; do
    grep -qx "$f" <<< "$servicios" \
      || falla "COMPOSE_FILE=$COMPOSE_FILE no tiene el servicio '$f': use docker-compose.prod.yml (el docker-compose.yml de desarrollo no sirve para respaldar ni restaurar)"
  done
  info "Compose: $COMPOSE_FILE · proyecto $(proyecto_compose)"
}

# Dice qué proyecto de compose se va a tocar (paso 0 de F6: en el PC del
# usuario el proyecto no siempre se llama `aquality`; sin COMPOSE_PROJECT_NAME
# los scripts tocarían OTRO proyecto, vacío). Imprime el proyecto, los
# archivos, sus contenedores y sus volúmenes, y avisa si ese proyecto no
# tiene nada mientras otro proyecto de compose sí tiene un servicio `api`.
# Devuelve 1 en ese caso (el llamador decide si se detiene).
# Sufijos de los volúmenes cuyo contenido reemplaza restore.sh (F27b: la vista
# previa lista solo esos; los demás no se tocan).
VOLUMENES_REEMPLAZADOS=(postgres18_data epanet_modelos epanet_calibrados epanet_auditoria reportes_pdf)

# describir_proyecto [restaurar]: con "restaurar", lista por separado los
# volúmenes que se reemplazan, los que se vacían o reciben objetos y cuántos
# no se tocan.
describir_proyecto() {
  local modo="${1:-}" proyecto contenedores volumenes otros v suf reemplaza intactos
  proyecto="$(proyecto_compose)"
  contenedores="$(docker ps -a --filter "label=com.docker.compose.project=$proyecto" \
                    --format '{{.Label "com.docker.compose.service"}} ({{.State}})' 2>/dev/null | sort)"
  volumenes="$(docker volume ls -q --filter "label=com.docker.compose.project=$proyecto" 2>/dev/null | sort)"
  {
    echo "  Proyecto de compose : $proyecto${COMPOSE_PROJECT_NAME:+ (COMPOSE_PROJECT_NAME)}"
    echo "  Archivos            : $COMPOSE_FILE"
    echo "  Carpeta             : $RAIZ_REPO"
    echo "  Contenedores        : $(grep -c . <<< "${contenedores:-}" || true)"
    [[ -n "$contenedores" ]] && sed 's/^/                        /' <<< "$contenedores"
    if [[ "$modo" == restaurar ]]; then
      reemplaza=""; intactos=""
      for v in $volumenes; do
        suf="${v#"${proyecto}"_}"
        if [[ " ${VOLUMENES_REEMPLAZADOS[*]} " == *" $suf "* ]]; then
          reemplaza+="$v "
        elif [[ "$suf" == valkey_data || "$suf" == almacen_objetos ]]; then
          :
        else
          intactos+="$suf "
        fi
      done
      echo "  Se REEMPLAZA        : ${reemplaza:-(ningún volumen todavía: servidor nuevo)}"
      echo "  Se vacía            : ${proyecto}_valkey_data (sesiones, bloqueos y colas)"
      echo "  Recibe objetos      : el almacén (${proyecto}_almacen_objetos o el bucket de ALMACEN_*); nada bloqueado se borra"
      echo "  No se tocan         : ${intactos:-ninguno}"
    else
      echo "  Volúmenes           : ${volumenes:+$(tr '\n' ' ' <<< "$volumenes")}"
    fi
  } >&2
  if [[ -z "$contenedores" && -z "$volumenes" ]]; then
    otros="$(docker ps -a --filter "label=com.docker.compose.service=api" \
               --format '{{.Label "com.docker.compose.project"}}' 2>/dev/null | sort -u | grep -vx "$proyecto" || true)"
    if [[ -n "$otros" ]]; then
      echo "  AVISO: el proyecto '$proyecto' no tiene contenedores ni volúmenes, pero hay un despliegue de Aquality en: $(tr '\n' ' ' <<< "$otros")" >&2
      echo "         Si es ese, exporte COMPOSE_PROJECT_NAME=<nombre> (guía de respaldos, sección 5.1)." >&2
      return 1
    fi
    echo "  (el proyecto aún no tiene contenedores ni volúmenes: servidor nuevo)" >&2
  fi
  return 0
}

# Volúmenes respaldados (rutas dentro de la imagen api). Mismo orden y
# contenido que BACKED_UP_FOLDERS en src/scripts/backup.py.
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
  if grep -qx api <<< "$(dc ps --status running --services 2>/dev/null || true)"; then
    dc exec -T api "$@"
  else
    dc run --rm --no-deps -T api "$@"
  fi
}

# Comando que necesita al dueño de la base (E0c2): solo el servicio `init` tiene su contraseña.
con_dueno() { dc run --rm --no-deps -T init "$@"; }

# Fecha (epoch) del nombre aquality_AAAAMMDDTHHMMSSZ.*
epoch_de_nombre() {
  local n="${1##*/}" t
  t="${n#aquality_}"; t="${t%%.*}"
  [[ "$t" =~ ^([0-9]{4})([0-9]{2})([0-9]{2})T([0-9]{2})([0-9]{2})([0-9]{2})Z$ ]] || return 1
  date -u -d "${BASH_REMATCH[1]}-${BASH_REMATCH[2]}-${BASH_REMATCH[3]}T${BASH_REMATCH[4]}:${BASH_REMATCH[5]}:${BASH_REMATCH[6]}Z" +%s
}
