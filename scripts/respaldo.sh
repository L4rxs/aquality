#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Respaldo completo del despliegue de producción (F7)
# ═══════════════════════════════════════════════════════════════
# Respalda, en un solo archivo cifrado:
#   db.dump           pg_dump en formato custom de la base completa
#   archivos.tar.gz   volúmenes epanet_modelos, epanet_calibrados,
#                     epanet_auditoria y reportes_pdf (anteriores a F11)
#   almacen.tar.gz    F11: cada objeto del almacén de objetos (modelos por
#                     versión, dictámenes, PDF firmados, reportes, perfiles)
#                     y su índice almacen.json (SHA-256 y si es inmutable)
#   manifiesto.json   dictámenes (huella y SHA-256 del PDF), reportes,
#                     SHA-256 de cada archivo, revisión de Alembic y conteos
#   SHA256SUMS        de los anteriores
#
# Orden: manifiesto → base → archivos → almacén. Los PDF y los .inp se escriben antes
# que su fila en la base, así que todo lo que la base del respaldo menciona
# ya está en el disco cuando se copian los archivos.
#
# Redis NO se respalda (decisión documentada en docs/operacion/GUIA_BACKUP_RESTORE.md):
# sesiones, bloqueos de login y contadores son efímeros; las tareas en cola
# tienen su registro en tareas_async y la restauración las cierra con un
# error explícito para que se vuelvan a lanzar.
#
# Configuración (entorno o .env; el entorno manda):
#   RESPALDO_DESTINO                 local:/var/backups/aquality (defecto) o
#                                    s3://bucket/prefijo (S3 o MinIO)
#   RESPALDO_S3_ENDPOINT             p. ej. https://minio.interno:9000 (MinIO)
#   AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_DEFAULT_REGION
#   RESPALDO_AGE_DESTINATARIOS       claves públicas age (age1…), separadas por espacio
#   RESPALDO_AGE_DESTINATARIOS_ARCHIVO   o un archivo con una clave por línea
#   RESPALDO_SIN_CIFRAR=1            solo para pruebas: sin cifrado
#   RESPALDO_RETENCION_DIAS          30 por defecto
#   RESPALDO_RETENCION_MINIMA        siempre se conservan los N más recientes (3)
#   RESPALDO_AVISO_URL               URL a la que se hace GET al terminar bien
#                                    (p. ej. monitor push de Uptime Kuma)
#   RESPALDO_TMP                     carpeta de trabajo (por defecto /tmp)
#   COMPOSE_FILE               archivos de compose separados por ':'
#                              (por defecto docker-compose.prod.yml; nunca
#                              el docker-compose.yml de desarrollo)
#   COMPOSE_PROJECT_NAME       proyecto (por defecto el `name:` del compose,
#                              `aquality`)
#
# Uso (desde la raíz del repositorio desplegado):
#   scripts/respaldo.sh
# Imprime en stdout la ubicación final del respaldo.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
# shellcheck source=scripts/lib_respaldo.sh
. "$(dirname "$0")/lib_respaldo.sh"

cargar_config
requiere docker python3 tar gzip sha256sum

DESTINO="${RESPALDO_DESTINO:-local:/var/backups/aquality}"
RETENCION_DIAS="${RESPALDO_RETENCION_DIAS:-30}"
RETENCION_MINIMA="${RESPALDO_RETENCION_MINIMA:-3}"
[[ "$RETENCION_DIAS" =~ ^[0-9]+$ && "$RETENCION_MINIMA" =~ ^[0-9]+$ ]] \
  || falla "RESPALDO_RETENCION_DIAS y RESPALDO_RETENCION_MINIMA deben ser enteros"

# ── Cifrado ───────────────────────────────────────────────────
DESTINATARIOS=()
if [[ "${RESPALDO_SIN_CIFRAR:-0}" == "1" ]]; then
  info "AVISO: respaldo SIN cifrar (RESPALDO_SIN_CIFRAR=1); no usar en producción"
