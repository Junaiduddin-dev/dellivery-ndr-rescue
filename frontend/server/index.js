import { fileURLToPath } from "node:url";
import { createApp } from "./app.js";

const required = ["BACKEND_URL", "APP_API_KEY", "DASHBOARD_PASSWORD", "SESSION_SECRET"];
const missing = required.filter((name) => !process.env[name]);

if (missing.length) {
  console.error(`Missing environment variables: ${missing.join(", ")}`);
  process.exit(1);
}

const port = Number(process.env.PORT || 3000);

createApp({
  backendUrl: process.env.BACKEND_URL.replace(/\/+$/, ""),
  apiKey: process.env.APP_API_KEY,
  password: process.env.DASHBOARD_PASSWORD,
  sessionSecret: process.env.SESSION_SECRET,
  distDir: fileURLToPath(new URL("../dist", import.meta.url)),
}).listen(port, "0.0.0.0", () => console.log(`Dashboard listening on ${port}`));
