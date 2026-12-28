#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Simulacro de restauración en un entorno limpio (F7)
# ═══════════════════════════════════════════════════════════════
# Comprueba el "Hecho cuando" de F7 sin tocar el despliegue real:
#   1. crea un proyecto de compose aparte, con volúmenes NUEVOS
#      (docker-compose.prod.yml + scripts/compose.prueba-restauracion.yml,
#      sin puertos en 127.0.0.1 y Caddy en 8080/8443);
#   2. restaura el respaldo con scripts/restore.sh (que ya verifica el
#      SHA-256 de cada dictamen, reporte y archivo contra el manifiesto);
#   3. por Caddy, como lo haría el QR: la verificación pública de cada
#      dictamen del respaldo responde `valido` con el mismo SHA-256 del PDF;
#   4. opcional: con HUMO_USUARIO/HUMO_PASSWORD (un usuario que exista en el
#      respaldo) corre scripts/humo_produccion.sh contra el entorno restaurado;
#   5. apaga y borra el entorno (salvo PRUEBA_CONSERVAR=1).
#
# Uso (desde la raíz del repositorio, con las imágenes ya construidas):
#   RESPALDO_AGE_IDENTIDAD=/ruta/clave.txt scripts/prueba_restauracion.sh ORIGEN
#   Variables: PRUEBA_PROYECTO (aquality-prueba-restauracion),
#              PRUEBA_HTTP_PORT (8080), PRUEBA_HTTPS_PORT (8443),
#              PRUEBA_EDGE_NETWORK_PREFIX (10.213.78), PRUEBA_CONSERVAR=1, HUMO_USUARIO, HUMO_PASSWORD.
#              HUMO_USUARIO debe ser admin o ingeniero: el humo crea una auditoría de prueba.
# Pensado para correrlo cada mes y en CI (ver .github/workflows/ci.yml).
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
# shellcheck source=scripts/lib_respaldo.sh
. "$(dirname "$0")/lib_respaldo.sh"

ORIGEN="${1:?uso: scripts/prueba_restauracion.sh ORIGEN}"
requiere docker python3 curl

export COMPOSE_PROJECT_NAME="${PRUEBA_PROYECTO:-aquality-prueba-restauracion}"
export COMPOSE_FILE="docker-compose.prod.yml:scripts/compose.prueba-restauracion.yml"
export CADDY_HTTP_PORT="${PRUEBA_HTTP_PORT:-8080}"
export CADDY_HTTPS_PORT="${PRUEBA_HTTPS_PORT:-8443}"
# E0b: la red de Caddy tiene direcciones fijas; con las del despliegue real no se podría crear
export EDGE_NETWORK_PREFIX="${PRUEBA_EDGE_NETWORK_PREFIX:-10.213.78}"
export FORWARDED_ALLOW_IPS=""   # vacía: la de este Caddy, no la del .env del despliegue real
BASE_PRUEBA="https://localhost:$CADDY_HTTPS_PORT"
# E0e: el simulacro entra por localhost. Con el dominio del .env real, Caddy no tenía certificado para
# localhost (el simulacro fallaba al final) y además intentaba pedir a Let's Encrypt el del despliegue real.
export DOMAIN=localhost
export PUBLIC_URL="$BASE_PRUEBA"

[[ "$COMPOSE_PROJECT_NAME" != "aquality" ]] || falla "el simulacro no puede usar el proyecto del despliegue real"
if [[ -n "$(docker volume ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME")" ]]; then
  falla "el proyecto $COMPOSE_PROJECT_NAME ya tiene volúmenes: no es un entorno limpio (docker compose -p $COMPOSE_PROJECT_NAME down -v)"
fi

apagar() {
  if [[ "${PRUEBA_CONSERVAR:-0}" == "1" ]]; then
    info "Entorno conservado: COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME COMPOSE_FILE=$COMPOSE_FILE"
  else
    dc down -v --remove-orphans >/dev/null 2>&1 || true
  fi
}
trap apagar EXIT

INFORME="$(mktemp -d "${RESPALDO_TMP:-/tmp}/aquality-simulacro.XXXXXX")"
info "Simulacro en el proyecto $COMPOSE_PROJECT_NAME (volúmenes nuevos), Caddy en $BASE_PRUEBA"
# El simulacro restaura A PROPÓSITO en un proyecto vacío mientras el
# despliegue real sigue arriba: se autoriza la protección del paso 0 de F6.
RESTAURAR_PROYECTO_VACIO=1 RESTORE_INFORME_DIR="$INFORME" "$RAIZ_REPO/scripts/restore.sh" --si "$ORIGEN"

# Caddy puede tardar un poco más que la API en emitir el certificado interno
for _ in $(seq 1 30); do
  curl -skf -o /dev/null "$BASE_PRUEBA/health" && break
  sleep 2
done

info "Verificación pública por Caddy de cada dictamen del respaldo"
python3 - "$INFORME/manifiesto.json" "$BASE_PRUEBA" <<'PY'
import json, ssl, sys, urllib.request
m = json.load(open(sys.argv[1], encoding="utf-8"))
base = sys.argv[2]
ctx = ssl.create_default_context()
ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE   # CA interna de Caddy (localhost)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
dictamenes = m.get("dictamenes", [])
if not dictamenes:
    print("  (el respaldo no tiene dictámenes)", file=sys.stderr)
fallos = 0
for d in dictamenes:
    with opener.open(f"{base}/api/v1/auditoria/verificar/{d['huella_sha256']}", timeout=20) as r:
        v = json.load(r)
    ok = v.get("valido") and v.get("pdf_sha256") == d["pdf_sha256"] and v.get("huella_sha256") == d["huella_sha256"]
    fallos += not ok
    print(f"  {'✓' if ok else '✗'} run {d['run_id']} {d['veredicto']} huella {d['huella_sha256'][:16]}… "
          f"pdf {v.get('pdf_sha256', '')[:16]}…", file=sys.stderr)
sys.exit(1 if fallos else 0)
PY

if [[ -n "${HUMO_USUARIO:-}" ]]; then
  info "Humo de producción contra el entorno restaurado"
  BASE_URL="$BASE_PRUEBA" "$RAIZ_REPO/scripts/humo_produccion.sh"
fi

if [[ -n "${PRUEBA_INFORME_DIR:-}" ]]; then
  mkdir -p "$PRUEBA_INFORME_DIR" && cp "$INFORME"/*.json "$PRUEBA_INFORME_DIR/"
fi
info "Simulacro de restauración OK (informe en ${PRUEBA_INFORME_DIR:-$INFORME})"
