import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-" + "x" * 40
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.import_excel import DEFAULT_XLSX, run  # noqa: E402

run(DEFAULT_XLSX, reset=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.security import login_limiter  # noqa: E402

PASSWORDS = {"admin": "Admin#2026Secure", "muhasebe": "Muhasebe#2026", "izleyici": "Izleyici#2026"}


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    login_limiter.hits.clear()


@pytest.fixture
def client():
    return TestClient(app)


def token_for(client, user):
    r = client.post("/api/auth/login", json={"username": user, "password": PASSWORDS[user]},
                    headers={"X-Requested-With": "fetch"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return token_for(client, "admin")


@pytest.fixture
def accountant(client):
    return token_for(client, "muhasebe")


@pytest.fixture
def viewer(client):
    return token_for(client, "izleyici")
