// Optional offline browser checks. See docs/CDN.md for pinned QA dependencies.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import worker from "../ota/worker.mjs";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright-core");
const axe = require("axe-core");
const origin = "https://evolutionx.appaiproxy.com";
const name = "EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const feed = { response: [{ device: "Galaxy S21 Ultra 5G (Exynos, SM-G998B)", filename: name,
  version: "12.5", timestamp: 1798312240, size: 3071936966,
  download: origin + "/v12.5-20261226-p3s/" + name,
  sha256: "566d9a51ac47160010f144ed75d30577a2d3b2d6536272d0b35726f63540a578" }] };
const assets = new URL("../ota/public/assets/", import.meta.url);
const mime = { css: "text/css", js: "text/javascript", svg: "image/svg+xml", woff2: "font/woff2" };

// Run the actual Worker without a browser server, network access or cloud credentials.
async function openPage(t, options = {}) {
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
    const ROM = { get: async key => key === "builds/p3s.json" ? { json: async () => feed } : null };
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
      for (const el of document.querySelectorAll("h1, h2, .topbar, .options a, .switch span, .command, .file, .full, .primary")) {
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
  assert.match(await page.locator(".primary").getAttribute("href"), /sourceforge\.net\/.*20261228-p3s/);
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
  assert.ok(await page.locator(".update-steps").isVisible());
  await page.locator("#update").focus();
  await page.keyboard.press("ArrowRight");
  assert.ok(await page.locator("#install").isChecked());
  assert.ok(await page.locator(".install-steps .warning").isVisible());
  assert.ok(await page.locator(".update-steps").isHidden());
  assert.match(await page.locator(".install-steps a.file:visible").getAttribute("href"), /recovery-vbmeta-odin\.tar$/);
  await page.locator('label:has(#linux)').click();
  assert.equal(await page.locator(".install-steps a.file:visible").count(), 2);
  assert.ok(await page.locator("#heimdall").isVisible());
  await page.locator('[data-copy="install-command"]').click();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()),
    "adb sideload EvolutionX-17.0-20261228-p3s-12.5-Unofficial.zip");
  for (const selector of ["#notes", "#recovery", "#verify"]) await page.locator(selector + " summary").click();
  await checkLayout(page);
  await page.setViewportSize({ width: 360, height: 800 });
  await page.locator(".theme").click();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  await audit(page);
  await page.locator('[data-model="p3sks"]').click();
  await page.waitForURL(origin + "/p3sks");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.ok(await page.locator('[data-model="p3sks"][aria-current="page"]').isVisible());
  assert.equal(await page.locator(".file, .primary, #install").count(), 0);
  await audit(page);
  await checkLayout(page);
  await page.locator('[data-model="p3s"]').click();
  await page.waitForURL(origin + "/p3s");
  assert.ok(await page.locator(".primary").isVisible());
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
