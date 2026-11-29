"""Time constants on a trend with temperature (v0.6.19.1)."""

import math
from types import SimpleNamespace

import pytest

from packtherm.fitting.circuit import CircuitModel, _tau_trend


def _fits(rows):
    return [SimpleNamespace(T_C=T, values=v) for T, v in rows]


def test_an_arrhenius_trend_through_the_free_values_and_none_through_limits():
    model = CircuitModel()
    lo_m, hi_m = next((p.lo, p.hi) for p in model.params if p.name == "tau_m")
    Ea = 20e3  # J/mol: 0 degC stays inside the limits, -20 degC goes past them
    tm = lambda T_C: 30.0 * math.exp(Ea / 8.314 * (1 / (T_C + 273.15) - 1 / 298.15))
    rows = [(T, {"tau_m": tm(T), "tau_d": 2000.0}) for T in (40, 25, 10)]
    rows.append((-20, {"tau_m": hi_m, "tau_d": 10000.0}))  # both on a limit: left out of the trends
    trend, note = _tau_trend(_fits(rows), model)
    assert trend(298.15)["tau_m"] == pytest.approx(30.0, rel=1e-6)
    assert trend(273.15)["tau_m"] == pytest.approx(tm(0.0), rel=1e-6)  # between the fitted ones
    assert trend(253.15)["tau_m"] == pytest.approx(min(tm(-20.0), hi_m))  # beyond them, kept in bounds
    assert trend(253.15)["tau_d"] == pytest.approx(2000.0)  # flat through equal values
    assert "20 kJ/mol" in note and "from 3 of 4" in note
    assert lo_m < trend(313.15)["tau_m"] < hi_m


def test_a_time_constant_on_its_limits_everywhere_stays_free():
    model = CircuitModel()
    hi_d = next(p.hi for p in model.params if p.name == "tau_d")
    trend, note = _tau_trend(_fits([(25, {"tau_m": 30.0, "tau_d": hi_d}), (0, {"tau_m": 60.0, "tau_d": hi_d})]), model)
    assert set(trend(280.0)) == {"tau_m"}
    assert "tau_d free" in note
