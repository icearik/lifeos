import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer, get } from "node:http";
import { createGateway, routeFor } from "./gateway.mjs";
const ws = "b2e4f454-42f6-4fb6-9793-b960acac4781";
const conv = "c2e4f454-42f6-4fb6-9793-b960acac4781";

test("only explicit user-facing method/path combinations are routed", () => {
  assert.equal(
    routeFor("GET", "/api/identity/v1/workspaces/" + ws + "/accounts").service,
    "identity",
  );
  assert.equal(
    routeFor(
      "POST",
      "/api/query/v1/workspaces/" + ws + "/conversations/" + conv + "/turns",
    ).requiresToken,
    true,
  );
  assert.equal(
    routeFor("POST", "/api/identity/v1/auth/login").requiresToken,
    false,
  );
  for (const [method, path] of [
    ["GET", "/api/identity/docs"],
    ["GET", "/api/identity/v1/openapi.json"],
    ["POST", "/api/identity/v1/ingestion"],
    ["POST", "/api/query/v1/workspaces/" + ws + "/analytics/cashflow"],
    ["DELETE", "/api/query/v1/workspaces/" + ws + "/conversations/" + conv],
    ["GET", "/api/identity/v1/workspaces/" + ws + "/%2e%2e/accounts"],
    ["GET", "/api/identity/v1//me"],
    ["GET", "/api/identity/v1/me/"],
    ["GET", "/api/query/v1/workspaces/not-a-uuid/conversations"],
    ["GET", "http://evil.test/api/identity/v1/me"],
    ["GET", "/api/identity/v1/me\\x"],
  ])
    assert.equal(routeFor(method, path), null, method + " " + path);
});

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return server.address().port;
}
test("real gateway isolates upstreams, rejects cross-origin requests and sanitizes failures", async (t) => {
  const requests = [];
  const identity = createServer((req, res) => {
    requests.push({ url: req.url, headers: req.headers });
    res.setHeader("Content-Type", "application/json");
    if (req.url.includes("/auth/login")) {
      res.writeHead(422);
      return res.end(
        JSON.stringify({ detail: [{ input: "private-password" }] }),
      );
    }
    if (req.url.includes("/auth/logout")) {
      res.writeHead(204);
      return res.end();
    }
    res.setHeader("Set-Cookie", "secret=not-forwarded");
    res.end(JSON.stringify({ email: "synthetic@example.com" }));
  });
  const query = createServer((req, res) => {
    requests.push({ url: req.url, headers: req.headers });
    res.setHeader("Content-Type", "application/json");
    if (req.url.includes("/turns")) {
      res.writeHead(409);
      return res.end(
        JSON.stringify({
          detail: { code: "version_conflict", internal: "secret" },
        }),
      );
    }
    res.writeHead(302, { Location: "http://untrusted.invalid/" });
    res.end();
  });
  const i = await listen(identity),
    q = await listen(query);
  let handler;
  const server = createServer((req, res) => handler(req, res));
  const port = await listen(server);
  t.after(() => {
    for (const s of [server, identity, query]) {
      s.closeAllConnections();
      s.close();
    }
  });
  handler = createGateway({
    identityOrigin: "http://127.0.0.1:" + i,
    queryOrigin: "http://127.0.0.1:" + q,
    port,
    timeoutMs: 2000,
  });
  const base = "http://127.0.0.1:" + port;
  const auth = { Authorization: "Bearer synthetic_token" };
  const me = "/api/identity/v1/me";
  assert.equal((await fetch(base + me)).status, 401);
  assert.equal(
    (
      await fetch(base + me, {
        headers: { ...auth, Origin: "https://untrusted.invalid" },
      })
    ).status,
    403,
  );
  assert.equal(
    (
      await fetch(base + me, {
        headers: { ...auth, "sec-fetch-site": "cross-site" },
      })
    ).status,
    403,
  );
  assert.equal(
    (
      await fetch(base + "/api/identity/v1/ingestion", {
        method: "POST",
        headers: auth,
      })
    ).status,
    404,
  );
  const wrongHost = await new Promise((resolve, reject) =>
    get(base + me, { headers: { ...auth, Host: "untrusted.invalid" } }, (response) => {
      response.resume();
      resolve(response.statusCode);
    }).on("error", reject),
  );
  assert.equal(wrongHost, 403);
  assert.equal(requests.length, 0);
  let r = await fetch(base + me, {
    headers: { ...auth, Cookie: "secret=abc", "X-Forwarded-For": "1.2.3.4" },
  });
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("cache-control"), "no-store");
  assert.equal(r.headers.get("set-cookie"), null);
  assert.equal(requests[0].headers.authorization, auth.Authorization);
  assert.equal(requests[0].headers.cookie, undefined);
  assert.equal(requests[0].headers["x-forwarded-for"], undefined);
  r = await fetch(base + "/api/identity/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: "a@b.c", password: "private-password" }),
  });
  assert.equal(r.status, 422);
  assert.equal(
    JSON.stringify(await r.json()).includes("private-password"),
    false,
  );
  r = await fetch(base + "/api/identity/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password: "x".repeat(17000) }),
  });
  assert.equal(r.status, 413);
  assert.equal(requests.length, 2);
  r = await fetch(
    base +
      "/api/query/v1/workspaces/" +
      ws +
      "/conversations/" +
      conv +
      "/turns",
    {
      method: "POST",
      headers: { ...auth, "Content-Type": "application/json" },
      body: "{}",
    },
  );
  assert.equal(r.status, 409);
  assert.deepEqual(await r.json(), { detail: { code: "version_conflict" } });
  r = await fetch(
    base +
      "/api/query/v1/workspaces/" +
      ws +
      "/analytics/cashflow?month=2026-01",
    { headers: auth },
  );
  assert.equal(r.status, 502);
  assert.equal((await r.json()).detail.code, "upstream_redirect");
  r = await fetch(base + "/api/identity/v1/auth/logout", {
    method: "POST",
    headers: auth,
  });
  assert.equal(r.status, 204);
});
