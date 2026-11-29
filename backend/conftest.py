"""Pytest bootstrap: local services and a clean schema for every test."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ.setdefault("DATABASE_URL", "postgresql://lab@127.0.0.1:15432/lab")
os.environ.setdefault("REDIS_URL", "redis://127.0.0.1:16379/0")
os.environ["JWT_SECRET"] = "0123456789abcdef0123456789abcdef0123"
os.environ["SEED_DEMO"] = "false"
os.environ["DEMO_PASSWORD"] = "Local-motor-2026!"

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.cache import client as redis
from src.database import migrate, pool
from src.enums import Role
from src.models import users
from src.security import password_digest

PASSWORD = "Local-motor-2026!"
APP_TABLES = (
    "maintenance_orders", "retests", "reviews", "runs",
    "batch_compositions", "datasets", "audit_events", "users",
)


@pytest.fixture(scope="session")
def _schema():
    pool.open(wait=True)
    # The in-process worker reuses the same pool; avoid starving the API thread
    # while a test drives process_one() synchronously.
    pool.resize(12)
    migrate()
    yield
    pool.close()


@pytest.fixture
def clean_db(_schema):
    with pool.connection() as conn:
        conn.execute(f"TRUNCATE TABLE {', '.join(APP_TABLES)} RESTART IDENTITY CASCADE")
        conn.execute("ALTER SEQUENCE maintenance_order_seq RESTART")
        for role in Role:
            users.insert(conn, role.value, role.value, password_digest(PASSWORD))
    redis.flushdb()
    yield
    redis.flushdb()


@pytest.fixture
def client(clean_db):
    # Deliberately no context manager: lifespan shutdown would close the
    # shared global pool that the session-scoped fixture keeps open.
    return TestClient(app, raise_server_exceptions=True)


@pytest.fixture
def auth():
    def _token(client, role):
        response = client.post(
            "/api/auth/login",
            json={"username": role, "password": PASSWORD},
        )
        assert response.status_code == 200, response.text
        return response.json()["access_token"]

    def _headers(client, role):
        return {"Authorization": f"Bearer {_token(client, role)}"}

    return _headers
