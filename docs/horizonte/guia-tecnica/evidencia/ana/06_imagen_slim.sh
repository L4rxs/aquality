#!/usr/bin/env bash
# Spike ANA: ¿statsforecast, mlforecast y LightGBM instalan e importan en python:3.14-slim-trixie
# (la base de la imagen `api` de Dockerfile.prod, que no instala paquetes del sistema)?
set -u
echo "fecha: 2026-12-12"; echo "comando: bash 06_imagen_slim.sh"
docker run --rm --name spk-ana-slim --memory 2g --network host -v /root/.ccr/ca-bundle.crt:/ca.crt:ro -e PIP_CERT=/ca.crt -e https_proxy=http://127.0.0.1:37865 -e http_proxy=http://127.0.0.1:37865 python:3.14-slim-trixie bash -c '
python -V
pip install --quiet --no-cache-dir --root-user-action=ignore "statsforecast==2.1.1" "mlforecast==1.1.0" "utilsforecast==0.2.17" "lightgbm==4.7.0" "pandas==2.3.3" "numpy==2.5.5" "scipy==1.18.1" 2>&1 | tail -3
echo "--- sin libgomp1:"
python -c "import statsforecast; print(\"import statsforecast OK\", statsforecast.__version__)" 2>&1 | tail -1
python -c "import mlforecast; print(\"import mlforecast OK\")" 2>&1 | tail -1
python -c "import lightgbm; print(\"lightgbm\", lightgbm.__version__)" 2>&1 | tail -2
ls /usr/lib/x86_64-linux-gnu/ | grep -i gomp || echo "(libgomp no está en la imagen)"
echo "--- con apt-get install libgomp1:"
sed -i "s|http://deb.debian.org|https://deb.debian.org|g" /etc/apt/sources.list.d/debian.sources; echo "Acquire::https::CaInfo \"/ca.crt\";" > /etc/apt/apt.conf.d/99ca; (apt-get update -qq 2>&1 | tail -3) && apt-get install -y -qq --no-install-recommends libgomp1 2>&1 | tail -2 && echo "fin apt"
python -c "import lightgbm, mlforecast; print(\"tras apt: lightgbm\", lightgbm.__version__, \"mlforecast OK\")" 2>&1 | tail -1
du -sh /usr/local/lib/python3.14/site-packages 2>/dev/null
'
