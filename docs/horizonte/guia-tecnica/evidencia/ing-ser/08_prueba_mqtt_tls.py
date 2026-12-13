# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python prueba_mqtt_tls.py 55466 tls/ca.crt
# Versiones: Python 3.14.6; aiomqtt 2.5.1, paho-mqtt 2.2.0; broker eclipse-mosquitto:2.0.23@sha256:6a332cc7a8dbe011cbc076180cbb76b37c6f0f55809682ea08e7980ef0112ad9
# Origen en el spike: mqtt2/prueba_mqtt_tls.py
"""Spike ING-b2 (2026-12-13): Mosquitto 2.0.23 con TLS, usuario/contraseña y ACL.
dmz_red101 solo publica en su tema; aquality_ingesta solo lee; anónimo y sin TLS rechazados;
código PUBACK (MQTT v5) de las publicaciones denegadas; sesión persistente QoS 1.
Uso: python prueba_mqtt_tls.py PUERTO RUTA_CA"""
import asyncio, json, ssl, socket, sys, time
import aiomqtt
import paho.mqtt.client as mqtt
from aiomqtt import ProtocolVersion
from paho.mqtt.properties import Properties
from paho.mqtt.packettypes import PacketTypes

H, P, CA = "127.0.0.1", int(sys.argv[1]), sys.argv[2]
CLAVE = "cambiar-en-instalacion"
TEMA = "aquality/org1/red101/telemetria/N001-presion"
V5 = ProtocolVersion.V5

def ctx():
    c = ssl.create_default_context(cafile=CA)   # verifica certificado y nombre (127.0.0.1 en SAN)
    c.minimum_version = ssl.TLSVersion.TLSv1_2
    return c

def cli(usuario, ident, **kw):
    return aiomqtt.Client(H, P, username=usuario, password=CLAVE, protocol=V5, identifier=ident, tls_context=ctx(), **kw)

async def recibir(c, n, seg):
    out = []
    try:
        async with asyncio.timeout(seg):
            async for m in c.messages:
                out.append((str(m.topic), m.payload.decode()))
                if len(out) >= n: break
    except TimeoutError:
        pass
    return out

async def acl():
    async with cli("aquality_ingesta", "spk-consumidor") as cons:
        rc = await cons.subscribe("aquality/+/+/telemetria/#", qos=1)
        print(f"1. aquality_ingesta SUBSCRIBE aquality/+/+/telemetria/# -> {[str(r) for r in rc]}")
        async with cli("dmz_red101", "spk-dmz") as pub:
            lote = {"id_lote": "00000000-0000-4000-8000-000000000001", "lecturas": [
                {"red_id": 101, "nodo_id": "N001", "timestamp": "2026-12-12T22:00:00+00:00", "tipo_sensor": "presion", "valor": 31.2}]}
            await pub.publish(TEMA, json.dumps(lote), qos=1)
            print("2. dmz_red101 PUBLISH en su tema (QoS1) -> sin excepción")
            rc = await pub.subscribe("aquality/#", qos=1)
            print(f"3. dmz_red101 SUBSCRIBE aquality/# -> {[str(r) for r in rc]}  (el broker concede la suscripción, pero la ACL no le entrega nada)")
            await pub.publish("aquality/org2/red201/telemetria/X", "intruso", qos=1)
            got = await recibir(pub, 1, 2)
            print(f"4. dmz_red101 PUBLISH en tema ajeno -> sin excepción; mensajes recibidos por dmz_red101: {len(got)}")
        got = await recibir(cons, 5, 2)
        print(f"5. aquality_ingesta recibió {len(got)} mensaje(s): {[t for t,_ in got]}")
        await cons.publish(TEMA, "falso", qos=1)
        got = await recibir(cons, 1, 2)
        print(f"6. aquality_ingesta PUBLISH -> sin excepción; ¿le llegó su propia publicación? {len(got)}")
    for user, pw in ((None, None), ("dmz_red101", "otra")):
        try:
            async with aiomqtt.Client(H, P, username=user, password=pw, protocol=V5, identifier="spk-x", tls_context=ctx()):
                print(f"7. {user!r}: CONECTÓ (mal)")
        except aiomqtt.MqttError as e:
            print(f"7. usuario={user!r} con TLS: conexión rechazada -> {e}")
    try:
        async with aiomqtt.Client(H, P, username="dmz_red101", password=CLAVE, protocol=V5, identifier="spk-plano", timeout=5):
            print("8. sin TLS: CONECTÓ (mal)")
    except Exception as e:
        print(f"8. sin TLS contra el listener TLS: rechazado -> {type(e).__name__}")
    otro = ssl.create_default_context()   # CA del sistema: no confía en la CA de prueba
    try:
        async with aiomqtt.Client(H, P, username="dmz_red101", password=CLAVE, protocol=V5, identifier="spk-ca", tls_context=otro, timeout=5):
            print("9. CA equivocada: CONECTÓ (mal)")
    except Exception as e:
        print(f"9. cliente que no confía en la CA del broker: rechazado -> {type(e).__name__}")

def puback():
    res = {}
    def on_publish(c, u, mid, rc, props): res[mid] = str(rc)
    for user, tema in (("dmz_red101", TEMA), ("dmz_red101", "aquality/org2/red201/telemetria/X"), ("aquality_ingesta", TEMA)):
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="spk-paho", protocol=mqtt.MQTTv5)
        c.tls_set(ca_certs=CA); c.username_pw_set(user, CLAVE); c.on_publish = on_publish
        c.connect(H, P); c.loop_start()
        info = c.publish(tema, "x", qos=1); info.wait_for_publish(5); time.sleep(0.3)
        print(f"10. paho {user} -> {tema}: PUBACK reason = {res.get(info.mid)}")
        c.loop_stop(); c.disconnect()

async def sesion():
    def props():
        p = Properties(PacketTypes.CONNECT); p.SessionExpiryInterval = 3600; return p
    def consumidor():
        return cli("aquality_ingesta", "aquality-ingesta-1", clean_start=False, properties=props())
    async with consumidor() as c:
        await c.subscribe("aquality/+/+/telemetria/#", qos=1)
    async with cli("dmz_red101", "spk-dmz2") as pub:
        for i in range(3):
            await pub.publish(TEMA, f"lote-{i}", qos=1)
    got = []
    async with consumidor() as c:
        try:
            async with asyncio.timeout(3):
                async for m in c.messages:
                    got.append(m.payload.decode())
                    if len(got) == 3: break
        except TimeoutError:
            pass
    print(f"11. sesión persistente (SessionExpiryInterval=3600, clean_start=False): 3 publicados con el consumidor desconectado; al reconectar recibió {len(got)}: {got}")

asyncio.run(acl())
puback()
asyncio.run(sesion())
