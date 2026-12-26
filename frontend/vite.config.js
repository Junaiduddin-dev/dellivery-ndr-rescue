import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";
import { fileURLToPath } from "node:url";

const projectRoot = fileURLToPath(new URL("..", import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, projectRoot, "");
  const appApiKey = env.APP_API_KEY;

  if (!appApiKey) {
    console.warn(
      "APP_API_KEY is missing from the project-root .env file."
    );
  }

  return {
    plugins: [react()],

    server: {
      proxy: {
        "/api": {
          target: "http://127.0.0.1:8000",
          changeOrigin: true,

          configure(proxy) {
            proxy.on("proxyReq", (proxyReq) => {
              if (appApiKey) {
                proxyReq.setHeader("X-API-Key", appApiKey);
              }
            });
          },
        },
      },
    },
  };
});