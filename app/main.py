"""Ada API: sign-in, per-user memory, and chat through a free OpenAI-compatible model."""
import base64
import hashlib
import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

import auth
import cache as cache_mod
import llm
import store as store_mod

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ada")

REQUESTS = Counter("chatbot_requests_total", "HTTP requests", ["path", "status"])
LATENCY = Histogram("chatbot_request_seconds", "Request latency", ["path"])
AUTH_EVENTS = Counter("ada_auth_events_total", "Sign-in activity", ["event"])
STATIC = Path(__file__).parent / "static"

MAX_CONTEXT = int(os.getenv("MAX_CONTEXT_MESSAGES", "10"))
CHAT_PER_MINUTE = int(os.getenv("CHAT_PER_MINUTE", "20"))
CHAT_PER_DAY = int(os.getenv("CHAT_PER_DAY", "200"))
CONTEXT_TTL = 24 * 3600
APP_ENV = os.getenv("APP_ENV", "local")
SECURE_COOKIES = APP_ENV not in ("local", "test")
QUIET_PATHS = {"/health", "/api/health", "/metrics"}
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

store: store_mod.Store = store_mod.MemStore()
cache = cache_mod.LocalCache()
cache_kind = "local"


@asynccontextmanager
async def lifespan(_: FastAPI):
    global store, cache, cache_kind
    auth.check_config()
    store = store_mod.connect()
    cache, cache_kind = cache_mod.connect()
    log.info("started: env=%s store=%s cache=%s llm=%s", APP_ENV, store.kind, cache_kind,
             [p.name for p in llm.providers()] or "mock")
    yield
    store.close()


app = FastAPI(title="ada", lifespan=lifespan, docs_url=None, redoc_url=None)


def _csp() -> str:
    html = (STATIC / "index.html").read_text()
    hashes = [
        "'sha256-" + base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() + "'"
        for m in re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
    ]
    return (
        "default-src 'self'; script-src 'self' " + " ".join(hashes) + "; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )


CSP = _csp()


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = CSP
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        elapsed = time.perf_counter() - start
        REQUESTS.labels(path, str(status)).inc()
        LATENCY.labels(path).observe(elapsed)
        if path not in QUIET_PATHS:
            rid = request.headers.get("x-request-id", "-")[:64]
            log.info("request id=%s method=%s path=%s status=%s ms=%d", rid, request.method, path, status, elapsed * 1000)


def client_ip(request: Request) -> str:
    viewer = request.headers.get("cloudfront-viewer-address")
    if viewer:
        return viewer.rsplit(":", 1)[0]
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def allow(key: str, limit: int, window: int) -> bool:
    """Count one hit. Fails open if the cache is down, so an outage never locks people out."""
    try:
        count = cache.incr(key)
        if count == 1:
            cache.expire(key, window)
        return count <= limit
    except Exception as exc:  # noqa: BLE001
        log.warning("rate limit skipped, cache unavailable: %s", type(exc).__name__)
        return True


def throttle(key: str, limit: int, window: int, event: str) -> None:
    if not allow(key, limit, window):
        AUTH_EVENTS.labels(event).inc()
        raise HTTPException(429, f"Too many attempts. Wait about {window if window < 120 else window // 60} "
                                 f"{'seconds' if window < 120 else 'minutes'} and try again.")


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=200)
    invite: str = Field(default="", max_length=100)


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


def public(user: dict) -> dict:
    return {"id": user["id"], "name": user["name"], "email": user["email"]}


def session_response(user: dict, status: int = 200) -> JSONResponse:
    response = JSONResponse({"user": public(user)}, status_code=status)
    response.set_cookie(
        auth.COOKIE_NAME, auth.make_token(user["id"]), max_age=auth.SESSION_TTL,
        httponly=True, samesite="lax", secure=SECURE_COOKIES, path="/",
    )
    return response


def current_user(request: Request) -> dict:
    uid = auth.read_token(request.cookies.get(auth.COOKIE_NAME))
    user = None
    if uid is not None:
        try:
            user = store.user_by_id(uid)
        except Exception as exc:
            log.error("user lookup failed: %s", type(exc).__name__)
            raise HTTPException(503, "Ada is having trouble reaching her memory. Try again shortly.") from exc
    if user is None:
        raise HTTPException(401, "Sign in to chat with Ada.")
    return user


CurrentUser = Annotated[dict, Depends(current_user)]


@app.get("/api/config")
def config():
    return {"invite_required": bool(os.getenv("INVITE_CODE")), "env": APP_ENV}


