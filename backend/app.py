"""ReviewForge same-origin HTTP API."""
import asyncio
import hashlib
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4, uuid5

import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from db import connect, init_db
from github_adapter import exchange_user, github_login_url, list_pulls, list_repos, verify_signature


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
api = APIRouter(prefix="/api/v1")
Provider = Literal["gemini", "groq", "ollama"]


@app.middleware("http")
async def response_policy(request, call_next):
    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def error(status, message):
    return JSONResponse({"code": f"http_{status}", "message": message,
                         "request_id": str(uuid4())}, status_code=status)


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    return error(exc.status_code, exc.detail)


@app.exception_handler(RequestValidationError)
async def input_error(request, exc):
    return error(422, "Invalid request parameters")


@app.exception_handler(httpx.HTTPError)
async def github_error(request, exc):
    return error(502, "GitHub request failed")


@app.exception_handler(PermissionError)
async def permission_error(request, exc):
    return error(403, "GitHub access denied")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def set_cookie(response, name, value, seconds):
    response.set_cookie(name, value, max_age=seconds, httponly=True, samesite="lax",
                        secure=os.environ["APP_URL"].startswith("https://"))


def session_id(request):
    return f"{int(os.environ['GITHUB_OWNER_ID'])}:{digest(request.cookies.get('rf_session', ''))}"


def owner(request: Request):
    with connect() as conn:
        row = conn.execute("SELECT csrf FROM sessions WHERE id=%s AND expires_at>now()",
                           (session_id(request),)).fetchone()
    if not row:
        raise HTTPException(401, "Sign in with GitHub")
    if request.method != "GET":
        supplied = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(supplied.encode(), row["csrf"].encode()):
            raise HTTPException(403, "Invalid CSRF token")
    return {"id": int(os.environ["GITHUB_OWNER_ID"]), "csrf": row["csrf"]}


@api.get("/auth/github/start")
def login():
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(github_login_url(state))
    set_cookie(response, "rf_state", state, 600)
    return response


@api.get("/auth/github/callback")
def callback(request: Request, state: str, code: str):
    saved = request.cookies.get("rf_state", "")
    if not saved or not secrets.compare_digest(saved.encode(), state.encode()):
        raise HTTPException(403, "Invalid OAuth state")
    owner_id = int(os.environ["GITHUB_OWNER_ID"])
    if exchange_user(code) != owner_id:
        raise HTTPException(403, "Owner access required")
    token = secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at<=now() OR id=%s", (session_id(request),))
        conn.execute("INSERT INTO sessions(id,csrf,expires_at) VALUES (%s,%s,now()+interval '8 hours')",
                     (f"{owner_id}:{digest(token)}", secrets.token_urlsafe(32)))
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("rf_state")
    set_cookie(response, "rf_session", token, 28800)
    return response


private = APIRouter(dependencies=[Depends(owner)])


@private.get("/me")
def me(profile: dict = Depends(owner)):
    return profile


@private.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response):
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE id=%s", (session_id(request),))
    response.delete_cookie("rf_session")


def page(rows, cursor=0, limit=100):
    return {"items": rows[:limit], "next_cursor": cursor + limit if len(rows) > limit else None}


def required(row):
    if not row:
        raise HTTPException(404, "Resource unavailable")
    return row

def repository(conn, repo_id, lock=False):
    sql = "SELECT * FROM repos WHERE id=%s AND accessible"
    return required(conn.execute(sql + (" FOR UPDATE" if lock else ""), (repo_id,)).fetchone())


def revoke(conn, ids):
    if not ids:
        return
    conn.execute("""UPDATE repos SET accessible=false, enabled=false, consents='{}',
                    config_version=config_version+1 WHERE id=ANY(%s) AND accessible""", (ids,))
    conn.execute("""UPDATE reviews SET state='cancelled', stage='access revoked', updated_at=now()
                    WHERE repo_id=ANY(%s) AND state IN ('queued','running','waiting','publishing')""", (ids,))
    conn.execute("""UPDATE messages SET state='cancelled' WHERE review_id IN
                    (SELECT id FROM reviews WHERE repo_id=ANY(%s))
                    AND state IN ('queued','running','waiting')""", (ids,))


