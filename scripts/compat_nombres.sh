#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Compatibilidad con instalaciones de nombres antiguos (F10a)
# ═══════════════════════════════════════════════════════════════
# Desde F10a los valores por defecto son POSTGRES_DB=aquality y
# POSTGRES_USER=aquality_app. Una instalación de prueba creada antes
# (base `bluemetrics`, a veces usuario `bmuser`) sigue funcionando si su
# .env declara los nombres con los que se creó. Este script lo comprueba:
#
#   scripts/compat_nombres.sh            # solo informa
#   scripts/compat_nombres.sh --aplicar  # agrega POSTGRES_DB al .env si falta
#
# Levanta solo `postgres` (no toca datos), lista las bases y, si el .env no
# fija POSTGRES_DB y la única base de la plataforma es `bluemetrics`, la
# fija. Nunca cambia POSTGRES_USER: antes de F10a era obligatorio, así que
# ya está en el .env de toda instalación de producción.
#
# Respaldos: restore.sh restaura en la base y el usuario del .env actual
# (pg_restore --no-owner --no-privileges), así que un respaldo hecho con
# los nombres antiguos se restaura igual en una instalación nueva.
# Ver docs/operacion/GUIA_BACKUP_RESTORE.md, sección 5.5.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
# shellcheck source=scripts/lib_respaldo.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib_respaldo.sh"

APLICAR=0
[[ "${1:-}" == "--aplicar" ]] && APLICAR=1

BASE_ANTIGUA="bluemetrics"
ENV_ARCHIVO="${ENV_ARCHIVO:-.env}"

[[ -f "$ENV_ARCHIVO" ]] || falla "no existe $ENV_ARCHIVO en $(pwd)"
validar_compose

if grep -qE '^[[:space:]]*POSTGRES_DB=' "$ENV_ARCHIVO"; then
  info "$ENV_ARCHIVO ya fija POSTGRES_DB=$(grep -E '^[[:space:]]*POSTGRES_DB=' "$ENV_ARCHIVO" | tail -n1 | cut -d= -f2-): nada que hacer."
  exit 0
fi

info "Proyecto: $(proyecto_compose). Levantando solo postgres para listar las bases…"
dc up -d postgres >/dev/null
for _ in $(seq 1 60); do
  dc exec -T postgres sh -c 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres' && break
  sleep 2
done
bases=$(dc exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -Atc "SELECT datname FROM pg_database WHERE NOT datistemplate"')

if grep -qx "aquality" <<< "$bases"; then
  info "La base 'aquality' existe: la instalación ya usa los nombres nuevos."
  exit 0
fi
if ! grep -qx "$BASE_ANTIGUA" <<< "$bases"; then
  info "No hay base '$BASE_ANTIGUA' ni 'aquality' (instalación nueva o vacía): el init creará 'aquality'."
  exit 0
fi

info "Instalación anterior a F10a: la base se llama '$BASE_ANTIGUA' y $ENV_ARCHIVO no fija POSTGRES_DB."
if [[ $APLICAR -eq 1 ]]; then
  {
    echo ""
    echo "# F10a: instalación creada con el nombre antiguo de la base (compatibilidad)"
    echo "POSTGRES_DB=$BASE_ANTIGUA"
  } >> "$ENV_ARCHIVO"
  info "Agregado POSTGRES_DB=$BASE_ANTIGUA a $ENV_ARCHIVO. Levante el resto con: docker compose -f docker-compose.prod.yml up -d"
else
  info "Agregue POSTGRES_DB=$BASE_ANTIGUA a $ENV_ARCHIVO (o ejecute este script con --aplicar) antes de levantar la plataforma."
  exit 3
fi
