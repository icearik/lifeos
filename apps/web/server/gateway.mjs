// Same-origin, allowlisted HTTP gateway. No database or planner credentials.
const UUID =
  "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
const WS = "/v1/workspaces/" + UUID;
const CONV = WS + "/conversations";
const exact = (path) => new RegExp("^" + path + "$");
const routes = [
  ["identity", "POST", exact("/v1/auth/(?:register|login)"), false],
  ["identity", "POST", exact("/v1/auth/logout"), true],
  ["identity", "GET", exact("/v1/(?:me|workspaces)"), true],
  ["identity", "GET", exact(WS + "/(?:accounts|documents)"), true],
  [
    "query",
    "GET",
    exact(WS + "/analytics/(?:cashflow|spending|compare)"),
    true,
  ],
  ["query", "GET", exact(CONV + "(?:/" + UUID + "(?:/turns)?)?"), true],
  ["query", "POST", exact(CONV + "(?:/" + UUID + "/turns)?"), true],
];
const MAX_BODY = 16 * 1024;
const MAX_RESPONSE = 2 * 1024 * 1024;
const safeCodes = new Set([
  "turn_already_committed",
  "version_conflict",
  "conversation_full",
  "no_pending_clarification",
  "clarification_fields_required",
  "clarification_account_mismatch",
  "account_required",
  "invalid_plan",
  "planner_unavailable",
  "query_unavailable",
  "clarification_intent_mismatch",
]);

export function routeFor(method, target) {
  // Reject encoded/normalized path tricks, absolute URLs and backslashes.
  if (
    typeof target !== "string" ||
    target.length > 4096 ||
    !target.startsWith("/api/")
  )
    return null;
  const [rawPath] = target.split("?");
  if (
    !/^\/api\/(?:identity|query)\/v1\/[A-Za-z0-9/-]+$/.test(rawPath) ||
    rawPath.includes("//")
  )
    return null;
  const match = /^\/api\/(identity|query)(\/v1\/.*)$/.exec(rawPath);
  if (!match) return null;
  const [, service, path] = match;
  const rule = routes.find(
    ([s, m, re]) => s === service && m === method && re.test(path),
  );
  if (!rule) return null;
  const search = target.includes("?") ? target.slice(target.indexOf("?")) : "";
  return { service, path: path + search, requiresToken: rule[3] };
}

function json(res, status, value) {
  if (res.destroyed || res.headersSent) return;
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
  });
  res.end(value === undefined ? undefined : JSON.stringify(value));
}
function fail(status, code) {
  return Object.assign(new Error(code), { status, code });
}

export function validHost(req, port) {
  return (
    req.headers.host === "localhost:" + port ||
    req.headers.host === "127.0.0.1:" + port
  );
}

async function boundedBody(req) {
  const length = req.headers["content-length"];
  if (
    length !== undefined &&
    (!/^\d+$/.test(length) || Number(length) > MAX_BODY)
  ) {
    req.resume();
    throw fail(413, "request_too_large");
  }
  let size = 0;
  const chunks = [];
  // destroyOnReturn:false keeps the socket available for an explicit 413.
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    if (size > MAX_BODY) {
      req.resume();
      throw fail(413, "request_too_large");
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

async function boundedResponse(response) {
  if (!response.body) return null;
  const reader = response.body.getReader();
  let size = 0;
  const chunks = [];
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_RESPONSE) throw fail(502, "response_too_large");
      chunks.push(Buffer.from(value));
    }
  } catch (error) {
    await reader.cancel().catch(() => {});
    throw error;
  } finally {
    reader.releaseLock();
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw fail(502, "invalid_upstream_response");
  }
}

