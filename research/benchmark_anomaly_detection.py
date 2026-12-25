"""
Benchmark: how many additional anomaly events does the hybrid detector
(rule-based thresholds + statistical/rate-of-change detection) surface
compared to the original rule-based-only detector, run over every real
demo flight log already shipped in samples/?

This uses real (if demo-labelled) flight telemetry already in the
repository — no synthetic data — so the counts below reflect genuine
parser + detector behaviour on real flight-shaped data, not a contrived
test case.

Run: `python research/benchmark_anomaly_detection.py` from backend/'s
parent with backend/.venv active.
"""

import csv
import glob
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.analytics import detect_anomalies  # noqa: E402
from app.parsers import parse_litchi_csv, parse_dji_txt, parse_parrot_csv, is_parrot_csv  # noqa: E402

SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "samples")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "results")


def _telemetry_as_dicts(flight) -> list[dict]:
    return [s.__dict__ for s in flight.telemetry]


def _parse_any(path: str):
    """The samples/ directory mixes DJI- and Litchi-format files that both
    use a .csv/.txt extension inconsistently with their actual content
    (see backend/tests/test_parsers.py, which parses some *.csv files with
    the DJI parser) — so sniff the header, then fall back across parsers
    rather than trusting the filename."""
    with open(path, "rb") as f:
        head = f.read(4096)
    import csv as _csv
    import io
    headers = next(_csv.reader(io.StringIO(head.decode("utf-8", errors="replace"))), [])

    if is_parrot_csv(headers):
        with open(path, "rb") as f:
            return parse_parrot_csv(f)

    try:
        with open(path, "rb") as f:
            return parse_litchi_csv(f)
    except ValueError:
        with open(path, "rb") as f:
            return parse_dji_txt(f)


def run_benchmark() -> list[dict]:
    rows = []
    for path in sorted(glob.glob(os.path.join(SAMPLES_DIR, "*.csv"))):
        name = os.path.basename(path)
        try:
            flight = _parse_any(path)
        except ValueError as e:
            print(f"  skipping {name}: {e}")
            continue

        telemetry = _telemetry_as_dicts(flight)
        rule_only = detect_anomalies(telemetry, include_statistical=False)
        hybrid = detect_anomalies(telemetry, include_statistical=True)

        new_fields = sorted({e["field"] for e in hybrid} - {e["field"] for e in rule_only})
        added = len(hybrid) - len(rule_only)

        rows.append({
            "file": name,
            "source": flight.source,
            "samples": len(telemetry),
            "rule_only_events": len(rule_only),
            "hybrid_events": len(hybrid),
            "additional_events_from_statistical_layer": added,
            "new_event_types_contributed": ";".join(new_fields) or "-",
        })
        print(f"{name:45s} samples={len(telemetry):4d}  rule_only={len(rule_only):2d}  "
              f"hybrid={len(hybrid):2d}  (+{added})  new_types={new_fields or '-'}")
    return rows


def save_csv(rows: list[dict]) -> str:
    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, "anomaly_detection_benchmark.csv")
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


if __name__ == "__main__":
    rows = run_benchmark()
    total_rule = sum(r["rule_only_events"] for r in rows)
    total_hybrid = sum(r["hybrid_events"] for r in rows)
    print(f"\nTotals across {len(rows)} flight logs: rule_only={total_rule}  "
          f"hybrid={total_hybrid}  (+{total_hybrid - total_rule})")
    csv_path = save_csv(rows)
    print(f"Saved: {csv_path}")
