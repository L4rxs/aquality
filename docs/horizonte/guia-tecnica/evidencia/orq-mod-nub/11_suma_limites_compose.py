"""Suma de los límites de memoria (deploy.resources.limits.memory) de docker-compose.prod.yml en f9e802d.
Lee el archivo del repositorio en modo solo lectura. Uso: python 11_suma_limites_compose.py <ruta_compose>"""
import re, sys
txt = open(sys.argv[1], encoding="utf-8").read()
svc = None; res = {}
for line in txt.splitlines():
    m = re.match(r"^  ([a-z0-9_-]+):\s*$", line)
    if m:
        svc = m.group(1); res[svc] = {"perfil": None, "memoria": None}; continue
    if svc and re.match(r"^    profiles:", line):
        res[svc]["perfil"] = line.split(":", 1)[1].strip()
    m = re.search(r"limits: \{ memory: (\w+)", line)
    if svc and m:
        res[svc]["memoria"] = m.group(1)
total = 0.0
for k, v in res.items():
    if v["memoria"]:
        print(k, v)
        n = float(v["memoria"][:-1]); n = n if v["memoria"].endswith("G") else n / 1024
        if not v["perfil"]:
            total += n
print("servicios sin límite de memoria:", sorted(k for k, v in res.items() if not v["memoria"]))
print("suma de límites de servicios sin perfil (GiB):", total)
