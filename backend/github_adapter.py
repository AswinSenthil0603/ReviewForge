"""Synchronous GitHub App integration. Tokens stay in server memory."""
import base64
import hashlib
import hmac
import os
import re
import threading
import time
from functools import lru_cache
from urllib.parse import quote, urlencode

import httpx
import jwt

API = "https://api.github.com"
_session = httpx.Client(timeout=20, follow_redirects=False)
_tokens = {}
_lock = threading.Lock()


def _env(key):
    value = os.environ.get(key, "").strip()
    if not value:
        raise RuntimeError(f"Missing {key}")
    return value


def verify_signature(body: bytes, signature: str) -> bool:
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    if not secret or not signature or not signature.isascii():
        return False
    mac = hmac.new(secret.encode(), body, hashlib.sha256)
    return hmac.compare_digest("sha256=" + mac.hexdigest(), signature)


def github_login_url(state: str) -> str:
    params = urlencode({"client_id": _env("GITHUB_CLIENT_ID"), "state": state})
    return "https://github.com/login/oauth/authorize?" + params


def exchange_user(code: str) -> int:
    result = _session.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        data={"client_id": _env("GITHUB_CLIENT_ID"),
              "client_secret": _env("GITHUB_CLIENT_SECRET"), "code": code},
    ).raise_for_status().json()
    if not result.get("access_token"):
        raise PermissionError("GitHub sign-in failed")
    return int(_request("/user", result["access_token"])["id"])


def _request(path, token, *, params=None, payload=None):
    response = _session.request(
        "GET" if payload is None else "POST",
        API + path,
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json"},
        params=params, json=payload,
    )
    return response.raise_for_status().json()


def _pages(path, token, key=None, **params):
    page = 1
    while True:
        data = _request(path, token, params={**params, "page": page, "per_page": 100})
        items = data[key] if key else data
        yield from items
        if len(items) < 100:
            return
        page += 1


def _app_token():
    now = int(time.time())
    key = _env("GITHUB_PRIVATE_KEY").replace("\\n", "\n")
    return jwt.encode(
        {"iat": now - 60, "exp": now + 480, "iss": _env("GITHUB_APP_ID")},
        key, algorithm="RS256",
    )


def _allowed_ids():
    raw = os.getenv("GITHUB_INSTALLATION_IDS", "")
    return {int(item) for item in raw.split(",") if item.strip()}


def _owned(record):
    if record["account"]["id"] != int(_env("GITHUB_OWNER_ID")) or record.get("suspended_at"):
        return False
    if os.getenv("REVIEWFORGE_REPOSITORY") and record.get("repository_selection") != "selected":
        return False
    return True


def _selected(name):
    target = os.getenv("REVIEWFORGE_REPOSITORY", "").strip()
    return not target or target.casefold() == name.casefold()


def _token(installation_id, repo_id=None, write=False):
    installation_id = int(installation_id)
    allowed = _allowed_ids()
    if allowed and installation_id not in allowed:
        raise PermissionError("Installation not selected")
    cache_key = (_env("GITHUB_OWNER_ID"), _env("GITHUB_APP_ID"),
                 installation_id, repo_id, write)
    with _lock:
        expiry, token = _tokens.get(cache_key, (0, None))
        if time.monotonic() < expiry:
            return token
        app = _app_token()
        path = f"/app/installations/{installation_id}"
        if not _owned(_request(path, app)):
            raise PermissionError("Installation unavailable")
        permissions = {"metadata": "read"}
        payload = {"permissions": permissions}
        if repo_id is not None:
            payload["repository_ids"] = [int(repo_id)]
            permissions.update(contents="read", pull_requests="write" if write else "read")
        token = _request(path + "/access_tokens", app, payload=payload)["token"]
        _tokens[cache_key] = (time.monotonic() + 300, token)
        return token


def list_repos() -> list[dict]:
    selected = _allowed_ids()
    if not selected:
        selected = {record["id"] for record in _pages("/app/installations", _app_token())
                    if _owned(record)}
    repos = []
    for installation in sorted(selected):
        token = _token(installation)
        visible = list(_pages("/installation/repositories", token, "repositories"))
        if os.getenv("REVIEWFORGE_REPOSITORY") and len(visible) != 1:
            raise PermissionError("Select only the configured repository in GitHub App settings")
        for repo in visible:
            if repo["owner"]["id"] == int(_env("GITHUB_OWNER_ID")) and _selected(repo["full_name"]):
                repos.append({"id": repo["id"], "full_name": repo["full_name"],
                              "installation_id": installation, "private": repo["private"]})
    return repos


def _access(repo, write=False):
    name = repo["full_name"]
    if not _selected(name):
        raise PermissionError("Repository outside the configured scope")
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", name) or name.split("/")[1] in (".", ".."):
        raise ValueError("Invalid repository name")
    return "/repos/" + name, _token(repo["installation_id"], repo["id"], write)


def get_repo(repo):
    path, token = _access(repo)
    current = _request(path, token)
    if (current["id"] != int(repo["id"])
            or current["owner"]["id"] != int(_env("GITHUB_OWNER_ID"))):
        raise PermissionError("Repository ownership changed")
    return current


def _check_repo(repo):
    current = get_repo(repo)
    if current["private"] != repo["private"]:
        raise PermissionError("Repository visibility changed. Refresh repositories.")


def list_pulls(repo: dict) -> list[dict]:
    _check_repo(repo)
    path, token = _access(repo)
    return list(_pages(path + "/pulls", token, state="open"))


def get_pull(repo, number):
    _check_repo(repo)
    path, token = _access(repo)
    return _request(f"{path}/pulls/{int(number)}", token)


def get_files(repo, number):
    path, token = _access(repo)
    return list(_pages(f"{path}/pulls/{int(number)}/files", token))


def _commit(sha):
    if not re.fullmatch("[0-9a-fA-F]{40}", sha):
        raise ValueError("Expected full commit SHA")
    return sha


def get_tree(repo, sha):
    path, token = _access(repo)
    data = _request(f"{path}/git/trees/{_commit(sha)}", token, params={"recursive": "1"})
    if data.get("truncated"):
        raise ValueError("Repository tree exceeds GitHub response limits")
    return data["tree"]


def get_content(repo, sha, path):
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise ValueError("Invalid source path")
    prefix, token = _access(repo)
    data = _request(f"{prefix}/contents/{quote(path, safe='/')}", token,
                    params={"ref": _commit(sha)})
    if not isinstance(data, dict) or data.get("encoding") != "base64":
        raise ValueError("Expected a base64-encoded source file")
    return base64.b64decode(data["content"]).decode("utf-8")


@lru_cache(maxsize=1)
def _bot_login():
    return _request("/app", _app_token())["slug"] + "[bot]"


def publish_review(repo, number, sha, body, comments, marker):
    """The job queue serializes publishers per PR. Reconcile uncertain POSTs on retry."""
    if not marker.strip():
        raise ValueError("Review marker required")
    path, token = _access(repo, write=True)
    endpoint = f"{path}/pulls/{int(number)}/reviews"
    login = _bot_login()
    for review in _pages(endpoint, token):
        if (review.get("commit_id") == sha and marker in (review.get("body") or "")
                and (review.get("user") or {}).get("login") == login):
            return review
    pull = get_pull(repo, number)
    if pull["state"] != "open" or pull["head"]["sha"] != sha:
        raise ValueError("Pull request closed or superseded")
    if marker not in body:
        body += "\n\n" + marker
    payload = {"event": "COMMENT", "commit_id": _commit(sha),
               "body": body, "comments": comments}
    return _request(endpoint, token, payload=payload)
