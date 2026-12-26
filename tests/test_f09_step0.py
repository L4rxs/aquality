"""
Step 0 of F9 — fixes of the F6 + F12 check on the user's PC.

1. Map layers: deterministic order with slots and `beforeId`, no layers added on every
   `styledata`, ■/▲ icons registered once, tiles up to z14 (E2E 18 tests the behaviour in the
   browser).
2. Times in America/Bogota: the API sends the dates with an offset (TIMESTAMP columns without a
   zone are taken as UTC) and the PDFs show Colombian time; `src/lib/format.ts` always converts
   to Colombia.
3. `/mapa`: a single source (`/network-elements/pressure-status`) for the panel, the counter and the ■/▲ of
   the map: the grouped alerts of F5 and RegulatoryService.
5. Reasons without "sin banda Monte Carlo" when the point has a band, and with no repeated texts.
6. PDF of the plan: "Por qué se mide" at 8 pt without repeating or cutting, and nodes without
   breaks in the middle of a word.
"""

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text

from api.core.database import SessionLocal
from api.core.local_time import fmt_colombia, iso_utc, to_utc
from api.services import visits as svc
from api.services.pressure_status import network_pressure_status

ROOT = Path(__file__).resolve().parent.parent
FRONT = ROOT / "frontend" / "aquality-web" / "src"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


# ─────────────────────────── 1. Map layers ──────────────────────────────────


class TestMapLayers:
    def test_no_layer_waits_for_isStyleLoaded_or_is_added_on_styledata(self):
        """isStyleLoaded() is false with tiles in flight: it left layers without being added."""
        layers = [
            FRONT / "features" / p
            for p in (
                "mapa/HydraulicMap.tsx",
                "mapa/hooks/useAnomaliesLayer.ts",
                "watermain/ShutdownMapOverlay.tsx",
                "calibracion/CalibracionMapOverlay.tsx",
                "visitas/VisitasMapOverlay.tsx",
                "auditoria/HallazgosLayer.tsx",
                "confianza/ConfianzaLayer.tsx",
            )
        ]
        for path in layers:
            code = path.read_text(encoding="utf-8")
            assert "isStyleLoaded()" not in code, path
            assert 'on("styledata"' not in code, path

    def test_overlays_use_the_shared_hook_with_a_group(self):
        for p in (
            "watermain/ShutdownMapOverlay.tsx",
            "calibracion/CalibracionMapOverlay.tsx",
            "visitas/VisitasMapOverlay.tsx",
            "auditoria/HallazgosLayer.tsx",
            "confianza/ConfianzaLayer.tsx",
        ):
            code = (FRONT / "features" / p).read_text(encoding="utf-8")
            assert "useCapaGeoJSON(" in code, p
            assert 'grupo: "simbolos"' in code or 'grupo: "resultados"' in code, p
            assert "map.addLayer(" not in code, f"{p} agrega capas fuera del módulo común"

    def test_layers_module_defines_ordered_slots_and_beforeId(self):
        code = (FRONT / "lib" / "maplibre" / "capas.ts").read_text(encoding="utf-8")
        assert re.search(r'ORDEN_RANURAS: GrupoCapa\[\] = \["red", "resultados", "simbolos", "herramientas"\]', code)
        assert "map.addLayer(spec, RANURAS[grupo])" in code
        # Synchronous ■/▲ shapes (without waiting for an image to load)
        assert "getImageData" in code and "registrarFormas" in code

    def test_network_on_style_load_and_base_map_without_reload_on_mount(self):
        code = (FRONT / "features" / "mapa" / "HydraulicMap.tsx").read_text(encoding="utf-8")
        assert 'map.on("style.load"' in code
        assert "agregarCapa(map, filterToApply" in code and '"red")' in code
        assert "mapaBaseAplicado.current === baseMap" in code
        # F24a: the base map change also passes transformStyle (own glyphs)
        assert "diff: false" in code

    def test_icons_no_longer_register_separate_shapes(self):
        # F24a: iconGenerator.ts became iconosHidraulicos.ts; ■/▲ are still only in capas.ts
        assert not (FRONT / "lib" / "maplibre" / "iconGenerator.ts").exists()
        code = (FRONT / "lib" / "maplibre" / "iconosHidraulicos.ts").read_text(encoding="utf-8")
        assert "square-sdf" not in code and "triangle-sdf" not in code

    def test_tiles_up_to_z14(self):
        code = (FRONT / "lib" / "maplibre" / "styles.ts").read_text(encoding="utf-8")
        assert "LIMITES_TESELAS = { maxzoom: 14 }" in code
        assert code.count("...LIMITES_TESELAS") == 2

    def test_layers_e2e_exists(self):
        e2e = (ROOT / "frontend" / "aquality-web" / "e2e" / "capas-mapa.spec.ts").read_text(encoding="utf-8")
        for screen in ("/mapa", "/watermain", "/calibrations", "/visits"):
            assert screen in e2e
        assert "requestfailed" in e2e and "comprobarOrden" in e2e


