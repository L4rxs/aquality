#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Rotación de claves
# ═══════════════════════════════════════════════════════════════
# Cambia las claves del .env y las que viven dentro de un servicio:
#   - SECRET_KEY (JWT): todos vuelven a iniciar sesión
#   - POSTGRES_PASSWORD (dueño de la base)
#   - APP_DB_PASSWORD (usuario de la API y los workers, E0c2)
#   - GRAFANA_BI_PASSWORD (rol de solo lectura de Grafana, E0c)
#   - REDIS_PASSWORD (Valkey, E0b)
#   - GRAFANA_ADMIN_PASSWORD
#
# E0c2: PostgreSQL guarda sus contraseñas en el volumen; POSTGRES_PASSWORD solo
# cuenta al crear la base. Antes se cambiaba en el .env y no en la base.
#
# El .env y la base nunca quedan con claves distintas. Lo que hace falta para
# volver atrás se guarda en .env.rotacion/ antes de tocar nada:
#   1. env.nuevo y revertir.sql (las contraseñas que tiene hoy la base, cifradas);
#   2. la base cambia todas las suyas en una sola transacción;
#   3. env.nuevo reemplaza al .env de una vez (mv);
#   4. se borra .env.rotacion/ y se levanta la plataforma.
# Si algo falla antes del paso 3, la base vuelve a las claves del .env. Si el
# servidor se apaga a mitad de camino, el script lo arregla la próxima vez que
# corra, antes de preguntar nada.
#
# Uso, como root, desde la carpeta desplegada:
#   sudo scripts/rotate-secrets.sh
# Variables: COMPOSE_FILE y COMPOSE_PROJECT_NAME, como en los respaldos;
# BACKUP_DIR (/var/backups/aquality), donde queda la copia del .env anterior.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail
# shellcheck source=scripts/lib_respaldo.sh
. "$(dirname "$0")/lib_respaldo.sh"

[[ $EUID -eq 0 ]] || falla "este script debe ejecutarse como root (use sudo)"
[[ -f .env ]] || falla "no hay .env en $RAIZ_REPO"
requiere docker python3 openssl
umask 077
BACKUP_DIR="${BACKUP_DIR:-/var/backups/aquality}"
ESTADO="$RAIZ_REPO/.env.rotacion"

# `exec -T` lee la entrada estándar: donde no se le da una, va </dev/null, o se come la respuesta del usuario
# Por el socket del contenedor: funciona aunque la contraseña del .env no sea la de la base
sql_dueno() { dc exec -T postgres sh -c 'exec psql -X -q -At -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres'; }

# Entra por la red del contenedor, que sí pide contraseña (127.0.0.1 no la pide)
puede_entrar() { # usuario contraseña
  printf '%s\n' "$2" | dc exec -T postgres sh -c \
    'read -r PGPASSWORD; export PGPASSWORD; exec psql -X -At -h "$(hostname -i | cut -d" " -f1)" -U "$1" -d "$POSTGRES_DB" -c "SELECT 1"' \
    sh "$1" >/dev/null 2>&1
}

valor_env() { sed -n "s/^$1=//p" "${2:-.env}" | tail -n 1; }

esperar_postgres() {
  local _
  for _ in $(seq 1 60); do
    dc exec -T postgres sh -c 'pg_isready -q -h 127.0.0.1 -U "$POSTGRES_USER" -d postgres' </dev/null && return 0
    sleep 2
  done
  return 1
}

# Deja la base con las claves del .env que está puesto. Sirve igual si la base alcanzó a cambiar o no.
deshacer() {
  [[ -d "$ESTADO" ]] || return 0
  if [[ -f "$ESTADO/env.nuevo" ]] && ! cmp -s "$ESTADO/env.nuevo" .env && [[ -s "$ESTADO/revertir.sql" ]]; then
    sql_dueno < "$ESTADO/revertir.sql" || return 1
    info "La base volvió a las claves del .env anterior"
  fi
  rm -rf "${ESTADO:?}"
}

# Grafana guarda la clave del administrador en su volumen: la variable solo cuenta la primera vez.
# Se mira lo que corre ahora, no lo que corría antes: después de un apagón no corría nada
clave_grafana() {
  local _
  dc ps --status running --services | grep -x grafana >/dev/null || return 0
  for _ in $(seq 1 30); do
    valor_env GRAFANA_ADMIN_PASSWORD | dc exec -T grafana \
      grafana cli --homepath /usr/share/grafana admin reset-admin-password --password-from-stdin >/dev/null 2>&1 && return 0
    sleep 3
  done
  info "AVISO: Grafana conserva la clave de administrador anterior; cámbiela en su página con la que quedó en el .env"
}

