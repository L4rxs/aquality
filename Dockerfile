# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
# Imagen de DESARROLLO (docker-compose.yml): todo lo de requirements-dev.lock,
# incluidas IA y herramientas de prueba. Producción usa Dockerfile.prod.
# F26: Python 3.14 sobre Debian 13 (trixie); versiones exactas con huellas.

# ── Builder ──
FROM python:3.14-slim-trixie AS builder
WORKDIR /build

# gcc/g++: WNTR 1.5.0 no publica ruedas para Python 3.14 y se compila aquí.
# Las demás dependencias traen sus librerías nativas en la rueda.
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-dev.lock .
RUN pip install --no-cache-dir --prefix=/install --require-hashes --no-deps \
    -r requirements-dev.lock \
    --extra-index-url https://download.pytorch.org/whl/cpu

# ── Runtime ──
FROM python:3.14-slim-trixie AS runtime
WORKDIR /app

# libgomp1: OpenMP de PyTorch y scikit-learn
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app

COPY --from=builder /install /usr/local

COPY src/ ./src/
COPY epanet/ ./epanet/
COPY sql/ ./sql/
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY .env.example ./

RUN mkdir -p /app/ia/datasets /app/ia/modelos && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8000
ENV PYTHONPATH=/app/src
ENV TORCH_CUDA=0
# F24c (D-M2-2): caché de fuentes de Matplotlib en la imagen, no en cada contenedor
ENV MPLCONFIGDIR=/app/.config/matplotlib
RUN mkdir -p "$MPLCONFIGDIR" && python -c "import matplotlib.font_manager"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "75"]
