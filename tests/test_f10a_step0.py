# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F10a, step 0 — F9 check on the user's PC.

1. (MEDIUM) 502 from Caddy on the first shutdown after starting, with no record in the API: uvicorn
   keep-alive longer than Caddy's, connection retry in Caddy, Caddy waits for the healthy API; and
   in the frontend no task wait is left open-ended (error with retry; Vitest tests with 502 and
   timeout).
2. (LOW) PDF of the plan: a segment of 1-2 characters after `_` is not left alone on a line; if
   the name does not fit, the font of that cell gets smaller.
3. (LOW) Printing the PDF reuses the current link; a new one only with "Generar enlace nuevo",
   which revokes the previous one. Everything is recorded in the log.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

from api.core.database import SessionLocal
from tests.test_f12_visits import _actions, _create, _h, clean, network_id, tokens  # noqa: F401 (fixtures)

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend" / "aquality-web"


# =============================================================================
# 1. 502 on the first shutdown
# =============================================================================


class TestProxyWithoutKeepAliveRace:
    def test_uvicorn_closes_after_caddy(self):
        cmd = (ROOT / "Dockerfile.prod").read_text(encoding="utf-8")
        uvicorn = int(re.search(r'"--timeout-keep-alive", "(\d+)"', cmd).group(1))
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        caddy_keepalive = int(re.search(r"keepalive (\d+)s", caddy).group(1))
        assert uvicorn > caddy_keepalive, "Caddy debe cerrar primero las conexiones ociosas"
        assert '"--timeout-worker-healthcheck", "30"' in cmd

    def test_caddy_retries_the_connection_and_waits_for_a_healthy_api(self):
        caddy = (ROOT / "Caddyfile").read_text(encoding="utf-8")
        assert "lb_try_duration 10s" in caddy and "dial_timeout" in caddy
        compose = yaml.safe_load((ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        assert compose["services"]["caddy"]["depends_on"]["api"]["condition"] == "service_healthy"
        assert "healthcheck" in compose["services"]["api"]


class TestTaskWaitsInTheFrontend:
    WAITS = [
        "src/hooks/useShutdownAnalysis.ts",
        "src/hooks/useCalibracion.ts",
        "src/hooks/useAuditoria.ts",
        "src/hooks/useReportes.ts",
        "src/hooks/useVisitas.ts",
        # F25: the wait of a network load moved to the "Añadir red" hook
        "src/hooks/useImportacionRed.ts",
    ]

    @pytest.mark.parametrize("file", WAITS)
    def test_every_wait_uses_the_shared_policy(self, file):
        source = (FRONT / file).read_text(encoding="utf-8")
        assert "@/lib/tareas/espera" in source, file
        # Explicit deadline: no open-ended wait
        assert "PLAZOS_MS." in source, file

    def test_the_screens_offer_a_retry(self):
        for file in (
            "src/features/watermain/ShutdownResults.tsx",
            "src/features/calibracion/CalibracionPanel.tsx",
            "src/features/auditoria/AuditoriaPanel.tsx",
            "src/features/reportes/ReportesPanel.tsx",
            "src/features/visitas/VisitasPanel.tsx",
        ):
            assert "ErrorConReintento" in (FRONT / file).read_text(encoding="utf-8"), file
        assert "min-h-[44px]" in (FRONT / "src/components/ErrorConReintento.tsx").read_text(encoding="utf-8")

    def test_there_are_unit_tests_for_502_and_timeout(self):
        trial = (FRONT / "src/hooks/useShutdownAnalysis.test.tsx").read_text(encoding="utf-8")
        assert "errorHttp(502)" in trial and "errorTiempoAgotado()" in trial
        assert "no terminó en 7 min" in trial
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "npm run test" in ci


# =============================================================================
# 2. PDF: node names
# =============================================================================


class TestNodeNamesInThePdf:
    @pytest.mark.parametrize(
        "ident", ["BQ_EL_PROGRESO_1", "BQ_LA_ESPERANZA_2", "TANQUE_NORTE_12", "BQ_SANTA_TERESA_1", "N-3", "SECTOR.7"]
    )
    def test_short_segment_is_never_left_alone(self, ident):
        from api.services.visit_pdf import split_identifier

        for width in range(20, 130, 5):
            lines = split_identifier(ident, width)
            assert "".join(lines) == ident
            for ln in lines[1:]:
                assert len(ln.rstrip("_-.")) > 2, (ident, width, lines)

    def test_the_case_from_the_verification(self):
        from api.services.visit_pdf import split_identifier

        assert split_identifier("BQ_EL_PROGRESO_1", 60)[-1] == "PROGRESO_1"

    def test_if_it_does_not_fit_the_cell_font_shrinks(self):
        from reportlab.pdfbase.pdfmetrics import stringWidth

        from api.services.visit_pdf import CELL_SIZE, MIN_NODE_SIZE, fit_identifier

        lines, size = fit_identifier("BQ_SINAI", 200)
        assert (lines, size) == (["BQ_SINAI"], CELL_SIZE)
        ident = "ACUEDUCTOREGIONALPRINCIPAL_1"
        lines, size = fit_identifier(ident, 90)
        assert MIN_NODE_SIZE <= size < CELL_SIZE
        assert all(stringWidth(ln, "Helvetica", size) <= 90 for ln in lines) or size == MIN_NODE_SIZE
        assert "".join(lines) == ident


# =============================================================================
# 3. Reused PDF link
# =============================================================================


def _pdf(client, tok, plan_id, **body):
    return client.post(f"/api/v1/visitas/planes/{plan_id}/pdf", headers=_h(tok), json=body or {"dias": 3})


def _links(plan_id):
    with SessionLocal() as db:
        return (
            db.execute(
                text(
                    "SELECT id, revoked_at IS NULL AND expires_at > NOW() AS vigente, token_seed AS token_semilla, token_sha256 "
                    "FROM visit_plan_links WHERE plan_id = :p ORDER BY id"
                ),
                {"p": plan_id},
            )
            .mappings()
            .all()
        )


class TestReusedLink:
    def test_reprinting_reuses_the_current_link(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limite=2, nombre="Plan reimpresión")
        r1 = _pdf(client, tokens["ingeniero"], d["id"])
        r2 = _pdf(client, tokens["ingeniero"], d["id"])
        r3 = _pdf(client, tokens["admin"], d["id"])
        assert r1.status_code == r2.status_code == r3.status_code == 200
        assert r1.headers["x-enlace-visita-nuevo"] == "1"
        assert r2.headers["x-enlace-visita-nuevo"] == r3.headers["x-enlace-visita-nuevo"] == "0"
        assert r1.headers["x-enlace-visita"] == r2.headers["x-enlace-visita"] == r3.headers["x-enlace-visita"]
        assert len(_links(d["id"])) == 1
        token = r1.headers["x-enlace-visita"].split("#t=")[1]
        assert client.post("/api/v1/visitas/enlace", json={"token": token}).status_code == 200
        actions = _actions(d["id"])
        assert actions.count("enlace_visita_creado") == 1
        assert actions.count("enlace_visita_reimpreso") == 2

    def test_generating_a_new_link_revokes_the_previous_one(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limite=2, nombre="Plan renovación")
        old_value = _pdf(client, tokens["ingeniero"], d["id"]).headers["x-enlace-visita"].split("#t=")[1]
        r = client.post(
            f"/api/v1/visitas/planes/{d['id']}/enlaces/renovar", headers=_h(tokens["ingeniero"]), json={"dias": 5}
        )
        assert r.status_code == 201, r.text
        new_item = r.json()
        assert len(new_item["revocados"]) == 1 and new_item["token"] != old_value
        assert client.post("/api/v1/visitas/enlace", json={"token": old_value}).status_code == 404
        assert client.post("/api/v1/visitas/enlace", json={"token": new_item["token"]}).status_code == 200
        # The next print uses the new link, without creating another
        r2 = _pdf(client, tokens["ingeniero"], d["id"])
        assert r2.headers["x-enlace-visita"] == new_item["url"] and r2.headers["x-enlace-visita-nuevo"] == "0"
        assert [e["vigente"] for e in _links(d["id"])] == [False, True]
        actions = _actions(d["id"])
        assert "enlace_visita_revocado" in actions and actions.count("enlace_visita_creado") == 2
        # The operador cannot generate links
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/enlaces/renovar", headers=_h(tokens["operador"]), json={"dias": 5}
            ).status_code
            == 403
        )

    def test_previous_link_without_seed_requires_a_new_one(self, client, tokens, network_id, clean):
        d = _create(client, tokens["ingeniero"], network_id, clean, limite=2, nombre="Plan enlace antiguo")
        _pdf(client, tokens["ingeniero"], d["id"])
        with SessionLocal() as db:  # it simulates a link created before F10a
            db.execute(text("UPDATE visit_plan_links SET token_seed = NULL WHERE plan_id = :p"), {"p": d["id"]})
            db.commit()
        r = _pdf(client, tokens["ingeniero"], d["id"])
        assert r.status_code == 409 and "Generar enlace nuevo" in r.json()["detail"]
        assert len(_links(d["id"])) == 1  # it did not silently create another one

    def test_the_seed_alone_does_not_open_the_plan(self, client, tokens, network_id, clean):
        from api.services.visits import hash_token

        d = _create(client, tokens["ingeniero"], network_id, clean, limite=2, nombre="Plan semilla")
        token = _pdf(client, tokens["ingeniero"], d["id"]).headers["x-enlace-visita"].split("#t=")[1]
        (e,) = _links(d["id"])
        assert e["token_semilla"] and e["token_semilla"] != token
        assert hash_token(e["token_semilla"]) != e["token_sha256"].strip()
        assert client.post("/api/v1/visitas/enlace", json={"token": e["token_semilla"]}).status_code == 404
        assert len(token) == 43


