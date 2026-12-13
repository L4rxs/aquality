# Evidencia ING/SER (guía Aquality, spike aislado; no es código del repo)
# Fecha: 2026-12-13
# Comando: python3 -I licencias.py
# Versiones: Python 3.13.18 (sistema), solo biblioteca estándar
# Origen en el spike: licencias/licencias.py
"""Spike ING/SER (2026-12-13): cabecera de licencias en la etiqueta exacta (raw de GitHub) y metadatos de PyPI.
No guarda los textos completos: solo URL, código HTTP, SHA-256 y las primeras líneas no vacías."""
import hashlib, json, sys, urllib.request
FUENTES = [
    ("asyncua 2.2.0", "https://raw.githubusercontent.com/FreeOpcUa/opcua-asyncio/v2.2.0/COPYING", 2),
    ("mosquitto 2.0.23", "https://raw.githubusercontent.com/eclipse-mosquitto/mosquitto/v2.0.23/LICENSE.txt", 4),
    ("paho-mqtt 2.2.0", "https://raw.githubusercontent.com/eclipse-paho/paho.mqtt.python/v2.2.0/LICENSE.txt", 4),
    ("aiomqtt 2.5.1", "https://raw.githubusercontent.com/empicano/aiomqtt/v2.5.1/LICENSE", 3),
    ("telegraf 1.40.4", "https://raw.githubusercontent.com/influxdata/telegraf/v1.40.4/LICENSE", 3),
    ("pg_partman 5.5.1", "https://raw.githubusercontent.com/pgpartman/pg_partman/v5.5.1/LICENSE.txt", 3),
    ("timescaledb 2.32.3 (raíz)", "https://raw.githubusercontent.com/timescale/timescaledb/2.32.3/LICENSE", 13),
    ("timescaledb 2.32.3 (tsl/)", "https://raw.githubusercontent.com/timescale/timescaledb/2.32.3/tsl/LICENSE-TIMESCALE", 3),
    ("emqx (rama master)", "https://raw.githubusercontent.com/emqx/emqx/master/LICENSE", 3),
    ("hivemq-community-edition (rama master)", "https://raw.githubusercontent.com/hivemq/hivemq-community-edition/master/LICENSE", 3),
]
for nombre, url, n in FUENTES:
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            datos = r.read(); cod = r.status
    except Exception as e:
        print(f"## {nombre}\n{url}\nERROR {e}\n"); continue
    lineas = [l.strip() for l in datos.decode("utf-8", "replace").splitlines() if l.strip()]
    print(f"## {nombre}\n{url}\nHTTP {cod}  bytes={len(datos)}  sha256={hashlib.sha256(datos).hexdigest()[:16]}…")
    for l in lineas[:n]:
        print("   |", l[:160])
    if "tsl/" in nombre:
        i = next(k for k, l in enumerate(lineas) if l.startswith("2.2 Prohibitions"))
        for l in lineas[i:i + 9]:
            print("   > ", l[:200])
    print()
for p in ("asyncua/2.2.0", "aiomqtt/2.5.1", "paho-mqtt/2.2.0"):
    with urllib.request.urlopen(f"https://pypi.org/pypi/{p}/json", timeout=20) as r:
        i = json.load(r)["info"]
    print(f"PyPI {p}: license_expression={i.get('license_expression')!r} license={(i.get('license') or '')[:60]!r} "
          f"clasificadores={[c for c in i['classifiers'] if 'License' in c]}")
