// Test the private binding without a Cloudflare session or a running container.
import test from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { readFileSync } from "node:fs";

const stub = registerHooks({
  resolve(specifier, context, next) {
    if (specifier !== "cloudflare:workers") return next(specifier, context);
    return { shortCircuit: true, url: "data:text/javascript,export class DurableObject{constructor(ctx){this.ctx=ctx}}" };
  },
});
const { default: relay, Mirror } = await import("../tools/sourceforge-relay/worker.mjs");
stub.deregister();

const host = "https://mirror.internal";
const tag = "v12.5-20261229-p3sks";
const upload = "/upload/" + tag;

function fixture() {
  const calls = [];
  const container = {
    running: false, images: { base: "test-image" },
    start() { this.running = true; },
    async destroy() { this.running = false; },
    async setInactivityTimeout() {},
    getTcpPort(port) {
      assert.equal(port, 8080);
      return { async fetch(url, init) {
        calls.push(new Request(url, init));
        return Response.json({ ok: true });
      } };
    },
  };
  const mirror = new Mirror({ container });
  const env = { MIRROR: { getByName(name) {
    assert.equal(name, "release");
    return mirror;
  } } };
  return { container, calls, send: (path, init) => relay.fetch(new Request(new URL(path, host), init), env) };
}

test("the mirror has no public URL, routes, schedules, remote shell or request logging", () => {
  const config = JSON.parse(readFileSync(new URL("../tools/sourceforge-relay/wrangler.jsonc", import.meta.url)));
  assert.equal(config.workers_dev, false);
  assert.equal(config.preview_urls, false);
  assert.equal(config.observability.enabled, false);
  for (const key of ["route", "routes", "triggers", "r2_buckets"]) assert.equal(config[key], undefined);
  assert.equal(config.containers.length, 1);
  assert.equal(config.containers[0].observability.logs.enabled, false);
  assert.equal(config.containers[0].ssh.enabled, false);
});

test("only explicit readiness starts an instance and shutdown does not recreate it", async () => {
  const { container, calls, send } = fixture();
  for (const path of ["/status/0", "/check", "/stage/" + tag]) {
    assert.equal((await send(path, path.startsWith("/stage") ? { method: "POST" } : {})).status, 409);
  }
  assert.equal(container.running, false);
  assert.equal((await send("/ready")).status, 200);
  assert.equal(container.running, true);
  assert.equal((await send("/check")).status, 200);
  assert.equal((await send("/stage/" + tag, { method: "POST" })).status, 200);
  assert.equal((await send("/shutdown", { method: "POST" })).status, 200);
  assert.equal(container.running, false);
  assert.equal((await send("/status/0")).status, 409);
  assert.deepEqual(calls.map(req => new URL(req.url).pathname), ["/ready", "/check", "/stage/" + tag]);
});

test("the binding rejects unexpected methods, paths, destinations and payload lengths", async () => {
  const { container, calls, send } = fixture();
  container.running = true;
  for (const path of ["/unknown", "/shutdown", "/stage/" + tag, upload, "/status/-1", "/status/0?x=a",
    "http://mirror.internal/check", "https://public.invalid/ready", "https://mirror.internal:9443/ready"]) {
    assert.equal((await send(path)).status, 404, path);
  }
  const post = { method: "POST", body: "abc" };
  for (const length of ["8193", "-1", "NaN", "0", "3.0", null]) {
    const headers = length ? { "Content-Length": length } : {};
    assert.equal((await send(upload, { ...post, headers })).status, 404);
  }
  const headers = { "Content-Length": "3", "Authorization": "test-only" };
  for (const path of ["/shutdown", "/stage/" + tag, "/upload/" + tag + "/kernelsu-next"]) {
    assert.equal((await send(path, { ...post, headers })).status, 404);
  }
  assert.equal(calls.length, 0);
  assert.equal((await send(upload, { ...post, headers })).status, 200);
  assert.equal(calls[0].headers.has("Authorization"), false);
  assert.equal(await calls[0].text(), "abc");
});
