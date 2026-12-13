"""Conductor del spike: hace de API (crear ejecución, sondear, aprobar con reautenticación)."""
import hashlib, hmac, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import psycopg
from tareas_spike import conectar, ejecutar_asistente, reanudar_asistente

ORG, USU = 1, 1
HASH = hashlib.sha256(b"cambiar-en-instalacion").hexdigest()  # stand-in de usuarios.hashed_password del spike


def reautenticar(password: str) -> None:
    """Stand-in del spike. En Aquality: api.services.firma.reautenticar (403 si falla, 429 tras 5 fallos)."""
    if not hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(), HASH):
        raise PermissionError("403 Contraseña incorrecta")


def esperar(ejecucion_id, finales, plazo=60):
    t = time.time()
    while time.time() - t < plazo:
        with conectar(ORG, USU) as c:
            e = c.execute("SELECT estado FROM asistente_ejecuciones WHERE id=%s", (ejecucion_id,)).fetchone()[0]
        if e in finales:
            return e
        time.sleep(0.5)
    return "plazo_vencido"


def nueva_ejecucion(pregunta):
    with conectar(ORG, USU) as c:
        conv = c.execute("INSERT INTO asistente_conversaciones (organizacion_id, usuario_id, red_id, titulo) VALUES (aq_org_actual(), aq_usuario_actual(), 1, 'spike') RETURNING id").fetchone()[0]
        eid = c.execute("INSERT INTO asistente_ejecuciones (conversacion_id, organizacion_id, usuario_id, pregunta) VALUES (%s, aq_org_actual(), aq_usuario_actual(), %s) RETURNING id", (conv, pregunta)).fetchone()[0]
    return eid


def aprobar(eid, decision, password, motivo):
    reautenticar(password)  # antes de tocar la BD
    with conectar(ORG, USU) as c:
        n = c.execute("UPDATE asistente_aprobaciones SET estado=%s, motivo=%s, decidido_por=aq_usuario_actual(), decidido_en=now(), reautenticado=true "
                      "WHERE ejecucion_id=%s AND estado='pendiente'", (decision, motivo, eid)).rowcount
    return n


for decision in ("aprobada", "rechazada"):
    print(f"\n######## Flujo con decisión = {decision} ########")
    eid = nueva_ejecucion("¿Qué pasa si cierro la tubería P-118 de la red 9? Prepara la orden.")
    r = ejecutar_asistente.delay(eid, ORG, USU)
    print("1. encolada ejecutar_asistente task_id =", r.id[:8], "...")
    print("   estado tras ejecutar:", esperar(eid, {"esperando_aprobacion", "completada", "error", "bloqueada_fidelidad"}), "| resultado:", r.get(timeout=30))
    with conectar(ORG, USU) as c:
        print("   aprobaciones:", c.execute("SELECT herramienta, estado, argumentos FROM asistente_aprobaciones WHERE ejecucion_id=%s", (eid,)).fetchall())
    try:
        aprobar(eid, decision, "contraseña-equivocada", "x")
    except PermissionError as e:
        print("2. aprobar con contraseña errónea ->", e, "(no se toca la BD)")
    print("3. aprobar con reautenticación correcta -> filas actualizadas:", aprobar(eid, decision, "cambiar-en-instalacion", "prueba del spike"))
    r2 = reanudar_asistente.delay(eid, ORG, USU)
    print("4. encolada reanudar_asistente; estado final:", esperar(eid, {"completada", "error", "bloqueada_fidelidad"}), "| resultado:", r2.get(timeout=30))
    with conectar(ORG, USU) as c:
        resp, fid = c.execute("SELECT respuesta, fidelidad FROM asistente_ejecuciones WHERE id=%s", (eid,)).fetchone()
        print("   respuesta:", resp)
        print("   fidelidad:", fid)
        try:
            c.execute("UPDATE asistente_aprobaciones SET estado='aprobada' WHERE ejecucion_id=%s", (eid,))
        except psycopg.Error as e:
            print("5. cambiar una decisión ya registrada ->", type(e).__name__, str(e).splitlines()[0])

print("\n######## RLS: la organización B no ve las ejecuciones de A ########")
with conectar(2, 3) as c:
    print("filas visibles para org 2:", c.execute("SELECT count(*) FROM asistente_ejecuciones").fetchone()[0],
          "| aprobaciones:", c.execute("SELECT count(*) FROM asistente_aprobaciones").fetchone()[0])
with conectar(ORG, USU) as c:
    print("filas visibles para org 1:", c.execute("SELECT count(*) FROM asistente_ejecuciones").fetchone()[0])

print("\n######## NUB: apagado por defecto; activación solo inserción con reautenticación ########")
with conectar(ORG, 2) as c:
    print("estado NUB org 1 sin filas:", c.execute("SELECT * FROM ia_nube_estado WHERE organizacion_id=1").fetchall(), "(sin filas = apagado)")
    try:
        c.execute("INSERT INTO ia_nube_activaciones (organizacion_id, accion, perfil, usuario_id, reautenticado, motivo) VALUES (1,'activar','perfil_nube_1',2,false,'x')")
    except psycopg.Error as e:
        print("activar sin reautenticación ->", type(e).__name__, str(e).splitlines()[0]); c.rollback()
        c.execute("SELECT set_config('role', 'aquality_rls', false), set_config('app.organizacion_id', '1', false)")
    c.execute("INSERT INTO ia_nube_activaciones (organizacion_id, accion, perfil, usuario_id, reautenticado, motivo) VALUES (1,'activar','perfil_nube_1',2,true,'contrato firmado')")
    print("estado NUB org 1 tras activar:", c.execute("SELECT organizacion_id, activa, perfil FROM ia_nube_estado").fetchall())
    try:
        c.execute("DELETE FROM ia_nube_activaciones")
    except psycopg.Error as e:
        print("borrar el historial de NUB ->", type(e).__name__, str(e).splitlines()[0])
