import os
import tempfile
from pathlib import Path

# Point the app at a throwaway SQLite DB *before* importing it.
_tmpdir = tempfile.mkdtemp(prefix="dronevault-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmpdir) / 'test.db'}"
os.environ.setdefault("SECRET_KEY", "test-secret-key-0123456789abcdef")
os.environ["MAX_UPLOAD_MB"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


@pytest.fixture(autouse=True)
def _clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


def make_user(client, username="pilot", password="s3cret-pass"):
    r = client.post("/api/auth/register", json={
        "email": f"{username}@example.com", "username": username, "password": password,
    })
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/token", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth_headers(client):
    return make_user(client)
