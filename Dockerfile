FROM python:3.11-slim as builder

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gdal-bin \
    proj-bin \
    libgeos-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ============================================================
# FASE 5: PyTorch CPU ONLY (sin CUDA — servidor sin GPU)
# ============================================================
ENV TORCH_CUDA=0
RUN pip install --no-cache-dir torch==2.2.0 --index-url https://download.pytorch.org/whl/cpu

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt --extra-index-url https://download.pytorch.org/whl/cpu

# Directorios para modelos IA
RUN mkdir -p /app/ia/datasets /app/ia/modelos

# Create non-root user (optional but good practice)
# We will skip it for dev bind volume simplicity 
# unless there are permission issues, but running as root in container for now since it's dev.

COPY src/ /app/src/
COPY epanet/ /app/epanet/
COPY sql/ /app/sql/
# Ensure the .env.example exists to serve as default
COPY .env.example /app/

EXPOSE 8000
ENV PYTHONPATH=/app/src
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
