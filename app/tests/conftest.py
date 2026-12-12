import os

os.environ["APP_ENV"] = "test"
for name in ("GROQ_API_KEY", "CEREBRAS_API_KEY", "INVITE_CODE", "DB_HOST", "REDIS_HOST"):
    os.environ.pop(name, None)

import pytest
from fastapi.testclient import TestClient

import cache
import main
import store


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    """Every test starts with an empty in-memory store and cache and no model keys."""
    monkeypatch.setattr(main, "store", store.MemStore())
    monkeypatch.setattr(main, "cache", cache.LocalCache())
    for name in ("GROQ_API_KEY", "CEREBRAS_API_KEY", "INVITE_CODE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def make_user(client):
    def _make(email="ada.fan@example.com", name="Tola", password="correct horse battery"):
        c = TestClient(main.app)
        r = c.post("/api/auth/signup", json={"name": name, "email": email, "password": password})
        assert r.status_code == 201, r.text
        return c

    return _make
