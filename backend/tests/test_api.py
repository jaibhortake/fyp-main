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
        "/api/auth/register", json={"email": "pilot@example.com", "username": "x", "password": "p"}
    )
    assert r.status_code == 400


def test_upload_list_detail_exports_analytics_delete(client, auth_headers):
    r = _upload(client, auth_headers)
    assert r.status_code == 201, r.text
    fid = r.json()["id"]

    flights = client.get("/api/flights", headers=auth_headers).json()
    assert [f["id"] for f in flights] == [fid]
    assert client.get(f"/api/flights/{fid}", headers=auth_headers).json()["source"] == "LITCHI"

    csv_r = client.get(f"/api/export/{fid}/csv", headers=auth_headers)
    assert csv_r.status_code == 200 and csv_r.text.startswith("t,")
    gpx = client.get(f"/api/export/{fid}/gpx", headers=auth_headers).text
    assert gpx.count("<trkpt") == 180
    kml = client.get(f"/api/export/{fid}/kml", headers=auth_headers).text
    assert "<LineString>" in kml

    assert client.get(f"/api/analytics/flights/{fid}/anomalies", headers=auth_headers).status_code == 200
    assert client.get("/api/analytics/overview", headers=auth_headers).json()["total_flights"] == 1
    assert len(client.get("/api/analytics/battery-health", headers=auth_headers).json()) == 1
    pdf = client.get("/api/analytics/report/pdf", headers=auth_headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    assert client.delete(f"/api/flights/{fid}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/flights/{fid}", headers=auth_headers).status_code == 404


def test_users_cannot_see_each_others_flights(client):
    alice = make_user(client, "alice")
    bob = make_user(client, "bob")
    fid = _upload(client, alice).json()["id"]

    assert client.get("/api/flights", headers=bob).json() == []
    assert client.get(f"/api/flights/{fid}", headers=bob).status_code == 404
    assert client.get(f"/api/export/{fid}/gpx", headers=bob).status_code == 404
    assert client.delete(f"/api/flights/{fid}", headers=bob).status_code == 404
    client.delete("/api/flights", headers=bob)  # bob's reset must not touch alice's data
    assert len(client.get("/api/flights", headers=alice).json()) == 1


def test_unsupported_and_oversized_uploads(client, auth_headers):
    r = client.post(
        "/api/flights/upload", headers=auth_headers, files={"file": ("x.pdf", b"abc", "application/pdf")}
    )
    assert r.status_code == 422
    big = b"a" * (1024 * 1024 + 10)  # MAX_UPLOAD_MB=1 in tests
    r = client.post("/api/flights/upload", headers=auth_headers, files={"file": ("big.csv", big, "text/csv")})
    assert r.status_code == 413
