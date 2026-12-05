import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const TABLE_API = process.env.VITE_TABLE_API ?? "http://localhost:8790";
const TEMPORAL_API = process.env.VITE_TEMPORAL_API ?? "http://localhost:8780";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5190,
    proxy: {
      "/api": TABLE_API,
      "/g": TABLE_API,
      "/temporal-api": {
        target: TEMPORAL_API,
        rewrite: (path) => path.replace(/^\/temporal-api/, "/api"),
      },
    },
  },
});
