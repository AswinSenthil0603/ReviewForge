"""Local review checks, without executing repository code.

Set REVIEWFORGE_ADVISORIES to an offline SQLite index or a JSON file containing
[{"ecosystem":"npm","name":"example","version":"1.0.0","id":"LOCAL-1"}].
For Semgrep, set REVIEWFORGE_SEMGREP_IMAGE to a local digest-pinned image
and REVIEWFORGE_SEMGREP_RULES to a trusted local YAML file outside the repo.
"""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile
import uuid

import advisories


_SECRET = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"
    r"|(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-)[\w-]{10,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|(?i:bearer)\s+[\w./+=-]{6,}"
    r"|\b[a-zA-Z]{1,32}://[^\s/@:]+:[^\s/@]+@"
    r"|(?i:\b[\w-]*(?:api[_-]?key|secret|token|password|passwd|authorization|access[_-]?key))"
    r"""["']?\s*[:=]\s*(?:(?i:bearer)\s+[\w./+=-]+|"[^"\n]+"|'[^'\n]+'|[^\s,;]+)"""
)
_BRANCH = re.compile(r"\b(?:if|elif|for|while|case|catch|except|and|or)\b|&&|\|\|")
_PIN = re.compile(r"^\s*([\w.-]+)(?:\[[^\]]+\])?\s*==\s*([\w.+-]+)")


def redact(text: str) -> str:
    return _SECRET.sub(lambda m: "[REDACTED]" + "\n" * m[0].count("\n"), text)


def _pins(path, source):
    name = Path(path).name.lower()
    if name.startswith("requirements") and name.endswith(".txt"):
        for line, text in enumerate(source.splitlines(), 1):
            match = _PIN.match(text)
            if match:
                yield "pypi", match[1], match[2], line
    elif name == "package.json":
        manifest = json.loads(source)
        locations = {}
        for line, text in enumerate(source.splitlines(), 1):
            for key in re.findall(r'"([^"]+)"\s*:', text):
                locations[key] = line
        for key in ("dependencies", "devDependencies", "optionalDependencies"):
            for package, version in manifest.get(key, {}).items():
                if isinstance(version, str) and re.fullmatch(r"\d+\.\d+\.\d+[\w.+-]*", version):
                    yield "npm", package, version, locations.get(package, 1)


def _key(ecosystem, name, version):
    if ecosystem == "pypi":
        name = re.sub(r"[-_.]+", "-", name)
    return ecosystem, name.lower(), version


def _advisories(notes):
    location = os.getenv("REVIEWFORGE_ADVISORIES")
    if location:
        try:
            if Path(location).suffix.lower() in {".sqlite", ".db"}:
                notes.append(advisories.describe(location))
                return lambda ecosystem, name, version: advisories.lookup(location, ecosystem, name, version)
            entries = json.loads(Path(location).read_text(encoding="utf-8"))
            index = {}
            for item in entries:
                key = _key(item["ecosystem"], item["name"], item["version"])
                index.setdefault(key, []).append(item["id"])
            return lambda ecosystem, name, version: index.get(_key(ecosystem, name, version), [])
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
            notes.append("Invalid offline advisory file.")
    notes.append("Offline advisory matching unavailable.")
    return None


def _semgrep(sources, findings, notes):
    image = os.getenv("REVIEWFORGE_SEMGREP_IMAGE", "")
    executable = os.getenv("REVIEWFORGE_SEMGREP_BIN", "")
    rules = os.getenv("REVIEWFORGE_SEMGREP_RULES")
    if not rules or not (executable or re.fullmatch(r"[\w./:-]+@sha256:[a-f0-9]{64}", image)):
        notes.append("Semgrep skipped. Configure a scanner and trusted local rules.")
        return
    name = "reviewforge-" + uuid.uuid4().hex
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "rules.yml").write_bytes(Path(rules).read_bytes())
            folder = root / "src"
            folder.mkdir()
            originals = {}
            for index, (path, source) in enumerate(sources.items()):
                suffix = Path(path).suffix
                if not re.fullmatch(r"\.\w{1,20}", suffix):
                    notes.append("Semgrep skipped files without a recognized extension.")
                    continue
                filename = f"file{index}{suffix}"
                originals[filename] = path
                (folder / filename).write_text(source, encoding="utf-8")
            command = [
                "docker", "run", "--rm", "--pull=never", "--name", name,
                "--network=none", "--read-only", "--cap-drop=ALL",
                "--security-opt=no-new-privileges", "--cpus=1", "--memory=768m",
                "--pids-limit=96", "--tmpfs", "/tmp:size=128m", "-e", "HOME=/tmp",
                "-v", f"{root}:/snapshot:ro", "--workdir", "/snapshot",
                "--entrypoint", "semgrep", image, "scan", "--json", "--metrics=off",
                "--disable-version-check", "--jobs=1", "--timeout=5", "--config=rules.yml", "src",
            ]
            if executable:
                result = _native_semgrep(executable, root)
            else:
                result = _docker_semgrep(command, name)
            report = json.loads(result.stdout)
            if report.get("errors"):
                notes.append("Semgrep reported incomplete analysis.")
            scanned = report.get("paths", {}).get("scanned", [])
            notes.append(f"Semgrep scanned {len(scanned)} files with local rules.")
            for hit in report["results"]:
                path = originals[Path(hit["path"]).name]
                level = {"ERROR": "high", "WARNING": "medium"}.get(hit["extra"]["severity"], "low")
                message = hit["extra"].get("message", "")
                findings.append(dict(path=path, line=int(hit["start"]["line"]), severity=level,
                                     category="semgrep", explanation=f"Review rule {hit['check_id']}. {message}".strip()))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):
        notes.append("Semgrep unavailable or incomplete.")


