"""End-to-end queue checks with GitHub and AI replaced at their module boundaries."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import app
import worker
from test_api import client, login


@pytest.fixture
def project(client, monkeypatch):
    login(client)
    repo = client.get("repositories").json()["items"][0]
    client.patch("repositories/7", json={"enabled": True})
    pr = {"number": 9, "head": {"sha": "a"*40}, "base": {"sha": "b"*40}, "state": "open"}
    gh = worker.github
    monkeypatch.setattr(gh, "get_repo", lambda row: repo)
    monkeypatch.setattr(gh, "list_pulls", lambda row: [deepcopy(pr)])
    monkeypatch.setattr(gh, "get_pull", lambda row, number: deepcopy(pr))
    monkeypatch.setattr(gh, "get_files", lambda row, number: [])
    monkeypatch.setattr(gh, "get_tree", lambda row, sha: [])
    publish = Mock(return_value={"html_url": "https://github.example/review"})
    monkeypatch.setattr(gh, "publish_review", publish)
    analyze = Mock(return_value={"summary": "Reviewed", "body": "Reviewed", "comments": [],
                                 "metrics": {"score": 92}, "architecture": {"nodes": [], "edges": []}})
    monkeypatch.setattr(worker, "analyze", analyze)
    return SimpleNamespace(http=client, pr=pr, analyze=analyze, publish=publish)


def enqueue(project, key="run"):
    response = project.http.post("repositories/7/pulls/9/reviews", headers={"Idempotency-Key": key})
    assert response.status_code == 202
    return response.json()["review_id"]


def test_manual_review_and_chat(project, monkeypatch):
    run = enqueue(project)
    assert enqueue(project) == run
    assert worker.cycle()
    assert not worker.cycle()
    detail = project.http.get("reviews/" + run).json()
    assert detail["state"] == "completed"
    assert detail["result"]["url"] == "https://github.example/review"
    assert detail["head_sha"] == project.pr["head"]["sha"]
    project.publish.assert_called_once()
    assert run in project.publish.call_args.args[-1]
    history = project.http.get("repositories/7/reviews").json()["items"]
    assert history[0]["result"]["metrics"] == {"score": 92}
    assert project.http.get("repositories/7/analytics").json()["items"][0]["review_id"] == run
    chat = f"reviews/{run}/chat"
    monkeypatch.setattr(worker, "answer", lambda *args: "Check the tests")
    assert project.http.post(chat, json={"question": "Next?"}, headers={"Idempotency-Key": "msg"}).status_code == 202
    worker.chat()
    assert project.http.get(chat).json()["items"][0]["answer"] == "Check the tests"
    assert enqueue(project, key="explicit-rerun") != run


def test_webhook_and_polling_share_identity(project):
    payload = {"action": "opened", "repository": {"id": 7}, "installation": {"id": 3},
               "number": 9, "pull_request": project.pr}
    project.pr["draft"] = True
    assert app.ingest(payload, "pull_request", "draft") == 204
    worker.reconcile()
    assert not worker.cycle()
    project.pr["draft"] = False
    payload["action"] = "ready_for_review"
    assert app.ingest(payload, "pull_request", "ready") == 202
    worker.reconcile()
    worker.reconcile()
    assert worker.cycle()
    assert not worker.cycle()
    project.publish.assert_called_once()
    project.pr["base"]["sha"] = "c"*40
    worker.reconcile()
    assert worker.cycle()
    assert project.publish.call_count == 2


def test_consent_rechecked_during_analysis_and_wait_recovered(project):
    path = "repositories/7/providers/gemini/consent"
    project.http.put(path, json={"allowed": True})
    run = enqueue(project)
    observed = []

    def policy(repo, files, tree, fetch, refresh):
        assert repo["consents"]["gemini"]
        if not observed:
            project.http.put(path, json={"allowed": False})
        observed.append(refresh()["consents"]["gemini"])
        if not observed[-1]:
            raise worker.Waiting("No approved model")
        return {"body": "Approved", "comments": []}

    project.analyze.side_effect = policy
    assert worker.cycle()
    assert project.http.get("reviews/" + run).json()["state"] == "waiting"
    project.publish.assert_not_called()
    assert not worker.cycle()
    project.http.put(path, json={"allowed": True})
    worker.update("UPDATE reviews SET retry_at=now() WHERE id=%s", (run,))
    assert worker.cycle()
    assert observed == [False, True]
    project.publish.assert_called_once()


def test_recovery_reuses_prepared_review_and_publication_marker(project):
    run = enqueue(project)
    assert worker.claim()["attempts"] == 1
    assert worker.claim() is None
    worker.update("UPDATE reviews SET updated_at=now()-interval '1 hour' WHERE id=%s", (run,))
    project.publish.side_effect = [TimeoutError(), {"html_url": "https://github.example/review"}]
    assert worker.cycle()
    assert project.http.get("reviews/" + run).json()["state"] == "waiting"
    worker.update("UPDATE reviews SET retry_at=now() WHERE id=%s", (run,))
    assert worker.cycle()
    first, second = project.publish.call_args_list
    assert first.args[-1] == second.args[-1]
    project.analyze.assert_called_once()
    assert project.http.get("reviews/" + run).json()["state"] == "completed"


def test_revision_change_blocks_publication(project):
    run = enqueue(project)

    def move_head(*args):
        project.pr["head"]["sha"] = "d"*40
        return {"body": "Outdated", "comments": []}

    project.analyze.side_effect = move_head
    assert worker.cycle()
    assert project.http.get("reviews/" + run).json()["state"] == "superseded"
    project.publish.assert_not_called()


def test_five_repositories_ten_pulls_and_replayed_sync(project, monkeypatch):
    for repo_id in range(8, 12):
        worker.update("""INSERT INTO repos(id,full_name,installation_id,private,enabled)
                         VALUES (%s,%s,3,true,true)""", (repo_id, f"owner/project{repo_id}"))
    monkeypatch.setattr(worker.github, "get_repo", lambda repo: repo)
    monkeypatch.setattr(worker.github, "list_pulls",
                        lambda repo: [dict(project.pr, number=n) for n in (9, 10)])
    worker.reconcile()
    worker.reconcile()
    assert worker.one("SELECT count(*) AS total FROM reviews")["total"] == 10
    for _ in range(10):
        assert worker.cycle()
    assert not worker.cycle()
    assert project.publish.call_count == 10
    assert worker.one("SELECT count(*) AS total FROM reviews WHERE state='completed'")["total"] == 10
