#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Restauración de un respaldo de scripts/respaldo.sh (F7)
# ═══════════════════════════════════════════════════════════════
# REEMPLAZA la base y los volúmenes epanet_modelos, epanet_calibrados,
# epanet_auditoria y reportes_pdf del proyecto de compose actual por los del
# respaldo. Sirve igual para una máquina limpia (volúmenes nuevos) que para
# volver atrás un servidor en uso.
#
# Pasos:
#   1. trae el respaldo (ruta local o s3://), comprueba su .sha256 si está,
#      lo descifra con age y comprueba SHA256SUMS;
#   2. rechaza un respaldo con migraciones que este código no conoce
#      (revisión de Alembic o, si es anterior a F9, archivos de sql/legacy/)
#      (respaldo más nuevo que el código), salvo --forzar;
#   3. detiene todo menos postgres, redis y el almacén de objetos, y anota las
#      secuencias y el último id de dictámenes y reportes de la base actual;
#   4. base: DROP/CREATE de la base y pg_restore en una sola transacción;
#   5. Redis: FLUSHALL. Sesiones, bloqueos y mensajes de Celery del estado
#      que se descarta no valen para la base restaurada: todos los usuarios
#      vuelven a iniciar sesión;
#   6. archivos: vacía los cuatro volúmenes y extrae los del respaldo; F11:
#      sube los objetos del respaldo al almacén (los firmados, con bloqueo; un
#      objeto bloqueado igual no se toca). Un respaldo anterior a F11 no trae
#      almacén: el `init` sube sus volúmenes al arrancar (migracion_almacen);
#   7. post-restauración: las tareas que el respaldo dejó en cola o en curso
#      pasan a error con un motivo explícito (sus mensajes no se respaldan);
#      las secuencias quedan por encima de las de la base reemplazada y se
#      registra `restaurado_desde` (ningún número entregado se repite);
#   8. levanta el compose (el `init` estampa una base anterior a F9 y aplica
#      con Alembic las revisiones más nuevas) y
#      verifica: SHA-256 de cada dictamen, reporte y archivo, conteos y la
#      verificación pública de cada dictamen.
#
# Uso (desde la raíz del repositorio desplegado):
#   scripts/restore.sh [--si] [--forzar] [--sin-arrancar] ORIGEN
#     ORIGEN   /ruta/aquality_AAAAMMDDTHHMMSSZ.tar.age (o .tar sin cifrar)
#              s3://bucket/prefijo/aquality_….tar.age
#     --si           no pide confirmación (automatización, simulacros)
#     --forzar       acepta un respaldo con migraciones desconocidas
#     --sin-arrancar se detiene después del paso 7 (sin levantar ni verificar)
#
# Configuración (entorno o .env):
#   RESPALDO_AGE_IDENTIDAD     archivo con la clave privada age (AGE-SECRET-KEY-…)
#   RESPALDO_S3_ENDPOINT, AWS_*  para traerlo de S3/MinIO
#   RESTORE_INFORME_DIR        si se define, copia ahí manifiesto.json y
#                              verificacion.json
#   RESTORE_ESPERA_S           espera máxima de la API (300 s)
#   COMPOSE_FILE               archivos de compose separados por ':'
#                              (por defecto docker-compose.prod.yml; nunca
#                              el docker-compose.yml de desarrollo)
#   COMPOSE_PROJECT_NAME       proyecto (por defecto el `name:` del compose,
#                              `aquality`)
#   RESTORE_MEMORIA_MIN_MB     memoria disponible que se recomienda (1536 MB);
#                              con menos, avisa antes de empezar (F27b)
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
# shellcheck source=scripts/lib_respaldo.sh
. "$(dirname "$0")/lib_respaldo.sh"

SI=0; FORZAR=0; ARRANCAR=1; ORIGEN=""
for a in "$@"; do
  case "$a" in
    --si) SI=1 ;;
    --forzar) FORZAR=1 ;;
    --sin-arrancar) ARRANCAR=0 ;;
    -h|--help) sed -n '2,45p' "$0"; exit 0 ;;
    -*) falla "opción desconocida: $a" ;;
    *) [[ -z "$ORIGEN" ]] || falla "solo se admite un ORIGEN"; ORIGEN="$a" ;;
  esac
done
[[ -n "$ORIGEN" ]] || falla "uso: scripts/restore.sh [--si] [--forzar] [--sin-arrancar] ORIGEN"

cargar_config
requiere docker python3 tar sha256sum

umask 077
DIR_TRABAJO="$(mktemp -d "${RESPALDO_TMP:-/tmp}/aquality-restore.XXXXXX")"
export DIR_TRABAJO
trap 'rm -rf "${DIR_TRABAJO:?}"' EXIT

