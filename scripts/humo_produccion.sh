#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════
# Aquality — Prueba de humo del despliegue de producción (F1 + F2 + F3)
# ═══════════════════════════════════════════════════════════════
# Recorre el criterio "Hecho cuando" de F1 y F2 contra un despliegue vivo,
# por el mismo dominio que usará el navegador (Caddy):
#   1. /health sano y /config.json del frontend
#   2. sin sesión: /tiles y el WebSocket de SCADA responden 401 (F2), y
#      /docs y /openapi.json también (solo admin desde F6)
#   3. login con un usuario real (cookies httpOnly)
#   4. tesela de Martin por /tiles con la sesión, con datos de una red de su
#      organización; las vistas globales y las redes ajenas, 403 (F13)
#      importada; una tabla que Martin no publica responde 404 (F2)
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
# Requiere curl y python3.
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

# ── 2. Sin sesión: teselas y WebSocket cerrados ───────────────
c=$("${ESTADO[@]}" "$BASE_URL/tiles/mvt_nodos/$TESELA")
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

# ── 4. Tesela de Martin con la sesión (cookie httpOnly) ───────
# F13: solo las funciones mvt_red_* con una red u organización visible para el usuario
org_id=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/auth/me" | json 'd["organizacion_id"]') \
  || falla "/auth/me no entrega la organización"
bytes=$("${CURL[@]}" -b "$JAR" -o /dev/null -w '%{size_download}' "$BASE_URL/tiles/mvt_red_nodos/$TESELA?org=$org_id") \
  || falla "tesela mvt_red_nodos/$TESELA de la organización no responde con sesión"
[[ "$bytes" -gt 0 ]] || falla "tesela mvt_red_nodos/$TESELA vacía (¿red importada?)"
ok "tesela de todas las redes de la organización $org_id con sesión: $bytes bytes"
for fuente in mvt_nodos nodos; do
  c=$("${ESTADO[@]}" -b "$JAR" "$BASE_URL/tiles/$fuente/$TESELA")
  [[ "$c" == "403" ]] || falla "/tiles/$fuente respondió $c (se esperaba 403: no se publica, F13)"
done
ok "las vistas globales y las tablas no se publican (403)"
c=$("${ESTADO[@]}" -b "$JAR" "$BASE_URL/tiles/mvt_red_nodos/$TESELA?red=2147483647")
[[ "$c" == "403" ]] || falla "tesela de una red ajena respondió $c (se esperaba 403, F13)"
ok "tesela de una red que no es de la organización: 403"
# Paso 0A de F27: teselas por red con la versión de su importación
red_tesela=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/redes/" \
  | json '" ".join(str(v) for v in next(((x["id"], x["teselas_version"]) for x in d if x["codigo"] == "cerete"), (d[0]["id"], d[0]["teselas_version"])))') \
  || falla "/redes no entrega la versión de las teselas"
read -r red_id red_v <<<"$red_tesela"
bytes=$("${CURL[@]}" -b "$JAR" -o /dev/null -w '%{size_download}' \
  "$BASE_URL/tiles/mvt_red_nodos/$TESELA?red=$red_id&v=$red_v") \
  || falla "tesela mvt_red_nodos de la red $red_id no responde"
[[ "$bytes" -gt 0 ]] || falla "tesela mvt_red_nodos de la red $red_id vacía"
ok "tesela por red (red=$red_id, v=$red_v): $bytes bytes"

# ── 4. Auditoría del diseño nuevo de ejemplo ──────────────────
pid=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/auditoria/proyectos" \
  -F "nombre=Humo F1 $(date +%Y%m%d-%H%M%S)" -F "tipo=diseno_nuevo" -F "poblacion_diseno=2900" \
  -F "zona=urbana" -F "tipo_zona=residencial_unifamiliar" \
  -F "dotacion_neta=120" -F "altitud_msnm=15" -F "k1=1.3" -F "k2=1.6" -F "perdidas_pct=20" \
  -F "diametro_hidrante_mm=75" -F "densidad_hab_ha=120" \
  -F "file=@$INP;type=text/plain" | json 'd["id"]') || falla "no se pudo crear el proyecto de auditoría"
lanzada=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/auditoria/proyectos/$pid/ejecutar") \
  || falla "no se pudo lanzar la auditoría"
run=$(echo "$lanzada" | json 'd["run_id"]')
tarea_aud=$(echo "$lanzada" | json 'd["task_id"]')

veredicto=""
for _ in $(seq 1 "$ESPERA_S"); do
  r=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/auditoria/proyectos/$pid/auditorias/$run")
  est=$(echo "$r" | json 'd["estado"]')
  if [[ "$est" == "completado" || "$est" == "error" ]]; then
    veredicto=$(echo "$r" | json 'd.get("veredicto") or d.get("error")')
    # Sin hallazgos ni reglas sin evaluar; "con observaciones" solo se admite si
    # la única causa son reglas pendientes de confirmar (desde el cotejo con el
    # texto literal de F27 no queda ninguna en la base de una instalación nueva).
    # El proyecto declara zona, tipo de zona y los valores de diseño, como el formulario.
    limpio=$(echo "$r" | json 'int(not d.get("hallazgos") and not d["resumen"]["reglas_no_evaluadas"]
      and (d["veredicto"] == "APROBADO" or (d["veredicto"] == "APROBADO_CON_OBSERVACIONES"
      and bool(d["resumen"]["reglas_pendientes"]))))' 2>/dev/null || echo 0)
    break
  fi
  sleep 1
