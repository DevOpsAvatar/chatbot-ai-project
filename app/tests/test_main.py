from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").status_code == 500  # Intentional failure for Test 1


def test_mock_chat(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200
    assert "hello" in r.json()["reply"]


def test_empty_message_rejected():
    assert client.post("/api/chat", json={"message": ""}).status_code == 422


def test_metrics():
    assert "chatbot_requests_total" in client.get("/metrics").text


def test_ui_and_api_health():
    assert "Ada" in client.get("/").text
    assert client.get("/api/health").status_code == 200
