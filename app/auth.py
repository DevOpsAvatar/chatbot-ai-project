"""Password hashing and signed session tokens, standard library only."""
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time

log = logging.getLogger("ada.auth")

SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", str(7 * 24 * 3600)))
COOKIE_NAME = "ada_session"
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${_b64(salt)}${_b64(digest)}"


# Verified when the email is unknown, so a miss takes as long as a hit.
_DUMMY_HASH = hash_password(secrets.token_hex(8))


def verify_password(password: str, stored: str | None) -> bool:
    stored = stored or _DUMMY_HASH
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(password.encode(), salt=_unb64(salt), **_SCRYPT)
        return hmac.compare_digest(candidate, _unb64(digest)) and stored is not _DUMMY_HASH
    except (ValueError, TypeError):
        return False


def _secret() -> bytes:
    value = os.getenv("SESSION_SECRET")
    if value:
        return value.encode()
    if os.getenv("APP_ENV", "local") not in ("local", "test"):
        raise RuntimeError("SESSION_SECRET is required outside local runs")
    global _LOCAL_SECRET
    if _LOCAL_SECRET is None:
        log.warning("SESSION_SECRET not set: using a random per-process secret (local only)")
        _LOCAL_SECRET = secrets.token_bytes(32)
    return _LOCAL_SECRET


_LOCAL_SECRET: bytes | None = None


def check_config() -> None:
    """Fail at startup, not on the first login, when the secret is missing."""
    _secret()


def make_token(user_id: int, now: float | None = None) -> str:
    payload = _b64(json.dumps({"u": user_id, "e": int((now or time.time()) + SESSION_TTL)}).encode())
    sig = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def read_token(token: str | None, now: float | None = None) -> int | None:
    if not token or token.count(".") != 1:
        return None
    payload, sig = token.split(".")
    expected = _b64(hmac.new(_secret(), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(_unb64(payload))
        if data["e"] < (now or time.time()):
            return None
        return int(data["u"])
    except (ValueError, KeyError, TypeError):
        return None
