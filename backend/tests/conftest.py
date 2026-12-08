"""Test setup: a throwaway SQLite database and upload folder, and no AI key."""

import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="fleetshield-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["VIN_LOOKUP"] = "false"  # no calls to NHTSA from tests
os.environ["REMINDERS_SCHEDULER"] = "false"  # tests call the reminder job directly
os.environ["SMTP_HOST"] = ""
os.environ["TELEGRAM_BOT_TOKEN"] = ""  # tests fake the Telegram API
os.environ["TELEGRAM_POLLING"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


_counter = iter(range(1, 10_000))


@pytest.fixture
def auth(client):
    """Register a fresh company and return its auth headers."""
    n = next(_counter)
    res = client.post(
        "/api/auth/register",
        json={"company_name": f"Company {n}", "full_name": "Test Owner", "email": f"owner{n}@example.com", "password": "secret123"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
