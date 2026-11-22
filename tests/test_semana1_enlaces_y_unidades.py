"""
Semana 1 — fallos silenciosos adicionales encontrados al quitar los mocks
del frontend de telecontrol:

- El importador guardaba bombas/válvulas como 'pipe' (nombre de clase WNTR
  PowerPump/HeadPump en vez de link_type) y el UPSERT no actualizaba 'tipo'.
- GET /red/tuberias no permitía filtrar por tipo ni exponía el estado real
  (OPEN/CLOSED) de válvulas y bombas.
- Escenario 'agregar_demanda' sumaba L/s a un base_value en m3/s.
"""
import pytest
import wntr
from sqlalchemy import text

from api.tasks.scenarios import _aplicar_modificacion
from src.epanet.simulator import get_default_inp_path


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_importador_guarda_bomba_como_pump(db):
    tipo = db.execute(text("""
        SELECT t.tipo FROM tuberias t JOIN municipios m ON m.id = t.municipio_id
        WHERE m.codigo = 'cerete' AND t.id = 'BOMBA_PTAP'
    """)).scalar()
    assert tipo == "pump"


def test_tuberias_filtra_por_tipo_y_expone_estado_real(client, admin_token, db):
    mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
    res = client.get("/api/v1/red/tuberias",
                     params={"municipio_id": mid, "tipo": "valve,pump"},
                     headers=_auth(admin_token))
    assert res.status_code == 200
    feats = res.json()["features"]
    assert feats, "Cereté tiene una bomba (BOMBA_PTAP)"
    assert all(f["properties"]["tipo"] in ("valve", "pump") for f in feats)

    wn = wntr.network.WaterNetworkModel(str(get_default_inp_path("cerete")))
    for f in feats:
        p = f["properties"]
        real = str(wn.get_link(p["id"]).initial_status).lower()
        assert p["estado_inicial"] == ("closed" if real == "closed" else "open")
        assert p["municipio_id"] == mid


def test_tuberias_tipo_invalido_400(client, admin_token):
    res = client.get("/api/v1/red/tuberias", params={"tipo": "valvula"},
                     headers=_auth(admin_token))
    assert res.status_code == 400


def test_agregar_demanda_convierte_lps_a_m3s():
    wn = wntr.network.WaterNetworkModel(str(get_default_inp_path("cerete")))
    nodo = next(n for n in wn.junction_name_list
                if wn.get_node(n).demand_timeseries_list)
    antes = wn.get_node(nodo).demand_timeseries_list[0].base_value
    _aplicar_modificacion(wn, "agregar_demanda", nodo, {"demanda_ls": 2.0})
    despues = wn.get_node(nodo).demand_timeseries_list[0].base_value
    assert (despues - antes) == pytest.approx(0.002)  # 2 L/s = 0.002 m3/s


def test_serie_nodo_devuelve_24h_reales(client, admin_token, db):
    from datetime import datetime, timedelta
    from src.epanet.simulator import COL_TZ, calcular_ventana, simulate_municipio

    now = datetime(2026, 2, 10, 9, 15, tzinfo=COL_TZ)
    v = calcular_ventana(now, 24)
    mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
    simulate_municipio("cerete", now=now)
    try:
        res = client.get("/api/v1/red/nodos/BQ_BELLA_VISTA/serie",
                         params={"municipio_id": mid, "horas": 24},
                         headers=_auth(admin_token))
        assert res.status_code == 200
        puntos = res.json()["puntos"]
        assert len(puntos) >= 24
        presiones = [p["presion_mca"] for p in puntos[-24:]]
        assert max(presiones) - min(presiones) > 0.1  # curva diaria, no plana
    finally:
        db.execute(text("""
            DELETE FROM resultados_simulacion
            WHERE municipio_id = :m AND timestamp >= :a AND timestamp < :b
        """), {"m": mid, "a": v["base"], "b": v["base"] + timedelta(hours=24)})
        db.execute(text("DELETE FROM simulaciones WHERE municipio_id = :m AND timestamp = :a"),
                   {"m": mid, "a": v["base"]})
        db.commit()


def test_serie_nodo_inexistente_404(client, admin_token):
    res = client.get("/api/v1/red/nodos/NO_EXISTE/serie", params={"municipio_id": 1},
                     headers=_auth(admin_token))
    assert res.status_code == 404
