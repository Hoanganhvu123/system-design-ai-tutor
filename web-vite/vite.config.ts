import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function readJsonFile(filePath: string): Record<string, unknown> {
  try {
    return JSON.parse(fs.readFileSync(filePath, "utf8")) as Record<string, unknown>;
  } catch {
    return {};
  }
}

function firstNonEmpty(...values: unknown[]): string {
  for (const value of values) {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      return String(value).trim();
    }
  }
  return "";
}

function normalizeBoolean(value: string): string {
  if (value === "__NEXT_PUBLIC_AUTH_ENABLED_PLACEHOLDER__") {
    return value;
  }
  return ["1", "true", "yes", "on"].includes(String(value).trim().toLowerCase())
    ? "true"
    : "false";
}

const SETTINGS_DIR = path.resolve(__dirname, "..", "data", "user", "settings");
const SYSTEM_SETTINGS = readJsonFile(path.join(SETTINGS_DIR, "system.json"));
const AUTH_SETTINGS = readJsonFile(path.join(SETTINGS_DIR, "auth.json"));
const BACKEND_PORT = firstNonEmpty(
  process.env.BACKEND_PORT,
  SYSTEM_SETTINGS.backend_port,
  "8001",
);

const NEXT_PUBLIC_API_BASE = firstNonEmpty(
  process.env.NEXT_PUBLIC_API_BASE_EXTERNAL,
  SYSTEM_SETTINGS.next_public_api_base_external,
  process.env.NEXT_PUBLIC_API_BASE,
  SYSTEM_SETTINGS.next_public_api_base,
  `http://localhost:${BACKEND_PORT}`,
);

const NEXT_PUBLIC_AUTH_ENABLED = normalizeBoolean(
  firstNonEmpty(
    process.env.NEXT_PUBLIC_AUTH_ENABLED,
    process.env.AUTH_ENABLED,
    AUTH_SETTINGS.enabled,
    "false",
  ),
);

const APP_VERSION = (() => {
  try {
    const text = fs.readFileSync(
      path.resolve(__dirname, "..", "deeptutor", "__version__.py"),
      "utf8",
    );
    const match = text.match(/__version__\s*=\s*["']([^"']+)["']/);
    if (match) return match[1];
  } catch {
    // ignore missing version file
  }
  return "";
})();

const backendOrigin = `http://127.0.0.1:${BACKEND_PORT}`;

const sharedProxy = {
  "/api": {
    target: backendOrigin,
    changeOrigin: true,
    ws: true,
    timeout: 0,
    proxyTimeout: 0,
  },
  "/ws": {
    target: backendOrigin,
    changeOrigin: true,
    ws: true,
    timeout: 0,
    proxyTimeout: 0,
  },
  "/files": {
    target: backendOrigin,
    changeOrigin: true,
  },
  "/auth/callback": {
    target: backendOrigin,
    changeOrigin: true,
    rewrite: (p: string) =>
      p.replace(/^\/auth\/callback/, "/api/auth/openai-codex/callback"),
  },
};

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
      "next/link": path.resolve(__dirname, "src/compat/next-link.tsx"),
      "next/navigation": path.resolve(__dirname, "src/compat/next-navigation.tsx"),
      "next/dynamic": path.resolve(__dirname, "src/compat/next-dynamic.tsx"),
      "next/image": path.resolve(__dirname, "src/compat/next-image.tsx"),
      cytoscape: path.resolve(
        __dirname,
        "node_modules/cytoscape/dist/cytoscape.cjs.js",
      ),
    },
  },
  define: {
    "process.env.NEXT_PUBLIC_API_BASE": JSON.stringify(NEXT_PUBLIC_API_BASE),
    "process.env.NEXT_PUBLIC_AUTH_ENABLED": JSON.stringify(
      NEXT_PUBLIC_AUTH_ENABLED,
    ),
    "process.env.NEXT_PUBLIC_APP_VERSION": JSON.stringify(APP_VERSION),
    "process.env.DEEPTUTOR_AUTH_ENABLED": JSON.stringify(
      NEXT_PUBLIC_AUTH_ENABLED,
    ),
    "process.env.NODE_ENV": JSON.stringify(
      mode === "production" ? "production" : "development",
    ),
  },
  server: {
    port: 5173,
    host: true,
    proxy: sharedProxy,
  },
  preview: {
    port: 5173,
    host: true,
    proxy: sharedProxy,
  },
}));