# ─────────────────────────── 2. Colombian times ─────────────────────────────


class TestHours:
    def test_iso_utc_adds_an_offset_to_naive_dates(self):
        assert iso_utc(datetime(2026, 11, 24, 16, 57)) == "2026-11-24T16:57:00+00:00"
        aware = datetime(2026, 11, 24, 11, 57, tzinfo=timezone(timedelta(hours=-5)))
        assert iso_utc(aware) == "2026-11-24T11:57:00-05:00"
        assert iso_utc(None) is None
        assert to_utc(datetime(2026, 1, 1)).tzinfo == UTC

    def test_fmt_colombia_subtracts_five_hours(self):
        assert fmt_colombia(datetime(2026, 11, 24, 16, 57)) == "24-11-2026 11:57"
        assert fmt_colombia(datetime(2026, 11, 25, 2, 0, tzinfo=UTC), "%d %H") == "24 21"

    def test_calibration_history_sends_time_with_offset(self, client, admin_token):
        with SessionLocal() as db:
            network = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            cid = db.execute(
                text("""
                INSERT INTO calibrations (network_id, period_month, period_year, status, created_at)
                VALUES (:r, 1, 2026, 'error', TIMESTAMP '2099-11-24 16:57:00') RETURNING id
            """),
                {"r": network},
            ).scalar()
            db.commit()
        try:
            r = client.get(f"/api/v1/calibrations/history?network_id={network}", headers=_h(admin_token))
            assert r.status_code == 200, r.text
            row = next(c for c in r.json()["calibrations"] if c["id"] == cid)
            # 16:57 UTC stored without a zone → with an offset; in Colombia it is 11:57
            assert row["date"] == "2099-11-24T16:57:00+00:00"
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
                db.commit()

    def test_pdfs_in_colombia_time(self):
        for p in ("src/api/services/audit/opinion.py", "src/api/tasks/report_tasks.py"):
            code = (ROOT / p).read_text(encoding="utf-8")
            assert "fmt_colombia" in code and "(hora de Colombia)" in code, p
            assert "UTC')" not in code and '%H:%M UTC"' not in code, p

    def test_frontend_without_device_hours(self):
        """No visible time comes from the zone of the computer: everything goes through lib/format.ts."""
        forbidden = re.compile(
            r"getHours\(\)|getMinutes\(\)|getDate\(\)|getMonth\(\)|getFullYear\(\)|"
            r'from "date-fns"|toLocaleString\(\)'
        )
        for path in FRONT.rglob("*.ts*"):
            if "lib/demo" in str(path) or path.name == "format.ts":
                continue
            code = path.read_text(encoding="utf-8")
            assert not forbidden.search(code), f"{path}: {forbidden.search(code).group(0)}"
            for m in re.finditer(r"toLocale(?:Time|Date)?String\(([^)]*)\)", code):
                if "en-CA" in m.group(1) or not m.group(1):
                    pytest.fail(f"{path}: {m.group(0)} sin zona de Colombia")

    @pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
    def test_format_ts_converts_to_colombia(self, tmp_path):
        """Runs src/lib/format.ts with Node (no dependencies) in a different zone."""
        script = tmp_path / "probar.mjs"
        script.write_text(
            f"""
import * as f from {json.dumps(str(FRONT / "lib" / "format.ts"))};
const r = {{
  hora: f.fmtHour("2026-11-24T16:57:00+00:00"),
  fechaHora: f.fmtDateTime("2026-11-24T16:57:00+00:00"),
  completa: f.fmtFechaHoraCompleta("2026-11-24T16:57:00Z"),
  partes: f.partesColombia("2026-11-25T02:30:00Z"),
  hoy: f.hoyColombia(new Date("2026-11-25T03:00:00Z")),
  instante: f.instanteColombia("2026-11-24", 60).toISOString(),
  local: f.localColombia(new Date("2026-11-24T16:57:00Z")),
  iso: f.isoDesdeLocalColombia("2026-11-24T11:57"),
  sello: f.selloColombia(new Date("2026-11-24T16:57:00Z")),
}};
console.log(JSON.stringify(r));
""",
            encoding="utf-8",
        )
        output = subprocess.run(
            # Absolute path: the environment of the subprocess only carries TZ (and a minimal PATH), and Node is not
            # always in /usr/bin (in CI, in the tools cache)
            [str(shutil.which("node")), "--experimental-strip-types", "--no-warnings", str(script)],
            capture_output=True,
            text=True,
            timeout=60,
            env={"TZ": "Asia/Tokyo", "PATH": "/usr/bin:/bin"},
        )
        assert output.returncode == 0, output.stderr
        r = json.loads(output.stdout)
        assert r["hora"] == "11:57"
        assert "11:57" in r["fechaHora"] and "24" in r["fechaHora"]
        assert "24/11/2026" in r["completa"] and "11:57" in r["completa"]
        assert r["partes"] == {"fecha": "2026-11-24", "minuto": 21 * 60 + 30}
        assert r["hoy"] == "2026-11-24"
        assert r["instante"] == "2026-11-24T06:00:00.000Z"
        assert r["local"] == "2026-11-24T11:57"
        assert r["iso"] == "2026-11-24T11:57:00-05:00"
        assert r["sello"] == "20261124-1157"


