import { useEffect, useRef, useState } from "react";
import type {
  Account,
  Answer,
  Conversation,
  Turn,
  TurnInput,
  TurnResult,
  Api,
  Evidence,
  Amount,
} from "./api";
import { ApiError, errorMessage, isAbort } from "./api";
import { money, timestamp, validMonth } from "./format";
import { Button, Empty, Loading, Notice } from "./ui";

function EvidenceView({ e }: { e: Evidence }) {
  const rows = e.result.rows;
  return (
    <div className="evidence-card">
      <div className="evidence-title">
        <b>
          [{e.id}]{" "}
          {e.tool === "documents"
            ? "Document excerpts"
            : e.tool === "spending"
              ? "Spending categories"
              : e.tool === "compare"
                ? "Cash flow comparison"
                : "Monthly cash flow"}
        </b>
        <span className="muted">{e.result.scope?.month ?? ""}</span>
      </div>
      {rows.length === 0 && !e.result.previous ? (
        <p className="muted">No matching evidence.</p>
      ) : e.tool === "documents" ? (
        rows.map((r, i) => (
          <div className="excerpt" key={i}>
            <b>
              {String(r.title ?? r.source_key ?? "Document")} · chunk{" "}
              {String(r.chunk ?? "")}
            </b>
            <p>{String(r.text ?? "")}</p>
          </div>
        ))
      ) : e.tool === "spending" ? (
        <div className="evidence-rows">
          {rows.map((r, i) => (
            <div key={i}>
              <span>{String(r.category ?? "Uncategorized")}</span>
              <b>{money(r.spending_total as Amount)}</b>
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="evidence-rows">
            {rows.flatMap((r, i) =>
              Object.entries(r)
                .filter(([key]) =>
                  [
                    "income",
                    "expenses",
                    "net_cashflow",
                    "transfer_net",
                  ].includes(key),
                )
                .map(([key, value]) => (
                  <div key={i + key}>
                    <span>{key.replaceAll("_", " ")}</span>
                    <b>{money(value as Amount)}</b>
                  </div>
                )),
            )}
          </div>
          {e.tool === "compare" && (
            <div className="evidence-rows">
              <div>
                <span>Previous net cash flow</span>
                <b>
                  {money(e.result.previous?.net_cashflow as Amount | undefined)}
                </b>
              </div>
              <div>
                <span>Net change</span>
                <b>{money(e.result.net_change)}</b>
              </div>
            </div>
          )}
        </>
      )}
      <small className="breakable">Source: {e.result.source}</small>
    </div>
  );
}
function AnswerView({ answer }: { answer: Answer }) {
  if (answer.status === "clarification_required")
    return (
      <div className="assistant-message">
        <p>{answer.answer}</p>
      </div>
    );
  if (answer.status === "abstained")
    return (
      <div className="assistant-message">
        <p>{answer.answer}</p>
        {answer.evidence.map((e) => (
          <EvidenceView key={e.id} e={e} />
        ))}
      </div>
    );
  return (
    <div className="assistant-message">
      <p>Evidence retrieved from your authorized workspace.</p>
      {answer.evidence.map((e) => (
        <EvidenceView key={e.id} e={e} />
      ))}
      <details>
        <summary>Original deterministic response</summary>
        <pre>{answer.answer}</pre>
      </details>
      <small>
        Citations:{" "}
        {answer.citations.map((x) => "[" + x + "]").join(" ") || "None"}
      </small>
    </div>
  );
}
function StoredTurn({ turn, answer }: { turn: Turn; answer?: Answer }) {
  return (
    <article className="turn">
      <div className="turn-time">
        Turn {turn.turn_index} · {timestamp(turn.created_at)}
      </div>
      <div className="user-message">
        {turn.clarification ? (
          <>
            Clarification: {turn.clarification.month}
            {turn.clarification.previous_month
              ? " compared with " + turn.clarification.previous_month
              : ""}
          </>
        ) : (
          turn.original_question
        )}
      </div>
      {answer ? (
        <AnswerView answer={answer} />
      ) : (
        <div className="assistant-message historical">
          {turn.status === "clarification_required"
            ? "Clarification required — " +
              (turn.pending?.fields.join(", ") || "dates")
            : turn.status === "abstained"
              ? "Assistant abstained."
              : "Evidence was returned for this turn."}
          {turn.status !== "clarification_required" && (
            <small>
              Only turn metadata is stored. Ask again to retrieve current
              evidence.
            </small>
          )}
        </div>
      )}
    </article>
  );
}
export function Assistant({
  api,
  workspace,
  accounts,
  selectedAccount,
  month,
}: {
  api: Api;
  workspace: string;
  accounts: Account[];
  selectedAccount: string;
  month: string;
}) {
  const [items, setItems] = useState<Conversation[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(true);
  const [err, setErr] = useState("");
  const [revision, setRevision] = useState(0);
  const life = useRef<AbortController | null>(null);
  const listLock = useRef(false);
  useEffect(() => {
    const c = new AbortController();
    life.current = c;
    setBusy(true);
    setErr("");
    listLock.current = true;
    api
      .conversations(workspace, null, c.signal)
      .then((page) => {
        if (!c.signal.aborted) {
          setItems(page.items);
          setCursor(page.next_before);
          setSelected((prev) =>
            page.items.some((x) => x.conversation_id === prev)
              ? prev
              : (page.items[0]?.conversation_id ?? ""),
          );
        }
      })
      .catch((e) => {
        if (!c.signal.aborted && !isAbort(e)) setErr(errorMessage(e));
      })
      .finally(() => {
        if (!c.signal.aborted) {
          setBusy(false);
          listLock.current = false;
        }
      });
    return () => {
      c.abort();
      listLock.current = false;
    };
  }, [api, workspace, revision]);
  async function create() {
    if (listLock.current) return;
    const c = life.current;
    if (!c || c.signal.aborted) return;
    listLock.current = true;
    setBusy(true);
    setErr("");
    try {
      const created = await api.createConversation(workspace, c.signal);
      if (!c.signal.aborted) {
        setItems((prev) => [
          created,
          ...prev.filter((x) => x.conversation_id !== created.conversation_id),
        ]);
        setSelected(created.conversation_id);
      }
    } catch (e) {
      if (!c.signal.aborted && !isAbort(e)) setErr(errorMessage(e));
    } finally {
      if (!c.signal.aborted) {
        setBusy(false);
        listLock.current = false;
      }
    }
  }
  async function more() {
    if (listLock.current || !cursor) return;
    const c = life.current;
    if (!c || c.signal.aborted) return;
    listLock.current = true;
    setBusy(true);
    setErr("");
    try {
      const page = await api.conversations(workspace, cursor, c.signal);
      if (!c.signal.aborted) {
        setItems((prev) => [
          ...prev,
          ...page.items.filter(
            (x) => !prev.some((p) => p.conversation_id === x.conversation_id),
          ),
        ]);
        setCursor(page.next_before);
      }
    } catch (e) {
      if (!c.signal.aborted && !isAbort(e)) setErr(errorMessage(e));
    } finally {
      if (!c.signal.aborted) {
        setBusy(false);
        listLock.current = false;
      }
    }
  }
  const update = (c: Conversation) =>
    setItems((prev) =>
      prev.map((x) => (x.conversation_id === c.conversation_id ? c : x)),
    );
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">INTELLIGENCE</p>
          <h1>Ask LifeOS</h1>
          <p className="subtle">
            Explore your finances and indexed documents with grounded evidence.
          </p>
        </div>
        <Button variant="primary" disabled={busy} onClick={create}>
          + New conversation
        </Button>
      </div>
      {err && (
        <Notice tone="error">
          {err}{" "}
          <Button onClick={() => setRevision((x) => x + 1)}>Reload</Button>
        </Notice>
      )}
      <div className="assistant-grid">
        <section className="panel conversation-list">
          <div className="panel-heading">
            <h2>Conversations</h2>
          </div>
          {items.length === 0 && !busy ? (
            <p className="muted">No conversations yet.</p>
          ) : (
            items.map((c) => (
              <button
                className={
                  "conversation-item " +
                  (selected === c.conversation_id ? "selected" : "")
                }
                key={c.conversation_id}
                onClick={() => setSelected(c.conversation_id)}
                aria-pressed={selected === c.conversation_id}
              >
                <b>{timestamp(c.created_at)}</b>
                <small>
                  {c.version} {c.version === 1 ? "turn" : "turns"}
                  {c.pending ? " · Needs clarification" : ""}
                </small>
              </button>
            ))
          )}
          {busy ? (
            <Loading />
          ) : (
            cursor && <Button onClick={more}>Load more</Button>
          )}
        </section>
        <section className="panel conversation-panel">
          {selected ? (
            <ConversationView
              key={selected}
              {...{ api, workspace, accounts, selectedAccount, month }}
              id={selected}
              update={update}
            />
          ) : (
            <Empty title="Start a conversation">
              Ask a question about an account or a document. Select New
              conversation to begin.
            </Empty>
          )}
        </section>
      </div>
    </>
  );
}

function ConversationView({
  api,
  workspace,
  id,
  accounts,
  selectedAccount,
  month,
  update,
}: {
  api: Api;
  workspace: string;
  id: string;
  accounts: Account[];
  selectedAccount: string;
  month: string;
  update: (c: Conversation) => void;
}) {
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [history, setHistory] = useState<Turn[]>([]);
  const [answers, setAnswers] = useState<Record<number, Answer>>({});
  const [question, setQuestion] = useState("");
  const [account, setAccount] = useState(selectedAccount);
  const [replyMonth, setReplyMonth] = useState(month);
  const [replyPrevious, setReplyPrevious] = useState("");
  const [newQuestion, setNewQuestion] = useState(false);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState("");
  const [notice, setNotice] = useState("");
  const [reload, setReload] = useState(0);
  const [uncertain, setUncertain] = useState(false);
  const historyRef = useRef<HTMLDivElement>(null);
  const controller = useRef<AbortController | null>(null);
  const locked = useRef(false);
  const retry = useRef<{ signature: string; input: TurnInput } | null>(null);
  const updateRef = useRef(update);
  updateRef.current = update;

  // Read metadata then latest page. The metadata version bounds the history
  // snapshot; if another client advances afterward, POST's expected_version
  // catches it. Keep in-memory evidence only for this mounted conversation.
  async function synchronize(signal: AbortSignal) {
    const c = await api.conversation(workspace, id, signal);
    const p = await api.history(
      workspace,
      id,
      Math.max(0, c.version - 50),
      signal,
    );
    if (signal.aborted) return null;
    const turns = p.items.filter((t) => t.turn_index <= c.version);
    setConversation(c);
    setHistory(turns);
    updateRef.current(c);
    return { c, turns };
  }
  useEffect(() => {
    const c = new AbortController();
    controller.current = c;
    locked.current = true;
    setLoading(true);
    setErr("");
    setNotice("");
    setAnswers({});
    setUncertain(false);
    retry.current = null;
    synchronize(c.signal)
      .catch((e) => {
        if (!isAbort(e) && !c.signal.aborted) setErr(errorMessage(e));
      })
      .finally(() => {
        if (!c.signal.aborted) {
          setLoading(false);
          locked.current = false;
        }
      });
    return () => {
      c.abort();
      locked.current = false;
    };
    // Scope is stable while this keyed component is mounted.
  }, [api, workspace, id, reload]);
  const latest = history.at(-1);
  useEffect(() => {
    const h = historyRef.current;
    if (h) h.scrollTop = h.scrollHeight;
  }, [latest?.turn_index, sending]);
  const hasPending = !!conversation?.pending;
  const clarify = hasPending && !newQuestion;
  const pendingAccount =
    clarify && latest?.turn_index === conversation?.version
      ? latest?.account_id
      : null;
  const inherited = !!pendingAccount;
  const allowedAccount = accounts.find((a) => a.account_id === pendingAccount);
  const compare =
    clarify && conversation?.pending?.fields.includes("previous_month");
  const effectiveAccount = clarify && pendingAccount ? pendingAccount : account;
  const usableAccounts = accounts.filter((a) => a.currency === "USD");
  const accountValid =
    !effectiveAccount ||
    usableAccounts.some((a) => a.account_id === effectiveAccount);
  const stateValid = !clarify || latest?.turn_index === conversation?.version;
  const canSubmit =
    !!conversation &&
    !sending &&
    !loading &&
    !uncertain &&
    accountValid &&
    stateValid &&
    (clarify
      ? validMonth(replyMonth) &&
        (!compare ||
          (validMonth(replyPrevious) && replyPrevious !== replyMonth)) &&
        !!effectiveAccount
      : !!question.trim());

  async function older() {
    if (locked.current || !history.length) return;
    const c = controller.current;
    if (!c || c.signal.aborted) return;
    locked.current = true;
    setLoading(true);
    setErr("");
    const first = history[0].turn_index;
    try {
      const p = await api.history(
        workspace,
        id,
        Math.max(0, first - 51),
        c.signal,
      );
      if (!c.signal.aborted)
        setHistory((prev) => [
          ...p.items.filter((t) => t.turn_index < first),
          ...prev,
        ]);
    } catch (e) {
      if (!c.signal.aborted && !isAbort(e)) setErr(errorMessage(e));
    } finally {
      if (!c.signal.aborted) {
        locked.current = false;
        setLoading(false);
      }
    }
  }

  async function submit() {
    if (!canSubmit || !conversation || locked.current) return;
    const c = controller.current;
    if (!c || c.signal.aborted) return;
    locked.current = true;
    setSending(true);
    setErr("");
    setNotice("");
    const payload = clarify
      ? {
          clarification: {
            month: replyMonth,
            ...(compare ? { previous_month: replyPrevious } : {}),
          },
        }
      : { question: question.trim() };
    // Omit inherited scope; the server retrieves it from the committed turn.
    const scope =
      effectiveAccount && !inherited ? { account_id: effectiveAccount } : {};
    const signature = JSON.stringify({
      version: conversation.version,
      payload,
      scope,
    });
    const input: TurnInput =
      retry.current?.signature === signature
        ? retry.current.input
        : {
            client_turn_id: crypto.randomUUID(),
            expected_version: conversation.version,
            ...scope,
            ...payload,
          };
    retry.current = { signature, input };
    try {
      const result: TurnResult = await api.turn(workspace, id, input, c.signal);
      if (c.signal.aborted) return;
      // Evidence lives only here, not in browser storage. Server turn metadata
      // includes the original question for a clarification.
      const t: Turn = {
        turn_index: result.version,
        client_turn_id: result.client_turn_id,
        request_id: result.response.request_id,
        original_question: clarify
          ? latest!.original_question
          : question.trim(),
        account_id: effectiveAccount || null,
        clarification: input.clarification ?? null,
        status: result.response.status,
        pending: result.pending,
        created_at: new Date().toISOString(),
      };
      const next = {
        ...conversation,
        version: result.version,
        pending: result.pending,
        updated_at: t.created_at,
      };
      setHistory((prev) => [...prev, t]);
      setAnswers((prev) => ({ ...prev, [t.turn_index]: result.response }));
      setConversation(next);
      updateRef.current(next);
      retry.current = null;
      setQuestion("");
      setReplyPrevious("");
      setNewQuestion(false);
    } catch (e) {
      if (c.signal.aborted || isAbort(e)) return;
      setErr(errorMessage(e));
      // No automatic resend. Reconcile state for conflicts and ambiguous
      // transport/server failures. A same-version manual retry reuses its UUID.
      if (
        e instanceof ApiError &&
        (e.status === 409 || e.status === 0 || e.status >= 500)
      ) {
        try {
          const fresh = await synchronize(c.signal);
          if (fresh) {
            setAnswers({});
            const committed = fresh.turns.some(
              (t) => t.client_turn_id === input.client_turn_id,
            );
            if (committed) {
              retry.current = null;
              setQuestion("");
              setNewQuestion(false);
              setErr("");
              setNotice(
                "This turn was committed. Its evidence was not retained; history is up to date.",
              );
            } else if (
              fresh.c.version !== input.expected_version ||
              e.status === 409
            ) {
              retry.current = null;
              setNotice(
                "Conversation state was refreshed. Review the history and pending fields before sending another turn.",
              );
            }
          }
        } catch (syncError) {
          if (!c.signal.aborted && !isAbort(syncError)) {
            setUncertain(true);
            setNotice(
              "Could not verify the turn. Refresh conversation before retrying.",
            );
          }
        }
      }
    } finally {
      if (!c.signal.aborted) {
        locked.current = false;
        setSending(false);
      }
    }
  }

  return (
    <div className="chat">
      <div className="chat-top">
        <div>
          <h2>Conversation</h2>
          <p className="muted">
            Version {conversation?.version ?? "—"} · Private to this user
          </p>
        </div>
        <Button
          disabled={loading || sending}
          onClick={() => setReload((x) => x + 1)}
        >
          Refresh
        </Button>
      </div>
      {err && <Notice tone="error">{err}</Notice>}
      {notice && <Notice>{notice}</Notice>}
      <div className="chat-history" ref={historyRef}>
        {history[0]?.turn_index > 1 && (
          <Button onClick={older} disabled={loading || sending}>
            Load older turns
          </Button>
        )}
        {loading && <Loading />}
        {!loading && history.length === 0 && conversation && (
          <Empty title="What would you like to know?">
            <div className="suggestions">
              {[
                "How much did I spend?",
                "Show spending categories for " +
                  (validMonth(month) ? month : "2026-01"),
                "Find information in my documents",
              ].map((q) => (
                <Button
                  key={q}
                  onClick={() => {
                    setQuestion(q);
                    setNewQuestion(true);
                  }}
                >
                  {q}
                </Button>
              ))}
            </div>
          </Empty>
        )}
        {history.map((t) => (
          <StoredTurn
            key={t.turn_index}
            turn={t}
            answer={answers[t.turn_index]}
          />
        ))}
        {sending && (
          <Loading label="Checking your question and retrieving evidence…" />
        )}
      </div>
      {conversation && (
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          {hasPending && (
            <div className="pending-banner">
              <b>
                {clarify ? "Clarification required" : "Starting a new question"}
              </b>
              <Button
                disabled={sending || loading}
                variant="plain"
                onClick={() => {
                  setNewQuestion((x) => !x);
                  retry.current = null;
                }}
              >
                {clarify ? "Start a new question" : "Return to clarification"}
              </Button>
            </div>
          )}
          {clarify ? (
            <>
              <p className="composer-label">
                {compare
                  ? "Choose both comparison months."
                  : "Choose a month and year."}
              </p>
              <div className="clarification-fields">
                <label>
                  Month
                  <input
                    type="month"
                    aria-label="Clarification month"
                    value={replyMonth}
                    onChange={(e) => setReplyMonth(e.target.value)}
                    required
                    disabled={sending}
                  />
                </label>
                {compare && (
                  <label>
                    Previous month
                    <input
                      type="month"
                      aria-label="Previous month"
                      value={replyPrevious}
                      onChange={(e) => setReplyPrevious(e.target.value)}
                      required
                      disabled={sending}
                    />
                  </label>
                )}
              </div>
              {!stateValid && (
                <Notice tone="error">
                  The latest turn could not be read. Refresh before replying.
                </Notice>
              )}
            </>
          ) : (
            <div className="question-field">
              <label htmlFor="question">Question</label>
              <textarea
                id="question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                disabled={sending}
                placeholder="Ask about spending, income or your documents…"
                maxLength={1800}
                rows={3}
                required
              />
            </div>
          )}
          <div className="compose-bottom">
            <label>
              Account
              {inherited ? (
                <span className="fixed-account">
                  {allowedAccount?.account_name ??
                    "Account no longer available"}
                </span>
              ) : (
                <select
                  aria-label="Assistant account"
                  value={account}
                  onChange={(e) => setAccount(e.target.value)}
                  disabled={sending}
                >
                  <option value="">No account (documents)</option>
                  {usableAccounts.map((a) => (
                    <option key={a.account_id} value={a.account_id}>
                      {a.account_name}
                    </option>
                  ))}
                </select>
              )}
            </label>
            <Button variant="primary" type="submit" disabled={!canSubmit}>
              {sending
                ? "Working…"
                : clarify
                  ? "Submit dates"
                  : "Send question"}
            </Button>
          </div>
          {!accountValid && (
            <Notice tone="error">
              The selected account is not available. Choose a new question and
              an authorized account.
            </Notice>
          )}
          <small className="muted">
            Only questions and turn metadata persist. Retrieved evidence is
            transient.
          </small>
        </form>
      )}
    </div>
  );
}
