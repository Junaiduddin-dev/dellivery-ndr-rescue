// Production server for the dashboard: signs users in, serves the built app and
// forwards an allowlist of API calls to the backend. APP_API_KEY stays here.
import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { readFile } from "node:fs/promises";
import { createServer } from "node:http";
import { extname, join, normalize, sep } from "node:path";

const SESSION_SECONDS = 8 * 60 * 60;
const COOKIE = "__Host-session";
const MAX_BODY_BYTES = 16 * 1024;
const MAX_FAILURES = 5;
const LOCKOUT_MS = 15 * 60 * 1000;

const AWB = "[A-Za-z0-9_-]+";
const ROUTES = [
  { method: "GET", path: /^\/health$/ },
  { method: "GET", path: /^\/api\/metrics$/ },
  { method: "GET", path: /^\/api\/ndr$/ },
  { method: "GET", path: new RegExp(`^/api/shipments/${AWB}(/timeline)?$`) },
  { method: "GET", path: new RegExp(`^/api/conversations/${AWB}/history$`) },
  { method: "POST", path: new RegExp(`^/api/conversations/${AWB}/messages$`), needsKey: true },
];

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".webp": "image/webp",
};

const sha256 = (value) => createHash("sha256").update(value).digest();

const loginPage = (error = "") => `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · Dellivery NDR Rescue</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f7fb;color:#1c2033;font:15px system-ui,sans-serif}
form{background:#fff;border:1px solid #e8ebf1;border-radius:14px;padding:32px;width:min(320px,80vw);display:grid;gap:12px}
h1{font-size:20px;margin:0}input,button{font:inherit;padding:11px 12px;border-radius:8px;border:1px solid #d5d9e4}
button{background:#6253e8;border-color:#6253e8;color:#fff;cursor:pointer}p{margin:0;color:#c0392b}
</style></head><body>
<form method="post" action="/auth/login">
<h1>Dellivery NDR Rescue</h1>
<label for="password">Dashboard password</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
${error ? `<p role="alert">${error}</p>` : ""}
<button type="submit">Sign in</button>
</form></body></html>`;

