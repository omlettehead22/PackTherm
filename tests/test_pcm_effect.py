"""Each PCM design is compared with the same cooling and gap filled with air (v0.6.21)."""

import math

import numpy as np
import pandas as pd

from packtherm.module_design import pcm_effect


def _row(design, filler, topology="air", flow=0.3, gap=2.0, T=40.0, mass=10.0, rec=30.0, aux=1.0):
    return {
        "design": design,
        "filler": filler,
        "topology": topology,
        "chilled": False,
        "flow_g_s_per_cell": flow,
        "inlet_C": 25.0,
        "gap_mm": gap,
        "T_peak_C": T,
        "mass_overhead_g": mass,
        "recovery_min": rec,
        "aux_energy_pct": aux,
    }


def test_pcm_design_minus_its_air_twin():
    t = pcm_effect(
        pd.DataFrame(
            [
                _row("air 0.3, air", "none"),
                _row("air 0.3, RT31", "RT31", T=36.5, mass=14.0, rec=55.0, aux=1.4),
                _row("air 0.6, RT31", "RT31", flow=0.6, T=35.0),  # no air twin at 0.6 g/s
                _row("sealed, RT31", "RT31", topology="none", flow=np.nan, T=44.0),
                _row("sealed, air", "none", topology="none", flow=np.nan, T=48.0),
            ]
        )
    )
    pcm = t.iloc[1]
    assert pcm.pcm_twin == "air 0.3, air"
    assert math.isclose(pcm.pcm_dT_peak_K, -3.5)
    assert math.isclose(pcm.pcm_dmass_g, 4.0)
    assert math.isclose(pcm.pcm_drecovery_min, 25.0)
    assert math.isclose(pcm.pcm_daux_pct, 0.4)
    assert t.iloc[2].pcm_twin == "" and np.isnan(t.iloc[2].pcm_dT_peak_K)
    # NaN flows (no cooling) still pair up.
    assert t.iloc[3].pcm_twin == "sealed, air" and math.isclose(t.iloc[3].pcm_dT_peak_K, -4.0)
    assert np.isnan(t.iloc[0].pcm_dT_peak_K)  # air designs are not compared


def test_melted_at_restart():
    from packtherm.module_design import pcm_melted_at_restart

    t_load = np.arange(0, 1000, 10.0)
    I = np.where((t_load < 200) | (t_load >= 500), 5.0, 0.0)  # a 300 s rest, then current again
    t = np.array([0.0, 200.0, 500.0, 1000.0])
    assert math.isclose(pcm_melted_at_restart(t_load, I, t, np.array([0, 1.0, 0.4, 1.0])), 0.4)
    assert np.isnan(pcm_melted_at_restart(t_load, np.full_like(t_load, 5.0), t, np.zeros(4)))  # no rest
