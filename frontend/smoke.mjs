import { chromium } from "playwright-core";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, resolve } from "node:path";
import assert from "node:assert/strict";
const root = resolve("out");
const server = createServer(async (req, res) => {
  const file = resolve(
    root,
    "." + (req.url === "/" ? "/index.html" : req.url.split("?")[0]),
  );
  if (!file.startsWith(root)) return res.end();
  try {
    const buf = await readFile(file);
    res.setHeader(
      "Content-Type",
      { ".js": "text/javascript", ".css": "text/css", ".html": "text/html" }[
        extname(file)
      ] || "application/octet-stream",
    );
    res.end(buf);
  } catch {
    res.writeHead(404);
    res.end();
  }
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
  headless: true,
});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  let logged = false;
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const repo = {
    id: 7,
    full_name: "owner/example",
    enabled: true,
    private: true,
    provider_order: ["gemini", "groq", "ollama"],
    rules: [],
    consents: {},
    auto_review: true,
    config_version: 1,
  };
  const review = {
    id: "1",
    number: 8,
    head_sha: "abcdef1",
    created_at: new Date().toISOString(),
    state: "completed",
    stage: "Published",
    result: {
      summary: "Review complete",
      findings: [],
      metrics: { score: 99 },
      diff: "+added",
      architecture: { nodes: ["a.py", "b.py"], edges: [["a.py", "b.py"]] },
    },
  };
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname.slice(7);
    if (!logged)
      return route.fulfill({
        status: 401,
        json: { message: "Sign in with GitHub" },
      });
    const data = {
      "/me": { id: 42, csrf: "csrf" },
      "/repositories": { items: [repo] },
      "/repositories/7/reviews": { items: [review] },
      "/repositories/7/pulls": { items: [] },
      "/reviews/1": review,
      "/reviews/1/chat": { items: [] },
    };
    await route.fulfill({ json: data[path] || {} });
  });
  await page.goto("http://127.0.0.1:" + server.address().port);
  await page.getByText("Continue with GitHub").waitFor();
  logged = true;
  await page.reload();
  await page.getByText("abcdef1").click();
  await page.getByText("Review complete").waitFor();
  const click = (name) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Diff");
  await page.getByText("+added").waitFor();
  await click("Chat");
  await page.getByPlaceholder("Ask about this review").waitFor();
  await click("Repositories");
  await page.getByText("Allow gemini").waitFor();
  await click("Analytics");
  await page.getByText("99", { exact: true }).waitFor();
  await click("Architecture");
  await page.getByRole("button", { name: "b.py" }).waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  await click("Reviews");
  await click("dark");
  assert.equal(
    await page.evaluate(() => document.documentElement.dataset.theme),
    "dark",
  );
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
  );
  assert.deepEqual(errors, []);
  console.log(
    "PASS Edge sign-in page, fixture dashboard, detail, diff, chat, consent, metrics, graph, mobile and dark theme",
  );
} finally {
  await browser.close();
  server.close();
}
