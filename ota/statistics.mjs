import { Buffer } from "node:buffer";
import { createHmac, randomBytes, scryptSync, timingSafeEqual } from "node:crypto";
import { dashboard } from "./statistics-page.mjs";

const ORIGIN = "https://evolutionx.appaiproxy.com";
const COOKIE = "__Host-evox-stats";
const LIFETIME = 15 * 60;
const HASH = /^scrypt\$16384\$8\$5\$([0-9a-f]{32})\$([0-9a-f]{64})$/;

function reply(status, body = null, extra = {}) {
  return new Response(body, { status, headers: {
    "Cache-Control": "private, no-store",
    "Content-Type": "text/html; charset=utf-8",
    "Content-Security-Policy": "default-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer",
    ...extra,
  } });
}

function cookie(token) {
  return `${COOKIE}=${token}; Path=/; Max-Age=${token ? LIFETIME : 0}; HttpOnly; Secure; SameSite=Strict`;
}

function sessionToken(request) {
  const pairs = (request.headers.get("Cookie") || "").split(/;\s*/);
  const value = pairs.find(pair => pair.startsWith(COOKIE + "="))?.slice(COOKIE.length + 1);
  return /^[0-9a-f]{64}$/.test(value ?? "") ? value : "";
}

// Never persist the bearer cookie. Changing the Worker secret invalidates all
// existing sessions, even before their absolute server-side expiry.
function digest(secret, scope, value) {
  return createHmac("sha256", secret).update(scope).update(value).digest("hex");
}

async function login(request, env, hash) {
  const headers = request.headers;
  const length = headers.get("Content-Length");
  if (!request.body || !/^text\/plain(?:;\s*charset=utf-8)?$/i.test(headers.get("Content-Type") ?? "")
      || (length !== null && (!/^[1-9]\d{0,3}$/.test(length) || Number(length) > 1024))) return 400;
  const source = headers.get("CF-Connecting-IP") || "unknown";
  const key = digest(env.STATS_PASSWORD_HASH, "rate:", source);
  if (!(await env.STATS_LOGINS.limit({ key })).success) return 429;
  // A browser or intermediary can omit Content-Length. Enforce the limit on
  // the actual stream too, without ever buffering a large request.
  const password = Buffer.alloc(1024);
  try {
    let size = 0;
    for await (const part of request.body) {
      if (size + part.byteLength > password.length) return 400;
      password.set(part, size);
      size += part.byteLength;
    }
    if (!size || (length !== null && size !== Number(length))) return 400;
    const value = scryptSync(password.subarray(0, size), Buffer.from(hash[1], "hex"), 32, { N: 16384, r: 8, p: 5 });
    return timingSafeEqual(value, Buffer.from(hash[2], "hex")) ? 200 : 401;
  } finally {
    password.fill(0);
  }
}

export async function statistics(request, env) {
  const url = new URL(request.url);
  const { method, headers } = request;
  if (!["GET", "POST", "PATCH", "DELETE"].includes(method)) return reply(405, null, { Allow: "GET, POST, PATCH, DELETE" });
  if (url.origin !== ORIGIN || headers.get("X-OTA-Statistics") !== "1"
      || ((method !== "GET" || headers.has("Origin")) && headers.get("Origin") !== ORIGIN)
      || (headers.has("Sec-Fetch-Site") && headers.get("Sec-Fetch-Site") !== "same-origin")) return reply(403);
  if (url.search && !/^\?days=(7|14|30)$/.test(url.search)) return reply(400);
  const days = Number(url.searchParams.get("days") ?? 7);

  const secret = env.STATS_PASSWORD_HASH;
  const hash = HASH.exec(secret ?? "");
  if (!hash || !env.STATS || !env.STATS_LOGINS) return reply(503);
  try {
    const previous = sessionToken(request);
    const store = env.STATS.getByName("site");
    const session = token => digest(secret, "session:", token);
    if (method === "DELETE") {
      if (previous) await store.signOut(session(previous));
      return reply(204, null, { "Set-Cookie": cookie("") });
    }
    let token = previous;
    const extra = {};
    if (method === "POST") {
      const result = await login(request, env, hash);
      if (result === 429) return reply(429, null, { "Retry-After": "60" });
      if (result !== 200) return reply(result);
      token = randomBytes(32).toString("hex");
      await store.signIn(session(token), session(previous), Date.now() + LIFETIME * 1000);
      extra["Set-Cookie"] = cookie(token);
    }
    if (!token) return reply(401);
    if (method === "PATCH") {
      if (!/^application\/json(?:;\s*charset=utf-8)?$/i.test(headers.get("Content-Type") ?? "")) return reply(400);
      const raw = await request.text();
      if (!raw || raw.length > 512) return reply(400);
      let payload;
      try { payload = JSON.parse(raw); } catch { return reply(400); }
      const id = typeof payload?.id === "string" ? payload.id : "";
      const next = typeof payload?.status === "string" ? payload.status : "";
      if (!/^RPT-[0-9A-F]{8}$/.test(id) || !["open", "resolved"].includes(next)) return reply(400);
      const updated = await store.setReportStatus(session(token), id, next);
      if (updated === null) return reply(401);
    }
    const report = await store.report(session(token), days);
    if (!report) return reply(401);
    extra["X-Session-Seconds"] = String(Math.ceil((report.expires - report.now) / 1000));
    return reply(200, dashboard(report, days), extra);
  } catch {
    // Never include credentials, SQL, request headers or binding errors in a response.
    return reply(503);
  }
}

// Analytics are best effort. Neither failed writes nor slow storage should
// hold up an OTA, change its response or consume its body.
export function count(env, ctx, model, kind, file = "", starts = 1, bytes = 0) {
  if (!env.STATS) return;
  ctx.waitUntil(Promise.resolve().then(() =>
    env.STATS.getByName("site").record(model, kind, file, starts, bytes)
  ).catch(() => {}));
}

export function countFile(env, ctx, key, response) {
  if (![200, 206].includes(response.status) || !/\.(zip|img|tar)$/.test(key)) return;
  const bytes = Number(response.headers.get("Content-Length"));
  if (!Number.isSafeInteger(bytes) || bytes <= 1) return;
  // Count full GETs and initial ranges once. Resume and parallel ranges
  // contribute bytes only. Skip single-byte probes, metadata and checksums.
  const first = response.status === 200 || response.headers.get("Content-Range")?.startsWith("bytes 0-") === true;
  const model = /^(?:signed\/)?p3sks\//.test(key) ? "p3sks" : "p3s";
  const kind = /\/kernelsu-next(?:-510)?(?:-r\d+)?\//.test(key) ? (key.includes("-restore-") ? "restore" : "kernel")
    : key.includes("/Alpha-FloppyKernel-") ? "kernel"
    : key.includes("/Restore-Kernel-") ? "restore"
    : key.endsWith(".zip") ? "rom" : "image";
  count(env, ctx, model, kind, key, Number(first), bytes);
}
