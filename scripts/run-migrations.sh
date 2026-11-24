#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Migraciones del esquema (F9: Alembic)
# ═══════════════════════════════════════════════════════════════
# Hasta F9 este script aplicaba a mano los archivos de sql/ en un orden
# mantenido aquí. Ese orden ya no existe: el único camino para crear o
# actualizar el esquema es Alembic (alembic/versions). La cadena anterior
# quedó congelada en sql/legacy/ (ver su README).
#
# El servicio `init` del compose de producción migra solo en cada arranque.
# Este script hace lo mismo a demanda, con la imagen de la API:
#   - base vacía: alembic upgrade head;
#   - base anterior a F9 (sin alembic_version): completa la cadena legada si
#     faltaba algo, alembic stamp 0001_esquema_base y upgrade head;
#   - base ya versionada: alembic upgrade head.
#
# Uso:
#   scripts/run-migrations.sh            # migrar (lo mismo que el init)
#   scripts/run-migrations.sh estado     # qué revisión tiene la base
# Variables: COMPOSE_FILE (por defecto docker-compose.prod.yml) y
# COMPOSE_PROJECT_NAME, como en los scripts de respaldo.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail

ACCION="${1:-migrar}"
case "$ACCION" in
  migrar|estado) ;;
  *) echo "Uso: $0 [migrar|estado]" >&2; exit 2 ;;
esac

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"
ARGS=()
IFS=':' read -r -a ARCHIVOS <<< "${COMPOSE_FILE:-docker-compose.prod.yml}"
for f in "${ARCHIVOS[@]}"; do ARGS+=(-f "$f"); done
[[ -n "${COMPOSE_PROJECT_NAME:-}" ]] && ARGS+=(-p "$COMPOSE_PROJECT_NAME")

echo "Aquality — migraciones del esquema con Alembic (${ACCION})"
# `run` espera a que postgres esté sano (depends_on del init)
if [[ "$ACCION" == migrar ]]; then
  docker compose "${ARGS[@]}" run --rm init python -m scripts.inicializar_plataforma --solo-esquema
else
  docker compose "${ARGS[@]}" run --rm init python -m scripts.migraciones estado
fi