@private.get("/repositories")
def repositories():
    selected = list_repos()
    with connect() as conn:
        current = conn.execute("SELECT id FROM repos WHERE accessible FOR UPDATE").fetchall()
        allowed = {r["id"] for r in selected}
        revoke(conn, [row["id"] for row in current if row["id"] not in allowed])
        for repo in selected:
            conn.execute("""INSERT INTO repos(id,full_name,installation_id,private) VALUES (%s,%s,%s,%s)
                            ON CONFLICT(id) DO UPDATE SET full_name=excluded.full_name,
                            installation_id=excluded.installation_id, private=excluded.private,
                            accessible=true, consents=CASE WHEN repos.installation_id=excluded.installation_id
                            THEN repos.consents ELSE '{}'::jsonb END""",
                         (repo["id"], repo["full_name"], repo["installation_id"], repo.get("private", True)))
        items = conn.execute("SELECT * FROM repos WHERE accessible ORDER BY full_name").fetchall()
    return page(items, limit=len(items))


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    auto_review: bool | None = None
    provider_order: list[Provider] | None = Field(default=None, min_length=1, max_length=3)


@private.patch("/repositories/{repo_id}")
def settings(repo_id: int, body: Settings):
    changes = body.model_dump(exclude_none=True)
    if not changes or (body.provider_order and len(set(body.provider_order)) != len(body.provider_order)):
        raise HTTPException(422, "Supply settings with distinct providers")
    with connect() as conn:
        repo = repository(conn, repo_id, lock=True)
        repo.update(changes)
        return conn.execute("""UPDATE repos SET enabled=%s, auto_review=%s, provider_order=%s,
                               config_version=config_version+1 WHERE id=%s RETURNING *""",
                            (repo["enabled"], repo["auto_review"], Jsonb(repo["provider_order"]), repo_id)).fetchone()


class Consent(BaseModel):
    allowed: bool = Field(strict=True)


@private.put("/repositories/{repo_id}/providers/{provider}/consent")
def consent(repo_id: int, provider: Provider, body: Consent):
    with connect() as conn:
        return required(conn.execute("""UPDATE repos SET consents=consents || %s,
            config_version=config_version+1 WHERE id=%s AND accessible
            RETURNING *,config_version AS version,now() AS updated_at""",
            (Jsonb({provider: body.allowed}), repo_id)).fetchone())


class Rules(BaseModel):
    rules: list[str] = Field(max_length=25)
    config_version: int


@private.get("/repositories/{repo_id}/rules")
def read_rules(repo_id: int):
    with connect() as conn:
        repo = repository(conn, repo_id)
    return {"rules": repo["rules"], "config_version": repo["config_version"]}


@private.put("/repositories/{repo_id}/rules")
def save_rules(repo_id: int, body: Rules):
    if any(not rule.strip() or len(rule)>500 or not rule.isprintable() for rule in body.rules):
        raise HTTPException(422, "Use plain-text guidance of 1 to 500 characters per rule")
    with connect() as conn:
        repo = repository(conn, repo_id, lock=True)
        if repo["config_version"] != body.config_version:
            raise HTTPException(409, "Settings changed. Reload before saving")
        return conn.execute("""UPDATE repos SET rules=%s, config_version=config_version+1
                               WHERE id=%s RETURNING rules,config_version""",
                            (Jsonb(body.rules), repo_id)).fetchone()


@private.get("/repositories/{repo_id}/pulls")
def pulls(repo_id: int):
    with connect() as conn:
        repo = repository(conn, repo_id)
    prs = list_pulls(repo)
    with connect() as conn:
        repository(conn, repo_id)
        rows = conn.execute("""SELECT DISTINCT ON (number) number,state FROM reviews
                               WHERE repo_id=%s ORDER BY number,created_at DESC""", (repo_id,)).fetchall()
    states = {row["number"]: row["state"] for row in rows}
    return page([{"number": pr["number"], "title": pr["title"], "head_sha": pr["head"]["sha"],
                  "base_sha": pr["base"]["sha"], "html_url": pr["html_url"], "state": pr["state"],
                  "latest_state": states.get(pr["number"])} for pr in prs], limit=len(prs))


