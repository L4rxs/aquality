# Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"""F10a, paso 0 — verificación de F9 en el PC del usuario.

1. (MEDIA) 502 de Caddy en el primer cierre tras arrancar, sin registro en la API:
   keep-alive de uvicorn mayor que el de Caddy, reintento de conexión en Caddy,
   Caddy espera a la API sana; y en el frontend ninguna espera de tarea queda
   indefinida (error con reintentar; tests de Vitest con 502 y tiempo agotado).
2. (BAJA) PDF del plan: un segmento de 1-2 caracteres tras `_` no queda solo en
   una línea; si el nombre no cabe, baja la letra de esa celda.
3. (BAJA) Imprimir el PDF reutiliza el enlace vigente; uno nuevo solo con
   "Generar enlace nuevo", que revoca el anterior. Todo en la bitácora.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
import yaml
from sqlalchemy import text

from api.core.database import SessionLocal
from tests.test_f12_visitas import _acciones, _crear, _h, limpiar, red_id, tokens  # noqa: F401 (fixtures)

RAIZ = Path(__file__).resolve().parents[1]
FRONT = RAIZ / "frontend" / "aquality-web"


# =============================================================================
# 1. 502 en el primer cierre
# =============================================================================


class TestProxySinCarreraDeKeepAlive:
    def test_uvicorn_cierra_despues_que_caddy(self):
        cmd = (RAIZ / "Dockerfile.prod").read_text(encoding="utf-8")
        uvicorn = int(re.search(r'"--timeout-keep-alive", "(\d+)"', cmd).group(1))
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        caddy_keepalive = int(re.search(r"keepalive (\d+)s", caddy).group(1))
        assert uvicorn > caddy_keepalive, "Caddy debe cerrar primero las conexiones ociosas"
        assert '"--timeout-worker-healthcheck", "30"' in cmd

    def test_caddy_reintenta_la_conexion_y_espera_la_api_sana(self):
        caddy = (RAIZ / "Caddyfile").read_text(encoding="utf-8")
        assert "lb_try_duration 10s" in caddy and "dial_timeout" in caddy
        compose = yaml.safe_load((RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8"))
        assert compose["services"]["caddy"]["depends_on"]["api"]["condition"] == "service_healthy"
        assert "healthcheck" in compose["services"]["api"]


class TestEsperasDeTareasEnElFrontend:
    ESPERAS = [
        "src/hooks/useShutdownAnalysis.ts",
        "src/hooks/useCalibracion.ts",
        "src/hooks/useAuditoria.ts",
        "src/hooks/useReportes.ts",
        "src/hooks/useVisitas.ts",
        # F25: la espera de la carga de una red se movió al hook de "Añadir red"
        "src/hooks/useImportacionRed.ts",
    ]

    @pytest.mark.parametrize("archivo", ESPERAS)
    def test_toda_espera_usa_la_politica_comun(self, archivo):
        fuente = (FRONT / archivo).read_text(encoding="utf-8")
        assert "@/lib/tareas/espera" in fuente, archivo
        # Plazo explícito: ninguna espera indefinida
        assert "PLAZOS_MS." in fuente, archivo

    def test_las_pantallas_ofrecen_reintentar(self):
        for archivo in (
            "src/features/watermain/ShutdownResults.tsx",
            "src/features/calibracion/CalibracionPanel.tsx",
            "src/features/auditoria/AuditoriaPanel.tsx",
            "src/features/reportes/ReportesPanel.tsx",
            "src/features/visitas/VisitasPanel.tsx",
        ):
            assert "ErrorConReintento" in (FRONT / archivo).read_text(encoding="utf-8"), archivo
        assert "min-h-[44px]" in (FRONT / "src/components/ErrorConReintento.tsx").read_text(encoding="utf-8")

    def test_hay_tests_unitarios_de_502_y_tiempo_agotado(self):
        prueba = (FRONT / "src/hooks/useShutdownAnalysis.test.tsx").read_text(encoding="utf-8")
        assert "errorHttp(502)" in prueba and "errorTiempoAgotado()" in prueba
        assert "no terminó en 7 min" in prueba
        ci = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "npm run test" in ci


# =============================================================================
# 2. PDF: nombres de nodo
# =============================================================================


class TestNombresDeNodoEnElPdf:
    @pytest.mark.parametrize(
        "ident", ["BQ_EL_PROGRESO_1", "BQ_LA_ESPERANZA_2", "TANQUE_NORTE_12", "BQ_SANTA_TERESA_1", "N-3", "SECTOR.7"]
    )
    def test_segmento_corto_nunca_queda_solo(self, ident):
        from api.services.visitas_pdf import partir_identificador

        for ancho in range(20, 130, 5):
            lineas = partir_identificador(ident, ancho)
            assert "".join(lineas) == ident
            for ln in lineas[1:]:
                assert len(ln.rstrip("_-.")) > 2, (ident, ancho, lineas)

    def test_el_caso_de_la_verificacion(self):
        from api.services.visitas_pdf import partir_identificador

        assert partir_identificador("BQ_EL_PROGRESO_1", 60)[-1] == "PROGRESO_1"

    def test_si_no_cabe_baja_la_letra_de_la_celda(self):
        from reportlab.pdfbase.pdfmetrics import stringWidth

        from api.services.visitas_pdf import TAM_CELDA, TAM_MINIMO_NODO, ajustar_identificador

        lineas, tam = ajustar_identificador("BQ_SINAI", 200)
        assert (lineas, tam) == (["BQ_SINAI"], TAM_CELDA)
        ident = "ACUEDUCTOREGIONALPRINCIPAL_1"
        lineas, tam = ajustar_identificador(ident, 90)
        assert TAM_MINIMO_NODO <= tam < TAM_CELDA
        assert all(stringWidth(ln, "Helvetica", tam) <= 90 for ln in lineas) or tam == TAM_MINIMO_NODO
        assert "".join(lineas) == ident


# =============================================================================
# 3. Enlace del PDF reutilizado
# =============================================================================


def _pdf(client, tok, plan_id, **body):
    return client.post(f"/api/v1/visitas/planes/{plan_id}/pdf", headers=_h(tok), json=body or {"dias": 3})


def _enlaces(plan_id):
    with SessionLocal() as db:
        return (
            db.execute(
                text(
                    "SELECT id, revocado_en IS NULL AND vence_en > NOW() AS vigente, token_semilla, token_sha256 "
                    "FROM planes_visita_enlaces WHERE plan_id = :p ORDER BY id"
                ),
                {"p": plan_id},
            )
            .mappings()
            .all()
        )


class TestEnlaceReutilizado:
    def test_reimprimir_reutiliza_el_enlace_vigente(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2, nombre="Plan reimpresión")
        r1 = _pdf(client, tokens["ingeniero"], d["id"])
        r2 = _pdf(client, tokens["ingeniero"], d["id"])
        r3 = _pdf(client, tokens["admin"], d["id"])
        assert r1.status_code == r2.status_code == r3.status_code == 200
        assert r1.headers["x-enlace-visita-nuevo"] == "1"
        assert r2.headers["x-enlace-visita-nuevo"] == r3.headers["x-enlace-visita-nuevo"] == "0"
        assert r1.headers["x-enlace-visita"] == r2.headers["x-enlace-visita"] == r3.headers["x-enlace-visita"]
        assert len(_enlaces(d["id"])) == 1
        token = r1.headers["x-enlace-visita"].split("#t=")[1]
        assert client.post("/api/v1/visitas/enlace", json={"token": token}).status_code == 200
        acciones = _acciones(d["id"])
        assert acciones.count("enlace_visita_creado") == 1
        assert acciones.count("enlace_visita_reimpreso") == 2

    def test_generar_enlace_nuevo_revoca_el_anterior(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2, nombre="Plan renovación")
        viejo = _pdf(client, tokens["ingeniero"], d["id"]).headers["x-enlace-visita"].split("#t=")[1]
        r = client.post(
            f"/api/v1/visitas/planes/{d['id']}/enlaces/renovar", headers=_h(tokens["ingeniero"]), json={"dias": 5}
        )
        assert r.status_code == 201, r.text
        nuevo = r.json()
        assert len(nuevo["revocados"]) == 1 and nuevo["token"] != viejo
        assert client.post("/api/v1/visitas/enlace", json={"token": viejo}).status_code == 404
        assert client.post("/api/v1/visitas/enlace", json={"token": nuevo["token"]}).status_code == 200
        # La siguiente impresión usa el enlace nuevo, sin crear otro
        r2 = _pdf(client, tokens["ingeniero"], d["id"])
        assert r2.headers["x-enlace-visita"] == nuevo["url"] and r2.headers["x-enlace-visita-nuevo"] == "0"
        assert [e["vigente"] for e in _enlaces(d["id"])] == [False, True]
        acciones = _acciones(d["id"])
        assert "enlace_visita_revocado" in acciones and acciones.count("enlace_visita_creado") == 2
        # El operador no puede generar enlaces
        assert (
            client.post(
                f"/api/v1/visitas/planes/{d['id']}/enlaces/renovar", headers=_h(tokens["operador"]), json={"dias": 5}
            ).status_code
            == 403
        )

    def test_enlace_anterior_sin_semilla_exige_generar_uno_nuevo(self, client, tokens, red_id, limpiar):
        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2, nombre="Plan enlace antiguo")
        _pdf(client, tokens["ingeniero"], d["id"])
        with SessionLocal() as db:  # simula un enlace creado antes de F10a
            db.execute(text("UPDATE planes_visita_enlaces SET token_semilla = NULL WHERE plan_id = :p"), {"p": d["id"]})
            db.commit()
        r = _pdf(client, tokens["ingeniero"], d["id"])
        assert r.status_code == 409 and "Generar enlace nuevo" in r.json()["detail"]
        assert len(_enlaces(d["id"])) == 1  # no creó otro en silencio

    def test_la_semilla_sola_no_abre_el_plan(self, client, tokens, red_id, limpiar):
        from api.services.visitas import hash_token

        d = _crear(client, tokens["ingeniero"], red_id, limpiar, limite=2, nombre="Plan semilla")
        token = _pdf(client, tokens["ingeniero"], d["id"]).headers["x-enlace-visita"].split("#t=")[1]
        (e,) = _enlaces(d["id"])
        assert e["token_semilla"] and e["token_semilla"] != token
        assert hash_token(e["token_semilla"]) != e["token_sha256"].strip()
        assert client.post("/api/v1/visitas/enlace", json={"token": e["token_semilla"]}).status_code == 404
        assert len(token) == 43


class TestMigracion:
    def test_revision_de_la_semilla(self):
        from scripts import migraciones as mig

        # Las fases siguientes agregan revisiones encima (F25: 0003, F26: 0004); 0002 sigue en la cadena
        cadena = set(mig.revisiones_conocidas())
        assert "0002_enlace_visita_reimprimible" in cadena and mig.revision_head() in cadena
        with SessionLocal() as db:
            assert db.execute(
                text(
                    "SELECT 1 FROM information_schema.columns "
                    "WHERE table_name = 'planes_visita_enlaces' AND column_name = 'token_semilla'"
                )
            ).first()

    def test_bash_y_ci_siguen_validos(self):
        r = subprocess.run(["bash", "-n", str(RAIZ / "scripts/compat_nombres.sh")], capture_output=True)
        assert r.returncode == 0


class TestHallazgosDelPrimerCi:
    """Hito M1: el primer CI de GitHub sobre las ramas de fase encontró esto."""

    def test_simulacro_autoriza_restaurar_en_proyecto_vacio(self):
        # La protección del paso 0 de F6 frena una restauración en un proyecto
        # vacío si hay otro despliegue; el simulacro lo hace a propósito.
        script = (RAIZ / "scripts/prueba_restauracion.sh").read_text(encoding="utf-8")
        linea = next(ln for ln in script.splitlines() if 'scripts/restore.sh" --si' in ln)
        assert "RESTAURAR_PROYECTO_VACIO=1" in linea

    def test_ci_tiene_node_y_cliente_de_postgres_del_servidor(self):
        # F26: Node 24 LTS y PostgreSQL 18 (cliente de la misma versión mayor que el servidor)
        ci = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        backend = ci.split("backend-tests:")[1].split("pre-commit:")[0]
        assert "node-version: '24'" in backend and "postgresql-client-18" in backend
        assert "postgis/postgis:18-3.6" in backend

    def test_restauracion_en_sitio_limpia_el_bloqueo_del_humo(self):
        ci = (RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        paso = ci.split("Restauración en sitio (guía 5.1)")[1].split("- name:")[0]
        assert "aq:login:fallos:*" in paso
        assert paso.index("aq:login:fallos") < paso.index("auth/login")
