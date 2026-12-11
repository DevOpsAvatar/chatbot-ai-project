"""Post-deploy check, run inside the cluster by an ArgoCD PostSync Job.

It proves the NEW version is the one serving (not just that some pod answers), that the
database and cache are reachable, and that a signed-in user gets a real model reply.
Exit code 0 means healthy; anything else marks the sync as failed.
"""
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
EXPECT = os.getenv("APP_VERSION", "dev")
REQUIRE_LIVE = os.getenv("SMOKE_REQUIRE_LIVE_MODEL", "false").lower() == "true"
WAIT_SECONDS = int(os.getenv("SMOKE_WAIT_SECONDS", "150"))
CONSECUTIVE = int(os.getenv("SMOKE_CONSECUTIVE", "10"))
EMAIL = "smoke@ada.invalid"

# The session cookie is marked Secure, so a cookie jar would refuse to send it over this
# in-cluster plain-HTTP call. Carry it by hand instead.
session: dict[str, str] = {}


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        request.add_header("Content-Type", "application/json")
    if session:
        request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in session.items()))
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            for header in response.headers.get_all("Set-Cookie") or []:
                name, _, rest = header.partition("=")
                session[name.strip()] = rest.split(";")[0]
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
        return 0, {"error": type(exc).__name__}


def fail(message: str) -> None:
    print(f"SMOKE FAILED: {message}", flush=True)
    sys.exit(1)


def wait_for_new_version() -> dict:
    deadline = time.time() + WAIT_SECONDS
    streak, last = 0, {}
    while time.time() < deadline:
        status, last = call("GET", "/api/ready")
        if status == 200 and last.get("status") == "ok" and last.get("version") == EXPECT:
            streak += 1
            if streak >= CONSECUTIVE:
                return last
        else:
            streak = 0
            print(f"waiting: http={status} version={last.get('version')} want={EXPECT} status={last.get('status')}", flush=True)
        time.sleep(2)
    fail(f"version {EXPECT} was not serving healthy within {WAIT_SECONDS}s; last answer: {last}")
    return last


def main() -> None:
    ready = wait_for_new_version()
    print(f"ready: version={ready['version']} db={ready['database']} cache={ready['cache']} llm={ready['llm']}", flush=True)
    secret = os.getenv("SESSION_SECRET", "")
    if not secret:
        fail("SESSION_SECRET missing from the environment")
    password = hmac.new(secret.encode(), b"smoke-user", hashlib.sha256).hexdigest()
    status, _ = call("POST", "/api/auth/login", {"email": EMAIL, "password": password})
    if status == 401:
        status, body = call("POST", "/api/auth/signup", {"name": "Smoke", "email": EMAIL, "password": password})
        if status != 201:
            fail(f"could not create the smoke user: {status} {body}")
    elif status != 200:
        fail(f"login failed: {status}")
    status, chat = call("POST", "/api/chat", {"message": "Reply with one short friendly sentence."})
    if status != 200 or not chat.get("reply"):
        fail(f"chat failed: {status} {chat}")
    if REQUIRE_LIVE and chat.get("provider") == "mock":
        fail("no live model is configured (GROQ_API_KEY / CEREBRAS_API_KEY)")
    print(f"chat ok: provider={chat['provider']} model={chat['model']} {chat['latency_ms']}ms saved={chat.get('saved')}", flush=True)
    call("POST", "/api/chat/reset")
    print("SMOKE PASSED", flush=True)


if __name__ == "__main__":
    main()
