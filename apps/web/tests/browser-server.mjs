// Deterministic synthetic upstreams for the actual built UI and gateway.
// Not bundled into the runtime image. No real accounts/credentials.
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
const ws = "11111111-1111-4111-8111-111111111111",
  ws2 = "22222222-2222-4222-8222-222222222222";
const acct = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  acct2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const users = new Map();
const sessions = new Map();
const now = () => new Date().toISOString();
function send(res, json, status = 200) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(status === 204 ? undefined : JSON.stringify(json));
}
async function body(req) {
  let text = "";
  for await (const c of req) text += c;
  return text ? JSON.parse(text) : {};
}
const fail = (res, status, code) => send(res, { detail: { code } }, status);
const auth = (req) => sessions.get(req.headers.authorization);
const identity = createServer(async (req, res) => {
  const u = new URL(req.url, "http://mock"),
    { pathname: p } = u;
  if (p === "/v1/auth/register") {
    await body(req);
    return send(res, {}, 201);
  }
  if (p === "/v1/auth/login") {
    const b = await body(req);
    if (!users.has(b.email))
      users.set(b.email, { email: b.email, conversations: new Map() });
    const token = randomUUID().replaceAll("-", "");
    sessions.set("Bearer " + token, users.get(b.email));
    return send(res, {
      access_token: token,
      expires_in: 43200,
      token_type: "bearer",
    });
  }
  const user = auth(req);
  if (!user) return fail(res, 401, "invalid_session");
  if (p === "/v1/auth/logout") {
    sessions.delete(req.headers.authorization);
    return send(res, null, 204);
  }
  if (p === "/v1/me") return send(res, { user_id: ws, email: user.email });
  if (p === "/v1/workspaces")
    return send(res, [
      { workspace_id: ws, name: "Personal", role: "owner" },
      { workspace_id: ws2, name: "Other workspace", role: "owner" },
    ]);
  if (p.endsWith("/accounts"))
    return send(res, [
      {
        account_id: p.includes(ws2) ? acct2 : acct,
        account_name: p.includes(ws2) ? "Second account" : "Synthetic checking",
        account_type: "checking",
        currency: "USD",
        created_at: now(),
      },
    ]);
  if (p.endsWith("/documents"))
    return send(res, [
      {
        document_id: ws,
        title: "Synthetic policy",
        source_key: "sample.md",
        updated_at: now(),
      },
    ]);
  fail(res, 404, "not_found");
});
function analytics(u, name) {
  const month = u.searchParams.get("month"),
    account_id = u.searchParams.get("account_id"),
    previous_month = u.searchParams.get("previous_month");
  const scope = {
    month,
    account_id,
    currency: "USD",
    ...(previous_month ? { previous_month } : {}),
  };
  const cash = {
    income: "4200.00",
    expenses: "1825.50",
    net_cashflow: "2374.50",
    transfer_net: "0.00",
  };
  const previous = {
    income: "4000.00",
    expenses: "2000.00",
    net_cashflow: "2000.00",
    transfer_net: "0.00",
  };
  const has = month === "2026-01";
  if (name === "spending")
    return {
      source: "analytics.mart_spending_by_category",
      scope,
      rows: has
        ? [
            { category: "Groceries", spending_total: "725.00" },
            { category: "Dining", spending_total: "350.50" },
          ]
        : [],
      limit: 20,
    };
  return {
    source: "analytics.mart_monthly_cashflow",
    scope,
    rows: has ? [cash] : [],
    ...(name === "compare"
      ? {
          previous: previous_month === "2025-12" ? previous : null,
          net_change: has && previous_month === "2025-12" ? "374.50" : null,
        }
      : {}),
  };
}
const query = createServer(async (req, res) => {
  const user = auth(req);
  if (!user) return fail(res, 401, "invalid_session");
  const u = new URL(req.url, "http://mock");
  const parts = u.pathname.split("/");
  const scope = parts[3],
    kind = parts[4],
    id = parts[5],
    isTurns = parts[6] === "turns";
  if (kind === "analytics") {
    if (u.searchParams.get("month") === "2026-03")
      return fail(res, 401, "invalid_session");
    return send(res, analytics(u, id));
  }
  if (kind !== "conversations") return fail(res, 404, "not_found");
  let records = user.conversations.get(scope);
  if (!records) {
    records = new Map();
    user.conversations.set(scope, records);
  }
  if (!id && req.method === "GET")
    return send(res, {
      items: [...records.values()].map((x) => x.metadata).reverse(),
      next_before: null,
    });
  if (!id && req.method === "POST") {
    const c = {
      conversation_id: randomUUID(),
      version: 0,
      created_at: now(),
      updated_at: now(),
      pending: null,
    };
    records.set(c.conversation_id, { metadata: c, turns: [] });
    return send(res, c, 201);
  }
  const record = records.get(id);
  if (!record) return fail(res, 404, "not_found");
  const metadata = record.metadata;
  if (!isTurns && req.method === "GET") return send(res, metadata);
  if (isTurns && req.method === "GET")
    return send(res, {
      items: record.turns.filter(
        (t) => t.turn_index > Number(u.searchParams.get("after") || 0),
      ),
      next_after: null,
    });
  if (isTurns && req.method === "POST") {
    const b = await body(req);
    if (record.turns.some((t) => t.client_turn_id === b.client_turn_id))
      return fail(res, 409, "turn_already_committed");
    if (b.expected_version !== metadata.version)
      return fail(res, 409, "version_conflict");
    if (b.question === "simulate conflict") {
      metadata.version++;
      record.turns.push({
        turn_index: metadata.version,
        client_turn_id: randomUUID(),
        request_id: randomUUID(),
        original_question: "External committed question",
        account_id: acct,
        clarification: null,
        status: "abstained",
        pending: null,
        created_at: now(),
      });
      return fail(res, 409, "version_conflict");
    }
    const clarify = !b.clarification && b.question === "How much did I spend?";
    const status = clarify ? "clarification_required" : "evidence_rendered";
    metadata.pending = clarify
      ? { intent: "cashflow", fields: ["month"] }
      : null;
    metadata.version++;
    metadata.updated_at = now();
    const request_id = randomUUID();
    const turn = {
      turn_index: metadata.version,
      client_turn_id: b.client_turn_id,
      request_id,
      original_question: b.question ?? record.turns.at(-1).original_question,
      account_id: b.account_id ?? record.turns.at(-1)?.account_id ?? null,
      clarification: b.clarification ?? null,
      status,
      pending: metadata.pending,
      created_at: now(),
    };
    record.turns.push(turn);
    const doc = b.question?.includes("documents");
    const example = doc
      ? {
          id: 1,
          tool: "documents",
          result: {
            source: "rag_chunks",
            rows: [
              {
                title: "Synthetic policy",
                chunk: 0,
                text: "<script>window.bad = true</script> Synthetic document content.",
              },
            ],
          },
        }
      : {
          id: 1,
          tool: "cashflow",
          result: analytics(
            new URL("http://mock?month=2026-01&account_id=" + acct),
            "cashflow",
          ),
        };
    return send(res, {
      conversation_id: id,
      version: metadata.version,
      client_turn_id: b.client_turn_id,
      pending: metadata.pending,
      response: {
        request_id,
        status,
        answer: clarify
          ? "Which month and year would you like to review?"
          : "Synthetic evidence response.",
        citations: clarify ? [] : [1],
        evidence: clarify ? [] : [example],
      },
    });
  }
  fail(res, 404, "not_found");
});
await Promise.all([
  new Promise((r) => identity.listen(8810, "127.0.0.1", r)),
  new Promise((r) => query.listen(8811, "127.0.0.1", r)),
]);
const child = spawn(process.execPath, ["server/index.mjs"], {
  stdio: "inherit",
  env: {
    ...process.env,
    PORT: "8080",
    BIND_HOST: "127.0.0.1",
    IDENTITY_ORIGIN: "http://127.0.0.1:8810",
    QUERY_ORIGIN: "http://127.0.0.1:8811",
  },
});
const stop = () => {
  child.kill();
  identity.closeAllConnections();
  query.closeAllConnections();
  identity.close();
  query.close();
};
process.on("SIGTERM", stop);
process.on("SIGINT", stop);
child.on("exit", (code) => {
  stop();
  process.exitCode = code ?? 0;
});
