import test from "node:test";
import assert from "node:assert/strict";
import { createWorker } from "../ota/worker.mjs";
import { MODELS } from "../ota/downloads.mjs";
import { countFile } from "../ota/statistics.mjs";
import signed from "../ota/signed.json" with { type: "json" };
import kernels from "../ota/kernelsu-signed.json" with { type: "json" };
import kernels510 from "../ota/kernelsu-510-signed.json" with { type: "json" };
import ultrafox from "../ota/ultrafox.json" with { type: "json" };

const host = "https://evolutionx.appaiproxy.com/";
const sha256 = "09".repeat(32);
function release(variant) {
  const { model } = MODELS[variant];
  const filename = `EvolutionX-17.0-20270101-${variant}-12.5-Unofficial.zip`;
  const download = `${host}signed/${variant}/v12.5-20270101-${variant}/${filename}`;
  const ota = { filename, download, sha256, size: 10000, timestamp: 1798780800,
    version: "12.5", device: model, os_sdk_level: 37, mirrors: [] };
  const files = Object.fromEntries([filename, "recovery.img", "boot.img", "vbmeta.img", "dtbo.img",
    "vendor_boot.img", "recovery-vbmeta-odin.tar", variant + ".json", "SHA256SUMS",
    `Alpha-FloppyKernel-5.10-${model}-for-20270101.zip`, `Restore-Kernel-5.4-${model}-20270101.zip`]
    .map(name => [name, sha256]));
  return { ota, files, changelog: "Signed release for " + model };
}

function setup(catalog, digest = sha256) {
  const worker = createWorker(catalog);
  const reads = [];
  const ROM = {
    head: async key => ({ size: 10000, customMetadata: { sha256: digest } }),
    async get(key, opts) {
      reads.push(key);
      if (key.startsWith("builds/")) return { json: async () => ({ response: [] }) };
      return { body: new Uint8Array(opts?.range?.length ?? 10000) };
    },
  };
  const fetch = (path, options) => worker.fetch(new Request(new URL(path, host), options), { ROM }, {});
  return { fetch, reads };
}

test("an invalid signed catalog keeps December feeds available without falling back to them", async () => {
  for (const catalog of [null, {}, { p3s: null, p3sks: { files: {} } }]) {
    const { fetch, reads } = setup(catalog);
    for (const path of ["/", "/p3s", "/p3sks/", "/signed/p3sks"]) {
      const result = await fetch(path);
      assert.equal(result.status, 503);
      assert.equal(result.headers.get("Cache-Control"), "no-store");
      const page = await result.text();
      assert.match(page, /Downloads unavailable/);
      assert.doesNotMatch(page, /class="primary"|adb sideload|\.zip/);
    }
    assert.deepEqual(reads, []);
    for (const variant of Object.keys(MODELS)) {
      assert.equal((await fetch(`signed/${variant}.json`)).status, 404);
      assert.deepEqual(await (await fetch(`builds/${variant}.json`)).json(), { response: [] });
    }
    assert.deepEqual(reads, ["builds/p3s.json", "builds/p3sks.json"]);
  }
});

test("only known model pages and feed paths are routed", async () => {
  const { fetch, reads } = setup(signed);
  for (const path of ["/archive/", "/archive/p3q", "/archive/p3s.json", "/archive/builds/p3s.json",
    "/signed/", "/signed/builds/p3s.json", "/p3s.json", "/p3sks//", "/signed/archive/p3sks"]) {
    assert.equal((await fetch(path)).status, 404, path);
  }
  assert.deepEqual(reads, []);
});

