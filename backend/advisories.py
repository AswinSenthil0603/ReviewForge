"""Build an offline index from the GitHub Advisory Database source ZIP."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from packaging.utils import canonicalize_name
from packaging.version import Version
from semantic_version import Version as SemVer


def _name(ecosystem, name):
    name = name.strip().lower()
    return canonicalize_name(name) if ecosystem == "pypi" else name


def _version(ecosystem, raw):
    if ecosystem == "pypi":
        return Version(raw.strip())
    # SemVer precedence ignores build metadata. Accept shortened range endpoints.
    value = raw.strip().removeprefix("v").split("+", 1)[0]
    if value.count(".") < 2 and all(part.isdigit() for part in value.split(".")):
        value += ".0" * (2 - value.count("."))
    return SemVer(value)


def _in_range(ecosystem, version, events):
    boundaries = []
    affected = False
    for event in events:
        kind, raw = next(iter(event.items()))
        if kind == "introduced" and raw == "0":
            affected = True
            continue
        if kind == "limit" and raw == "*":
            continue
        boundary = _version(ecosystem, raw)
        if kind == "limit":
            if version >= boundary:
                return False
        else:
            boundaries.append((boundary, kind))
    for boundary, kind in sorted(boundaries):
        if version < boundary or (version == boundary and kind == "last_affected"):
            break
        affected = kind == "introduced"
    return affected


def _matches(ecosystem, raw, parsed, record):
    for exact in record["versions"]:
        if raw == exact:
            return True
        try:
            if parsed == _version(ecosystem, exact):
                return True
        except ValueError:
            continue
    if parsed is None:
        return False
    for events in record["ranges"]:
        try:
            if _in_range(ecosystem, parsed, events):
                return True
        except ValueError:
            # An invalid endpoint cannot safely be treated as an open boundary.
            continue
    return False


def _index(db, archive):
    db.execute("CREATE TABLE affected (ecosystem TEXT, name TEXT, advisory TEXT, data TEXT)")
    latest = ""
    for item in archive.infolist():
        if ("/advisories/github-reviewed/" not in "/" + item.filename
                or not item.filename.endswith(".json")):
            continue
        doc = json.loads(archive.read(item))
        latest = max(latest, doc.get("modified", "")[:10])
        if doc.get("withdrawn"):
            continue
        for affected in doc.get("affected", []):
            package = affected["package"]
            ecosystem = package["ecosystem"].lower()
            if ecosystem not in ("pypi", "npm"):
                continue
            ranges = [r["events"] for r in affected.get("ranges", [])
                      if r["type"] in ("ECOSYSTEM", "SEMVER")]
            versions = affected.get("versions", [])
            if ranges or versions:
                data = json.dumps({"versions": versions, "ranges": ranges})
                db.execute("INSERT INTO affected VALUES (?, ?, ?, ?)",
                           (ecosystem, _name(ecosystem, package["name"]), doc["id"], data))
    count = db.execute("SELECT COUNT(DISTINCT advisory) FROM affected").fetchone()[0]
    if not count:
        raise ValueError("No reviewed PyPI or npm advisories found")
    db.execute("CREATE INDEX packages ON affected(ecosystem, name)")
    db.execute("CREATE TABLE metadata (latest TEXT, total INTEGER)")
    db.execute("INSERT INTO metadata VALUES (?, ?)", (latest or "unknown", count))
    db.commit()


def build(zipfile, output):
    output = Path(output)
    if Path(zipfile).resolve() == output.resolve():
        raise ValueError("Archive and output must differ")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as temp:
        staging = Path(temp.name)
    try:
        with ZipFile(zipfile) as archive, closing(sqlite3.connect(staging)) as db:
            _index(db, archive)
        os.replace(staging, output)
    finally:
        staging.unlink(missing_ok=True)


def _open(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def lookup(path: str, ecosystem: str, name: str, version: str) -> list[str]:
    ecosystem = ecosystem.lower()
    if ecosystem not in ("npm", "pypi"):
        return []
    try:
        parsed = _version(ecosystem, version)
    except ValueError:
        parsed = None
    with closing(_open(path)) as db:
        rows = db.execute("SELECT advisory, data FROM affected WHERE ecosystem=? AND name=?",
                          (ecosystem, _name(ecosystem, name)))
        return sorted({key for key, data in rows
                       if _matches(ecosystem, version, parsed, json.loads(data))})


def describe(path: str) -> str:
    with closing(_open(path)) as db:
        latest, total = db.execute("SELECT latest, total FROM metadata").fetchone()
    return f"{total} GitHub-reviewed PyPI/npm advisories. Latest reviewed archive change {latest}."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zipfile")
    parser.add_argument("output")
    args = parser.parse_args()
    build(args.zipfile, args.output)
    print(describe(args.output))
