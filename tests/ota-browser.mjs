// Optional offline browser checks. See docs/CDN.md for pinned QA dependencies.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { randomBytes, scryptSync } from "node:crypto";
import worker from "../ota/worker.mjs";
import kernels from "../ota/kernelsu.json" with { type: "json" };
import signed from "../ota/signed.json" with { type: "json" };
import signedKernels from "../ota/kernelsu-signed.json" with { type: "json" };

const require = createRequire(import.meta.url);
const { chromium } = require("playwright-core");
const axe = require("axe-core");
const origin = "https://evolutionx.appaiproxy.com";
const name = "EvolutionX-17.0-20261229-p3s-12.5-Unofficial.zip";
const zipPath = "/p3s/v12.5-20261229-p3s/" + name;
const feed = { response: [{ device: "Galaxy S21 Ultra 5G (Exynos, SM-G998B)", filename: name,
  version: "12.5", timestamp: 1798564100, size: 3071894970, cdn_files: true,
  download: origin + zipPath, mirrors: ["https://downloads.sourceforge.net/project/evolutionx-p3s" + zipPath],
  sha256: "511b9d40619b2bdfeffaab939feae2402086dcb3fcfeaf4caf56053a60430b37" }],
  changelog: "20261229\n• Corrects charging current and power." };
const assets = new URL("../ota/public/assets/", import.meta.url);
const mime = { css: "text/css", js: "text/javascript", svg: "image/svg+xml", woff2: "font/woff2" };

// Run the actual Worker without a browser server, network access or cloud credentials.
async function openPage(t, { path = "/p3s", ...options } = {}, feeds = { "builds/p3s.json": feed }, stats = {}) {
  const browser = await chromium.launch({ chromiumSandbox: true });
  t.after(() => browser.close());
  const context = await browser.newContext({ colorScheme: "light", reducedMotion: "reduce",
    serviceWorkers: "block", ...options });
  const failures = [];
  await context.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      failures.push("Unexpected request to " + url.origin);
      return route.abort();
    }
    const file = /^\/assets\/([a-z0-9-]+\.(css|js|svg|woff2))$/.exec(url.pathname);
    if (file) {
      return route.fulfill({ body: await readFile(new URL(file[1], assets)), contentType: mime[file[2]] });
    }
    const ROM = { get: async key => feeds[key] ? { json: async () => feeds[key] } : null };
    const request = route.request();
    const http = new Request(url, { method: request.method(), headers: await request.allHeaders(),
      body: request.postDataBuffer() });
    const response = await worker.fetch(http, { ROM, ...stats }, { waitUntil: p => p.catch(e => failures.push(e.message)) });
    return route.fulfill({ body: await response.text(), status: response.status,
      headers: Object.fromEntries(response.headers) });
  });
  const page = await context.newPage();
  page.setDefaultTimeout(4000);
  page.on("pageerror", error => failures.push(error.message));
  page.on("console", message => {
    if (message.type() !== "error") return;
    if (message.location().url.startsWith(origin + "/api/statistics?") &&
        /Failed to load resource.*401/.test(message.text())) return;
    failures.push(message.text());
  });
  t.after(() => assert.deepEqual(failures, []));
  await page.goto(origin + path);
  await page.evaluate(() => document.fonts.ready);
  return page;
}

async function audit(page) {
  await page.evaluate(axe.source);
  const violations = await page.evaluate(async () => {
    const result = await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] });
    return result.violations.map(v => [v.id, v.nodes.map(node => node.target.join(" "))]);
  });
  assert.deepEqual(violations, []);
}

async function checkLayout(page) {
  const errors = {};
  for (const width of [320, 360, 375, 390, 430, 600, 650, 651, 728, 850, 851, 980, 1050, 1051, 1240, 1440]) {
    await page.setViewportSize({ width, height: 830 });
    const issues = await page.evaluate(() => {
      const errors = [];
      if (document.documentElement.scrollWidth > innerWidth) errors.push("horizontal scroll");
      for (const el of document.querySelectorAll("h1, h2, .topbar, .sections a, .specs dd, summary, .options a, .switch span, .command, .file, .full, .primary")) {
        const box = el.getBoundingClientRect();
        if (!box.width) continue;
        if (el.scrollWidth > el.clientWidth + 1 || box.left < 0 || box.right > innerWidth + 1)
          errors.push(el.className || el.dataset.model || el.tagName);
      }
      return errors;
    });
    if (issues.length) errors[width] = issues;
  }
  assert.deepEqual(errors, {});
}