@app.post("/api/auth/signup")
def signup(body: SignupIn, request: Request):
    ip = client_ip(request)
    throttle(f"rl:signup:{ip}:{int(time.time() // 3600)}", 5, 3600, "signup_limited")
    invite = os.getenv("INVITE_CODE")
    if invite and body.invite != invite:
        AUTH_EVENTS.labels("invite_rejected").inc()
        raise HTTPException(403, "That invite code is not valid.")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(422, "Enter a valid email address.")
    user = store.create_user(email, body.name.strip(), auth.hash_password(body.password))
    if user is None:
        raise HTTPException(409, "An account with that email already exists. Sign in instead.")
    AUTH_EVENTS.labels("signup").inc()
    return session_response(user, 201)


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    email = body.email.strip().lower()
    minute = int(time.time() // 60)
    throttle(f"rl:login:ip:{client_ip(request)}:{minute}", 10, 60, "login_limited")
    throttle(f"rl:login:email:{hashlib.sha256(email.encode()).hexdigest()[:16]}:{minute}", 5, 60, "login_limited")
    user = store.user_by_email(email)
    if not auth.verify_password(body.password, user["pw_hash"] if user else None) or user is None:
        AUTH_EVENTS.labels("login_failed").inc()
        raise HTTPException(401, "Email or password is incorrect.")
    AUTH_EVENTS.labels("login").inc()
    return session_response(user)


@app.post("/api/auth/logout")
def logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return response


@app.get("/api/me")
def me(user: CurrentUser):
    return {"user": public(user)}


def load_context(user_id: int) -> list[dict]:
    """Recent turns from this user's Valkey list, rebuilt from the database if the cache is cold."""
    try:
        raw = cache.lrange(cache_mod.ctx_key(user_id), 0, -1)
        if raw:
            return [json.loads(item) for item in raw]
    except Exception as exc:  # noqa: BLE001
        log.warning("context cache unavailable: %s", type(exc).__name__)
    try:
        return [{"role": r["role"], "content": r["content"]} for r in store.recent(user_id, MAX_CONTEXT)]
    except Exception as exc:  # noqa: BLE001
        log.warning("context history unavailable: %s", type(exc).__name__)
        return []


def remember(user_id: int, message: str, reply: llm.Reply) -> bool:
    saved = True
    try:
        store.add_messages(user_id, [("user", message, None), ("assistant", reply.text, reply.provider)])
    except Exception as exc:  # noqa: BLE001 - keep chatting even if history cannot be saved
        log.warning("history not saved: %s", type(exc).__name__)
        saved = False
    try:
        key = cache_mod.ctx_key(user_id)
        cache.rpush(key, json.dumps({"role": "user", "content": message}),
                    json.dumps({"role": "assistant", "content": reply.text}))
        cache.ltrim(key, -MAX_CONTEXT, -1)
        cache.expire(key, CONTEXT_TTL)
    except Exception as exc:  # noqa: BLE001
        log.warning("context not cached: %s", type(exc).__name__)
    return saved


@app.post("/api/chat")
def chat(body: ChatIn, user: CurrentUser):
    now = time.time()
    uid = user["id"]
    if not allow(cache_mod.rate_key(uid, f"m{int(now // 60)}"), CHAT_PER_MINUTE, 60):
        raise HTTPException(429, "Slow down a little. Try again in a minute.")
    if not allow(cache_mod.rate_key(uid, f"d{int(now // 86400)}"), CHAT_PER_DAY, 86400):
        raise HTTPException(429, "You have used today's chat allowance. Come back tomorrow.")
    history = load_context(uid)
    try:
        reply = llm.generate(history, body.message)
    except llm.AllProvidersFailed as exc:
        raise HTTPException(503, "Ada can't reach her brain right now. Try again in a minute.") from exc
    saved = remember(uid, body.message, reply)
    return {
        "reply": reply.text, "provider": reply.provider, "model": reply.model,
        "latency_ms": reply.latency_ms, "saved": saved,
        "node": os.getenv("NODE_NAME", "local").split(".")[0], "env": APP_ENV,
    }


@app.get("/api/history")
def history(user: CurrentUser):
    try:
        rows = store.recent(user["id"], 50)
    except Exception as exc:  # noqa: BLE001
        log.warning("history unavailable: %s", type(exc).__name__)
        rows = []
    return {"messages": [{"role": r["role"], "content": r["content"], "provider": r.get("provider")} for r in rows]}


@app.post("/api/chat/reset")
def reset(user: CurrentUser):
    store.clear(user["id"])
    try:
        cache.delete(cache_mod.ctx_key(user["id"]))
    except Exception as exc:  # noqa: BLE001
        log.warning("context not cleared: %s", type(exc).__name__)
    return {"ok": True}


def _probe(fn) -> bool:
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001
        return False


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "zone": os.getenv("NODE_NAME", "local")}


@app.get("/api/ready")
def ready():
    """Deep check used after a deploy: is the new version up and are its backends reachable?"""
    db_ok, cache_ok = _probe(store.ping), _probe(cache.ping)
    body = {
        "status": "ok" if db_ok and cache_ok else "degraded",
        "version": os.getenv("APP_VERSION", "dev"),
        "env": APP_ENV,
        "database": {"kind": store.kind, "ok": db_ok},
        "cache": {"kind": cache_kind, "ok": cache_ok},
        "llm": [p.name for p in llm.providers()] or ["mock"],
    }
    return JSONResponse(body, status_code=200 if body["status"] == "ok" else 503)


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
@app.get("/index.html")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
