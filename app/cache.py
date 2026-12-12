"""Valkey/Redis access with an in-process stand-in for local runs and tests.

Every key is scoped to one user ("u:<id>:...") so one person's conversation
and rate-limit counters can never mix with another's.
"""
import logging
import os
import time

log = logging.getLogger("ada.cache")


class LocalCache:
    """Tiny in-process stand-in that supports only what the app needs."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[object, float | None]] = {}

    def _live(self, key: str):
        item = self._data.get(key)
        if item is None:
            return None
        value, expires = item
        if expires is not None and expires < time.time():
            del self._data[key]
            return None
        return value

    def rpush(self, key: str, *values: str) -> int:
        items = self._live(key)
        if items is None:
            items = []
        items.extend(values)
        self._data[key] = (items, self._data.get(key, (None, None))[1])
        return len(items)

    def ltrim(self, key: str, start: int, stop: int) -> bool:
        items = self._live(key)
        if items is not None:
            size = len(items)
            start = max(size + start, 0) if start < 0 else start
            stop = size + stop if stop < 0 else stop
            self._data[key] = (items[start : stop + 1], self._data[key][1])
        return True

    def lrange(self, key: str, start: int, stop: int) -> list[str]:
        items = self._live(key) or []
        size = len(items)
        start = max(size + start, 0) if start < 0 else start
        stop = size + stop if stop < 0 else stop
        return list(items[start : stop + 1])

    def incr(self, key: str) -> int:
        value = (self._live(key) or 0) + 1
        self._data[key] = (value, self._data.get(key, (None, None))[1])
        return value

    def expire(self, key: str, seconds: int) -> bool:
        if self._live(key) is None:
            return False
        self._data[key] = (self._data[key][0], time.time() + seconds)
        return True

    def delete(self, *keys: str) -> int:
        return sum(1 for k in keys if self._data.pop(k, None) is not None)

    def ping(self) -> bool:
        return True


def connect():
    """Return (client, kind). kind is 'valkey' or 'local'."""
    host = os.getenv("REDIS_HOST")
    if not host:
        return LocalCache(), "local"
    import redis

    client = redis.Redis(
        host=host,
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=os.getenv("REDIS_PASSWORD") or None,
        ssl=os.getenv("REDIS_TLS", "false").lower() == "true",
        socket_timeout=1,
        socket_connect_timeout=1,
        decode_responses=True,
    )
    return client, "valkey"


def ctx_key(user_id: int) -> str:
    return f"u:{user_id}:ctx"


def rate_key(user_id: int, bucket: str) -> str:
    return f"u:{user_id}:rl:{bucket}"
