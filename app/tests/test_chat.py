import json

import pytest

import cache
import llm
import main


@pytest.fixture
def model(monkeypatch):
    """A fake provider that records every prompt it receives."""
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    calls = []

    def fake(provider, messages):
        calls.append((provider.name, messages))
        return f"reply {len(calls)}"

    monkeypatch.setattr(llm, "_call", fake)
    return calls


def test_mock_mode_without_keys(make_user):
    r = make_user().post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200
    body = r.json()
    assert "hello" in body["reply"] and body["provider"] == "mock"


def test_chat_returns_provider_model_and_latency(make_user, model):
    body = make_user().post("/api/chat", json={"message": "hi"}).json()
    assert body["provider"] == "groq" and body["model"] == "openai/gpt-oss-120b"
    assert isinstance(body["latency_ms"], int) and body["saved"] is True


def test_ada_remembers_earlier_turns(make_user, model):
    c = make_user()
    c.post("/api/chat", json={"message": "My cat is called Biscuit"})
    c.post("/api/chat", json={"message": "What is my cat called?"})
    sent = model[1][1]
    assert sent[0]["role"] == "system" and "Ada" in sent[0]["content"]
    assert [m["content"] for m in sent[1:]] == ["My cat is called Biscuit", "reply 1", "What is my cat called?"]


def test_context_window_is_capped(make_user, model):
    c = make_user()
    for i in range(8):
        c.post("/api/chat", json={"message": f"message {i}"})
    history_sent = model[-1][1][1:-1]
    assert len(history_sent) == main.MAX_CONTEXT


def test_users_never_see_each_others_conversations(make_user, model):
    a, b = make_user("a@example.com"), make_user("b@example.com", name="Bayo")
    a.post("/api/chat", json={"message": "SECRET-ABOUT-A"})
    b.post("/api/chat", json={"message": "hello from B"})
    assert "SECRET-ABOUT-A" not in json.dumps(model[-1][1])
    assert [m["content"] for m in b.get("/api/history").json()["messages"]] == ["hello from B", "reply 2"]
    keys = set(main.cache._data)
    assert {k for k in keys if k.endswith(":ctx")} == {"u:1:ctx", "u:2:ctx"}


def test_context_rebuilt_from_database_when_cache_is_cold(make_user, model, monkeypatch):
    c = make_user()
    c.post("/api/chat", json={"message": "remember the blue door"})
    monkeypatch.setattr(main, "cache", cache.LocalCache())
    c.post("/api/chat", json={"message": "what did I say?"})
    assert "remember the blue door" in json.dumps(model[-1][1])


class DeadCache:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise ConnectionError("valkey down")

        return fail


def test_chat_survives_a_cache_outage(make_user, model, monkeypatch):
    c = make_user()
    monkeypatch.setattr(main, "cache", DeadCache())
    r = c.post("/api/chat", json={"message": "still there?"})
    assert r.status_code == 200 and r.json()["reply"] == "reply 1"


def test_chat_survives_a_database_write_failure(make_user, model, monkeypatch):
    c = make_user()
    monkeypatch.setattr(main.store, "add_messages", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db")))
    r = c.post("/api/chat", json={"message": "hi"})
    assert r.status_code == 200 and r.json()["saved"] is False


def test_fallback_to_second_provider(make_user, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setenv("CEREBRAS_API_KEY", "c")

    def fake(provider, messages):
        if provider.name == "groq":
            raise RuntimeError("429 rate limited")
        return "from cerebras"

    monkeypatch.setattr(llm, "_call", fake)
    body = make_user().post("/api/chat", json={"message": "hi"}).json()
    assert body["provider"] == "cerebras" and body["reply"] == "from cerebras"


def test_all_providers_failing_gives_a_clear_503(make_user, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setattr(llm, "_call", lambda p, m: (_ for _ in ()).throw(RuntimeError("down")))
    r = make_user().post("/api/chat", json={"message": "hi"})
    assert r.status_code == 503 and "try again" in r.json()["detail"].lower()


def test_empty_model_reply_counts_as_failure(make_user, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "g")
    monkeypatch.setattr(llm, "_call", lambda p, m: "")
    assert make_user().post("/api/chat", json={"message": "hi"}).status_code == 503


def test_per_user_rate_limit(make_user, model, monkeypatch):
    monkeypatch.setattr(main, "CHAT_PER_MINUTE", 2)
    c, other = make_user("x@example.com"), make_user("y@example.com")
    codes = [c.post("/api/chat", json={"message": "hi"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert other.post("/api/chat", json={"message": "hi"}).status_code == 200


def test_input_validation(make_user):
    c = make_user()
    assert c.post("/api/chat", json={"message": ""}).status_code == 422
    assert c.post("/api/chat", json={"message": "x" * 1001}).status_code == 422


def test_reset_clears_history_and_context(make_user, model):
    c = make_user()
    c.post("/api/chat", json={"message": "forget me"})
    assert c.post("/api/chat/reset").status_code == 200
    assert c.get("/api/history").json()["messages"] == []
    c.post("/api/chat", json={"message": "fresh start"})
    assert "forget me" not in json.dumps(model[-1][1])


def test_persona_refuses_invented_rumours_about_real_people():
    assert "Never invent rumours" in llm.PERSONA
