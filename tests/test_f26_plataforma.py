# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
F26: versiones de la plataforma. Comprueba sin levantar contenedores que las
imágenes, el CI y los bloqueos de dependencias usan las versiones decididas
(ADR 0012) y que ninguna imagen queda sin fijar.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
COMPOSES = ("docker-compose.prod.yml", "docker-compose.yml")
LOCKS = ("requirements-api.lock", "requirements-worker-ml.lock", "requirements-dev.lock")


def _compose(nombre: str) -> dict:
    return yaml.safe_load((RAIZ / nombre).read_text(encoding="utf-8"))


def _imagenes(nombre: str) -> dict[str, str]:
    servicios = _compose(nombre)["services"]
    return {s: c["image"] for s, c in servicios.items() if "image" in c}


def _lock(nombre: str) -> dict[str, str]:
    """Paquete → versión exacta del archivo de bloqueo."""
    texto = (RAIZ / nombre).read_text(encoding="utf-8")
    return {m[0].lower(): m[1] for m in re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", texto, re.M)}


class TestBloqueos:
    @pytest.mark.parametrize("nombre", LOCKS)
    def test_cada_paquete_tiene_huella(self, nombre):
        texto = (RAIZ / nombre).read_text(encoding="utf-8")
        paquetes = re.split(r"^(?=[A-Za-z0-9_.\-]+==)", texto, flags=re.M)[1:]
        assert len(paquetes) > 20
        for bloque in paquetes:
            assert "--hash=sha256:" in bloque, bloque.splitlines()[0]

    def test_versiones_clave(self):
        api = _lock("requirements-api.lock")
        assert api["wntr"] == "1.5.0"
        assert api["pandas"].startswith("2.3.")
        for paquete in ("numpy", "psycopg", "pyproj", "pydantic", "sqlalchemy", "celery", "fastapi", "alembic"):
            assert paquete in api, paquete

    def test_worker_ml_comparte_versiones_con_la_api(self):
        api, ml = _lock("requirements-api.lock"), _lock("requirements-worker-ml.lock")
        distintas = {p: (v, ml[p]) for p, v in api.items() if p in ml and ml[p] != v}
        assert not distintas
        assert "torch" in ml and "torch" not in api

    def test_requirements_son_origen_y_no_exactos(self):
        # Las versiones exactas solo viven en los .lock; la única excepción es el
        # motor hidráulico (WNTR), fijado a propósito: cambiarlo exige repetir la
        # comparación de simulaciones.
        for nombre in ("requirements-core.txt", "requirements-sim.txt", "requirements-ml.txt"):
            lineas = [
                ln.split("#")[0].strip()
                for ln in (RAIZ / nombre).read_text(encoding="utf-8").splitlines()
                if ln.split("#")[0].strip() and not ln.startswith("-")
            ]
            exactas = [ln for ln in lineas if "==" in ln and not ln.startswith("wntr==")]
            assert lineas and not exactas, (nombre, exactas)


class TestImagenesPython:
    @pytest.mark.parametrize("dockerfile", ["Dockerfile", "Dockerfile.prod"])
    def test_python_314_sobre_trixie_e_instalacion_con_huellas(self, dockerfile):
        texto = (RAIZ / dockerfile).read_text(encoding="utf-8")
        argumento = re.search(r"^ARG PYTHON_IMAGE=(\S+)", texto, re.M)
        bases = [
            argumento.group(1) if b == "${PYTHON_IMAGE}" and argumento else b
            for b in re.findall(r"^FROM\s+(\S+)", texto, re.M)
        ]
        externas = [b for b in bases if ":" in b]  # las demás son etapas internas (FROM api)
        assert externas and all(b.startswith("python:3.14-slim-trixie") for b in externas), bases
        assert "--require-hashes" in texto
        assert ".lock" in texto

    def test_pyproject_apunta_a_314(self):
        texto = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
        assert 'target-version = "py314"' in texto
        assert 'python_version = "3.14"' in texto


class TestImagenesDeServicios:
    @pytest.mark.parametrize("nombre", COMPOSES)
    def test_ninguna_imagen_latest_ni_sin_etiqueta(self, nombre):
        for servicio, imagen in _imagenes(nombre).items():
            ref = imagen.split("@")[0]
            assert ":" in ref.rsplit("/", 1)[-1], f"{servicio}: {imagen}"
            assert not ref.endswith(":latest"), f"{servicio}: {imagen}"

    @pytest.mark.parametrize("nombre", COMPOSES)
    def test_postgres_18_postgis_36_con_volumen_nuevo(self, nombre):
        c = _compose(nombre)
        pg = c["services"]["postgres"]
        assert pg["image"].startswith("postgis/postgis:18-3.6@sha256:")
        # La imagen 18 exige montar /var/lib/postgresql (no .../data)
        assert "postgres18_data:/var/lib/postgresql" in pg["volumes"]
        assert "postgres18_data" in c["volumes"]
        assert "postgres_data" not in c["volumes"]

    @pytest.mark.parametrize("nombre", COMPOSES)
    def test_broker_valkey_compatible_con_redis(self, nombre):
        r = _compose(nombre)["services"]["redis"]
        assert r["image"].startswith("valkey/valkey:9.0.8-alpine@sha256:")
        # redis-cli existe en las imágenes de Valkey y de Redis
        assert r["healthcheck"]["test"] == ["CMD", "redis-cli", "ping"]

    def test_servicios_de_produccion_fijados_por_digest(self):
        imagenes = _imagenes("docker-compose.prod.yml")
        esperadas = {
            "postgres": "postgis/postgis:18-3.6@",
            "redis": "valkey/valkey:9.0.8-alpine@",
            "martin": "${MARTIN_IMAGE:-ghcr.io/maplibre/martin:1.16.1@",
            "caddy": "caddy:2.11.9-alpine@",
            "grafana": "grafana/grafana:12.4.16@",
            "uptime-kuma": "louislam/uptime-kuma:2.5.13@",
        }
        for servicio, prefijo in esperadas.items():
            assert imagenes[servicio].startswith(prefijo), (servicio, imagenes[servicio])
            assert "@sha256:" in imagenes[servicio]

    def test_desarrollo_usa_las_mismas_versiones_que_produccion(self):
        prod, dev = _imagenes("docker-compose.prod.yml"), _imagenes("docker-compose.yml")
        for servicio in ("postgres", "redis", "grafana"):
            assert dev[servicio] == prod[servicio], servicio
        assert prod["martin"] == "${MARTIN_IMAGE:-" + dev["martin"] + "}"


class TestCi:
    def test_matriz_valkey_y_redis(self):
        ci = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
        backend = ci["jobs"]["backend-tests"]
        brokers = {b["nombre"]: b["imagen"] for b in backend["strategy"]["matrix"]["broker"]}
        assert brokers["valkey"].startswith("valkey/valkey:9.0")
        assert brokers["redis"].startswith("redis:7.4")
        assert backend["services"]["postgres"]["image"].startswith("postgis/postgis:18-3.6")

    def test_python_314_y_node_24(self):
        ci = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "python-version: '3.14'" in ci and "python-version: '3.11'" not in ci
        assert "node-version: '24'" in ci and "node-version: '22'" not in ci


class TestNode:
    def test_frontend_en_node_24(self):
        web = RAIZ / "frontend/aquality-web"
        paquete = json.loads((web / "package.json").read_text(encoding="utf-8"))
        assert paquete["engines"]["node"] == ">=24 <25"
        for nombre in ("Dockerfile", "Dockerfile.dev"):
            bases = re.findall(r"^FROM\s+(\S+)", (web / nombre).read_text(encoding="utf-8"), re.M)
            assert bases and all(b.startswith("node:24") for b in bases), (nombre, bases)