for (const variant of Object.keys(MODELS)) {
  const { model } = MODELS[variant];
  const record = release(variant);
  const feed = `signed/${variant}.json`;
  test(`${model} signed kernel and restore downloads are counted separately from the ROM`, async () => {
    const totals = [], pending = [];
    const env = { STATS: { getByName: () => ({ record: (...row) => totals.push(row) }) } };
    const ctx = { waitUntil: p => pending.push(p) };
    for (const name of Object.keys(record.files).filter(n => n.endsWith(".zip"))) {
      const path = new URL(name, record.ota.download).pathname.slice(1);
      countFile(env, ctx, path, new Response(null, { headers: { "Content-Length": "10000" } }));
    }
    await Promise.all(pending);
    assert.deepEqual(totals.map(([id, kind]) => [id, kind]),
      [[variant, "rom"], [variant, "kernel"], [variant, "restore"]]);
  });
  test(`${model} signed page, Updater and old feed are independent`, async () => {
    const { fetch, reads } = setup({ [variant]: record });
    const result = await fetch(feed);
    assert.equal(result.headers.get("Cache-Control"), "no-store");
    assert.deepEqual(await result.json(), { response: [record.ota] });
    assert.equal(await (await fetch(`signed/changelogs/${variant}.txt`)).text(), record.changelog);
    const page = await (await fetch("signed/" + variant)).text();
    assert.ok(page.includes(record.ota.download));
    assert.ok(page.includes("format data"));
    assert.match(page, /aria-describedby="download-model migration-warning"/);
    assert.match(page, /id="install"[^>]*checked/);
    assert.ok(page.includes(`Restore-Kernel-5.4-${model}-20270101.zip`));
    assert.doesNotMatch(page, /20261229|experimental\/\{device\}|kernelsu-next\//);
    assert.deepEqual(reads, []);
    const partial = await fetch(record.ota.download, { headers: { Range: "bytes=3-6" } });
    assert.equal(partial.status, 206);
    assert.equal(partial.headers.get("Content-Range"), "bytes 3-6/10000");
    assert.equal((await partial.arrayBuffer()).byteLength, 4);
    assert.deepEqual(await (await fetch("builds/" + variant + ".json")).json(), { response: [] });
    assert.equal(reads.at(-1), "builds/" + variant + ".json");
    const bad = setup({ [variant]: record }, "ff".repeat(32));
    assert.equal((await bad.fetch(record.ota.download)).status, 404);
    assert.deepEqual(bad.reads, []);
    assert.equal((await fetch(record.ota.download.replace(record.ota.filename, "other.zip"))).status, 404);
  });
  test(`${model} rejects crossed, partial and legacy records`, async () => {
    for (const edit of [
      r => { r.ota.device = "SM-G998U"; },
      r => { r.ota.download = r.ota.download.replace("signed/", ""); },
      r => { r.ota.sha256 = "fa".repeat(32); },
      r => { delete r.files["recovery.img"]; },
      r => { r.files["unreviewed.zip"] = sha256; },
      r => { r.ota.mirrors = ["https://example.org/wrong.zip"]; },
    ]) {
      const wrong = structuredClone(record);
      edit(wrong);
      const { fetch, reads } = setup({ [variant]: wrong });
      assert.equal((await fetch(feed)).status, 404);
      assert.equal((await fetch(record.ota.download)).status, 404);
      assert.deepEqual(reads, []);
    }
  });
  test(`${model} defaults to the reviewed signed files at every current download URL`, async () => {
    const { ota, files } = signed[variant];
    const { fetch, reads } = setup(signed);
    assert.deepEqual(await (await fetch(feed)).json(), { response: [ota] });
    const paths = [variant, variant + "/", "signed/" + variant, "signed/" + variant + "/"];
    if (variant === "p3s") paths.push("/");
    for (const path of paths) {
      const result = await fetch(path);
      assert.equal(result.status, 200, path);
      const page = await result.text();
      assert.ok(page.includes(`href="${ota.download}" class="primary"`), path);
      assert.ok(page.includes(`href="/archive/${variant}">December archive</a>`));
      assert.ok(page.includes(`rel="canonical" href="${host}${variant}"`));
      assert.match(page, /Latest release/);
      assert.match(page, /Private release keys · Linux 5\.4/);
      assert.match(page, /id="install"[^>]*checked/);
      assert.match(page, /id="testing"[\s\S]*Status &amp; known issues/);
      assert.match(page, /LineageOS’s ImsStack[\s\S]*108 MP[\s\S]*meta-overlayfs/);
      assert.doesNotMatch(page, /20261229|Download archived ROM|noindex/);
      for (const v of Object.keys(MODELS)) assert.ok(page.includes(`href="/${v}" data-model="${v}"`));
    }
    assert.deepEqual(reads, []);
    for (const [name, digest] of Object.entries(files)) {
      assert.equal((await setup(signed, digest).fetch(new URL(name, ota.download), { method: "HEAD" })).status, 200);
    }
  });
}

for (const variant of Object.keys(MODELS)) {
  const { model } = MODELS[variant];
  test(`${model} offers KernelSU Next only for the signed ROM it was packaged from`, async () => {
    const { ota } = signed[variant];
    const { rom, folder, files } = kernels[variant];
    assert.equal(rom, ota.sha256);
    const releaseBase = new URL(".", ota.download).pathname.slice(1);
    assert.match(folder, new RegExp(`^${releaseBase.replaceAll(".", "\\.")}kernelsu-next(?:-r\\d+)?$`));
    const day = ota.filename.match(/-(\d{8})-/)[1];
    const page = await (await setup(signed).fetch(variant)).text();
    for (const name of [`${model}-${day}-KernelSU-Next.zip`, `${model}-${day}-restore-boot.zip`, "SHA256SUMS"]) {
      assert.ok(files[name], name);
      assert.ok(page.includes(`${host}${folder}/${name}`), name);
    }
    assert.match(page, /href="#kernelsu"/);
    for (const [name, digest] of Object.entries(files)) {
      const res = await setup(signed, digest).fetch(`${folder}/${name}`, { method: "HEAD" });
      assert.equal(res.status, 200, name);
      if (name.endsWith(".apk")) assert.equal(res.headers.get("Content-Type"), "application/vnd.android.package-archive");
      assert.equal((await setup(signed, "ff".repeat(32)).fetch(`${folder}/${name}`, { method: "HEAD" })).status, 404, name);
    }
    if (kernels510[variant]) {
      const k510 = kernels510[variant];
      assert.equal(k510.rom, ota.sha256);
      assert.match(page, /id="ksu-54"[^>]*checked/);
      assert.match(page, /id="ksu-510"/);
      for (const name of [
        `${model}-${day}-Floppy510-KernelSU-Next.zip`,
        `${model}-${day}-Floppy510-restore-54.zip`,
        "KernelSU_Next_v3.5.0-spoofed_33808-release.apk",
        "install-kernelsu-510.sh",
        "install-kernelsu-510.ps1",
        "SHA256SUMS",
      ]) {
        assert.ok(k510.files[name], name);
        assert.ok(page.includes(`${host}${k510.folder}/${name}`), name);
      }
      for (const [name, digest] of Object.entries(k510.files)) {
        assert.equal((await setup(signed, digest).fetch(`${k510.folder}/${name}`, { method: "HEAD" })).status, 200, name);
        assert.equal((await setup(signed, "ff".repeat(32)).fetch(`${k510.folder}/${name}`, { method: "HEAD" })).status, 404, name);
      }
    }
    const other = await (await setup({ [variant]: release(variant) }).fetch(variant)).text();
    assert.doesNotMatch(other, /href="#kernelsu"|kernelsu-next\//);
  });
}

test("earlier dated signed folders stay directly reachable by device path without entering OTA feeds", async () => {
  const { fetch } = setup(signed);
  for (const path of [
    "signed/p3s/v12.5-20270102-p3s/EvolutionX-17.0-20270102-p3s-12.5-Unofficial.zip",
    "signed/p3s/v12.5-20270103-p3s/Restore-Kernel-5.4-SM-G998B-20270103.zip",
    "signed/p3s/v12.5-20270103-p3s/kernelsu-next/SM-G998B-20270103-restore-boot.zip",
    "signed/p3sks/v12.5-20270103-p3sks/EvolutionX-17.0-20270103-p3sks-12.5-Unofficial.zip",
    "signed/p3sks/v12.5-20270103-p3sks/Alpha-FloppyKernel-5.10-SM-G998N-for-20270103.zip",
    "signed/p3sks/v12.5-20270103-p3sks/kernelsu-next/debloat-module.zip",
  ]) {
    assert.equal((await fetch(path, { method: "HEAD" })).status, 200, path);
  }
  // Cross-model filenames and unknown files are still rejected.
  assert.equal((await fetch("signed/p3s/v12.5-20270103-p3s/Restore-Kernel-5.4-SM-G998N-20270103.zip", { method: "HEAD" })).status, 404);
  assert.equal((await fetch("signed/p3s/v12.5-20270103-p3s/random.zip", { method: "HEAD" })).status, 404);
});

test("optional UltraFox recovery files are model-specific and pinned without entering OTA feeds", async () => {
  for (const variant of Object.keys(MODELS)) {
    const { model } = MODELS[variant];
    const other = MODELS[variant === "p3s" ? "p3sks" : "p3s"].model;
    const { name, folder, files } = ultrafox[variant];
    assert.ok(name.includes(model) && !name.includes(other), name);
    assert.equal(folder, `${variant}/ultrafox/${name}`);
    const page = await (await setup(signed).fetch(variant)).text();
    for (const file of [`${name}.tar`, `${name}.img`, "SHA256SUMS", "NOTICE.md", "R13-NOTICE.md", "sources.txt"]) {
      assert.match(files[file], /^[0-9a-f]{64}$/, file);
      assert.ok(page.includes(`${host}${folder}/${file}`), file);
      assert.equal((await setup(signed, files[file]).fetch(`${folder}/${file}`, { method: "HEAD" })).status, 200, file);
      assert.equal((await setup(signed, "ff".repeat(32)).fetch(`${folder}/${file}`, { method: "HEAD" })).status, 404, file);
    }
    assert.ok(!page.includes(`UltraFox-EvoX-${other}`), "cross-model UltraFox link on " + variant);
  }
});
