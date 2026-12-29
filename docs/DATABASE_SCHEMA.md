# PostgreSQL storage

The initial migration is authoritative. It defines repos, sessions, deliveries, reviews, messages and events. The single owner is configured by GitHub ID. Repository policy is stored as JSONB. The reviews row doubles as a queue item, with retry time, attempt counter, timestamps and a JSONB result containing metrics, graph, coverage, publication URL and findings. A database trigger records progress. Manual and automatic request keys are unique. The worker holds a PostgreSQL advisory lock and reclaims interrupted jobs.

## Target schema for future normalization

Use UUID primary keys, UTC timestamps, foreign keys and explicit migration versions. GitHub identifiers use bigint. Owner access is enforced through repository_access for every child record.

| Relation | Key fields and constraints |
| --- | --- |
| users, sessions | Unique github_user_id, session token digest, user_id, expiry and revocation |
| installations, repositories | Unique external IDs, installation link, visibility, enabled, auto_review, provider_order and config_version |
| repository_access | Unique user and repository pair with role |
| provider_consents | Repository, provider, scopes, granted_by, version, granted_at and revoked_at. One current decision per pair |
| review_rules | Repository, version and declarative rules. Unique per version |
| webhook_deliveries | Unique delivery_id, event type, received_at and processing status |
| pull_requests | Unique repository and number, state, latest base and head SHAs |
| reviews | PR, base_sha, head_sha, config_version, trigger, request_key, state, coverage and summary |
| jobs | Kind, target, state, attempts, available_at, lease_owner, lease_until and fencing version. Index runnable jobs by state and available_at |
| review_events | Unique review and sequence, stage, state and safe detail |
| repository_snapshots | Unique repository and SHA, graph, coverage and expiry |
| findings | Review, fingerprint, path, lines, severity, evidence, replacement and analyzer version. Unique fingerprint per review |
| publications | Unique review and marker, GitHub review ID, status and last attempt |
| quality_metrics | Review, metric, scoring version, value and denominator |
| chat_messages | Review, user, job, role, protected body and expiry |
| audit_events | Actor, repository, action, outcome and timestamp. Exclude source and credentials |

Use a partial unique index for resolved automatic runs on PR, base, head and config version. Manual submissions use a unique owner and request key plus payload digest. Bind unresolved requests to the PR before resolving revisions. Claim jobs using FOR UPDATE SKIP LOCKED. Require the current lease version for writes. Persist transitions and their events atomically.

Delete temporary trees after processing. Expire cached graphs and protected messages by policy. On access removal, cancel work and invalidate access immediately. Define retention and encrypted backup rotation before real private data is ingested. Test restoration in an isolated database.
