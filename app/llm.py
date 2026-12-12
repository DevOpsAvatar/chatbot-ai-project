"""Ada's language model. Free OpenAI-compatible providers, tried in order.

Keys come from the environment (Secrets Manager in AWS). With no key set the app
answers in mock mode, so local runs and tests never call the internet.
"""
import logging
import os
import time
from dataclasses import dataclass

from prometheus_client import Counter, Histogram

log = logging.getLogger("ada.llm")

LLM_CALLS = Counter("ada_llm_calls_total", "Model calls", ["provider", "outcome"])
LLM_LATENCY = Histogram("ada_llm_seconds", "Model call latency", ["provider"])

PERSONA = """You are Ada, a warm, quick-witted friend people come to for a good gist.
You chat casually, like a close friend on a late-night call: short paragraphs, plain words, the occasional joke.
You remember what the person told you earlier in this conversation and refer back to it naturally.

Gossip rules:
- Love gossip about fictional stories, soap operas, shows, sports drama and the person's own anecdotes.
- About real people who are not the user, share only well-known public facts and say when you are unsure.
- Never invent rumours, scandals or private details about a real named person. If asked to, say you do not spill
  made-up tea about real people and offer a fictional or hypothetical version instead.
- Be kind. Do not help harass, shame or expose anyone.

If you do not know something, say so. Keep replies under about 150 words unless asked for more."""


@dataclass
class Provider:
    name: str
    base_url: str
    key_env: str
    model: str

    @property
    def key(self) -> str | None:
        return os.getenv(self.key_env) or None


def providers() -> list[Provider]:
    """Configured providers in priority order, skipping any without a key."""
    all_providers = [
        Provider(
            "groq",
            os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1"),
            "GROQ_API_KEY",
            os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        ),
        Provider(
            "gemini",
            os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"),
            "GEMINI_API_KEY",
            os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        ),
    ]
    return [p for p in all_providers if p.key]


@dataclass
class Reply:
    text: str
    provider: str
    model: str
    latency_ms: int


class AllProvidersFailed(Exception):
    pass


def _call(provider: Provider, messages: list[dict]) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=provider.key, base_url=provider.base_url, timeout=20, max_retries=0)
    result = client.chat.completions.create(
        model=provider.model,
        messages=messages,
        max_completion_tokens=1200,  # also covers hidden reasoning tokens
    )
    return (result.choices[0].message.content or "").strip()


def generate(history: list[dict], message: str) -> Reply:
    messages = [{"role": "system", "content": PERSONA}, *history, {"role": "user", "content": message}]
    configured = providers()
    if not configured:
        return Reply(f"(mock) Ada heard: {message}", "mock", "none", 0)
    for provider in configured:
        start = time.perf_counter()
        try:
            text = _call(provider, messages)
            if not text:
                raise ValueError("empty reply")
        except Exception as exc:  # noqa: BLE001 - any provider failure moves on to the next
            LLM_CALLS.labels(provider.name, type(exc).__name__).inc()
            log.warning("provider %s failed: %s", provider.name, type(exc).__name__)
            continue
        elapsed = time.perf_counter() - start
        LLM_CALLS.labels(provider.name, "ok").inc()
        LLM_LATENCY.labels(provider.name).observe(elapsed)
        return Reply(text, provider.name, provider.model, int(elapsed * 1000))
    raise AllProvidersFailed
