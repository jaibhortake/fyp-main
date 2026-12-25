import re

from tests.conftest import SAMPLES, make_user

SAMPLE = SAMPLES / "demo_flight_1_statue_of_liberty.csv"


def _upload(client, headers, path=SAMPLE):
    with open(path, "rb") as f:
        return client.post(
            "/api/flights/upload", headers=headers, files={"file": (path.name, f, "text/csv")}
        )


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_endpoints_require_auth(client):
    for url in ["/api/flights", "/api/auth/me", "/api/analytics/overview", "/api/analytics/battery-health"]:
        assert client.get(url).status_code == 401
    assert client.get("/api/flights", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_register_login_me(client, auth_headers):
    me = client.get("/api/auth/me", headers=auth_headers).json()
    assert me["username"] == "pilot"


def test_bad_password_rejected(client, auth_headers):
    r = client.post("/api/auth/token", data={"username": "pilot", "password": "wrong"})
    assert r.status_code == 401


def test_duplicate_registration_rejected(client, auth_headers):
    r = client.post(
        "/api/auth/register",
        json={"email": "pilot@example.com", "username": "other", "password": "long-enough"},
    )
    assert r.status_code == 400


def test_registration_validates_password_and_username(client):
    def reg(username, password):
        return client.post("/api/auth/register", json={
            "email": f"{username or 'x'}@example.com", "username": username, "password": password,
        }).status_code

    assert reg("pilot", "short") == 422          # password < 8 chars
    assert reg("ab", "long-enough") == 422       # username < 3 chars
    assert reg("bad name!", "long-enough") == 422
    assert reg("good_name-1.x", "long-enough") == 201


def test_update_notes_and_tags(client, auth_headers):
    fid = _upload(client, auth_headers).json()["id"]
    r = client.patch(f"/api/flights/{fid}", headers=auth_headers, json={"notes": "windy day"})
    assert r.status_code == 200, r.text
    assert r.json()["notes"] == "windy day"
    tags_before = r.json()["tags"]
    assert tags_before  # notes-only update must not wipe tags

    r = client.patch(f"/api/flights/{fid}", headers=auth_headers,
                     json={"tags": [{"label": "SURVEY", "kind": "normal"}]})
    assert r.json()["tags"] == [{"label": "SURVEY", "kind": "normal"}]
    assert r.json()["notes"] == "windy day"
    assert client.get(f"/api/flights/{fid}", headers=auth_headers).json()["notes"] == "windy day"


def test_update_other_users_flight_is_404(client):
    alice = make_user(client, "alice")
    bob = make_user(client, "bob")
    fid = _upload(client, alice).json()["id"]
    r = client.patch(f"/api/flights/{fid}", headers=bob, json={"notes": "hijack"})
    assert r.status_code == 404


def test_duplicate_upload_is_kept_but_flagged(client, auth_headers):
    first = _upload(client, auth_headers).json()
    assert first.get("duplicate_of") is None
    second = _upload(client, auth_headers).json()
    assert second["duplicate_of"] == first["mission_id"]
    assert second["id"] != first["id"]
    assert len(client.get("/api/flights", headers=auth_headers).json()) == 2
    other = _upload(client, auth_headers, SAMPLES / "demo_flight_2_eiffel_tower.csv").json()
    assert other.get("duplicate_of") is None


def test_pdf_report_paginates_with_many_drone_models(client, auth_headers):
    for i in range(60):
        client.post("/api/flights", headers=auth_headers, json={
            "drone_model": f"Drone-{i}", "date": "2024-01-01T10:00:00", "duration_sec": 60,
            "distance_km": 1.0, "max_alt_m": 50, "max_speed_ms": 5,
            "batt_start_pct": 100, "batt_end_pct": 50,
        })
    pdf = client.get("/api/analytics/report/pdf", headers=auth_headers).content
    assert pdf.startswith(b"%PDF")
    pages = re.findall(rb"/Type\s*/Page(?!s)", pdf)
    assert len(pages) >= 2  # 60 drone lines cannot fit on one page
