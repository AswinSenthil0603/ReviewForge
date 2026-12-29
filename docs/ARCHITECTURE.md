# ReviewForge architecture

Approved design • v1. The implementation uses psycopg and versioned SQL migrations in place of the proposed ORM. A single PostgreSQL session lock serializes worker processing. See DATABASE_SCHEMA.md for the current storage model. The first context engine uses bounded source sampling and inferred imports. Extended symbol retrieval and retention automation remain pending.

## Decision

Use one FastAPI application with internal modules, one review worker and PostgreSQL. Build the Next.js dashboard as a static export served by FastAPI on the same origin. Client-side views use the API for all private data. This fits a single owner and avoids a second web runtime at deployment. Use one concurrent analysis job initially. PostgreSQL holds both the queue and the results, so saving an event and scheduling work share one transaction.

| Component | Owns | Boundary |
| --- | --- | --- |
| Next.js and TypeScript | Repository settings, review timeline, diffs, graph, analytics, chat and themes | Session cookie and versioned HTTP API |
| FastAPI | GitHub login, authorization, consent, webhooks, job intake, progress and result queries | Only public application entry point |
| GitHub adapter | Installation tokens, snapshots, rate limits and review submission | Server-side calls scoped to one selected repository |
| Python worker | Job leases, context, policy checks, analysis and publication | Shares backend modules and database contracts |
| Isolated analyzers | Configured scans for secrets, dependencies, complexity, duplicates and Semgrep findings | Read-only input, no credentials or network, bounded CPU, memory and runtime |
| Model gateway | Consent, redaction, request budget, provider selection and output validation | Only path for model calls including chat |
| PostgreSQL | Access policy, jobs, results, audit and progress | Private connection, SQLAlchemy models and Alembic migrations |

## A pull request from intake to publication

1. Validate a webhook and atomically persist its delivery ID and intake job. Acknowledge immediately. Manual requests use the same queue with a caller-supplied retry key. Compare current open PRs to stored revisions on startup, reconnect and periodic sync while running. Local mode polls while running when inbound webhooks are unavailable.
2. Resolve the current base and head from GitHub. Coalesce duplicate automatic runs. Supersede obsolete revisions. Lease jobs with heartbeats and recover expired leases. Never hold a database transaction across a network call.
3. Build a file tree at the pinned commit. Extract symbols, imports, callers, manifests and tests. Rank changed code and related definitions within token and file limits. Use the graph for architecture views. Report omitted files, unsupported analysis and truncated diffs. Defer vector search until retrieval tests justify it.
4. Run isolated static checks. Use trusted rule sets and an offline advisory snapshot with a visible freshness date. Redact sensitive material. Ask an eligible model for structured findings, summary, documentation and test suggestions. Validate and merge results by evidence and location. Chat uses the same policy and reviewed revision.
5. Recheck installation, visibility, PR state and revision. Submit a GitHub COMMENT review tied to the analyzed commit with a summary and verified inline suggestions. Put cross-file findings without valid anchors in the summary. Only the user applies edits. Reconcile uncertain writes against a server-generated marker and GitHub author before retrying. Pause ambiguous cases for inspection.
6. Commit metrics and progress. Show coverage and delay reasons. Keep historical scores comparable by recording the scoring version and inputs. Report missing coverage separately from clean results.

## Free operation and availability

Use free-only provider accounts with paid overages disabled. Select concrete providers after checking account eligibility, privacy and applicable limits. Try the preferred approved free provider, another eligible free provider, then a reachable benchmarked local model. Otherwise persist a waiting job with a retry time. Recheck consent at every attempt. Use one local inference at a time. Never expose a desktop model endpoint publicly.

Local profile uses Docker Compose for web, worker and PostgreSQL. A native model runtime is optional. The cloud candidate pairs a Render free web service with Neon Free PostgreSQL. Run a bounded worker alongside the API while the service is awake. Persist all recovery state in PostgreSQL. A cloud instance without an authorized local connection queues work when cloud quotas run out. Use one active deployment per installation to avoid duplicate reviews.

Free hosting can sleep, delaying jobs until the next wake. Reconciliation recovers current open revisions, not every intermediate commit or PR closed during downtime. Benchmark memory and isolation before enabling cloud scans. If the host cannot isolate a scan, mark it unavailable and offer the local profile. Validate storage, backup recovery, TLS, webhook delivery and hard cost limits before deployment. No always-on guarantee.

## References and related contracts

[GitHub reviews](https://docs.github.com/en/rest/pulls/reviews) · [Webhook recovery](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries) · [Render free limits](https://render.com/docs/free) · [Neon plans](https://neon.com/pricing)

[HTTP API](API_SPECIFICATION.md) · [Database](DATABASE_SCHEMA.md) · [Security](SECURITY_REVIEW.md) · [Acceptance gates](TEST_REPORT.md)
