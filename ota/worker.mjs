import { downloadPage, MODELS, releaseDate, SOURCEFORGE } from "./downloads.mjs";
import experimental from "./experimental.json" with { type: "json" };
import kernels from "./kernelsu.json" with { type: "json" };
import { count, countFile, statistics } from "./statistics.mjs";

// Optional BOOT files are explicitly pinned. They never enter either OTA API.
const optional = new Map([...Object.values(kernels), ...Object.values(experimental)]
  .flatMap(({ folder, files }) => Object.entries(files).map(([name, sha]) => [folder + "/" + name, sha])));

// Experimental ROM ZIPs must keep the name the installed Updater accepts.
// Browsers save them under a name that says what they are.
const saved = new Map(Object.values(experimental)
  .map(({ ota, saved }) => [ota.download.slice("https://evolutionx.appaiproxy.com/".length), saved]));

// Only explicitly named release files can be read from the private bucket.
const ZIP = /^(p3s|p3sks)\/v12\.5-(\d{8})-\1\/EvolutionX-17\.0-\2-\1-12\.5-Unofficial\.zip$/;
const RELEASE_FILE = /^(p3s|p3sks)\/v12\.5-\d{8}-\1\/(?:SHA256SUMS|\1\.json|recovery-vbmeta-odin\.tar|(?:boot|dtbo|recovery|vbmeta|vendor_boot)\.img)$/;
const LEGACY = "v12.5-20261226-p3s/EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const ORIGIN = "https://evolutionx.appaiproxy.com/";
const BLOCK = 8 * 1024 * 1024; // ParallelDownloadClient.BLOCK

function lineage(entry) {
  const { timestamp, version, filename, os_patch_level, os_sdk_level,
    ota_property_files, sha256, size, download } = entry;
  return { datetime: timestamp, type: "unofficial", version,
    files: [{ filename, os_patch_level, os_sdk_level, ota_property_files,
      sha256, size, url: download }] };
}

function validEntry(entry, variant) {
  if (typeof entry?.download !== "string" || !entry.download.startsWith(ORIGIN)) return false;
  const key = entry.download.slice(ORIGIN.length);
  if (!(ZIP.exec(key)?.[1] === variant || (variant === "p3s" && key === LEGACY))
      || entry.filename !== key.split("/").at(-1)) return false;

  const date = releaseDate(entry.filename);
  const parsed = new Date(date + "T00:00:00Z");
  const device = entry.device ?? "";
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().startsWith(date)
    && entry.version === "12.5"
    && Number.isSafeInteger(entry.size) && entry.size > 0
    && Number.isSafeInteger(entry.timestamp) && entry.timestamp > 0
    && typeof entry.sha256 === "string" && /^[0-9a-f]{64}$/.test(entry.sha256)
    && typeof device === "string"
    && (device.match(/SM-[A-Z0-9]+/gi) ?? []).every(id => id === MODELS[variant].model)
    && (entry.cdn_files === undefined || (typeof entry.cdn_files === "boolean" && key !== LEGACY))
    && (entry.mirrors === undefined || (Array.isArray(entry.mirrors)
      && entry.mirrors.every(url => url === SOURCEFORGE + key
        || (key === LEGACY && url === SOURCEFORGE + "p3s/" + key))));
}

function rangeFor(value, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(value);
  if (!match || (!match[1] && !match[2])) return null;
  const offset = match[1] ? Number(match[1]) : Math.max(0, size - Number(match[2]));
  const end = match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
  if (offset > end) return null;
  return { offset, length: end - offset + 1 };
}