class TestMigration:
    def test_seed_review(self):
        from scripts import migrations as mig

        # The following phases add revisions on top (F25: 0003, F26: 0004); 0002 is still in the chain
        chain = set(mig.known_revisions())
        assert "0002_enlace_visita_reimprimible" in chain and mig.revision_head() in chain
        with SessionLocal() as db:
            assert db.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'visit_plan_links' AND column_name = 'token_seed'"
                )
            ).first()

    def test_bash_and_ci_are_still_valid(self):
        r = subprocess.run(["bash", "-n", str(ROOT / "scripts/compat_nombres.sh")], capture_output=True)
        assert r.returncode == 0


class TestFirstCiFindings:
    """Milestone M1: the first GitHub CI on the phase branches found this."""

    def test_drill_authorizes_restoring_into_an_empty_project(self):
        # The protection of step 0 of F6 stops a restore into an empty project if there is another deployment; the
        # drill does it on purpose.
        script = (ROOT / "scripts/prueba_restauracion.sh").read_text(encoding="utf-8")
        line = next(ln for ln in script.splitlines() if 'scripts/restore.sh" --si' in ln)
        assert "RESTAURAR_PROYECTO_VACIO=1" in line

    def test_ci_has_node_and_the_server_postgres_client(self):
        # F26: Node 24 LTS and PostgreSQL 18 (client of the same major version as the server)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        backend = ci.split("backend-tests:")[1].split("pre-commit:")[0]
        assert "node-version: '24'" in backend and "postgresql-client-18" in backend
        assert "postgis/postgis:18-3.6" in backend

    def test_in_place_restore_clears_the_smoke_lockout(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        step = ci.split("Restauración en sitio (guía 5.1)")[1].split("- name:")[0]
        assert "aq:login:fallos:*" in step
        assert step.index("aq:login:fallos") < step.index("auth/login")
