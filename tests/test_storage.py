"""Stationary storage duties (v0.8.1)."""

import pytest

from packtherm.storage import PEAK_SHAVING, daily_duty, daily_steps, peak_shaving_duty, peak_shaving_steps
from packtherm.study import StudySpec, parse, validate


@pytest.mark.parametrize("cycle", ["A", "B", "C"])
def test_a_peak_shaving_day(cycle):
    steps = peak_shaving_steps(cycle, 0.9)
    assert sum(d for d, _ in steps) == pytest.approx(24 * 3600)  # one day
    hours, start = PEAK_SHAVING[cycle]
    (rest, _), (dis, c_dis), (_, _), (chg, c_chg) = steps
    assert rest / 3600 == start - 8 and dis / 3600 == hours  # from 08:00; the protocol's window and start
    assert c_dis * dis / 3600 == pytest.approx(0.9) == -c_chg * chg / 3600  # across the window, and back


def test_daily_cycling():
    steps = daily_steps(0.5, 2, 0.8)
    assert sum(d for d, _ in steps) == pytest.approx(24 * 3600)
    assert sum(d * c for d, c in steps) == pytest.approx(0.0)  # back where it started
    assert max(c for _, c in steps) == 0.5 and min(c for _, c in steps) == -0.5
    with pytest.raises(ValueError, match="more than a day"):
        daily_steps(0.05, 2, 0.9)


def test_duties_run_for_their_days_from_full():
    d = peak_shaving_duty("B", days=2, soc_limits=(0.05, 0.95))
    assert d.event_duration() == pytest.approx(48 * 3600) and d.soc0 == 0.95 and d.is_mixed
    assert "peak shaving B" in d.name
    assert daily_duty(0.25, 1, 3).event_duration() == pytest.approx(72 * 3600)


def test_study_files_take_them():
    s = parse("packtherm_study: 1\ncell: LFP280\nduty: {type: peak_shaving, cycle: C, days: 2}\n")
    st = StudySpec(s).build()
    assert st.duty.event_duration() == pytest.approx(48 * 3600)
    # A gentle duty scales the default flows down (v0.8.1), and says so.
    assert any("RMS current" in r for r in st.remarks)
    with pytest.raises(Exception, match="not used by a peak_shaving duty"):
        validate(parse("packtherm_study: 1\ncell: LFP280\nduty: {type: peak_shaving, c_rate: 2}\n"))
    with pytest.raises(Exception, match="more than a day"):
        validate(parse("packtherm_study: 1\ncell: LFP280\nduty: {type: daily, c_rate: 0.05, cycles_per_day: 2}\n"))
    with pytest.raises(Exception, match="cycle"):
        validate(parse("packtherm_study: 1\ncell: LFP280\nduty: {type: peak_shaving, cycle: D}\n"))
