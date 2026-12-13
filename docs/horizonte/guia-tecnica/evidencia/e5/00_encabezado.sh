#!/usr/bin/env bash
# encabezado.sh "<comando>" : imprime el encabezado de evidencia y ejecuta el comando
PY=/home/claude/spikes/e5/.venv/bin/python
echo "Fecha: $(date -u +%Y-%m-%dT%H:%M:%SZ) (UTC)"
echo "Comando: $1"
echo "Python: $($PY -c 'import sys;print(sys.version.split()[0])') (uv, /home/claude/spikes/e5/.venv; requirements-api.lock con --require-hashes)"
echo "Paquetes: $($PY -c 'import importlib.metadata as m;print(", ".join(f"{p}=={m.version(p)}" for p in ["alembic","SQLAlchemy","psycopg","pydantic","fastapi","celery","pytest"]))' 2>/dev/null)"
echo "PostgreSQL: $(docker exec spk-e5-pg psql -U aquality -d postgres -Atc 'select version()' | cut -d, -f1); PostGIS: $(docker exec spk-e5-pg psql -U aquality -d aquality -Atc 'select postgis_lib_version()' 2>/dev/null) (imagen postgis/postgis:18-3.6, contenedor spk-e5-pg, --memory 1g)"
echo "Base del repo: copia por git archive de /home/claude/aquality (HEAD 32967c4 = f9e802d + roadmap) en /home/claude/spikes/e5/repo, más las migraciones E0 0021..0025 de guia/evidencia/e0/migraciones"
echo "----------------------------------------------------------------------"
bash -c "$1" 2>&1 | grep -v "RuntimeWarning: Unexpected value in sys" 
