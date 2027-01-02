import { useEffect, useMemo, useRef, useState } from "react";
import type { Account, Session, User, Workspace } from "./api";
import { Api, errorMessage, isAbort } from "./api";
import { Dashboard } from "./Dashboard";
import { Assistant } from "./Assistant";
import { DataPage } from "./Data";
import { Button, Empty, Loading, Notice } from "./ui";
import { currentMonth } from "./format";

type Auth = { token: string; expiresAt: number };
type Page = "dashboard" | "assistant" | "data";
const nav: { id: Page; label: string; icon: string }[] = [
  { id: "dashboard", label: "Overview", icon: "▦" },
  { id: "assistant", label: "Ask LifeOS", icon: "✦" },
  { id: "data", label: "Data library", icon: "▤" },
];
function Brand() {
  return (
    <div className="brand">
      <span className="brandmark" aria-hidden="true">
        <i />
        <i />
        <i />
        <i />
      </span>
      <span>
        Life<span className="brand-accent">OS</span>
      </span>
    </div>
  );
}
function Login({
  onSession,
  message,
}: {
  onSession: (session: Session) => void;
  message: string;
}) {
  const [register, setRegister] = useState(false),
    [email, setEmail] = useState(""),
    [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false),
    [err, setErr] = useState("");
  const lock = useRef(false),
    controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  async function submit() {
    if (lock.current) return;
    const c = new AbortController();
    controller.current = c;
    lock.current = true;
    setBusy(true);
    setErr("");
    const api = new Api();
    try {
      if (register) {
        await api.register(email, password, c.signal);
        if (!c.signal.aborted) setRegister(false);
      }
      const session = await api.login(email, password, c.signal);
      if (!c.signal.aborted) {
        setPassword("");
        onSession(session);
      }
    } catch (e) {
      if (!c.signal.aborted && !isAbort(e)) setErr(errorMessage(e));
    } finally {
      if (!c.signal.aborted) {
        lock.current = false;
        setBusy(false);
      }
    }
  }
  return (
    <div className="auth-layout">
      <section className="auth-aside">
        <Brand />
        <div className="auth-story">
          <div className="auth-orbit" aria-hidden="true">
            <div />
            <div />
            <div />
            <span>✦</span>
          </div>
          <h1>Understand your life, one data point at a time.</h1>
          <p>
            Your finances and personal knowledge, in one private local
            workspace.
          </p>
        </div>
        <span className="auth-footer">
          Local-first · Your data stays under your control
        </span>
      </section>
      <main className="auth-main">
        <div className="auth-form">
          <div className="mobile-brand">
            <Brand />
          </div>
          <p className="eyebrow">PERSONAL INTELLIGENCE</p>
          <h1>{register ? "Create your account" : "Welcome back"}</h1>
          <p className="subtle">
            {register
              ? "A personal workspace will be created automatically."
              : "Sign in to your LifeOS workspace."}
          </p>
          {message && <Notice>{message}</Notice>}
          {err && <Notice tone="error">{err}</Notice>}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submit();
            }}
          >
            <label>
              Email
              <input
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                disabled={busy}
              />
            </label>
            <label>
              Password
              <input
                type="password"
                autoComplete={register ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={12}
                maxLength={128}
                disabled={busy}
              />
            </label>
            {register && <small>Use at least 12 characters.</small>}
            <Button type="submit" variant="primary" disabled={busy}>
              {busy ? "Please wait…" : register ? "Create account" : "Sign in"}
            </Button>
          </form>
          <p className="auth-switch">
            {register ? "Already have an account?" : "New to LifeOS?"}{" "}
            <button
              type="button"
              className="text-button"
              disabled={busy}
              onClick={() => {
                setRegister((x) => !x);
                setErr("");
                setPassword("");
              }}
            >
              {register ? "Sign in" : "Create an account"}
            </button>
          </p>
          <p className="fine-print">
            Local development only. Sign-in tokens stay in memory; reloading the
            page signs you out.
          </p>
        </div>
      </main>
    </div>
  );
}

function SignedIn({ api, onLogout }: { api: Api; onLogout: () => void }) {
  const [user, setUser] = useState<User | null>(null),
    [workspaces, setWorkspaces] = useState<Workspace[]>([]),
    [ws, setWs] = useState(""),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [revision, setRevision] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    setLoading(true);
    setError("");
    Promise.all([api.me(c.signal), api.workspaces(c.signal)])
      .then(([u, w]) => {
        if (!c.signal.aborted) {
          setUser(u);
          setWorkspaces(w);
          setWs((prev) =>
            w.some((x) => x.workspace_id === prev)
              ? prev
              : (w[0]?.workspace_id ?? ""),
          );
        }
      })
      .catch((e) => {
        if (!c.signal.aborted && !isAbort(e)) setError(errorMessage(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setLoading(false);
      });
    return () => c.abort();
  }, [api, revision]);
  if (loading || error || !ws)
    return (
      <div className="bootstrap">
        <Brand />
        {loading ? (
          <Loading label="Loading workspace…" />
        ) : error ? (
          <Notice tone="error">
            {error}{" "}
            <Button onClick={() => setRevision((x) => x + 1)}>Retry</Button>
          </Notice>
        ) : (
          <Empty title="No accessible workspace">
            Contact your trusted local operator.
          </Empty>
        )}
        <Button onClick={onLogout}>Sign out</Button>
      </div>
    );
  return (
    <WorkspaceShell
      key={ws}
      api={api}
      workspace={ws}
      workspaces={workspaces}
      selectWorkspace={setWs}
      email={user?.email ?? ""}
      onLogout={onLogout}
    />
  );
}

