#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Prueba de humo del despliegue de producción (F1 + F2 + F3)
# ═══════════════════════════════════════════════════════════════
# Recorre el criterio "Hecho cuando" de F1 y F2 contra un despliegue vivo,
# por el mismo dominio que usará el navegador (Caddy):
#   1. /health sano y /config.json del frontend
#   1b. Valkey rechaza a quien no trae la contraseña (E0b)
#   1c. el rol de Grafana solo lee los reportes (E0c)
#   1d. la API no entra con el dueño de la base ni tiene su contraseña (E0c2)
#   2. sin sesión: /tiles y el WebSocket de SCADA responden 401 (F2), y
#      /docs y /openapi.json también (solo admin desde F6)
#   3. login con un usuario real (cookies httpOnly)
#   4. tesela por /tiles con la sesión (la sirve la API, E0b), con datos de una
#      red de su organización; las vistas globales, las tablas y las redes
#      ajenas, 403 (F13); una posición imposible, 422
#   5. auditoría de epanet/ejemplos/proyecto_nuevo_epsg9377.inp → sin hallazgos (APROBADO
#      o, con reglas pendientes de confirmar, APROBADO_CON_OBSERVACIONES),
#      y su tarea registrada en tareas_async como COMPLETED (F3)
#   6. reporte semanal generado y descargable (tarea COMPLETED, F3)
#   6b. plan de visita (F12): se crea con las sugerencias, se simula a la hora
#      de la visita, sale el PDF con su enlace; el enlace abre el plan sin
#      sesión, no sirve como sesión y deja de abrir al cerrar el plan
#   7. cerrar sesión revoca el token: la misma petición responde 401 (F2)
#   8. opcional (HUMO_BLOQUEO=1): 10 logins fallidos → 429 con Retry-After.
#      Va al final porque deja bloqueada la IP del humo LOGIN_BLOQUEO_MINUTOS
#      (15 min por defecto): no se debe activar contra un servidor en uso.
#
# Uso:
#   BASE_URL=https://localhost HUMO_USUARIO=... HUMO_PASSWORD=... \
#     [HUMO_BLOQUEO=1] scripts/humo_produccion.sh
# Las credenciales vienen del entorno; nunca se escriben en el repositorio.
# Requiere curl y python3; en el servidor, además docker (para los pasos 1b a 1d).
# El compose es el de COMPOSE_FILE y COMPOSE_PROJECT_NAME, como en los respaldos.
# ═══════════════════════════════════════════════════════════════
set -euo pipefail

BASE_URL="${BASE_URL:-https://localhost}"
USUARIO="${HUMO_USUARIO:?definir HUMO_USUARIO}"
CLAVE="${HUMO_PASSWORD:?definir HUMO_PASSWORD}"
RED="${HUMO_RED:-cerete}"
INP="${HUMO_INP:-$(dirname "$0")/../epanet/ejemplos/proyecto_nuevo_epsg9377.inp}"
# Tesela z14 que cubre el casco urbano de Cereté (la red de ejemplo)
TESELA="${HUMO_TESELA:-14/4742/7785}"
ESPERA_S="${HUMO_ESPERA_S:-180}"