export function createGateway({
  identityOrigin,
  queryOrigin,
  port,
  timeoutMs = 120_000,
}) {
  const origins = {
    identity: new URL(identityOrigin),
    query: new URL(queryOrigin),
  };
  for (const url of Object.values(origins)) {
    if (
      url.protocol !== "http:" ||
      url.username ||
      url.password ||
      url.pathname !== "/" ||
      url.search ||
      url.hash
    ) {
      throw new Error("Expected a fixed internal HTTP origin");
    }
  }
  return async function gateway(req, res) {
    const route = routeFor(req.method, req.url);
    if (!validHost(req, port))
      return json(res, 403, { detail: { code: "host_denied" } });
    if (
      req.headers["sec-fetch-site"] === "cross-site" ||
      (req.headers.origin &&
        req.headers.origin !== "http://" + req.headers.host)
    ) {
      return json(res, 403, { detail: { code: "origin_denied" } });
    }
    if (!route) return json(res, 404, { detail: { code: "route_not_found" } });
    const auth = req.headers.authorization;
    if (
      route.requiresToken &&
      (typeof auth !== "string" || !/^Bearer [A-Za-z0-9_-]{1,128}$/.test(auth))
    ) {
      return json(res, 401, { detail: { code: "invalid_session" } });
    }
    const headers = { Accept: "application/json" };
    if (route.requiresToken) headers.Authorization = auth;
    const controller = new AbortController();
    const abort = () => controller.abort();
    const onClose = () => {
      if (!res.writableEnded) abort();
    };
    req.on("aborted", abort);
    res.on("close", onClose);
    const timeout = setTimeout(abort, timeoutMs);
    try {
      let body;
      if (req.method === "POST") {
        const raw = await boundedBody(req);
        if (raw.length) {
          if (
            !/^application\/json(?:\s*;|$)/i.test(
              req.headers["content-type"] || "",
            )
          )
            throw fail(415, "json_required");
          try {
            JSON.parse(raw.toString("utf8"));
          } catch {
            throw fail(400, "invalid_json");
          }
          body = raw;
          headers["Content-Type"] = "application/json";
        }
      } else if (
        Number(req.headers["content-length"] || 0) > 0 ||
        req.headers["transfer-encoding"]
      ) {
        throw fail(400, "unexpected_body");
      }
      const upstream = await fetch(
        new URL(route.path, origins[route.service]),
        {
          method: req.method,
          headers,
          body,
          redirect: "manual",
          signal: controller.signal,
        },
      );
      if (upstream.status >= 300 && upstream.status < 400) {
        await upstream.body?.cancel();
        throw fail(502, "upstream_redirect");
      }
      if (upstream.status === 204) return json(res, 204);
      // Never send raw validation inputs, stack traces, password text, headers,
      // or arbitrary upstream error strings back to browser clients.
      if (!upstream.ok) {
        let code = "request_failed";
        if (upstream.status === 401)
          code = route.requiresToken
            ? "invalid_session"
            : "invalid_credentials";
        else if (upstream.status === 404) code = "not_found";
        else if (upstream.status === 409)
          code = route.requiresToken ? "conflict" : "registration_unavailable";
        else if (upstream.status === 422) code = "invalid_input";
        else if (upstream.status >= 500) code = "service_unavailable";
        try {
          const payload = await boundedResponse(upstream);
          if (route.requiresToken && safeCodes.has(payload?.detail?.code))
            code = payload.detail.code;
        } catch {
          /* do not emit upstream details */
        }
        return json(res, upstream.status, { detail: { code } });
      }
      if (
        !/^application\/json(?:\s*;|$)/i.test(
          upstream.headers.get("content-type") || "",
        )
      ) {
        await upstream.body?.cancel();
        throw fail(502, "invalid_upstream_response");
      }
      return json(res, upstream.status, await boundedResponse(upstream));
    } catch (error) {
      return json(
        res,
        error.status || (controller.signal.aborted ? 504 : 502),
        {
          detail: {
            code:
              error.code ||
              (controller.signal.aborted
                ? "gateway_timeout"
                : "service_unavailable"),
          },
        },
      );
    } finally {
      clearTimeout(timeout);
      req.off("aborted", abort);
      res.off("close", onClose);
    }
  };
}