# ── 0. Una rotación que quedó a medias ────────────────────────
if [[ -d "$ESTADO" ]]; then
  info "Hay una rotación a medias: primero se deja la base con las claves del .env"
  dc up -d --no-deps postgres >/dev/null
  esperar_postgres || falla "postgres no responde; la rotación a medias sigue pendiente en $ESTADO"
  nuevas=0
  if cmp -s "$ESTADO/env.nuevo" .env; then
    nuevas=1
    info "El .env ya tenía las claves nuevas, y la base también"
  fi
  deshacer || falla "no se pudo revertir la rotación a medias; no borre $ESTADO y vuelva a intentar"
  dc up -d >/dev/null
  [[ $nuevas -eq 0 ]] || clave_grafana
  info "Listo: el .env y la base tienen las mismas claves. Puede rotarlas ahora si quiere"
fi

validar_compose
[[ -n "$(dc ps --status running --services | grep -x postgres || true)" ]] \
  || falla "postgres no está corriendo en el proyecto '$(proyecto_compose)' (si tiene otro nombre, exporte COMPOSE_PROJECT_NAME)"
DUENO="$(dc exec -T postgres printenv POSTGRES_USER </dev/null | tr -d '\r')"
[[ "$(sql_dueno <<< "SELECT count(*) FROM pg_roles WHERE rolname = 'aquality_app_login'")" == 1 ]] \
  || falla "la base no tiene el usuario aquality_app_login: levante primero esta versión (docs/operacion/GUIA_ACTUALIZACION.md, sección 10)"
puede_entrar "$DUENO" "$(valor_env POSTGRES_PASSWORD)" \
  || info "AVISO: POSTGRES_PASSWORD del .env no es la de la base (versiones anteriores de este script las dejaban distintas). Esta rotación las iguala."

cat >&2 <<'T'

  Se van a cambiar estas claves:
    • SECRET_KEY (sesiones)
    • POSTGRES_PASSWORD y APP_DB_PASSWORD (base de datos)
    • GRAFANA_BI_PASSWORD y GRAFANA_ADMIN_PASSWORD (Grafana)
    • REDIS_PASSWORD (Valkey)

  La plataforma se detiene unos minutos y todos deben iniciar sesión de nuevo.
  Las tareas en cola se conservan.

T
read -r -p "  Escriba ROTAR para continuar: " resp || resp=""
[[ "$resp" == ROTAR ]] || { info "Rotación cancelada: no se cambió nada"; exit 0; }

# ── 1. Claves nuevas, y lo necesario para volver atrás ────────
mkdir -p "$BACKUP_DIR"
COPIA="$BACKUP_DIR/.env.backup.$(date +%Y%m%d_%H%M%S)"
cp .env "$COPIA"
info "Copia del .env anterior: $COPIA"

CORRIENDO="$(dc ps --status running --services | grep -vx postgres || true)"
al_salir() {
  local rc=$?
  trap - EXIT INT TERM
  if [[ -d "$ESTADO" ]]; then
    info "La rotación no terminó (código $rc): se deshace"
    if deshacer; then
      # shellcheck disable=SC2086
      dc up -d --no-recreate $CORRIENDO >/dev/null 2>&1 || info "AVISO: levante la plataforma con: docker compose -f $COMPOSE_FILE up -d"
      info "No se cambió ninguna clave"
    else
      info "ERROR: no se pudo revertir. No borre $ESTADO y vuelva a correr este script: lo termina de arreglar"
    fi
  fi
  exit "$rc"
}
trap al_salir EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir "$ESTADO"
python3 - .env "$ESTADO/env.nuevo" "$DUENO" <<'PY'
import re, secrets, sys
origen, destino, dueno = sys.argv[1:4]
nuevas = {n: secrets.token_hex(32) for n in
          ("SECRET_KEY", "POSTGRES_PASSWORD", "APP_DB_PASSWORD", "GRAFANA_BI_PASSWORD", "REDIS_PASSWORD")}
nuevas["GRAFANA_ADMIN_PASSWORD"] = secrets.token_hex(16)
with open(origen, encoding="utf-8", newline="") as f:
    texto = f.read()
