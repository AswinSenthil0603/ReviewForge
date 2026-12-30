[![ReviewForge — Catch bugs before you merge. Self-hosted AI reviews for GitHub pull requests.](docs/reviewforge-banner.png)](docs/INSTALL.md)

# ReviewForge

**A customer gets $20 off a $100 order. Why does the checkout say $120?** In a test pull request, ReviewForge spotted the wrong operator and suggested a one-line fix directly on GitHub.

```diff
-    return price + discount
+    return price - discount
```

[See the bot’s comment](https://github.com/AswinSenthil0603/ReviewForge/pull/4#discussion_r5096961084) · [Install ReviewForge](docs/INSTALL.md) · [Try your first review](docs/FIRST_REVIEW.md)

ReviewForge checks pull requests automatically, explains findings on the lines you changed, and lets you decide which fixes to apply. Run it on your own computer, choose your AI provider, and add Semgrep and offline dependency checks for extra coverage.

New installations start with external models disabled. Configure credentials locally using [the environment template](.env.example). Private repositories require separate consent for each provider.

## Start here

ReviewForge is self-hosted. You run your own copy and sign in with your personal GitHub account.

1. **[Install ReviewForge](docs/INSTALL.md)** — Choose Docker Compose or native Windows, register your GitHub App, configure a model and open the local dashboard.
2. **[Run your first automatic review](docs/FIRST_REVIEW.md)** — Create a practice PR, track it in the dashboard, inspect the suggested fix on GitHub and switch to your own project.

[Troubleshooting](docs/FIRST_REVIEW.md#troubleshooting) · [Optional scanners](#automatic-static-checks) · [Example inline review](https://github.com/AswinSenthil0603/ReviewForge/pull/4#discussion_r5096961084)

## Repository guide

| Path | Contents |
| --- | --- |
| [backend/](backend/) | FastAPI, GitHub integration, review worker, AI routing, Semgrep rules and offline advisory index builder |
| [backend/migrations/](backend/migrations/) | PostgreSQL schema and migration scripts |
| [frontend/](frontend/) | Next.js dashboard and browser smoke test |
| [docs/](docs/) | [Architecture](docs/ARCHITECTURE.md), [API](docs/API_SPECIFICATION.md), [security review](docs/SECURITY_REVIEW.md) and [test report](docs/TEST_REPORT.md) |
| [compose.yaml](compose.yaml) | Local PostgreSQL, API and worker services |

## Verification

The Windows test run passed 37 backend tests. Live pull requests verified [automatic suggestions on an arithmetic error](https://github.com/AswinSenthil0603/ReviewForge/pull/1#pullrequestreview-6548493801) and [Semgrep and offline dependency comments](https://github.com/AswinSenthil0603/ReviewForge/pull/2#pullrequestreview-6558128724).

To repeat the checks after native setup, set `TEST_DATABASE_URL` to a disposable PostgreSQL database and run `.venv/Scripts/python.exe -m pytest backend -q` from the repository root. For the dashboard smoke test, run `node smoke.mjs` from the [frontend directory](frontend/) after building the dashboard. The browser test uses Edge and simulated API responses.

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
- Secret redaction, branch complexity and duplicate detection are heuristic. The checks below run on sampled source files. Review coverage reports the Semgrep file count, advisory snapshot and scanner failures.
- The database stores review excerpts, suggestions, chat and metrics until removed. Protect the host and backups. Session access is owner-only. Refresh repository permissions after GitHub installation changes.

See [project status](docs/PROJECT_STATUS.md) and [verification results](docs/TEST_REPORT.md).
For a single-repository deployment, set REVIEWFORGE_REPOSITORY to the full owner/repository name. Select that repository alone during installation. The adapter refuses an installation with all-repository access when this setting is present.

## Automatic static checks

Each review runs both scanners locally before requesting model feedback. Findings on added lines appear as inline review comments. The worker still needs an eligible model to publish the combined review.

### Semgrep

Use a dedicated environment for the native worker. The Windows setup uses Semgrep 1.190.0. Run from the project directory in PowerShell.

```powershell
python -m venv ../semgrep-env
../semgrep-env/Scripts/python.exe -m pip install semgrep==1.190.0
Copy-Item backend/rules.yml ../reviewforge-rules.yml
```

Set REVIEWFORGE_SEMGREP_BIN to the absolute path of semgrep.exe inside Scripts and REVIEWFORGE_SEMGREP_RULES to the absolute path of the reviewed rules copy. The seven rules cover Python, JavaScript and TypeScript. Keep configuration outside PR checkouts. The native process runs as the local user with a reduced environment, temporary files, metrics disabled and a timeout. It has no OS-level network sandbox. For container isolation omit REVIEWFORGE_SEMGREP_BIN and set REVIEWFORGE_SEMGREP_IMAGE to a preloaded digest-pinned Docker image on a worker with Docker access.

### Offline advisory snapshot

Download the [GitHub Advisory Database](https://github.com/github/advisory-database) source archive and build a local SQLite index. The index adapts GitHub-reviewed PyPI and npm records under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It excludes withdrawn entries. Repeat the commands to refresh the snapshot. The builder replaces the previous index only after a successful import.

```powershell
curl.exe --fail --location --retry 3 -o ../advisories.zip https://codeload.github.com/github/advisory-database/zip/refs/heads/main
if ($LASTEXITCODE) { throw 'Download failed' }
.venv/Scripts/python.exe backend/advisories.py ../advisories.zip ../advisories.sqlite
```

Set REVIEWFORGE_ADVISORIES to the absolute SQLite path and restart the worker after changing settings. Existing exact-match JSON lists remain supported. Checks compare direct pins in requirements*.txt and package.json against affected versions and ranges offline. Unpinned ranges, lockfiles and transitive resolution are outside this check. A match reflects the installed snapshot. New advisories require a refresh.
