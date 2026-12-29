// Optional offline browser checks. See docs/CDN.md for pinned QA dependencies.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import worker from "../ota/worker.mjs";
import kernels from "../ota/kernelsu.json" with { type: "json" };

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
async function openPage(t, options = {}, feeds = { "builds/p3s.json": feed }) {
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
    const response = await worker.fetch(new Request(url), { ROM }, {});
    return route.fulfill({ body: await response.text(), status: response.status,
      headers: Object.fromEntries(response.headers) });
  });
  const page = await context.newPage();
  page.setDefaultTimeout(4000);
  page.on("pageerror", error => failures.push(error.message));
  page.on("console", message => { if (message.type() === "error") failures.push(message.text()); });
  t.after(() => assert.deepEqual(failures, []));
  await page.goto(origin + "/p3s");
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
  const page = await openPage(t, { permissions: ["clipboard-read", "clipboard-write"] });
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
  await page.waitForURL(origin + "/p3sks");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.ok(await page.locator('[data-model="p3sks"][aria-current="page"]').isVisible());
  assert.ok(await page.locator(".brand .unofficial").isVisible());
  assert.match(await page.title(), /^Unofficial Evolution X .*SM-G998N/);
  assert.equal(await page.locator(".file, .primary, #install").count(), 0);
  await audit(page);
  await checkLayout(page);
  await page.locator('[data-model="p3s"]').click();
  await page.waitForURL(origin + "/p3s");
  assert.ok(await page.locator(".primary").isVisible());
});

test("December 29 website selects the matching signed ZIP and recovery links for each model", async t => {
  const feeds = {};
  for (const [variant, model] of [["p3s", "SM-G998B"], ["p3sks", "SM-G998N"]]) {
    const filename = `EvolutionX-17.0-20261229-${variant}-12.5-Unofficial.zip`;
    const download = `${origin}/${variant}/v12.5-20261229-${variant}/${filename}`;
    feeds["builds/" + variant + ".json"] = {
      response: [{ ...feed.response[0], device: model, filename, download, mirrors: [], sha256: kernels[variant].rom }],
      changelog: "Unofficial Evolution X 12.5 • " + model + "\n• Corrected current and watts\n• Restored defaults",
    };
  }
  const page = await openPage(t, { viewport: { width: 380, height: 820 } }, feeds);
  assert.ok(await page.locator("#update").isChecked());
  assert.match(await page.locator(".primary").getAttribute("href"), /\/p3s\/v12\.5-20261229-p3s\//);
  await page.locator('[data-model="p3sks"]').click();
  await page.waitForURL(origin + "/p3sks");
  assert.ok(await page.locator("#install").isChecked());
  await page.locator("#nav-guide").click();
  assert.ok(await page.locator(".warning").isVisible());
  assert.match(await page.locator("#install-command").textContent(), /20261229-p3sks/);
  assert.match(await page.locator(".highlights").textContent(), /Corrected current and watts/);
  assert.match(await page.locator("#alpha").textContent(), /Korean alpha.*First boot unconfirmed/);
  assert.match(await page.locator(".primary").getAttribute("aria-describedby"), /alpha/);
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
  for (const url of await page.locator(".primary, .source a, .file").evaluateAll(links => links.map(a => a.href))) {
    assert.equal(new URL(url).origin, origin);
    assert.match(url, /\/p3sks\/v12\.5-20261229-p3sks\//);
  }
  assert.match(await page.locator(".build h3").textContent(), /Unofficial Evolution X 12.5/);
  await audit(page);
  await checkLayout(page);
});

test("a focused two-column layout keeps the release and its files together", async t => {
  const page = await openPage(t, { viewport: { width: 1366, height: 768 } });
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
  await page.keyboard.press("End");
  assert.equal(await selected("docs"), "true");
  await page.locator("#rollback summary").click();
  assert.match(await page.locator("#rollback").textContent(), /p3s-20261229-original-boot.tar/);
  assert.equal(await page.locator("[data-model=p3sks]").getAttribute("href"), origin + "/p3sks#docs");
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

test("direct links render model-specific guides without any remote documentation fetch", async t => {
  const korean = JSON.parse(JSON.stringify(feed).replaceAll("p3s/", "p3sks/")
    .replaceAll("20261229-p3s-", "20261229-p3sks-").replaceAll("SM-G998B", "SM-G998N")
    .replaceAll("evolutionx-p3sks/", "evolutionx-p3s/"));
  korean.response[0].sha256 = kernels.p3sks.rom;
  const page = await openPage(t, { viewport: { width: 390, height: 844 } },
    { "builds/p3s.json": feed, "builds/p3sks.json": korean });
  await page.goto(origin + "/p3s#magisk");
  assert.ok(await page.locator("#boot-push").isVisible());
  await page.locator("[data-model=p3sks]").click();
  await page.waitForURL(origin + "/p3sks#root");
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
  assert.ok(await page.locator("#availability").isVisible());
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
