"""
Semana 1 — R2: calibración hidráulica honesta.

- WNTR guarda demandas en m3/s; la facturación llega en L/s.
- El MAE se calcula buscando nodos en las COLUMNAS de presiones (no el index).
- Sin mediciones reales => 'calibrado_solo_facturacion', nunca 'exitoso'.
"""
import shutil
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
import wntr
from sqlalchemy import text

from api.tasks.calibration import (
    ESTADO_SOLO_FACTURACION,
    _ajustar_modelo_wntr,
    _simular_presiones,
    _validar_y_guardar,
    calcular_mae_vs_mediciones,
    lps_a_m3s,
    m3s_a_lps,
)
from src.epanet.simulator import get_default_inp_path


@pytest.fixture
def inp_copia(tmp_path):
    """Copia del .inp de Cereté (+ backup) para no tocar el modelo activo."""
    origen = get_default_inp_path("cerete")
    ruta = tmp_path / "red_activa.inp"
    backup = tmp_path / "red_activa.inp.backup"
    shutil.copy2(origen, ruta)
    shutil.copy2(origen, backup)
    return str(ruta), str(backup)


def _junction_con_demanda(ruta_inp):
    wn = wntr.network.WaterNetworkModel(ruta_inp)
    for name in wn.junction_name_list:
        j = wn.get_node(name)
        if j.demand_timeseries_list and j.demand_timeseries_list[0].base_value > 0:
            return name, m3s_a_lps(j.demand_timeseries_list[0].base_value)
    pytest.skip("Modelo sin junctions con demanda")


class TestUnidades:
    def test_conversion_m3s_lps(self):
        assert m3s_a_lps(0.0025) == pytest.approx(2.5)
        assert lps_a_m3s(2.5) == pytest.approx(0.0025)

    def test_factor_no_queda_clavado_en_3(self, inp_copia):
        ruta, _ = inp_copia
        nodo, base_lps = _junction_con_demanda(ruta)

        wn, ajustes = _ajustar_modelo_wntr(ruta, {nodo: base_lps * 1.2})

        assert len(ajustes) == 1
        assert ajustes[0]["factor_calculado"] == pytest.approx(1.2, rel=1e-3)
        assert ajustes[0]["factor_aplicado"] == pytest.approx(1.2, rel=1e-3)
        assert ajustes[0]["fue_limitado"] is False

        # El .inp escrito conserva la demanda en las unidades correctas
        wn2 = wntr.network.WaterNetworkModel(ruta)
        nueva = m3s_a_lps(wn2.get_node(nodo).demand_timeseries_list[0].base_value)
        assert nueva == pytest.approx(base_lps * 1.2, rel=1e-3)

    def test_factor_se_limita_solo_si_es_extremo(self, inp_copia):
        ruta, _ = inp_copia
        nodo, base_lps = _junction_con_demanda(ruta)
        _, ajustes = _ajustar_modelo_wntr(ruta, {nodo: base_lps * 10})
        assert ajustes[0]["factor_aplicado"] == 3.0
        assert ajustes[0]["fue_limitado"] is True


class TestMAE:
    def test_mae_busca_nodos_en_columnas(self):
        # index = segundos (como WNTR), columnas = nodos
        pres = pd.DataFrame(
            {"N1": [20.0, 22.0, 24.0], "N2": [30.0, 30.0, 30.0]},
            index=[0, 3600, 7200],
        )
        mediciones = {("N1", 1): 21.0, ("N2", 2): 33.0, ("NO_EXISTE", 0): 99.0}
        mae, n = calcular_mae_vs_mediciones(pres, mediciones)
        assert n == 2
        assert mae == pytest.approx((1.0 + 3.0) / 2)

    def test_mae_sin_mediciones_es_none(self):
        pres = pd.DataFrame({"N1": [20.0]}, index=[0])
        assert calcular_mae_vs_mediciones(pres, {}) == (None, 0)

    def test_mae_promedia_misma_hora_de_varios_dias(self):
        pres = pd.DataFrame({"N1": [10.0, 99.0, 14.0]}, index=[3600, 7200, 3600 + 86400])
        mae, n = calcular_mae_vs_mediciones(pres, {("N1", 1): 12.0})
        assert n == 1 and mae == pytest.approx(0.0)