# ─────────────────────────── 3. Pressure status ─────────────────────────────


class TestPressureStatus:
    def test_count_equals_the_alert_and_nodes_come_from_the_same_query(self):
        with SessionLocal() as db:
            networks = [
                r[0]
                for r in db.execute(
                    text("""
                SELECT DISTINCT network_id FROM alerts
                 WHERE is_active AND origin = 'simulacion' AND type IN ('presion_baja', 'presion_alta')
            """)
                )
            ]
            assert networks, "La base de pruebas no tiene alertas agrupadas de simulación (corre el init)"
            checked = 0
            for network in networks:
                e = network_pressure_status(db, network)
                for key, kind in (("below_minimum", "presion_baja"), ("above_maximum", "presion_alta")):
                    alert = db.execute(
                        text("""
                        SELECT detail FROM alerts WHERE network_id = :r AND is_active AND origin = 'simulacion'
                           AND type = :t ORDER BY created_at DESC, id DESC LIMIT 1
                    """),
                        {"r": network, "t": kind},
                    ).scalar()
                    if alert is None:
                        assert e[key]["count"] in (0, None) and e[key]["nodes"] == []
                        continue
                    assert e[key]["count"] == alert["nodos_afectados"]
                    assert e[key]["evaluated"] == alert["nodos_evaluados"]
                    if not e[key]["nodes_match"]:
                        # The results of that period changed after the alert (here, by another test): it is reported,
                        # the count is never dressed up
                        assert len(e[key]["nodes"]) != alert["nodos_afectados"]
                        continue
                    checked += 1
                    assert len(e[key]["nodes"]) == alert["nodos_afectados"]
                    # The worst ones of the alert lead the list of the map
                    assert [n["node_id"] for n in e[key]["nodes"][: len(alert["peores"])]] == [
                        p["nodo_id"] for p in alert["peores"]
                    ]
            assert checked > 0

    def test_regulatory_service_thresholds(self):
        from api.services.regulatory import RegulatoryService

        with SessionLocal() as db:
            network = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            e = network_pressure_status(db, network)
            u = RegulatoryService(db).network_pressure_thresholds(network)
            assert e["thresholds"] == {"minimum": u["minima"]["valor"], "maximum": u["maxima"]["valor"]}

    def test_endpoint_roles_and_404(self, client, admin_token, operator_token):
        with SessionLocal() as db:
            network = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
        assert client.get(f"/api/v1/network-elements/pressure-status?network_id={network}").status_code == 401
        for tok in (admin_token, operator_token):
            r = client.get(f"/api/v1/network-elements/pressure-status?network_id={network}", headers=_h(tok))
            assert r.status_code == 200, r.text
            assert {"below_minimum", "above_maximum", "alerts", "thresholds"} <= set(r.json())
        assert (
            client.get(
                "/api/v1/network-elements/pressure-status?network_id=999999", headers=_h(admin_token)
            ).status_code
            == 404
        )

    def test_map_uses_the_same_source(self):
        panel = (FRONT / "features" / "mapa" / "MapAlarmPanel.tsx").read_text(encoding="utf-8")
        assert "useEstadoPresion" in panel and "querySourceFeatures" not in panel
        assert "useEstadoPresion" in (FRONT / "components" / "layout" / "TopBar.tsx").read_text(encoding="utf-8")
        layer = (FRONT / "features" / "mapa" / "hooks" / "useAnomaliesLayer.ts").read_text(encoding="utf-8")
        assert "estadoPresion?.bajo_minimo.nodos" in layer and "estadoPresion?.sobre_maximo.nodos" in layer


# ─────────────────────────── 5. Motivos ─────────────────────────────────────


