import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development, run the dashboard server (npm start) on :3000 for sign-in
// and API forwarding. Vite itself never reads APP_API_KEY.
const dashboard = "http://127.0.0.1:3000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(
      ["/api", "/auth", "/login", "/health"].map((path) => [path, { target: dashboard, changeOrigin: false }])
    ),
  },
});
