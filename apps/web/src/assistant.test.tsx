import { afterEach, expect, it, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { Assistant } from "./Assistant";
import { Api } from "./api";
import type { Account, Conversation, Turn, TurnInput, TurnResult } from "./api";
afterEach(cleanup);
const account: Account = {
  account_id: "a",
  account_name: "Synthetic checking",
  account_type: "checking",
  currency: "USD",
  created_at: "2026-01-01T12:00:00Z",
};
const initial: Conversation = {
  conversation_id: "c",
  version: 0,
  created_at: "2026-01-01T12:00:00Z",
  updated_at: "2026-01-01T12:00:00Z",
  pending: null,
};

it("continues validated clarification and clears live evidence when another conversation is opened", async () => {
  const api = new Api("synthetic");
  const c = { ...initial };
  const other = {
    ...initial,
    conversation_id: "d",
    created_at: "2026-02-01T12:00:00Z",
  };
  const turns: Turn[] = [];
  vi.spyOn(api, "conversations").mockResolvedValue({
    items: [c, other],
    next_before: null,
  });
  vi.spyOn(api, "conversation").mockImplementation(async (_ws, id) =>
    id === "c" ? { ...c } : other,
  );
  vi.spyOn(api, "history").mockImplementation(async (_ws, id) => ({
    items: id === "c" ? [...turns] : [],
    next_after: null,
  }));
  const turn = vi
    .spyOn(api, "turn")
    .mockImplementation(async (_ws, id, input: TurnInput) => {
      c.version++;
      c.pending = input.question
        ? { intent: "cashflow", fields: ["month"] }
        : null;
      const response: TurnResult = {
        conversation_id: id,
        version: c.version,
        client_turn_id: input.client_turn_id,
        pending: c.pending,
        response: {
          request_id: "request",
          status: input.question
            ? "clarification_required"
            : "evidence_rendered",
          answer: input.question ? "Which month?" : "Retrieved value",
          citations: input.question ? [] : [1],
          evidence: input.question
            ? []
            : [
                {
                  id: 1,
                  tool: "cashflow",
                  result: {
                    source: "analytics.mart_monthly_cashflow",
                    rows: [{ income: "900.00" }],
                  },
                },
              ],
        },
      };
      turns.push({
        turn_index: c.version,
        client_turn_id: input.client_turn_id,
        request_id: "request",
        original_question: input.question ?? turns[0].original_question,
        account_id: account.account_id,
        clarification: input.clarification ?? null,
        status: response.response.status,
        pending: c.pending,
        created_at: c.created_at,
      });
      return response;
    });
  render(
    <Assistant
      api={api}
      workspace="ws"
      accounts={[account]}
      selectedAccount="a"
      month="2026-01"
    />,
  );
  const question = await screen.findByLabelText("Question");
  fireEvent.change(question, { target: { value: "How much did I spend?" } });
  fireEvent.click(screen.getByRole("button", { name: "Send question" }));
  await screen.findByText("Which month?");
  fireEvent.change(screen.getByLabelText("Clarification month"), {
    target: { value: "2026-02" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Submit dates" }));
  await screen.findByText("$900.00");
  expect(turn.mock.calls[1][2]).toMatchObject({
    expected_version: 1,
    clarification: { month: "2026-02" },
  });
  expect(turn.mock.calls[1][2]).not.toHaveProperty("account_id");
  fireEvent.click(screen.getByRole("button", { name: /Feb 1, 2026/ }));
  await waitFor(() => expect(screen.queryByText("$900.00")).toBeNull());
  fireEvent.click(screen.getByRole("button", { name: /Jan 1, 2026/ }));
  await screen.findByText(/Evidence was returned for this turn/);
  expect(screen.queryByText("$900.00")).toBeNull();
});
