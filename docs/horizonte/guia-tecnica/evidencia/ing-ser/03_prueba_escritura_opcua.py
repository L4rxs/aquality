# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python prueba_escritura.py opc.tcp://127.0.0.1:55464/scada/
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/prueba_escritura.py
"""Prueba negativa (spike ING-a): ¿puede escribir el usuario 'lector'? Y control: 'operador' sí."""
import asyncio, sys
from pathlib import Path
from asyncua import Client, ua
CERTS = Path(__file__).parent / "certs"

async def intentar(url, usuario, valor):
    cli = Client(url)
    cli.application_uri = "urn:spike:aquality:conector-dmz"
    await cli.set_security_string("Basic256Sha256,SignAndEncrypt,"
        f"{CERTS/'cliente_cert.der'},{CERTS/'cliente_key.pem'},{CERTS/'servidor_cert.der'}")
    cli.set_user(usuario); cli.set_password("cambiar-en-instalacion")
    async with cli:
        ns = await cli.get_namespace_index("urn:spike:aquality:red101")
        nodo = cli.get_node(ua.NodeId("Red101.N001.presion", ns))
        try:
            await nodo.write_value(ua.DataValue(ua.Variant(valor, ua.VariantType.Double)))
            print(f"{usuario}: write_value({valor}) ACEPTADO; ahora lee {await nodo.read_value()}")
        except ua.UaStatusCodeError as e:
            print(f"{usuario}: write_value({valor}) RECHAZADO -> {type(e).__name__} {e}")
        try:
            await cli.nodes.server.call_method(ua.NodeId(ua.ObjectIds.Server_GetMonitoredItems), ua.Variant(1, ua.VariantType.UInt32))
            print(f"{usuario}: Call ACEPTADO")
        except Exception as e:
            print(f"{usuario}: Call RECHAZADO/ERROR -> {type(e).__name__} {e}")

async def sin_cifrado(url):
    cli = Client(url); cli.set_user("lector"); cli.set_password("cambiar-en-instalacion")
    try:
        async with cli:
            print("sin cifrado: CONECTÓ (mal)")
    except Exception as e:
        print(f"sin cifrado: rechazado -> {type(e).__name__}")

async def main(url):
    await intentar(url, "lector", 99.9)
    await intentar(url, "operador", 77.7)
    await sin_cifrado(url)
asyncio.run(main(sys.argv[1]))
