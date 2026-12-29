import json
from types import SimpleNamespace

import pytest

import scanners


@pytest.fixture(autouse=True)
def clean_config(monkeypatch):
    for name in ("ADVISORIES", "SEMGREP_IMAGE", "SEMGREP_RULES"):
        monkeypatch.delenv("REVIEWFORGE_" + name, raising=False)


def test_secrets():
    source = ('x = 0\npassword = "hidden phrase"\nAuthorization: Bearer abc123456\n'
              '-----BEGIN PRIVATE KEY-----\nmaterial\n-----END PRIVATE KEY-----')
    clean = scanners.redact(source)
    assert clean.count("\n") == source.count("\n")
    issues, _, metrics = scanners.scan({"main.py": source})
    assert [item["line"] for item in issues] == [2, 3, 4]
    assert metrics["secret_count"] == 3
    for value in ("hidden phrase", "abc123456", "material"):
        assert value not in clean + str(issues)


def test_advisories(monkeypatch, tmp_path):
    path = tmp_path / "db.json"
    path.write_text(json.dumps([dict(ecosystem="pypi", name="demo-lib", version="1", id="LOCAL")]))
    monkeypatch.setenv("REVIEWFORGE_ADVISORIES", str(path))
    issues, notes, metrics = scanners.scan({
        "requirements.txt": "# pins\nDemo_Lib==1",
        "package.json": '{"dependencies":{"pkg":"2.0.0","unpinned":"^3.1.0"}}',
        "broken/package.json": "{",
    })
    assert metrics["dependency_count"] == 2
    assert issues[0]["line"] == 2 and "LOCAL" in issues[0]["explanation"]
    assert any("parse" in note for note in notes)


def test_duplicate():
    body = "\n".join(f"if value{n}: print(value{n})" for n in range(8))
    issues, _, metrics = scanners.scan({"a.py": body, "b.py": body})
    assert metrics["duplicate_blocks"] == 1
    assert issues[0]["path"] == "b.py"
    assert metrics["complexity"] == 18


def test_isolated_scan(monkeypatch, tmp_path):
    rules = tmp_path / "rules.yml"
    rules.write_text("rules: []")
    monkeypatch.setenv("REVIEWFORGE_SEMGREP_RULES", str(rules))
    monkeypatch.setenv("REVIEWFORGE_SEMGREP_IMAGE", "example@sha256:" + "a" * 64)

    def run(args, **kwargs):
        assert "--network=none" in args and "--pull=never" in args
        assert kwargs["timeout"] == 60 and "--read-only" in args
        hit = dict(path="src/file0.py", start={"line": 1}, check_id="example",
                   extra={"severity": "WARNING"})
        return SimpleNamespace(stdout=json.dumps({"results": [hit]}))

    monkeypatch.setattr(scanners.subprocess, "run", run)
    issues, _, _ = scanners.scan({"lib/demo.py": "print(1)"})
    assert issues[0]["path"] == "lib/demo.py" and issues[0]["severity"] == "medium"
