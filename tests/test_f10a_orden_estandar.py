# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F10a — Orden del repositorio y estándar de código.

Comprueba la raíz ordenada, la estructura de ``src/``, la marca única Aquality
(con sus rutas de compatibilidad documentadas), la licencia propietaria y los
avisos de terceros.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

# Rutas donde los nombres anteriores (Blue360, BlueMetrics, bmuser) se permiten:
# histórico, cadena SQL congelada, el plan que documenta el renombre y las rutas
# de compatibilidad con instalaciones y navegadores anteriores a F10a.
RUTAS_COMPATIBILIDAD = (
    "docs/archive/",
    "sql/legacy/",
    "alembic/sql/0001_esquema_base.sql",
    "docs/proximos-pasos/PLAN_MAESTRO.md",
    "docs/operacion/GUIA_BACKUP_RESTORE.md",
    "src/scripts/generate_alembic_base.py",
    "scripts/compat_nombres.sh",
    "frontend/aquality-web/src/lib/clavesAntiguas.ts",
    "tests/test_f10a_orden_estandar.py",
    "tests/test_f07_respaldos.py",
    "tests/test_f09_alembic.py",
    # F27: Grafana borra por nombre las fuentes que dejó una instalación anterior
    "grafana/provisioning/datasources/datasources.yaml",
    "tests/test_f27_paso0.py",
)
MARCA_ANTIGUA = re.compile(r"blue\s?360|blue\s?metrics|bmuser", re.IGNORECASE)


def _archivos_versionados() -> list[str]:
    salida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return [a for a in salida.splitlines() if a and (RAIZ / a).is_file()]


class TestRaizOrdenada:
    def test_sin_historico_ni_artefactos_ni_configs_ajenas(self) -> None:
        for nombre in (
            "archive",
            "lightning_logs",
            "output",
            "celery",
            "ia",
            ".codex",
            ".cursor",
            ".cursorrules",
            ".superpowers",
            "opencode.json",
            "skills-lock.json",
            "install.ps1",
            ".github/skills",
            ".github/hooks",
            "frontend/aquality-web/playwright-report",
            "frontend/aquality-web/test-results",
            "frontend/aquality-web/videos",
            "frontend/blue360platform",
            "frontend/bluemetrics-landing",
        ):
            assert not (RAIZ / nombre).exists() or not any(a.startswith(nombre) for a in _archivos_versionados()), (
                nombre
            )

    def test_gitignore_impide_que_vuelvan(self) -> None:
        gi = (RAIZ / ".gitignore").read_text(encoding="utf-8")
        for patron in (
            "lightning_logs/",
            "playwright-report/",
            "test-results/",
            "dump.rdb",
            "*.dump",
            ".cursor/",
            "opencode.json",
        ):
            assert patron in gi, patron

    def test_agents_solo_skills_y_reglas_vigentes(self) -> None:
        versionados = [a for a in _archivos_versionados() if a.startswith(".agents/")]
        assert {a.split("/")[1] for a in versionados} == {"skills", "rules"}
        assert [a for a in versionados if a.startswith(".agents/rules/")] == [".agents/rules/aquality.md"]
        assert (RAIZ / "docs/archive/agents/personas").is_dir()

    def test_docs_por_tema(self) -> None:
        sueltos = [p.name for p in (RAIZ / "docs").iterdir() if p.is_file() and p.name != "README.md"]
        assert sueltos == [], sueltos
        for carpeta in ("arquitectura", "adr", "operacion", "piloto", "proximos-pasos", "archive"):
            assert (RAIZ / "docs" / carpeta).is_dir(), carpeta


