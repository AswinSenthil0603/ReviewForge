# Install ReviewForge on your computer

[Project home](../README.md) · [Next: Run your first review](FIRST_REVIEW.md)

ReviewForge runs under one GitHub account. You host the dashboard, database and worker on your machine. You will use two repositories during this tutorial.

- **ReviewForge** holds the application you download.
- **reviewforge-practice** is a repository you own where the bot can safely post its first review.

Use **Docker Compose** on Windows, macOS or Linux for the shortest setup. Docker builds the dashboard and runs PostgreSQL, the API and the worker. Choose **native Windows** if you want to run those processes yourself or use a model already running on your PC.

## 1. Download the project

Install [Git](https://git-scm.com/downloads). For Docker setup, install [Docker Compose](https://docs.docker.com/compose/install/) and start Docker. For native Windows, see the [Windows prerequisites](#native-windows).

Open a terminal and run these commands once.

```sh
git clone https://github.com/AswinSenthil0603/ReviewForge.git
cd ReviewForge
```

Make a local copy of [the settings template](../.env.example). Use one of these commands on a fresh installation. Keep an existing `.env` if you are upgrading.

| Terminal | Command |
| --- | --- |
| Windows PowerShell | `Copy-Item .env.example .env` |
| macOS or Linux | `cp .env.example .env` |

Open `.env` in a text editor. Replace values on the existing lines. Leave unused settings at their defaults. Run `git check-ignore .env` from the project directory. It should print `.env`. Keep your keys, PEM file and database password private.

## 2. Connect a personal GitHub repository

1. [Create a repository](https://github.com/new) called `reviewforge-practice` under your **personal account**. Initialize it with a README to create a default branch. Public or private works. Choose content you are comfortable sending to your configured model.
2. Open [New GitHub App](https://github.com/settings/apps/new). Give it a unique name such as `reviewforge-YOUR-USERNAME-123`.
3. Fill in the following settings. Use the same host everywhere so your browser sends the sign-in cookie.

| GitHub App field | Value |
| --- | --- |
| Homepage URL | `http://127.0.0.1:8000` |
| Callback URL | `http://127.0.0.1:8000/api/v1/auth/github/callback` |
| Webhook → Active | Clear this checkbox for local polling |
| Repository permissions → Contents | Read-only |
| Repository permissions → Metadata | Read-only |
| Repository permissions → Pull requests | Read and write |
| Where can this GitHub App be installed? | Only on this account |

4. Select **Create GitHub App**. On the app settings page, copy the **App ID** and **Client ID**. Generate a **client secret** and save it when shown. Under **Private keys**, generate a private key and keep the downloaded PEM file outside the project.
5. In the app sidebar, select **Install App**. Install it on your own account. Choose **Only select repositories**, select only `reviewforge-practice`, and finish installation.
6. Open `https://api.github.com/users/YOUR-USERNAME` with your username substituted. Copy the numeric `id` field. It identifies the person allowed to sign in.

### Fill in the GitHub settings

Replace the example values below in `.env`. The owner ID, App ID and Client ID come from different places.

```dotenv
APP_URL=http://127.0.0.1:8000
GITHUB_OWNER_ID=YOUR_NUMERIC_USER_ID
GITHUB_APP_ID=YOUR_NUMERIC_APP_ID
GITHUB_CLIENT_ID=YOUR_APP_CLIENT_ID
GITHUB_CLIENT_SECRET=YOUR_APP_CLIENT_SECRET
REVIEWFORGE_REPOSITORY=YOUR-USERNAME/reviewforge-practice
```

Set `GITHUB_PRIVATE_KEY` to the **entire PEM text** on one line. Use single quotes and literal `\n` between lines, including the header and footer. Preserve the header your file uses. This example shows the format only.

```dotenv
GITHUB_PRIVATE_KEY='-----BEGIN RSA PRIVATE KEY-----\nYOUR_PEM_BODY_LINES_HERE\n-----END RSA PRIVATE KEY-----'
```

In PowerShell, this copies the formatted setting to your clipboard. Replace the path with your downloaded file, paste over the existing setting, then clear the clipboard.

```powershell
$pem = (Get-Content -LiteralPath 'C:\path\to\your-app.pem') -join '\n'
Set-Clipboard -Value "GITHUB_PRIVATE_KEY='$pem'"
```

Leave `GITHUB_INSTALLATION_IDS` blank for automatic discovery and `GITHUB_WEBHOOK_SECRET` blank for local polling. With `REVIEWFORGE_REPOSITORY` set, the app requires a single selected repository matching that name. Organization-owned repositories are outside the current owner check.

[GitHub App registration guide](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) · [Managing private keys](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps)

## 3. Choose a model

Configure at least one model to publish reviews. A single provider is enough for this tutorial. Use only keys from a free account with paid billing disabled. The `FREE_ONLY` setting records your confirmation. ReviewForge cannot check the provider's billing settings.

| Provider | Get a key | Settings to fill in |
| --- | --- | --- |
| Gemini | [Google AI Studio](https://aistudio.google.com/apikey) | `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_FREE_ONLY=true` |
| Groq | [Groq Console](https://console.groq.com/keys) | `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `GROQ_FREE_ONLY=true` |

Check model availability for your account in the [Gemini catalog](https://ai.google.dev/gemini-api/docs/models) or [Groq catalog](https://console.groq.com/docs/models). If you enable both, ReviewForge can try the second provider when the first cannot return a usable review. Each external provider receives selected code and review context. Private repositories have an additional permission step in the dashboard.

For native Windows with Ollama, set `OLLAMA_MODEL` to a locally installed model that supports JSON responses. The worker connects to `127.0.0.1:11434`. The standard Compose worker runs inside its own container, so use a cloud provider for that setup.

## 4. Start ReviewForge

Choose one path. Both serve the dashboard at [http://127.0.0.1:8000](http://127.0.0.1:8000).

### Docker Compose

Set `POSTGRES_PASSWORD` in `.env` to a long random password using letters and digits. A password manager can generate one. Leave `DATABASE_URL` blank. Compose creates the connection URL. Keep the same password when restarting with the existing database volume.

From the directory containing `compose.yaml`, run the following commands.

```sh
docker compose version
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Expect **db** to be healthy and **api** and **worker** to be running. The first build downloads dependencies and compiles the dashboard. If startup fails, inspect `docker compose logs --tail=50 api worker db` locally. Remove any sensitive details before sharing logs.

| Task | Command |
| --- | --- |
| Pause services | `docker compose stop` |
| Resume services | `docker compose start` |
| Apply edited settings | `docker compose up -d --force-recreate api worker` |

Continue to [Check the installation](#5-check-the-installation).

### Native Windows

Install Python 3.12 or 3.13, Node.js 22 or 24 with npm, and PostgreSQL. Start PostgreSQL. In SQL Shell (psql), connect as a database administrator and run the following once. The password prompt keeps your password out of the SQL text.

```sql
CREATE ROLE reviewforge LOGIN;
\password reviewforge
CREATE DATABASE reviewforge OWNER reviewforge;
```

Use a long, random alphanumeric password and set `DATABASE_URL=postgresql://reviewforge:YOUR_PASSWORD@127.0.0.1:5432/reviewforge` in `.env`. Adjust the port if your PostgreSQL server uses a different one.

In PowerShell, from the ReviewForge directory, install dependencies and build the dashboard.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd ci --prefix frontend
npm.cmd run build --prefix frontend
```

Start the API and worker together in one terminal. Keep it open during reviews.

```powershell
.venv/Scripts/python.exe -m dotenv -f .env run -- .venv/Scripts/python.exe backend/cloud.py
```

Use **Ctrl+C** to stop the application. Repeat the last command after editing `.env` or restarting your computer. Use one worker per database.

## 5. Check the installation

1. Open [the local dashboard](http://127.0.0.1:8000) and choose **Continue with GitHub**.
2. Sign in as the GitHub account from step 2 and authorize your own app.
3. Confirm that the repository selector shows `YOUR-USERNAME/reviewforge-practice`. Use **Refresh** after changing GitHub installation access.

You can add [Semgrep and offline dependency scanning](../README.md#automatic-static-checks) after your first review. The native worker supports local scanner paths. Host paths are unavailable inside the default Compose worker.

**Next step** — [Create a test PR and follow the review](FIRST_REVIEW.md). If a step fails, see [Troubleshooting](FIRST_REVIEW.md#troubleshooting).
