"use client";
import { useEffect, useState, useCallback } from "react";
import {
  GitPullRequest,
  Boxes,
  ChartNoAxesCombined,
  GitBranch,
  Github,
  LogOut,
  Moon,
  Sun,
  Monitor,
  RefreshCw,
  ArrowRight,
  ShieldCheck,
  CircleDot,
  MessageSquare,
  CodeXml,
} from "lucide-react";

type Repo = {
  id: number;
  full_name: string;
  enabled: boolean;
  private: boolean;
  auto_review: boolean;
  provider_order: string[];
  consents: Record<string, boolean>;
  rules: string[];
  config_version: number;
};
type Pull = {
  number: number;
  title: string;
  latest_state: string;
  html_url: string;
};
type Finding = {
  path: string;
  line: number;
  explanation: string;
  severity: string;
  category: string;
  replacement?: string;
};
type Result = {
  summary?: string;
  body?: string;
  url?: string;
  findings?: Finding[];
  coverage?: string[];
  diff?: string;
  metrics?: Record<string, number>;
  architecture?: { nodes: string[]; edges: string[][] };
};
type Review = {
  id: string;
  number: number;
  state: string;
  stage: string;
  head_sha: string;
  created_at: string;
  result: Result;
};
type Message = { id: string; question: string; answer: string; state: string };
const navigation = [
  ["Reviews", GitPullRequest],
  ["Repositories", Boxes],
  ["Analytics", ChartNoAxesCombined],
  ["Architecture", GitBranch],
] as const;
const base = "/api/v1";
let csrf = "";
async function api(path: string, method = "GET", data?: unknown) {
  const response = await fetch(base + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": csrf,
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify(data),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      error.message ||
        "Request failed (" +
          response.status +
          "). Check your GitHub connection.",
    );
  }
  return response.status === 204 ? null : response.json();
}