class TestEstructuraSrc:
    def test_una_carpeta_de_tareas_y_sin_codigo_muerto(self) -> None:
        for ruta in (
            "src/tasks",
            "src/db_helpers",
            "src/schemas",
            "src/orchestrator",
            "src/cli.py",
            "src/core/database.py",
        ):
            assert not (RAIZ / ruta).exists(), ruta
        assert (RAIZ / "src/api/tasks/simulation_tasks.py").exists()

    def test_nombres_de_tareas_de_simulacion_conservados(self) -> None:
        from core.celery_app import celery_app

        celery_app.loader.import_default_modules()
        for nombre in (
            "tasks.simulation_tasks.simulate_network_task",
            "tasks.simulation_tasks.simulate_network_interactive",
            "tasks.simulation_tasks.simulate_all_networks_task",
        ):
            assert nombre in celery_app.tasks, nombre
        assert celery_app.main == "aquality"


class TestMarcaUnica:
    def test_sin_nombres_antiguos_fuera_de_compatibilidad(self) -> None:
        hallazgos = []
        for a in _archivos_versionados():
            if a.startswith(RUTAS_COMPATIBILIDAD):
                continue
            try:
                texto = (RAIZ / a).read_text(encoding="utf-8")
            except UnicodeDecodeError, OSError:
                continue
            for n, linea in enumerate(texto.splitlines(), 1):
                if MARCA_ANTIGUA.search(linea):
                    hallazgos.append(f"{a}:{n}: {linea.strip()[:100]}")
        assert hallazgos == [], "\n".join(hallazgos[:30])

    def test_carpetas_y_paquetes_del_frontend(self) -> None:
        import json

        for carpeta in ("aquality-web", "aquality-landing"):
            paquete = json.loads((RAIZ / "frontend" / carpeta / "package.json").read_text())
            assert paquete["name"] == carpeta
            assert paquete["private"] is True

    def test_valores_por_defecto_nuevos_y_antiguos_por_variable(self) -> None:
        prod = (RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8")
        assert "${POSTGRES_DB:-aquality}" in prod
        assert "${POSTGRES_USER:-aquality_app}" in prod
        assert "\nname: aquality\n" in prod  # volúmenes aquality_* sin cambios
        dev = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
        assert "container_name: bm" not in dev
        ejemplo = (RAIZ / ".env.example").read_text(encoding="utf-8")
        assert "POSTGRES_DB=aquality" in ejemplo and "POSTGRES_USER=aquality_app" in ejemplo

    def test_grafana_lee_credenciales_del_entorno(self) -> None:
        for nombre in ("datasources.yaml", "postgres.yml"):
            ds = (RAIZ / "grafana/provisioning/datasources" / nombre).read_text(encoding="utf-8")
            assert "${POSTGRES_USER}" in ds and "${POSTGRES_DB}" in ds, nombre
            assert "password: ${POSTGRES_PASSWORD}" in ds, nombre

    def test_script_de_compatibilidad(self) -> None:
        script = RAIZ / "scripts/compat_nombres.sh"
        assert os.access(script, os.X_OK)
        r = subprocess.run(["bash", "-n", str(script)], capture_output=True)
        assert r.returncode == 0, r.stderr
        guia = (RAIZ / "docs/operacion/GUIA_BACKUP_RESTORE.md").read_text(encoding="utf-8")
        assert "5.5 Instalaciones y respaldos con los nombres antiguos" in guia

    def test_claves_antiguas_del_navegador_se_migran(self) -> None:
        compat = (RAIZ / "frontend/aquality-web/src/lib/clavesAntiguas.ts").read_text(encoding="utf-8")
        for clave in ("theme", "alarm-acks", "map-store", "scenario-store"):
            assert f'"aq-{clave}": "blue360-{clave}"' in compat, clave


class TestLicencia:
    def test_licencia_propietaria_en_espanol(self) -> None:
        # Los campos van alineados en columnas: se comparan sin contar los espacios
        lic = re.sub(r"\s+", " ", (RAIZ / "LICENSE").read_text(encoding="utf-8"))
        for texto in (
            "Aquality S.A.S. (en constitución)",
            "NIT: [COMPLETAR AL CONSTITUIR]",
            "Razón social definitiva: [COMPLETAR AL CONSTITUIR]",
            "Todos los derechos reservados",
            "Ley 23 de 1982",
            "Decisión Andina 351 de 1993",
            "ingeniería inversa",
            "CONFIDENCIALIDAD",
            "ceder",
            "República de Colombia",
        ):
            assert texto in lic, texto
        # Nunca se inventa un NIT ni se publica contacto
        assert not re.search(r"\b\d{3}\.?\d{3}\.?\d{3}-\d\b", lic)
        assert "@" not in lic

    def test_avisos_de_terceros_sin_copyleft_fuerte_enlazado(self) -> None:
        avisos = (RAIZ / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        assert "Ninguna dependencia obliga a abrir el código" in avisos
        for paquete in ("wntr", "reportlab", "maplibre-gl", "next", "echarts"):
            assert f"| {paquete} |" in avisos, paquete
        assert (RAIZ / "scripts/generate_third_party_notices.py").exists()

    @pytest.mark.parametrize(
        "archivo", ["src/api/main.py", "src/core/celery_app.py", "frontend/aquality-web/src/lib/api/client.ts"]
    )
    def test_encabezado_de_propiedad(self, archivo: str) -> None:
        cabeza = (RAIZ / archivo).read_text(encoding="utf-8")[:300]
        assert "Aquality S.A.S. (en constitución). Todos los derechos reservados." in cabeza


class TestHerramientasDeCalidad:
    def test_pyproject_configura_ruff_y_mypy(self) -> None:
        import tomllib

        conf = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))
        reglas = set(conf["tool"]["ruff"]["lint"]["select"])
        assert {"E", "F", "I", "B", "UP", "T20", "BLE", "S110", "E722"} <= reglas
        assert conf["tool"]["mypy"]["files"] == ["src", "alembic"]
        estrictos = [o for o in conf["tool"]["mypy"]["overrides"] if o.get("disallow_untyped_defs")]
        assert estrictos and "api.services.visit_pdf" in estrictos[0]["module"]

    def test_pre_commit_con_ruff_mypy_gitleaks_y_fin_de_linea(self) -> None:
        import yaml

        conf = yaml.safe_load((RAIZ / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
        ganchos = {h["id"] for r in conf["repos"] for h in r["hooks"]}
        assert {"ruff-check", "ruff-format", "mypy", "gitleaks", "end-of-file-fixer", "mixed-line-ending"} <= ganchos
        assert "epanet/" in conf["exclude"]  # red_activa.inp nunca lo toca un gancho

    def test_ci_exige_ruff_mypy_y_pre_commit(self) -> None:
        ci = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        for paso in ("ruff check .", "ruff format --check .", "run: mypy", "pre-commit run --all-files"):
            assert paso in ci, paso
        assert "flake8" not in ci
        bloque = ci.split("ruff (lint y formato)")[1].split("- name: Run pytest")[0]
        assert "continue-on-error" not in bloque

    def test_ruff_en_verde(self) -> None:
        import shutil

        ruff = shutil.which("ruff")
        if not ruff:
            pytest.skip("ruff no está instalado en este entorno (CI lo corre)")
        r = subprocess.run([ruff, "check", "."], cwd=RAIZ, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-2000:]


class TestErroresRfc9457:
    """Un solo formato de error (RFC 9457) con mensajes en español y los mismos códigos."""

    def _es_problema(self, r, status: int) -> dict:
        assert r.status_code == status
        assert r.headers["content-type"].startswith("application/problem+json")
        cuerpo = r.json()
        assert cuerpo["type"] == "about:blank" and cuerpo["status"] == status
        assert isinstance(cuerpo["title"], str) and isinstance(cuerpo["detail"], str) and cuerpo["detail"]
        return cuerpo

    def test_401_sin_sesion(self, client) -> None:
        c = self._es_problema(client.get("/api/v1/auth/me"), 401)
        assert c["title"] == "No autenticado" and c["instance"] == "/api/v1/auth/me"

    def test_404_de_ruta_inexistente(self, client) -> None:
        c = self._es_problema(client.get("/api/v1/no-existe"), 404)
        assert c["title"] == "No encontrado"

    def test_422_con_campos_en_espanol(self, client, admin_token) -> None:
        r = client.post("/api/v1/escenarios/", headers={"Authorization": f"Bearer {admin_token}"}, json={})
        c = self._es_problema(r, 422)
        assert c["detail"].startswith("La solicitud tiene datos no válidos")
        assert any(e["mensaje"] == "Campo obligatorio" for e in c["errores"])

    def test_detalle_diccionario_pasa_a_extensiones(self, client, admin_token) -> None:
        r = client.get("/api/v1/escenarios/999999999", headers={"Authorization": f"Bearer {admin_token}"})
        c = self._es_problema(r, 404)
        assert c["error_code"] == "SCENARIO_NOT_FOUND"

    def test_conserva_cabeceras(self) -> None:
        import asyncio

        from fastapi import HTTPException
        from starlette.requests import Request

        from api.core.problems import handle_http

        req = Request({"type": "http", "method": "POST", "path": "/api/v1/auth/login", "headers": []})
        r = asyncio.run(handle_http(req, HTTPException(429, "Demasiados intentos", headers={"Retry-After": "900"})))
        assert r.status_code == 429 and r.headers["retry-after"] == "900"

    def test_error_no_controlado_sin_traza(self) -> None:
        import asyncio
        import json

        from starlette.requests import Request

        from api.core.problems import handle_unhandled

        req = Request({"type": "http", "method": "GET", "path": "/x", "headers": []})
        r = asyncio.run(handle_unhandled(req, RuntimeError("secreto interno")))
        cuerpo = json.loads(r.body)
        assert r.status_code == 500 and "secreto" not in cuerpo["detail"]


class TestInitConNombresAntiguos:
    def test_base_inexistente_explica_como_migrar(self, monkeypatch) -> None:
        from sqlalchemy.exc import OperationalError

        from scripts import initialize_platform as init

        class Falla:
            def __enter__(self):
                raise OperationalError("SELECT 1", {}, Exception('FATAL:  database "aquality" does not exist'))

            def __exit__(self, *a):
                return False

        monkeypatch.setattr(init.engine, "connect", lambda: Falla())
        monkeypatch.setattr(init.time, "sleep", lambda s: None)
        with pytest.raises(RuntimeError, match="compat_nombres.sh --aplicar"):
            init.wait_for_database(attempts=5, pause_s=0)


class TestDocumentacion:
    def test_c4_adr_producto_y_readme(self) -> None:
        c4 = (RAIZ / "docs/arquitectura/README.md").read_text(encoding="utf-8")
        for nivel in ("## 1. Contexto", "## 2. Contenedores", "## 3. Componentes"):
            assert nivel in c4
        adrs = sorted(p.name for p in (RAIZ / "docs/adr").glob("0*.md"))
        assert len(adrs) >= 6
        for tema in ("celery", "alembic", "wasm", "martin", "red", "despliegue"):
            assert any(tema in a for a in adrs), tema
        producto = (RAIZ / "PRODUCT.md").read_text(encoding="utf-8")
        assert "WASM" not in producto.replace("motor WASM en el navegador", "")
        assert "latencia cero" not in producto.replace('"latencia cero"', "")
        readme = (RAIZ / "README.md").read_text(encoding="utf-8")
        for seccion in (
            "módulos",
            "Arquitectura",
            "Requisitos",
            "Instalación",
            "Seguridad",
            "Respaldos",
            "Normativa colombiana",
            "Estructura del repositorio",
            "contribuir",
            "Licencia",
        ):
            assert seccion in readme, seccion
        assert "docs/assets/aquality-logo.svg" in readme and (RAIZ / "docs/assets/aquality-logo.svg").exists()
