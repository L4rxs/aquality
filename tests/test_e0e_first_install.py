# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""
E0e — First installation, as someone who does not know the project would do it.

- `scripts/generate_env.sh` leaves a .env with its own keys, readable only by its user;
- the platform does not start with the example keys of `.env.example`, which are public;
- the networks that come with the program are marked as demonstration.
"""

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "GENERAR_CON_OPENSSL_RAND_HEX_32"


def _values(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line[:1].isalpha() and "=" in line)


class TestGenerateEnv:
    @pytest.fixture
    def folder(self, tmp_path):
        (tmp_path / "scripts").mkdir()
        shutil.copy(ROOT / "scripts" / "generate_env.sh", tmp_path / "scripts")
        shutil.copy(ROOT / ".env.example", tmp_path)
        return tmp_path

    @staticmethod
    def _run(folder, *arguments):
        return subprocess.run(
            ["bash", str(folder / "scripts" / "generate_env.sh"), *arguments],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_every_key_is_its_own_and_only_its_user_reads_it(self, folder):
        r = self._run(folder, "aquality.internal")
        assert r.returncode == 0, r.stderr
        example, env = _values(folder / ".env.example"), _values(folder / ".env")
        keys = [k for k, v in example.items() if v.startswith("GENERAR_")]
        assert len(keys) >= 9
        assert len({env[k] for k in keys}) == len(keys) and all(len(env[k]) == 64 for k in keys)
        assert env["DOMAIN"] == "aquality.internal" and env["PUBLIC_URL"] == "https://aquality.internal"
        changed = {k for k in example if env[k] != example[k]}
        assert changed == {*keys, "DOMAIN", "PUBLIC_URL"}  # the rest is the example
        assert stat.S_IMODE((folder / ".env").stat().st_mode) == 0o600
        assert not any(env[k] in r.stdout + r.stderr for k in keys)

    def test_an_existing_env_is_not_touched(self, folder):
        (folder / ".env").write_text("SECRET_KEY=en-uso\n")
        r = self._run(folder, "aquality.internal")
        assert r.returncode == 1 and "ya existe" in r.stderr
        assert (folder / ".env").read_text() == "SECRET_KEY=en-uso\n"

    @pytest.mark.parametrize("domain", ["", "https://aquality.internal", "con espacio", "Mayus.internal"])
    def test_a_wrong_domain_writes_nothing(self, folder, domain):
        assert self._run(folder, domain).returncode == 1
        assert not (folder / ".env").exists()


class TestExampleKeys:
    @pytest.mark.parametrize(
        ("service", "variable", "folder", "data_file", "program"),
        [
            ("postgres", "POSTGRES_PASSWORD", "PGDATA", "PG_VERSION", "docker-entrypoint.sh"),
            ("grafana", "GF_SECURITY_ADMIN_PASSWORD", "GF_PATHS_DATA", "grafana.db", "run.sh"),
        ],
    )
    @pytest.mark.parametrize(("password", "has_data", "starts"), [(EXAMPLE, 0, 0), (EXAMPLE, 1, 1), ("f" * 64, 0, 1)])
    def test_a_service_does_not_create_its_data_with_them(
        self, tmp_path, service, variable, folder, data_file, program, password, has_data, starts
    ):
        """They keep the first password. With data already there it starts: rotate-secrets.sh changes the key."""
        compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        shell, flags, script = compose["services"][service]["entrypoint"]
        fake = tmp_path / "bin" / program
        fake.parent.mkdir()
        fake.write_text('#!/bin/sh\necho "arranca"\n')
        fake.chmod(0o755)
        if has_data:
            (tmp_path / data_file).write_text("datos\n")
        r = subprocess.run(
            [shell, flags, script.replace("$$", "$").replace(f"/{program}", str(fake))],
            env={"PATH": f"{fake.parent}:{os.environ['PATH']}", variable: password, folder: str(tmp_path)},
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert (r.returncode, r.stdout) == ((0, "arranca\n") if starts else (1, "")), r.stderr

    @pytest.mark.parametrize("name", ["SECRET_KEY", "ALMACEN_S3_ACCESS_KEY", "ALMACEN_S3_SECRET_KEY"])
    def test_the_init_refuses_them_only_in_production(self, monkeypatch, name):
        from scripts.initialize_platform import SECRETS, refuse_example_secrets

        for secret in SECRETS:
            monkeypatch.setenv(secret, "f" * 64)
        monkeypatch.setenv("APP_ENV", "production")
        refuse_example_secrets()
        monkeypatch.setenv(name, EXAMPLE)
        with pytest.raises(SystemExit, match=name):
            refuse_example_secrets()
        monkeypatch.setenv("APP_ENV", "test")
        refuse_example_secrets()

    def test_the_first_administrator_is_not_created_with_a_public_password(self, monkeypatch):
        from api.core.database import engine
        from scripts.initialize_platform import create_initial_admin

        monkeypatch.setenv("ADMIN_INICIAL_USUARIO", "admin_e0e")
        monkeypatch.setenv("ADMIN_INICIAL_PASSWORD", _values(ROOT / ".env.example")["ADMIN_INICIAL_PASSWORD"])
        with pytest.raises(SystemExit, match="ADMIN_INICIAL_PASSWORD"):
            create_initial_admin()
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM users WHERE username = 'admin_e0e'")).scalar() == 0

    def test_a_password_that_the_database_rejects_does_not_wait_a_minute(self):
        """The volume keeps the first password: retrying does not fix it, and the message says what to do."""
        from sqlalchemy.engine import make_url

        from api.core.connection import build_engine
        from scripts.initialize_platform import _wait
        from tests.owner_db import engine as owner_engine

        wrong = make_url(owner_engine.url).set(password="otra-clave-cualquiera")
        engine = build_engine(wrong.render_as_string(hide_password=False))
        with pytest.raises(RuntimeError, match="GUIA_INSTALACION"):
            _wait(engine, 30, 60)
        engine.dispose()


def test_only_the_shipped_networks_are_marked_as_demonstration(monkeypatch, tmp_path):
    from api.core.database import engine
    from epanet import importer
    from scripts import initialize_platform as init

    assert {p.parent.name for p in (ROOT / "epanet" / "modelos").glob("*/red_activa.inp")} >= set(init.SHIPPED_NETWORKS)
    model = tmp_path / "red_activa.inp"
    model.write_text("[TITLE]\nprueba\n")
    monkeypatch.setattr(importer, "get_default_inp_path", lambda code: model)
    monkeypatch.setattr(importer, "import_network", lambda path, code: None)
    monkeypatch.setattr(init, "SHIPPED_NETWORKS", ("e0e_incluida",))
    codes = {"codes": ["e0e_incluida", "e0e_ajena"]}
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO networks (code, name) SELECT c, c FROM unnest(CAST(:codes AS text[])) c"), codes)
    try:
        assert set(codes["codes"]) <= set(init.seed_networks(simulate=False))
        with engine.connect() as conn:
            marks = conn.execute(text("SELECT code, is_demo FROM networks WHERE code = ANY(:codes)"), codes).all()
        assert {code: mark for code, mark in marks} == {"e0e_incluida": True, "e0e_ajena": False}
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM networks WHERE code = ANY(:codes)"), codes)
