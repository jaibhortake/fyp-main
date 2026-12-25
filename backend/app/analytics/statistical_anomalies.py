"""
Statistical and rate-of-change anomaly detection.

The original rule-based detector (anomalies.py) only flags a sample when a
single field crosses a *fixed* absolute threshold (e.g. altitude >= 150m).
That misses two classes of event the project report's own methodology
section (8A / Analytics Engine) describes but the shipped code never
implemented:

  1. Abrupt altitude drops — a rate-of-change anomaly, not a threshold
     one: a drone falling from 80m to 20m in two seconds is dangerous even
     though neither altitude value alone breaches a "high altitude" rule.
  2. Statistically unusual behaviour relative to *that specific flight* —
     a fixed battery/RSSI threshold can't tell a genuinely abnormal voltage
     sag from a drone whose battery/radio is simply weaker by design.

This module adds both using the modified z-score (median + MAD), which is
the standard robust-outlier method recommended over mean/std-dev for noisy,
non-Gaussian sensor streams (Iglewicz & Hoaglin, "How to Detect and Handle
Outliers", ASQC Press, 1993) — the same robust-statistics approach the
project's literature review (Al-Kaff et al., 2018) cites as practical for
post-flight review. It is purely additive: `detect_anomalies` in
anomalies.py keeps its exact previous behaviour unless a caller explicitly
opts in via `include_statistical=True`.
"""

import math
from statistics import median
from typing import Any

# Rate-of-change thresholds (not single-value thresholds)
ALTITUDE_DROP_RATE_M_PER_S = 8.0    # >8 m/s descent sustained over 1 sample step
MIN_SAMPLES_FOR_STATS = 6           # need enough points for MAD to be meaningful
MODIFIED_Z_THRESHOLD = 3.5          # Iglewicz & Hoaglin's recommended cutoff

STAT_FIELDS = ("alt_m", "speed_ms", "rc_signal", "batt_pct")

# A delta must clear this floor, in addition to the z-score threshold, to be
# reported. Needed because a modified z-score has no notion of practical
# magnitude: during a hover (or any near-constant stretch) the typical delta
# is ~0, so even harmless sensor jitter (e.g. +/-0.2m of barometric noise
# while holding altitude) is "statistically extreme" relative to that flat
# baseline and would otherwise be flagged as an anomaly. These floors are set
# just above normal consumer-drone sensor noise for each field, so a flagged
# event is both statistically unusual *and* large enough to matter.
MIN_DELTA_MAGNITUDE = {
    "alt_m": 0.5,       # metres; GPS/barometric hover noise is well under this
    "speed_ms": 0.3,    # m/s; GPS speed jitter at a standstill is well under this
    "rc_signal": 3.0,   # percent; link-quality readouts jitter by 1-2% normally
    "batt_pct": 0.3,    # percent; a real single-sample drain step exceeds this
}


def _mad(values: list[float], med: float) -> float:
    deviations = [abs(v - med) for v in values]
    return median(deviations) if deviations else 0.0


def _modified_z_scores(values: list[float]) -> list[float]:
    """Iglewicz & Hoaglin modified z-score: 0.6745 * (x - median) / MAD.

    When the majority of samples are identical (common for a steady-state
    flight parameter), MAD collapses to 0 and the ratio is undefined. The
    paper's own recommendation for that case is to fall back to the mean
    absolute deviation from the median instead of MAD, which still lets a
    genuine single-sample spike surface instead of either dividing by zero
    or silently suppressing every score to 0.

    An exact `mad == 0` check isn't enough in practice: a near-perfectly
    linear climb (e.g. a steady ascent logged in 1-decimal metres) produces
    deltas that are constant up to floating-point rounding, so MAD comes
    out as noise like 1.4e-14 rather than a clean 0 — still "no real
    variation", but large enough to slip past an exact-equality guard and
    then divide by a near-zero number, exploding trivial 0.1-unit float
    jitter into huge z-scores. `math.isclose` with a small absolute
    tolerance catches that case the same way as a true zero.
    """
    if not values:
        return []
    med = median(values)
    mad = _mad(values, med)
    if math.isclose(mad, 0.0, abs_tol=1e-9):
        deviations = [abs(v - med) for v in values]
        mean_ad = sum(deviations) / len(deviations)
        if mean_ad == 0:
            return [0.0 for _ in values]
        return [(v - med) / (1.253314 * mean_ad) for v in values]
    return [0.6745 * (v - med) / mad for v in values]