@private.post("/repositories/{repo_id}/pulls/{number}/reviews", status_code=202)
def manual_review(repo_id: int, number: int, idempotency_key: str = Header(min_length=1, max_length=200)):
    if number < 1:
        raise HTTPException(422, "Invalid pull request number")
    key = "manual:" + digest(idempotency_key)
    with connect() as conn:
        repo = repository(conn, repo_id, lock=True)
        if not repo["enabled"]:
            raise HTTPException(409, "Enable this repository first")
        conn.execute("""INSERT INTO reviews(repo_id,number,request_key) VALUES (%s,%s,%s)
                        ON CONFLICT(request_key) DO NOTHING""", (repo_id, number, key))
        row = conn.execute("SELECT * FROM reviews WHERE request_key=%s", (key,)).fetchone()
        if (row["repo_id"], row["number"]) != (repo_id, number):
            raise HTTPException(409, "Idempotency key already used")
        return {"review_id": row["id"], "state": row["state"]}

def ingest(payload, event, delivery):
    action = payload.get("action")
    with connect() as conn:
        if not conn.execute("INSERT INTO deliveries(id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING id",
                            (delivery,)).fetchone():
            return 204
        installation = payload.get("installation", {}).get("id")
        if event == "installation" and action in {"deleted", "suspend"}:
            rows = conn.execute("SELECT id FROM repos WHERE installation_id=%s FOR UPDATE",
                                (installation,)).fetchall()
            revoke(conn, [row["id"] for row in rows])
        elif event == "installation_repositories" and action == "removed":
            revoke(conn, [repo["id"] for repo in payload["repositories_removed"]])
        elif event == "repository" and action in {"deleted", "transferred", "privatized"}:
            revoke(conn, [payload["repository"]["id"]])
        elif event == "pull_request" and action in {"opened", "reopened", "synchronize", "ready_for_review"}:
            repo_id = payload["repository"]["id"]
            repo = conn.execute("""SELECT config_version FROM repos WHERE id=%s AND installation_id=%s
                                   AND accessible AND enabled AND auto_review FOR UPDATE""",
                                (repo_id, installation)).fetchone()
            if repo:
                pr = payload["pull_request"]
                if pr.get("draft"):
                    return 204
                head, base = pr["head"]["sha"], pr["base"]["sha"]
                number = payload["number"]
                key = f"auto:{repo_id}:{number}:{base}:{head}:{repo['config_version']}"
                if conn.execute("""INSERT INTO reviews(repo_id,number,head_sha,base_sha,request_key)
                                   VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
                                (repo_id, number, head, base, key)).fetchone():
                    return 202
    return 204


@api.post("/webhooks/github")
async def webhook(request: Request):
    body = await request.body()
    headers = request.headers
    if not verify_signature(body, headers.get("X-Hub-Signature-256", "")):
        raise HTTPException(403, "Invalid webhook signature")
    delivery = headers.get("X-GitHub-Delivery")
    if not delivery or len(delivery)>128:
        raise HTTPException(422, "Invalid delivery ID")
    try:
        status = await run_in_threadpool(ingest, json.loads(body), headers.get("X-GitHub-Event"), delivery)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "Invalid webhook payload") from None
    return Response(status_code=status)


def review(conn, review_id):
    row = required(conn.execute("""SELECT r.* FROM reviews r JOIN repos p ON p.id=r.repo_id
                                   WHERE r.id=%s AND p.accessible""", (review_id,)).fetchone())
    row.pop("request_key", None)
    return row


@private.get("/repositories/{repo_id}/reviews")
def history(repo_id: int, number: int | None = None, state: str | None = None,
            cursor: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    with connect() as conn:
        repository(conn, repo_id)
        rows = conn.execute("""SELECT id,repo_id,number,head_sha,base_sha,state,stage,created_at,
                                      updated_at,retry_at,result->>'summary' AS summary,
                                      jsonb_build_object('metrics',result->'metrics',
                                                         'architecture',result->'architecture') AS result
                               FROM reviews WHERE repo_id=%s AND (%s::int IS NULL OR number=%s)
                               AND (%s::text IS NULL OR state=%s)
                               ORDER BY created_at DESC,id LIMIT %s OFFSET %s""",
                            (repo_id, number, number, state, state, limit+1, cursor)).fetchall()
    return page(rows, cursor, limit)


@private.get("/reviews/{review_id}")
def detail(review_id: UUID):
    with connect() as conn:
        return review(conn, review_id)


@private.get("/reviews/{review_id}/findings")
def findings(review_id: UUID, cursor: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    items = detail(review_id)["result"].get("findings", [])
    return page(items[cursor:cursor+limit+1], cursor, limit)


@private.get("/reviews/{review_id}/diff")
def diff(review_id: UUID):
    return {"diff": detail(review_id)["result"].get("diff", "")}


def event_batch(review_id, after, sid):
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM sessions WHERE id=%s AND expires_at>now()", (sid,)).fetchone():
            return None
        if not conn.execute("""SELECT 1 FROM reviews r JOIN repos p ON r.repo_id=p.id
                               WHERE r.id=%s AND p.accessible""", (review_id,)).fetchone():
            return None
        return conn.execute("SELECT * FROM events WHERE review_id=%s AND id>%s ORDER BY id LIMIT 100",
                            (review_id, after)).fetchall()


@private.get("/reviews/{review_id}/events")
def events(request: Request, review_id: UUID, last_event_id: int = Header(0, ge=0)):
    sid = session_id(request)
    required(detail(review_id))

    async def stream():
        cursor = last_event_id
        while True:
            rows = await run_in_threadpool(event_batch, review_id, cursor, sid)
            if rows is None:
                return
            for row in rows:
                cursor = row["id"]
                yield f"id: {cursor}\ndata: {json.dumps(row, default=str)}\n\n"
            if not rows:
                yield ": keepalive\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=4000, pattern=r"\S")


@private.post("/reviews/{review_id}/chat", status_code=202)
def ask(review_id: UUID, body: Question, idempotency_key: str = Header(min_length=1, max_length=200)):
    job_id = uuid5(review_id, idempotency_key)
    with connect() as conn:
        row = review(conn, review_id)
        if row["state"] != "completed" or not repository(conn, row["repo_id"], lock=True)["enabled"]:
            raise HTTPException(409, "Chat requires a completed review on an enabled repository")
        conn.execute("""INSERT INTO messages(id,review_id,question) VALUES (%s,%s,%s)
                        ON CONFLICT DO NOTHING""", (job_id, review_id, body.question))
        job = conn.execute("SELECT question,state FROM messages WHERE id=%s", (job_id,)).fetchone()
        if job["question"] != body.question:
            raise HTTPException(409, "Idempotency key already used")
        return {"job_id": job_id, "state": job["state"]}


@private.get("/reviews/{review_id}/chat")
def messages(review_id: UUID, cursor: int = Query(0, ge=0)):
    with connect() as conn:
        review(conn, review_id)
        rows = conn.execute("SELECT * FROM messages WHERE review_id=%s ORDER BY created_at,id LIMIT 101 OFFSET %s",
                            (review_id, cursor)).fetchall()
    return page(rows, cursor)


@private.get("/repositories/{repo_id}/analytics")
def analytics(repo_id: int, cursor: int = Query(0, ge=0)):
    with connect() as conn:
        repository(conn, repo_id)
        rows = conn.execute("""SELECT id AS review_id,created_at,result->'metrics' AS metrics,
                                      result->'coverage' AS coverage FROM reviews
                               WHERE repo_id=%s AND state='completed'
                               ORDER BY created_at DESC,id LIMIT 101 OFFSET %s""", (repo_id, cursor)).fetchall()
    return page(rows, cursor)


@private.get("/repositories/{repo_id}/architecture")
def architecture(repo_id: int, sha: str | None = None):
    with connect() as conn:
        repository(conn, repo_id)
        row = conn.execute("""SELECT result->'architecture' AS graph FROM reviews
                              WHERE repo_id=%s AND state='completed' AND (%s::text IS NULL OR head_sha=%s)
                              ORDER BY created_at DESC LIMIT 1""", (repo_id, sha, sha)).fetchone()
    return required(row)["graph"]


api.include_router(private)
app.include_router(api)
dashboard = Path(__file__).resolve().parent.parent / "frontend" / "out"
if dashboard.is_dir():
    app.mount("/", StaticFiles(directory=dashboard, html=True))
