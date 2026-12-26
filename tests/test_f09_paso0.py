"""
Paso 0 de F9 — correcciones de la verificación de F6 + F12 en el PC del usuario.

1. Capas del mapa: orden determinista con ranuras y `beforeId`, sin agregar
   capas en cada `styledata`, íconos ■/▲ registrados una vez, teselas hasta
   z14 (el comportamiento en el navegador lo prueba el E2E 18).
2. Horas en America/Bogota: la API envía las fechas con desfase (las columnas
   TIMESTAMP sin zona se toman como UTC) y los PDF dicen la hora de Colombia;
   `src/lib/format.ts` convierte siempre a Colombia.
3. `/mapa`: una sola fuente (`/red/estado-presion`) para el panel, el contador
   y los ■/▲ del mapa: las alertas agrupadas de F5 y ServicioNormativo.
5. Motivos sin "sin banda Monte Carlo" cuando el punto tiene banda, y sin
   textos repetidos.
6. PDF del plan: "Por qué se mide" a 8 pt sin repetir ni recortar, y nodos sin
   cortes a mitad de palabra.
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
from api.services import visitas as svc
from api.services.estado_presion import estado_presion_red

RAIZ = Path(__file__).resolve().parent.parent
FRONT = RAIZ / "frontend" / "aquality-web" / "src"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


# ─────────────────────────── 1. Capas del mapa ──────────────────────────────


class TestCapasMapa:
    def test_ninguna_capa_espera_isStyleLoaded_ni_se_agrega_en_styledata(self):
        """isStyleLoaded() es falso con teselas en vuelo: dejaba capas sin agregar."""
        capas = [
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
        for ruta in capas:
            codigo = ruta.read_text(encoding="utf-8")
            assert "isStyleLoaded()" not in codigo, ruta
            assert 'on("styledata"' not in codigo, ruta

    def test_overlays_usan_el_hook_comun_con_grupo(self):
        for p in (
            "watermain/ShutdownMapOverlay.tsx",
            "calibracion/CalibracionMapOverlay.tsx",
            "visitas/VisitasMapOverlay.tsx",
            "auditoria/HallazgosLayer.tsx",
            "confianza/ConfianzaLayer.tsx",
        ):
            codigo = (FRONT / "features" / p).read_text(encoding="utf-8")
            assert "useCapaGeoJSON(" in codigo, p
            assert 'grupo: "simbolos"' in codigo or 'grupo: "resultados"' in codigo, p
            assert "map.addLayer(" not in codigo, f"{p} agrega capas fuera del módulo común"

    def test_modulo_de_capas_define_ranuras_en_orden_y_beforeId(self):
        codigo = (FRONT / "lib" / "maplibre" / "capas.ts").read_text(encoding="utf-8")
        assert re.search(r'ORDEN_RANURAS: GrupoCapa\[\] = \["red", "resultados", "simbolos", "herramientas"\]', codigo)
        assert "map.addLayer(spec, RANURAS[grupo])" in codigo
        # Formas ■/▲ síncronas (sin esperar a que cargue una imagen)
        assert "getImageData" in codigo and "registrarFormas" in codigo

    def test_red_en_style_load_y_mapa_base_sin_recarga_al_montar(self):
        codigo = (FRONT / "features" / "mapa" / "HydraulicMap.tsx").read_text(encoding="utf-8")
        assert 'map.on("style.load"' in codigo
        assert "agregarCapa(map, filterToApply" in codigo and '"red")' in codigo
        assert "mapaBaseAplicado.current === baseMap" in codigo
        # F24a: el cambio de mapa base también pasa transformStyle (glifos propios)
        assert "diff: false" in codigo

    def test_iconos_ya_no_registran_formas_aparte(self):
        # F24a: iconGenerator.ts pasó a iconosHidraulicos.ts; ■/▲ siguen solo en capas.ts
        assert not (FRONT / "lib" / "maplibre" / "iconGenerator.ts").exists()
        codigo = (FRONT / "lib" / "maplibre" / "iconosHidraulicos.ts").read_text(encoding="utf-8")
        assert "square-sdf" not in codigo and "triangle-sdf" not in codigo

    def test_teselas_hasta_z14(self):
        codigo = (FRONT / "lib" / "maplibre" / "styles.ts").read_text(encoding="utf-8")
        assert "LIMITES_TESELAS = { maxzoom: 14 }" in codigo
        assert codigo.count("...LIMITES_TESELAS") == 2

    def test_e2e_de_capas_existe(self):
        e2e = (RAIZ / "frontend" / "aquality-web" / "e2e" / "capas-mapa.spec.ts").read_text(encoding="utf-8")
        for pantalla in ("/mapa", "/watermain", "/calibracion", "/visitas"):
            assert pantalla in e2e
        assert "requestfailed" in e2e and "comprobarOrden" in e2e


# ─────────────────────────── 2. Horas de Colombia ───────────────────────────


class TestHoras:
    def test_iso_utc_agrega_desfase_a_fechas_sin_zona(self):
        assert iso_utc(datetime(2026, 11, 24, 16, 57)) == "2026-11-24T16:57:00+00:00"
        aware = datetime(2026, 11, 24, 11, 57, tzinfo=timezone(timedelta(hours=-5)))
        assert iso_utc(aware) == "2026-11-24T11:57:00-05:00"
        assert iso_utc(None) is None
        assert to_utc(datetime(2026, 1, 1)).tzinfo == UTC

    def test_fmt_colombia_resta_cinco_horas(self):
        assert fmt_colombia(datetime(2026, 11, 24, 16, 57)) == "24-11-2026 11:57"
        assert fmt_colombia(datetime(2026, 11, 25, 2, 0, tzinfo=UTC), "%d %H") == "24 21"

    def test_historial_de_calibracion_envia_hora_con_desfase(self, client, admin_token):
        with SessionLocal() as db:
            red = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            cid = db.execute(
                text("""
                INSERT INTO calibrations (network_id, period_month, period_year, status, created_at)
                VALUES (:r, 1, 2026, 'error', TIMESTAMP '2099-11-24 16:57:00') RETURNING id
            """),
                {"r": red},
            ).scalar()
            db.commit()
        try:
            r = client.get(f"/api/v1/calibracion/historial?red_id={red}", headers=_h(admin_token))
            assert r.status_code == 200, r.text
            fila = next(c for c in r.json()["calibraciones"] if c["id"] == cid)
            # 16:57 UTC guardado sin zona → con desfase; en Colombia son las 11:57
            assert fila["fecha"] == "2099-11-24T16:57:00+00:00"
        finally:
            with SessionLocal() as db:
                db.execute(text("DELETE FROM calibrations WHERE id = :i"), {"i": cid})
                db.commit()

    def test_pdfs_en_hora_de_colombia(self):
        for p in ("src/api/services/auditoria/dictamen.py", "src/api/tasks/report_tasks.py"):
            codigo = (RAIZ / p).read_text(encoding="utf-8")
            assert "fmt_colombia" in codigo and "(hora de Colombia)" in codigo, p
            assert "UTC')" not in codigo and '%H:%M UTC"' not in codigo, p

    def test_frontend_sin_horas_del_equipo(self):
        """Ninguna hora visible sale de la zona del equipo: todo pasa por lib/format.ts."""
        prohibido = re.compile(
            r"getHours\(\)|getMinutes\(\)|getDate\(\)|getMonth\(\)|getFullYear\(\)|"
            r'from "date-fns"|toLocaleString\(\)'
        )
        for ruta in FRONT.rglob("*.ts*"):
            if "lib/demo" in str(ruta) or ruta.name == "format.ts":
                continue
            codigo = ruta.read_text(encoding="utf-8")
            assert not prohibido.search(codigo), f"{ruta}: {prohibido.search(codigo).group(0)}"
            for m in re.finditer(r"toLocale(?:Time|Date)?String\(([^)]*)\)", codigo):
                if "en-CA" in m.group(1) or not m.group(1):
                    pytest.fail(f"{ruta}: {m.group(0)} sin zona de Colombia")

    @pytest.mark.skipif(shutil.which("node") is None, reason="sin Node.js")
    def test_format_ts_convierte_a_colombia(self, tmp_path):
        """Ejecuta src/lib/format.ts con Node (sin dependencias) en una zona distinta."""
        guion = tmp_path / "probar.mjs"
        guion.write_text(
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
        salida = subprocess.run(
            # Ruta absoluta: el entorno del subproceso solo lleva TZ (y PATH mínimo),
            # y Node no siempre está en /usr/bin (en CI, en la caché de herramientas)
            [str(shutil.which("node")), "--experimental-strip-types", "--no-warnings", str(guion)],
            capture_output=True,
            text=True,
            timeout=60,
            env={"TZ": "Asia/Tokyo", "PATH": "/usr/bin:/bin"},
        )
        assert salida.returncode == 0, salida.stderr
        r = json.loads(salida.stdout)
        assert r["hora"] == "11:57"
        assert "11:57" in r["fechaHora"] and "24" in r["fechaHora"]
        assert "24/11/2026" in r["completa"] and "11:57" in r["completa"]
        assert r["partes"] == {"fecha": "2026-11-24", "minuto": 21 * 60 + 30}
        assert r["hoy"] == "2026-11-24"
        assert r["instante"] == "2026-11-24T06:00:00.000Z"
        assert r["local"] == "2026-11-24T11:57"
        assert r["iso"] == "2026-11-24T11:57:00-05:00"
        assert r["sello"] == "20261124-1157"


# ─────────────────────────── 3. Estado de presión ───────────────────────────


class TestEstadoPresion:
    def test_conteo_igual_a_la_alerta_y_nodos_de_la_misma_consulta(self):
        with SessionLocal() as db:
            redes = [
                r[0]
                for r in db.execute(
                    text("""
                SELECT DISTINCT network_id AS red_id FROM alerts
                 WHERE is_active AND origin = 'simulacion' AND type IN ('presion_baja', 'presion_alta')
            """)
                )
            ]
            assert redes, "La base de pruebas no tiene alertas agrupadas de simulación (corre el init)"
            comprobadas = 0
            for red in redes:
                e = estado_presion_red(db, red)
                for clave, tipo in (("bajo_minimo", "presion_baja"), ("sobre_maximo", "presion_alta")):
                    alerta = db.execute(
                        text("""
                        SELECT detail AS detalle FROM alerts WHERE network_id = :r AND is_active AND origin = 'simulacion'
                           AND type = :t ORDER BY created_at DESC, id DESC LIMIT 1
                    """),
                        {"r": red, "t": tipo},
                    ).scalar()
                    if alerta is None:
                        assert e[clave]["conteo"] in (0, None) and e[clave]["nodos"] == []
                        continue
                    assert e[clave]["conteo"] == alerta["nodos_afectados"]
                    assert e[clave]["evaluados"] == alerta["nodos_evaluados"]
                    if not e[clave]["nodos_coinciden"]:
                        # Los resultados de ese periodo cambiaron después de la alerta (aquí, por
                        # otro test): se informa, nunca se maquilla el conteo
                        assert len(e[clave]["nodos"]) != alerta["nodos_afectados"]
                        continue
                    comprobadas += 1
                    assert len(e[clave]["nodos"]) == alerta["nodos_afectados"]
                    # Los peores de la alerta encabezan la lista del mapa
                    assert [n["nodo_id"] for n in e[clave]["nodos"][: len(alerta["peores"])]] == [
                        p["nodo_id"] for p in alerta["peores"]
                    ]
            assert comprobadas > 0

    def test_umbrales_de_servicio_normativo(self):
        from api.services.normativo import ServicioNormativo

        with SessionLocal() as db:
            red = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
            e = estado_presion_red(db, red)
            u = ServicioNormativo(db).umbrales_presion_red(red)
            assert e["umbrales"] == {"minima": u["minima"]["valor"], "maxima": u["maxima"]["valor"]}

    def test_endpoint_roles_y_404(self, client, admin_token, operador_token):
        with SessionLocal() as db:
            red = db.execute(text("SELECT id FROM networks ORDER BY id LIMIT 1")).scalar()
        assert client.get(f"/api/v1/red/estado-presion?red_id={red}").status_code == 401
        for tok in (admin_token, operador_token):
            r = client.get(f"/api/v1/red/estado-presion?red_id={red}", headers=_h(tok))
            assert r.status_code == 200, r.text
            assert {"bajo_minimo", "sobre_maximo", "alertas", "umbrales"} <= set(r.json())
        assert client.get("/api/v1/red/estado-presion?red_id=999999", headers=_h(admin_token)).status_code == 404

    def test_mapa_usa_la_misma_fuente(self):
        panel = (FRONT / "features" / "mapa" / "MapAlarmPanel.tsx").read_text(encoding="utf-8")
        assert "useEstadoPresion" in panel and "querySourceFeatures" not in panel
        assert "useEstadoPresion" in (FRONT / "components" / "layout" / "TopBar.tsx").read_text(encoding="utf-8")
        capa = (FRONT / "features" / "mapa" / "hooks" / "useAnomaliesLayer.ts").read_text(encoding="utf-8")
        assert "estadoPresion?.bajo_minimo.nodos" in capa and "estadoPresion?.sobre_maximo.nodos" in capa


# ─────────────────────────── 5. Motivos ─────────────────────────────────────


class TestMotivos:
    def test_sin_banda_se_reescribe_con_la_banda_del_plan(self):
        motivos = [
            {
                "tipo": "confianza",
                "nivel": 1,
                "ancho_banda_mca": None,
                "texto": "N1 · simulado: nunca se ha medido; sin banda Monte Carlo calculada.",
            }
        ]
        out = svc.motivos_del_punto(motivos, 7.3, 11.4, 12)
        assert "sin banda" not in out[0]["texto"]
        assert "a las 12:00" in out[0]["texto"] and "7,3 mca" in out[0]["texto"] and "11,4 mca" in out[0]["texto"]
        assert out[0]["ancho_banda_mca"] == pytest.approx(4.1)

    def test_sin_banda_en_el_plan_se_conserva(self):
        motivos = [
            {"tipo": "confianza", "nivel": 0, "ancho_banda_mca": None, "texto": "sin banda Monte Carlo calculada."}
        ]
        assert svc.motivos_del_punto(motivos, None, None, 12)[0]["texto"] == "sin banda Monte Carlo calculada."

    def test_textos_repetidos_se_quitan(self):
        m = {"tipo": "cierre", "texto": "Cierre de la válvula V1"}
        out = svc.motivos_del_punto([m, dict(m), {"tipo": "cierre", "texto": "Cierre"}], None, None, None)
        assert [x["texto"] for x in out] == ["Cierre de la válvula V1", "Cierre"]
        # F24d (D-M2b-2): la misma alerta repetida es una sola, con su nombre para personas
        a = {"tipo": "alerta", "alerta_id": 1, "texto": "Alerta vigente de presión baja por simulación #1: x."}
        out = svc.motivos_del_punto([a, dict(a)], None, None, None)
        assert [x["texto"] for x in out] == [
            "Presión baja: alerta vigente por simulación #1; el nodo está entre los peores."
        ]


# ─────────────────────────── 6. PDF del plan ────────────────────────────────


class TestPdfPlan:
    def test_partir_identificador_no_corta_palabras(self):
        from api.services.visitas_pdf import partir_identificador

        assert partir_identificador("BQ_SINAI", 90) == ["BQ_SINAI"]
        lineas = partir_identificador("BQ_SANTA_TERESA", 40)
        assert "".join(lineas) == "BQ_SANTA_TERESA"
        assert all(re.fullmatch(r"[A-Z_]*_|[A-Z]+", ln) for ln in lineas), lineas
        assert "TERESA" in lineas

    @pytest.mark.skipif(shutil.which("pdftotext") is None, reason="sin pdftotext")
    def test_pdf_legible_sin_repetidos_ni_cortes(self, tmp_path):
        from api.services.visitas_pdf import TAM_CELDA, generar_pdf_plan

        assert TAM_CELDA >= 8
        texto_alerta = "Alerta vigente de presión baja por simulación #1: entre los peores nodos (4,7 mca)."
        plan = {
            "id": 1,
            "nombre": "Prueba PDF",
            "notas": None,
            "fecha_visita": "2026-11-25T14:00:00+00:00",
            "red": {"id": 1, "nombre": "Red de prueba"},
            "simulacion": {"vigente": True, "hora": 9, "motivo": None},
            "puntos": [
                {
                    "numero": 1,
                    "nodo_id": "BQ_SANTA_TERESA",
                    "lat": 8.88,
                    "lon": -75.78,
                    "acceso": None,
                    "instrumento": "Manómetro",
                    "presion_esperada_mca": 9.9,
                    "banda_min_mca": 7.3,
                    "banda_max_mca": 11.4,
                    "motivos": svc.motivos_del_punto(
                        [
                            {
                                "tipo": "confianza",
                                "nivel": 1,
                                "ancho_banda_mca": None,
                                "texto": "N1 · simulado: nunca se ha medido; sin banda Monte Carlo calculada.",
                            },
                            {"tipo": "alerta", "texto": texto_alerta},
                            {"tipo": "alerta", "texto": texto_alerta},
                        ],
                        7.3,
                        11.4,
                        9,
                    ),
                }
            ],
        }
        pdf = generar_pdf_plan(
            plan, [], {"url": "https://ejemplo/visita#t=x", "vence_en": "2026-12-01T00:00:00+00:00"}, "prueba"
        )
        ruta = tmp_path / "plan.pdf"
        ruta.write_bytes(pdf)
        texto = subprocess.run(["pdftotext", "-raw", str(ruta), "-"], capture_output=True, text=True).stdout
        plano = " ".join(texto.split())
        assert "BQ_SANTA_TERES A" not in plano and "BQ_SANTA_TERES\nA" not in texto
        assert "BQ_SANTA_TERESA" in plano or ("BQ_SANTA_" in plano and "TERESA" in plano)
        assert plano.count("entre los peores (4,7 mca)") == 1
        assert "sin banda Monte Carlo" not in plano
        assert "Instrumento" in plano
