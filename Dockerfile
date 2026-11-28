# ── Builder ──
FROM python:3.11-slim-bookworm AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gdal-bin \
    proj-bin \
    libgeos-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install \
    -r requirements.txt \
    --extra-index-url https://download.pytorch.org/whl/cpu

# ── Runtime ──
FROM python:3.11-slim-bookworm AS runtime
WORKDIR /app

# Instalar solo librerías requeridas en tiempo de ejecución
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    gdal-bin \
    proj-bin \
    libgeos-c1v5 \
    libgomp1 \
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
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "75"]
