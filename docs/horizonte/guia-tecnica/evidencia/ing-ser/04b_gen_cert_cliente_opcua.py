# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python gen_cert_cliente.py
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/gen_cert_cliente.py
import asyncio, socket
from pathlib import Path
from cryptography.x509.oid import ExtendedKeyUsageOID
from asyncua.crypto.cert_gen import setup_self_signed_certificate
C = Path(__file__).parent / "certs"
asyncio.run(setup_self_signed_certificate(C/"cliente_key.pem", C/"cliente_cert.der",
    "urn:spike:aquality:conector-dmz", socket.gethostname(), [ExtendedKeyUsageOID.CLIENT_AUTH],
    {"countryName": "CO", "organizationName": "Spike ING", "commonName": "conector-dmz"}))
print("cert cliente listo")
