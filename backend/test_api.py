"""HTTP and migration integration checks, using an isolated PostgreSQL schema."""
import hashlib
import hmac
import json
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

import app


def test_public_endpoints_reject_forgery_without_database(monkeypatch):
    monkeypatch.setenv("APP_URL", "https://testserver")
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "webhook-test-key")
    monkeypatch.setattr(app, "github_login_url", lambda state: "https://github.example/login")
    http = TestClient(app.app, base_url="https://testserver/api/v1/", follow_redirects=False)
    try:
        start = http.get("auth/github/start")
        assert start.status_code == 307
        cookie = start.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
        assert http.get("auth/github/callback?code=valid&state=wrong").status_code == 403
        unsigned = http.post("webhooks/github", json={})
        assert unsigned.status_code == 403
        assert unsigned.headers["cache-control"] == "no-store"
    finally:
        http.close()


@pytest.fixture
def client(monkeypatch):
    dsn = os.getenv("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL API integration tests")
    name = "rf_test_" + uuid4().hex
    schema = sql.Identifier(name)
    with psycopg.connect(dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            monkeypatch.setenv("DATABASE_URL", make_conninfo(dsn, options=f"-c search_path={name}"))
            monkeypatch.setenv("APP_URL", "https://testserver")
            monkeypatch.setenv("GITHUB_OWNER_ID", "42")
            monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "webhook-test-key")
            monkeypatch.setattr(app, "github_login_url", lambda state: "https://github.example/login")
            monkeypatch.setattr(app, "exchange_user", lambda code: 42 if code == "valid" else 21)
            monkeypatch.setattr(app, "list_repos", lambda: [
                {"id": 7, "full_name": "owner/project", "installation_id": 3, "private": True}
            ])
            app.init_db()
            with TestClient(app.app, base_url="https://testserver/api/v1/", follow_redirects=False) as http:
                yield http
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def login(client):
    client.get("auth/github/start")
    response = client.get("auth/github/callback", params={"code": "valid", "state": client.cookies["rf_state"]})
    assert response.status_code == 303
    client.headers["X-CSRF-Token"] = client.get("me").json()["csrf"]


def test_session_and_settings(client):
    assert client.get("me").status_code == 401
    client.get("auth/github/start")
    assert client.get("auth/github/callback?code=valid&state=wrong").status_code == 403
    state = client.cookies["rf_state"]
    assert client.get("auth/github/callback", params={"code": "other", "state": state}).status_code == 403
    login(client)
    assert client.get("repositories").json()["items"][0]["enabled"] is False
    assert client.patch("repositories/7", json={"enabled": True}, headers={"X-CSRF-Token": "bad"}).status_code == 403
    repo = client.put("repositories/7/providers/gemini/consent", json={"allowed": True}).json()
    assert repo["consents"] == {"gemini": True}
    rules = {"rules": ["Check error handling"], "config_version": repo["config_version"]}
    assert client.put("repositories/7/rules", json=rules).status_code == 200
    assert client.put("repositories/7/rules", json=rules).status_code == 409
    assert client.post("auth/logout").status_code == 204
    assert client.get("me").status_code == 401


def test_manual_retry_chat_and_revocation(client, monkeypatch):
    login(client)
    client.get("repositories")
    endpoint = "repositories/7/pulls/1/reviews"
    key = {"Idempotency-Key": "run-1"}
    assert client.post(endpoint, headers=key).status_code == 409
    assert client.patch("repositories/7", json={"enabled": True}).status_code == 200
    run = client.post(endpoint, headers=key).json()
    assert client.post(endpoint, headers=key).json() == run
    assert client.post("repositories/7/pulls/2/reviews", headers=key).status_code == 409
    path = "reviews/" + run["review_id"]
    with app.connect() as conn:
        conn.execute("UPDATE reviews SET state='completed' WHERE id=%s", (run["review_id"],))
        assert conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"] == 2
    request = {"question": "What changed?"}
    job = client.post(path + "/chat", json=request, headers=key)
    assert job.status_code == 202
    assert client.post(path + "/chat", json=request, headers=key).json() == job.json()
    assert len(client.get(path + "/chat").json()["items"]) == 1
    monkeypatch.setattr(app, "list_repos", lambda: [])
    assert client.get("repositories").json()["items"] == []
    assert client.get(path).status_code == 404
    assert client.get(path + "/chat").status_code == 404


def test_webhook_signature_replay_and_deduplication(client):
    login(client)
    client.get("repositories")
    client.patch("repositories/7", json={"enabled": True})
    payload = json.dumps({"action": "opened", "repository": {"id": 7}, "installation": {"id": 3},
                          "number": 1, "pull_request": {"head": {"sha": "a"*40}, "base": {"sha": "b"*40}}}).encode()
    signature = hmac.new(b"webhook-test-key", payload, hashlib.sha256).hexdigest()
    headers = {"X-GitHub-Delivery": "one", "X-GitHub-Event": "pull_request",
               "X-Hub-Signature-256": "sha256=" + signature}
    assert client.post("webhooks/github", content=payload+b" ", headers=headers).status_code == 403
    assert client.post("webhooks/github", content=payload, headers=headers).status_code == 202
    assert client.post("webhooks/github", content=payload, headers=headers).status_code == 204
    headers["X-GitHub-Delivery"] = "two"
    assert client.post("webhooks/github", content=payload, headers=headers).status_code == 204
    assert len(client.get("repositories/7/reviews").json()["items"]) == 1
