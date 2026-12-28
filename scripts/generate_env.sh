#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Crea el .env de una instalación nueva (E0e)
# ═══════════════════════════════════════════════════════════════
# Copia .env.example, pone una clave aleatoria distinta en cada GENERAR_… y
# ajusta el dominio. No toca un .env que ya existe: para cambiar claves de una
# instalación en uso está scripts/rotate-secrets.sh.
#
# Uso, desde la carpeta de la plataforma:
#   scripts/generate_env.sh aquality.empresa.com
# Guía: docs/operacion/GUIA_INSTALACION.md, sección 4.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail

fail() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

domain="${1:-}"
[[ "$domain" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] \
    || fail "indique el dominio, en minúsculas y sin https:// (ejemplo: scripts/generate_env.sh aquality.empresa.com)"
cd "$(dirname "$0")/.."
[[ ! -e .env ]] || fail "ya existe un .env en $PWD; no se modifica"
command -v openssl >/dev/null || fail "falta openssl"

content=""
while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" =~ ^([A-Z][A-Z0-9_]*)=GENERAR_ ]]; then
        line="${BASH_REMATCH[1]}=$(openssl rand -hex 32)"
    elif [[ "$line" == DOMAIN=* ]]; then
        line="DOMAIN=$domain"
    elif [[ "$line" == PUBLIC_URL=* ]]; then
        line="PUBLIC_URL=https://$domain"
    fi
    content+="$line"$'\n'
done < .env.example

umask 077
printf '%s' "$content" > .env

echo "Se creó $PWD/.env para https://$domain, con claves propias y lectura solo para su usuario."
echo "- Guarde una copia fuera del servidor: sin ella no se recuperan las claves."
echo "- Primer ingreso: ADMIN_INICIAL_USUARIO y ADMIN_INICIAL_PASSWORD de ese archivo."