export default function Dashboard() {
  const [owner, setOwner] = useState<number | null>();
  const [theme, setTheme] = useState("system");
  const [page, setPage] = useState("Reviews");
  const [repos, setRepos] = useState<Repo[]>([]);
  const [selected, setSelected] = useState(0);
  const [pulls, setPulls] = useState<Pull[]>([]);
  const [reviews, setReviews] = useState<Review[]>([]);
  const [detail, setDetail] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [search, setSearch] = useState("");
  const repo = repos.find((r) => r.id === selected);
  const root = "/repositories/" + selected;
  const current = reviews.find((r) => r.id === detail);
  const loadRepos = useCallback(async () => {
    const rows: Repo[] = (await api("/repositories")).items;
    setRepos(rows);
    setSelected((id) =>
      rows.some((r) => r.id === id)
        ? id
        : rows.find((r) => r.enabled)?.id || rows[0]?.id || 0,
    );
  }, []);
  async function act(fn: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    setTheme(localStorage.getItem("theme") || "system");
    api("/me")
      .then((user) => {
        csrf = user.csrf;
        setOwner(user.id);
        void act(loadRepos);
      })
      .catch((e) => {
        setOwner(null);
        if (!/401|authenticated|login|sign in|session/i.test(e.message))
          setError(e.message);
      });
  }, [loadRepos]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  const loadHistory = useCallback(async () => {
    if (selected) setReviews((await api(root + "/reviews")).items);
  }, [root, selected]);
  useEffect(() => {
    setDetail("");
    setPulls([]);
    setReviews([]);
    if (!repo?.enabled) return;
    let active = true;
    const refresh = async () => {
      const data = await api(root + "/reviews");
      if (active) setReviews(data.items);
    };
    void act(async () => {
      await refresh();
      const data = await api(root + "/pulls");
      if (active) setPulls(data.items);
    });
    const timer = setInterval(
      () => refresh().catch((e) => setError(e.message)),
      8000,
    );
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [root, repo?.enabled]);
  const brand = (
    <strong className="brand">
      <span>
        <CodeXml size={21} />
      </span>
      ReviewForge
    </strong>
  );
  if (owner === undefined) return <main>Opening ReviewForge…</main>;
  if (owner === null)
    return (
      <div className="login">
        <section>
          {brand}
          <h1>Review your pull requests</h1>
          <p>Sign in with the owner account to open your workspace.</p>
          <a className="primary" href={base + "/auth/github/start"}>
            <Github size={18} /> Continue with GitHub
          </a>
          {error && <p role="alert">{error}</p>}
        </section>
      </div>
    );
  async function change(path: string, method: string, data: unknown) {
    await api(root + path, method, data);
    await loadRepos();
  }
  const completed = reviews.filter((r) => r.state === "completed");
  const latest = completed[0]?.result;
  const pending = reviews.filter((r) =>
    ["waiting", "queued", "running", "publishing"].includes(r.state),
  );
  return (
    <div className="shell">
      <aside>
        {brand}
        <nav>
          {navigation.map(([name, Icon]) => (
            <button
              key={name}
              className={page === name ? "active" : ""}
              onClick={() => {
                setPage(name);
                setDetail("");
              }}
            >
              <Icon size={17} />
              {name}
            </button>
          ))}
        </nav>
        <footer>
          <div className="row">
            {[Monitor, Sun, Moon].map((Icon, i) => {
              const mode = ["system", "light", "dark"][i];
              return (
                <button
                  key={mode}
                  aria-label={mode}
                  title={mode}
                  className={theme === mode ? "active" : ""}
                  onClick={() => {
                    setTheme(mode);
                    localStorage.setItem("theme", mode);
                  }}
                >
                  <Icon size={16} />
                </button>
              );
            })}
          </div>
          <button
            onClick={() =>
              act(async () => {
                await api("/auth/logout", "POST");
                location.reload();
              })
            }
          >
            <LogOut size={16} />
            Sign out
          </button>
        </footer>
      </aside>
      <main>
        <header>
          <select
            aria-label="Repository"
            value={selected}
            onChange={(e) => setSelected(Number(e.target.value))}
          >
            {!repos.length && <option value={0}>No repositories</option>}
            {repos.map((r) => (
              <option key={r.id} value={r.id}>
                {r.full_name}
              </option>
            ))}
          </select>
          <button
            disabled={busy}
            onClick={() =>
              act(async () => {
                await loadRepos();
                if (repo?.enabled) {
                  await loadHistory();
                  setPulls((await api(root + "/pulls")).items);
                }
              })
            }
          >
            <RefreshCw size={15} />
            Refresh
          </button>
        </header>
        {error && <p role="alert">{error}</p>}
        <h1>{page}</h1>
        {!repo ? (
          <section>
            <h2>Connect a repository</h2>
            <p>
              Install the configured ReviewForge GitHub App on a selected
              repository, then refresh.
            </p>
            <a href="https://github.com/settings/installations">
              Manage GitHub Apps ↗
            </a>
          </section>
        ) : page === "Repositories" ? (
          <Settings
            key={repo.id + "-" + repo.config_version}
            repo={repo}
            save={(path, method, data) => act(() => change(path, method, data))}
            busy={busy}
          />
        ) : !repo.enabled ? (
          <section>
            <h2>Reviews are disabled</h2>
            <button className="primary" onClick={() => setPage("Repositories")}>
              Configure repository <ArrowRight size={15} />
            </button>
          </section>
        ) : page === "Analytics" ? (
          <Analytics reviews={completed} />
        ) : page === "Architecture" ? (
          <Graph graph={latest?.architecture} />
        ) : current ? (
          <ReviewPanel
            key={current.id}
            review={current}
            back={() => setDetail("")}
            fail={setError}
          />
        ) : (
          <>
            <div className="stats">
              {[
                ["Open pull requests", pulls.length],
                ["In progress", pending.length],
                ["Completed reviews", completed.length],
              ].map(([name, value]) => (
                <section key={name}>
                  <small>{name}</small>
                  <b>{value}</b>
                </section>
              ))}
            </div>
            <section>
              <h2>Open pull requests</h2>
              {!pulls.length && <p>No open pull requests found.</p>}
              {pulls.map((p) => (
                <div className="item" key={p.number}>
                  <GitPullRequest size={17} />
                  <a href={p.html_url}>
                    #{p.number} {p.title}
                  </a>
                  <button
                    className="primary"
                    disabled={
                      busy || pending.some((r) => r.number === p.number)
                    }
                    onClick={() =>
                      act(async () => {
                        const created = await api(
                          root + "/pulls/" + p.number + "/reviews",
                          "POST",
                          {},
                        );
                        await loadHistory();
                        setDetail(created.review_id);
                      })
                    }
                  >
                    Review
                  </button>
                </div>
              ))}
            </section>
            <section>
              <div className="row">
                <h2>Review history</h2>
                <input
                  placeholder="Filter by PR or status"
                  aria-label="Filter reviews"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
              {!reviews.length && <p>Reviews will appear here as they run.</p>}
              {reviews
                .filter((r) =>
                  ("#" + r.number + " " + r.state).includes(
                    search.toLowerCase(),
                  ),
                )
                .map((r) => (
                  <button
                    key={r.id}
                    className="item"
                    onClick={() => setDetail(r.id)}
                  >
                    <CircleDot size={15} />#{r.number}
                    <code>{r.head_sha.slice(0, 7)}</code>
                    <small>{new Date(r.created_at).toLocaleString()}</small>
                    <span>{r.stage}</span>
                    <em>{r.state}</em>
                  </button>
                ))}
            </section>
          </>
        )}
      </main>
    </div>
  );
}

function Settings({
  repo,
  save,
  busy,
}: {
  repo: Repo;
  save: (path: string, method: string, data: unknown) => void;
  busy: boolean;
}) {
  const [rules, setRules] = useState(repo.rules.join("\n"));
  return (
    <>
      <section>
        <h2>{repo.full_name}</h2>
        {(["enabled", "auto_review"] as const).map((key) => (
          <label key={key}>
            <input
              type="checkbox"
              checked={repo[key]}
              disabled={busy}
              onChange={(e) => save("", "PATCH", { [key]: e.target.checked })}
            />
            {key === "enabled"
              ? "Enable reviews"
              : "Automatically review opened and updated pull requests"}
          </label>
        ))}
      </section>
      <section>
        <h2>Model access</h2>
        <p>
          Choose the first provider to try. Local Ollama is the final fallback.
        </p>
        <select
          aria-label="First provider"
          value={repo.provider_order[0]}
          disabled={busy}
          onChange={(e) =>
            save("", "PATCH", {
              provider_order:
                e.target.value === "gemini"
                  ? ["gemini", "groq", "ollama"]
                  : ["groq", "gemini", "ollama"],
            })
          }
        >
          <option value="gemini">Gemini</option>
          <option value="groq">Groq</option>
        </select>
        {repo.private && (
          <>
            <p>
              Each permission allows sending private code and review chat from
              this repository to that provider.
            </p>
            {["gemini", "groq"].map((name) => (
              <label key={name}>
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={!!repo.consents[name]}
                  onChange={(e) =>
                    save("/providers/" + name + "/consent", "PUT", {
                      allowed: e.target.checked,
                    })
                  }
                />
                Allow {name}
              </label>
            ))}
          </>
        )}
      </section>
      <section>
        <h2>Custom review rules</h2>
        <textarea
          aria-label="Rules"
          placeholder="One rule per line"
          value={rules}
          onChange={(e) => setRules(e.target.value)}
        />
        <button
          className="primary"
          disabled={busy}
          onClick={() =>
            save("/rules", "PUT", {
              rules: rules
                .split("\n")
                .map((s) => s.trim())
                .filter(Boolean),
              config_version: repo.config_version,
            })
          }
        >
          Save rules
        </button>
      </section>
    </>
  );
}

function ReviewPanel({
  review,
  back,
  fail,
}: {
  review: Review;
  back: () => void;
  fail: (message: string) => void;
}) {
  const [result, setResult] = useState<Result>({});
  const [tab, setTab] = useState("Findings");
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const path = "/reviews/" + review.id;
  useEffect(() => {
    let active = true;
    api(path)
      .then((data) => {
        if (active) setResult(data.result);
      })
      .catch((e) => fail(e.message));
    return () => {
      active = false;
    };
  }, [path, review.state, fail]);
  useEffect(() => {
    if (tab !== "Chat") return;
    let active = true;
    const refresh = () =>
      api(path + "/chat")
        .then((data) => {
          if (active) setMessages(data.items);
        })
        .catch((e) => fail(e.message));
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [path, tab, fail]);
  return (
    <section>
      <button onClick={back}>← History</button>
      <h2>
        Pull request #{review.number} · {review.stage}
      </h2>
      {result.url && <a href={result.url}>Open review on GitHub ↗</a>}
      {review.state === "completed" && (
        <>
          <p>{result.summary}</p>
          {result.coverage?.map((note, i) => (
            <p key={i}>{note}</p>
          ))}
          <div className="row">
            {["Findings", "Diff", "Report", "Chat"].map((name) => (
              <button
                key={name}
                className={name === tab ? "active" : ""}
                onClick={() => setTab(name)}
              >
                {name}
              </button>
            ))}
          </div>
          {tab === "Findings" && (
            <>
              {!result.findings?.length && (
                <p>No findings in the analyzed changes.</p>
              )}
              {result.findings?.map((f, i) => (
                <article key={i}>
                  <strong>
                    {f.category} · {f.severity}
                  </strong>
                  <p>
                    <code>
                      {f.path} · {f.line}
                    </code>
                  </p>
                  <p>{f.explanation}</p>
                  {f.replacement && <pre>{f.replacement}</pre>}
                </article>
              ))}
            </>
          )}
          {tab === "Report" && (
            <pre style={{ whiteSpace: "pre-wrap" }}>{result.body}</pre>
          )}
          {tab === "Diff" && <Diff text={result.diff || ""} />}
          {tab === "Chat" && (
            <>
              {messages.map((m) => (
                <article key={m.id}>
                  <strong>{m.question}</strong>
                  <p>{m.answer || m.state}</p>
                </article>
              ))}
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setSending(true);
                  try {
                    await api(path + "/chat", "POST", { question });
                    setQuestion("");
                    setMessages((await api(path + "/chat")).items);
                  } catch (e) {
                    fail((e as Error).message);
                  } finally {
                    setSending(false);
                  }
                }}
              >
                <textarea
                  aria-label="Question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask about this review"
                  maxLength={4000}
                />
                <button
                  className="primary"
                  disabled={!question.trim() || sending}
                >
                  <MessageSquare size={15} />
                  Ask
                </button>
              </form>
            </>
          )}
        </>
      )}
    </section>
  );
}