test("model picker, copy, theme, responsive guide, file choices and accessibility", async t => {
  const page = await openPage(t, { path: "/archive/p3s", permissions: ["clipboard-read", "clipboard-write"] });
  assert.ok(await page.evaluate(() => document.fonts.check('600 24px "Google Sans Flex"')
    && [...document.images].every(img => img.naturalWidth > 0)));
  assert.ok(await page.locator(".brand .unofficial").isVisible());
  assert.match(await page.locator(".build h3").textContent(), /^Unofficial Evolution X/);
  assert.equal(await page.locator(".primary").getAttribute("href"), feed.response[0].download);
  assert.equal(await page.locator(".source a").getAttribute("href"), feed.response[0].mirrors[0]);
  await checkLayout(page);
  await audit(page);
  await page.locator(".model-help").click();
  assert.ok(await page.locator("#model-help").isVisible());
  await page.keyboard.press("Escape");
  assert.ok(await page.locator("#model-help").isHidden());
  await page.locator('[data-copy="digest"]').click();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), await page.locator("#digest").textContent());
  await page.locator(".digest a").click();
  assert.ok(await page.locator("#verify .full").last().isVisible());
  await page.locator("#verify summary").click();
  await page.locator(".guide-link").click();
  assert.ok(await page.locator(".instructions > .update-steps").isVisible());
  await page.locator("#update").focus();
  await page.keyboard.press("ArrowRight");
  assert.ok(await page.locator("#install").isChecked());
  assert.ok(await page.locator(".install-steps.warning").isVisible());
  assert.ok(await page.locator(".instructions > .update-steps").isHidden());
  assert.match(await page.locator(".install-steps a.file:visible").getAttribute("href"), /recovery-vbmeta-odin\.tar$/);
  await page.locator('label:has(#linux)').click();
  assert.equal(await page.locator(".install-steps a.file:visible").count(), 2);
  assert.ok(await page.locator("#heimdall").isVisible());
  await page.locator('[data-copy="install-command"]').click();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()),
    "adb sideload " + name);
  await page.locator("#nav-downloads").click();
  assert.ok(await page.locator("#recovery").evaluate(el => el.open));
  for (const selector of ["#notes", "#images", "#verify"]) await page.locator(selector + " summary").click();
  await checkLayout(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.locator(".theme").click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await audit(page);
  await page.locator('[data-model="p3sks"]').click();
  await page.waitForURL(origin + "/archive/p3sks");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.ok(await page.locator('[data-model="p3sks"][aria-current="page"]').isVisible());
  assert.ok(await page.locator(".brand .unofficial").isVisible());
  assert.match(await page.title(), /^Unofficial Evolution X .*SM-G998N/);
  assert.equal(await page.locator(".file, .primary, #install").count(), 0);
  await audit(page);
  await checkLayout(page);
  await page.locator('[data-model="p3s"]').click();
  await page.waitForURL(origin + "/archive/p3s");
  assert.ok(await page.locator(".primary").isVisible());
});

