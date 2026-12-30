import json
from zipfile import ZipFile

import pytest

from advisories import build, describe, lookup


@pytest.fixture
def index(tmp_path):
    archive = tmp_path / "archive.zip"
    output = tmp_path / "local.sqlite"
    records = [
        {"package": {"name": "Example_name", "ecosystem": "PyPI"},
         "versions": ["3.5.0"],
         "ranges": [{"type": "ECOSYSTEM", "events": [
             {"introduced": "0"}, {"fixed": "1.1"}, {"introduced": "2.0rc1"},
             {"last_affected": "2.2"}]}]},
        {"package": {"name": "@Org/Test", "ecosystem": "npm"},
         "ranges": [{"type": "SEMVER", "events": [
             {"introduced": "1.0.0-alpha"}, {"limit": "1.0.0"}]}]},
    ]
    with ZipFile(archive, "w") as z:
        for category, withdrawn, key in [("github-reviewed", None, "GHSA-a"),
                                         ("github-reviewed", "2026-01-01", "GHSA-b"),
                                         ("unreviewed", None, "GHSA-c")]:
            z.writestr(f"root/advisories/{category}/2025/01/{key}/{key}.json",
                       json.dumps({"modified": "2026-01-02T00:00:00Z", "id": key,
                                   "withdrawn": withdrawn, "affected": records}))
    build(archive, output)
    return str(output)


def test_pypi(index):
    for version in ("0.1", "1.0", "2.0rc1", "2.2", "3.5"):
        assert lookup(index, "pypi", "example.name", version) == ["GHSA-a"]
    for version in ("1.1", "2.0b1", "2.2.post1", "8.0", ">=1"):
        assert not lookup(index, "pypi", "example-name", version)


def test_npm(index):
    assert lookup(index, "npm", "@org/test", "1.0.0-beta+build") == ["GHSA-a"]
    assert not lookup(index, "npm", "@org/test", "1.0.0")
    assert not lookup(index, "npm", "@org/test", "0.9.0")


def test_worker_scan_matches_only_affected_pins(index, monkeypatch):
    from scanners import scan

    monkeypatch.setenv("REVIEWFORGE_ADVISORIES", index)
    monkeypatch.delenv("REVIEWFORGE_SEMGREP_RULES", raising=False)
    findings, notes, metrics = scan({
        "requirements-test.txt": "example-name==1.0\nexample_name==1.1",
        "package.json": '{"dependencies":{"@org/test":"1.0.0-beta"}}',
    })
    assert [(hit["path"], hit["line"]) for hit in findings] == [
        ("requirements-test.txt", 1), ("package.json", 1)
    ]
    assert metrics["dependency_count"] == 3
    assert any("GitHub-reviewed" in note for note in notes)


def test_preserve_existing_on_empty_archive(index, tmp_path):
    empty = tmp_path / "empty.zip"
    with ZipFile(empty, "w"):
        pass
    with pytest.raises(ValueError):
        build(empty, index)
    assert describe(index).startswith("1 GitHub-reviewed")
    assert "2026-01-02" in describe(index)
