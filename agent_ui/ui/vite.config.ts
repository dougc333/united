import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// For work on the page itself: start the server with PORT=8541, then `npm run dev`.
export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: 8542, proxy: { "/api": { target: "http://127.0.0.1:8541", changeOrigin: true, headers: { origin: "http://127.0.0.1:8541" } } } },
});
