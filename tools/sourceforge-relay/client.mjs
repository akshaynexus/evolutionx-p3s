// A private Wrangler remote binding carries status, never ROM bytes.
// Use with the relay in the same Cloudflare account. Never retry a POST.
import assert from "node:assert/strict";
import { readFileSync, fstatSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

const { getPlatformProxy } = createRequire(import.meta.url)("wrangler");
const configPath = fileURLToPath(new URL("client.jsonc", import.meta.url));
const config = JSON.parse(readFileSync(configPath, "utf8"));
assert.deepEqual(config.services, [{ binding: "UPLOADER", service: "evox-p3s-sourceforge", remote: true }]);
const [action, tag] = process.argv.slice(2);
assert.ok(["check", "stage", "upload", "follow", "status", "shutdown"].includes(action));
if (["stage", "upload", "follow"].includes(action)) assert.match(tag, /^v12\.5-\d{8}-p3s(?:ks)?$/);

let proxy;
async function call(path, method = "GET", body) {
  const res = await proxy.env.UPLOADER.fetch("https://mirror.internal/" + path, { method, body, redirect: "manual" });
  if (!res.ok) throw new Error("Private binding returned HTTP " + res.status);
  return res.json();
}

async function observe(cursor) {
  let failures = 0;
  for (;;) {
    let result;
    try {
      result = await call("status/" + cursor);
      failures = 0;
    } catch (err) {
      if (++failures > 4) throw err;
      await delay(2000);
      continue;
    }
    assert.equal(result.tag, tag);
    assert.ok(Number.isSafeInteger(result.cursor) && result.cursor >= cursor);
    cursor = result.cursor;
    // Keep the location explicit in AK Code. Only status text reaches the operator.
    const phases = {
      "=== Checking Cloudflare release ===": "=== Checking files inside Cloudflare ===",
      "=== Downloading from Cloudflare R2 ===": "=== Staging R2 inside Cloudflare ===",
      "=== Uploading to SourceForge ===": "=== Cloudflare relay to SourceForge ===",
      "=== Verifying SourceForge files ===": "=== Checking remote SourceForge checksums ===",
    };
    for (const line of result.lines) console.log(Object.hasOwn(phases, line) ? phases[line] : line);
    if (result.state === "verified" || result.state === "staged") {
      console.log("Relay", result.state, tag);
      return;
    }
    if (!["staging", "uploading"].includes(result.state)) throw new Error("Relay transfer failed");
    await delay(1500);
  }
}

async function main() {
  proxy = await getPlatformProxy({ configPath, persist: false, remoteBindings: true, envFiles: [] });
  if (action === "check") {
    assert.ok((await call("ready")).ready);
    const check = await call("check");
    assert.equal(check.pinned, true, "SourceForge host key mismatch or SSH unavailable");
    assert.ok(check.free > 3500000000, "Insufficient temporary storage");
    console.log("Private relay ready, SourceForge host key verified", check.tags, check.free);
    return;
  }
  if (action === "shutdown") {
    assert.equal((await call("shutdown", "POST")).running, false);
    console.log("Container stopped");
    return;
  }
  const status = await call("status/0");
  if (action === "status") {
    console.log("State", status.state, status.tag, status.cursor);
    for (const line of status.lines.slice(-4)) console.log(line);
    return;
  }
  if (action === "stage") {
    assert.ok(["idle", "verified"].includes(status.state) && status.tag !== tag);
    const check = await call("check");
    assert.ok(check.pinned && check.free > 3500000000 && check.tags.includes(tag));
    assert.ok((await call("stage/" + tag, "POST")).accepted);
  } else if (action === "upload") {
    assert.equal(status.state, "staged");
    assert.equal(status.tag, tag);
    assert.ok((await call("check")).pinned);
    // Only an already-open private file descriptor can supply the approved
    // key. No private key in the Worker configuration, argv, logs or image.
    const stat = fstatSync(3);
    assert.ok(stat.isFile() && stat.size < 8192 && stat.size > 0 && !(stat.mode & 0o077));
    const key = readFileSync(3);
    try {
      assert.ok((await call("upload/" + tag, "POST", key)).accepted);
    } finally {
      key.fill(0);
    }
  }
  await observe(action === "follow" ? 0 : status.cursor);
}

try {
  await main();
} catch (err) {
  const msg = String(err.message);
  // Never print arbitrary request diagnostics or binding URLs.
  const reason = /^(Private binding returned HTTP \d+|Relay transfer failed|SourceForge host key mismatch or SSH unavailable|Insufficient temporary storage)$/.test(msg)
    ? msg : "Check the private binding and existing job state";
  if (action !== "upload") {
    const diagnostic = value => String(value).replace(/https?:\/\/[^ ]+/g, "<endpoint>")
      .replace(/[A-Za-z0-9_=-]{24,}/g, "<redacted>").slice(0, 140);
    console.error(diagnostic(msg), diagnostic(err.cause?.message ?? ""));
  }
  console.error(reason, err.name, err.code ?? "");
  process.exitCode = 1;
} finally {
  if (proxy) await proxy.dispose();
}
