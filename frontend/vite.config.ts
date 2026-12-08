/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  // .env.local is not in process.env unless we load it — proxy must match run_backend -Port.
  const env = loadEnv(mode, __dirname, "");
  const devApiPort = env.VITE_DEV_API_PORT || "8000";
  const devApiTarget = `http://127.0.0.1:${devApiPort}`;

  return {
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: devApiTarget, changeOrigin: true },
      "/ready": { target: devApiTarget, changeOrigin: true },
      "/health": { target: devApiTarget, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
  };
});