function WorkspaceShell({
  api,
  workspace,
  workspaces,
  selectWorkspace,
  email,
  onLogout,
}: {
  api: Api;
  workspace: string;
  workspaces: Workspace[];
  selectWorkspace: (id: string) => void;
  email: string;
  onLogout: () => void;
}) {
  const [page, setPage] = useState<Page>("dashboard");
  const [accounts, setAccounts] = useState<Account[]>([]),
    [accountId, setAccountId] = useState(""),
    [accountError, setAccountError] = useState("");
  const [accountLoading, setAccountLoading] = useState(true),
    [more, setMore] = useState(false),
    [offset, setOffset] = useState(0),
    [revision, setRevision] = useState(0);
  const [month, setMonth] = useState(currentMonth());
  useEffect(() => {
    const c = new AbortController();
    setAccountLoading(true);
    setAccountError("");
    api
      .accounts(workspace, offset, c.signal)
      .then((rows) => {
        if (!c.signal.aborted) {
          setAccounts((prev) => (offset === 0 ? rows : [...prev, ...rows]));
          setMore(rows.length === 100);
          if (offset === 0)
            setAccountId((prev) =>
              rows.some((a) => a.account_id === prev)
                ? prev
                : (rows.find((a) => a.currency === "USD")?.account_id ?? ""),
            );
        }
      })
      .catch((e) => {
        if (!c.signal.aborted && !isAbort(e)) setAccountError(errorMessage(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setAccountLoading(false);
      });
    return () => c.abort();
  }, [api, workspace, offset, revision]);
  const selected = accounts.find((a) => a.account_id === accountId) ?? null;
  const refresh = () => {
    setOffset(0);
    setRevision((x) => x + 1);
  };
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Brand />
        <div className="workspace-picker">
          <label htmlFor="workspace">Workspace</label>
          <select
            id="workspace"
            value={workspace}
            onChange={(e) => selectWorkspace(e.target.value)}
          >
            {workspaces.map((w) => (
              <option key={w.workspace_id} value={w.workspace_id}>
                {w.name}
              </option>
            ))}
          </select>
        </div>
        <nav aria-label="Main navigation">
          {nav.map((n) => (
            <button
              key={n.id}
              className={page === n.id ? "active" : ""}
              aria-current={page === n.id ? "page" : undefined}
              onClick={() => setPage(n.id)}
            >
              <span aria-hidden="true">{n.icon}</span>
              {n.label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-label">
            <span className="status-dot" />
            Local workspace
          </div>
          <div className="identity">
            <span className="avatar">{email.slice(0, 1).toUpperCase()}</span>
            <div>
              <b>{email.split("@")[0]}</b>
              <small title={email}>{email}</small>
            </div>
          </div>
          <Button variant="plain" onClick={onLogout}>
            Sign out
          </Button>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span> {nav.find((n) => n.id === page)?.label}
          </div>
          <div className="account-picker">
            <label htmlFor="account">Account</label>
            <select
              id="account"
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              disabled={accountLoading}
            >
              <option value="">Select account</option>
              {accounts.map((a) => (
                <option value={a.account_id} key={a.account_id}>
                  {a.account_name} · {a.currency}
                </option>
              ))}
            </select>
          </div>
        </header>
        <div className="page-content">
          {accountError && (
            <Notice tone="error">
              {accountError} <Button onClick={refresh}>Retry</Button>
            </Notice>
          )}
          {page === "dashboard" && accountLoading ? (
            <Loading label="Loading accounts…" />
          ) : page === "dashboard" ? (
            <Dashboard
              key={workspace + ":" + accountId + ":" + month}
              api={api}
              workspace={workspace}
              account={selected}
              month={month}
              setMonth={setMonth}
              onAccounts={() => setPage("data")}
            />
          ) : page === "assistant" ? (
            <Assistant
              key={workspace + ":" + accountId}
              api={api}
              workspace={workspace}
              accounts={accounts}
              selectedAccount={selected?.currency === "USD" ? accountId : ""}
              month={month}
            />
          ) : (
            <DataPage
              api={api}
              workspace={workspace}
              accounts={accounts}
              moreAccounts={more && !accountLoading}
              loadMoreAccounts={() => setOffset(accounts.length)}
              accountError={accountError}
              refresh={refresh}
            />
          )}
        </div>
      </main>
    </div>
  );
}

export default function App() {
  const [auth, setAuth] = useState<Auth | null>(null),
    [message, setMessage] = useState("");
  const authRef = useRef<Auth | null>(null);
  authRef.current = auth;
  const api = useMemo(
    () =>
      auth
        ? new Api(auth.token, () => {
            if (authRef.current?.token !== auth.token) return;
            setAuth((old) => (old?.token === auth.token ? null : old));
            setMessage("Your session expired. Please sign in again.");
          })
        : null,
    [auth],
  );
  useEffect(() => {
    if (!auth) return;
    const t = setTimeout(
      () => {
        setAuth((old) => (old?.token === auth.token ? null : old));
        setMessage("Your session expired. Please sign in again.");
      },
      Math.max(0, auth.expiresAt - Date.now()),
    );
    return () => clearTimeout(t);
  }, [auth]);
  function logout() {
    // Clear browser state immediately; explicitly revoke the captured server
    // session. A failed network call cannot be presented as successful revoke.
    const captured = auth;
    setAuth(null);
    setMessage("Signed out of this page.");
    if (captured)
      new Api(captured.token).logout().catch(() => {
        if (!authRef.current)
          setMessage(
            "Signed out locally. Server session revocation could not be confirmed.",
          );
      });
  }
  return auth && api ? (
    <SignedIn api={api} onLogout={logout} />
  ) : (
    <Login
      message={message}
      onSession={(s) => {
        setMessage("");
        setAuth({
          token: s.access_token,
          expiresAt: Date.now() + s.expires_in * 1000,
        });
      }}
    />
  );
}
