import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
// @ts-expect-error shared runtime module is native JavaScript
import { createGateway } from "./server/gateway.mjs";

export default defineConfig({
  plugins: [
    react(),
    {
      name: "lifeos-local-gateway",
      configureServer(server) {
        const gateway = createGateway({
          port: 5173,
          identityOrigin: "http://127.0.0.1:8000",
          queryOrigin: "http://127.0.0.1:8001",
        });
        server.middlewares.use((req, res, next) =>
          req.url?.startsWith("/api/") ? gateway(req, res) : next(),
        );
      },
    },
  ],
  server: { port: 5173, strictPort: true },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"],
  },
});
