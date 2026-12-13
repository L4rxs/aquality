# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python lector_a_aquality.py opc.tcp://127.0.0.1:55464/scada/ http://127.0.0.1:55469/api/v1/telemetria/ingesta 8
# Versiones: Python 3.14.6; asyncua 2.2.0, fastapi 0.165.1, httpx 0.29.0, cryptography 51.0.1
# Origen en el spike: e2e/lector_a_aquality.py
"""Lector OPC UA de SOLO LECTURA (asyncua) que empuja lotes al endpoint EXISTENTE de Aquality
POST /api/v1/telemetria/ingesta (copia repo_e4 con la extensión E4) con una cuenta de servicio aqs_.
Solo usa: connect, read_data_value, create_subscription, subscribe_data_change, disconnect.
Uso: python lector_a_aquality.py OPC_URL API_URL SEGUNDOS   (token en SPK_TOKEN)"""
import asyncio, os, sys, uuid
from datetime import timezone
from pathlib import Path
import httpx
from asyncua import Client, ua

CERTS = Path(__file__).resolve().parent.parent / "opcua" / "certs"
# Mapa del punto OPC UA al punto de Aquality (en producción: archivo de configuración del conector,
# coherente con puntos_telemetria de {{MIG:E4:1}}).
MAPA = {"Red101.N001.presion": {"red_id": 1, "nodo_id": "BQ_BELLA_VISTA", "tipo_sensor": "presion"}}


def calidad(status: int) -> str:
    severidad = status >> 30          # 0 Good, 1 Uncertain, 2/3 Bad (OPC UA Part 4, StatusCode)
    return "valido" if severidad == 0 else ("dudoso_origen" if severidad == 1 else "malo_origen")


class Manejador:
    def __init__(self, cola, punto): self.cola, self.punto = cola, punto
    def datachange_notification(self, node, val, data):
        dv = data.monitored_item.Value
        ts = dv.SourceTimestamp or dv.ServerTimestamp
        ts = ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)
        self.cola.append({**MAPA[self.punto], "timestamp": ts.isoformat(), "valor": float(val),
                          "calidad_dato": calidad(dv.StatusCode.value), "calidad_origen": dv.StatusCode.value})


async def enviar(http, url, token, lote, intentos=5):
    espera = 0.5
    for _ in range(intentos):
        try:
            r = await http.post(url, json=lote, headers={"Authorization": f"Bearer {token}"})
        except httpx.TransportError:
            await asyncio.sleep(espera); espera *= 2; continue
        if r.status_code == 429 or r.status_code >= 500:
            await asyncio.sleep(float(r.headers.get("Retry-After", espera))); espera *= 2; continue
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
        punto = "Red101.N001.presion"
        nodo = cli.get_node(ua.NodeId(punto, ns))
        sub = await cli.create_subscription(500, Manejador(cola, punto))
        await sub.subscribe_data_change(nodo, sampling_interval=500)
        async with httpx.AsyncClient(timeout=10) as http:
            ultimo = None
            for _ in range(int(segundos // 2)):
                await asyncio.sleep(2)
                if not cola: continue
                lecturas, cola[:] = list(cola), []
                lote = {"id_lote": str(uuid.uuid4()), "conector": "spk-e2e/asyncua-2.2.0", "lecturas": lecturas}
                r = await enviar(http, api_url, token, lote)
                j = r.json()
                print(f"lote n={len(lecturas)} -> {r.status_code} aceptadas={j.get('aceptadas')} duplicadas={j.get('duplicadas')} "
                      f"rechazados={j.get('rechazados')} lote_repetido={j.get('lote_repetido')}")
                ultimo = lote
            r = await enviar(http, api_url, token, ultimo)
            j = r.json()
            print(f"REENVÍO del último lote -> {r.status_code} aceptadas={j['aceptadas']} duplicadas={j['duplicadas']} lote_repetido={j['lote_repetido']}")
        await sub.delete()

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], sys.argv[2], float(sys.argv[3])))
