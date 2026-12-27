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
  ota_property_files: "metadata:69:323", mirrors: ["https://downloads.sourceforge.net/" + filename] };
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
  const korea = { response: [{ ...entry, filename: koreanName, download }], changelog: "Korea" };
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
