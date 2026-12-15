import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const frontendDir = fileURLToPath(new URL(".", import.meta.url));
const laptopPreviewHtml = fileURLToPath(new URL("./public/laptop-preview.html", import.meta.url));
const apiProxy = (target) => ({ "/api": { target, changeOrigin: true }, "/health": { target, changeOrigin: true } });

function laptopPreviewEntry() {
  return {
    name: "paysplit-laptop-preview-entry",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const requestUrl = new URL(req.url || "/", "http://preview.local");
        if (requestUrl.pathname === "/" && requestUrl.searchParams.get("app-frame") !== "1") {
          res.statusCode = 200;
          res.setHeader("Content-Type", "text/html; charset=utf-8");
          res.setHeader("Cache-Control", "no-store");
          res.end(readFileSync(laptopPreviewHtml));
          return;
        }
        next();
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, frontendDir, "");
  const apiTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react(), laptopPreviewEntry()],
    server: {
      host: "0.0.0.0",
      port: 5174,
      strictPort: true,
      allowedHosts: true,
      proxy: apiProxy(apiTarget),
    },
  };
});
