#!/usr/bin/env bash
# Spike ANA: verificación de licencia, tamaño y descarga parcial de BattLeDIM/L-Town y LeakDB.
# No descarga datos: solo metadatos (API de Zenodo) y el código del cargador oficial de WaterFutures.
set -u
echo "fecha: 2026-12-12"; echo "comando: bash 05_datasets_referencia.sh"
for r in 4017659 4017658 13985057; do
  echo "== GET https://zenodo.org/api/records/$r"
  curl -s -o /dev/null -w "HTTP %{http_code}\n" "https://zenodo.org/api/records/$r"
done
echo "== README de KIOS-Research/BattLeDIM (raw.githubusercontent.com): líneas sobre licencia/Zenodo"
curl -s https://raw.githubusercontent.com/KIOS-Research/BattLeDIM/master/README.md | grep -inE "licen|cc by|creative|zenodo" || echo "(sin menciones de licencia ni de Zenodo)"
echo "== README de KIOS-Research/LeakDB: líneas sobre licencia/Zenodo"
curl -s https://raw.githubusercontent.com/KIOS-Research/LeakDB/master/README.md | grep -inE "licen|cc by|creative|zenodo"
echo "== water-benchmark-hub 0.5.4 (PyPI, MIT): URLs de descarga que usa su cargador"
D=$(mktemp -d)
curl -s -o "$D/w.whl" https://files.pythonhosted.org/packages/77/e8/d7652baa7e4c60a6e5d826ed5a86eb5591b192f7923482ab0b78912e44f9/water_benchmark_hub-0.5.4-py3-none-any.whl
python3 -I - "$D/w.whl" <<'PY'
import sys, zipfile, re
z = zipfile.ZipFile(sys.argv[1])
for f in ("water_benchmark_hub/battledim/battledim.py", "water_benchmark_hub/leakdb/leakdb.py"):
    for i, l in enumerate(z.read(f).decode().splitlines(), 1):
        if re.search(r"zenodo|filedn|approx\.|GB", l):
            print(f"{f}:{i}: {l.strip()[:150]}")
PY
rm -rf "$D"
