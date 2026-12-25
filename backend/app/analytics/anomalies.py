"""
Simple rule-based anomaly detector.
Flags any telemetry sample that exceeds configurable thresholds.
"""

from typing import Any

from app.analytics.statistical_anomalies import (
    detect_altitude_drop_events,
    detect_statistical_outliers,
)

THRESHOLDS = {
    "alt_m":      {"warn": 100,  "critical": 150},
    "speed_ms":   {"warn": 15,   "critical": 20},
    "batt_pct":   {"warn": 25,   "critical": 15},   # lower is worse
    "temp_c":     {"warn": 40,   "critical": 50},
    "rc_signal":  {"warn": 50,   "critical": 30},   # lower is worse
}

# field, default value, lower_is_worse, value format, critical msg, warn msg
_RULES = [
    ("alt_m",     0,   False, "{:.0f}m",   "Critical altitude",  "High altitude"),
    ("speed_ms",  0,   False, "{:.1f}m/s", "Critical speed",     "High speed"),
    ("batt_pct",  100, True,  "{:.0f}%",   "Critical battery",   "Low battery"),
    ("temp_c",    0,   False, "{:.0f}°C",  "Critical temp",      "High temp"),
    ("rc_signal", 100, True,  "{:.0f}%",   "Critical RC signal", "Weak RC signal"),
]

DEDUP_WINDOW_SEC = 30


def _breaches(value: float, limit: float, lower_is_worse: bool) -> bool:
    return value <= limit if lower_is_worse else value >= limit


def detect_anomalies(
    telemetry: list[dict[str, Any]],
    thresholds: dict[str, dict[str, float]] | None = None,
    include_statistical: bool = False,
) -> list[dict]:
    """Return a list of anomaly events found in telemetry samples.

    ``thresholds`` optionally overrides entries of ``THRESHOLDS`` per field.

    ``include_statistical`` (default False, so existing callers/behaviour are
    unchanged) additionally runs the rate-of-change altitude-drop detector and
    the robust statistical-outlier detector from statistical_anomalies.py,
    merging their events in with the rule-based ones.
    """
    limits = {**THRESHOLDS, **(thresholds or {})}
    events = []

    for sample in telemetry:
        t = sample.get("t", 0)
        for field, default, lower_is_worse, fmt, crit_msg, warn_msg in _RULES:
            value = sample.get(field, default)
            lim = limits[field]
            if _breaches(value, lim["critical"], lower_is_worse):
                level, msg = "critical", crit_msg
            elif _breaches(value, lim["warn"], lower_is_worse):
                level, msg = "warn", warn_msg
            else:
                continue
            events.append({
                "t": t, "field": field, "value": value, "level": level,
                "msg": f"{msg} {fmt.format(value)}",
            })

    # Deduplicate consecutive same-field events (keep first occurrence per 30s window)
    seen: dict[str, int] = {}
    deduped = []
    for ev in events:
        last = seen.get(ev["field"], -999)
        if ev["t"] - last >= DEDUP_WINDOW_SEC:
            deduped.append(ev)
            seen[ev["field"]] = ev["t"]

    if include_statistical:
        deduped.extend(detect_altitude_drop_events(telemetry))
        deduped.extend(detect_statistical_outliers(telemetry))
        deduped.sort(key=lambda e: e["t"])

    return deduped
