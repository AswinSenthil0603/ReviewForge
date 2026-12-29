import hashlib
import hmac

import httpx
import pytest

import github_adapter as gh


REPO = {"id": 11, "installation_id": 7, "private": True, "full_name": "me/demo"}
SHA = "a" * 40


def test_signature(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "example")
    sig = "sha256=" + hmac.new(b"example", b"body", hashlib.sha256).hexdigest()
    assert gh.verify_signature(b"body", sig)
    assert not gh.verify_signature(b"other", sig)
    assert not gh.verify_signature(b"body", "")
    assert not gh.verify_signature(b"body", "é")


def test_discovery(monkeypatch):
    monkeypatch.setenv("GITHUB_OWNER_ID", "5")
    monkeypatch.setenv("GITHUB_APP_ID", "9")
    monkeypatch.delenv("GITHUB_INSTALLATION_IDS", raising=False)
    monkeypatch.setattr(gh, "_tokens", {})
    monkeypatch.setattr(gh, "_app_token", lambda: "app")
    owned = {"id": 7, "account": {"id": 5}}

    def respond(request):
        path = request.url.path
        if path == "/app/installations":
            data = [owned, {"id": 8, "account": {"id": 6}}]
        elif path == "/app/installations/7":
            data = owned
        elif path == "/app/installations/7/access_tokens":
            data = {"token": "test"}
        else:
            assert path == "/installation/repositories"
            assert request.headers["authorization"] == "Bearer test"
            first = request.url.params["page"] == "1"
            data = {"repositories": [{"owner": {"id": 6}}] * 100 if first
                    else [{**REPO, "owner": {"id": 5}}]}
        return httpx.Response(200, json=data)

    with httpx.Client(transport=httpx.MockTransport(respond)) as session:
        monkeypatch.setattr(gh, "_session", session)
        assert gh.list_repos() == [REPO]


def test_visibility_change(monkeypatch):
    monkeypatch.setattr(gh, "get_repo", lambda repo: {**repo, "private": False})
    with pytest.raises(PermissionError):
        gh.get_pull(REPO, 1)


def test_idempotent_publish(monkeypatch):
    monkeypatch.setattr(gh, "_access", lambda repo, write=False: ("/repos/me/demo", "fake"))
    monkeypatch.setattr(gh, "_bot_login", lambda: "demo[bot]")
    pull = {"head": {"sha": SHA}, "state": "open"}
    monkeypatch.setattr(gh, "get_pull", lambda repo, number: pull)
    reviews = [{"commit_id": SHA, "user": {"login": "other"}, "body": "<!-- run:1 -->"}]

    def request(path, token, params=None, payload=None):
        if payload is None:
            return reviews
        assert payload["event"] == "COMMENT"
        reviews.append({**payload, "user": {"login": "demo[bot]"}})
        return reviews[-1]

    monkeypatch.setattr(gh, "_request", request)
    args = (REPO, 1, SHA, "summary", [], "<!-- run:1 -->")
    assert gh.publish_review(*args) == gh.publish_review(*args)
    assert len(reviews) == 2
    pull["state"] = "closed"
    with pytest.raises(ValueError):
        gh.publish_review(REPO, 1, SHA, "summary", [], "<!-- run:2 -->")


def test_single_repository_scope(monkeypatch):
    monkeypatch.setenv("REVIEWFORGE_REPOSITORY", "me/ReviewForge")
    monkeypatch.setenv("GITHUB_OWNER_ID", "5")
    installation = {"account": {"id": 5}, "repository_selection": "all"}
    assert not gh._owned(installation)
    installation["repository_selection"] = "selected"
    assert gh._owned(installation)
    assert gh._selected("me/reviewforge")
    with pytest.raises(PermissionError):
        gh._access(REPO, write=True)
