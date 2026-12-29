"""Postgres-backed review runner. Run a single worker per installation."""
import logging
import time
from datetime import timedelta

from psycopg.types.json import Jsonb

import db
import github_adapter as github
from engine import analyze, answer, Waiting

log = logging.getLogger("reviewforge")


def one(sql, args=()):
    with db.connect() as conn:
        return conn.execute(sql, args).fetchone()


def update(sql, args=()):
    with db.connect() as conn:
        conn.execute(sql, args)


def repository(repo_id):
    repo = one("SELECT * FROM repos WHERE id=%s AND enabled AND accessible", (repo_id,))
    if not repo:
        raise PermissionError
    current = github.get_repo(repo)
    if current["id"] != repo_id or current["full_name"] != repo["full_name"]:
        raise PermissionError
    repo["private"] = current.get("private", True)
    return repo


def reconcile():
    with db.connect() as conn:
        repos = conn.execute("SELECT * FROM repos WHERE accessible AND enabled AND auto_review").fetchall()
    for repo in repos:
        try:
            for pr in github.list_pulls(repo):
                if pr.get("draft"):
                    continue
                number, sha = pr["number"], pr["head"]["sha"]
                key = f"auto:{repo['id']}:{number}:{pr['base']['sha']}:{sha}:{repo['config_version']}"
                update("""INSERT INTO reviews(repo_id,number,head_sha,base_sha,request_key)
                          VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                       (repo["id"], number, sha, pr["base"]["sha"], key))
        except Exception as exc:
            log.warning("Sync deferred for %s (%s)", repo["id"], type(exc).__name__)


def claim():
    return one("""UPDATE reviews SET state='running',stage='Fetching revision',
                    attempts=attempts+1,updated_at=now()
                  WHERE id=(SELECT id FROM reviews
                    WHERE (state IN ('queued','waiting') AND retry_at<=now())
                    OR (state IN ('running','publishing') AND updated_at<now()-interval '15 minutes')
                    ORDER BY retry_at FOR UPDATE SKIP LOCKED LIMIT 1)
                  RETURNING *""")


def progress(job, state, stage, result=None, delay=0):
    row = one("""UPDATE reviews SET state=%s,stage=%s,updated_at=now(),
                 retry_at=now()+%s,result=coalesce(%s,result),head_sha=%s,base_sha=%s
                 WHERE id=%s AND attempts=%s AND state IN ('running','publishing') RETURNING id""",
              (state, stage, timedelta(seconds=delay), Jsonb(result) if result is not None else None,
               job["head_sha"], job["base_sha"], job["id"], job["attempts"]))
    if not row:
        raise PermissionError


def review(job):
    repo = repository(job["repo_id"])
    number = job["number"]
    pr = github.get_pull(repo, number)
    sha = pr["head"]["sha"]
    if (pr["state"] != "open" or job["head_sha"] not in ("", sha)
            or job["base_sha"] not in ("", pr["base"]["sha"])):
        progress(job, "superseded", "Revision changed or pull request closed")
        return
    job.update(head_sha=sha, base_sha=pr["base"]["sha"])
    result = job["result"]
    if not result.get("ready"):
        progress(job, "running", "Analyzing code and dependencies")
        files = github.get_files(repo, number)
        tree = github.get_tree(repo, sha)
        check = github.get_pull(repo, number)
        if (check["head"]["sha"] != sha or check["base"]["sha"] != job["base_sha"]
                or check["state"] != "open"):
            progress(job, "superseded", "Revision changed during retrieval")
            return
        result = analyze(repo, files, tree, lambda path: github.get_content(repo, sha, path),
                         lambda: repository(repo["id"]))
        if len(files) < pr.get("changed_files", len(files)):
            result.setdefault("coverage", []).append("GitHub omitted some changed files")
            result["body"] += "\n\nCoverage limited by GitHub file count."
        result["ready"] = True
    progress(job, "publishing", "Checking current revision", result)
    repo = repository(repo["id"])
    latest = github.get_pull(repo, number)
    if (latest["head"]["sha"] != sha or latest["base"]["sha"] != job["base_sha"]
            or latest["state"] != "open"):
        progress(job, "superseded", "Revision changed before publication")
        return
    marker = f"<!-- reviewforge:{job['id']} -->"
    posted = github.publish_review(repo, number, sha, result["body"], result["comments"], marker)
    result["url"] = posted.get("html_url")
    progress(job, "completed", "Published", result)


def chat():
    item = one("""UPDATE messages SET state='running' WHERE id=(
                  SELECT id FROM messages WHERE state='queued'
                  ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *""")
    if not item:
        return
    try:
        job = one("SELECT * FROM reviews WHERE id=%s", (item["review_id"],))
        repo = repository(job["repo_id"])
        response = answer(repo, job["result"], item["question"], lambda: repository(repo["id"]))
        state = "completed"
    except Waiting:
        response, state = "Waiting for an approved model", "waiting"
    except Exception:
        response, state = "Chat unavailable", "failed"
    update("UPDATE messages SET state=%s,answer=%s WHERE id=%s AND state='running'",
           (state, response, item["id"]))


def cycle():
    job = claim()
    if not job:
        return False
    try:
        review(job)
    except PermissionError:
        update("""UPDATE reviews SET state='cancelled',stage='Access revoked'
                  WHERE id=%s AND attempts=%s AND state IN ('running','publishing')""",
               (job["id"], job["attempts"]))
    except Waiting:
        progress(job, "waiting", "Waiting for eligible AI capacity", delay=900)
    except Exception as exc:
        log.warning("Review %s paused (%s)", job["id"], type(exc).__name__)
        retry = job["attempts"] < 5
        progress(job, "waiting" if retry else "failed", "Review interrupted, check configuration",
                 delay=min(3600, 30 * 2 ** min(job["attempts"], 7)))
    return True


def main():
    db.init_db()
    next_sync = 0
    with db.connect() as lock:
        lock.autocommit = True
        if not lock.execute("SELECT pg_try_advisory_lock(902340) AS acquired").fetchone()["acquired"]:
            raise RuntimeError("Another ReviewForge worker is active")
        update("UPDATE messages SET state='queued' WHERE state='running'")
        update("""UPDATE reviews SET state='queued',stage='Recovering interrupted review'
                  WHERE state IN ('running','publishing')""")
        while True:
            lock.execute("SELECT 1")
            if time.monotonic() >= next_sync:
                reconcile()
                update("UPDATE messages SET state='queued' WHERE state='waiting'")
                next_sync = time.monotonic() + 300
            chat()
            try:
                if not cycle():
                    time.sleep(4)
            except PermissionError:
                log.info("Review cancelled while updating its state")


if __name__ == "__main__":
    main()