def _native_semgrep(executable, root):
    binary = Path(executable)
    if not binary.is_absolute() or not binary.is_file():
        raise ValueError("Semgrep requires an absolute executable path")
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
           if key in os.environ}
    env.update(HOME=str(root), USERPROFILE=str(root), APPDATA=str(root), LOCALAPPDATA=str(root),
               PATH=os.pathsep.join([str(binary.parent), os.defpath]), TEMP=str(root), TMP=str(root),
               PYTHONUTF8="1", SEMGREP_SEND_METRICS="off", SEMGREP_ENABLE_VERSION_CHECK="0")
    return subprocess.run([str(binary), "scan", "--json", "--metrics=off", "--disable-version-check",
                           "--no-git-ignore", "--jobs=1", "--timeout=5", "--max-memory=512",
                           "--config=rules.yml", "src"], cwd=root, env=env, stdin=subprocess.DEVNULL,
                          timeout=60, capture_output=True, check=True)


def _docker_semgrep(command, name):
    try:
        return subprocess.run(command, timeout=60, capture_output=True, check=True)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], timeout=10, capture_output=True)
        raise


def scan(sources: dict[str, str]) -> tuple[list[dict], list[str], dict]:
    findings = []
    notes = ["Dependency checks cover exact requirements*.txt and package.json pins only.",
             "Complexity counts branch keywords. Duplicate checks compare eight consecutive lines."]
    lookup = _advisories(notes)
    metrics = dict(dependency_count=0, complexity=0, duplicate_blocks=0, secret_count=0)
    blocks = set()
    for path, source in sources.items():
        def add(line, severity, category, explanation):
            findings.append(dict(path=path, line=line, severity=severity,
                                 category=category, explanation=explanation))

        cursor, line = 0, 1
        for match in _SECRET.finditer(source):
            line += source.count("\n", cursor, match.start())
            cursor = match.start()
            metrics["secret_count"] += 1
            add(line, "high", "secret", "Possible credential. Remove it and rotate if valid.")
        try:
            for ecosystem, package, version, line in _pins(path, source):
                metrics["dependency_count"] += 1
                if lookup:
                    matches = lookup(ecosystem, package, version)
                    if matches:
                        add(line, "high", "dependency",
                            f"{package} {version} matches offline advisories: {', '.join(matches)}.")
        except sqlite3.Error:
            notes.append("Offline advisory lookup failed.")
        except (ValueError, TypeError, AttributeError, RecursionError):
            notes.append("Could not parse a dependency manifest.")
        if Path(path).suffix.lower() in {".md", ".txt", ".json", ".yaml", ".yml", ".lock"}:
            continue
        metrics["complexity"] += 1 + len(_BRANCH.findall(source))
        lines = [line.strip() for line in source.splitlines()]
        index = 0
        while index + 8 <= len(lines):
            block = tuple(lines[index:index + 8])
            if all(block) and len(set(block)) >= 5 and sum(map(len, block)) >= 100:
                if block in blocks:
                    add(index + 1, "low", "duplication", "Repeated block. Consider extracting shared logic.")
                    metrics["duplicate_blocks"] += 1
                    index += 8
                    continue
                blocks.add(block)
            index += 1
    _semgrep(sources, findings, notes)
    return findings, list(dict.fromkeys(notes)), metrics
