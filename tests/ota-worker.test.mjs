import test from "node:test";
import assert from "node:assert/strict";
import worker from "../ota/worker.mjs";

const host = "https://evolutionx.appaiproxy.com";
const filename = "EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const path = "/v12.5-20261226-p3s/" + filename;
const size = 3071936966;
const block = 8 * 1024 * 1024;
const entry = { filename, size, download: host + path, timestamp: 1798312240, version: "12.5",
  sha256: "ab".repeat(32), os_sdk_level: 37, os_patch_level: "2026-12-01",
  ota_property_files: "metadata:69:323", mirrors: ["https://downloads.sourceforge.net/project/evolutionx-p3s" + path] };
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
  const html = await (await request("/")).text();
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
    mirrors: [entry.mirrors[0].replace(path, new URL(download).pathname)] }], changelog: "Korea" };
  assert.deepEqual(await (await fixture().request("/builds/p3sks.json")).json(), { response: [] });
  const { request } = fixture(record, korea);
  assert.deepEqual((await (await request("/builds/p3sks.json")).json()).response, korea.response);
  assert.equal(await (await request("/changelogs/p3sks.txt")).text(), "Korea");
  assert.ok((await (await request("/p3sks")).text()).includes("SM-G998N"));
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
    filename: name, download: host + folder + name, mirrors: [sf + folder + name] };
}

const filesIn = page => new Set([...page.matchAll(/href="([^"]+(?:\.img|\.zip|\.tar|SHA256SUMS))"/g)].map(m => m[1]));

test("only the exact old international feed offers the verified manual release on the website", async () => {
  const { request } = fixture({ response: [old], changelog: "Old release" });
  const manual = release("p3s", "20261228");
  const folder = new URL(".", manual.mirrors[0]).href;
  const page = await (await request("/")).text();
  assert.deepEqual(filesIn(page), new Set([manual.mirrors[0], folder + "SHA256SUMS",
    folder + "recovery-vbmeta-odin.tar", folder + "recovery.img", folder + "vbmeta.img"]));
  assert.ok(page.includes("732eef56e3cc5ee171b6cf8f366cf50b4018ea4274bdc9bb3917cb764f4f0325"));
  assert.match(page, /datetime="2026-12-28"/);
  assert.match(page, /3\.07 GB/);
  assert.match(page, /Update manually once/);
  assert.ok(page.includes("adb sideload " + manual.filename));
  assert.ok(!page.includes(old.filename) && !page.includes("Old release"));
  assert.deepEqual(await (await request("/builds/p3s.json")).json(), { response: [old] });
  assert.equal(await (await request("/changelogs/p3s.txt")).text(), "Old release");
  assert.equal((await (await request("/api/v2/devices/p3s/builds")).json())[0].files[0].url, old.download);

  const current = release("p3s", "20270101");
  const next = fixture({ response: [current], changelog: "New release" });
  const updated = await (await next.request("/p3s/")).text();
  assert.ok(filesIn(updated).has(current.download) && filesIn(updated).has(current.mirrors[0]));
  assert.ok(updated.includes("New release"));
  assert.doesNotMatch(updated, /20261228|Update manually once/);
  assert.ok(!filesIn(await (await fixture(null).request("/")).text()).size);
});

test("model links, first installs, updates and checksums stay on the selected channel", async () => {
  const empty = await (await fixture().request("/p3sks")).text();
  assert.match(empty, /data-model="p3sks" aria-current="page"/);
  assert.match(empty, /No public release yet/);
  assert.match(empty, /Never install SM-G998B files on an SM-G998N/);
  assert.doesNotMatch(empty, /adb sideload|heimdall flash|Download ROM/);
  assert.equal(filesIn(empty).size, 0);
  const korean = release("p3sks", "20270101");
  const { request } = fixture(record, { response: [korean], changelog: "Korean release" });
  const page = await (await request("/p3sks/")).text();
  const files = filesIn(page);
  assert.equal(files.size, 6);
  assert.ok(files.has(korean.download) && files.has(korean.mirrors[0]));
  for (const url of files) assert.match(url, /\/p3sks\/v12\.5-20270101-p3sks\//);
  for (const expected of ["G998NKSSCHZA9", "G998NKOSCHZA5", "adb sideload " + korean.filename,
    "First install erases your data", "Auto Reboot", "heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot",
    "sha256sum -c --ignore-missing SHA256SUMS", "Get-FileHash", "Korean release"]) assert.ok(page.includes(expected), expected);
  assert.doesNotMatch(page, /G998BXXSJHZC2|20261228|Ultra Fox|INSTALL\.md/);
  assert.ok((await (await request("/p3s")).text()).includes("G998BXXSJHZC2"));
});

test("the release HTML escapes notes, serves first-party assets and supports HEAD", async () => {
  const { request } = fixture();
  for (const route of ["/", "/p3s", "/p3s/", "/p3sks", "/p3sks/"]) {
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
  const html = await (await request("/")).text();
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
    { ...old, mirrors: ["javascript:alert(1)"] }, { ...old, mirrors: release("p3sks", "20270101").mirrors },
    release("p3s", "20270229")]) {
    const { request } = fixture({ response: [bad] });
    const result = await request("/");
    assert.equal(result.status, 503);
    assert.equal(result.headers.get("Cache-Control"), "no-store");
    const html = await result.text();
    assert.match(html, /Downloads unavailable/);
    assert.equal(filesIn(html).size, 0);
    assert.equal((await request("/builds/p3s.json")).status, 503);
  }
  const env = { ROM: { async get() { throw new Error("internal bucket diagnostics"); } } };
  const result = await worker.fetch(new Request(host + "/p3sks"), env, {});
  assert.equal(result.status, 503);
  const page = await result.text();
  assert.match(page, /Try again/);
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
