# ReviewForge assignments

The orchestrator owns shared contracts, integration, conflict resolution, approval tracking and final review. Up to three specialists work concurrently. Design input was received from architecture, security and QA. The architecture specialist handled API and queue tests, the infrastructure specialist implemented model routing and the security specialist implemented GitHub, scanning and dashboard styling. The orchestrator implemented the worker, frontend behavior, cloud entry point, integration, browser checks and release packaging.

| Role | Exclusive implementation area | Dependency |
| --- | --- | --- |
| Architecture | Architecture and contract proposals | Owner approval before implementation |
| Backend | API routes, session handling, job orchestration | API and database contracts |
| Infrastructure | Migrations, database models, containers, backups and CI | Schema agreement |
| GitHub | GitHub adapter, event parsing and publication reconciliation | Shared adapter contracts |
| AI | Retrieval, model gateway, prompts and output normalization | Consent and finding contracts |
| Security | Scanner isolation, redaction and policy checks | Threat controls and adapter contracts |
| Frontend | Next.js dashboard and client integration | Stable API and fixtures |
| QA | Cross-module fixtures, integration and browser suites | Acceptance plan and runnable components |

First implementation wave covers backend, infrastructure and GitHub. Second covers AI, security and frontend. QA reviews integrated builds with module owners handling fixes. Each owner supplies module tests. Shared file changes go through the orchestrator.