class TestValidacionContraMediciones:
    @pytest.fixture
    def municipio_cerete(self, db):
        mid = db.execute(text("SELECT id FROM municipios WHERE codigo='cerete'")).scalar()
        db.execute(text("DELETE FROM telemetria_promedios WHERE municipio_id = :m"), {"m": mid})
        db.commit()
        yield mid
        db.rollback()
        db.execute(text("DELETE FROM telemetria_promedios WHERE municipio_id = :m"), {"m": mid})
        db.execute(text("""
            DELETE FROM calibraciones WHERE municipio_id = :m AND periodo_ano = 1999
        """), {"m": mid})
        db.commit()

    def _insertar_medicion(self, db, mid, nodo, hora_local, valor):
        bogota = timezone(timedelta(hours=-5))
        hoy = datetime.now(bogota).replace(minute=0, second=0, microsecond=0)
        ini = (hoy - timedelta(days=1)).replace(hour=hora_local)
        db.execute(text("""
            INSERT INTO telemetria_promedios
                (municipio_id, nodo_id, ventana_inicio, ventana_fin, tipo_sensor,
                 valor_prom, valor_min, valor_max, muestras)
            VALUES (:m, :n, :i, :f, 'presion', :v, :v, :v, 1)
        """), {"m": mid, "n": nodo, "i": ini, "f": ini + timedelta(minutes=5), "v": valor})
        db.commit()

    def _validar(self, db, mid, ruta, backup):
        wn = wntr.network.WaterNetworkModel(ruta)
        return _validar_y_guardar(
            db=db, wn=wn, ajustes=[], ruta_inp=ruta, backup_path=backup,
            municipio_id=mid, periodo_mes=1, periodo_ano=1999, usuario_id=None,
        )

    def test_sin_mediciones_no_es_exitoso(self, db, municipio_cerete, inp_copia):
        ruta, backup = inp_copia
        res = self._validar(db, municipio_cerete, ruta, backup)
        assert res["estado"] == ESTADO_SOLO_FACTURACION
        assert res["advertencia"]
        assert res["mae_despues"] is None
        guardado = db.execute(text("SELECT estado FROM calibraciones WHERE id = :i"),
                              {"i": res["calibracion_id"]}).scalar()
        assert guardado == ESTADO_SOLO_FACTURACION

    def test_mediciones_coherentes_validan(self, db, municipio_cerete, inp_copia):
        ruta, backup = inp_copia
        nodo, _ = _junction_con_demanda(ruta)
        pres = _simular_presiones(wntr.network.WaterNetworkModel(ruta))
        self._insertar_medicion(db, municipio_cerete, nodo, 7,
                                float(pres.loc[7 * 3600, nodo]) + 0.5)
        res = self._validar(db, municipio_cerete, ruta, backup)
        assert res["estado"] == "exitoso"
        assert res["mae_despues"] == pytest.approx(0.5, abs=0.01)
        assert res["pares_validados"] == 1

    def test_mediciones_lejanas_revierten_modelo(self, db, municipio_cerete, inp_copia):
        ruta, backup = inp_copia
        nodo, base_lps = _junction_con_demanda(ruta)
        _ajustar_modelo_wntr(ruta, {nodo: base_lps * 2})  # modifica el .inp
        pres = _simular_presiones(wntr.network.WaterNetworkModel(backup))
        self._insertar_medicion(db, municipio_cerete, nodo, 7,
                                float(pres.loc[7 * 3600, nodo]) + 20.0)
        res = self._validar(db, municipio_cerete, ruta, backup)
        assert res["estado"] == "pechoso"
        assert open(ruta).read() == open(backup).read(), "No se restauró el backup"
