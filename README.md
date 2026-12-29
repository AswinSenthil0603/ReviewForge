# ReviewForge

A personal GitHub pull request reviewer. The FastAPI service manages owner sign-in, repository preferences and durable PostgreSQL jobs. A Python worker retrieves the pinned revision, examines changed files and inferred imports, calls an approved model and posts a GitHub comment review. The Next.js dashboard shows progress, history, suggestions, file relationships, metrics and review chat.

**Initial state** — disconnected. The repository contains no installation credentials. No model is enabled by default.

## Local setup

1. Use Docker Compose or the native development steps below. Copy `.env.example` to `.env`. Choose a long random URL-safe POSTGRES_PASSWORD for Compose. The native setup needs a PostgreSQL DATABASE_URL.
2. When ready to connect, register a private [GitHub App](https://github.com/settings/apps/new) owned by the personal account. Use the local URL `http://127.0.0.1:8000` and callback `http://127.0.0.1:8000/api/v1/auth/github/callback`. Disable webhooks for local polling. The worker checks enabled repositories every five minutes while running.
3. Grant repository contents read, metadata read and pull requests read/write. Install only on approved repositories. Set GITHUB_OWNER_ID to the numeric GitHub user ID. Fill in the app ID, client ID, client secret and PEM private key. Use literal escaped `\n` for newlines in a single-quoted private key value. Optionally restrict GITHUB_INSTALLATION_IDS to a comma-separated list. Keep these values in the ignored environment file or the host secret store.
4. For an approved free-only account, set GEMINI_MODEL and GEMINI_API_KEY or GROQ_MODEL and GROQ_API_KEY. Set the corresponding FREE_ONLY flag to true only after confirming billing is disabled at the provider. This flag records the operator's confirmation. The app cannot inspect billing. An unset flag disables the provider. For a native worker with a local model, set OLLAMA_MODEL after testing that model on the host. Container loopback points inside the container.
5. Run `docker compose up --build` from this directory and open [ReviewForge](http://127.0.0.1:8000). Sign in as the owner, select a repository, choose automatic or manual operation and enable reviews. Enabling automatic reviews includes existing open, non-draft PRs. Grant private review and chat access separately for each external provider. Without available capacity, jobs wait and retry.

## Native development

Use Python 3.12 or 3.13, PostgreSQL, Node 22 or 24 and npm. Run from the project root in PowerShell.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
.venv/Scripts/python.exe -m dotenv -f .env run -- .venv/Scripts/python.exe -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log
```

Run the worker from the root in a second terminal.

```powershell
.venv/Scripts/python.exe -m dotenv -f .env run -- .venv/Scripts/python.exe backend/worker.py
```

Startup applies ordered SQL migrations. Use one active worker per installation. A session-level PostgreSQL advisory lock requires a direct database connection. For testing, set TEST_DATABASE_URL to a disposable database with schema creation privileges and run `.venv/Scripts/python.exe -m pytest backend -q`. Without this variable the database cases skip. See [backup and restore](BACKUPS.md).

## Deployment profile

After separate public deployment approval, build the Dockerfile on a host with a verified zero-cost plan. Set the container command to `python cloud.py` for a single web and worker instance. For cloud ingress set REVIEWFORGE_HOST to 0.0.0.0 behind the host HTTPS proxy. Configure a direct TLS PostgreSQL connection and inject settings via the host. Update APP_URL and the GitHub callback to the HTTPS origin. Set a random GITHUB_WEBHOOK_SECRET on both sides and point GitHub at `/api/v1/webhooks/github`. Subscribe to pull requests and repository events. Check installation changes and removal. Verify a signed delivery and one private test PR before relying on automation.

Service sleep can delay jobs. Startup synchronizes currently open PRs. Intermediate commits can be missed. Check free quotas, egress, memory and database limits before deploying. Provider references include [Gemini](https://ai.google.dev/gemini-api/docs/openai), [Groq](https://console.groq.com/docs/openai), [Ollama](https://docs.ollama.com/openai), [Render](https://render.com/docs/free) and [Neon](https://neon.com/pricing).

## Analysis limits

- Language coverage depends on the configured model. Context uses the commit tree, up to 20 patches within 20,000 characters, up to 12 changed sources and related imports within 16 total files. Files over 100 KB are excluded. The graph shows the sampled relationships. The dashboard displays the latest 50 reviews.
- Review comments use added lines only, capped at 20. Suggestions require a human click. Generated tests are text for review. Quality scores start at 100 and deduct 25, 15, 6 or 2 points per critical, high, medium or low finding. They describe sampled files and depend on model behavior.
- Secret redaction, branch complexity and duplicate detection are heuristic. For exact dependency matches provide a local JSON array via REVIEWFORGE_ADVISORIES as described in [scanners.py](backend/scanners.py). For optional Semgrep run a native worker with Docker, a preloaded digest-pinned REVIEWFORGE_SEMGREP_IMAGE and trusted local REVIEWFORGE_SEMGREP_RULES file. Scans report omissions.
- The database stores review excerpts, suggestions, chat and metrics until removed. Protect the host and backups. Session access is owner-only. Refresh repository permissions after GitHub installation changes.

See [project status](docs/PROJECT_STATUS.md) and [verification results](docs/TEST_REPORT.md).
For a single-repository deployment, set REVIEWFORGE_REPOSITORY to the full owner/repository name. Select that repository alone during installation. The adapter refuses an installation with all-repository access when this setting is present.
