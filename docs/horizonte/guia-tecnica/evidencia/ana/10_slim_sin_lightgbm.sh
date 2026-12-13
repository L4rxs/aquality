#!/usr/bin/env bash
# Spike ANA: en python:3.14-slim-trixie (sin libgomp1), ¿mlforecast funciona con un regresor de
# scikit-learn si LightGBM NO está instalado?
set -u
echo "fecha: 2026-12-12"; echo "comando: bash 10_slim_sin_lightgbm.sh"
docker run --rm --name spk-ana-slim2 --memory 2g --network host -v /root/.ccr/ca-bundle.crt:/ca.crt:ro -e PIP_CERT=/ca.crt -e https_proxy=http://127.0.0.1:37865 python:3.14-slim-trixie bash -c '
python -V
pip install --quiet --no-cache-dir --root-user-action=ignore "statsforecast==2.1.1" "mlforecast==1.1.0" "utilsforecast==0.2.17" "scikit-learn==1.10.0" "pandas==2.3.3" "numpy==2.5.5" "scipy==1.18.1" 2>&1 | grep -v notice
ls /usr/lib/x86_64-linux-gnu/ | grep -i gomp || echo "(libgomp1 del sistema: no está)"
ls /usr/local/lib/python3.14/site-packages/scikit_learn.libs/ 2>/dev/null
python - <<PY
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from mlforecast import MLForecast
idx = pd.date_range("2026-01-05", periods=24*60, freq="h")
rng = np.random.default_rng(1)
y = 40*(1+0.35*np.sin(2*np.pi*(idx.hour-6)/24)) + rng.normal(0, 1, len(idx))
df = pd.DataFrame({"unique_id": "s", "ds": idx, "y": y})
m = MLForecast(models={"HGB": HistGradientBoostingRegressor(random_state=1)}, freq="h", lags=[24, 168], date_features=["hour", "dayofweek"])
m.fit(df)
print("mlforecast + HistGradientBoostingRegressor sin LightGBM ni libgomp1 del sistema: OK", m.predict(h=24).shape)
PY
'
