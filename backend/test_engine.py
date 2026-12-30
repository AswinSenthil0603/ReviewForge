import json

import httpx
import pytest

import engine


@pytest.fixture
def repo(monkeypatch):
    for name in ("GEMINI", "GROQ"):
        monkeypatch.setenv(name + "_MODEL", "test")
        monkeypatch.setenv(name + "_API_KEY", "fixture")
        monkeypatch.setenv(name + "_FREE_ONLY", "true")
    monkeypatch.setenv("OLLAMA_MODEL", "test")
    return {"id": 17, "private": True, "provider_order": ["gemini", "groq", "ollama"],
            "consents": {"gemini": True, "groq": True}, "rules": []}


def response(data):
    return httpx.Response(200, request=httpx.Request("POST", "https://example.invalid"),
                          json={"choices": [{"message": {"content": json.dumps(data)}}]})


def test_recheck_consent_after_quota(monkeypatch, repo):
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        if len(calls) == 1:
            return httpx.Response(429, request=httpx.Request("POST", url))
        return response({"answer": "local"})

    monkeypatch.setattr(engine.httpx, "post", post)
    fresh = [repo, dict(repo, consents={}), repo]
    assert engine.answer(repo, {}, "question", lambda: fresh.pop(0)) == "local"
    assert calls == [engine.ENDPOINTS["gemini"], engine.ENDPOINTS["ollama"]]


def test_queue_without_allowed_capacity(monkeypatch, repo):
    monkeypatch.setenv("GEMINI_FREE_ONLY", "false")
    monkeypatch.delenv("OLLAMA_MODEL")
    monkeypatch.setattr(engine.httpx, "post", lambda *a, **kw: pytest.fail("unexpected request"))
    with pytest.raises(engine.Waiting):
        engine.answer(repo, {}, "question", lambda: dict(repo, consents={"gemini": True}))


def test_review_anchors_and_context(monkeypatch, repo):
    finding = {"path": "a.py", "line": 7, "severity": "medium", "category": "bug",
               "explanation": "Wrong value", "replacement": "x = 3"}
    data = {"summary": "Changes x", "findings": [finding, dict(finding, line=6),
            dict(finding, path="b.py"), dict(finding, line=True), None],
            "documentation": "Update docs", "tests": "assert x == 3"}
    monkeypatch.setattr(engine.httpx, "post", lambda *a, **kw: response(data))
    monkeypatch.setattr(engine.scanners, "scan", lambda sources: ([], [], {}))
    tree = [{"path": path, "type": "blob"} for path in ("a.py", "b.py", ".env")]
    files = [{"filename": "a.py", "patch": "@@ -6,2 +6,2 @@\n import b\n-x = 1\n+x = 2"},
             {"filename": ".env", "patch": "+hidden"}]
    sources = {"a.py": "import b\nx = 2", "b.py": "foo = 1"}
    result = engine.analyze(repo, files, tree, sources.__getitem__, lambda: repo)
    assert result["findings"] == [finding]
    assert result["architecture"]["edges"] == [["a.py", "b.py"]]
    assert "hidden" not in result["diff"]
    assert "suggestion\nx = 3" in result["comments"][0]["body"]
    assert "assert x == 3" in result["body"]


@pytest.mark.parametrize("indent,proposed", [
    ("    ", ""), ("        ", "    "), ("\t", "    "), ("    ", "    "), ("", "    "),
])
def test_suggestion_keeps_diff_indent(monkeypatch, repo, indent, proposed):
    patch = "@@ -1 +1 @@\n-old\n+new\n@@ -9 +9 @@\n-old\n+" + indent + "price = a + b"
    finding = {"path": "price.py", "line": 9, "severity": "high", "category": "bug",
               "explanation": "Subtract the discount", "replacement": proposed + "price = a - b"}
    monkeypatch.setattr(engine, "_ask", lambda *args: ("test", {"summary": "Fix", "findings": [finding]}))
    monkeypatch.setattr(engine.scanners, "scan", lambda sources: ([], [], {}))
    result = engine.analyze(repo, [{"filename": "price.py", "patch": patch}],
                            [{"path": "price.py", "type": "blob"}], lambda path: "", lambda: repo)
    expected = indent + "price = a - b"
    assert result["findings"][0]["replacement"] == expected
    assert result["comments"][0]["body"].endswith("```suggestion\n" + expected + "\n```")


@pytest.mark.parametrize("unsafe", ["  ", "a\nb", "a\rb", "```", "x" * 500])
def test_invalid_suggestions_remain_blocked(unsafe):
    item = {"path": "x.py", "line": 1, "severity": "medium",
            "explanation": "Fix calculation", "replacement": unsafe}
    finding, = engine._validate([item], {"x.py": {1: "    "}}, {}, model=True)
    assert "replacement" not in finding
