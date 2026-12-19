/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// O FastAPI (127.0.0.1:8780) serve o build. No desenvolvimento, o Vite
// repassa /api para ele; changeOrigin faz o Host chegar como 127.0.0.1:8780,
// o único (com localhost:8780) que o back-end aceita.
// No desenvolvimento, o back-end precisa de PAINEL_DEV=1 para aceitar o Vite.
// `cors: false` impede que outro site leia respostas do Vite.
// Nunca use `allowedHosts: true` nem `host: "0.0.0.0"`: o proxy com
// changeOrigin faria o pedido passar pela proteção de Host do back-end.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    cors: false,
    proxy: { "/api": { target: "http://127.0.0.1:8780", changeOrigin: true } },
  },
  build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  test: { environment: "jsdom" },
});
