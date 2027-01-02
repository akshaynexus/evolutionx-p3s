import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { randomBytes, scryptSync } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import worker from "../ota/worker.mjs";
import { REPORT_CATEGORIES } from "../ota/reports.mjs";

const stub = registerHooks({
  resolve(name, context, next) {
    if (name !== "cloudflare:workers") return next(name, context);
    return { shortCircuit: true, url: "data:text/javascript,export class DurableObject{}" };
  },
});
const { ReleaseStatistics } = await import("../ota/main.mjs");
stub.deregister();

const origin = "https://evolutionx.appaiproxy.com";
const password = "Test passphrase " + randomBytes(16).toString("hex");
const salt = randomBytes(16);
const secret = `scrypt$16384$8$5$${salt.toString("hex")}$${scryptSync(password, salt, 32, { N: 16384, r: 8, p: 5 }).toString("hex")}`;

function setup(t, extraEnv = {}) {
  const db = new DatabaseSync(":memory:");
  t.after(() => db.close());
  const sql = { exec(statement, ...params) {
    const rows = db.prepare(statement).all(...params);
    rows.toArray = () => rows;
    return rows;
  } };
  const store = new ReleaseStatistics({ storage: { sql } }, {});
  const env = {
    STATS_PASSWORD_HASH: secret,
    STATS: { getByName(name) { assert.equal(name, "site"); return store; } },
    STATS_LOGINS: { async limit() { return { success: true }; } },
    ISSUE_SUBMISSIONS: { async limit() { return { success: true }; } },
    ROM: { async get() { return null; }, async head() { return null; } },
    ...extraEnv,
  };
  const request = (path, init = {}) => worker.fetch(new Request(new URL(path, origin), init), env, { waitUntil() {} });
  const stats = (method, cookie = "", body, headers = {}) => request("/api/statistics", {
    method, body, headers: { "X-OTA-Statistics": "1", Origin: origin, Cookie: cookie, ...headers },
  });
  return { env, store, db, request, stats };
}

test("crash paste endpoint matches Evolution X PastyUtils contract and enforces bounds", async t => {
  const { request, env } = setup(t);
  let clock = Date.now();
  t.mock.method(Date, "now", () => clock);

  const upload = await request("/paste/documents", {
    method: "POST",
    headers: { "Content-Type": "text/plain; charset=UTF-8", "CF-Connecting-IP": "198.51.100.10" },
    body: "java.lang.RuntimeException: test crash\n\tat com.example.App.main(App.java:10)\n",
  });
  assert.equal(upload.status, 200);
  const { key, url, visibility } = await upload.json();
  assert.match(key, /^[0-9a-f]{12}$/);
  assert.equal(url, `${origin}/paste/${key}`);
  assert.equal(visibility, "public");

  const fetched = await request(`/paste/${key}`);
  assert.equal(fetched.status, 200);
  assert.equal(fetched.headers.get("Content-Type"), "text/plain; charset=utf-8");
  assert.equal(fetched.headers.get("X-Robots-Tag"), "noindex, nofollow");
  assert.match(await fetched.text(), /RuntimeException: test crash/);

  const head = await request(`/paste/${key}`, { method: "HEAD" });
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");

  assert.equal((await request("/paste/not-valid-id")).status, 404);
  assert.equal((await request("/paste/000000000000")).status, 404);
  assert.equal((await request("/paste/documents", { method: "GET" })).status, 405);
  assert.equal((await request("/paste/documents", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })).status, 415);
  assert.equal((await request("/paste/documents", { method: "POST", headers: { Origin: "https://evil.invalid", "Content-Type": "text/plain" }, body: "x" })).status, 403);
  assert.equal((await request("/paste/documents", { method: "POST", headers: { "Content-Type": "text/plain" }, body: "   " })).status, 400);
  assert.equal((await request("/paste/documents", { method: "POST", headers: { "Content-Type": "text/plain" }, body: "a".repeat(256 * 1024 + 1) })).status, 413);

  clock += 31 * 86400000;
  assert.equal((await request(`/paste/${key}`)).status, 404);

  env.ISSUE_SUBMISSIONS.limit = async () => ({ success: false });
  assert.equal((await request("/paste/documents", { method: "POST", headers: { "Content-Type": "text/plain" }, body: "log" })).status, 429);
});

