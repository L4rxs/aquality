"""
F1 — Producción desplegable.

Vigila lo que no se puede romper sin que el despliegue deje de funcionar:
- el beat solo programa tareas de la cola `ml` si hay worker ML;
- la imagen de la API no arrastra PyTorch ni librerías de IA;
- el compose de producción usa versiones fijas, registro configurable y
  puertos internos solo en 127.0.0.1;
- el paso de arranque (init) es idempotente y conoce todos sus SQL.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]


def _beat_schedule(ml: str) -> set[str]:
    env = {**os.environ, "ML_HABILITADO": ml, "PYTHONPATH": str(RAIZ / "src")}
    salida = subprocess.run(
        [sys.executable, "-c", "from core.celery_app import celery_app as c; print(' '.join(c.conf.beat_schedule))"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
        cwd=RAIZ,
    ).stdout
    return set(salida.split())


class TestBeatSinWorkerML:
    def test_sin_perfil_ml_no_programa_tareas_de_ia(self):
        tareas = _beat_schedule("false")
        assert "simulate-every-hour" in tareas
        assert not {"entrenar-nhits", "detectar-anomalias-stumpy"} & tareas

    def test_con_perfil_ml_programa_tareas_de_ia(self):
        tareas = _beat_schedule("true")
        assert {"entrenar-nhits", "detectar-anomalias-stumpy"} <= tareas


def _paquetes(archivo: str) -> set[str]:
    nombres = set()
    for linea in (RAIZ / archivo).read_text(encoding="utf-8").splitlines():
        linea = linea.split("#")[0].strip()
        if linea and not linea.startswith("-"):
            nombres.add(re.split(r"[<>=\[ ]", linea)[0].lower())
    return nombres


class TestDependenciasSeparadas:
    IA = {"torch", "neuralforecast", "stumpy", "scikit-learn", "utilsforecast"}

    def test_api_sin_librerias_de_ia(self):
        assert not (_paquetes("requirements-core.txt") | _paquetes("requirements-sim.txt")) & self.IA

    def test_api_sin_herramientas_de_prueba(self):
        assert not (_paquetes("requirements-core.txt") | _paquetes("requirements-sim.txt")) & {"pytest", "httpx"}

    def test_requirements_agrega_todo(self):
        txt = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
        for f in ("core", "sim", "ml", "dev"):
            assert f"-r requirements-{f}.txt" in txt

    def test_imagen_api_no_instala_ml(self):
        dockerfile = (RAIZ / "Dockerfile.prod").read_text(encoding="utf-8")
        # Solo instrucciones (sin comentarios) antes de la etapa worker-ml
        etapa_api = dockerfile.split("AS worker-ml")[0]
        instrucciones = "\n".join(l for l in etapa_api.splitlines() if not l.lstrip().startswith("#"))
        assert "requirements-ml" not in instrucciones
        # Sin etapa de frontend: Next.js tiene su propia imagen
        assert "npm " not in dockerfile and "/frontend-build" not in dockerfile


class TestComposeProduccion:
    def _compose(self):
        return yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))

    def test_sin_latest_ni_registro_de_ejemplo(self):
        texto = (RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8")
        assert "tu-org" not in texto
        for nombre, svc in self._compose()["services"].items():
            imagen = svc.get("image", "")
            assert imagen and not imagen.endswith(":latest") and ":" in imagen, nombre

    def test_martin_fijado_y_lejos_de_uptime_kuma(self):
        svc = self._compose()["services"]
        assert "martin" in svc
        assert "@sha256:" in svc["martin"]["image"] or re.search(r":v?\d+\.\d+\.\d+", svc["martin"]["image"])
        puertos = [p.split(":")[-2] for s in svc.values() for p in s.get("ports", []) if p.count(":") == 2]
        assert len(puertos) == len(set(puertos)), "dos servicios publican el mismo puerto"

    def test_puertos_internos_solo_en_localhost(self):
        for nombre, svc in self._compose()["services"].items():
            for p in svc.get("ports", []):
                if nombre == "caddy":
                    continue
                assert str(p).startswith("127.0.0.1:"), f"{nombre} publica {p} fuera de 127.0.0.1"

    def test_worker_ml_solo_con_perfil(self):
        svc = self._compose()["services"]
        assert svc["worker-ml"]["profiles"] == ["ml"]
        assert not any("ml" in s.get("profiles", []) for n, s in svc.items() if n != "worker-ml")

    def test_frontend_sin_url_fijada_al_compilar(self):
        front = self._compose()["services"]["frontend-hub"]["environment"]
        assert not any(k.startswith("NEXT_PUBLIC_") for k in front)
        assert front["AQUALITY_MARTIN_URL"] == "/tiles"

    def test_api_y_workers_esperan_al_init(self):
        svc = self._compose()["services"]
        for nombre in ("api", "worker-general", "worker-sim", "worker-sim-interactivo", "worker-auditoria", "beat"):
            assert svc[nombre]["depends_on"]["init"]["condition"] == "service_completed_successfully", nombre


class TestCaddyMismoDominio:
    def test_rutas_api_tiles_y_frontend(self):
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        assert "/api/*" in caddy
        assert "handle_path /tiles/*" in caddy
        assert "FRONT_UPSTREAM" in caddy


class TestInitIdempotente:
    def test_todos_los_sql_legados_existen(self):
        from scripts.esquema_legado import ORDEN_SQL

        faltan = [f for f in ORDEN_SQL if not (RAIZ / "sql" / "legacy" / f).exists()]
        assert not faltan

    def test_segunda_ejecucion_no_reaplica_nada(self):
        # F9: el init migra con Alembic; la segunda vez la base ya está versionada
        from api.core.database import engine
        from scripts.inicializar_plataforma import aplicar_esquema
        from scripts.migraciones import revision_head, version_actual

        aplicar_esquema()  # la base de pruebas puede venir de antes de F9: se estampa
        assert aplicar_esquema() == "versionada"
        assert version_actual(engine) == revision_head()

    def test_admin_inicial_no_se_crea_sin_variables(self, monkeypatch):
        from scripts.inicializar_plataforma import crear_admin_inicial

        monkeypatch.delenv("ADMIN_INICIAL_USUARIO", raising=False)
        monkeypatch.delenv("ADMIN_INICIAL_PASSWORD", raising=False)
        assert crear_admin_inicial() is False
