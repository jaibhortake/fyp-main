from tests.conftest import SAMPLES, make_user


def _upload(client, headers, name="demo_flight_1_statue_of_liberty.csv"):
    path = SAMPLES / name
    with open(path, "rb") as f:
        return client.post("/api/flights/upload", headers=headers, files={"file": (path.name, f, "text/csv")})


def test_batteries_require_auth(client):
    assert client.get("/api/batteries").status_code == 401
    assert client.post("/api/batteries", json={"serial": "X"}).status_code == 401


def test_battery_crud(client, auth_headers):
    r = client.post("/api/batteries", headers=auth_headers,
                    json={"serial": " BAT-1 ", "label": "Pack A", "capacity_mah": 5000})
    assert r.status_code == 201, r.text
    bat = r.json()
    assert bat["serial"] == "BAT-1" and bat["label"] == "Pack A" and bat["notes"] == ""

    assert [b["serial"] for b in client.get("/api/batteries", headers=auth_headers).json()] == ["BAT-1"]

    r = client.patch(f"/api/batteries/{bat['id']}", headers=auth_headers, json={"notes": "swollen"})
    assert r.status_code == 200
    assert r.json()["notes"] == "swollen" and r.json()["label"] == "Pack A"

    assert client.delete(f"/api/batteries/{bat['id']}", headers=auth_headers).status_code == 204
    assert client.get("/api/batteries", headers=auth_headers).json() == []


def test_duplicate_serial_and_validation(client, auth_headers):
    assert client.post("/api/batteries", headers=auth_headers, json={"serial": "B"}).status_code == 201
    assert client.post("/api/batteries", headers=auth_headers, json={"serial": "B"}).status_code == 409
    assert client.post("/api/batteries", headers=auth_headers, json={"serial": "   "}).status_code == 422
    assert client.post("/api/batteries", headers=auth_headers,
                       json={"serial": "C", "capacity_mah": -1}).status_code == 422


def test_batteries_are_per_user(client, auth_headers):
    bid = client.post("/api/batteries", headers=auth_headers, json={"serial": "B"}).json()["id"]
    other = make_user(client, "other")
    assert client.get("/api/batteries", headers=other).json() == []
    assert client.patch(f"/api/batteries/{bid}", headers=other, json={"label": "x"}).status_code == 404
    assert client.delete(f"/api/batteries/{bid}", headers=other).status_code == 404
    # Same serial is fine for a different user.
    assert client.post("/api/batteries", headers=other, json={"serial": "B"}).status_code == 201


def test_label_shows_in_battery_health(client, auth_headers):
    assert _upload(client, auth_headers).status_code == 201
    health = client.get("/api/analytics/battery-health", headers=auth_headers).json()
    serial = health[0]["serial"]
    assert health[0]["label"] == serial  # unchanged until registered

    client.post("/api/batteries", headers=auth_headers, json={"serial": serial, "label": "Old Faithful"})
    health = client.get("/api/analytics/battery-health", headers=auth_headers).json()
    assert health[0]["label"] == "Old Faithful"
    assert health[0]["cycle_count"] == 1