done
[[ "$limpio" == "1" ]] \
  || falla "auditoría $run: estado=$est veredicto=$veredicto (se esperaba APROBADO, o con observaciones solo por reglas pendientes)"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/auditoria/proyectos/$pid/dictamen.pdf" \
  || falla "dictamen PDF no disponible"
ok "auditoría $run del proyecto $pid: $veredicto sin hallazgos, dictamen PDF disponible"
for _ in $(seq 1 15); do  # on_success escribe justo después de cerrar el run
  seguimiento=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tareas/$tarea_aud" \
    | json '"%s/%s" % (d["estado_db"], d["intentos"])')
  [[ "$seguimiento" == COMPLETED/* ]] && break
  sleep 1
done
[[ "$seguimiento" == "COMPLETED/1" ]] || falla "tarea de auditoría $tarea_aud: $seguimiento (se esperaba COMPLETED/1)"
ok "tarea de auditoría registrada: COMPLETED en 1 intento (F3)"

# ── 5. Reporte semanal ────────────────────────────────────────
tarea=$("${CURL[@]}" "${AUTH[@]}" -X POST "$BASE_URL/api/v1/reportes/semanal?red_codigo=$RED" \
  | json 'd["task_id"]') || falla "no se pudo pedir el reporte"
estado=""
for _ in $(seq 1 "$ESPERA_S"); do
  estado=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tareas/$tarea" | json 'd["state"]')
  [[ "$estado" == "SUCCESS" || "$estado" == "FAILURE" ]] && break
  sleep 1
done
[[ "$estado" == "SUCCESS" ]] || falla "reporte $tarea: $estado"
for _ in $(seq 1 15); do
  estado_db=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/tareas/$tarea" | json 'd["estado_db"]')
  [[ "$estado_db" == "COMPLETED" ]] && break
  sleep 1
done
[[ "$estado_db" == "COMPLETED" ]] || falla "reporte $tarea: tareas_async=$estado_db (se esperaba COMPLETED)"
rid=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/reportes/historial" \
  | json 'd["datos"][0]["id"]') \
  || falla "historial de reportes vacío"
"${CURL[@]}" "${AUTH[@]}" -o /dev/null "$BASE_URL/api/v1/reportes/descargar/$rid" || falla "reporte $rid no descargable"
ok "reporte semanal de $RED generado (id $rid) y descargable"

# ── 6b. Plan de visita de campo y su enlace de solo lectura (F12) ──
red_id=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/redes/" \
  | json "[r['id'] for r in d if r['codigo'] == '$RED'][0]") || falla "la red $RED no existe"
fecha=$(python3 -c "from datetime import datetime,timezone,timedelta; print((datetime.now(timezone.utc)-timedelta(hours=3)).isoformat())")
plan=$("${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visitas/planes" \
  -d "{\"red_id\": $red_id, \"nombre\": \"Humo F12\", \"fecha_visita\": \"$fecha\", \"limite\": 3}" \
  | json 'd["id"]') || falla "no se pudo crear el plan de visita"
sim=""
for _ in $(seq 1 "$ESPERA_S"); do
  sim=$("${CURL[@]}" "${AUTH[@]}" "$BASE_URL/api/v1/visitas/planes/$plan" | json 'd["simulacion"]["estado"]')
  [[ "$sim" == "lista" || "$sim" == "error" ]] && break
  sleep 1
done
[[ "$sim" == "lista" ]] || falla "simulación del plan $plan: $sim (se esperaba lista)"
CAB=$(mktemp)
"${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST -D "$CAB" -o "$CAB.pdf" \
  "$BASE_URL/api/v1/visitas/planes/$plan/pdf" -d '{"dias": 1}' || falla "PDF del plan $plan"
[[ "$(head -c 5 "$CAB.pdf")" == "%PDF-" ]] || falla "el PDF del plan no es un PDF"
token_visita=$(tr -d '\r' < "$CAB" | sed -n 's/^[Xx]-[Ee]nlace-[Vv]isita: .*#t=//p')
rm -f "$CAB" "$CAB.pdf"
[[ -n "$token_visita" ]] || falla "el PDF no devolvió el enlace del QR"
nombre=$("${CURL[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visitas/enlace" \
  -d "{\"token\": \"$token_visita\"}" | json 'd["nombre"]') || falla "el enlace no abre el plan sin sesión"
[[ "$nombre" == "Humo F12" ]] || falla "el enlace abrió otro plan: $nombre"
c=$("${ESTADO[@]}" -H "Authorization: Bearer $token_visita" "$BASE_URL/api/v1/auth/me")
[[ "$c" == "401" ]] || falla "el token del enlace sirvió como sesión ($c)"
c=$("${ESTADO[@]}" "$BASE_URL/visita")
[[ "$c" == "200" ]] || falla "la página pública /visita respondió $c"
"${CURL[@]}" "${AUTH[@]}" -H "Content-Type: application/json" -X POST -o /dev/null \
  "$BASE_URL/api/v1/visitas/planes/$plan/cerrar" -d '{"confirmar_pendientes": true}' || falla "cierre del plan $plan"
c=$("${ESTADO[@]}" -H "Content-Type: application/json" -X POST "$BASE_URL/api/v1/visitas/enlace" -d "{\"token\": \"$token_visita\"}")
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
