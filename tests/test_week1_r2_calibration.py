"""
Week 1 — R2: honest hydraulic calibration.

- WNTR stores demands in m3/s; the billing comes in L/s.
- The MAE is computed by looking for nodes in the COLUMNS of pressures (not the index).
- Without real measurements => 'calibrado_solo_facturacion', never validated.
- Week 2: the adjustment is written in a CANDIDATE; the active model does not change.
"""

import shutil
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
import wntr
from sqlalchemy import text

from api.tasks.calibration import (
    STATUS_BILLING_ONLY,
    _adjust_wntr_model,
    _simulate_pressures,
    _validate_and_save,
    compute_mae_vs_measurements,
    lps_to_m3s,
    m3s_to_lps,
)
from epanet.simulator import get_default_inp_path


@pytest.fixture
def inp_copy(tmp_path):
    """(active, candidate): copy of the Cereté .inp and path of the candidate."""
    source = get_default_inp_path("cerete")
    path = tmp_path / "red_activa.inp"
    shutil.copy2(source, path)
    return str(path), str(tmp_path / "calibrado_1.inp")


def _junction_with_demand(inp_path):
    wn = wntr.network.WaterNetworkModel(inp_path)
    for name in wn.junction_name_list:
        j = wn.get_node(name)
        if j.demand_timeseries_list and j.demand_timeseries_list[0].base_value > 0:
            return name, m3s_to_lps(j.demand_timeseries_list[0].base_value)
    pytest.skip("Modelo sin junctions con demanda")


class TestUnits:
    def test_conversion_m3s_lps(self):
        assert m3s_to_lps(0.0025) == pytest.approx(2.5)
        assert lps_to_m3s(2.5) == pytest.approx(0.0025)

    def test_factor_does_not_get_stuck_at_3(self, inp_copy):
        path, candidate = inp_copy
        node, base_lps = _junction_with_demand(path)
        original = open(path, "rb").read()

        wn, adjustments = _adjust_wntr_model(path, {node: base_lps * 1.2}, candidate)

        assert len(adjustments) == 1
        assert adjustments[0]["factor_calculado"] == pytest.approx(1.2, rel=1e-3)
        assert adjustments[0]["factor_aplicado"] == pytest.approx(1.2, rel=1e-3)
        assert adjustments[0]["fue_limitado"] is False

        # The active one does NOT change; the candidate keeps the demand in the right units
        assert open(path, "rb").read() == original
        wn2 = wntr.network.WaterNetworkModel(candidate)
        new_item = m3s_to_lps(wn2.get_node(node).demand_timeseries_list[0].base_value)
        assert new_item == pytest.approx(base_lps * 1.2, rel=1e-3)

    def test_factor_is_clamped_only_if_extreme(self, inp_copy):
        path, candidate = inp_copy
        node, base_lps = _junction_with_demand(path)
        _, adjustments = _adjust_wntr_model(path, {node: base_lps * 10}, candidate)
        assert adjustments[0]["factor_aplicado"] == 3.0
        assert adjustments[0]["fue_limitado"] is True


class TestMAE:
    def test_mae_looks_for_nodes_in_columns(self):
        # index = seconds (like WNTR), columns = nodes
        pres = pd.DataFrame(
            {"N1": [20.0, 22.0, 24.0], "N2": [30.0, 30.0, 30.0]},
            index=[0, 3600, 7200],
        )
        measurements = {("N1", 1): 21.0, ("N2", 2): 33.0, ("NO_EXISTE", 0): 99.0}
        mae, n = compute_mae_vs_measurements(pres, measurements)
        assert n == 2
        assert mae == pytest.approx((1.0 + 3.0) / 2)

    def test_mae_without_measurements_is_none(self):
        pres = pd.DataFrame({"N1": [20.0]}, index=[0])
        assert compute_mae_vs_measurements(pres, {}) == (None, 0)

    def test_mae_averages_the_same_hour_of_several_days(self):
        pres = pd.DataFrame({"N1": [10.0, 99.0, 14.0]}, index=[3600, 7200, 3600 + 86400])
        mae, n = compute_mae_vs_measurements(pres, {("N1", 1): 12.0})
        assert n == 1 and mae == pytest.approx(0.0)


