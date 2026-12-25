"""
Parrot flight-log CSV parser.

DroneVault's objectives (see project report, Forensics Platform Objectives)
call for Parrot support alongside DJI and Litchi, but only DJI and Litchi
were implemented. This module closes that gap.

Parrot consumer drones (Anafi, Bebop 2, Disco) expose flight telemetry
through the FreeFlight 6 app's CSV export and through the open-source
`olympe`/`pdraw` telemetry stream, both of which use a flatter column
set than DJI/Litchi:

  timestamp (ISO-8601 or UTC epoch ms), latitude, longitude,
  altitude (m, above takeoff), ground_speed (m/s),
  battery_percent, distance_to_home (m), gps_satellite_count,
  wifi_rssi (dBm, used here as the RC/link-signal proxy),
  flying_state (one of: landed, takingoff, hovering, flying, landing)

As with the DJI parser, column lookup is case-insensitive and tolerant of
minor header variations (e.g. "battery_percentage" vs "battery_percent").
No official binary Parrot log format is reverse-engineered here (Parrot's
raw .bin logs are a vendor-undocumented, encrypted-on-later-firmware
format); this parser targets the documented, user-exportable CSV instead
so pilots and researchers can obtain normalized telemetry without
reverse-engineering effort of the kind the DJI parser requires.
"""

import io
import csv
from datetime import datetime
from typing import IO

from app.parsers.common import (
    ParsedFlight, ParsedGpsPoint, ParsedTelemetrySample, auto_tag,
    haversine_km as _haversine,
)


def _find_col(headers: list[str], *candidates: str) -> str | None:
    for c in candidates:
        for h in headers:
            if c.lower() in h.lower().replace(" ", "_"):
                return h
    return None


def _parse_timestamp(raw: str) -> datetime:
    raw = (raw or "").strip()
    if not raw:
        return datetime.utcnow()
    # Epoch milliseconds (FreeFlight 6 export uses this on some firmware)
    if raw.isdigit() and len(raw) >= 12:
        return datetime.utcfromtimestamp(int(raw) / 1000.0)
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return datetime.utcnow()


def is_parrot_csv(headers: list[str]) -> bool:
    """Heuristic sniff used by the upload endpoint to disambiguate Parrot
    exports from Litchi exports — both use the `.csv` extension."""
    joined = " ".join(h.lower() for h in headers)
    parrot_markers = ("flying_state", "wifi_rssi", "distance_to_home", "ground_speed")
    litchi_markers = ("datetime(utc)", "rc_channels", "isphoto", "isvideo")
    return any(m in joined for m in parrot_markers) and not any(m in joined for m in litchi_markers)


def parse_parrot_csv(file: IO[bytes]) -> ParsedFlight:
    """Parse a Parrot (Anafi / Bebop / Disco) FreeFlight-exported CSV log."""
    content = file.read()
    if isinstance(content, bytes):
        content = content.decode("utf-8", errors="replace")

    reader = csv.DictReader(io.StringIO(content))
    headers = reader.fieldnames or []
    rows = list(reader)
    if not rows:
        raise ValueError("Empty Parrot CSV file")

    lat_col   = _find_col(headers, "latitude")
    lon_col   = _find_col(headers, "longitude")
    alt_col   = _find_col(headers, "altitude")
    speed_col = _find_col(headers, "ground_speed", "speed")
    batt_col  = _find_col(headers, "battery_percent", "battery_percentage", "battery")
    dist_col  = _find_col(headers, "distance_to_home", "distance")
    sat_col   = _find_col(headers, "gps_satellite_count", "satellite", "satellites")
    rssi_col  = _find_col(headers, "wifi_rssi", "rssi", "signal")
    ts_col    = _find_col(headers, "timestamp", "time", "datetime")

    if lat_col is None or lon_col is None:
        raise ValueError("Parrot CSV is missing latitude/longitude columns")

    path: list[ParsedGpsPoint] = []
    telemetry: list[ParsedTelemetrySample] = []
    start_dt: datetime | None = None
    home_lat = home_lon = 0.0
    total_dist = 0.0
    prev_lat = prev_lon = None

    for row in rows:
        try:
            lat = float(row.get(lat_col, 0) or 0)
            lon = float(row.get(lon_col, 0) or 0)
            alt = float(row.get(alt_col, 0) or 0) if alt_col else 0.0
            speed = float(row.get(speed_col, 0) or 0) if speed_col else 0.0
            batt = float(row.get(batt_col, 100) or 100) if batt_col else 100.0
            dist_home = float(row.get(dist_col, 0) or 0) if dist_col else 0.0
            satellites = float(row.get(sat_col, 0) or 0) if sat_col else 0.0
            # wifi_rssi is a negative dBm value (e.g. -62); map onto the
            # same 0-100 "signal quality" scale the other parsers use.
            rssi_raw = float(row.get(rssi_col, -100) or -100) if rssi_col else -60.0
            rc_signal = max(0.0, min(100.0, (rssi_raw + 100) * (100 / 70)))

            dt = _parse_timestamp(row.get(ts_col, "")) if ts_col else datetime.utcnow()
            if start_dt is None:
                start_dt = dt
                home_lat, home_lon = lat, lon

            t_sec = int((dt - start_dt).total_seconds())

            if prev_lat is not None:
                total_dist += _haversine(prev_lat, prev_lon, lat, lon)
            prev_lat, prev_lon = lat, lon

            path.append(ParsedGpsPoint(lat=lat, lon=lon, alt=alt, t=t_sec))
            telemetry.append(ParsedTelemetrySample(
                t=t_sec, alt_m=alt, speed_ms=speed, batt_pct=batt,
                rc_signal=rc_signal, video_signal=rc_signal,
                gps_signal=min(100.0, satellites * 10), heading_deg=0.0,
                dist_home_m=dist_home or _haversine(home_lat, home_lon, lat, lon) * 1000,
                temp_c=28.0,
            ))
        except (ValueError, TypeError):
            continue

    if not path:
        raise ValueError("No valid GPS data found in Parrot CSV")

    duration = path[-1].t
    flight = ParsedFlight(
        source="PARROT",
        drone_model="PARROT UNKNOWN",
        battery_serial="BT-PARROT-UNKNOWN",
        date=start_dt or datetime.utcnow(),
        duration_sec=duration,
        distance_km=round(total_dist, 2),
        max_alt_m=round(max(p.alt for p in path), 1),
        max_speed_ms=round(max(s.speed_ms for s in telemetry), 1),
        batt_start_pct=int(telemetry[0].batt_pct) if telemetry else 100,
        batt_end_pct=int(telemetry[-1].batt_pct) if telemetry else 0,
        home_lat=home_lat,
        home_lon=home_lon,
        path=path,
        telemetry=telemetry,
    )
    flight.tags = [{"label": "PARROT", "kind": "ok"}, *auto_tag(flight)]
    return flight
