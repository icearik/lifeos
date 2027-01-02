export type Workspace = { workspace_id: string; name: string; role: string };
export type Account = {
  account_id: string;
  account_name: string;
  account_type: string;
  currency: string;
  created_at: string;
};
export type DocumentRecord = {
  document_id: string;
  source_key: string;
  title: string;
  updated_at: string;
};
export type User = { user_id: string; email: string };
export type Session = {
  access_token: string;
  expires_in: number;
  token_type: string;
};
export type Amount = string | number;
export type Cash = {
  income: Amount;
  expenses: Amount;
  net_cashflow: Amount;
  transfer_net: Amount;
};
export type Spend = { category: string | null; spending_total: Amount };
export type Scope = {
  account_id: string;
  currency: string;
  month: string;
  previous_month?: string;
};
export type Cashflow = { source: string; scope: Scope; rows: Cash[] };
export type Spending = {
  source: string;
  scope: Scope;
  rows: Spend[];
  limit: number;
};
export type Compare = Cashflow & {
  previous: Cash | null;
  net_change: Amount | null;
};
export type Pending = {
  intent: "cashflow" | "spending" | "compare";
  fields: ("month" | "previous_month")[];
};
export type Conversation = {
  conversation_id: string;
  version: number;
  created_at: string;
  updated_at: string;
  pending: Pending | null;
};
export type Clarification = { month: string; previous_month?: string | null };
export type TurnStatus =
  | "clarification_required"
  | "evidence_rendered"
  | "abstained";
export type Turn = {
  turn_index: number;
  client_turn_id: string;
  request_id: string;
  original_question: string;
  account_id: string | null;
  clarification: Clarification | null;
  status: TurnStatus;
  pending: Pending | null;
  created_at: string;
};
export type Evidence = {
  id: number;
  tool: "cashflow" | "spending" | "compare" | "documents";
  result: {
    source: string;
    scope?: Scope;
    rows: Record<string, unknown>[];
    previous?: Record<string, unknown> | null;
    net_change?: Amount | null;
  };
};
export type Answer = {
  request_id: string;
  status: TurnStatus;
  answer: string;
  citations: number[];
  evidence: Evidence[];
};
export type TurnResult = {
  conversation_id: string;
  version: number;
  client_turn_id: string;
  pending: Pending | null;
  response: Answer;
};
export type ConversationPage = {
  items: Conversation[];
  next_before: string | null;
};
export type HistoryPage = { items: Turn[]; next_after: number | null };
export type TurnInput = {
  client_turn_id: string;
  expected_version: number;
  account_id?: string;
} & (
  | { question: string; clarification?: never }
  | { question?: never; clarification: Clarification }
);
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
  ) {
    super(messageFor(code, status));
    this.name = "ApiError";
  }
}
const messages: Record<string, string> = {
  invalid_credentials: "Email or password is incorrect.",
  invalid_session: "Your session has expired. Please sign in again.",
  registration_unavailable: "Registration is unavailable for this email.",
  invalid_input: "Check your input and try again.",
  not_found: "This resource is not available in your workspace.",
  account_required: "Choose an authorized USD account for financial questions.",
  clarification_account_mismatch: "Use the account from the original question.",
  clarification_fields_required: "Supply the requested month fields.",
  clarification_intent_mismatch:
    "The planner changed the intended task. Your turn was not committed.",
  invalid_plan:
    "The assistant returned an invalid plan. Your turn was not committed.",
  planner_unavailable:
    "The assistant planner is unavailable. Check your local Ollama configuration.",
  query_unavailable:
    "The query service could not complete this request safely.",
  service_unavailable:
    "The service is unavailable. Verify the local containers are running.",
  gateway_timeout:
    "The request timed out. Check the conversation before resubmitting.",
  network_error:
    "Unable to reach LifeOS. Check that the local services are running.",
  version_conflict:
    "Another turn was committed. History was refreshed; review it before sending again.",
  turn_already_committed:
    "This turn was already committed. History was refreshed.",
  no_pending_clarification:
    "There is no pending clarification. History was refreshed.",
  conflict:
    "Conversation state changed. Refresh and review before sending again.",
};
export function messageFor(code: string, status: number) {
  return messages[code] || "Request failed (" + status + "). Please try again.";
}
export function errorMessage(e: unknown) {
  return e instanceof ApiError ? e.message : "Unable to complete the request.";
}
export function isAbort(e: unknown) {
  return e instanceof Error && e.name === "AbortError";
}

