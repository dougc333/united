import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const TEMPORAL_API = process.env.VITE_TEMPORAL_API ?? "http://localhost:8780";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5190,
    proxy: {
      "/api": {
        target: TEMPORAL_API,
      },
    },
  },
});
