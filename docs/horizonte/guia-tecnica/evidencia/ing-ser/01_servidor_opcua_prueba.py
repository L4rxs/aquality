# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python servidor_prueba.py 55464 (lo lanza 05_correr_opcua.sh)
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/servidor_prueba.py
"""Servidor OPC UA de PRUEBA (hace de SCADA del operador). Spike ING-a, 2026-12-12.
Solo Basic256Sha256 SignAndEncrypt, solo usuario/contraseña, dos usuarios:
  lector   -> rol de solo lectura (ruleset propio: sin Write ni Call)
  operador -> rol Admin (puede escribir; existe solo para demostrar que la variable SÍ es escribible)
"""
import asyncio, math, socket, sys
from pathlib import Path
from cryptography.x509.oid import ExtendedKeyUsageOID
from asyncua import Server, ua
from asyncua.crypto.cert_gen import setup_self_signed_certificate
from asyncua.crypto.permission_rules import (PermissionRuleset, User, UserRole,
                                             USER_TYPES, ADMIN_TYPES)

PUERTO = int(sys.argv[1]) if len(sys.argv) > 1 else 55464
CLAVE = "cambiar-en-instalacion"   # contraseña de prueba del spike
CERTS = Path(__file__).parent / "certs"

ESCRITURA = {ua.ObjectIds.WriteRequest_Encoding_DefaultBinary,
             ua.ObjectIds.CallRequest_Encoding_DefaultBinary}

class ReglasSoloLectura(PermissionRuleset):
    """User = lectura+suscripción sin Write/Call; Admin = todo; Anonymous = nada."""
    def __init__(self):
        lectura = {ua.NodeId(t) for t in USER_TYPES if t not in ESCRITURA}
        todo = {ua.NodeId(t) for t in USER_TYPES + ADMIN_TYPES}
        self._p = {UserRole.User: lectura, UserRole.Admin: todo, UserRole.Anonymous: set()}
    def check_validity(self, user, action_type_id, body):
        return action_type_id in self._p[user.role]

class Usuarios:
    def get_user(self, iserver, username=None, password=None, certificate=None):
        if username == "lector" and password == CLAVE:
            return User(role=UserRole.User, name="lector")
        if username == "operador" and password == CLAVE:
            return User(role=UserRole.Admin, name="operador")
        return None

async def main():
    host = socket.gethostname()
    await setup_self_signed_certificate(CERTS / "servidor_key.pem", CERTS / "servidor_cert.der",
        "urn:spike:aquality:scada-prueba", host, [ExtendedKeyUsageOID.SERVER_AUTH],
        {"countryName": "CO", "organizationName": "Spike ING", "commonName": "scada-prueba"})
    srv = Server(user_manager=Usuarios())
    await srv.init()
    srv.set_endpoint(f"opc.tcp://127.0.0.1:{PUERTO}/scada/")
    srv.set_server_name("SCADA de prueba (spike)")
    await srv.set_application_uri("urn:spike:aquality:scada-prueba")
    await srv.load_certificate(str(CERTS / "servidor_cert.der"))
    await srv.load_private_key(str(CERTS / "servidor_key.pem"))
    srv.set_security_policy([ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt],
                            permission_ruleset=ReglasSoloLectura())
    srv.set_identity_tokens([ua.UserNameIdentityToken])
    idx = await srv.register_namespace("urn:spike:aquality:red101")
    obj = await srv.nodes.objects.add_object(idx, "Red101")
    var = await obj.add_variable(ua.NodeId("Red101.N001.presion", idx), "N001_presion", 30.0)
    await var.set_writable()   # escribible a propósito: el bloqueo debe venir del rol, no del AccessLevel
    print(f"SERVIDOR_LISTO nodo={var.nodeid.to_string()}", flush=True)
    async with srv:
        t = 0
        while True:
            await asyncio.sleep(0.5)
            t += 1
            await var.write_value(round(30.0 + 5.0 * math.sin(t / 4.0), 3))

if __name__ == "__main__":
    asyncio.run(main())