class TestReasons:
    def test_without_a_band_it_is_rewritten_with_the_plan_band(self):
        reasons = [
            {
                "tipo": "confianza",
                "nivel": 1,
                "ancho_banda_mca": None,
                "texto": "N1 · simulado: nunca se ha medido; sin banda Monte Carlo calculada.",
            }
        ]
        out = svc.point_reasons(reasons, 7.3, 11.4, 12)
        assert "sin banda" not in out[0]["texto"]
        assert "a las 12:00" in out[0]["texto"] and "7,3 mca" in out[0]["texto"] and "11,4 mca" in out[0]["texto"]
        assert out[0]["ancho_banda_mca"] == pytest.approx(4.1)

    def test_without_a_band_in_the_plan_it_is_kept(self):
        reasons = [
            {"tipo": "confianza", "nivel": 0, "ancho_banda_mca": None, "texto": "sin banda Monte Carlo calculada."}
        ]
        assert svc.point_reasons(reasons, None, None, 12)[0]["texto"] == "sin banda Monte Carlo calculada."

    def test_repeated_texts_are_removed(self):
        m = {"tipo": "cierre", "texto": "Cierre de la válvula V1"}
        out = svc.point_reasons([m, dict(m), {"tipo": "cierre", "texto": "Cierre"}], None, None, None)
        assert [x["texto"] for x in out] == ["Cierre de la válvula V1", "Cierre"]
        # F24d (D-M2b-2): the same repeated alert is a single one, with its name for people
        a = {"tipo": "alerta", "alerta_id": 1, "texto": "Alerta vigente de presión baja por simulación #1: x."}
        out = svc.point_reasons([a, dict(a)], None, None, None)
        assert [x["texto"] for x in out] == [
            "Presión baja: alerta vigente por simulación #1; el nodo está entre los peores."
        ]


# ─────────────────────────── 6. PDF of the plan ─────────────────────────────


class TestPlanPdf:
    def test_split_identifier_does_not_cut_words(self):
        from api.services.visit_pdf import split_identifier

        assert split_identifier("BQ_SINAI", 90) == ["BQ_SINAI"]
        lines = split_identifier("BQ_SANTA_TERESA", 40)
        assert "".join(lines) == "BQ_SANTA_TERESA"
        assert all(re.fullmatch(r"[A-Z_]*_|[A-Z]+", ln) for ln in lines), lines
        assert "TERESA" in lines

    @pytest.mark.skipif(shutil.which("pdftotext") is None, reason="sin pdftotext")
    def test_readable_pdf_without_repeats_or_cuts(self, tmp_path):
        from api.services.visit_pdf import CELL_SIZE, generate_plan_pdf

        assert CELL_SIZE >= 8
        alert_text = "Alerta vigente de presión baja por simulación #1: entre los peores nodos (4,7 mca)."
        plan = {
            "id": 1,
            "name": "Prueba PDF",
            "notes": None,
            "visit_date": "2026-11-25T14:00:00+00:00",
            "network": {"id": 1, "name": "Red de prueba"},
            "simulation": {"is_current": True, "hour": 9, "reason": None},
            "points": [
                {
                    "number": 1,
                    "node_id": "BQ_SANTA_TERESA",
                    "lat": 8.88,
                    "lon": -75.78,
                    "access": None,
                    "instrument": "Manómetro",
                    "expected_pressure_mwc": 9.9,
                    "band_min_mwc": 7.3,
                    "band_max_mwc": 11.4,
                    "reasons": svc.point_reasons(
                        [
                            {
                                "tipo": "confianza",
                                "nivel": 1,
                                "ancho_banda_mca": None,
                                "texto": "N1 · simulado: nunca se ha medido; sin banda Monte Carlo calculada.",
                            },
                            {"tipo": "alerta", "texto": alert_text},
                            {"tipo": "alerta", "texto": alert_text},
                        ],
                        7.3,
                        11.4,
                        9,
                    ),
                }
            ],
        }
        pdf = generate_plan_pdf(
            plan, [], {"url": "https://ejemplo/visita#t=x", "expires_at": "2026-12-01T00:00:00+00:00"}, "prueba"
        )
        path = tmp_path / "plan.pdf"
        path.write_bytes(pdf)
        text_value = subprocess.run(["pdftotext", "-raw", str(path), "-"], capture_output=True, text=True).stdout
        flat = " ".join(text_value.split())
        assert "BQ_SANTA_TERES A" not in flat and "BQ_SANTA_TERES\nA" not in text_value
        assert "BQ_SANTA_TERESA" in flat or ("BQ_SANTA_" in flat and "TERESA" in flat)
        assert flat.count("entre los peores (4,7 mca)") == 1
        assert "sin banda Monte Carlo" not in flat
        assert "Instrumento" in flat
