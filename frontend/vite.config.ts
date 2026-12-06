import { tmpdir } from "node:os";
import { join } from "node:path";

import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const apiProxyTarget = env.VANTAGE_API_PROXY_TARGET || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    cacheDir: env.VANTAGE_VITE_CACHE_DIR || join(tmpdir(), "vantage-vite-cache"),
    server: {
      proxy: {
        "/api": apiProxyTarget,
      },
    },
    test: {
      environment: "jsdom",
      globals: true,
      exclude: [...configDefaults.exclude, "e2e/**"],
    },
  };
});
