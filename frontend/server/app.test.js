import assert from "node:assert/strict";
import { mkdtemp, writeFile } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { createApp } from "./app.js";

const KEY = "server-only-key";
const seen = [];
let backend, app, base;

const listen = (server) =>
  new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(`http://127.0.0.1:${server.address().port}`)));

before(async () => {
  backend = createServer((req, res) => {
    seen.push({ url: req.url, headers: req.headers });
    const bad = req.url.includes("BADKEY");
    res.writeHead(bad ? 401 : 200, { "Content-Type": "application/json", "X-Secret": req.headers["x-api-key"] ?? "" });
    res.end('{"ok":true}');
  });
  const distDir = await mkdtemp(join(tmpdir(), "dist-"));
  await writeFile(join(distDir, "index.html"), "<p>dashboard</p>");
  app = createApp({ backendUrl: await listen(backend), apiKey: KEY, password: "correct horse", sessionSecret: "s", distDir });
  base = await listen(app);
});
after(() => { app.close(); backend.close(); });

const call = (path, options = {}) => fetch(base + path, { redirect: "manual", ...options });
const login = (password, ip) =>
  call("/auth/login", {
    method: "POST",
    headers: ip ? { "X-Real-IP": ip } : {},
    body: new URLSearchParams({ password }),
  });
const session = async () => (await login("correct horse")).headers.get("set-cookie").split(";")[0];
const message = (cookie, headers = {}) =>
  call("/api/conversations/AWB1/messages", {
    method: "POST",
    headers: { "Content-Type": "application/json", Cookie: cookie, ...headers },
    body: JSON.stringify({ message: "नमस्ते" }),
  });

test("signed-out visitors get neither pages nor data", async () => {
  const before = seen.length;
  assert.equal((await call("/")).headers.get("location"), "/login");
  assert.equal((await call("/api/ndr")).status, 401);
  assert.equal((await message("__Host-session=9999999999.forged")).status, 401);
  assert.equal(seen.length, before);
});

test("sign-in cookie is HttpOnly, Secure and SameSite=Strict", async () => {
  const header = (await login("correct horse")).headers.get("set-cookie");
  for (const flag of ["HttpOnly", "Secure", "SameSite=Strict"]) assert.ok(header.includes(flag));
});

test("wrong passwords are refused, then locked out", async () => {
  for (let i = 0; i < 5; i++) assert.equal((await login("nope", "9.9.9.9")).status, 401);
  assert.equal((await login("correct horse", "9.9.9.9")).status, 429);
});

test("the key is added only to message sends and never returned", async () => {
  const cookie = await session();
  const sent = await message(cookie, { "X-API-Key": "from-browser" });
  assert.equal(sent.status, 200);
  assert.equal(seen.at(-1).headers["x-api-key"], KEY);
  assert.equal(seen.at(-1).headers.cookie, undefined);
  assert.ok(![...sent.headers.values(), await sent.text()].join().includes(KEY));

  for (const path of ["/health", "/api/metrics", "/api/ndr?page=2", "/api/shipments/AWB1/timeline", "/api/conversations/AWB1/history"]) {
    assert.equal((await call(path, { headers: { Cookie: cookie } })).status, 200, path);
    assert.equal(seen.at(-1).url, path);
    assert.equal(seen.at(-1).headers["x-api-key"], undefined);
  }
});

test("routes outside the allowlist and cross-site posts are refused", async () => {
  const cookie = await session();
  const before = seen.length;
  assert.equal((await call("/api/eval/conversations", { method: "POST", headers: { Cookie: cookie } })).status, 404);
  assert.equal((await message(cookie, { Origin: "https://evil.example" })).status, 403);
  assert.equal(seen.length, before);
});

test("a rejected backend key is not reported as being signed out", async () => {
  const response = await call("/api/conversations/BADKEY/history", { headers: { Cookie: await session() } });
  assert.equal(response.status, 502);
});
