// Offline check of the bundled Worker and real local workerd SQLite bindings.
// Pass the output main.js from a Wrangler dry run. No account or R2 access.
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { randomBytes } from "node:crypto";
import { execFileSync } from "node:child_process";
import test from "node:test";
import assert from "node:assert/strict";

const { Miniflare, convertV4MiniflareOptions } = createRequire(import.meta.url)("miniflare");
const config = JSON.parse(readFileSync(new URL("../ota/wrangler.jsonc", import.meta.url)));
const origin = "https://evolutionx.appaiproxy.com";
const endpoint = origin + "/api/statistics";
const instance = process.argv[2];
assert.ok(instance, "Pass the Wrangler dry-run output main.js");
const password = "Test 🔒 " + randomBytes(24).toString("hex");
const secret = execFileSync("python3", ["-B", "-c",
  "import sys; from scripts.cdn_access import statistics_hash; print(statistics_hash(sys.stdin.read()))"],
  { input: password, encoding: "utf8" }).trim();

test("Worker runtime verifies scrypt, reports SQLite counters, rate-limits and revokes sessions", async t => {
  const { name, namespace_id, simple } = config.ratelimits[0];
  const mf = new Miniflare(convertV4MiniflareOptions({
    modules: true, scriptPath: instance, host: "127.0.0.1", port: 0, cf: false,
    compatibilityDate: config.compatibility_date, compatibilityFlags: config.compatibility_flags,
    durableObjects: { STATS: { className: "ReleaseStatistics", useSQLite: true } },
    ratelimits: { [name]: { namespace_id, simple } },
    r2Buckets: ["ROM"], bindings: { STATS_PASSWORD_HASH: secret },
    outboundService: () => { throw new Error("Unexpected network access"); },
  }));
  t.after(() => mf.dispose());
  const send = (method, cookie = "", body = undefined) => mf.dispatchFetch(endpoint, {
    method, headers: { Origin: origin, "X-OTA-Statistics": "1", Cookie: cookie }, body,
  });
  assert.equal((await send("GET")).status, 401);
  assert.equal((await send("POST", "", "bad")).status, 401);
  const login = await send("POST", "", password);
  assert.equal(login.status, 200);
  const cookie = login.headers.get("Set-Cookie").split(";")[0];
  const html = await login.text();
  assert.ok(html.includes("No file requests"));
  assert.ok(!html.includes(secret) && !html.includes(password));
  const key = "p3s/v12.5-20261229-p3s/boot.img";
  const bucket = await mf.getR2Bucket("ROM");
  await bucket.put(key, new Uint8Array(4096));
  const requests = await Promise.all(Array.from({ length: 8 }, () => mf.dispatchFetch(origin + "/" + key)));
  for (const r of requests) {
    assert.equal(r.status, 200);
    await r.arrayBuffer();
  }
  let recorded = false;
  for (let i = 0; i < 20 && !recorded; i++) {
    const res = await send("GET", cookie);
    assert.equal(res.status, 200);
    recorded = /boot\.img[\s\S]+?<td>8<\/td><td>32 KiB<\/td>/.test(await res.text());
    if (!recorded) await new Promise(resolve => setTimeout(resolve, 25));
  }
  assert.ok(recorded, "all parallel writes reached the same object");
  assert.equal((await send("DELETE", cookie)).status, 204);
  assert.equal((await send("GET", cookie)).status, 401);
  for (let i = 2; i < simple.limit; i++) assert.equal((await send("POST", "", "bad")).status, 401);
  assert.equal((await send("POST", "", password)).status, 429);
});
