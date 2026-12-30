import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { randomBytes, scryptSync } from "node:crypto";
import { DatabaseSync } from "node:sqlite";
import worker from "../ota/worker.mjs";
import kernels from "../ota/kernelsu.json" with { type: "json" };

const stub = registerHooks({
  resolve(name, context, next) {
    if (name !== "cloudflare:workers") return next(name, context);
    return { shortCircuit: true, url: "data:text/javascript,export class DurableObject{}" };
  },
});
const { ReleaseStatistics } = await import("../ota/main.mjs");
stub.deregister();

const origin = "https://evolutionx.appaiproxy.com";
const endpoint = "/api/statistics";
const day = 86400000;
const password = "Test passphrase " + randomBytes(16).toString("hex");
function verifier() {
  const salt = randomBytes(16);
  const hash = scryptSync(password, salt, 32, { N: 16384, r: 8, p: 5 });
  return `scrypt$16384$8$5$${salt.toString("hex")}$${hash.toString("hex")}`;
}
const secret = verifier();

function setup(t) {
  const db = new DatabaseSync(":memory:");
  t.after(() => db.close());
  const sql = { exec(statement, ...params) {
    const rows = db.prepare(statement).all(...params);
    rows.toArray = () => rows;
    return rows;
  } };
  const store = new ReleaseStatistics({ storage: { sql } }, {});
  const keys = [];
  const env = {
    STATS_PASSWORD_HASH: secret,
    STATS: { getByName(name) { assert.equal(name, "site"); return store; } },
    STATS_LOGINS: { async limit({ key }) { keys.push(key); return { success: true }; } },
    ROM: { async get() { return null; }, async head() { return null; } },
  };
  const pending = [];
  const request = (path, init = {}) => worker.fetch(new Request(new URL(path, origin), init),
    env, { waitUntil(promise) { pending.push(promise); } });
  const api = (method, cookie = "", body, headers = {}, path = endpoint) => request(path, {
    method, body, headers: { "X-OTA-Statistics": "1", Origin: origin, Cookie: cookie, ...headers },
  });
  const totals = () => db.prepare("SELECT * FROM totals ORDER BY day, model, kind").all();
  return { env, api, store, db, keys, request, pending, totals };
}

test("the public shell and anonymous endpoints never return private HTML or secrets", async t => {
  const { env, api, request, keys, store } = setup(t);
  store.record("p3s", "rom", "private-test.zip", 10001, 10002);
  for (const path of ["/", "/p3s", "/p3sks"]) {
    const page = await request(path);
    const html = await page.text();
    assert.match(html, /id="nav-statistics" href="#statistics"/);
    assert.match(html, /type="password"/);
    assert.match(page.headers.get("Content-Security-Policy"), /connect-src 'self'/);
    for (const value of [password, secret, "private-test.zip", "dashboard-title", "10,001"]) {
      assert.ok(!html.includes(value));
    }
  }
  for (const [method, status] of [["GET", 401], ["HEAD", 405], ["PUT", 405], ["OPTIONS", 405]]) {
    const response = await api(method);
    assert.equal(response.status, status);
    assert.equal(await response.text(), "");
    assert.match(response.headers.get("Cache-Control"), /private, no-store/);
    assert.equal(response.headers.get("Access-Control-Allow-Origin"), null);
  }
  assert.equal((await request(endpoint)).status, 403);
  assert.equal((await api("GET", "__Host-evox-stats=" + "a".repeat(64))).status, 401);
  assert.equal((await api("GET", "", undefined, {}, endpoint + "?days=365")).status, 400);
  assert.equal((await api("GET", "", undefined, {}, endpoint + "?password=test")).status, 400);
  for (const value of ["", "malformed", null, undefined, secret.replace("16384", "99999")]) {
    env.STATS_PASSWORD_HASH = value;
    assert.equal((await api("POST", "", password)).status, 503);
    assert.equal((await api("GET")).status, 503);
  }
  assert.deepEqual(keys, []);
});