export class Api {
  constructor(
    private token?: string,
    private unauthorized: () => void = () => {},
  ) {}
  private async request<T>(
    service: "identity" | "query",
    path: string,
    method: "GET" | "POST" = "GET",
    body?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (this.token) headers.Authorization = "Bearer " + this.token;
    if (body !== undefined) headers["Content-Type"] = "application/json";
    let response: Response;
    try {
      response = await fetch("/api/" + service + "/v1" + path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
        signal,
        referrerPolicy: "no-referrer",
      });
    } catch (e) {
      if (isAbort(e)) throw e;
      throw new ApiError(0, "network_error");
    }
    if (response.status === 204) return undefined as T;
    let payload;
    try {
      payload = await response.json();
    } catch {
      throw new ApiError(response.status, "service_unavailable");
    }
    if (!response.ok) {
      if (response.status === 401 && this.token) this.unauthorized();
      throw new ApiError(
        response.status,
        typeof payload?.detail?.code === "string"
          ? payload.detail.code
          : "request_failed",
      );
    }
    return payload as T;
  }
  register(email: string, password: string, signal?: AbortSignal) {
    return this.request(
      "identity",
      "/auth/register",
      "POST",
      { email, password },
      signal,
    );
  }
  login(email: string, password: string, signal?: AbortSignal) {
    return this.request<Session>(
      "identity",
      "/auth/login",
      "POST",
      { email, password },
      signal,
    );
  }
  logout(signal?: AbortSignal) {
    return this.request<void>(
      "identity",
      "/auth/logout",
      "POST",
      undefined,
      signal,
    );
  }
  me(signal?: AbortSignal) {
    return this.request<User>("identity", "/me", "GET", undefined, signal);
  }
  workspaces(signal?: AbortSignal) {
    return this.request<Workspace[]>(
      "identity",
      "/workspaces",
      "GET",
      undefined,
      signal,
    );
  }
  accounts(ws: string, offset = 0, signal?: AbortSignal) {
    return this.request<Account[]>(
      "identity",
      this.ws(ws) + "/accounts?limit=100&offset=" + offset,
      "GET",
      undefined,
      signal,
    );
  }
  documents(ws: string, offset = 0, signal?: AbortSignal) {
    return this.request<DocumentRecord[]>(
      "identity",
      this.ws(ws) + "/documents?limit=100&offset=" + offset,
      "GET",
      undefined,
      signal,
    );
  }
  cashflow(ws: string, account: string, month: string, signal?: AbortSignal) {
    return this.analytics<Cashflow>(
      ws,
      "cashflow",
      account,
      month,
      undefined,
      signal,
    );
  }
  spending(ws: string, account: string, month: string, signal?: AbortSignal) {
    return this.analytics<Spending>(
      ws,
      "spending",
      account,
      month,
      undefined,
      signal,
    );
  }
  compare(
    ws: string,
    account: string,
    month: string,
    previous: string,
    signal?: AbortSignal,
  ) {
    return this.analytics<Compare>(
      ws,
      "compare",
      account,
      month,
      previous,
      signal,
    );
  }
  private analytics<T>(
    ws: string,
    name: string,
    account: string,
    month: string,
    previous?: string,
    signal?: AbortSignal,
  ) {
    const search = new URLSearchParams({ account_id: account, month });
    if (previous) search.set("previous_month", previous);
    return this.request<T>(
      "query",
      this.ws(ws) + "/analytics/" + name + "?" + search,
      "GET",
      undefined,
      signal,
    );
  }
  conversations(ws: string, before?: string | null, signal?: AbortSignal) {
    return this.request<ConversationPage>(
      "query",
      this.conv(ws) +
        "?limit=50" +
        (before ? "&before=" + encodeURIComponent(before) : ""),
      "GET",
      undefined,
      signal,
    );
  }
  createConversation(ws: string, signal?: AbortSignal) {
    return this.request<Conversation>(
      "query",
      this.conv(ws),
      "POST",
      undefined,
      signal,
    );
  }
  conversation(ws: string, id: string, signal?: AbortSignal) {
    return this.request<Conversation>(
      "query",
      this.conv(ws, id),
      "GET",
      undefined,
      signal,
    );
  }
  history(ws: string, id: string, after = 0, signal?: AbortSignal) {
    return this.request<HistoryPage>(
      "query",
      this.conv(ws, id) + "/turns?limit=50&after=" + after,
      "GET",
      undefined,
      signal,
    );
  }
  turn(ws: string, id: string, body: TurnInput, signal?: AbortSignal) {
    return this.request<TurnResult>(
      "query",
      this.conv(ws, id) + "/turns",
      "POST",
      body,
      signal,
    );
  }
  private ws(id: string) {
    return "/workspaces/" + encodeURIComponent(id);
  }
  private conv(ws: string, id?: string) {
    return (
      this.ws(ws) + "/conversations" + (id ? "/" + encodeURIComponent(id) : "")
    );
  }
}