class TestValidationAgainstMeasurements:
    @pytest.fixture
    def cerete_network(self, db):
        mid = db.execute(text("SELECT id FROM networks WHERE code='cerete'")).scalar()
        # "Measurement" sources of the validation: telemetry and field (Week 2)
        db.execute(text("DELETE FROM telemetry_averages WHERE network_id = :m"), {"m": mid})
        db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
        db.commit()
        yield mid
        db.rollback()
        # "Measurement" sources of the validation: telemetry and field (Week 2)
        db.execute(text("DELETE FROM telemetry_averages WHERE network_id = :m"), {"m": mid})
        db.execute(text("DELETE FROM field_measurements WHERE network_id = :m"), {"m": mid})
        db.execute(
            text("""
            DELETE FROM calibrations WHERE network_id = :m AND period_year = 1999
        """),
            {"m": mid},
        )
        db.commit()

    def _insert_measurement(self, db, mid, node, local_hour, value):
        bogota = timezone(timedelta(hours=-5))
        today = datetime.now(bogota).replace(minute=0, second=0, microsecond=0)
        ini = (today - timedelta(days=1)).replace(hour=local_hour)
        db.execute(
            text("""
            INSERT INTO telemetry_averages
                (network_id, node_id, window_start, window_end, sensor_type,
                 mean_value, min_value, max_value, samples)
            VALUES (:m, :n, :i, :f, 'presion', :v, :v, :v, 1)
        """),
            {"m": mid, "n": node, "i": ini, "f": ini + timedelta(minutes=5), "v": value},
        )
        db.commit()

    def _validate(self, db, mid, is_active, candidate):
        cal_id = db.execute(
            text("""
            INSERT INTO calibrations (network_id, period_month, period_year, status)
            VALUES (:m, 1, 1999, 'ejecutando') RETURNING id
        """),
            {"m": mid},
        ).scalar()
        db.commit()
        wn = wntr.network.WaterNetworkModel(candidate)
        return _validate_and_save(
            db=db,
            calibration_id=cal_id,
            wn=wn,
            adjustments=[],
            active_path=is_active,
            candidate_path=candidate,
            network_id=mid,
        )

    def test_without_measurements_it_is_not_validated(self, db, cerete_network, inp_copy):
        path, candidate = inp_copy
        shutil.copy2(path, candidate)
        res = self._validate(db, cerete_network, path, candidate)
        assert res["estado"] == STATUS_BILLING_ONLY
        assert res["advertencia"]
        assert res["mae_despues"] is None
        saved = db.execute(
            text("SELECT status AS estado FROM calibrations WHERE id = :i"), {"i": res["calibracion_id"]}
        ).scalar()
        assert saved == STATUS_BILLING_ONLY

    def test_consistent_measurements_stay_pending_approval(self, db, cerete_network, inp_copy):
        path, candidate = inp_copy
        shutil.copy2(path, candidate)
        node, _ = _junction_with_demand(path)
        pres = _simulate_pressures(wntr.network.WaterNetworkModel(path))
        self._insert_measurement(db, cerete_network, node, 7, float(pres.loc[7 * 3600, node]) + 0.5)
        res = self._validate(db, cerete_network, path, candidate)
        assert res["estado"] == "pendiente_aprobacion"
        assert res["requiere_aprobacion"] is True
        assert res["mae_despues"] == pytest.approx(0.5, abs=0.01)
        assert res["pares_validados"] == 1

    def test_far_measurements_reject_the_candidate_without_touching_the_active_model(
        self, db, cerete_network, inp_copy
    ):
        path, candidate = inp_copy
        node, base_lps = _junction_with_demand(path)
        original = open(path, "rb").read()
        _adjust_wntr_model(path, {node: base_lps * 3}, candidate)
        pres = _simulate_pressures(wntr.network.WaterNetworkModel(path))
        # The measurement matches the ACTIVE model: the candidate makes the fit worse
        self._insert_measurement(db, cerete_network, node, 7, float(pres.loc[7 * 3600, node]))
        res = self._validate(db, cerete_network, path, candidate)
        assert res["estado"] == "pechoso"
        assert res["requiere_aprobacion"] is False
        assert open(path, "rb").read() == original, "El modelo activo no debe cambiar"
