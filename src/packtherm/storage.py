"""Stationary storage duties (v0.8.1): peak shaving and daily cycling, as segment duties.

Peak shaving is shaped after the three peak-shaving cycles of the US DOE energy-storage
performance protocol [PNNL-22010 Rev. 2 / SAND2016-3078 R, April 2016, section 5.3.1]: a
discharge window of 6, 4 or 2 hours (cycles A, B and C) starting at 13:00, 14:00 or 15:00,
held for the whole window, and a recharge over 12 hours, with rests between. It is built from
that description, not from the protocol's data, and simplified:

- constant current, not constant power (close on LFP's flat voltage; within a few per cent on
  NMC over the middle of its window), sized so the window crosses the SOC window exactly;
- one discharge a day (the protocol splits it with a standby);
- ASSUMPTION: the recharge runs overnight, 20:00 to 08:00, and the day starts at 08:00, full.

Several days are run back to back so the stack settles into its daily rhythm; the study's
peak and spread are the worst over all of them, which is the last day once it has settled.
"""

from __future__ import annotations

from .design import DutyCycle

HOUR = 3600.0
# Cycle: (discharge window, h; its start, hour of the day). The protocol's A, B and C.
PEAK_SHAVING = {"A": (6.0, 13.0), "B": (4.0, 14.0), "C": (2.0, 15.0)}
DAY_START_H = 8.0  # ASSUMPTION: the day starts at 08:00, full, after the overnight recharge
RECHARGE_START_H = 20.0  # ASSUMPTION: the recharge runs 20:00 to 08:00
RECHARGE_H = 12.0  # the protocol's 12-hour charge window


def peak_shaving_steps(cycle: str, soc_window: float) -> list[tuple[float, float]]:
    """One day of peak shaving, from 08:00: (duration_s, C-rate) steps, discharge positive."""
    hours, start = PEAK_SHAVING[cycle]
    rest_before = start - DAY_START_H
    rest_after = RECHARGE_START_H - start - hours
    return [
        (rest_before * HOUR, 0.0),
        (hours * HOUR, soc_window / hours),
        (rest_after * HOUR, 0.0),
        (RECHARGE_H * HOUR, -soc_window / RECHARGE_H),
    ]


def daily_steps(c_rate: float, cycles_per_day: int, soc_window: float) -> list[tuple[float, float]]:
    """One day of plain cycling: per cycle, a discharge across the SOC window at c_rate, a rest, a
    charge back at c_rate and a rest, the two rests sharing what the day leaves equally."""
    period = 24.0 / cycles_per_day
    move = soc_window / c_rate  # h, each way
    rest = (period - 2 * move) / 2
    if rest < 0:
        raise ValueError(
            f"{cycles_per_day} cycle(s) a day at {c_rate:g}C across {soc_window:.0%} take "
            f"{2 * move * cycles_per_day:.1f} h, more than a day: lower the rate or the cycles"
        )
    one = [(move * HOUR, c_rate), (rest * HOUR, 0.0), (move * HOUR, -c_rate), (rest * HOUR, 0.0)]
    return [s for _ in range(cycles_per_day) for s in one if s[0] > 0]


def peak_shaving_duty(cycle: str = "A", days: int = 3, soc_limits=(0.0, 1.0), rest_after_s: float = 0.0):
    """Peak shaving after the DOE protocol's cycle A, B or C, for ``days`` days, starting full."""
    window = soc_limits[1] - soc_limits[0]
    hours, start = PEAK_SHAVING[cycle]
    return DutyCycle(
        f"peak shaving {cycle} ({hours:g} h from {start:02.0f}:00) x{days} days",
        steps=tuple(peak_shaving_steps(cycle, window) * days),
        soc0=soc_limits[1],
        soc_limits=tuple(soc_limits),
        rest_after_s=rest_after_s,
    )


def daily_duty(
    c_rate: float = 0.5, cycles_per_day: int = 1, days: int = 3, soc_limits=(0.0, 1.0), rest_after_s: float = 0.0
):
    """Plain daily cycling at ``c_rate``, ``cycles_per_day`` times a day, for ``days`` days, starting full."""
    window = soc_limits[1] - soc_limits[0]
    return DutyCycle(
        f"daily cycling {c_rate:g}C x{cycles_per_day}/day x{days} days",
        steps=tuple(daily_steps(c_rate, cycles_per_day, window) * days),
        soc0=soc_limits[1],
        soc_limits=tuple(soc_limits),
        rest_after_s=rest_after_s,
    )
