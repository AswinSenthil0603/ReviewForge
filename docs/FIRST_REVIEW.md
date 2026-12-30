# Run your first automatic review

[Installation guide](INSTALL.md) · [Project home](../README.md)

You will open a pull request in your practice repository, watch ReviewForge process it, and verify the bot's comment on GitHub. The example contains a deliberate arithmetic mistake. Keep it on a test branch.

## 1. Enable reviews

1. Open [ReviewForge](http://127.0.0.1:8000). Select `YOUR-USERNAME/reviewforge-practice` from the top menu and open **Repositories**.
2. In **Model access**, choose Gemini or Groq as the first provider. For a private repository, check **Allow gemini** or **Allow groq** only for providers you want to receive code and review chat. Grant each separately if you want fallback. Public repositories use the configured provider order automatically.
3. Select **Automatically review opened and updated pull requests**, then **Enable reviews**. Enabling automation can queue existing open, ready-for-review PRs. The empty practice repository avoids extra reviews.
4. For a custom review policy, enter one instruction per line under **Custom review rules** and click **Save rules**. For example, try `Check that arithmetic matches the examples in each docstring.`

## 2. Open a pull request from GitHub

Go to your **practice repository** on GitHub. These steps use the GitHub website, so you can leave the ReviewForge terminal running.

1. Choose **Add file → Create new file**. Name it `discount.py`.
2. Paste this example, keeping the four spaces before each line inside the function.

```python
def discounted_price(price: int, discount: int) -> int:
    """Subtract a fixed discount. A price of 100 with 20 off should cost 80."""
    return price + discount
```

3. Click **Commit changes** and choose to create a **new branch** called `demo-discount`. Propose the change.
4. Open a pull request targeting your practice repository's default branch. Use the title `Test discount calculation`. Select **Create pull request**. Automatic polling skips drafts.
5. Note the PR number and leave it open. To see automatic detection, leave the dashboard's **Review** button alone.

The function currently returns **120** for `discounted_price(100, 20)`. The expected result is **80**.

## 3. Watch the dashboard

Go to **Reviews → Refresh**. The list of open pull requests should include your new PR. The worker checks GitHub at startup and about every five minutes while running. Allow additional time for earlier jobs, scanning and model responses. The review history refreshes about every eight seconds.

| Stage | What ReviewForge is doing |
| --- | --- |
| Queued | Saved the PR revision for processing |
| Fetching revision | Checking that the PR is open and reading its commits |
| Analyzing code and dependencies | Examining the diff, local scanner results and selected source context |
| Checking current revision | Verifying that the head and base still match before posting |
| Published | GitHub accepted the review |

Under **Review history**, filter by your PR number, such as `#1`, and select the row. Some stages may pass between screen refreshes.

- **Findings** shows each issue, severity, path, line and proposed replacement when available.
- **Diff** shows the analyzed patch. Use **Changed lines only** to focus on edits.
- **Report** contains the summary, suggested tests and coverage limitations.
- **Chat** accepts follow-up questions after completion. Try `What two test cases would catch this mistake?`

Use **Analytics** for score history and **Architecture** for inferred imports from the latest completed review. A single-file example may have no graph edges.

## 4. Verify the result on GitHub

Select **Open review on GitHub**. Check the bot identity, the reviewed commit and the discussion on the return line. A useful suggestion for this example changes the operator.

```diff
-    return price + discount
+    return price - discount
```

Model output varies. The review may describe the mistake without offering a one-click change. Compare it with [a real ReviewForge inline suggestion](https://github.com/AswinSenthil0603/ReviewForge/pull/4#discussion_r5096961084) and [the full review](https://github.com/AswinSenthil0603/ReviewForge/pull/4#pullrequestreview-6558846922).

For a second run, inspect the suggested edit, then accept it on the practice branch or edit the file yourself. Verify that `discounted_price(100, 20)` gives `80` and `discounted_price(50, 0)` gives `50`. The new commit is eligible for another automatic review. Close the practice PR without merging once you are done.

## Everyday use

- **Manual reviews** — Keep **Enable reviews** on and clear **Automatically review opened and updated pull requests**. In **Reviews**, click **Review** beside the PR. Each manual run can use model quota.
- **Switch to a real project** — In [GitHub installation settings](https://github.com/settings/installations), configure your app and select the repository you own. If `REVIEWFORGE_REPOSITORY` is set, replace its value with the matching `owner/name` and select only that repository on GitHub. To use several selected personal repositories, clear the setting and choose those repositories in GitHub. Restart with the updated settings, refresh the dashboard and enable each repository separately.
- **Pause reviews** — Turn off **Enable reviews**. To revoke private provider access, also clear its checkbox in **Model access**. To remove GitHub access, edit the installation in GitHub.
- **Check coverage** — A review covers a sample of changed files and related context. Read the coverage notes before interpreting a clean result. See [a live scanner example](https://github.com/AswinSenthil0603/ReviewForge/pull/2#pullrequestreview-6558128724).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Dashboard will not open | Start the application, check port 8000 and use `http://127.0.0.1:8000`. For Compose, inspect `docker compose ps` and the API logs. |
| GitHub login fails | Use the same browser for the whole flow. Match the callback URL exactly, verify the numeric owner ID and use the client ID and secret from the same GitHub App. |
| Repository missing | Verify the personal account owns it, the app is installed there and the selected name matches `REVIEWFORGE_REPOSITORY`. Check the PEM formatting, then refresh. |
| PR visible but no job | Confirm both review toggles, mark drafts ready, keep the worker running and wait one polling cycle. Check `docker compose logs --tail=50 worker` or the native terminal. |
| Waiting for eligible AI capacity | Check the key, model ID, free-plan confirmation and private consent. Check provider quota and JSON support. The worker retries a waiting review after about 15 minutes. |
| Superseded | The PR closed or its revision changed. Look for a newer entry in history. |
| No inline comment | Read **Report**. GitHub comments require a valid added line. A summary can still be published without one. |
| Semgrep skipped or advisory matching unavailable | Verify the worker can read the configured files and executable. Follow the [scanner setup](../README.md#automatic-static-checks). |
| Another worker is active | Run one worker against this database. Stop a duplicate development process before restarting. |

[Back to installation](INSTALL.md) · [Backup and restore](../BACKUPS.md)