test("admin-only auto-attached logs fail closed without key and open only for admin API key or maintainer session", async t => {
  const { request, stats, env } = setup(t);

  const upload = await request("/paste/documents", {
    method: "POST",
    headers: { "Content-Type": "text/plain", "X-Paste-Visibility": "admin" },
    body: "=== Feature Diagnostics ===\nIMS registration timeout\n",
  });
  assert.equal(upload.status, 200);
  const { key, visibility } = await upload.json();
  assert.equal(visibility, "admin");

  // Public access is denied even when ADMIN_API_KEY is unset.
  assert.equal((await request(`/paste/${key}`)).status, 401);
  assert.equal((await request(`/paste/${key}`, { headers: { Authorization: "Bearer anything" } })).status, 401);
  assert.equal((await request("/api/admin/reports")).status, 503);
  assert.equal((await request(`/api/admin/logs/${key}`)).status, 503);

  // Authenticated maintainer session from #statistics can read the attached log.
  const login = await stats("POST", "", password);
  const cookie = login.headers.get("Set-Cookie").split(";")[0];
  const viaSession = await request(`/paste/${key}`, { headers: { Cookie: cookie } });
  assert.equal(viaSession.status, 200);
  assert.match(await viaSession.text(), /IMS registration timeout/);

  // Once ADMIN_API_KEY is configured, valid Bearer / X-Admin-Key works and wrong key is rejected.
  const adminKey = "evox-admin-" + randomBytes(16).toString("hex");
  env.ADMIN_API_KEY = adminKey;
  assert.equal((await request(`/paste/${key}`, { headers: { Authorization: "Bearer wrong-key" } })).status, 401);
  assert.equal((await request(`/api/admin/logs/${key}`, { headers: { "X-Admin-Key": "wrong-key" } })).status, 401);

  const viaBearer = await request(`/paste/${key}`, { headers: { Authorization: `Bearer ${adminKey}` } });
  assert.equal(viaBearer.status, 200);
  assert.match(await viaBearer.text(), /IMS registration timeout/);

  const viaAdminLog = await request(`/api/admin/logs/${key}`, { headers: { "X-Admin-Key": adminKey } });
  assert.equal(viaAdminLog.status, 200);
  assert.match(await viaAdminLog.text(), /IMS registration timeout/);

  const viaAdminReports = await request("/api/admin/reports", { headers: { Authorization: `Bearer ${adminKey}` } });
  assert.equal(viaAdminReports.status, 200);
  assert.deepEqual(await viaAdminReports.json(), { reports: [] });
});

