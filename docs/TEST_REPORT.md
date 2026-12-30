# ReviewForge acceptance plan

## Executed locally

- 27 tests passed in 43.58 seconds using Python 3.13 and temporary PostgreSQL on Windows. The final run confirmed clean database shutdown. One Starlette TestClient deprecation warning appeared.
- The suite covers sessions, OAuth state, request forgery, repository access, consent revocation, provider fallback, manual requests, webhook deduplication, stale revisions, worker recovery, inline anchoring, scanner behavior and a repeated synchronization of ten PRs across five repositories.
- The regression suite uses simulated GitHub, AI and Semgrep calls. Live checks follow below. The Next.js production build and TypeScript checks succeeded. The Edge smoke test passed with simulated API responses. It checks sign-in rendering, review details, diff, chat, consent controls, analytics, architecture links, mobile width and dark theme. Run node smoke.mjs in frontend after the build with Edge installed.
- Pending checks include real model precision and recall, the local model benchmark, container and cloud startup, backup restoration, accessibility and sustained performance. Subsequent live checks verified the selected private repository, read-only contents and metadata, PR write permissions and listing of zero open PRs. The local dashboard returned 200, unauthenticated profile returned 401 and GitHub sign-in redirected. Five GitHub tests passed again after hardening the installation scope. Model access is disabled. Live posting passed on PR #1. Browser OAuth completion remains unverified.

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

## Automatic review on PR #1

The worker detected the open test PR through scheduled polling and completed the automatic job on its first attempt using Groq. GitHub recorded one COMMENTED review on commit 10d95bcbf7df0776e742a009113e522c3382a3f1 at 2026-12-29 17:10:59 UTC. The app correctly flagged subtraction in total_items at examples/review_smoke.py line 6 and suggested addition. The test PR remains open and unmerged. Semgrep and offline advisory matching were unavailable for this run.

[Review](https://github.com/AswinSenthil0603/ReviewForge/pull/1#pullrequestreview-6548493801) · [Inline suggestion](https://github.com/AswinSenthil0603/ReviewForge/pull/1#discussion_r5088748007)

## Automatic scanner verification on PR #2

The scheduled worker picked up commit c7eb74b9d42e50eed1b43d51e8f40cfcff9ccf7f on its first attempt. Groq generated the summary. GitHub recorded one [ReviewForge review](https://github.com/AswinSenthil0603/ReviewForge/pull/2#pullrequestreview-6558128724). The three distinct inline comments match the local scanner results.

| Check | Expected and observed | Evidence |
| --- | --- | --- |
| Semgrep 1.190.0 | python-debug-breakpoint at example.py line 2 | [Comment](https://github.com/AswinSenthil0603/ReviewForge/pull/2#discussion_r5096394625) |
| Offline npm | Four advisory IDs for lodash 4.17.20 at package.json line 4 | [Comment](https://github.com/AswinSenthil0603/ReviewForge/pull/2#discussion_r5096394607) |
| Offline PyPI | Three advisory IDs for requests 2.31.0 at requirements-smoke.txt line 2 | [Comment](https://github.com/AswinSenthil0603/ReviewForge/pull/2#discussion_r5096394617) |

The local Semgrep run flagged Python and JavaScript debugger statements and left a clean Python example unflagged. The GitHub archive transfer stopped in the unreviewed section. All 38,917 reviewed JSON entries preceding it passed length and CRC checks. The resulting index contained 14,802 distinct reviewed PyPI/npm advisories. The newest modification in the reviewed archive was 2026-12-29. Refresh the snapshot per README. The fixtures were inspected as text and remain on the unmerged test branch. The AI interpretation of fixture intent was imprecise. This test evaluates scanner attribution and delivery.

## Python suggestion indentation verification

[PR #4](https://github.com/AswinSenthil0603/ReviewForge/pull/4) repeated the discount bug from PR #3. On startup, the installed worker automatically submitted a Gemini review on its first attempt. The [inline suggestion](https://github.com/AswinSenthil0603/ReviewForge/pull/4#discussion_r5096961084) on line 6 retained four spaces before the return statement. Applying the exact GitHub suggestion to a temporary copy passed three checks for partial, zero and full discounts. The test PR remains unmerged.

All 37 backend tests passed in 47.96 seconds with one existing Starlette deprecation warning. Regression cases include nested indentation, tabs, top-level lines, leading whitespace from the model and rejection of invalid replacements.
