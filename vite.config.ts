// --- Vite configuration -----------------------------------------------------
//
// Configures the bundler, dev server and preview server for the web client.
// package.json exposes the Vite commands that load this file.
//
// Related files
//   - tsconfig.json defines the same @/ alias for the type checker.
//   - .env.example shows the server-side API target for development and preview.
//   - docker/default.conf serves the production bundle.
//
// Recipes
//   `just run`, `just build`, `just preview`, `just check`.

import { fileURLToPath, URL } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
    // --- Optional local API proxy -------------------------------------------
    // .env.example documents the optional server-side address for development.
    const target = loadEnv(mode, process.cwd(), "KOP_").KOP_API_TARGET;
    const proxy = target
        ? {
              "/api/": {
                  target,
                  // Preserve the browser host for the backend Origin check.
                  changeOrigin: false,
                  // Browser paths use /api/. The inherited API routes start at /.
                  rewrite: (path: string) => path.slice("/api".length),
              },
          }
        : {};

    // --- Build and server settings ------------------------------------------

    return {
        plugins: [react()],
        // Keep TypeScript and Vite module resolution in sync.
        resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
        server: { host: "127.0.0.1", port: 5173, proxy },
        // Preview inherits the host and proxy from the dev server settings.
        preview: { port: 4173 },
    };
});
