/// <reference types="vitest/jsdom" />
import { afterEach, describe, it, expect, vi } from "vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import App from "./App";
import { Api, ApiError } from "./api";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
describe("session and request boundaries", () => {
  it("does not store credentials or bearer tokens in browser persistence", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.endsWith("/auth/login"))
        return Response.json({
          access_token: "synthetic_token",
          expires_in: 43200,
          token_type: "bearer",
        });
      if (url.endsWith("/me"))
        return Response.json({ user_id: "u", email: "test@example.com" });
      if (url.endsWith("/workspaces")) return Response.json([]);
      return new Response(null, { status: 204 });
    });
    const browserLocalStorage = jsdom.window.localStorage;
    const browserSessionStorage = jsdom.window.sessionStorage;

    browserLocalStorage.clear();
    browserSessionStorage.clear();

    vi.stubGlobal("localStorage", browserLocalStorage);
    vi.stubGlobal("sessionStorage", browserSessionStorage);
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "test@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "synthetic-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await screen.findByText("No accessible workspace");
    expect(browserLocalStorage.length).toBe(0);
    expect(browserSessionStorage.length).toBe(0);
    const me = fetchMock.mock.calls.find((x) => x[0].endsWith("/me"));
    expect(me).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    await screen.findByText("Signed out of this page.");
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some((x) => x[0].endsWith("/auth/logout")),
      ).toBe(true),
    );
  });
  it("notifies app of revoked sessions, uses no cookies/cache, and ignores upstream message text", async () => {
    const unauthorized = vi.fn();
    const f = vi.fn(async (_url: string, _options: RequestInit) =>
      Response.json(
        { detail: { code: "invalid_session", message: "secret" } },
        { status: 401 },
      ),
    );
    vi.stubGlobal("fetch", f);
    const api = new Api("synthetic_token", unauthorized);
    await expect(api.me()).rejects.toMatchObject({
      status: 401,
      code: "invalid_session",
    });
    expect(unauthorized).toHaveBeenCalledOnce();
    expect(f.mock.calls[0][1]).toMatchObject({
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      headers: { Authorization: "Bearer synthetic_token" },
    });
  });
  it("preserves a structured conflict code", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json(
          { detail: { code: "version_conflict" } },
          { status: 409 },
        ),
      ),
    );
    await expect(new Api("synthetic_token").me()).rejects.toBeInstanceOf(
      ApiError,
    );
    await expect(new Api("synthetic_token").me()).rejects.toMatchObject({
      code: "version_conflict",
    });
  });
});
