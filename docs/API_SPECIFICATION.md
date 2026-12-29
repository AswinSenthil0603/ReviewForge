# ReviewForge API v1

Implementation notes — see backend/app.py for the exact request models. Consent takes an allowed boolean per provider covering both review and chat. Inline locations use one line field. Review progress updates use the events stream or dashboard polling. Chat polls messages. History includes summary, graph and metrics. Analytics uses the latest 50 reviews in the UI. Error bodies contain code, message and request_id.

## Design reference

All routes use /api/v1. JSON uses snake_case, UUIDs for internal IDs and UTC timestamps. Owner session required except login, callback and signed webhook. Require CSRF protection on session writes. Validate repository access on nested resources. Lists return items and next_cursor. Errors return code, message, request_id and optional retry_after_seconds. Use 401 for missing sessions, 403 for denied actions, 404 for inaccessible resources, 409 for conflicts, 422 for invalid input and 429 for throttling.

| Method and path | Request and response |
| --- | --- |
| GET /auth/github/start and GET /auth/github/callback | Redirect through GitHub, validate state and owner ID, issue secure session |
| GET /me and POST /auth/logout | Owner profile or 204 after session revocation |
| POST /webhooks/github | Signed raw event with delivery ID. 202 after commit, 204 for duplicate or ignored event |
| GET /repositories and PATCH /repositories/{id} | List selected installations' repositories or update enabled, auto_review and provider_order. Return settings and config_version |
| PUT /repositories/{id}/providers/{provider}/consent | allowed and approved data scopes. Return consent version and updated_at |
| GET or PUT /repositories/{id}/rules | Versioned declarative review rules. Reject executable instructions and stale versions |
| GET /repositories/{id}/pulls | PR numbers, titles, head revisions and latest review states |
| POST /repositories/{id}/pulls/{number}/reviews | Require Idempotency-Key. Return 202 with review_id and state. Same key and request return the original run |
| GET /repositories/{id}/reviews | Paginated history filtered by PR number or state |
| GET /reviews/{id} | State, revisions, summary, coverage, retry time and GitHub review URL |
| GET /reviews/{id}/findings and GET /reviews/{id}/diff | Paginated findings and authorized, revision-pinned diff |
| GET /reviews/{id}/events | Server-sent events with sequence ID, state, stage and timestamp. Resume via Last-Event-ID. Fall back to polling review detail |
| POST /reviews/{id}/chat | Question and request key. Return 202 with job ID. Report completion on review stream |
| GET /reviews/{id}/chat | Owner-visible messages, job IDs, state and evidence references |
| GET /repositories/{id}/analytics | Versioned time series with coverage and sample counts |
| GET /repositories/{id}/architecture?sha=… | Commit-scoped nodes, edges and coverage gaps |

Review states are queued, running, waiting, publishing, completed, superseded, cancelled and failed. Waiting includes a reason and optional retry time. Partial coverage is independent of state.

Model output requires summary and findings. Each finding carries category, severity, path, start_line, end_line, evidence, explanation and optional replacement. Normalize to current diff lines on the right side before inline publication. The server assigns IDs, provenance and fingerprints. Only validated suggestions may become GitHub suggestion blocks.
