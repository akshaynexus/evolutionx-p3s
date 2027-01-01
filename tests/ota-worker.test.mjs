import test from "node:test";
import assert from "node:assert/strict";
import worker from "../ota/worker.mjs";
import kernels from "../ota/kernelsu.json" with { type: "json" };
import experimental from "../ota/experimental.json" with { type: "json" };
import { createHash } from "node:crypto";

const host = "https://evolutionx.appaiproxy.com";
const filename = "EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const path = "/v12.5-20261226-p3s/" + filename;
const size = 3071936966;
const block = 8 * 1024 * 1024;
const entry = { filename, size, download: host + path, timestamp: 1798312240, version: "12.5",
  sha256: "ab".repeat(32), os_sdk_level: 37, os_patch_level: "2026-12-01",
  ota_property_files: "metadata:69:323", mirrors: ["https://downloads.sourceforge.net/project/evolutionx-p3s/p3s" + path] };
const record = { response: [entry], changelog: "p3s <script>alert(1)</script>" };

function fixture(current = record, korea = null) {
  const reads = [];
  const waiting = [];
  const ROM = {
    async head(key) {
      return [path.slice(1), korea?.response[0].download.slice(host.length + 1)].includes(key)
        ? { size, etag: "123", httpEtag: '"123"' } : null;
    },
    async get(key, options) {
      if (key === "builds/p3s.json") return current && { json: async () => current };
      if (key === "builds/p3sks.json") return korea && { json: async () => korea };
      assert.equal(key, path.slice(1));
      reads.push(options?.range);
      if (!options) return { body: "stream" };
      const { offset, length } = options.range;
      assert.ok(length <= block);
      return { body: new Uint8Array(length).fill(Math.floor(offset / block) % 256) };
    },
  };
  const request = (url, headers = {}, method = "GET") =>
    worker.fetch(new Request(host + url, { method, headers }), { ROM }, {
      waitUntil: promise => waiting.push(promise),
    });
  return { request, reads, waiting };
}

test("one release supplies the Evolution X and LineageOS views, page and notes", async () => {
  const { request } = fixture();
  const evo = await request("/builds/p3s.json");
  assert.equal(evo.status, 200);
  assert.equal(evo.headers.get("Cache-Control"), "no-store");
  assert.deepEqual(await evo.json(), { response: [entry] });
  const [lineage] = await (await request("/api/v2/devices/p3s/builds")).json();
  assert.equal(lineage.datetime, entry.timestamp);
  assert.equal(lineage.files[0].url, entry.download);
  assert.equal(lineage.files[0].sha256, entry.sha256);
  assert.equal(lineage.files[0].size, size);
  assert.equal(await (await request("/changelogs/p3s.txt")).text(), record.changelog);
  const html = await (await request("/archive/p3s")).text();
  assert.ok(html.includes(entry.download) && html.includes(entry.mirrors[0]));
  assert.ok(!html.includes("<script>"));
  const empty = fixture(null);
  assert.deepEqual(await (await empty.request("/builds/p3s.json")).json(), { response: [] });
  assert.deepEqual(await (await empty.request("/api/v2/devices/p3s/builds")).json(), []);
});

test("the Korean feed can be empty or published independently and fails closed on a mix-up", async () => {
  const koreanName = filename.replace("p3s", "p3sks");
  const download = host + "/p3sks/v12.5-20261226-p3sks/" + koreanName;
  const korea = { response: [{ ...entry, filename: koreanName, download,
    mirrors: [sf + new URL(download).pathname] }], changelog: "Korea" };
  assert.deepEqual(await (await fixture().request("/builds/p3sks.json")).json(), { response: [] });
  const { request } = fixture(record, korea);
  assert.deepEqual((await (await request("/builds/p3sks.json")).json()).response, korea.response);
  assert.equal(await (await request("/changelogs/p3sks.txt")).text(), "Korea");
  assert.ok((await (await request("/archive/p3sks")).text()).includes("SM-G998N"));
  const zip = await request(new URL(download).pathname, {}, "HEAD");
  assert.ok(zip.headers.get("Content-Disposition").includes(koreanName));
  assert.equal((await fixture(korea).request("/builds/p3s.json")).status, 503);
  assert.equal((await fixture(record, record).request("/builds/p3sks.json")).status, 503);
  assert.equal((await request("/p3sks" + path)).status, 404);
});