test("structured issue reports validate input, appear in maintainer dashboard escaped, and toggle status", async t => {
  const { request, stats, env } = setup(t);

  const pasteRes = await request("/paste/documents", {
    method: "POST",
    headers: { "Content-Type": "text/plain", "X-Paste-Visibility": "admin" },
    body: "IMS registration failed",
  });
  const { key: pasteKey } = await pasteRes.json();

  const created = await request("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: "p3sks",
      variant: "p3sks",
      category: "VoLTE / Wi-Fi Calling (IMS)",
      feature: "VoLTE & Wi-Fi Calling (ImsStack)",
      severity: "Major (feature broken)",
      reproducibility: "Always (100%)",
      installType: "Clean flash (formatted data)",
      build: "EvolutionX-17.0-20270104-p3sks-12.5-Unofficial",
      kernel: "5.4.305-Floppy-V (5.4 bundled)",
      root: "KernelSU Next v3.4.2",
      deviceMeta: {
        bootloader: "G998NKSSCHZA9",
        baseband: "G998NKOSCHZA5",
        hwRev: "22",
        android: "17 (SDK 37)",
        securityPatch: "2026-12-01",
        buildTags: "userdebug/release-keys",
        selinux: "Enforcing",
        display: "1440x3200@120Hz",
        rootDetails: "KernelSU Next v3.4.2 (33355), su=present",
      },
      title: "VoLTE drops <script>alert(1)</script> on KT",
      details: "1. Enable VoLTE\n2. Place call\n3. Drops after 3s <b>test</b>",
      paste: `${origin}/paste/${pasteKey}`,
      source: "rom",
    }),
  });
  assert.equal(created.status, 201);
  const report = await created.json();
  assert.match(report.id, /^RPT-[0-9A-F]{8}$/);
  assert.equal(report.status, "open");

  assert.equal((await request("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "hi", details: "short" }),
  })).status, 400);
  assert.equal((await request("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Valid summary", details: "Valid long details here", paste: "https://evil.invalid/paste/1234567890ab" }),
  })).status, 400);
  assert.equal((await request("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json", Origin: "https://evil.invalid" },
    body: JSON.stringify({ title: "Valid summary", details: "Valid long details here" }),
  })).status, 403);

  assert.equal((await stats("PATCH", "", JSON.stringify({ id: report.id, status: "resolved" }), { "Content-Type": "application/json" })).status, 401);

  const login = await stats("POST", "", password);
  assert.equal(login.status, 200);
  const cookie = login.headers.get("Set-Cookie").split(";")[0];
  const html = await login.text();
  assert.match(html, /Issue reports/);
  assert.ok(html.includes(report.id));
  assert.ok(html.includes("SM-G998N (p3sks)"));
  assert.ok(html.includes("G998NKSSCHZA9 / G998NKOSCHZA5"));
  assert.ok(html.includes("KernelSU Next v3.4.2 (33355), su=present"));
  assert.ok(html.includes("1440x3200@120Hz"));
  assert.ok(html.includes("Major (feature broken)"));
  assert.ok(html.includes("Always (100%)"));
  assert.ok(html.includes("Clean flash (formatted data)"));
  assert.ok(html.includes("In-ROM"));
  assert.ok(html.includes(`/paste/${pasteKey}`));
  assert.ok(html.includes("&lt;script&gt;alert(1)&lt;/script&gt;"));
  assert.ok(!html.includes("<script>alert(1)</script>"));
  assert.match(html, /1 open · 1 total/);

  const patched = await stats("PATCH", cookie, JSON.stringify({ id: report.id, status: "resolved" }), { "Content-Type": "application/json" });
  assert.equal(patched.status, 200);
  const patchedHtml = await patched.text();
  assert.match(patchedHtml, /0 open · 1 total/);
  assert.match(patchedHtml, /Reopen/);

  assert.equal((await stats("PATCH", cookie, JSON.stringify({ id: "bad", status: "resolved" }), { "Content-Type": "application/json" })).status, 400);

  env.ISSUE_SUBMISSIONS.limit = async () => ({ success: false });
  assert.equal((await request("/api/reports", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: "Another bug", details: "Detailed steps to reproduce here" }),
  })).status, 429);
});

test("no public web report form is exposed", async t => {
  const { request } = setup(t);
  assert.equal((await request("/report")).status, 404);
  assert.equal((await request("/report/")).status, 404);
});

test("device status feed serves structured per-model feature states with valid report categories", async t => {
  const { request } = setup(t);
  for (const [variant, expectedModel] of [["p3s", "SM-G998B / DS"], ["p3sks", "SM-G998N"]]) {
    const res = await request(`/signed/status/${variant}.json`);
    assert.equal(res.status, 200);
    assert.equal(res.headers.get("Content-Type"), "application/json; charset=utf-8");
    const data = await res.json();
    assert.equal(data.model, expectedModel);
    assert.ok(Array.isArray(data.features) && data.features.length >= 14);
    for (const feature of data.features) {
      assert.ok(["working", "testing", "issue", "limited"].includes(feature.state), feature.id);
      assert.ok(REPORT_CATEGORIES.includes(feature.category), `${feature.id}: ${feature.category}`);
      assert.ok(typeof feature.logProfile === "string" && feature.logProfile.length > 0, feature.id);
      assert.ok(typeof feature.summary === "string" && feature.summary.length > 0, feature.id);
    }
  }
  assert.equal((await request("/signed/status/other.json")).status, 404);
});
