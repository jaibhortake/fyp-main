from types import SimpleNamespace

from app.analytics import compute_battery_health, detect_anomalies


def test_no_anomalies_for_normal_sample():
    sample = {"t": 0, "alt_m": 50, "speed_ms": 5, "batt_pct": 80, "temp_c": 25, "rc_signal": 90}
    assert detect_anomalies([sample]) == []


def test_warn_and_critical_levels_and_messages():
    events = detect_anomalies([
        {"t": 0, "alt_m": 120, "speed_ms": 25, "batt_pct": 10, "temp_c": 45, "rc_signal": 40},
    ])
    by_field = {e["field"]: e for e in events}
    assert by_field["alt_m"]["level"] == "warn"
    assert by_field["alt_m"]["msg"] == "High altitude 120m"
    assert by_field["speed_ms"]["level"] == "critical"
    assert by_field["speed_ms"]["msg"] == "Critical speed 25.0m/s"
    assert by_field["batt_pct"]["msg"] == "Critical battery 10%"
    assert by_field["temp_c"]["msg"] == "High temp 45°C"
    assert by_field["rc_signal"]["msg"] == "Weak RC signal 40%"
    assert [e["field"] for e in events] == ["alt_m", "speed_ms", "batt_pct", "temp_c", "rc_signal"]


def test_missing_fields_use_safe_defaults():
    assert detect_anomalies([{"t": 0}]) == []


def test_deduplicates_within_30_seconds():
    tel = [{"t": t, "alt_m": 200} for t in range(0, 61, 10)]
    assert [e["t"] for e in detect_anomalies(tel)] == [0, 30, 60]


def test_custom_thresholds():
    events = detect_anomalies([{"t": 0, "alt_m": 60}], thresholds={"alt_m": {"warn": 50, "critical": 80}})
    assert events[0]["level"] == "warn"


def test_battery_health_model():
    flights = [SimpleNamespace(battery_serial="B1", batt_end_pct=10) for _ in range(10)]
    flights.append(SimpleNamespace(battery_serial=None, batt_end_pct=50))
    res = {r["serial"]: r for r in compute_battery_health(flights)}
    assert res["B1"]["cycle_count"] == 10
    assert res["B1"]["health_pct"] == round(100 - 10 * 0.1 - 10 * 0.5, 1)
    assert res["UNKNOWN"]["avg_end_pct"] == 50