test("only the live origin can submit bounded passwords and rate limits fail closed", async t => {
  const { api, env, request, keys } = setup(t);
  for (const headers of [{ Origin: "https://other.invalid" }, { Origin: "null" },
    { "Sec-Fetch-Site": "cross-site" }, { "X-OTA-Statistics": "0" }]) {
    assert.equal((await api("POST", "", password, headers)).status, 403);
    assert.equal((await api("DELETE", "", undefined, headers)).status, 403);
  }
  assert.equal((await request(endpoint, { method: "POST", body: password, headers: { "X-OTA-Statistics": "1" } })).status, 403);
  assert.equal((await api("POST", "", password, {}, "http://evolutionx.appaiproxy.com" + endpoint)).status, 403);
  assert.equal((await api("POST", "", password, {}, "https://other.invalid" + endpoint)).status, 403);
  for (const [body, headers] of [[undefined, {}], ["n", { "Content-Length": "12000" }],
    ["short", { "Content-Length": "1" }], ["x".repeat(1025), {}], ["", {}],
    [password, { "Content-Type": "application/json" }]]) {
    assert.equal((await api("POST", "", body, headers)).status, 400);
  }
  const wrong = await api("POST", "", "wrong", { "CF-Connecting-IP": "192.0.2.1" });
  assert.equal(wrong.status, 401);
  assert.equal(wrong.headers.get("Set-Cookie"), null);
  assert.match(keys.at(-1), /^[0-9a-f]{64}$/);
  assert.ok(!keys.includes("192.0.2.1"));
  env.STATS_LOGINS.limit = async () => ({ success: false });
  const blocked = await api("POST", "", password);
  assert.equal(blocked.status, 429);
  assert.equal(blocked.headers.get("Retry-After"), "60");
  env.STATS_LOGINS.limit = async () => { throw new Error("private diagnostics"); };
  const failure = await api("POST", "", password);
  assert.equal(failure.status, 503);
  assert.equal(await failure.text(), "");
});

test("session cookies are opaque, expire server-side and stop working after logout or rotation", async t => {
  const { api, db, store, env } = setup(t);
  let clock = Date.now();
  t.mock.method(Date, "now", () => clock);
  const session = async () => {
    const response = await api("POST", "", password);
    assert.equal(response.status, 200);
    assert.equal(response.headers.get("X-Session-Seconds"), "900");
    const cookie = response.headers.get("Set-Cookie");
    assert.match(cookie, /^__Host-evox-stats=[a-f0-9]{64}; Path=\/; Max-Age=900; HttpOnly; Secure; SameSite=Strict$/);
    const token = cookie.split(";")[0];
    const html = await response.text();
    assert.ok(!html.includes(secret) && !html.includes(password) && !html.includes(token));
    assert.match(html, /id="dashboard-title"/);
    assert.match(response.headers.get("Cache-Control"), /no-store/);
    assert.ok(!JSON.stringify(db.prepare("SELECT * FROM sessions").all()).includes(token.split("=")[1]));
    return token;
  };
  const cookie = await session();
  assert.equal((await api("GET", cookie)).status, 200);
  const revocation = await api("DELETE", cookie);
  assert.equal(revocation.status, 204);
  assert.match(revocation.headers.get("Set-Cookie"), /Max-Age=0/);
  assert.equal((await api("GET", cookie)).status, 401);
  const later = await session();
  assert.notEqual(later, cookie);
  clock += 900000;
  assert.equal((await api("GET", later)).status, 401);
  const old = await session();
  env.STATS_PASSWORD_HASH = verifier();
  assert.equal((await api("GET", old)).status, 401);
  store.report = () => { throw new Error("database credentials"); };
  const error = await api("GET", old);
  assert.equal(error.status, 503);
  assert.equal(await error.text(), "");
});

