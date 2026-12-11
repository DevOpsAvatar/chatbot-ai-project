def test_health(client):
    assert client.get("/health").status_code == 200
    assert client.get("/api/health").status_code == 200


def test_ready_reports_backends(client):
    body = client.get("/api/ready").json()
    assert body["status"] == "ok"
    assert body["database"]["ok"] and body["cache"]["ok"]
    assert body["llm"] == ["mock"]
    assert "version" in body


def test_ready_degraded_when_database_down(client, monkeypatch):
    import main

    monkeypatch.setattr(main.store, "ping", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    r = client.get("/api/ready")
    assert r.status_code == 503 and r.json()["status"] == "degraded"


def test_metrics(client):
    client.get("/health")
    assert "chatbot_requests_total" in client.get("/metrics").text


def test_ui_is_ada_and_locked_down(client):
    r = client.get("/")
    assert "Ada" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self' 'sha256-" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["cache-control"] == "no-cache"


def test_api_responses_are_not_cacheable(client):
    assert client.get("/api/config").headers["cache-control"] == "no-store"


def test_config_reports_invite_requirement(client, monkeypatch):
    assert client.get("/api/config").json()["invite_required"] is False
    monkeypatch.setenv("INVITE_CODE", "letmein")
    assert client.get("/api/config").json()["invite_required"] is True