export function createApp({ backendUrl, apiKey, password, sessionSecret, distDir }) {
  const failures = new Map();
  // Changing the password or the secret signs everyone out.
  const sign = (expires) =>
    createHmac("sha256", sessionSecret)
      .update(`${expires}.${sha256(password).toString("hex")}`)
      .digest("base64url");

  function isSignedIn(req) {
    const match = (req.headers.cookie ?? "").match(
      new RegExp(`(?:^|;\\s*)${COOKIE}=(\\d+)\\.([\\w-]+)`)
    );
    if (!match || Number(match[1]) < Date.now() / 1000) return false;
    return timingSafeEqual(sha256(match[2]), sha256(sign(match[1])));
  }

  const cookie = (value, maxAge) =>
    `${COOKIE}=${value}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=${maxAge}`;

  function send(res, status, type, body, headers = {}) {
    res.writeHead(status, {
      "Content-Type": type,
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      "X-Frame-Options": "DENY",
      "Referrer-Policy": "same-origin",
      ...headers,
    });
    res.end(body);
  }
  const json = (res, status, detail) =>
    send(res, status, "application/json", JSON.stringify({ detail }));
  const html = (res, status, body, headers) => send(res, status, TYPES[".html"], body, headers);
  const redirect = (res, location, headers = {}) =>
    send(res, 303, "text/plain", "", { Location: location, ...headers });

  async function readBody(req) {
    const chunks = [];
    let size = 0;
    for await (const chunk of req) {
      size += chunk.length;
      if (size > MAX_BODY_BYTES) return null;
      chunks.push(chunk);
    }
    return Buffer.concat(chunks);
  }

  // Browsers send Origin on every POST; refuse other sites.
  function isCrossSite(req) {
    const { origin, host } = req.headers;
    if (!origin) return false;
    try {
      return new URL(origin).host !== host;
    } catch {
      return true;
    }
  }

  async function login(req, res) {
    // Railway's edge sets X-Real-IP to the caller's address.
    const ip = req.headers["x-real-ip"] ?? req.socket.remoteAddress;
    const now = Date.now();
    let record = failures.get(ip);
    if (record && record.until < now) record = undefined;
    if (record && record.count >= MAX_FAILURES) {
      return html(res, 429, loginPage("Too many attempts. Try again in 15 minutes."));
    }

    const body = await readBody(req);
    if (body === null) return json(res, 413, "Request is too large.");
    const given = new URLSearchParams(body.toString()).get("password") ?? "";

    if (!timingSafeEqual(sha256(given), sha256(password))) {
      failures.set(ip, { count: (record?.count ?? 0) + 1, until: now + LOCKOUT_MS });
      return html(res, 401, loginPage("Wrong password."));
    }

    failures.delete(ip);
    const expires = Math.floor(now / 1000) + SESSION_SECONDS;
    redirect(res, "/", { "Set-Cookie": cookie(`${expires}.${sign(expires)}`, SESSION_SECONDS) });
  }

  async function proxy(req, res, url, route) {
    const headers = {};
    let body;
    if (req.method === "POST") {
      if (!req.headers["content-type"]?.startsWith("application/json")) {
        return json(res, 415, "Send JSON.");
      }
      body = await readBody(req);
      if (body === null) return json(res, 413, "Request is too large.");
      headers["Content-Type"] = "application/json";
    }
    // Only these headers go upstream; the browser's are never copied.
    if (route.needsKey) headers["X-API-Key"] = apiKey;

    let upstream, payload;
    try {
      upstream = await fetch(`${backendUrl}${url.pathname}${url.search}`, {
        method: req.method,
        headers,
        body,
        redirect: "error",
        signal: AbortSignal.timeout(60_000),
      });
      payload = Buffer.from(await upstream.arrayBuffer());
    } catch {
      return json(res, 502, "Unable to contact the backend.");
    }

    // A 401 here means our key is wrong, not that the user is signed out.
    if (upstream.status === 401) {
      return json(res, 502, "The dashboard's backend key is not configured correctly.");
    }
    send(res, upstream.status, upstream.headers.get("content-type") ?? "application/json", payload);
  }

  async function serveFile(res, pathname) {
    let relative;
    try {
      relative = normalize(decodeURIComponent(pathname)).slice(1);
    } catch {
      return json(res, 400, "Bad request.");
    }
    let file = join(distDir, relative || "index.html");
    if (!file.startsWith(distDir + sep)) return json(res, 404, "Not found.");

    let content = await readFile(file).catch(() => null);
    if (content === null && !extname(file)) {
      file = join(distDir, "index.html");
      content = await readFile(file).catch(() => null);
    }
    if (content === null) return json(res, 404, "Not found.");
    send(res, 200, TYPES[extname(file)] ?? "application/octet-stream", content);
  }

  async function handle(req, res) {
    const url = new URL(`http://dashboard${req.url}`);
    const { pathname } = url;

    if (req.method === "POST" && isCrossSite(req)) return json(res, 403, "Cross-site request refused.");
    if (pathname === "/login" && req.method === "GET") return html(res, 200, loginPage());
    if (pathname === "/auth/login" && req.method === "POST") return login(req, res);
    if (pathname === "/auth/logout" && req.method === "POST") {
      return redirect(res, "/login", { "Set-Cookie": cookie("", 0) });
    }

    const isApi = pathname === "/health" || pathname.startsWith("/api/");
    if (!isSignedIn(req)) {
      return isApi ? json(res, 401, "Please sign in.") : redirect(res, "/login");
    }

    if (isApi) {
      const route = ROUTES.find((r) => r.method === req.method && r.path.test(pathname));
      return route ? proxy(req, res, url, route) : json(res, 404, "Not found.");
    }
    if (req.method !== "GET" && req.method !== "HEAD") return json(res, 405, "Method not allowed.");
    return serveFile(res, pathname);
  }

  return createServer((req, res) => {
    handle(req, res).catch((error) => {
      console.error("Request failed:", error.message);
      if (!res.headersSent) json(res, 500, "Internal error.");
      else res.end();
    });
  });
}
