"""Runs against a real Postgres and Valkey/Redis. Skipped unless TEST_DB_HOST and TEST_REDIS_HOST are set.

docker compose up -d db redis && TEST_DB_HOST=localhost TEST_REDIS_HOST=localhost pytest app/tests/test_integration.py
"""
import json
import os

import pytest

DB = os.getenv("TEST_DB_HOST")
REDIS = os.getenv("TEST_REDIS_HOST")
pytestmark = pytest.mark.skipif(not (DB and REDIS), reason="needs TEST_DB_HOST and TEST_REDIS_HOST")

ADMIN = {
    "host": DB, "port": int(os.getenv("TEST_DB_PORT", "5432")), "dbname": "chatbot",
    "user": os.getenv("TEST_DB_ADMIN_USER", "chatbot"), "password": os.getenv("TEST_DB_ADMIN_PASSWORD", "adminpw"),
    "sslmode": "disable",
}


@pytest.fixture(scope="module")
def migrated():
    import psycopg

    with psycopg.connect(**ADMIN, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS messages, users CASCADE")
    os.environ.update(
        DB_HOST=DB, DB_PORT=str(ADMIN["port"]), DB_SSLMODE="disable", MIGRATE_DB_USER=ADMIN["user"],
        MIGRATE_DB_PASSWORD=ADMIN["password"], APP_DB_PASSWORD="app-password-123",
    )
    import migrate

    assert migrate.main() == 0
    assert migrate.main() == 0  # safe to run twice


@pytest.fixture
def pg(migrated, monkeypatch):
    import store

    monkeypatch.setenv("DB_USER", "ada_app")
    monkeypatch.setenv("DB_PASSWORD", "app-password-123")
    monkeypatch.setenv("DB_HOST", DB)
    s = store.PgStore()
    yield s
    s.close()


def test_users_and_messages_round_trip(pg):
    user = pg.create_user("pg@example.com", "Pg", "hash")
    assert pg.create_user("pg@example.com", "Dup", "hash") is None
    assert pg.user_by_email("pg@example.com")["id"] == user["id"]
    pg.add_messages(user["id"], [("user", "one", None), ("assistant", "two", "groq"), ("user", "three", None)])
    assert [m["content"] for m in pg.recent(user["id"], 2)] == ["two", "three"]
    pg.clear(user["id"])
    assert pg.recent(user["id"], 10) == []
    assert pg.ping()


@pytest.mark.parametrize("statement", [
    "CREATE TABLE evil (id int)",
    "DROP TABLE messages",
    "UPDATE users SET pw_hash = 'x'",
    "TRUNCATE messages",
    "ALTER TABLE users ADD COLUMN x int",
    "DELETE FROM users",
])
def test_app_role_cannot_change_schema_or_edit_accounts(pg, statement):
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege), pg._pool.connection() as conn:
        conn.execute(statement)


def test_full_flow_on_real_postgres_and_redis(migrated, monkeypatch):
    import redis
    from fastapi.testclient import TestClient

    import llm
    import main

    monkeypatch.setenv("DB_HOST", DB)
    monkeypatch.setenv("DB_USER", "ada_app")
    monkeypatch.setenv("DB_PASSWORD", "app-password-123")
    monkeypatch.setenv("REDIS_HOST", REDIS)
    monkeypatch.setenv("REDIS_TLS", "false")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    seen = []
    monkeypatch.setattr(llm, "_call", lambda p, m: seen.append(m) or f"reply {len(seen)}")
    port = os.getenv("TEST_REDIS_PORT", "6379")
    monkeypatch.setenv("REDIS_PORT", port)
    raw = redis.Redis(host=REDIS, port=int(port), decode_responses=True)
    with TestClient(main.app) as c:  # runs the real startup against Postgres and Valkey
        ready = c.get("/api/ready").json()
        assert ready["database"]["kind"] == "postgres" and ready["cache"]["kind"] == "valkey" and ready["status"] == "ok"
        email = f"flow-{os.getpid()}@example.com"
        assert c.post("/api/auth/signup", json={"name": "Flo", "email": email, "password": "correct horse battery"}).status_code == 201
        uid = c.get("/api/me").json()["user"]["id"]
        c.post("/api/chat", json={"message": "my cat is Biscuit"})
        c.post("/api/chat", json={"message": "cat name?"})
        assert "my cat is Biscuit" in json.dumps(seen[-1])
        stored = [json.loads(x)["content"] for x in raw.lrange(f"u:{uid}:ctx", 0, -1)]
        assert stored == ["my cat is Biscuit", "reply 1", "cat name?", "reply 2"]
        assert 0 < raw.ttl(f"u:{uid}:ctx") <= 24 * 3600
        assert len(c.get("/api/history").json()["messages"]) == 4
        raw.delete(f"u:{uid}:ctx")
        c.post("/api/chat", json={"message": "again"})
        assert "my cat is Biscuit" in json.dumps(seen[-1])  # rebuilt from Postgres
        c.post("/api/chat/reset")
        assert raw.exists(f"u:{uid}:ctx") == 0