for nombre, valor in nuevas.items():
    texto, veces = re.subn(rf"(?m)^{nombre}=[^\r\n]*", f"{nombre}={valor}", texto)
    if not veces:
        texto = texto.rstrip("\n") + f"\n{nombre}={valor}\n"
texto = re.sub(r"(?m)^GF_SECURITY_ADMIN_PASSWORD=[^\r\n]*",
               f"GF_SECURITY_ADMIN_PASSWORD={nuevas['GRAFANA_ADMIN_PASSWORD']}", texto)
# Direcciones completas (DATABASE_URL_HOST y parecidas): cada usuario con la suya
for usuario, nombre in ((dueno, "POSTGRES_PASSWORD"), ("aquality_app_login", "APP_DB_PASSWORD")):
    texto = re.sub(rf"(postgresql(?:\+\w+)?://{re.escape(usuario)}):[^@\s]*@", rf"\g<1>:{nuevas[nombre]}@", texto)
with open(destino, "w", encoding="utf-8", newline="") as f:
    f.write(texto)
PY
chmod --reference=.env "$ESTADO/env.nuevo"
chown --reference=.env "$ESTADO/env.nuevo"
# Lo que la base tiene hoy, ya cifrado (pg_authid no guarda la contraseña)
sql_dueno > "$ESTADO/revertir.parcial" <<SQL
SELECT 'BEGIN;';
SELECT format('ALTER ROLE %I PASSWORD %L;', rolname, rolpassword) FROM pg_authid
 WHERE rolname IN ('$DUENO', 'aquality_app_login', 'grafana_bi');
SELECT 'COMMIT;';
SQL
grep -q '^COMMIT;$' "$ESTADO/revertir.parcial" || falla "no se pudieron leer las claves actuales de la base"
mv "$ESTADO/revertir.parcial" "$ESTADO/revertir.sql"
sync

# ── 2. Detener, y cambiar las claves dentro de la base ────────
info "Deteniendo la plataforma (postgres sigue arriba)"
# shellcheck disable=SC2086
[[ -z "$CORRIENDO" ]] || dc stop $CORRIENDO >/dev/null
info "Cambiando las contraseñas dentro de PostgreSQL"
# Las claves son hexadecimales y van por la entrada estándar; los SET evitan que queden en el registro
sql_dueno <<SQL
BEGIN;
SET LOCAL log_statement = 'none';
SET LOCAL log_min_duration_statement = -1;
SET LOCAL log_min_error_statement = 'panic';
SET LOCAL password_encryption = 'scram-sha-256';
ALTER ROLE "$DUENO" PASSWORD '$(valor_env POSTGRES_PASSWORD "$ESTADO/env.nuevo")';
ALTER ROLE aquality_app_login PASSWORD '$(valor_env APP_DB_PASSWORD "$ESTADO/env.nuevo")';
ALTER ROLE grafana_bi PASSWORD '$(valor_env GRAFANA_BI_PASSWORD "$ESTADO/env.nuevo")';
COMMIT;
SQL
puede_entrar "$DUENO" "$(valor_env POSTGRES_PASSWORD "$ESTADO/env.nuevo")" \
  && puede_entrar aquality_app_login "$(valor_env APP_DB_PASSWORD "$ESTADO/env.nuevo")" \
  || falla "la base no acepta las claves nuevas"

# ── 3. El .env, de una vez ────────────────────────────────────
cp -p "$ESTADO/env.nuevo" "$ESTADO/env.listo"
sync
mv -f "$ESTADO/env.listo" .env
rm -rf "${ESTADO:?}"
trap - EXIT INT TERM
info "El .env y la base tienen las claves nuevas"

# ── 4. Levantar con las claves nuevas ─────────────────────────
levantar() {
  dc up -d >/dev/null || return 1
  # Los servicios de un perfil (worker-ml, flower) solo vuelven si estaban corriendo
  # shellcheck disable=SC2086
  [[ -z "$CORRIENDO" ]] || dc up -d $CORRIENDO >/dev/null
}
levantar || falla "las claves ya cambiaron en el .env y en la base, pero la plataforma no levantó: revise el error y corra 'docker compose -f $COMPOSE_FILE up -d'"

clave_grafana

info "Rotación terminada. Las claves nuevas están en $RAIZ_REPO/.env: guárdelas en su gestor de contraseñas"
info "La copia con las anteriores ($COPIA) se puede borrar cuando compruebe que todo funciona"
