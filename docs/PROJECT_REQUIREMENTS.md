# ReviewForge — AI Code Review Assistant

Owner approved the first release scope. Architecture approved. The owner approved a private source push and authorized the GitHub App for AswinSenthil0603/ReviewForge only. External private-code sharing remains disabled.

## Confirmed goals

- The owner is the first user. Build for personal use and host the project source on the owner's GitHub account.
- Help the owner catch bugs before merging, flag security issues and reduce review time.
- Deliver findings directly on GitHub pull requests, with comments tied to changed lines and suggested fixes where applicable.

## Confirmed review behavior

- Review all languages supported by the selected AI model. Use specialized analysis where available.
- Support public and private repositories with access granted individually.
- Run reviews automatically when a pull request opens or receives updates. Also support manual review requests.
- Post inline comments with one-click GitHub suggested changes where applicable. The user decides whether to apply each fix.

## Confirmed AI, budget and privacy requirements

- Support switching between multiple AI providers.
- Keep total monthly application costs at ₹0, including inference, hosting and storage.
- Require explicit permission for each private repository before sending its code to an external AI provider.
- Use repository-wide context for reviews, including architecture, dependencies and relationships across files.

## Confirmed hosting and access requirements

- Support local operation and deployment on free cloud hosting within the ₹0 monthly budget.
- Use GitHub as the sole sign-in method.
- Restrict initial access to the owner and plan for future multi-user support.
- Keep the assistant's GitHub repository private during development. Make it public only after testing and explicit owner approval.

## Confirmed dashboard requirements

- Use a minimalist SaaS dashboard inspired by Linear and Vercel, with a monochrome palette and subtle blue accents.
- Offer light and dark modes with automatic system theme detection.
- Include repository management, review history, analytics, code quality trends and security findings.
- Provide interactive code diffs, AI chat about reviews, architecture visualization and real-time review progress.

## Confirmed workload and additional features

- Plan for one owner, 1–5 connected repositories and 1–10 pull requests per day. Updates and manual requests may trigger additional reviews.
- When free AI usage runs out, try another approved free provider, then local AI if available, then queue the review. Respect private repository consent at every step.
- Include automatic PR summaries, documentation suggestions, test generation, duplicate code detection, custom review rules, dependency analysis, code complexity metrics and historical quality scores.

## Local environment

Windows reports an Intel Core i3-8130U at 2.20 GHz, 2 cores and 4 threads, 7.9 GiB of RAM and Intel UHD Graphics 620. Local inference performance is untested.

## Approved delivery milestones

1. Deliver an end-to-end GitHub App review on a selected repository. Include GitHub sign-in, owner-only access, webhook and manual triggers, repository context, summaries, inline findings and user-applied suggestions. Verify private repository consent, provider fallback and queued retries.
2. Add Semgrep, secret and dependency scanning, architecture analysis, custom rules, duplicate detection, complexity metrics, documentation suggestions and generated tests for user review.
3. Complete the dashboard features listed above, including historical quality scores, review chat and architecture visualization.
4. Verify integration, access controls, prompt injection defenses, review accuracy, performance and recovery from provider failures. Deliver automated tests, QA and security reports, local setup and free cloud deployment instructions.

## Approved operating defaults

- Use free cloud AI first. Select providers after verifying free access and data handling. Require approval per external provider for each private repository.
- Enable an optional small local model only after a performance check. Queue reviews when no approved model is available and show pending status. Avoid paid usage.
- Retrieve relevant files and dependencies from across the repository for each review. Flag incomplete coverage when size or service limits restrict analysis.
- Use the initial workload as a test target. Free service capacity and review latency require validation.

## Approvals

Obtain scope and architecture approval before implementation. Ask before paid services, public deployment, destructive changes or sensitive account permissions.
