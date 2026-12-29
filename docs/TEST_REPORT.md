# ReviewForge acceptance plan

## Executed locally

- 22 tests passed in 60.68 seconds using Python 3.13 and temporary PostgreSQL on Windows. The final run confirmed clean database shutdown. One Starlette TestClient deprecation warning appeared.
- The suite covers sessions, OAuth state, request forgery, repository access, consent revocation, provider fallback, manual requests, webhook deduplication, stale revisions, worker recovery, inline anchoring, scanner behavior and a repeated synchronization of ten PRs across five repositories.
- GitHub, AI and Semgrep calls were simulated. The Next.js production build and TypeScript checks succeeded. The Edge smoke test passed with simulated API responses. It checks sign-in rendering, review details, diff, chat, consent controls, analytics, architecture links, mobile width and dark theme. Run node smoke.mjs in frontend after the build with Edge installed.
- Pending checks include live posting, real model precision and recall, the local model benchmark, container and cloud startup, Semgrep execution, backup restoration, accessibility and sustained performance. Subsequent live checks verified the selected private repository, read-only contents and metadata, PR write permissions and listing of zero open PRs. The local dashboard returned 200, unauthenticated profile returned 401 and GitHub sign-in redirected. Five GitHub tests passed again after hardening the installation scope. Model access is disabled. OAuth completion and posting remain pending.

## Release criteria

| Gate | Proposed evidence |
| --- | --- |
| Access and privacy | Reject forged events, non-owner login, removed repositories and revoked consent. Capture simulated outbound calls and require zero unapproved private transmissions |
| Lifecycle | Replay open, update, manual, duplicate and reordered events. Crash after GitHub accepts a review. Verify one visible submission per intended run, valid anchors and user-controlled fixes |
| Recovery | Simulate a missed webhook, sleep, quota exhaustion, disabled local inference and restart. Verify reconciliation, persistent waiting, bounded retries and zero paid requests |
| Quality | Propose 30 labeled changes across at least three languages with clean and cross-file examples. Target precision ≥85% and recall ≥75% for actionable findings. Record true positives, false positives, misses, versions and coverage by language |
| Dashboard | Match history, graph, chat and metrics to fixtures. Check keyboard use, mobile layouts, both themes and reconnects |
| Capacity | Replay 10 PRs over five repositories plus updates and restart. Require zero lost accepted jobs. Measure latency, queue delay, memory and coverage |
| Local inference | Benchmark one small model on the owner's 7.9 GiB machine before enabling local fallback |
| Release | Run unit, API, migration, backup restore, integration and browser tests. Separately verify a live review in an authorized private test repository and document remaining gaps |

Record build revision, environment, date, simulated versus live evidence, actual outcomes and unresolved defects for each milestone.
