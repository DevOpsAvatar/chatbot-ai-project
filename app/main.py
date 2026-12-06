"""Chatbot API. Runs in mock mode unless OPENAI_API_KEY is set."""
import hashlib
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("chatbot")

REQUESTS = Counter("chatbot_requests_total", "HTTP requests", ["path", "status"])
LATENCY = Histogram("chatbot_request_seconds", "Request latency", ["path"])
STATIC = Path(__file__).parent / "static"

db_pool = None
cache = None


def connect_backends() -> None:
    """Postgres and Redis are optional: the bot still answers if either is down."""
    global db_pool, cache
    if os.getenv("DB_HOST"):
        from psycopg_pool import ConnectionPool

        db_pool = ConnectionPool(
            kwargs={
                "host": os.environ["DB_HOST"],
                "user": os.getenv("DB_USER", "chatbot"),
                "password": os.getenv("DB_PASSWORD", ""),
                "dbname": os.getenv("DB_NAME", "chatbot"),
                "sslmode": os.getenv("DB_SSLMODE", "require"),
                "connect_timeout": 3,
            },
            min_size=1,
            max_size=5,
            timeout=3,
            check=ConnectionPool.check_connection,
            open=True,
        )
    if os.getenv("REDIS_HOST"):
        import redis

        cache = redis.Redis(
            host=os.environ["REDIS_HOST"],
            password=os.getenv("REDIS_PASSWORD") or None,
            ssl=os.getenv("REDIS_TLS", "false").lower() == "true",
            socket_timeout=1,
            socket_connect_timeout=1,
            decode_responses=True,
        )


def save_history(message: str, reply: str) -> bool:
    if db_pool is None:
        return False
    try:
        with db_pool.connection() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS history ("
                "id bigserial PRIMARY KEY, created timestamptz DEFAULT now(), message text, reply text)"
            )
            conn.execute("INSERT INTO history (message, reply) VALUES (%s, %s)", (message, reply))
        return True
    except Exception as exc:  # noqa: BLE001 - degrade, do not fail the request
        log.warning("history not saved: %s", type(exc).__name__)
        return False


def generate_reply(message: str) -> str:
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return f"(mock) You said: {message}"
    from openai import OpenAI

    result = OpenAI(api_key=key, timeout=20).chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-6-luna"),
        messages=[{"role": "user", "content": message}],
        max_completion_tokens=1000,  # also covers hidden reasoning tokens
    )
    return result.choices[0].message.content or ""


@asynccontextmanager
async def lifespan(_: FastAPI):
    connect_backends()
    yield
    if db_pool is not None:
        db_pool.close()


app = FastAPI(title="chatbot-ai", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        REQUESTS.labels(path, str(status)).inc()
        LATENCY.labels(path).observe(time.perf_counter() - start)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@app.get("/health")
@app.get("/api/health")
def health():
    return {"status": "ok", "zone": os.getenv("NODE_NAME", "local")}


@app.post("/api/chat")
def chat(body: ChatIn):
    node = os.getenv("NODE_NAME", "local").split(".")[0]
    env = os.getenv("APP_ENV", "local")
    key = "reply:" + hashlib.sha256(body.message.encode()).hexdigest()
    if cache is not None:
        try:
            hit = cache.get(key)
            if hit:
                return {"reply": hit, "cached": True, "node": node, "env": env}
        except Exception as exc:  # noqa: BLE001
            log.warning("cache unavailable: %s", type(exc).__name__)
    reply = generate_reply(body.message)
    saved = save_history(body.message, reply)
    if cache is not None:
        try:
            cache.set(key, reply, ex=3600)
        except Exception as exc:  # noqa: BLE001
            log.warning("cache write failed: %s", type(exc).__name__)
    return {"reply": reply, "cached": False, "saved": saved, "node": node, "env": env}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
@app.get("/index.html")
def index():
    return FileResponse(STATIC / "index.html")