test("new visitors get signed files and can visit the matching December archive and return", async t => {
  const feeds = archiveFeeds();
  const page = await openPage(t, { path: "/", viewport: { width: 360, height: 820 } }, feeds);
  for (const variant of ["p3s", "p3sks"]) {
    await page.waitForURL(origin + (variant === "p3s" ? "/" : "/p3sks"));
    const record = signed[variant];
    assert.equal(await page.locator(".primary").getAttribute("href"), record.ota.download);
    assert.ok(await page.locator("#install").isChecked());
    assert.match(await page.locator("#migration-warning").innerText(), /format data/i);
    for (const link of await page.locator("a[download]").all()) {
      const href = await link.getAttribute("href");
      const folder = new URL(".", record.ota.download).href;
      assert.ok(href.startsWith(folder));
      const name = href.slice(folder.length);
      const root = name.replace(/^kernelsu-next\//, "");
      assert.ok(Object.hasOwn(root === name ? record.files : signedKernels[variant].files, root), name);
    }
    await page.locator("#alpha-guide summary").click();
    await checkLayout(page);
    await audit(page);
    await page.locator('.files a[href="#guide"]').click();
    assert.ok(await page.locator("#install").isChecked());
    await page.locator("label:has(#update)").click();
    assert.match(await page.locator(".preparation .update-steps").innerText(), /December ROM/);
    await page.locator("#nav-downloads").click();
    await page.locator(`footer a[href="/archive/${variant}"]`).click();
    await page.waitForURL(origin + "/archive/" + variant);
    assert.equal(await page.locator(".primary").getAttribute("href"), feeds["builds/" + variant + ".json"].response[0].download);
    await page.locator(".migration a").click();
    await page.waitForURL(origin + "/" + variant);
    assert.equal(await page.locator(".primary").getAttribute("href"), record.ota.download);
    if (variant === "p3s") await page.locator('[data-model="p3sks"]').click();
  }
});

function archiveFeeds() {
  const feeds = {};
  for (const [variant, model] of [["p3s", "SM-G998B"], ["p3sks", "SM-G998N"]]) {
    const filename = `EvolutionX-17.0-20261229-${variant}-12.5-Unofficial.zip`;
    const download = `${origin}/${variant}/v12.5-20261229-${variant}/${filename}`;
    feeds["builds/" + variant + ".json"] = {
      response: [{ ...feed.response[0], device: model, filename, download, mirrors: [], sha256: kernels[variant].rom }],
      changelog: "Unofficial Evolution X 12.5 • " + model + "\n• Corrected current and watts\n• Restored defaults",
    };
  }
  return feeds;
}

test("December 29 archive selects the matching ZIP and recovery links for each model", async t => {
  const page = await openPage(t, { path: "/archive/p3s", viewport: { width: 380, height: 820 } }, archiveFeeds());
  assert.ok(await page.locator("#update").isChecked());
  await page.locator('.build a[href="#testing"]').click();
  assert.ok(await page.locator("#testing").evaluate(el => el === document.activeElement));
  assert.match(await page.locator("#testing").textContent(), /earlier international builds/);
  assert.equal(await page.locator("#resolution-warning").count(), 0);
  assert.match(await page.locator(".primary").getAttribute("href"), /\/p3s\/v12\.5-20261229-p3s\//);
  await page.locator('[data-model="p3sks"]').click();
  await page.waitForURL(origin + "/archive/p3sks");
  assert.ok(await page.locator("#install").isChecked());
  assert.match(await page.locator("#resolution-warning").textContent(), /Korean Beta.*Boot confirmed.*WQHD\+.*FHD\+/);
  assert.match(await page.locator(".primary").getAttribute("aria-describedby"), /resolution-warning/);
  assert.match(await page.locator("#testing").textContent(), /TWRP.*worked well/);
  await checkLayout(page);
  await page.setViewportSize({ width: 380, height: 820 });
  await audit(page);
  await page.locator("#resolution-warning a").click();
  assert.ok(await page.locator("#known-issues").evaluate(el => el.open));
  assert.match(await page.locator("#known-issues").textContent(), /FloppyKernel 2\.0.*fingerprint and USB OTG/);
  await page.locator('#known-issues a[href="#testing"]').click();
  assert.ok(await page.locator("#testing").isVisible());
  await page.locator("#nav-guide").click();
  assert.ok(await page.locator(".warning").isVisible());
  assert.match(await page.locator("#install-command").textContent(), /20261229-p3sks/);
  assert.match(await page.locator(".highlights").textContent(), /Corrected current and watts/);
  await page.locator("#nav-root").click();
  await page.locator("#magisk summary").click();
  await page.locator("#flash-boot summary").click();
  assert.match(await page.locator("#odin-patched").textContent(), /p3sks boot.img --patched magisk-patched.img --odin/);
  assert.match(await page.locator("#odin-list").textContent(), /p3sks-20261229-magisk-boot.tar/);
  assert.ok(await page.locator("#linux-patched").isHidden());
  await checkLayout(page);
  await page.locator("#root-windows").focus();
  await page.keyboard.press("ArrowRight");
  assert.ok(await page.locator("#root-linux").isChecked());
  assert.ok(await page.locator("#linux-patched").isVisible());
  assert.ok(await page.locator("#odin-list").isHidden());
  assert.ok(await page.locator("#windows").isChecked());
  assert.match(await page.locator(".heimdall-root").textContent(), /--resume --BOOT/);
  await audit(page);
  await page.locator("#root a[href='#images']").click();
  assert.ok(await page.locator("#images .file").first().isVisible());
  assert.equal(await page.locator("#images .file").count(), 4);
  assert.match(await page.locator("#root").textContent(), /KernelSU Next requires a built-in driver/);
  // Opt-in 5.10 files live in their own folders, inside their own section.
  for (const [url, experimental] of await page.locator(".primary, .source a, .file")
      .evaluateAll(links => links.map(a => [a.href, Boolean(a.closest("#experimental"))]))) {
    assert.equal(new URL(url).origin, origin);
    assert.match(url, experimental ? /\/p3sks\/(experimental\/|v12\.5-20261230-p3sks\/)/ : /\/p3sks\/v12\.5-20261229-p3sks\//);
  }
  assert.match(await page.locator(".build h3").textContent(), /Unofficial Evolution X 12.5/);
  await audit(page);
  await checkLayout(page);
});

test("a focused two-column layout keeps the release and its files together", async t => {
  const page = await openPage(t, { path: "/archive/p3s", viewport: { width: 1366, height: 768 } });
  const selected = id => page.locator("#nav-" + id).getAttribute("aria-selected");
  for (const width of [1150, 1280, 1366, 1440, 1920]) {
    await page.setViewportSize({ width, height: 768 });
    const boxes = await Promise.all([".downloads", ".files", ".primary", "#recovery a.file", "#images summary"]
      .map(s => page.locator(s).first().boundingBox()));
    assert.ok(boxes.every(box => box && box.y + Math.min(box.height, 50) <= 768));
    assert.ok(boxes[0].x < boxes[1].x);
    assert.equal(boxes[0].y, boxes[1].y);
    assert.ok(boxes[2].y + boxes[2].height < 500);
    assert.equal(await page.locator("[role=tabpanel]:visible").count(), 1);
    assert.equal(await selected("downloads"), "true");
  }
  await page.locator(".action-link").click();
  assert.equal(await selected("guide"), "true");
  assert.ok(await page.locator("#install").isChecked());
  await page.locator("label:has(#linux)").click();
  assert.ok(await page.locator("#heimdall").isVisible());
  await audit(page);
  await page.locator("#nav-guide").focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await selected("root"), "true");
  assert.equal(await page.locator(".root-options section").count(), 2);
  await page.locator("#kernelsu summary").click();
  assert.match(await page.locator("#kernelsu .file").first().getAttribute("href"), /SM-G998B-20261229-KernelSU-Next\.zip$/);
  await page.locator("#ksu-build summary").click();
  assert.match(await page.locator("#kernel-build").textContent(), /package\.py p3s /);
  await page.locator("#ksu-install summary").click();
  assert.equal(await page.locator("#kernel-sideload").textContent(), "adb sideload SM-G998B-20261229-KernelSU-Next.zip");
  assert.match(await page.locator("#ksu-install").textContent(), /G998BXXSJHZC2.*G998BXXSJHZA6/);
  await checkLayout(page);
  await page.locator("#ksu-install a[href='#rollback']").click();
  assert.ok(await page.locator("#rollback .inside").isVisible());
  assert.match(await page.locator("#rollback").textContent(), /SM-G998B-20261229-restore-boot\.zip/);
  await page.locator("#nav-root").click();
  await checkLayout(page);
  await audit(page);
  await page.locator("#nav-root").focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await selected("docs"), "true");
  await page.locator("#rollback summary").click();
  assert.match(await page.locator("#rollback").textContent(), /p3s-20261229-original-boot.tar/);
  assert.equal(await page.locator("[data-model=p3sks]").getAttribute("href"), origin + "/archive/p3sks#docs");
  await page.locator("#report summary").click();
  assert.ok(await page.locator("#diagnostic").isVisible());
  await audit(page);
  await checkLayout(page);
  await page.goBack();
  await page.locator("#root").waitFor({ state: "visible" });
  await page.goForward();
  await page.locator("#docs").waitFor({ state: "visible" });
  await page.locator("#nav-docs").focus();
  await page.keyboard.press("Home");
  assert.equal(await selected("downloads"), "true");
});

test("Statistics stays private through tab switches, wrong passwords, refresh and logout", async t => {
  const password = randomBytes(20).toString("hex");
  const salt = randomBytes(16);
  const hash = scryptSync(password, salt, 32, { N: 16384, r: 8, p: 5 }).toString("hex");
  const secret = `scrypt$16384$8$5$${salt.toString("hex")}$${hash}`;
  const sessions = new Map();
  const store = {
    record() {},
    signIn(digest, previous, expires) { sessions.delete(previous); sessions.set(digest, expires); },
    signOut(digest) { sessions.delete(digest); },
    report(digest, days) {
      if (!sessions.has(digest)) return null;
      const now = Date.UTC(2026, 11, 30, 12);
      const rows = [];
      for (let i = 0; i < days; i++) {
        const day = Math.floor(now / 86400000) - i;
        for (const [model, n] of [["p3s", 27], ["p3sks", 12]]) {
          const starts = n - i % 6;
          const folder = `${model}/v12.5-20261229-${model}/`;
          const file = folder + name.replace("p3s", model);
          rows.push({ model, day, kind: "rom", starts, bytes: starts * 3071894970, file },
            { model, day, kind: "kernel", starts: 2, bytes: 2300000, file: folder + "kernelsu-next/fixture-boot.tar" },
            { model, day, kind: "page", starts: n * 12, bytes: 0, file: "" },
            { model, day, kind: "update", starts: n * 4, bytes: 0, file: "" });
        }
      }
      return { now, since: now - 31 * 86400000, expires: now + 900000, rows };
    },
  };
  const stats = { STATS: { getByName: () => store }, STATS_PASSWORD_HASH: secret,
    STATS_LOGINS: { limit: async () => ({ success: true }) } };
  const page = await openPage(t, { viewport: { width: 1366, height: 768 } }, undefined, stats);
  const input = page.locator("#stats-password");
  const submit = page.locator(".stats-unlock");
  assert.ok(!(await page.content()).includes(secret));
  assert.equal(await page.locator("#dashboard-title").count(), 0);
  await page.locator("#nav-downloads").focus();
  await page.keyboard.press("End");
  await page.waitForURL(origin + "/p3s#statistics");
  await page.locator("#stats-password:enabled").waitFor();
  assert.equal(await page.locator("#nav-statistics").getAttribute("aria-selected"), "true");
  await audit(page);
  await checkLayout(page);
  await input.fill("incorrect");
  const rejected = page.waitForResponse(r => r.url().startsWith(origin + "/api/statistics?") && r.request().method() === "POST");
  await submit.click();
  assert.equal((await rejected).status(), 401);
  await page.locator("#stats-message").filter({ hasText: "Incorrect" }).waitFor();
  assert.equal(await input.inputValue(), "");
  assert.equal(await page.locator("#stats-report").textContent(), "");
  await input.fill(password);
  await input.press("Enter");
  await page.locator("#dashboard-title").waitFor();
  assert.equal(await input.inputValue(), "");
  assert.equal(sessions.size, 1);
  assert.equal(await page.evaluate(() => document.cookie), "");
  assert.ok(!(await page.content()).includes(password));
  assert.ok(!(await page.evaluate(() => JSON.stringify([localStorage, sessionStorage]))).includes(password));
  assert.equal(await page.locator(".stats-chart g").count(), 7);
  await page.locator("[data-days='30']").click();
  await page.locator("[data-days='30'][aria-pressed=true]").waitFor();
  assert.equal(await page.locator(".stats-chart g").count(), 30);
  await page.locator(".stats-trend summary").click();
  await checkLayout(page);
  await audit(page);
  await page.locator(".theme").click();
  await page.setViewportSize({ width: 360, height: 830 });
  await audit(page);
  await page.locator("#nav-downloads").click();
  assert.equal(await page.locator("#stats-report").textContent(), "");
  await page.locator("#nav-statistics").click();
  await page.locator("[data-refresh]").click();
  await page.locator("#statistics:not([aria-busy]) [data-lock]").waitFor();
  await page.evaluate(() => {
    const other = new BroadcastChannel("evox-statistics");
    other.postMessage("locked");
    other.close();
  });
  await page.locator("#stats-message").filter({ hasText: "locked" }).waitFor();
  assert.equal(await page.locator("#stats-report").textContent(), "");
  await page.reload();
  await page.locator("#statistics:not([aria-busy]) [data-lock]").click();
  await page.locator("#stats-message").filter({ hasText: "locked" }).waitFor();
  assert.equal(sessions.size, 0);
  assert.equal(await page.locator("#stats-report").textContent(), "");
  await page.reload();
  await page.locator("#stats-password:enabled").waitFor();
  assert.equal(await page.locator("#dashboard-title").count(), 0);
});

test("an HTTP preview never prompts for credentials or fetches a private report", async t => {
  const page = await openPage(t);
  const preview = "http://127.0.0.1:8787";
  const requested = [];
  await page.route(preview + "/**", async route => {
    const path = new URL(route.request().url()).pathname;
    requested.push(path);
    if (path === "/") {
      const ROM = { get: async () => ({ json: async () => feed }) };
      const response = await worker.fetch(new Request(preview), { ROM }, {});
      return route.fulfill({ body: await response.text(), headers: Object.fromEntries(response.headers) });
    }
    if (!path.startsWith("/assets/")) return route.abort();
    const name = path.split("/").at(-1);
    return route.fulfill({ body: await readFile(new URL(name, assets)), contentType: mime[name.split(".").at(-1)] });
  });
  await page.goto(preview + "/#statistics");
  await page.locator("#stats-preview").waitFor();
  assert.ok(await page.locator("#stats-login").isHidden());
  assert.ok(await page.locator("#stats-password").isDisabled());
  assert.equal(await page.locator("#stats-preview a").getAttribute("href"), origin + "/#statistics");
  assert.ok(requested.every(path => path === "/" || path.startsWith("/assets/")));
});

test("direct links render model-specific guides without any remote documentation fetch", async t => {
  const korean = JSON.parse(JSON.stringify(feed).replaceAll("p3s/", "p3sks/")
    .replaceAll("20261229-p3s-", "20261229-p3sks-").replaceAll("SM-G998B", "SM-G998N")
    .replaceAll("evolutionx-p3sks/", "evolutionx-p3s/"));
  korean.response[0].sha256 = kernels.p3sks.rom;
  const page = await openPage(t, { path: "/archive/p3s#magisk", viewport: { width: 390, height: 844 } },
    { "builds/p3s.json": feed, "builds/p3sks.json": korean });
  assert.ok(await page.locator("#boot-push").isVisible());
  await page.locator("[data-model=p3sks]").click();
  await page.waitForURL(origin + "/archive/p3sks#root");
  assert.ok(await page.locator("#root").isVisible());
  await page.locator("#flash-boot summary").click();
  assert.match(await page.locator("#odin-list").textContent(), /p3sks-20261229-/);
  await page.locator("#flash-boot a[href='#download-mode']").first().click();
  assert.ok(await page.locator("#download-mode .inside").isVisible());
  assert.match(await page.locator("#docs").textContent(), /G998NKSSCHZA9/);
  await page.locator("#root-basics summary").click();
  await page.locator("#root-basics a[href='#kernelsu']").click();
  assert.match(await page.locator("#kernelsu .file").first().getAttribute("href"), /SM-G998N-20261229-KernelSU-Next\.zip$/);
  await page.locator("#ksu-direct summary").click();
  assert.equal(await page.locator("#ksu-direct .file").count(), 3);
  await checkLayout(page);
  await page.locator("#ksu-build summary").click();
  assert.ok(await page.locator("#kernel-build").isVisible());
  assert.match(await page.locator("#kernel-build").textContent(), /package\.py p3sks /);
  await page.locator("#ksu-install summary").click();
  assert.equal(await page.locator("#kernel-sideload").textContent(), "adb sideload SM-G998N-20261229-KernelSU-Next.zip");
  assert.match(await page.locator("#ksu-install").textContent(), /G998NKSSCHZA9.*G998NKOSCHZA5/);
  await checkLayout(page);
  assert.doesNotMatch(await page.locator("#root").textContent(), /p3s-20261229-/);
});

test("native model links, guide choices and disclosures survive disabled scripts", async t => {
  const page = await openPage(t, { javaScriptEnabled: false, viewport: { width: 360, height: 800 } });
  assert.ok(await page.locator(".theme").isHidden());
  assert.equal(await page.locator("button[data-copy]:visible").count(), 0);
  await page.locator("label:has(#install)").click();
  await page.locator("label:has(#linux)").click();
  assert.ok(await page.locator("#heimdall").isVisible());
  await page.locator("#verify summary").click();
  assert.ok(await page.locator("#hash-linux").isVisible());
  await page.locator('[data-model="p3sks"]').click();
  await page.waitForURL(origin + "/p3sks");
  assert.equal(await page.locator(".primary").getAttribute("href"), signed.p3sks.ota.download);
});

test("copy fallback and deep links work when clipboard access is blocked", async t => {
  const page = await openPage(t, { viewport: { width: 375, height: 812 } });
  await page.goto(origin + "/p3s#verify");
  assert.ok(await page.locator("#verify .full").first().isVisible());
  await page.evaluate(() => Object.defineProperty(navigator, "clipboard", { value: undefined }));
  await page.locator('[data-copy="digest"]').click();
  assert.equal(await page.evaluate(() => getSelection().toString()), await page.locator("#digest").textContent());
  assert.match(await page.locator('[role="status"]').textContent(), /Text selected/);
  await page.locator("#verify a[href='#guide']").click();
  await page.locator("label:has(#install)").click();
  await page.locator("label:has(#linux)").click();
  await page.evaluate(() => { document.documentElement.style.fontSize = "200%"; });
  await checkLayout(page);
});
