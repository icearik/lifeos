import { useEffect, useState } from "react";
import type { Api, Account, Cash, Cashflow, Spending, Compare } from "./api";
import { errorMessage, isAbort } from "./api";
import {
  money,
  magnitude,
  monthLabel,
  previousMonth,
  validMonth,
} from "./format";
import { Button, Empty, Loading, Notice } from "./ui";

type Result<T> = { data?: T; error?: string };
type Snapshot = {
  cash: Result<Cashflow>;
  spend: Result<Spending>;
  compare: Result<Compare>;
};
const settle = async <T,>(fn: Promise<T>): Promise<Result<T>> => {
  try {
    return { data: await fn };
  } catch (e) {
    if (isAbort(e)) throw e;
    return { error: errorMessage(e) };
  }
};
function Stat({
  label,
  value,
  accent = "",
  hint,
}: {
  label: string;
  value: string;
  accent?: string;
  hint: string;
}) {
  return (
    <section className="metric panel">
      <span className="muted">{label}</span>
      <strong className={accent}>{value}</strong>
      <small>{hint}</small>
    </section>
  );
}
function CashBars({
  current,
  previous,
  month,
  prior,
}: {
  current: Cash | null;
  previous: Cash | null;
  month: string;
  prior: string;
}) {
  const max = Math.max(
    1,
    ...[current, previous].flatMap((row) =>
      row ? [magnitude(row.income), magnitude(row.expenses)] : [],
    ),
  );
  return (
    <div className="cash-bars">
      {[
        { row: current, label: monthLabel(month) },
        { row: previous, label: monthLabel(prior) },
      ].map(({ row, label }) => (
        <div className="cash-month" key={label}>
          <div className="cash-label">{label}</div>
          {row ? (
            <>
              <div className="bar-line">
                <span>Income</span>
                <div className="track">
                  <div
                    className="fill income"
                    style={{ width: (magnitude(row.income) / max) * 100 + "%" }}
                  />
                </div>
                <b>{money(row.income)}</b>
              </div>
              <div className="bar-line">
                <span>Expenses</span>
                <div className="track">
                  <div
                    className="fill expense"
                    style={{
                      width: (magnitude(row.expenses) / max) * 100 + "%",
                    }}
                  />
                </div>
                <b>{money(row.expenses)}</b>
              </div>
            </>
          ) : (
            <p className="muted">No rows for this month.</p>
          )}
        </div>
      ))}
    </div>
  );
}
export function Dashboard({
  api,
  workspace,
  account,
  month,
  setMonth,
  onAccounts,
}: {
  api: Api;
  workspace: string;
  account: Account | null;
  month: string;
  setMonth: (v: string) => void;
  onAccounts: () => void;
}) {
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<Snapshot | null>(null);
  const prior = previousMonth(month);
  useEffect(() => {
    setState(null);
    if (!account || account.currency !== "USD" || !validMonth(month) || !prior)
      return;
    const c = new AbortController();
    Promise.all([
      settle(api.cashflow(workspace, account.account_id, month, c.signal)),
      settle(api.spending(workspace, account.account_id, month, c.signal)),
      settle(
        api.compare(workspace, account.account_id, month, prior, c.signal),
      ),
    ])
      .then(([cash, spend, compare]) => {
        if (!c.signal.aborted) setState({ cash, spend, compare });
      })
      .catch(() => {});
    return () => c.abort();
  }, [
    api,
    workspace,
    account?.account_id,
    account?.currency,
    month,
    prior,
    retry,
  ]);
  const current = state?.cash.data?.rows[0] ?? null;
  const prev = state?.compare.data?.previous ?? null;
  const spend = state?.spend.data?.rows ?? [];
  const max = Math.max(1, ...spend.map((row) => magnitude(row.spending_total)));
  return (
    <>
      <div className="page-heading">
        <div>
          <p className="eyebrow">FINANCES</p>
          <h1>Your money at a glance</h1>
          <p className="subtle">
            Monthly income, spending and cash flow for your selected account.
          </p>
        </div>
        <div className="month-control">
          <label htmlFor="dashboard-month">Reporting month</label>
          <input
            id="dashboard-month"
            type="month"
            value={month}
            min="0002-01"
            onChange={(e) => setMonth(e.target.value)}
          />
        </div>
      </div>
      {!account ? (
        <section className="panel">
          <Empty title="No account selected">
            Select an owned USD account, or set up a synthetic account using the
            sprint guide.
            <p>
              <Button onClick={onAccounts}>View data</Button>
            </p>
          </Empty>
        </section>
      ) : account.currency !== "USD" ? (
        <Notice tone="error">
          Analytics currently supports USD accounts only.
        </Notice>
      ) : !validMonth(month) || !prior ? (
        <Notice>Choose a valid reporting month.</Notice>
      ) : !state ? (
        <section className="panel">
          <Loading label="Fetching your analytical marts…" />
        </section>
      ) : (
        <>
          <div className="section-meta">
            <div>
              <span className="status-dot" /> <b>{account.account_name}</b>
              <span className="muted"> · {monthLabel(month)} · USD</span>
            </div>
            <Button onClick={() => setRetry((x) => x + 1)}>Refresh</Button>
          </div>
          {state.cash.error ? (
            <Notice tone="error">{state.cash.error}</Notice>
          ) : !current ? (
            <Notice>
              No cashflow rows for {monthLabel(month)}. This is missing
              evidence, not zero spending. Try a month containing ingested
              transactions and run dbt build.
            </Notice>
          ) : null}
          <div className="metrics">
            <Stat
              label="Income"
              value={money(current?.income)}
              accent="positive"
              hint="Monthly inflows"
            />
            <Stat
              label="Expenses"
              value={money(current?.expenses)}
              hint="Monthly spending"
            />
            <Stat
              label="Net cash flow"
              value={money(current?.net_cashflow)}
              accent={
                current && Number(current.net_cashflow) < 0
                  ? "negative"
                  : "positive"
              }
              hint="Income minus expenses"
            />
            <Stat
              label="Net transfers"
              value={money(current?.transfer_net)}
              hint="Transfers shown separately"
            />
          </div>
          <div className="dashboard-grid">
            <section className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h2>Cash flow comparison</h2>
                  <p className="muted">Current month vs previous month</p>
                </div>
                <span className="tag">USD</span>
              </div>
              {state.compare.error ? (
                <Notice tone="error">{state.compare.error}</Notice>
              ) : (
                <>
                  <CashBars
                    current={current}
                    previous={prev}
                    month={month}
                    prior={prior}
                  />
                  <div className="change-block">
                    <span>Net cash flow change</span>
                    <strong
                      className={
                        Number(state.compare.data?.net_change) < 0
                          ? "negative"
                          : "positive"
                      }
                    >
                      {money(state.compare.data?.net_change)}
                    </strong>
                    <small>
                      {state.compare.data?.net_change == null
                        ? "Both months need evidence to calculate change."
                        : "Current net cash flow minus previous month."}
                    </small>
                  </div>
                </>
              )}
            </section>
            <section className="panel chart-panel">
              <div className="panel-heading">
                <div>
                  <h2>Spending by category</h2>
                  <p className="muted">Top categories · up to 20</p>
                </div>
              </div>
              {state.spend.error ? (
                <Notice tone="error">{state.spend.error}</Notice>
              ) : spend.length === 0 ? (
                <Empty title="No category evidence">
                  No spending rows exist for this account and month.
                </Empty>
              ) : (
                <div className="category-list">
                  {spend.map((row, i) => (
                    <div key={i} className="category">
                      <div>
                        <span>{row.category ?? "Uncategorized"}</span>
                        <b>{money(row.spending_total)}</b>
                      </div>
                      <div className="track">
                        <div
                          className="fill category-fill"
                          style={{
                            width:
                              (magnitude(row.spending_total) / max) * 100 + "%",
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
          <div className="fine-print">
            Source: <code>analytics.mart_monthly_cashflow</code> and{" "}
            <code>analytics.mart_spending_by_category</code>. Figures reflect
            the last dbt build; they are not live bank balances.
          </div>
        </>
      )}
    </>
  );
}