function Diff({ text }: { text: string }) {
  const [changes, setChanges] = useState(false);
  return (
    <>
      <label>
        <input
          type="checkbox"
          checked={changes}
          onChange={(e) => setChanges(e.target.checked)}
        />
        Changed lines only
      </label>
      <pre>
        {text.split("\n").map((line, i) => {
          const kind = line.startsWith("+")
            ? "added"
            : line.startsWith("-")
              ? "removed"
              : "";
          if (
            changes &&
            !kind &&
            !line.startsWith("@@") &&
            !line.startsWith("##")
          )
            return null;
          return (
            <div key={i} className={kind}>
              {line || " "}
            </div>
          );
        })}
      </pre>
    </>
  );
}

function Analytics({ reviews }: { reviews: Review[] }) {
  return (
    <section>
      <h2>
        <ShieldCheck size={18} /> Quality history
      </h2>
      {!reviews.length && <p>Complete a review to see quality metrics.</p>}
      {reviews.map((r) => (
        <article key={r.id}>
          <strong>
            #{r.number} · {new Date(r.created_at).toLocaleDateString()}
          </strong>
          {Object.entries(r.result.metrics || {}).map(([key, value]) => (
            <div className="item" key={key}>
              <span>{key.replaceAll("_", " ")}</span>
              {key === "score" && <meter min={0} max={100} value={value} />}
              <b>{String(value)}</b>
            </div>
          ))}
        </article>
      ))}
    </section>
  );
}

function Graph({ graph }: { graph?: Result["architecture"] }) {
  const [filter, setFilter] = useState("");
  return (
    <section>
      <h2>Dependencies in the latest review</h2>
      {!graph?.nodes.length ? (
        <p>No file relationships available yet.</p>
      ) : (
        <>
          <input
            aria-label="Find file"
            value={filter}
            placeholder="Find file"
            onChange={(e) => setFilter(e.target.value)}
          />
          {graph.nodes
            .filter((path) => path.includes(filter))
            .map((path) => {
              const edges = graph.edges.filter(([from]) => from === path);
              return (
                <article key={path}>
                  <code className="node">{path}</code>
                  {edges.map(([, to], i) => (
                    <div className="edge" key={i}>
                      <ArrowRight size={14} />
                      <button onClick={() => setFilter(to)}>{to}</button>
                    </div>
                  ))}
                </article>
              );
            })}
        </>
      )}
    </section>
  );
}
