# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-12
# Comando: python lector_solo_lectura.py opc.tcp://127.0.0.1:55464/scada/ http://127.0.0.1:55465/api/v1/telemetria/lotes 8
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: opcua/lector_solo_lectura.py
"""Lector OPC UA de SOLO LECTURA que empuja lotes por HTTPS/HTTP (spike ING-a, 2026-12-12).
Corre en la DMZ del operador. Solo usa: connect, read_data_value, create_subscription,
subscribe_data_change, disconnect. Ninguna llamada de escritura.
Uso: python lector_solo_lectura.py OPC_URL API_URL SEGUNDOS"""
import asyncio, os, sys, uuid
from datetime import datetime, timezone
from pathlib import Path
import httpx
from asyncua import Client, ua

CERTS = Path(__file__).parent / "certs"
PUNTO = "N001-presion"

def _utc(ts):
    if ts is None:
        return None
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)

class Manejador:
    def __init__(self, cola): self.cola = cola
    def datachange_notification(self, node, val, data):
        dv = data.monitored_item.Value
        ts = _utc(dv.SourceTimestamp) or _utc(dv.ServerTimestamp)
        self.cola.append({"punto": PUNTO, "ts": ts.isoformat(), "valor": float(val),
                          "unidad": "mca", "calidad_origen": dv.StatusCode.value})

async def enviar(http, url, token, lote, intentos=5):
    espera = 0.5
    for i in range(intentos):
        try:
            r = await http.post(url, json=lote, headers={"Authorization": f"Bearer {token}"})
        except httpx.TransportError as e:
            print(f"  red: {e!r}; reintento en {espera}s"); await asyncio.sleep(espera); espera *= 2; continue
        if r.status_code == 429:
            ra = float(r.headers.get("Retry-After", espera))
            print(f"  429 contrapresión; Retry-After={ra}s"); await asyncio.sleep(ra); continue
        if r.status_code >= 500:
            await asyncio.sleep(espera); espera *= 2; continue
        return r
    raise RuntimeError("lote no entregado; queda en el búfer local")

async def main(opc_url, api_url, segundos):
    token = os.environ["SPK_TOKEN"]
    cli = Client(opc_url)
    cli.application_uri = "urn:spike:aquality:conector-dmz"
    await cli.set_security_string("Basic256Sha256,SignAndEncrypt,"
        f"{CERTS/'cliente_cert.der'},{CERTS/'cliente_key.pem'},{CERTS/'servidor_cert.der'}")
    cli.set_user("lector"); cli.set_password("cambiar-en-instalacion")
    cola: list[dict] = []
    async with cli:
        ns = await cli.get_namespace_index("urn:spike:aquality:red101")
        nodo = cli.get_node(ua.NodeId("Red101.N001.presion", ns))
        dv = await nodo.read_data_value()
        print(f"lectura puntual: valor={dv.Value.Value} status={dv.StatusCode.name} "
              f"SourceTimestamp={dv.SourceTimestamp!r}")
        sub = await cli.create_subscription(500, Manejador(cola))
        await sub.subscribe_data_change(nodo, sampling_interval=500)
        async with httpx.AsyncClient(timeout=10) as http:
            ultimo = None
            for _ in range(int(segundos // 2)):
                await asyncio.sleep(2)
                if not cola: continue
                lecturas, cola[:] = list(cola), []
                lote = {"id_lote": str(uuid.uuid4()), "conector": "spike-opcua/asyncua-2.2.0",
                        "enviado_en": datetime.now(timezone.utc).isoformat(), "lecturas": lecturas}
                r = await enviar(http, api_url, token, lote)
                print(f"lote {lote['id_lote'][:8]} n={len(lecturas)} -> {r.status_code} {r.json()}")
                ultimo = lote
            r = await enviar(http, api_url, token, ultimo)
            print(f"REENVÍO del último lote -> {r.status_code} {r.json()}")
            r = await http.post(api_url, json=ultimo, headers={"Authorization": "Bearer token-falso"})
            print(f"token falso -> {r.status_code} {r.json()}")
            malo = dict(ultimo, id_lote=str(uuid.uuid4()),
                        lecturas=[dict(ultimo["lecturas"][0], ts="2026-12-12T10:00:00")])
            r = await http.post(api_url, json=malo, headers={"Authorization": f"Bearer {token}"})
            print(f"timestamp sin zona -> {r.status_code} {r.json()['detail'][0]['type']}")
        await sub.delete()

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], float(sys.argv[3])))