CURL=(curl -sS --fail-with-body --max-time 60)
[[ "$BASE_URL" == https://localhost* ]] && CURL+=(-k)   # CA interna de Caddy
# Sin --fail: para comprobar códigos de estado esperados (401, 404, 429)
ESTADO=(curl -sS -o /dev/null -w '%{http_code}' --max-time 60)
[[ "$BASE_URL" == https://localhost* ]] && ESTADO+=(-k)
JAR=$(mktemp)
trap 'rm -f "$JAR"' EXIT

ok()    { printf '  ✓ %s\n' "$*"; }
falla() { printf '  ✗ %s\n' "$*" >&2; exit 1; }
json()  { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

echo "Humo de producción contra $BASE_URL"

# ── 1. Salud y configuración en ejecución ─────────────────────
estado=$("${CURL[@]}" "$BASE_URL/health" | json 'd["status"]') || falla "/health no responde"
[[ "$estado" == "healthy" ]] || falla "/health: $estado"
ok "/health: healthy"

martin=$("${CURL[@]}" "$BASE_URL/config.json" | json 'd["martinUrl"]') || falla "/config.json no responde"
ok "/config.json: martinUrl=$martin"

# ── 1b. Valkey exige contraseña (E0b) ─────────────────────────
# Valkey no pasa por Caddy: se comprueba dentro de su contenedor, sin la contraseña que
# el compose le da a redis-cli. Contra un servidor remoto no se puede: se dice y se sigue.
if [[ "$BASE_URL" == https://localhost* || -n "${COMPOSE_PROJECT_NAME:-}" ]]; then
  COMPOSE=(docker compose)
  IFS=':' read -r -a archivos <<< "${COMPOSE_FILE:-docker-compose.prod.yml}"
  for f in "${archivos[@]}"; do COMPOSE+=(-f "$(dirname "$0")/../$f"); done
  [[ -n "${COMPOSE_PROJECT_NAME:-}" ]] && COMPOSE+=(-p "$COMPOSE_PROJECT_NAME")
  r=$("${COMPOSE[@]}" exec -T redis env -u REDISCLI_AUTH redis-cli ping 2>&1) || true
  [[ "$r" == *NOAUTH* ]] || falla "Valkey sin contraseña respondió '$r' (se esperaba NOAUTH)"
  r=$("${COMPOSE[@]}" exec -T redis redis-cli ping 2>&1) || true
  [[ "$r" == PONG ]] || falla "Valkey con la contraseña del .env respondió '$r' (se esperaba PONG)"
  ok "Valkey sin contraseña: rechazado (NOAUTH)"

  # ── 1c. El rol de Grafana puede entrar, lee los reportes y nada más (E0c) ──
  r=$("${COMPOSE[@]}" exec -T postgres sh -c 'psql -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "
    SELECT r.rolcanlogin AND NOT r.rolsuper AND NOT r.rolbypassrls AND 'statement_timeout=5s' = ANY (r.rolconfig)
           AND has_table_privilege('grafana_bi', 'mv_network_pressure_daily', 'SELECT')
           AND NOT has_any_column_privilege('grafana_bi', 'users', 'SELECT')
           AND NOT has_any_column_privilege('grafana_bi', 'service_accounts', 'SELECT')
           AND NOT has_table_privilege('aquality_rls', 'mv_network_pressure_daily', 'SELECT')
      FROM pg_roles r WHERE r.rolname = 'grafana_bi'" 2>&1) || true
  [[ "$r" == t ]] || falla "el rol grafana_bi no tiene los permisos esperados: '$r'"
  ok "Grafana: rol de solo lectura con límite de 5 s, sin acceso a usuarios ni claves"

  # ── 1d. La API entra con un usuario que no es dueño de la base (E0c2) ──
  r=$("${COMPOSE[@]}" exec -T postgres sh -c 'psql -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' sh "
    SELECT r.rolcanlogin AND NOT r.rolinherit AND NOT r.rolsuper AND NOT r.rolbypassrls AND NOT r.rolcreaterole
           AND NOT s.rolsuper AND NOT s.rolbypassrls AND NOT s.rolcanlogin
           AND NOT has_table_privilege('aquality_system', 'access_logs', 'UPDATE, DELETE, TRUNCATE')
           AND EXISTS (SELECT 1 FROM pg_stat_activity WHERE usename = 'aquality_app_login')
           AND NOT EXISTS (SELECT 1 FROM pg_class c WHERE c.relowner IN (r.oid, s.oid))
      FROM pg_roles r, pg_roles s WHERE r.rolname = 'aquality_app_login' AND s.rolname = 'aquality_system'" 2>&1) || true
  [[ "$r" == t ]] || falla "el usuario de la aplicación no tiene los permisos esperados: '$r'"
  r=$("${COMPOSE[@]}" exec -T api sh -c 'echo "${MIGRATIONS_DATABASE_URL:-}${POSTGRES_PASSWORD:-}"' 2>&1) || true
  [[ -z "$r" ]] || falla "el contenedor de la API tiene la contraseña del dueño de la base"
  ok "API: entra con aquality_app_login, sin ser dueña de la base ni conocer su contraseña"
else
  echo "  – Valkey sin contraseña y roles de la base: NO comprobados (el humo no corre en el servidor)"
fi

# ── 2. Sin sesión: teselas y WebSocket cerrados ───────────────
c=$("${ESTADO[@]}" "$BASE_URL/tiles/mvt_nodes/$TESELA")
[[ "$c" == "401" ]] || falla "/tiles sin sesión respondió $c (se esperaba 401)"
ok "/tiles sin sesión: 401"
for ruta in /docs /openapi.json; do
  c=$("${ESTADO[@]}" "$BASE_URL$ruta")
  [[ "$c" == "401" ]] || falla "$ruta sin sesión respondió $c (se esperaba 401: solo admin, F6)"
done
ok "/docs y /openapi.json sin sesión: 401 (F6)"
c=$("${ESTADO[@]}" --http1.1 -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" \
  "$BASE_URL/api/v1/scada/control/ws/1")
[[ "$c" == "401" ]] || falla "WebSocket de SCADA sin sesión respondió $c (se esperaba 401)"
ok "WebSocket de SCADA sin sesión: 401"

# ── 3. Login ──────────────────────────────────────────────────
token=$("${CURL[@]}" -c "$JAR" -X POST "$BASE_URL/api/v1/auth/login" \
  --data-urlencode "username=$USUARIO" --data-urlencode "password=$CLAVE" \
  | json 'd["access_token"]') || falla "login rechazado"
AUTH=(-H "Authorization: Bearer $token")
ok "login de '$USUARIO'"

# ── 4. Tesela con la sesión (cookie httpOnly) ───────
# F13: solo las funciones mvt_network_* con una red u organización visible para el usuario
org_id=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/auth/me" | json 'd["organization_id"]') \
  || falla "/auth/me no entrega la organización"
bytes=$("${CURL[@]}" -b "$JAR" -o /dev/null -w '%{size_download}' "$BASE_URL/tiles/mvt_network_nodes/$TESELA?org=$org_id") \
  || falla "tesela mvt_network_nodes/$TESELA de la organización no responde con sesión"
[[ "$bytes" -gt 0 ]] || falla "tesela mvt_network_nodes/$TESELA vacía (¿red importada?)"
ok "tesela de todas las redes de la organización $org_id con sesión: $bytes bytes"
for fuente in mvt_nodes nodes; do
  c=$("${ESTADO[@]}" -b "$JAR" "$BASE_URL/tiles/$fuente/$TESELA")
  [[ "$c" == "403" ]] || falla "/tiles/$fuente respondió $c (se esperaba 403: no se publica, F13)"
done
ok "las vistas globales y las tablas no se publican (403)"
c=$("${ESTADO[@]}" -b "$JAR" "$BASE_URL/tiles/mvt_network_nodes/$TESELA?network=2147483647")
[[ "$c" == "403" ]] || falla "tesela de una red ajena respondió $c (se esperaba 403, F13)"
ok "tesela de una red que no es de la organización: 403"
c=$("${ESTADO[@]}" -b "$JAR" "$BASE_URL/tiles/mvt_network_nodes/2/4/0?org=$org_id")
[[ "$c" == "422" ]] || falla "tesela fuera del mapa respondió $c (se esperaba 422)"
# En dos pasos: con una tubería, `grep -q` termina al encontrar la línea, curl falla al escribir y pipefail lo cuenta
cabeceras=$("${CURL[@]}" -b "$JAR" -D - -o /dev/null "$BASE_URL/tiles/mvt_network_nodes/$TESELA?org=$org_id") \
  || falla "tesela mvt_network_nodes/$TESELA no responde al pedir sus cabeceras"
grep -qi '^cache-control:.*private' <<< "$cabeceras" || falla "la tesela no trae Cache-Control: private"
ok "tesela fuera del mapa: 422; las teselas no se guardan en cachés compartidas"
# Paso 0A de F27: teselas por red con la versión de su importación
red_tesela=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/networks/" \
  | json '" ".join(str(v) for v in next(((x["id"], x["tiles_version"]) for x in d if x["code"] == "cerete"), (d[0]["id"], d[0]["tiles_version"])))') \
  || falla "/networks no entrega la versión de las teselas"
read -r red_id red_v <<<"$red_tesela"
bytes=$("${CURL[@]}" -b "$JAR" -o /dev/null -w '%{size_download}' \
  "$BASE_URL/tiles/mvt_network_nodes/$TESELA?network=$red_id&v=$red_v") \
  || falla "tesela mvt_network_nodes de la red $red_id no responde"
[[ "$bytes" -gt 0 ]] || falla "tesela mvt_network_nodes de la red $red_id vacía"
ok "tesela por red (red=$red_id, v=$red_v): $bytes bytes"

# ── 4. Auditoría del diseño nuevo de ejemplo ──────────────────
pid=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/audits/projects" \
  -F "name=Humo F1 $(date +%Y%m%d-%H%M%S)" -F "type=diseno_nuevo" -F "design_population=2900" \
  -F "zone=urbana" -F "zone_type=residencial_unifamiliar" \
  -F "net_supply_rate=120" -F "altitude_masl=15" -F "k1=1.3" -F "k2=1.6" -F "losses_pct=20" \
  -F "hydrant_diameter_mm=75" -F "density_pop_ha=120" \
  -F "file=@$INP;type=text/plain" | json 'd["id"]') || falla "no se pudo crear el proyecto de auditoría"
lanzada=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/audits/projects/$pid/execute") \
  || falla "no se pudo lanzar la auditoría"
run=$(echo "$lanzada" | json 'd["run_id"]')
tarea_aud=$(echo "$lanzada" | json 'd["task_id"]')

veredicto=""
for _ in $(seq 1 "$ESPERA_S"); do
  r=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/audits/projects/$pid/runs/$run")
  est=$(echo "$r" | json 'd["status"]')
  if [[ "$est" == "completado" || "$est" == "error" ]]; then
    veredicto=$(echo "$r" | json 'd.get("verdict") or d.get("error")')
    # Sin hallazgos ni reglas sin evaluar; "con observaciones" solo se admite si
    # la única causa son reglas pendientes de confirmar (desde el cotejo con el
    # texto literal de F27 no queda ninguna en la base de una instalación nueva).
    # El proyecto declara zona, tipo de zona y los valores de diseño, como el formulario.
    limpio=$(echo "$r" | json 'int(not d.get("findings") and not d["summary"]["rules_not_evaluated"]
      and (d["verdict"] == "APROBADO" or (d["verdict"] == "APROBADO_CON_OBSERVACIONES"
      and bool(d["summary"]["pending_rules"]))))' 2>/dev/null || echo 0)
    break
  fi
  sleep 1
done
[[ "$limpio" == "1" ]] \
  || falla "auditoría $run: estado=$est veredicto=$veredicto (se esperaba APROBADO, o con observaciones solo por reglas pendientes)"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/audits/projects/$pid/opinion.pdf" \
  || falla "dictamen PDF no disponible"
ok "auditoría $run del proyecto $pid: $veredicto sin hallazgos, dictamen PDF disponible"
for _ in $(seq 1 15); do  # on_success escribe justo después de cerrar el run
  seguimiento=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tasks/$tarea_aud" \
    | json '"%s/%s" % (d["db_status"], d["attempts"])')
  [[ "$seguimiento" == COMPLETED/* ]] && break
  sleep 1
done
[[ "$seguimiento" == "COMPLETED/1" ]] || falla "tarea de auditoría $tarea_aud: $seguimiento (se esperaba COMPLETED/1)"
ok "tarea de auditoría registrada: COMPLETED en 1 intento (F3)"

# ── 5. Reporte semanal ────────────────────────────────────────
tarea=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/reports/weekly?network_code=$RED" \
  | json 'd["task_id"]') || falla "no se pudo pedir el reporte"
estado=""
for _ in $(seq 1 "$ESPERA_S"); do
  estado=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tasks/$tarea" | json 'd["state"]')
  [[ "$estado" == "SUCCESS" || "$estado" == "FAILURE" ]] && break
  sleep 1
done
[[ "$estado" == "SUCCESS" ]] || falla "reporte $tarea: $estado"
for _ in $(seq 1 15); do
  estado_db=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tasks/$tarea" | json 'd["db_status"]')
  [[ "$estado_db" == "COMPLETED" ]] && break
  sleep 1
done
[[ "$estado_db" == "COMPLETED" ]] || falla "reporte $tarea: tareas_async=$estado_db (se esperaba COMPLETED)"
rid=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/reports/history" \
  | json 'd["data"][0]["id"]') \
  || falla "historial de reportes vacío"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/reports/download/$rid" || falla "reporte $rid no descargable"
ok "reporte semanal de $RED generado (id $rid) y descargable"

# ── 6b. Plan de visita de campo y su enlace de solo lectura (F12) ──
red_id=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/networks/" \
  | json "[r['id'] for r in d if r['code'] == '$RED'][0]") || falla "la red $RED no existe"
fecha=$(python3 -c "from datetime import datetime,timezone,timedelta; print((datetime.now(timezone.utc)-timedelta(hours=3)).isoformat())")
plan=$("${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visits/plans" \
  -d "{\"network_id\": $red_id, \"name\": \"Humo F12\", \"visit_date\": \"$fecha\", \"limit\": 3}" \
  | json 'd["id"]') || falla "no se pudo crear el plan de visita"
sim=""
for _ in $(seq 1 "$ESPERA_S"); do
  sim=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/visits/plans/$plan" | json 'd["simulation"]["status"]')
  [[ "$sim" == "lista" || "$sim" == "error" ]] && break
  sleep 1
done
[[ "$sim" == "lista" ]] || falla "simulación del plan $plan: $sim (se esperaba lista)"
CAB=$(mktemp)
"${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST -D "$CAB" -o "$CAB.pdf" \
  "$BASE_URL/api/v1/visits/plans/$plan/pdf" -d '{"days": 1}' || falla "PDF del plan $plan"
[[ "$(head -c 5 "$CAB.pdf")" == "%PDF-" ]] || falla "el PDF del plan no es un PDF"
token_visita=$(tr -d '\r' < "$CAB" | sed -n 's/^[Xx]-[Vv]isit-[Ll]ink: .*#t=//p')
rm -f "$CAB" "$CAB.pdf"
[[ -n "$token_visita" ]] || falla "el PDF no devolvió el enlace del QR"
nombre=$("${CURL[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visits/link" \
  -d "{\"token\": \"$token_visita\"}" | json 'd["name"]') || falla "el enlace no abre el plan sin sesión"
[[ "$nombre" == "Humo F12" ]] || falla "el enlace abrió otro plan: $nombre"
c=$("${ESTADO[@]}" -H "Authorization: Bearer $token_visita" "$BASE_URL/api/v1/auth/me")
[[ "$c" == "401" ]] || falla "el token del enlace sirvió como sesión ($c)"
c=$("${ESTADO[@]}" "$BASE_URL/visit")
[[ "$c" == "200" ]] || falla "la página pública /visit respondió $c"
"${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST -o /dev/null \
  "$BASE_URL/api/v1/visits/plans/$plan/close" -d '{"confirm_pending": true}' || falla "cierre del plan $plan"
c=$("${ESTADO[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visits/link" -d "{\"token\": \"$token_visita\"}")
[[ "$c" == "404" ]] || falla "el enlace siguió abriendo tras cerrar el plan ($c)"
ok "plan de visita $plan: simulado a la hora de la visita, PDF con enlace, solo lectura sin sesión y revocado al cerrar (F12)"

# ── 7. Cerrar sesión revoca el token ──────────────────────────
c=$("${ESTADO[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/auth/logout")
[[ "$c" == "204" ]] || falla "logout respondió $c"
c=$("${ESTADO[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/auth/me")
[[ "$c" == "401" ]] || falla "token revocado respondió $c (se esperaba 401)"
ok "logout: el token revocado responde 401"

# ── 8. Límite de intentos de login (opcional, bloquea la IP) ──
if [[ "${HUMO_BLOQUEO:-0}" == "1" ]]; then
  intruso="humo_bloqueo_$(date +%s)"
  for i in $(seq 1 10); do
    c=$("${ESTADO[@]}" -D "$JAR.h" -X POST "$BASE_URL/api/v1/auth/login" \
      --data-urlencode "username=$intruso" --data-urlencode "password=incorrecta-$i")
    if [[ $i -lt 10 ]]; then
      [[ "$c" == "401" ]] || falla "intento fallido $i respondió $c (se esperaba 401)"
    fi
  done
  [[ "$c" == "429" ]] || falla "el décimo intento fallido respondió $c (se esperaba 429)"
  grep -qi '^retry-after: *[0-9]' "$JAR.h" || falla "el 429 no trae Retry-After"
  rm -f "$JAR.h"
  ok "10 intentos fallidos de login: 429 con Retry-After"
fi

echo "Humo de producción: OK"