const sf = "https://downloads.sourceforge.net/project/evolutionx-p3s";
const old = { ...entry, device: "Galaxy S21 Ultra 5G (Exynos, SM-G998B)",
  sha256: "566d9a51ac47160010f144ed75d30577a2d3b2d6536272d0b35726f63540a578" };

function release(variant, stamp) {
  const name = `EvolutionX-17.0-${stamp}-${variant}-12.5-Unofficial.zip`;
  const folder = `/${variant}/v12.5-${stamp}-${variant}/`;
  return { ...entry, device: variant === "p3s" ? "SM-G998B" : "SM-G998N",
    sha256: stamp === "20261229" ? kernels[variant].rom : entry.sha256,
    filename: name, download: host + folder + name, mirrors: [sf + folder + name] };
}

// The opt-in section has its own folders and is checked separately below.
const experimentalSection = /<section class="panel testing" id="experimental"[\s\S]*?<\/section>/;
const filesIn = page => new Set([...page.replace(experimentalSection, "").matchAll(/href="([^"]+(?:\.img|\.zip|\.tar|SHA256SUMS))"/g)].map(m => m[1]));

test("old CDN paths stay valid and SourceForge links follow the archive move", async () => {
  const legacy = { ...old, mirrors: [sf + path] };
  const { request } = fixture({ response: [legacy], changelog: "Old release" });
  const folder = new URL(".", old.mirrors[0]).href;
  const page = await (await request("/archive/p3s")).text();
  assert.deepEqual(filesIn(page), new Set([old.download, old.mirrors[0], folder + "SHA256SUMS",
    folder + "recovery-vbmeta-odin.tar", folder + "recovery.img", folder + "vbmeta.img"]));
  assert.match(page, /datetime="2026-12-26"/);
  assert.match(page, /3\.07 GB/);
  assert.ok(page.includes("adb sideload " + old.filename));
  assert.ok(page.includes("Old release") && !page.includes("20261228"));
  assert.deepEqual(await (await request("/builds/p3s.json")).json(), { response: [old] });
  assert.equal(await (await request("/changelogs/p3s.txt")).text(), "Old release");
  assert.equal((await (await request("/api/v2/devices/p3s/builds")).json())[0].files[0].url, old.download);

  const current = release("p3s", "20270101");
  const next = fixture({ response: [current], changelog: "New release" });
  const updated = await (await next.request("/archive/p3s/")).text();
  assert.ok(filesIn(updated).has(current.download) && filesIn(updated).has(current.mirrors[0]));
  assert.ok(updated.includes("New release"));
  assert.doesNotMatch(updated, /20261228|Follow these steps once/);
  assert.ok(!filesIn(await (await fixture(null).request("/archive/p3s")).text()).size);
});

test("model links, first installs, updates and checksums stay on the selected channel", async () => {
  const empty = await (await fixture().request("/archive/p3sks")).text();
  assert.match(empty, /data-model="p3sks" aria-current="page"/);
  assert.match(empty, /No public release yet/);
  assert.match(empty, /class="unofficial">Unofficial<\/span> Evolution X/);
  assert.match(empty, /Never install SM-G998B files on an SM-G998N/);
  assert.doesNotMatch(empty, /adb sideload|heimdall flash|Download ROM/);
  assert.equal(filesIn(empty).size, 0);
  const korean = release("p3sks", "20270101");
  const { request } = fixture(record, { response: [korean], changelog: "Korean release" });
  const page = await (await request("/archive/p3sks/")).text();
  const files = filesIn(page);
  assert.equal(files.size, 6);
  assert.ok(files.has(korean.download) && files.has(korean.mirrors[0]));
  for (const url of files) assert.match(url, /\/p3sks\/v12\.5-20270101-p3sks\//);
  for (const expected of ["G998NKSSCHZA9", "G998NKOSCHZA5", "adb sideload " + korean.filename,
    "First install erases your data", "Auto Reboot", "heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot",
    "sha256sum -c --ignore-missing SHA256SUMS", "Get-FileHash", "Korean release"]) assert.ok(page.includes(expected), expected);
  assert.doesNotMatch(page, /G998BXXSJHZC2|20261228|Ultra Fox|INSTALL\.md/);
  assert.ok((await (await request("/archive/p3s")).text()).includes("G998BXXSJHZC2"));
});

test("CDN-only pages offer complete model-specific files without unverified mirrors", async () => {
  for (const variant of ["p3s", "p3sks"]) {
    const current = { ...release(variant, "20261229"), mirrors: [] };
    const feed = { response: [current] };
    const { request } = variant === "p3s" ? fixture(feed) : fixture(null, feed);
    const html = await (await request("/archive/" + variant)).text();
    const base = new URL(".", current.download).href;
    assert.doesNotMatch(html, /sourceforge/i);
    assert.deepEqual(filesIn(html), new Set([current.download, base + "SHA256SUMS",
      base + "recovery.img", base + "vbmeta.img", base + "recovery-vbmeta-odin.tar",
      base + "boot.img", base + "dtbo.img", base + "vendor_boot.img",
      ...Object.keys(kernels[variant].files).filter(name => name !== "README.txt")
        .map(name => base + "kernelsu-next/" + name)]));
    assert.ok(html.includes('href="' + base + variant + '.json"'));
    for (const text of ["Boot & partition images", "Magisk", "KernelSU", "5.4.305",
      "Unsupported", "untested", "patch", "unlocked", "no standard fastboot", "Full changelog",
      "topjohnwu/Magisk/releases/tag/v31.1", "KernelSU-Next/KernelSU-Next/releases/tag/v3.4.2",
      "requires a full wipe", "build and rollback guide", "community.e.foundation", "BOOT", "33355"]) {
      assert.ok(html.toLowerCase().includes(text.toLowerCase()), text);
    }
    assert.doesNotMatch(html, /fastboot flash|\binit_boot\.img\b/);
    assert.deepEqual(await (await request("/builds/" + variant + ".json")).json(), feed);
  }
});

test("verified mirrors retain CDN images and the changelog summary escapes text", async () => {
  for (const variant of ["p3s", "p3sks"]) {
    const current = { ...release(variant, "20261229"), cdn_files: true };
    const feed = { response: [current], changelog: "Release\n• Fixed <b>watts</b>\n• Camera & calls\n• Three\n• Four" };
    const { request } = variant === "p3s" ? fixture(feed) : fixture(null, feed);
    const html = await (await request("/archive/" + variant)).text();
    const base = new URL(".", current.download).href;
    assert.ok(filesIn(html).has(current.mirrors[0]));
    assert.ok(filesIn(html).has(base + "boot.img"));
    assert.ok(html.includes("Public test keys"));
    assert.doesNotMatch(html, /alpha|first boot (?:is )?unconfirmed|phone test(?:s|ing) pending/i);
    assert.match(html, /href="#testing".*Testing status/);
    assert.match(html, /Reported working[\s\S]+Known issues[\s\S]+Needs testing/);
    assert.match(html, /108 MP/);
    if (variant === "p3sks") {
      assert.match(html, /Korean Beta · Boot confirmed/);
      assert.match(html, /WQHD\+.*FHD\+.*one corner/);
      assert.match(html, /TWRP.*worked well/);
      assert.match(html, /Fingerprint setup, camera, mobile data, Wi-Fi, Bluetooth, hotspot sharing, sound and haptics/);
      assert.match(html, /FloppyKernel 2\.0 \(Linux 5\.10\).*post-90884843.*fingerprint and USB OTG/);
      assert.doesNotMatch(html, /earlier international builds/);
    } else {
      assert.match(html, /earlier international builds/);
      assert.match(html, /LTE, LTE\+, 5G.*hotspot sharing.*Bluetooth pairing/);
      assert.match(html, /Joining another phone’s hotspot.*WPA3/);
      assert.match(html, /Android Auto.*car display/);
      assert.doesNotMatch(html, /Korean Beta|post-90884843|resolution-warning|FloppyKernel 2\.0/);
    }
    assert.ok(html.includes("check_boot.py " + variant + " boot.img --patched magisk-patched.img --odin"));
    assert.ok(html.includes("tar.exe -tf " + variant + "-20261229-magisk-boot.tar"));
    assert.ok(html.includes("heimdall flash --resume --BOOT magisk-patched.img --no-reboot"));
    assert.ok(html.includes("tools/kernelsu-next/package.py " + variant + ' "$HOME/Downloads/' + current.filename));
    assert.ok(html.includes("/docs/KERNELSU.md") && html.includes("kernel out/ksu-kernel"));
    const model = variant === "p3s" ? "SM-G998B" : "SM-G998N";
    assert.ok(html.includes("adb sideload " + model + "-20261229-KernelSU-Next.zip"));
    assert.ok(html.includes("adb sideload " + model + "-20261229-restore-boot.zip"));
    assert.ok(html.includes(model + "-20261229-KernelSU-Next-boot.tar"));
    assert.ok(html.includes("https://sourceforge.net/projects/evolutionx-p3s/files/" + kernels[variant].folder + "/"));
    assert.doesNotMatch(html, /scripts\/build.sh all|Build a private ROM|SM-G998B \/ DS-20261229/);
    assert.ok(!html.includes((model === "SM-G998B" ? "SM-G998N" : "SM-G998B") + "-20261229-"));
    assert.ok(filesIn(html).has(base + "recovery-vbmeta-odin.tar"));
    assert.ok(html.includes("https://sourceforge.net/projects/evolutionx-p3s/files/" + variant + "/v12.5-20261229-" + variant + '/"'));
    assert.match(html, /What changed[\s\S]+Fixed &lt;b&gt;watts&lt;\/b&gt;[\s\S]+Camera &amp; calls/);
    assert.doesNotMatch(html, /<b>watts|<li>Four/);
  }
});

test("phone reports never carry over to a different ZIP or a new build", async () => {
  for (const variant of ["p3s", "p3sks"]) {
    for (const stamp of ["20261229", "20270101"]) {
      const other = { ...release(variant, stamp), cdn_files: true, sha256: "cd".repeat(32) };
      const feed = { response: [other] };
      const { request } = variant === "p3s" ? fixture(feed) : fixture(null, feed);
      const html = await (await request("/archive/" + variant)).text();
      assert.ok(html.includes(other.download));
      assert.doesNotMatch(html, /Boot confirmed|Korean Beta|id="testing"|post-90884843|earlier international builds/);
    }
  }
});

test("optional BOOT files need their exact route, metadata and matching ROM, never an OTA", async () => {
  for (const [variant, record] of Object.entries(kernels)) {
    const model = variant === "p3s" ? "SM-G998B" : "SM-G998N";
    const sums = Object.entries(record.files).filter(([name]) => name !== "SHA256SUMS")
      .map(([name, sha]) => sha + "  " + name + "\n").join("");
    assert.equal(createHash("sha256").update(sums).digest("hex"), record.files.SHA256SUMS);
    assert.equal(Object.keys(record.files).length, 7);
    const route = (key, sha) => worker.fetch(new Request(host + "/" + key, { method: "HEAD" }), {
      ROM: { head: async () => ({ customMetadata: { sha256: sha }, size: 123, httpEtag: '"x"' }) }
    }, {});
    for (const [file, digest] of Object.entries(record.files)) {
      const key = record.folder + "/" + file;
      const headers = await route(key, digest);
      assert.equal(headers.status, 200);
      assert.equal(headers.headers.get("content-disposition"), 'attachment; filename="' + file + '"');
      assert.equal((await route(key, "b".repeat(64))).status, 404);
      if (file.startsWith("SM-")) {
        assert.ok(file.startsWith(model + "-20261229-"));
        assert.equal((await route(key.replace(model, model === "SM-G998B" ? "SM-G998N" : "SM-G998B"), digest)).status, 404);
      }
    }
    for (const name of ["boot.img", "kernel", "private.key", "other.zip", "constructor"]) {
      assert.equal((await route(record.folder + "/" + name, "x")).status, 404);
    }
    const rom = { ...release(variant, "20261229"), cdn_files: true };
    const feed = { response: [rom] };
    const { request } = variant === "p3s" ? fixture(feed) : fixture(null, feed);
    for (const url of ["/builds/" + variant + ".json", "/api/v2/devices/" + variant + "/builds"]) {
      const data = await (await request(url)).text();
      assert.ok(data.includes(rom.download));
      assert.doesNotMatch(data, /kernelsu|restore-boot/i);
    }
    rom.sha256 = "f".repeat(64);
    assert.doesNotMatch(await (await request("/archive/" + variant)).text(), /KernelSU-Next\.zip|id="nav-root"/);
  }
});

test("only release files from matching model directories can be served", async () => {
  const reads = [];
  const ROM = {
    async head(key) {
      reads.push(key);
      return { size: 9, httpEtag: '"release"' };
    },
    async get(key, options) {
      return { body: options ? "123" : "123456789" };
    },
  };
  const get = (path, init) => worker.fetch(new Request(host + path, init), { ROM }, {});
  for (const v of ["p3s", "p3sks"]) {
    const dir = `/${v}/v12.5-20261229-${v}/`;
    for (const name of ["boot.img", "dtbo.img", "vendor_boot.img", "recovery.img", "vbmeta.img",
      "recovery-vbmeta-odin.tar", "SHA256SUMS", v + ".json"]) {
      const reply = await get(dir + name);
      assert.equal(reply.status, 200);
      assert.equal(reads.at(-1), dir.slice(1) + name);
      assert.equal(reply.headers.get("Content-Disposition"), `attachment; filename="${name}"`);
      assert.equal(reply.headers.get("X-Content-Type-Options"), "nosniff");
      assert.equal(await reply.text(), "123456789");
    }
    const head = await get(dir + "recovery.img", { method: "HEAD" });
    assert.equal(head.headers.get("Content-Length"), "9");
    const part = await get(dir + "vbmeta.img", { headers: { Range: "bytes=0-2" } });
    assert.equal(part.status, 206);
    assert.equal(part.headers.get("Content-Range"), "bytes 0-2/9");
    assert.equal(await part.text(), "123");
  }
  const count = reads.length;
  for (const bad of ["/p3s/v12.5-20261229-p3sks/recovery.img", "/p3sks/v12.5-20261229-p3s/boot.img",
    "/p3s/v12.5-20261229-p3s/p3sks.json", "/p3s/v12.5-20261229-p3s/private.pem",
    "/p3s/v12.5-20261229-p3s/credentials.json", "/p3s/v12.5-20261229-p3s/UltraFox.img"]) {
    assert.equal((await get(bad)).status, 404);
  }
  assert.equal(reads.length, count);
});

test("December 29 labels both unofficial builds and selects a model-appropriate guide", async () => {
  const records = ["p3s", "p3sks"].map(v => ({ response: [release(v, "20261229")] }));
  const { request } = fixture(...records);
  for (const [model, record, method] of [["p3s", records[0], "update"], ["p3sks", records[1], "install"]]) {
    const result = await request("/archive/" + model);
    assert.equal(result.status, 200);
    const html = await result.text();
    assert.match(html, /<h3>Unofficial Evolution X 12\.5<\/h3>/);
    assert.match(html, /<meta name="robots" content="noindex">/);
    assert.match(html, /Archived release/);
    assert.match(html, /Download archived ROM/);
    assert.ok(html.includes(`href="/${model}">get the latest privately signed ROM</a>`));
    for (const v of ["p3s", "p3sks"]) assert.ok(html.includes(`href="/archive/${v}" data-model="${v}"`));
    assert.ok(html.includes('value="' + method + '" checked'));
    assert.ok(filesIn(html).has(record.response[0].download));
    assert.ok(html.includes("adb sideload " + record.response[0].filename));
    assert.equal(html.includes("On the Dec 24 or 26 build?"), model === "p3s");
    assert.equal(html.includes("first public Korean release"), model === "p3sks");
    assert.ok([...filesIn(html)].every(url => url.includes("/" + model + "/v12.5-20261229-" + model + "/")));
  }
});

test("the release HTML escapes notes, serves first-party assets and supports HEAD", async () => {
  const { request } = fixture();
  for (const route of ["/", "/p3s", "/p3s/", "/p3sks", "/p3sks/", "/archive/p3s", "/archive/p3sks/"]) {
    const head = await request(route, {}, "HEAD");
    assert.equal(head.status, 200);
    assert.equal(head.body, null);
    assert.equal(head.headers.get("Content-Type"), "text/html; charset=utf-8");
    assert.equal(head.headers.get("Cache-Control"), "no-store");
    assert.equal(head.headers.get("X-Content-Type-Options"), "nosniff");
    const csp = head.headers.get("Content-Security-Policy");
    assert.match(csp, /script-src 'self'/);
    assert.doesNotMatch(csp, /unsafe-inline/);
  }
  const html = await (await request("/archive/p3s")).text();
  assert.match(html, /<title>Unofficial Evolution X · Galaxy S21 Ultra · SM-G998B · Archive<\/title>/);
  assert.match(html, /class="unofficial">Unofficial<\/span> Evolution X/);
  assert.match(html, /<h3>Unofficial Evolution X 12\.5<\/h3>/);
  assert.match(html, /property="og:title" content="Unofficial Evolution X/);
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.doesNotMatch(html, /<style>|<script>|<iframe| onload=/i);
  for (const asset of ["evolution.svg", "galaxy.svg", "google-sans-flex-latin.woff2", "downloads.js", "downloads.css"]) {
    assert.ok(html.includes("/assets/" + asset));
  }
  assert.equal((await request("/p3s", {}, "POST")).status, 405);
});

test("unreadable, invalid and mixed feeds never produce installation links", async () => {
  for (const bad of [null, { ...old, filename: "other.zip" }, { ...old, device: "SM-G998N" },
    { ...old, device: "SM-G998U" }, { ...old, download: old.download + "?model=p3sks" },
    { ...old, download: old.download.replace(host, "https://example.org") },
    { ...old, download: "invalid" }, { ...old, size: 0 }, { ...old, timestamp: 0 },
    { ...old, version: "12.5<script>" }, { ...old, sha256: "0".repeat(63) + '"' },
    { ...old, cdn_files: "true" }, { ...old, cdn_files: true },
    { ...old, mirrors: ["javascript:alert(1)"] }, { ...old, mirrors: release("p3sks", "20270101").mirrors },
    release("p3s", "20270229")]) {
    const { request } = fixture({ response: [bad] });
    const result = await request("/archive/p3s");
    assert.equal(result.status, 503);
    assert.equal(result.headers.get("Cache-Control"), "no-store");
    const html = await result.text();
    assert.match(html, /Downloads unavailable/);
    assert.equal(filesIn(html).size, 0);
    assert.equal((await request("/builds/p3s.json")).status, 503);
  }
  const env = { ROM: { async get() { throw new Error("internal bucket diagnostics"); } } };
  const result = await worker.fetch(new Request(host + "/archive/p3sks"), env, {});
  assert.equal(result.status, 503);
  const page = await result.text();
  assert.match(page, /Try again/);
  assert.ok(page.includes('class="retry" href="/archive/p3sks"'));
  assert.equal((await worker.fetch(new Request(host + "/p3sks"), env, {})).status, 200);
  assert.doesNotMatch(page, /internal bucket diagnostics|\.zip/);
  assert.equal((await worker.fetch(new Request(host + "/builds/p3sks.json"), env, {})).body, null);
});

test("reject writes, arbitrary objects, wrong builds and devices", async () => {
  const { request } = fixture();
  assert.equal((await request(path, {}, "PUT")).status, 405);
  for (const invalid of ["/private.txt", "/builds/o1s.json", "/cnb-q2" + path,
    path.replace("20261226", "20261224"), path + ".part00", path.replaceAll("12.5", "12.6")]) {
    assert.equal((await request(invalid)).status, 404);
  }
});

test("a single file supports HEAD, full GET, resume and ranges beyond 2 GiB", async () => {
  const { request, reads } = fixture();
  const head = await request(path, {}, "HEAD");
  assert.equal(head.headers.get("Content-Length"), String(size));
  assert.equal(head.headers.get("Accept-Ranges"), "bytes");
  assert.equal(head.body, null);
  assert.equal(reads.length, 0);
  for (const [range, offset, length] of [
    ["0-4095", 0, 4096], ["2147483648-2147483648", 2147483648, 1],
    ["-4096", size - 4096, 4096], ["3071936950-", size - 16, 16],
    ["3071936950-9999999999", size - 16, 16],
  ]) {
    const result = await request(path, { Range: "bytes=" + range });
    assert.equal(result.status, 206);
    assert.deepEqual(reads.at(-1), { offset, length });
    assert.equal(result.headers.get("Content-Range"), "bytes " + offset + "-" + (offset + length - 1) + "/" + size);
    assert.equal((await result.arrayBuffer()).byteLength, length);
  }
  for (const range of ["-0", "-", "12-9", "0-9,15-19", size + "-", "abc"]) {
    const result = await request(path, { Range: "bytes=" + range });
    assert.equal(result.status, 416);
    assert.equal(result.headers.get("Content-Range"), "bytes */" + size);
  }
  assert.equal((await request(path, { "If-None-Match": '"123"' })).status, 304);
  for (const headers of [{}, { "If-Range": '"old"', Range: "bytes=0-42" }]) {
    const response = await request(path, headers);
    assert.equal(response.status, 200);
    assert.equal(await response.text(), "stream");
    assert.equal(reads.at(-1), undefined);
  }
});

test("only aligned blocks share the cache, each offset has its own key", async t => {
  const blocks = new Map();
  const { request, reads, waiting } = fixture();
  globalThis.caches = { default: {
    async match(key) { return blocks.get(key)?.clone(); },
    async put(key, value) {
      assert.equal(value.status, 200);
      blocks.set(key, value);
    },
  } };
  t.after(() => { delete globalThis.caches; });
  for (const [index, state] of [[1, "MISS"], [0, "MISS"], [1, "HIT"], [Math.floor(size / block), "MISS"]]) {
    const start = index * block;
    const end = Math.min(size, start + block) - 1;
    const res = await request(path, { Range: "bytes=" + start + "-" + end });
    assert.equal(res.status, 206);
    assert.equal(res.headers.get("X-OTA-Cache"), state);
    assert.equal(new Uint8Array(await res.arrayBuffer())[0], index % 256);
    await Promise.all(waiting);
  }
  await request(path, { Range: "bytes=0-42" });
  assert.equal(reads.length, 4);
  assert.equal(blocks.size, 3);
});

test("the experimental channel is opt-in, model-specific and never changes the stable feed", async () => {
  for (const [variant, record] of Object.entries(experimental)) {
    const bucket = { get: async () => { throw new Error("the experimental feed must not read R2"); } };
    const feed = await worker.fetch(new Request(host + "/experimental/" + variant + ".json"), { ROM: bucket }, {});
    assert.equal(feed.status, 200);
    const [entry] = (await feed.json()).response;
    assert.deepEqual(entry, record.ota);
    // The exact name and path the installed Updater accepts.
    const day = entry.filename.split("-")[2];
    assert.equal(entry.download, `${host}/${variant}/v12.5-${day}-${variant}/EvolutionX-17.0-${day}-${variant}-12.5-Unofficial.zip`);
    assert.ok(!Object.values(experimental).some(r => r !== record && r.ota.sha256 === entry.sha256));

    const files = { ...record.files, [entry.download.slice(host.length + 1)]: null };
    for (const [name, sha] of Object.entries(files)) {
      const key = sha ? record.folder + "/" + name : name;
      const ROM = { head: async asked => asked === key
        ? { size: 4, httpEtag: '"x"', etag: "x", customMetadata: { sha256: sha } } : null };
      const head = await worker.fetch(new Request(host + "/" + key, { method: "HEAD" }), { ROM }, {});
      assert.equal(head.status, 200);
      assert.match(head.headers.get("Content-Disposition"), sha ? new RegExp(name) : /filename="Experimental-/);
      if (sha) {
        const wrong = { head: async () => ({ size: 4, httpEtag: '"x"', customMetadata: { sha256: "0".repeat(64) } }) };
        assert.equal((await worker.fetch(new Request(host + "/" + key, { method: "HEAD" }), { ROM: wrong }, {})).status, 404);
      }
    }
  }
  assert.equal((await worker.fetch(new Request(host + "/experimental/p3q.json"), {}, {})).status, 404);

  // The page offers it only beside the exact ROM the package was built for.
  for (const [variant, record] of Object.entries(experimental)) {
    const day = "20261229", name = `EvolutionX-17.0-${day}-${variant}-12.5-Unofficial.zip`;
    const stable = { ...record.ota, filename: name, sha256: record.base,
      download: `${host}/${variant}/v12.5-${day}-${variant}/${name}` };
    for (const sha256 of [record.base, "0".repeat(64)]) {
      const ROM = { get: async () => ({ json: async () => ({ response: [{ ...stable, sha256 }], changelog: day }) }) };
      const page = await (await worker.fetch(new Request(host + "/archive/" + variant), { ROM }, { waitUntil() {} })).text();
      const section = page.match(experimentalSection)?.[0];
      assert.equal(Boolean(section), sha256 === record.base);
      if (section) {
        assert.match(section, /Never tested on a phone/);
        for (const [, url] of section.matchAll(/href="(\/[^"]+\.zip|\/[^"]+SHA256SUMS)"/g)) {
          assert.ok(url.startsWith("/" + record.folder + "/"));
        }
      }
    }
  }
});