async function download(request, bucket, ctx, key) {
  const meta = await bucket.head(key);
  if (!meta || (optional.has(key) && meta.customMetadata?.sha256 !== optional.get(key))) {
    return new Response(null, { status: 404 });
  }
  const headers = new Headers({
    "Content-Type": key.endsWith(".zip") ? "application/zip"
      : key.endsWith(".tar") ? "application/x-tar"
      : key.endsWith(".json") ? "application/json"
      : key.endsWith("/SHA256SUMS") || key.endsWith("/README.txt")
        ? "text/plain; charset=utf-8" : "application/octet-stream",
    "X-Content-Type-Options": "nosniff",
    "Content-Disposition": `attachment; filename="${saved.get(key) ?? key.split("/").at(-1)}"`,
    "Accept-Ranges": "bytes",
    "Cache-Control": "public, max-age=31536000, immutable, no-transform",
    "ETag": meta.httpEtag,
    "Content-Length": String(meta.size),
  });
  if (request.headers.get("If-None-Match") === meta.httpEtag) {
    return new Response(null, { status: 304, headers });
  }
  if (request.method === "HEAD") return new Response(null, { headers });
  const ifRange = request.headers.get("If-Range");
  if (!request.headers.has("Range") || (ifRange && ifRange !== meta.httpEtag)) {
    const object = await bucket.get(key);
    return new Response(object.body, { headers });
  }
  const range = rangeFor(request.headers.get("Range"), meta.size);
  if (!range) {
    return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${meta.size}` } });
  }
  const { offset, length } = range;
  headers.set("Content-Range", `bytes ${offset}-${offset + length - 1}/${meta.size}`);
  headers.set("Content-Length", String(length));

  // Cloudflare cannot cache 206s or the whole 3 GB file on Free. Cache only
  // aligned, bounded 200 responses internally and reconstruct the public 206.
  const cacheable = offset % BLOCK === 0 && length === Math.min(BLOCK, meta.size - offset);
  const cache = cacheable && globalThis.caches?.default;
  const cacheKey = new URL(request.url);
  cacheKey.search = `?block=${offset}&etag=${encodeURIComponent(meta.etag)}`;
  let chunk = cache && await cache.match(cacheKey.href).catch(() => null);
  if (cache) headers.set("X-OTA-Cache", chunk ? "HIT" : "MISS");
  if (!chunk) {
    const object = await bucket.get(key, { range });
    chunk = new Response(object.body, {
      headers: { "Content-Length": String(length), "Cache-Control": "public, max-age=86400" },
    });
    if (cache) ctx.waitUntil(cache.put(cacheKey.href, chunk.clone()).catch(() => {}));
  }
  return new Response(chunk.body, { status: 206, headers });
}

export default {
  async fetch(request, env, ctx) {
    const key = new URL(request.url).pathname.slice(1);
    if (key === "api/statistics") return statistics(request, env);
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    if (key === LEGACY || ZIP.test(key) || RELEASE_FILE.test(key) || optional.has(key)) {
      const response = await download(request, env.ROM, ctx, key);
      if (request.method === "GET") countFile(env, ctx, key, response);
      return response;
    }
    // Opt-in feed for 5.10 testers. It ships with the Worker and never reads or
    // writes builds/, so installed phones keep seeing only the stable channel.
    const testing = Object.keys(MODELS).find(v => key === "experimental/" + v + ".json");
    if (testing) {
      const entry = experimental[testing]?.ota;
      const response = entry && validEntry(entry, testing) ? [entry] : [];
      if (request.method === "GET") count(env, ctx, testing, "update");
      return new Response(request.method === "HEAD" ? null : JSON.stringify({ response }), { headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      } });
    }
    const variant = Object.keys(MODELS).find(v => [
      v, v + "/", "builds/" + v + ".json", "changelogs/" + v + ".txt", "api/v2/devices/" + v + "/builds",
    ].includes(key) || (key === "" && v === "p3s"));
    if (!variant) return new Response(null, { status: 404 });

    const isPage = !key || key === variant || key === variant + "/";
    let response, changelog;
    let status = 200;
    try {
      const object = await env.ROM.get(`builds/${variant}.json`);
      ({ response, changelog = "" } = object ? await object.json() : { response: [] });
      // Both products report p3s to Android. Reject crossed or incomplete records.
      if (!Array.isArray(response) || !response.every(entry => validEntry(entry, variant))
          || typeof changelog !== "string") throw new Error("Invalid release record");
      // Only the old R2 object keeps its original root path. The SourceForge
      // archives now live under the same model folders as current builds.
      response = response.map(entry => entry.download === ORIGIN + LEGACY && entry.mirrors?.length
        ? { ...entry, mirrors: [SOURCEFORGE + "p3s/" + LEGACY] } : entry);
    } catch {
      if (!isPage) return new Response(null, { status: 503, headers: { "Cache-Control": "no-store" } });
      status = 503;
      response = [];
      changelog = "";
    }
    let type = "application/json";
    let body;
    if (key.startsWith("builds/")) body = JSON.stringify({ response });
    if (key.startsWith("api/")) body = JSON.stringify(response.map(lineage));
    if (key.startsWith("changelogs/")) {
      type = "text/plain";
      body = changelog;
    }
    if (isPage) {
      type = "text/html";
      body = downloadPage(variant, response[0], changelog, status);
    }
    if (status === 200 && request.method === "GET" && (isPage || type === "application/json")) {
      count(env, ctx, variant, isPage ? "page" : "update");
    }
    return new Response(request.method === "HEAD" ? null : body, { status, headers: {
      "Content-Type": type + "; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
    } });
  },
};
