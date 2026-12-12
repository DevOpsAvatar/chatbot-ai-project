import time

import auth
import main


def test_password_hash_is_salted_and_verifies():
    a, b = auth.hash_password("correct horse battery"), auth.hash_password("correct horse battery")
    assert a != b and a.startswith("scrypt$")
    assert auth.verify_password("correct horse battery", a)
    assert not auth.verify_password("wrong password!!", a)


def test_verify_rejects_malformed_and_missing_hashes():
    assert not auth.verify_password("x", "garbage")
    assert not auth.verify_password("x", "md5$a$b")
    assert not auth.verify_password("x", None)


def test_token_round_trip_tamper_and_expiry():
    token = auth.make_token(42)
    assert auth.read_token(token) == 42
    payload, sig = token.split(".")
    assert auth.read_token(payload + "." + sig[:-2] + "AA") is None
    assert auth.read_token("not-a-token") is None and auth.read_token(None) is None
    assert auth.read_token(auth.make_token(7, now=time.time() - auth.SESSION_TTL - 10)) is None


def test_missing_secret_fails_outside_local(monkeypatch):
    import pytest

    monkeypatch.delenv("SESSION_SECRET", raising=False)
    monkeypatch.setenv("APP_ENV", "prod")
    with pytest.raises(RuntimeError):
        auth.check_config()


def test_signup_sets_a_hardened_session_cookie(client):
    r = client.post("/api/auth/signup", json={"name": "Tola", "email": "T@Example.com", "password": "correct horse battery"})
    assert r.status_code == 201
    assert r.json()["user"]["email"] == "t@example.com"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "pw_hash" not in r.text and "password" not in r.text
    assert client.get("/api/me").json()["user"]["name"] == "Tola"


def test_secure_flag_is_set_outside_local(client, monkeypatch):
    monkeypatch.setattr(main, "SECURE_COOKIES", True)
    r = client.post("/api/auth/signup", json={"name": "T", "email": "s@example.com", "password": "correct horse battery"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_duplicate_email_and_weak_password(client, make_user):
    make_user("dup@example.com")
    r = client.post("/api/auth/signup", json={"name": "X", "email": "dup@example.com", "password": "correct horse battery"})
    assert r.status_code == 409
    assert client.post("/api/auth/signup", json={"name": "X", "email": "n@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/auth/signup", json={"name": "X", "email": "not-an-email", "password": "correct horse battery"}).status_code == 422


def test_login_and_logout(client, make_user):
    make_user("in@example.com")
    bad = client.post("/api/auth/login", json={"email": "in@example.com", "password": "nope nope nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope nope nope"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()  # does not reveal which emails exist
    ok = client.post("/api/auth/login", json={"email": "IN@example.com", "password": "correct horse battery"})
    assert ok.status_code == 200 and client.get("/api/me").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/me").status_code == 401


def test_protected_routes_need_a_session(client):
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
    assert client.get("/api/history").status_code == 401
    assert client.post("/api/chat/reset").status_code == 401
    client.cookies.set(auth.COOKIE_NAME, "forged.token")
    assert client.get("/api/me").status_code == 401


def test_invite_code_gates_signup(client, monkeypatch):
    monkeypatch.setenv("INVITE_CODE", "letmein")
    body = {"name": "T", "email": "inv@example.com", "password": "correct horse battery"}
    assert client.post("/api/auth/signup", json=body).status_code == 403
    assert client.post("/api/auth/signup", json={**body, "invite": "letmein"}).status_code == 201


def test_login_attempts_are_throttled(client, make_user, monkeypatch):
    make_user("brute@example.com")
    # Freeze the clock mid-minute: the limiter counts per calendar minute, so seven fast attempts that
    # straddled a minute boundary used to land in two buckets and never hit the limit (flaky test).
    monkeypatch.setattr(main.time, "time", lambda: 1_800_000_030.0)
    codes = [client.post("/api/auth/login", json={"email": "brute@example.com", "password": "wrong password"}).status_code
             for _ in range(7)]
    assert codes[:5] == [401] * 5 and 429 in codes[5:]


def test_signups_are_throttled_per_address(client):
    codes = [client.post("/api/auth/signup", json={"name": "T", "email": f"u{i}@example.com", "password": "correct horse battery"}).status_code
             for i in range(7)]
    assert codes[:5] == [201] * 5 and codes[5:] == [429, 429]