else
  requiere age
  for r in ${RESPALDO_AGE_DESTINATARIOS:-}; do DESTINATARIOS+=(-r "$r"); done
  [[ -n "${RESPALDO_AGE_DESTINATARIOS_ARCHIVO:-}" ]] && DESTINATARIOS+=(-R "$RESPALDO_AGE_DESTINATARIOS_ARCHIVO")
  [[ ${#DESTINATARIOS[@]} -gt 0 ]] \
    || falla "definir RESPALDO_AGE_DESTINATARIOS (clave pública age1…) o RESPALDO_AGE_DESTINATARIOS_ARCHIVO"
fi

case "$DESTINO" in
  local:/*|s3://?*) ;;
  *) falla "RESPALDO_DESTINO debe ser local:/ruta/absoluta o s3://bucket/prefijo (es '$DESTINO')" ;;
esac

validar_compose
PROYECTO="$(proyecto_compose)"
echo "Respaldo de:" >&2
describir_proyecto || true
grep -qx postgres <<< "$(dc ps --status running --services || true)" \
  || falla "postgres no está corriendo en el proyecto de compose '$PROYECTO' (si el despliegue tiene otro nombre, exporte COMPOSE_PROJECT_NAME)"

NOMBRE="aquality_$(date -u +%Y%m%dT%H%M%SZ)"
umask 077
DIR_TRABAJO="$(mktemp -d "${RESPALDO_TMP:-/tmp}/aquality-respaldo.XXXXXX")"
export DIR_TRABAJO
trap 'rm -rf "${DIR_TRABAJO:?}"' EXIT
D="$DIR_TRABAJO/$NOMBRE"
mkdir "$D"

# ── 1. Manifiesto de la base (con el dueño, en el servicio init) ──
info "Manifiesto de dictámenes, reportes y conteos"
con_dueno python -m scripts.backup manifiesto > "$D/manifiesto_bd.json"

# ── 2. Base de datos ──────────────────────────────────────────
info "pg_dump de la base"
dc exec -T postgres sh -c 'exec pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$D/db.dump"
[[ -s "$D/db.dump" ]] || falla "pg_dump no produjo datos"

# ── 3. Volúmenes de archivos ──────────────────────────────────
info "Archivos: ${CARPETAS[*]}"
en_api tar -C /app -cf - "${CARPETAS[@]}" | gzip -6 > "$D/archivos.tar.gz"

# ── 3b. Almacén de objetos (F11) ──────────────────────────────
info "Almacén de objetos"
en_api python -m scripts.backup exportar-almacen | gzip -6 > "$D/almacen.tar.gz"

# ── 4. Manifiesto final: base + SHA-256 de cada archivo ───────
CODIGO="$(git -C "$RAIZ_REPO" rev-parse --short HEAD 2>/dev/null || echo desconocido)"
python3 - "$D" "$NOMBRE" "$CODIGO" "$PROYECTO" <<'PY'
import hashlib, json, sys, tarfile
from datetime import datetime, timezone
d, nombre, codigo, proyecto = sys.argv[1:5]
with open(f"{d}/manifiesto_bd.json", encoding="utf-8") as f:
    bd = json.load(f)
archivos = {}
with tarfile.open(f"{d}/archivos.tar.gz", "r:gz") as t:
    for m in t:
        if m.isfile():
            archivos[m.name] = hashlib.sha256(t.extractfile(m).read()).hexdigest()
objetos = {}
with tarfile.open(f"{d}/almacen.tar.gz", "r:gz") as t:
    for m in t:
        if m.name == "almacen.json":
            objetos = json.load(t.extractfile(m))["objetos"]
manifiesto = {"respaldo": {"nombre": nombre, "creado_en": datetime.now(timezone.utc).isoformat(),
                           "codigo": codigo, "proyecto_compose": proyecto,
                           "redis": "no se respalda (ver docs/operacion/GUIA_BACKUP_RESTORE.md)"},
              **bd, "archivos": archivos, "objetos": objetos}
with open(f"{d}/manifiesto.json", "w", encoding="utf-8") as f:
    json.dump(manifiesto, f, ensure_ascii=False, indent=1)
print(f"{len(bd['dictamenes'])} dictámenes, {len(bd['reportes'])} reportes, "
      f"{len(archivos)} archivos, {len(objetos)} objetos "
      f"({sum(1 for o in objetos.values() if o['inmutable'])} bloqueados), "
      f"{bd['tareas_abiertas']} tareas abiertas", file=sys.stderr)
for p in bd.get("problemas_origen", []):
    print(f"AVISO (ya en el origen): {p}", file=sys.stderr)
PY
rm -f "${D:?}/manifiesto_bd.json"
(cd "$D" && sha256sum db.dump archivos.tar.gz almacen.tar.gz manifiesto.json > SHA256SUMS)

# ── 5. Paquete (cifrado con age) ──────────────────────────────
if [[ ${#DESTINATARIOS[@]} -gt 0 ]]; then
  PAQUETE="$NOMBRE.tar.age"
  tar -C "$DIR_TRABAJO" -cf - "$NOMBRE" | age "${DESTINATARIOS[@]}" -o "$DIR_TRABAJO/$PAQUETE"
else
  PAQUETE="$NOMBRE.tar"
  tar -C "$DIR_TRABAJO" -cf "$DIR_TRABAJO/$PAQUETE" "$NOMBRE"
fi
(cd "$DIR_TRABAJO" && sha256sum "$PAQUETE" > "$PAQUETE.sha256")
info "Paquete $PAQUETE ($(du -h "$DIR_TRABAJO/$PAQUETE" | cut -f1))"

# ── 6. Destino y retención ────────────────────────────────────
LIMITE=$(( $(date -u +%s) - RETENCION_DIAS * 86400 ))

case "$DESTINO" in
  local:*)
    DIR="${DESTINO#local:}"
    mkdir -p "$DIR"
    cp "$DIR_TRABAJO/$PAQUETE" "$DIR_TRABAJO/$PAQUETE.sha256" "$DIR/"
    (cd "$DIR" && sha256sum -c --quiet "$PAQUETE.sha256") || falla "la copia en $DIR no coincide"
    UBICACION="$DIR/$PAQUETE"
    # Más recientes primero; los RETENCION_MINIMA primeros nunca se borran
    mapfile -t todos < <(find "$DIR" -maxdepth 1 -name 'aquality_*Z.tar*' ! -name '*.sha256' -printf '%f\n' | sort -r)
    for i in "${!todos[@]}"; do
      f="${todos[$i]}"
      (( i < RETENCION_MINIMA )) && continue
      e=$(epoch_de_nombre "$f") || continue
      if (( e < LIMITE )); then
        rm -f "${DIR:?}/${f:?}" "${DIR:?}/${f:?}.sha256"
        info "Retención: borrado $f"
      fi
    done
    ;;
  s3://*)
    BASE="${DESTINO%/}"
    aws_s3 cp --only-show-errors "$DIR_TRABAJO/$PAQUETE" "$BASE/$PAQUETE"
    aws_s3 cp --only-show-errors "$DIR_TRABAJO/$PAQUETE.sha256" "$BASE/$PAQUETE.sha256"
    UBICACION="$BASE/$PAQUETE"
    mapfile -t todos < <(aws_s3 ls "$BASE/" | awk '{print $NF}' | grep -E '^aquality_.*Z\.tar(\.age)?$' | sort -r)
    for i in "${!todos[@]}"; do
      f="${todos[$i]}"
      (( i < RETENCION_MINIMA )) && continue
      e=$(epoch_de_nombre "$f") || continue
      if (( e < LIMITE )); then
        # Con bloqueo de objeto (WORM) el borrado falla antes de tiempo: no es un error del respaldo
        if aws_s3 rm --only-show-errors "$BASE/$f" && aws_s3 rm --only-show-errors "$BASE/$f.sha256"; then
          info "Retención: borrado $f"
        else
          info "AVISO: no se pudo borrar $f (¿bloqueo de objeto vigente?)"
        fi
      fi
    done
    ;;
esac

if [[ -n "${RESPALDO_AVISO_URL:-}" ]]; then
  curl -fsS --max-time 20 -o /dev/null "$RESPALDO_AVISO_URL" || info "AVISO: no se pudo notificar a RESPALDO_AVISO_URL"
fi

info "Respaldo terminado: $UBICACION"
echo "$UBICACION"
