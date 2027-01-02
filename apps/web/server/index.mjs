import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { createGateway, validHost } from "./gateway.mjs";

const port = Number(process.env.PORT || "8080");
const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const gateway = createGateway({
  port,
  identityOrigin: process.env.IDENTITY_ORIGIN || "http://127.0.0.1:8000",
  queryOrigin: process.env.QUERY_ORIGIN || "http://127.0.0.1:8001",
});
const types = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".png": "image/png",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};
const server = createServer(async (req, res) => {
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
  res.setHeader("X-Frame-Options", "DENY");
  res.setHeader(
    "Permissions-Policy",
    "camera=(), microphone=(), geolocation=()",
  );
  res.setHeader(
    "Content-Security-Policy",
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
  );
  res.setHeader("Cache-Control", "no-store");
  if (!validHost(req, port)) {
    res.writeHead(403);
    return res.end();
  }
  if (req.url?.startsWith("/api/")) return gateway(req, res);
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.writeHead(405);
    return res.end();
  }
  const path =
    req.url === "/"
      ? "index.html"
      : /^\/assets\/[A-Za-z0-9_.-]+\.(js|css|png|ico|woff2)$/.test(
            req.url || "",
          )
        ? req.url.slice(1)
        : null;
  if (!path) {
    res.writeHead(404);
    return res.end();
  }
  try {
    const bytes = await readFile(join(dist, path));
    res.setHeader(
      "Content-Type",
      types[path.slice(path.lastIndexOf("."))] || "application/octet-stream",
    );
    res.writeHead(200);
    res.end(req.method === "HEAD" ? undefined : bytes);
  } catch {
    res.writeHead(404);
    res.end();
  }
});
server.requestTimeout = 135_000;
server.headersTimeout = 15_000;
server.listen(port, process.env.BIND_HOST || "127.0.0.1", () =>
  console.log("LifeOS web listening on port " + port),
);