def detect_altitude_drop_events(telemetry: list[dict[str, Any]]) -> list[dict]:
    """Flag consecutive samples where altitude falls faster than
    ALTITUDE_DROP_RATE_M_PER_S, inferring dt from the 't' field."""
    events = []
    for prev, cur in zip(telemetry, telemetry[1:]):
        dt = cur.get("t", 0) - prev.get("t", 0)
        if dt <= 0:
            continue
        drop = prev.get("alt_m", 0) - cur.get("alt_m", 0)
        rate = drop / dt
        if rate >= ALTITUDE_DROP_RATE_M_PER_S:
            events.append({
                "t": cur.get("t", 0),
                "field": "alt_m_drop_rate",
                "value": round(rate, 1),
                "level": "critical" if rate >= ALTITUDE_DROP_RATE_M_PER_S * 1.5 else "warn",
                "msg": f"Abrupt altitude drop {round(rate, 1)}m/s",
            })
    return events


def detect_statistical_outliers(telemetry: list[dict[str, Any]]) -> list[dict]:
    """Flag samples where a field's *rate of change* (first difference
    between consecutive samples) is a robust statistical outlier within
    this flight, for each field in STAT_FIELDS.

    Scoring the first difference rather than the raw value is deliberate:
    an early version of this detector scored raw values directly and, on
    real sample flight logs, flagged an entire normal climb-out phase as
    "anomalous altitude" purely because a steady climb from 0m to 100m is
    far from the flight's median altitude — a false-positive flood on
    completely ordinary flight behaviour. Differencing first removes any
    sustained trend/ramp (a steady climb has a near-constant delta, so its
    z-score stays low) while still surfacing genuine step changes — an
    abrupt, unusual jump or drop relative to how that field normally
    changes sample-to-sample in this specific flight.

    A flagged delta must also clear MIN_DELTA_MAGNITUDE for its field. This
    was added after the same benchmark surfaced a second, distinct case: a
    mostly-hovering flight whose altitude/speed sit dead flat except for a
    few samples of ordinary sensor jitter (~0.1-0.2m). Against a baseline of
    "always zero change", that jitter is a huge modified z-score even though
    it is operationally meaningless — so a delta now has to be both
    statistically unusual *and* big enough to matter before it's reported.
    """
    if len(telemetry) < MIN_SAMPLES_FOR_STATS:
        return []

    events = []
    for field in STAT_FIELDS:
        values = [float(s.get(field, 0)) for s in telemetry]
        deltas = [b - a for a, b in zip(values, values[1:])]
        if len(deltas) < MIN_SAMPLES_FOR_STATS:
            continue
        scores = _modified_z_scores(deltas)
        # scores[i] corresponds to the transition into telemetry[i+1]
        for sample, delta, score in zip(telemetry[1:], deltas, scores):
            if abs(score) >= MODIFIED_Z_THRESHOLD and abs(delta) >= MIN_DELTA_MAGNITUDE[field]:
                direction = "spike" if score > 0 else "drop"
                events.append({
                    "t": sample.get("t", 0),
                    "field": f"{field}_outlier",
                    "value": round(delta, 2),
                    "z_score": round(score, 2),
                    "level": "warn",
                    "msg": f"Statistically unusual {field} {direction} (Δ={round(delta, 2)}, z={round(score, 2)})",
                })
    return sorted(events, key=lambda e: e["t"])
