FROM python:3.11-slim as builder

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    gdal-bin \
    proj-bin \
    libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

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
