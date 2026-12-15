import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const frontendDir = fileURLToPath(new URL(".", import.meta.url));
const apiProxy = (target) => ({
  "/api": { target, changeOrigin: true },
  "/health": { target, changeOrigin: true },
});

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, frontendDir, "");
  const apiTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    server: {
      host: "0.0.0.0",
      port: 5173,
      allowedHosts: true,
      proxy: apiProxy(apiTarget),
    },
    preview: {
      host: "0.0.0.0",
      port: 4173,
      allowedHosts: true,
      proxy: apiProxy(apiTarget),
    },
  };
});
