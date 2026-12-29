# Security design review

Implementation review — automated checks cover signed requests, session and access controls, consent, output anchoring and stale reviews. The table below lists target controls. Host encryption, scanner isolation and independent release audit remain unverified. Review excerpts and chat persist in PostgreSQL. Automated expiry and separate audit records remain pending.

| Risk | Required control |
| --- | --- |
| Unauthorized access | Explicit configured GitHub owner ID, OAuth state, secure HttpOnly SameSite cookies, CSRF checks and current repository authorization on API, streams and jobs |
| Excess GitHub authority | Selected repositories, metadata and contents read, pull requests write for COMMENT reviews. Scope short-lived installation tokens to the target. Keep keys server-side |
| Forged or replayed events | Verify X-Hub-Signature-256 over raw bytes with constant-time comparison. Deduplicate delivery IDs and recheck GitHub state |
| Private source disclosure | Treat unknown visibility as private. Deny external model use until repository and provider consent covers the data. Recheck chat, fallback, retries and derived context. Invalidate work on uninstall |
| Malicious repository text | Keep source separate from trusted instructions. No model tools or credentials. Enforce file limits, safe paths, isolated scanners and trusted configuration. Never run submitted scripts or generated tests |
| Unsafe publication | Validate schema, evidence, revision, diff anchors and replacement range. Escape untrusted markup, redact secrets and suppress duplicate output |
| Data retention | Protect sensitive results and backups with encryption, minimize logs, purge temporary files and record consent changes without code |
| Cost escalation | Disable paid routes, cap per-job context and retries, queue when free eligibility cannot be established |

The GitHub App was restricted to the single approved repository and verified by the installation API. The local provider consent map was empty. Obtain approval for sensitive permissions, private provider access and public deployment. Paid services require a scope change and explicit approval. Keep the project private until testing and separate publication approval.

[GitHub permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app) · [Webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries) · [Installation authentication](https://docs.github.com/en/apps/creating-github-apps/authenticating-as-a-github-app/authenticating-as-a-github-app-installation)