test("parallel ranges add bytes once per response, probes and metadata are excluded", async t => {
  const { request, env, totals, pending } = setup(t);
  const rom = "/p3s/v12.5-20261229-p3s/EvolutionX-17.0-20261229-p3s-12.5-Unofficial.zip";
  const folder = rom.slice(0, rom.lastIndexOf("/") + 1);
  const korea = kernels.p3sks;
  env.ROM.head = async key => ({
    size: 1024, httpEtag: '"fixture"', etag: "fixture",
    customMetadata: { sha256: korea.files[key.split("/").at(-1)] },
  });
  env.ROM.get = async key => key.startsWith("builds/") ? null : { body: "unused" };
  const get = (path, headers = {}, method = "GET") => request(path, { method, headers });
  await get(rom, {}, "HEAD");
  await get(rom, { "If-None-Match": '"fixture"' });
  await get(rom, { Range: "bytes=0-0" });
  await get(rom, { Range: "bytes=2048-" });
  await get(folder + "SHA256SUMS");
  await get(folder + "p3s.json");
  await get("/" + korea.folder + "/README.txt");
  await get("/changelogs/p3s.txt");
  await get("/builds/p3s.json", {}, "HEAD");
  await get("/p3sks", {}, "HEAD");
  await get("/not-a-real-file.img");
  await Promise.all(pending);
  assert.deepEqual(totals(), []);
  await get("/p3sks?private=ignore");
  await get("/");
  await get("/builds/p3s.json");
  await get("/api/v2/devices/p3sks/builds");
  for (const range of ["bytes=0-255", "bytes=256-511", "bytes=512-767", "bytes=768-"]) {
    await get(rom + "?ignored=1", { Range: range });
  }
  await get(rom);
  await get(folder + "boot.img");
  await get("/" + korea.folder + "/SM-G998N-20261229-KernelSU-Next.zip");
  await get("/" + korea.folder + "/SM-G998N-20261229-restore-boot.tar");
  await Promise.all(pending);
  const records = totals();
  assert.ok(records.every(row => !row.file.includes("?")));
  assert.deepEqual(records.map(r => [r.model, r.kind, r.starts, r.bytes]), [
    ["p3s", "image", 1, 1024], ["p3s", "page", 1, 0], ["p3s", "rom", 2, 2048], ["p3s", "update", 1, 0],
    ["p3sks", "kernel", 1, 1024], ["p3sks", "page", 1, 0], ["p3sks", "restore", 1, 1024], ["p3sks", "update", 1, 0],
  ]);
  env.STATS.getByName = () => { throw new Error("offline"); };
  assert.equal((await get(rom)).status, 200);
  assert.equal((await get("/builds/p3s.json")).status, 200);
  await Promise.all(pending);
  assert.deepEqual(records, totals());
});

test("reports have UTC boundaries, aggregate by exact file and prune old daily totals", async t => {
  const { store, api, totals } = setup(t);
  let now = Date.UTC(2026, 10, 30, 16);
  t.mock.method(Date, "now", () => now);
  for (let n = 0; n < 31; n++) {
    store.record("p3s", "rom", "p3s/v12.5-20261229-p3s/rom.zip", 1, 512);
    store.record("p3s", "rom", "p3s/v12.5-20261229-p3s/rom.zip", 1, 512);
    if (n < 30) now += day;
  }
  assert.equal(totals().length, 30);
  const session = (await api("POST", "", password)).headers.get("Set-Cookie").split(";")[0];
  for (const days of [7, 14, 30]) {
    const res = await api("GET", session, undefined, {}, endpoint + "?days=" + days);
    const html = await res.text();
    assert.ok(html.includes(`ROM starts</dt><dd>${days * 2}</dd>`));
    assert.ok(html.includes(`<td>${days * 2}</td><td>${days} KiB</td>`));
    assert.ok(html.includes(`data-days="${days}" aria-pressed="true"`));
  }
});