# ── 1. Traer, comprobar y descifrar ───────────────────────────
ORIGEN="${ORIGEN#local:}"   # E0e: la misma forma que RESPALDO_DESTINO=local:/ruta
PAQUETE="${ORIGEN##*/}"
[[ "$PAQUETE" =~ ^aquality_[0-9]{8}T[0-9]{6}Z\.tar(\.age)?$ ]] \
  || falla "nombre de respaldo inesperado: $PAQUETE (aquality_AAAAMMDDTHHMMSSZ.tar[.age])"
NOMBRE="${PAQUETE%%.tar*}"

if [[ "$ORIGEN" == s3://* ]]; then
  info "Descargando $ORIGEN"
  aws_s3 cp --only-show-errors "$ORIGEN" "$DIR_TRABAJO/$PAQUETE"
  aws_s3 cp --only-show-errors "$ORIGEN.sha256" "$DIR_TRABAJO/$PAQUETE.sha256" 2>/dev/null \
    || info "AVISO: sin $PAQUETE.sha256 en el origen"
else
  [[ -f "$ORIGEN" ]] || falla "no existe $ORIGEN"
  cp "$ORIGEN" "$DIR_TRABAJO/"
  [[ -f "$ORIGEN.sha256" ]] && cp "$ORIGEN.sha256" "$DIR_TRABAJO/"
fi
if [[ -f "$DIR_TRABAJO/$PAQUETE.sha256" ]]; then
  (cd "$DIR_TRABAJO" && sha256sum -c --quiet "$PAQUETE.sha256") || falla "el paquete no coincide con su .sha256"
fi

if [[ "$PAQUETE" == *.age ]]; then
  requiere age
  [[ -n "${RESPALDO_AGE_IDENTIDAD:-}" && -f "${RESPALDO_AGE_IDENTIDAD}" ]] \
    || falla "definir RESPALDO_AGE_IDENTIDAD con el archivo de la clave privada age"
  age -d -i "$RESPALDO_AGE_IDENTIDAD" -o "$DIR_TRABAJO/paquete.tar" "$DIR_TRABAJO/$PAQUETE" \
    || falla "no se pudo descifrar con RESPALDO_AGE_IDENTIDAD (¿clave equivocada?)"
  tar -x -C "$DIR_TRABAJO" -f "$DIR_TRABAJO/paquete.tar"
  rm -f "${DIR_TRABAJO:?}/paquete.tar"
else
  tar -x -C "$DIR_TRABAJO" -f "$DIR_TRABAJO/$PAQUETE"
fi
rm -f "${DIR_TRABAJO:?}/${PAQUETE:?}"
D="$DIR_TRABAJO/$NOMBRE"
[[ -d "$D" ]] || falla "el paquete no contiene la carpeta $NOMBRE"
(cd "$D" && sha256sum -c --quiet SHA256SUMS) || falla "SHA256SUMS del respaldo no coincide"
info "Respaldo $NOMBRE íntegro"

# ── 2. Compatibilidad de esquema ──────────────────────────────
# F9: un respaldo nuevo trae su revisión de Alembic (`alembic_version`), que
# debe existir en alembic/versions de este código. Un respaldo anterior a F9
# solo trae los archivos de la cadena legada (`migraciones`), que deben estar
# en sql/legacy/; al arrancar, el `init` completa lo que falte de la cadena,
# estampa la base restaurada en la revisión base y la lleva a head.
compat=$(python3 "$RAIZ_REPO/src/scripts/backup_compat.py" "$D/manifiesto.json" "$RAIZ_REPO") \
  || falla "no se pudo leer el manifiesto del respaldo"
desconocidas=$(sed -n 1p <<< "$compat")
tipo_respaldo=$(sed -n 2p <<< "$compat")
if [[ -n "$desconocidas" ]]; then
  [[ $FORZAR -eq 1 ]] || falla "el respaldo tiene migraciones que este código no conoce ($desconocidas): actualice el código o use --forzar"
  info "AVISO: migraciones desconocidas aceptadas con --forzar: $desconocidas"
fi
if [[ "$tipo_respaldo" == alembic ]]; then
  info "Respaldo con Alembic: el init lo llevará de su revisión a head"
else
  info "Respaldo anterior a F9 (sin Alembic): el init estampará la base restaurada y la llevará a head"
fi

validar_compose

# ── Confirmación ──────────────────────────────────────────────
PROYECTO="$(proyecto_compose)"
echo "Restauración del respaldo $NOMBRE sobre:" >&2
if ! describir_proyecto restaurar; then
  [[ $SI -eq 1 && "${RESTAURAR_PROYECTO_VACIO:-0}" != 1 ]] \
    && falla "el proyecto '$PROYECTO' está vacío y hay otro despliegue: defina COMPOSE_PROJECT_NAME (o RESTAURAR_PROYECTO_VACIO=1 si es a propósito)"
fi
# F27b: aviso de memoria. La restauración corre pg_restore, importa el almacén
# por el contenedor `api` (pasa por su memoria) y vuelve a levantar init, API y
# workers. RESTORE_MEMORIA_MIN_MB (1536 MB) es un margen prudente, no una
# medición: con menos, conviene parar antes lo que no hace falta (Grafana,
# Uptime Kuma, worker-ml). Solo avisa; no detiene la restauración.
MEMORIA_MIN_MB="${RESTORE_MEMORIA_MIN_MB:-1536}"
if [[ -r /proc/meminfo ]]; then
  disponible_mb=$(( $(awk '/^MemAvailable:/ {print $2}' /proc/meminfo) / 1024 ))
  if (( disponible_mb < MEMORIA_MIN_MB )); then
    info "AVISO: solo hay ${disponible_mb} MB de memoria disponible (se recomiendan ${MEMORIA_MIN_MB} MB)."
    info "       Detenga lo que no necesite (grafana, uptime-kuma, worker-ml) o cierre otros programas antes de seguir."
  fi
fi
if [[ $SI -ne 1 ]]; then
  echo "Se REEMPLAZARÁN la base y los volúmenes de archivos del proyecto '$PROYECTO' por el respaldo $NOMBRE." >&2
  echo "Todas las sesiones se cerrarán y las tareas en cola se descartarán." >&2
  read -r -p "Escriba RESTAURAR para continuar: " resp
  [[ "$resp" == "RESTAURAR" ]] || falla "cancelado"
fi

# ── 3. Detener todo menos postgres, redis y el almacén ───────
corriendo=$(dc ps --status running --services | grep -vxE 'postgres|redis|almacen' || true)
if [[ -n "$corriendo" ]]; then
  info "Deteniendo: $(echo "$corriendo" | tr '\n' ' ')"
  # shellcheck disable=SC2086
  dc stop $corriendo >/dev/null
fi
BASE_SERVICIOS=(postgres redis)
# F11: servicio del almacén S3 propio (SeaweedFS), si el compose lo tiene
# (sin `| grep -q`: con pipefail, grep sale al primer acierto, compose recibe SIGPIPE y
# la condición falla aunque el servicio exista; pasó en el simulacro del CI de F27b)
servicios_compose="$(dc config --services 2>/dev/null || true)"
grep -qx almacen <<< "$servicios_compose" && BASE_SERVICIOS+=(almacen)
dc up -d --no-deps "${BASE_SERVICIOS[@]}" >/dev/null
# Por TCP: en un volumen nuevo, la imagen inicializa la base con un servidor
# temporal que solo escucha en el socket y luego lo reinicia; por el socket
# pg_isready diría "listo" antes de tiempo.
listo() { dc exec -T postgres sh -c 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres'; }
for _ in $(seq 1 90); do
  listo && break
  sleep 2
done
listo || falla "postgres no responde"

# F11: secuencias y últimos ids de la base que se va a reemplazar (vacío en una máquina limpia)
# E0c2: con el dueño; sin permiso sobre una secuencia, PostgreSQL no da error: dice que no tiene valor
if ! con_dueno python -m scripts.backup secuencias > "$DIR_TRABAJO/secuencias_antes.json" 2> "$DIR_TRABAJO/secuencias.err"; then
  info "AVISO: no se pudieron leer los consecutivos de la base que se reemplaza: $(tail -n 1 "$DIR_TRABAJO/secuencias.err")"
  info "       Los documentos nuevos podrían repetir un número ya entregado después del respaldo."
  echo '{}' > "$DIR_TRABAJO/secuencias_antes.json"
fi

# ── 4. Base de datos ──────────────────────────────────────────
info "Restaurando la base (pg_restore en una sola transacción)"
dc exec -T postgres sh -c '
  set -e
  dropdb -U "$POSTGRES_USER" --if-exists --force "$POSTGRES_DB"
  createdb -U "$POSTGRES_USER" -O "$POSTGRES_USER" "$POSTGRES_DB"'
# F13, E0c y E0c2: las políticas de RLS del respaldo nombran los roles aquality_rls, aquality_system
# y grafana_bi (de todo el servidor, no de la base): en un servidor nuevo hay que crearlos antes, o
# pg_restore falla. Sus permisos no se restauran (--no-privileges) y las contraseñas de
# aquality_app_login y grafana_bi no viajan en el respaldo: los vuelve a poner el `init`.
dc exec -T postgres sh -c 'exec psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -q' <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_rls') THEN
    CREATE ROLE aquality_rls NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT pg_has_role(current_user, 'aquality_rls', 'MEMBER') THEN
    EXECUTE format('GRANT aquality_rls TO %I', current_user);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_system') THEN
    CREATE ROLE aquality_system NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT pg_has_role(current_user, 'aquality_system', 'MEMBER') THEN
    EXECUTE format('GRANT aquality_system TO %I', current_user);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'aquality_app_login') THEN
    CREATE ROLE aquality_app_login NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grafana_bi') THEN
    CREATE ROLE grafana_bi NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  END IF;
END $$;
SQL
dc exec -T postgres sh -c \
  'exec pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges --exit-on-error --single-transaction' \
  < "$D/db.dump"

# ── 5. Redis ──────────────────────────────────────────────────
info "Redis: FLUSHALL (sesiones, bloqueos y colas del estado descartado)"
dc exec -T redis redis-cli FLUSHALL >/dev/null

# ── 6. Archivos ───────────────────────────────────────────────
info "Restaurando archivos: ${CARPETAS[*]}"
# F11: solo el `init` monta los volúmenes anteriores con escritura (la API, en solo lectura)
dc run --rm --no-deps -T --entrypoint sh init -c '
  set -e
  for d in "$@"; do mkdir -p "/app/$d"; find "/app/$d" -mindepth 1 -delete; done
  tar -xzf - -C /app' sh "${CARPETAS[@]}" < "$D/archivos.tar.gz"
if [[ -f "$D/almacen.tar.gz" ]]; then
  info "Restaurando el almacén de objetos (los firmados, con bloqueo)"
  gzip -dc "$D/almacen.tar.gz" | dc run --rm --no-deps -T api python -m scripts.backup importar-almacen >&2 \
    || falla "no se pudo restaurar el almacén de objetos (ver arriba)"
else
  info "Respaldo anterior a F11 (sin almacén): el init subirá sus volúmenes al almacén al arrancar"
fi

# ── 7. Tareas que quedaron abiertas en el respaldo ────────────
info "Post-restauración: esquema a la última revisión y tareas abiertas del respaldo → error explícito"
con_dueno python -m scripts.backup post-restauracion --respaldo "$NOMBRE" --antes - \
  < "$DIR_TRABAJO/secuencias_antes.json" >&2

if [[ -n "${RESTORE_INFORME_DIR:-}" ]]; then
  mkdir -p "$RESTORE_INFORME_DIR"
  cp "$D/manifiesto.json" "$RESTORE_INFORME_DIR/"
fi

if [[ $ARRANCAR -ne 1 ]]; then
  info "Restauración lista sin arrancar. Para levantar y verificar:"
  info "  docker compose -f ${COMPOSE_FILE//:/ -f } up -d"
  info "  docker compose -f ${COMPOSE_FILE//:/ -f } exec -T api python -m scripts.backup verificar --url-api http://localhost:8000"
  exit 0
fi

# ── 8. Levantar y verificar ───────────────────────────────────
info "Levantando el compose (el init lleva la base a la última revisión de Alembic)"
dc up -d >/dev/null
ESPERA="${RESTORE_ESPERA_S:-300}"
for _ in $(seq 1 $((ESPERA / 5))); do
  dc exec -T api python -c \
    "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)" \
    >/dev/null 2>&1 && break
  sleep 5
done

info "Verificando SHA-256 de dictámenes, reportes y archivos, y la verificación pública"
set +e
dc exec -T api python -m scripts.backup verificar --manifiesto - --url-api http://localhost:8000 \
  < "$D/manifiesto.json" > "$DIR_TRABAJO/verificacion.json"
rc=$?
set -e
[[ -n "${RESTORE_INFORME_DIR:-}" ]] && cp "$DIR_TRABAJO/verificacion.json" "$RESTORE_INFORME_DIR/"
python3 - "$DIR_TRABAJO/verificacion.json" <<'PY' >&2 || true
import json, sys
v = json.load(open(sys.argv[1], encoding="utf-8"))
r = v["revisados"]
print(f"  dictámenes {r['dictamenes']} · reportes {r['reportes']} · archivos {r['archivos']} · "
      f"objetos {r.get('objetos', 0)} · "
      f"verificación pública {r['verificacion_publica']}")
for f in v["fallos"]:
    print(f"  ✗ {f}")
PY
[[ $rc -eq 0 ]] || falla "la verificación de la restauración falló (ver arriba)"
info "Restauración de $NOMBRE verificada"
