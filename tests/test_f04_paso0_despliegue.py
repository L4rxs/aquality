"""
Paso 0 de F4: correcciones de los hallazgos de F0.5 (verificación en el PC
del usuario). Comprueba la configuración sin levantar contenedores; la
restauración en sitio real corre en CI (job de producción) y se verificó a
mano con Docker (ver el registro de F4 en el plan).
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]


def _compose(nombre: str) -> dict:
    return yaml.safe_load((RAIZ / nombre).read_text(encoding="utf-8"))


def _bash(cmd: str, env: dict | None = None) -> subprocess.CompletedProcess:
    entorno = {k: v for k, v in os.environ.items() if not k.startswith(("RESPALDO_", "COMPOSE_"))}
    entorno.update(env or {})
    return subprocess.run(["bash", "-c", cmd], cwd=RAIZ, env=entorno, capture_output=True, text=True, timeout=120)


class TestArranqueDesdeCero:
    @pytest.mark.parametrize("archivo", ["docker-compose.prod.yml", "docker-compose.yml"])
    def test_healthcheck_de_postgres_por_tcp(self, archivo):
        prueba = " ".join(_compose(archivo)["services"]["postgres"]["healthcheck"]["test"])
        assert "pg_isready" in prueba and "-h 127.0.0.1" in prueba

    def test_init_reintenta_la_conexion_con_limite(self, monkeypatch):
        from scripts import initialize_platform as init

        intentos = []

        class Falla:
            def __enter__(self):
                intentos.append(1)
                raise ConnectionRefusedError("Connection refused")

            def __exit__(self, *a):
                return False

        monkeypatch.setattr(init.engine, "connect", lambda: Falla())
        monkeypatch.setattr(init.time, "sleep", lambda s: None)
        with pytest.raises(RuntimeError, match="3 intentos"):
            init.wait_for_database(attempts=3, pause_s=0)
        assert len(intentos) == 3

    def test_init_espera_la_base_antes_del_esquema(self):
        fuente = (RAIZ / "src" / "scripts" / "initialize_platform.py").read_text(encoding="utf-8")
        main = fuente[fuente.index("def main()") :]
        assert main.index("esperar_base()") < main.index("aplicar_esquema()")

    def test_init_conecta_con_la_base_real(self):
        from scripts import initialize_platform as init

        init.wait_for_database(attempts=1, pause_s=0)


class TestPuertos:
    ESPERADOS = {
        "redis": ("PUERTO_REDIS", "6379"),
        "api": ("PUERTO_API", "8000"),
        "flower": ("PUERTO_FLOWER", "5555"),
        "martin": ("PUERTO_MARTIN", "3100"),
        "frontend-hub": ("PUERTO_FRONTEND", "3002"),
        "grafana": ("PUERTO_GRAFANA", "3000"),
        "uptime-kuma": ("PUERTO_UPTIME_KUMA", "3001"),
    }

    def test_postgres_no_se_publica(self):
        assert not _compose("docker-compose.prod.yml")["services"]["postgres"].get("ports")
        extra = _compose("scripts/compose.postgres-host.yml")["services"]["postgres"]["ports"]
        assert extra == ["127.0.0.1:${PUERTO_POSTGRES:-5432}:5432"]

    def test_todo_puerto_publicado_es_configurable_y_local(self):
        servicios = _compose("docker-compose.prod.yml")["services"]
        for nombre, d in servicios.items():
            for p in d.get("ports", []):
                if nombre == "caddy":
                    assert re.fullmatch(r"\$\{CADDY_HTTPS?_PORT:-\d+\}:\d+", p), p
                    continue
                var, defecto = self.ESPERADOS[nombre]
                assert p.startswith("127.0.0.1:${" + var + ":-" + defecto + "}:"), (nombre, p)

    def test_env_example_documenta_los_puertos_sin_duplicados(self):
        texto = (RAIZ / ".env.example").read_text(encoding="utf-8")
        for var, _ in self.ESPERADOS.values():
            assert var in texto
        assert "PUERTO_POSTGRES" in texto
        claves = re.findall(r"^([A-Z_][A-Z0-9_]*)=", texto, flags=re.M)
        repetidas = {c for c in claves if claves.count(c) > 1}
        assert not repetidas, repetidas
        seccion_pg = texto[texto.index("# ── BASE DE DATOS") : texto.index("POSTGRES_PASSWORD=")]
        assert "openssl rand -hex 32" in seccion_pg
        assert "openssl rand -base64" not in seccion_pg


class TestComposeDeLosScripts:
    def test_los_scripts_no_llaman_docker_compose_directo(self):
        for nombre in ("respaldo.sh", "restore.sh", "prueba_restauracion.sh"):
            for i, linea in enumerate((RAIZ / "scripts" / nombre).read_text(encoding="utf-8").splitlines(), 1):
                codigo = linea.split("#", 1)[0]
                if "docker compose" in codigo and "info " not in codigo and "falla " not in codigo:
                    pytest.fail(f"{nombre}:{i} llama `docker compose` sin -f/-p explícitos: {linea.strip()}")

    def test_dc_usa_produccion_por_defecto_y_respeta_el_entorno(self):
        r = _bash('. scripts/lib_respaldo.sh; docker() { echo "$@"; }; dc ps')
        assert r.stdout.strip() == "compose -f docker-compose.prod.yml ps"
        r = _bash(
            '. scripts/lib_respaldo.sh; docker() { echo "$@"; }; '
            "COMPOSE_FILE=a.yml:b.yml COMPOSE_PROJECT_NAME=otro dc ps"
        )
        assert r.stdout.strip() == "compose -f a.yml -f b.yml -p otro ps"

    @pytest.mark.skipif(shutil.which("docker") is None, reason="requiere el comando docker")
    def test_rechaza_el_compose_de_desarrollo(self):
        r = _bash(". scripts/lib_respaldo.sh; validar_compose", {"COMPOSE_FILE": "docker-compose.yml"})
        assert r.returncode != 0
        assert "no tiene el servicio 'api'" in r.stderr

    def test_guia_y_cron_usan_produccion(self):
        guia = (RAIZ / "docs" / "operacion" / "GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "COMPOSE_FILE=docker-compose.prod.yml scripts/respaldo.sh" in guia
        seccion = guia[guia.index("### 5.1") : guia.index("### 5.2")]
        assert "export COMPOSE_FILE=docker-compose.prod.yml" in seccion
        assert "scripts/humo_produccion.sh" in seccion

    def test_ci_restaura_en_sitio_sin_compose_file(self):
        ci = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        paso = ci[ci.index("Restauración en sitio") : ci.index("Logs si falla")]
        assert "unset COMPOSE_FILE" in paso and "scripts/restore.sh --si" in paso
        assert "scripts/humo_produccion.sh" in paso and "401" in paso


class TestBajas:
    def test_healthcheck_de_uptime_kuma_usa_el_binario_de_la_imagen(self):
        prueba = _compose("docker-compose.prod.yml")["services"]["uptime-kuma"]["healthcheck"]["test"]
        assert prueba == ["CMD", "/app/extra/healthcheck"]

    def test_worker_ml_respeta_las_versiones_de_la_api(self):
        df = (RAIZ / "Dockerfile.prod").read_text(encoding="utf-8")
        etapa = df[df.index("FROM api AS worker-ml") : df.index("FROM api AS predeterminada")]
        # F26: el bloqueo de worker-ml se resuelve con requirements-api.lock como
        # restricción (scripts/bloquear_dependencias.sh) y se instala con huellas
        assert "--require-hashes" in etapa and "-r requirements-worker-ml.lock" in etapa
        script = (RAIZ / "scripts" / "bloquear_dependencias.sh").read_text(encoding="utf-8")
        linea_ml = script[script.index("compilar requirements-worker-ml.lock") :].split("\n\n")[0]
        assert "-c requirements-api.lock" in linea_ml
        api = _versiones(RAIZ / "requirements-api.lock")
        ml = _versiones(RAIZ / "requirements-worker-ml.lock")
        comunes = set(api) & set(ml)
        assert {"pandas", "numpy", "scipy", "sqlalchemy", "wntr"} <= comunes
        assert all(api[p] == ml[p] for p in comunes), {p: (api[p], ml[p]) for p in comunes if api[p] != ml[p]}

    def test_panel_de_confianza_solo_en_mapa(self):
        fuente = (
            RAIZ / "frontend" / "aquality-web" / "src" / "features" / "confianza" / "ConfianzaLegend.tsx"
        ).read_text(encoding="utf-8")
        assert "usePathname" in fuente and '"/mapa"' in fuente


def _versiones(lock):
    """Paquete → versión exacta de un archivo de bloqueo (F26)."""
    out = {}
    for linea in lock.read_text(encoding="utf-8").splitlines():
        if "==" in linea and not linea.startswith((" ", "#")):
            nombre, version = linea.split(" ")[0].split("==")
            out[nombre.split("[")[0].lower()] = version
    return out
