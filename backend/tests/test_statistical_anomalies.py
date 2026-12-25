from app.analytics import detect_anomalies
from app.analytics.statistical_anomalies import (
    detect_altitude_drop_events,
    detect_statistical_outliers,
)


def test_detects_abrupt_altitude_drop():
    telemetry = [
        {"t": 0, "alt_m": 80},
        {"t": 1, "alt_m": 78},
        {"t": 2, "alt_m": 20},   # 58 m in 1s -> way past the 8 m/s rate threshold
        {"t": 3, "alt_m": 18},
    ]
    events = detect_altitude_drop_events(telemetry)
    assert len(events) == 1
    assert events[0]["field"] == "alt_m_drop_rate"
    assert events[0]["level"] == "critical"
    assert events[0]["t"] == 2


def test_no_drop_event_for_gentle_descent():
    telemetry = [{"t": i, "alt_m": 100 - i} for i in range(5)]  # 1 m/s descent
    assert detect_altitude_drop_events(telemetry) == []


def test_statistical_outlier_flags_single_spike_in_otherwise_stable_flight():
    telemetry = [{"t": i, "alt_m": 50, "speed_ms": 5, "rc_signal": 90, "batt_pct": 80} for i in range(10)]
    telemetry[5]["alt_m"] = 400  # one wildly anomalous sample
    events = detect_statistical_outliers(telemetry)
    flagged_times = {e["t"] for e in events if e["field"] == "alt_m_outlier"}
    assert 5 in flagged_times


def test_statistical_outlier_needs_minimum_sample_count():
    telemetry = [{"t": i, "alt_m": 50 + i * 100} for i in range(3)]
    assert detect_statistical_outliers(telemetry) == []


def test_no_false_positives_on_near_linear_climb_with_float_noise():
    """A steady climb whose per-sample delta alternates by float-rounding
    noise (e.g. 1.6/1.7m, as real unit-converted telemetry does) must not
    flag every sample: MAD on such deltas can collapse to ~1e-14 rather
    than exactly 0, which would otherwise blow up trivial jitter into huge
    z-scores (see statistical_anomalies.py's _modified_z_scores docstring)."""
    alts = []
    alt = 20.0
    for i in range(40):
        alt += 1.7 if i % 3 else 1.6
        alts.append(alt)
    telemetry = [{"t": i, "alt_m": a, "speed_ms": 5, "rc_signal": 90, "batt_pct": 80} for i, a in enumerate(alts)]
    events = detect_statistical_outliers(telemetry)
    assert [e for e in events if e["field"] == "alt_m_outlier"] == []


def test_no_false_positives_on_hover_sensor_jitter():
    """A mostly-hovering flight (near-zero delta) with a few samples of
    ordinary sensor jitter should not be flagged: the jitter is
    statistically unusual against a flat baseline but operationally
    negligible, so it must also clear MIN_DELTA_MAGNITUDE."""
    telemetry = [{"t": i, "alt_m": 47.78, "speed_ms": 0.0, "rc_signal": 85, "batt_pct": 80} for i in range(30)]
    for i in (5, 11, 18, 24):
        telemetry[i]["alt_m"] += 0.2  # realistic barometric/GPS hover noise
    events = detect_statistical_outliers(telemetry)
    assert [e for e in events if e["field"] == "alt_m_outlier"] == []


def test_statistical_outlier_still_flags_large_delta_during_hover():
    """A genuine abrupt altitude change during an otherwise flat hover must
    still be flagged — the magnitude floor only filters out noise-scale
    deltas, not real ones."""
    telemetry = [{"t": i, "alt_m": 47.78, "speed_ms": 0.0, "rc_signal": 85, "batt_pct": 80} for i in range(20)]
    telemetry[10]["alt_m"] = 35.0  # a real ~13m single-sample drop
    events = detect_statistical_outliers(telemetry)
    flagged_times = {e["t"] for e in events if e["field"] == "alt_m_outlier"}
    assert 10 in flagged_times


def test_detect_anomalies_default_behaviour_is_unchanged():
    """include_statistical defaults to False, so this must match the
    pre-existing rule-based-only output exactly (characterisation test)."""
    telemetry = [{"t": 0, "alt_m": 120, "speed_ms": 25, "batt_pct": 10, "temp_c": 45, "rc_signal": 40}]
    assert detect_anomalies(telemetry) == detect_anomalies(telemetry, include_statistical=False)
    events = detect_anomalies(telemetry)
    assert all("_outlier" not in e["field"] and "_drop_rate" not in e["field"] for e in events)


def test_detect_anomalies_with_statistical_merges_and_sorts_by_time():
    telemetry = [{"t": i, "alt_m": 50, "speed_ms": 5, "batt_pct": 80, "temp_c": 25, "rc_signal": 90} for i in range(8)]
    telemetry[0]["alt_m"] = 90   # drop from here
    telemetry[1]["alt_m"] = 10   # abrupt drop between t=0 and t=1
    events = detect_anomalies(telemetry, include_statistical=True)
    assert any(e["field"] == "alt_m_drop_rate" for e in events)
    times = [e["t"] for e in events]
    assert times == sorted(times)
