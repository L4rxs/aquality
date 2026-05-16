# 🐳 STEP 5B — Infraestructura Docker para IA

## Objetivo
Modificar el Dockerfile y requirements.txt para soportar PyTorch CPU, NeuralForecast y STUMPY sin instalar CUDA.

## Archivos a Modificar

### 1. `requirements.txt`

**ELIMINAR estas líneas (si existen):**
```text
prophet==1.1.5
cmdstanpy
mlflow==2.8.1
```

**AGREGAR estas líneas al final:**
```text
# === FASE 5: IA Predictiva ===
neuralforecast>=1.6.0
stumpy>=1.12.0
utilsforecast>=0.1.0
```

**NO agregar `torch` aquí.** Va en el Dockerfile por separado.

---

### 2. `Dockerfile` (ubicado en raíz del proyecto)

**ANTES de la línea `COPY requirements.txt .`:**

```dockerfile
# ============================================================
# FASE 5: PyTorch CPU ONLY (sin CUDA — servidor sin GPU)
# ============================================================
ENV TORCH_CUDA=0
RUN pip install --no-cache-dir torch==2.2.0 --index-url https://download.pytorch.org/whl/cpu
```

**ELIMINAR esta línea (si existe):**
```dockerfile
RUN python3 -c "import cmdstanpy; cmdstanpy.install_cmdstan()"
```

**DESPUÉS de pip install requirements.txt, crear directorios IA:**
```dockerfile
RUN mkdir -p /app/ia/datasets /app/ia/modelos
```

### Dockerfile Completo de Referencia

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Paquetes de sistema para GDAL, PROJ, compilación
RUN apt-get update && apt-get install -y \
    build-essential libgomp1 \
    libgdal-dev gdal-bin \
    libproj-dev proj-data proj-bin \
    libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

# ============================================================
# FASE 5: PyTorch CPU ONLY
# ============================================================
ENV TORCH_CUDA=0
RUN pip install --no-cache-dir torch==2.2.0 --index-url https://download.pytorch.org/whl/cpu

# Dependencias Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Directorios para modelos IA
RUN mkdir -p /app/ia/datasets /app/ia/modelos

# Código de la aplicación
COPY src/ ./src/

# Comando por defecto
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

### 3. `docker-compose.yml`

**NO se requiere cambiar el servicio `api`.** Ya montará los volúmenes correctos.

**ELIMINAR el servicio `mlflow` si existe** (ya no lo necesitamos con 1 solo modelo):
```yaml
# ELIMINAR ESTE BLOQUE COMPLETO:
# mlflow:
#   build: ./mlflow
#   container_name: bm-mlflow
#   ...
```

**VERIFICAR que el volumen de la API incluye la ruta /app/ia:**
```yaml
api:
  build: .
  container_name: bm_app
  volumes:
    - ./src:/app/src
    - ./epanet:/app/epanet
    - ./ia:/app/ia          # ← ESTA LÍNEA DEBE EXISTIR
    - ./src/scripts:/app/src/scripts
```

Si la línea `./ia:/app/ia` no existe, agregarla.

---

## Ejecución

```bash
# Reconstruir la imagen (tarda ~5 min la primera vez por PyTorch)
docker compose build api --no-cache

# Levantar el servicio
docker compose up -d api

# Verificar logs
docker compose logs api --tail 50
```

## Verificación

```bash
# Test 1: PyTorch sin CUDA
docker exec bm_app python -c "
import torch
print(f'PyTorch: {torch.__version__}')
print(f'CUDA disponible: {torch.cuda.is_available()}')
assert not torch.cuda.is_available(), 'ERROR: CUDA no debe estar disponible'
print('✅ PyTorch CPU OK')
"

# Test 2: NeuralForecast
docker exec bm_app python -c "
from neuralforecast import NeuralForecast
from neuralforecast.models import NHiTS
print('✅ NeuralForecast OK')
"

# Test 3: STUMPY
docker exec bm_app python -c "
import stumpy
import numpy as np
mp = stumpy.stump(np.array([1,2,3,4,5,6,7,8,9,10]), m=3)
print(f'Matrix Profile shape: {mp.shape}')
print('✅ STUMPY OK')
"

# Test 4: Directorios
docker exec bm_app ls -la /app/ia/
# Esperado: datasets/ y modelos/
```

## ⚠️ Errores Comunes

| Error | Causa | Fix |
|-------|-------|-----|
| `torch.cuda.is_available() = True` | No se puso `ENV TORCH_CUDA=0` | Agregar la ENV antes de pip install torch |
| Imagen > 4GB | Se instaló CUDA por error | `--no-cache` + verificar index-url cpu |
| `ImportError: utilsforecast` | No está en requirements.txt | Agregar `utilsforecast>=0.1.0` |
| `/app/ia/` no existe en contenedor | Falta volumen en docker-compose | Agregar `./ia:/app/ia` |
| Build tarda > 30 min | Descargando CUDA | Verificar que usa `--index-url .../cpu` |