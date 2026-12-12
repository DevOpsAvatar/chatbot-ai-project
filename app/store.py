"""User and message storage. PgStore for real runs, MemStore for local runs and tests."""
import itertools
import logging
import os
from typing import Protocol

log = logging.getLogger("ada.store")


class Store(Protocol):
    kind: str

    def create_user(self, email: str, name: str, pw_hash: str) -> dict | None: ...
    def user_by_email(self, email: str) -> dict | None: ...
    def user_by_id(self, user_id: int) -> dict | None: ...
    def add_messages(self, user_id: int, items: list[tuple[str, str, str | None]]) -> None: ...
    def recent(self, user_id: int, limit: int) -> list[dict]: ...
    def clear(self, user_id: int) -> None: ...
    def ping(self) -> bool: ...
    def close(self) -> None: ...


class MemStore:
    kind = "memory"

    def __init__(self) -> None:
        self._users: dict[int, dict] = {}
        self._messages: dict[int, list[dict]] = {}
        self._ids = itertools.count(1)

    def create_user(self, email, name, pw_hash):
        if any(u["email"] == email for u in self._users.values()):
            return None
        uid = next(self._ids)
        self._users[uid] = {"id": uid, "email": email, "name": name, "pw_hash": pw_hash}
        return dict(self._users[uid])

    def user_by_email(self, email):
        for user in self._users.values():
            if user["email"] == email:
                return dict(user)
        return None

    def user_by_id(self, user_id):
        user = self._users.get(user_id)
        return dict(user) if user else None

    def add_messages(self, user_id, items):
        rows = self._messages.setdefault(user_id, [])
        rows.extend({"role": r, "content": c, "provider": p} for r, c, p in items)

    def recent(self, user_id, limit):
        return list(self._messages.get(user_id, []))[-limit:]

    def clear(self, user_id):
        self._messages.pop(user_id, None)

    def ping(self):
        return True

    def close(self):
        pass


class PgStore:
    """The app connects as a role that can read and write rows but cannot change the schema."""

    kind = "postgres"

    def __init__(self) -> None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self._pool = ConnectionPool(
            kwargs={
                "host": os.environ["DB_HOST"],
                "port": int(os.getenv("DB_PORT", "5432")),
                "user": os.getenv("DB_USER", "ada_app"),
                "password": os.getenv("DB_PASSWORD", ""),
                "dbname": os.getenv("DB_NAME", "chatbot"),
                "sslmode": os.getenv("DB_SSLMODE", "require"),
                "connect_timeout": 3,
                "row_factory": dict_row,
            },
            min_size=1,
            max_size=5,
            timeout=3,
            check=ConnectionPool.check_connection,
            open=True,
        )

    def create_user(self, email, name, pw_hash):
        import psycopg.errors

        try:
            with self._pool.connection() as conn:
                return conn.execute(
                    "INSERT INTO users (email, name, pw_hash) VALUES (%s, %s, %s) "
                    "RETURNING id, email, name, pw_hash",
                    (email, name, pw_hash),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            return None

    def user_by_email(self, email):
        with self._pool.connection() as conn:
            return conn.execute(
                "SELECT id, email, name, pw_hash FROM users WHERE email = %s", (email,)
            ).fetchone()

    def user_by_id(self, user_id):
        with self._pool.connection() as conn:
            return conn.execute(
                "SELECT id, email, name, pw_hash FROM users WHERE id = %s", (user_id,)
            ).fetchone()

    def add_messages(self, user_id, items):
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO messages (user_id, role, content, provider) VALUES (%s, %s, %s, %s)",
                [(user_id, role, content, provider) for role, content, provider in items],
            )

    def recent(self, user_id, limit):
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT role, content, provider FROM messages WHERE user_id = %s "
                "ORDER BY id DESC LIMIT %s",
                (user_id, limit),
            ).fetchall()
        return list(reversed(rows))

    def clear(self, user_id):
        with self._pool.connection() as conn:
            conn.execute("DELETE FROM messages WHERE user_id = %s", (user_id,))

    def ping(self):
        with self._pool.connection() as conn:
            conn.execute("SELECT 1")
        return True

    def close(self):
        self._pool.close()


def connect() -> Store:
    if os.getenv("DB_HOST"):
        return PgStore()
    log.warning("DB_HOST not set: users and history live in memory and vanish on restart")
    return MemStore()
