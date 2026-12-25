import csv
import io

import pytest

from app.parsers import parse_dji_txt, parse_litchi_csv, parse_parrot_csv, is_parrot_csv
from app.parsers.common import haversine_km
from tests.conftest import SAMPLES

# Expected values recorded from the parsers before refactoring (characterisation tests).
LITCHI_CASES = [
    ("demo_flight.csv", 597, 9.11, 120.0, 200, ["LITCHI"]),
    ("demo_flight_2_spiral_eiffel.csv", 179, 3.36, 318.3, 180, ["LITCHI", "NIGHT", "HIGH ALT"]),
    ("demo_flight_5_random_goldengate.csv", 299, 16.04, 74.0, 300, ["LITCHI", "NIGHT", "HI-SPD"]),
    ("dji_csv.csv", 13, 0.0, 50.2, 123, ["LITCHI"]),
]


@pytest.mark.parametrize("name,duration,dist,max_alt,points,tags", LITCHI_CASES)
def test_litchi_parser_on_samples(name, duration, dist, max_alt, points, tags):
    with open(SAMPLES / name, "rb") as f:
        p = parse_litchi_csv(f)
    assert p.source == "LITCHI"
    assert p.duration_sec == duration
    assert round(p.distance_km, 2) == dist
    assert p.max_alt_m == max_alt
    assert len(p.path) == points
    assert (p.batt_start_pct, p.batt_end_pct) == (100, 80)
    assert [t["label"] for t in p.tags] == tags


def test_dji_parser_on_sample():
    with open(SAMPLES / "demo_flight_1_statue_of_liberty.csv", "rb") as f:
        p = parse_dji_txt(f)
    assert p.source == "DJI"
    assert p.duration_sec == 179
    assert round(p.distance_km, 2) == 0.94
    assert len(p.path) == 180


def test_dji_parser_rejects_file_without_gps():
    with open(SAMPLES / "dji_csv.csv", "rb") as f, pytest.raises(ValueError):
        parse_dji_txt(f)


def test_haversine_known_distance():
    # Paris -> London is roughly 344 km
    assert haversine_km(48.8566, 2.3522, 51.5074, -0.1278) == pytest.approx(343.5, abs=1.5)
    assert haversine_km(10, 10, 10, 10) == 0


def test_parrot_parser_on_sample():
    with open(SAMPLES / "parrot_anafi_demo.csv", "rb") as f:
        p = parse_parrot_csv(f)
    assert p.source == "PARROT"
    assert p.duration_sec == 59
    assert len(p.path) == 60
    assert p.batt_start_pct == 99
    assert p.batt_end_pct < p.batt_start_pct
    assert p.tags[0]["label"] == "PARROT"


def test_parrot_parser_rejects_file_without_coordinates():
    bad_csv = b"timestamp,altitude,battery_percent\n2023-01-01T00:00:00Z,10,90\n"
    with pytest.raises(ValueError):
        parse_parrot_csv(io.BytesIO(bad_csv))


def test_is_parrot_csv_sniff_distinguishes_from_litchi():
    with open(SAMPLES / "parrot_anafi_demo.csv") as f:
        parrot_headers = next(csv.reader(f))
    with open(SAMPLES / "demo_flight.csv") as f:
        litchi_headers = next(csv.reader(f))
    assert is_parrot_csv(parrot_headers) is True
    assert is_parrot_csv(litchi_headers) is False
