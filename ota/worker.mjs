import { downloadPage, MODELS, releaseDate, SOURCEFORGE } from "./downloads.mjs";
import experimental from "./experimental.json" with { type: "json" };
import kernels from "./kernelsu.json" with { type: "json" };
import signed from "./signed.json" with { type: "json" };
import signedKernels from "./kernelsu-signed.json" with { type: "json" };
import signedKernels510 from "./kernelsu-510-signed.json" with { type: "json" };
import ultrafox from "./ultrafox.json" with { type: "json" };
import deviceStatus from "./status.json" with { type: "json" };
import { count, countFile, statistics } from "./statistics.mjs";
import { handleAdminLogGet, handleAdminReports, handlePasteGet, handlePastePost, handleReportPost } from "./reports.mjs";

// Optional BOOT/recovery files are explicitly pinned. They never enter either OTA API.
const optional = new Map([
  ...Object.values(kernels),
  ...Object.values(signedKernels),
  ...Object.values(signedKernels510),
  ...Object.values(experimental),
  ...Object.values(ultrafox),
].flatMap(({ folder, files }) => Object.entries(files).map(([name, sha]) => [folder + "/" + name, sha])));

// Experimental ROM ZIPs must keep the name the installed Updater accepts.
// Browsers save them under a name that says what they are.
const saved = new Map(Object.values(experimental)
  .map(({ ota, saved }) => [ota.download.slice("https://evolutionx.appaiproxy.com/".length), saved]));

// Only explicitly named release files can be read from the private bucket.
const ZIP = /^(p3s|p3sks)\/v12\.5-(\d{8})-\1\/EvolutionX-17\.0-\2-\1-12\.5-Unofficial\.zip$/;
const RELEASE_FILE = /^(p3s|p3sks)\/v12\.5-\d{8}-\1\/(?:SHA256SUMS|\1\.json|recovery-vbmeta-odin\.tar|(?:boot|dtbo|recovery|vbmeta|vendor_boot)\.img)$/;
const SIGNED_FILE = /^signed\/(p3s|p3sks)\/v12\.5-(\d{8})-\1\/(?:EvolutionX-17\.0-\2-\1-12\.5-Unofficial\.zip|SHA256SUMS|\1\.json|recovery-vbmeta-odin\.tar|(?:boot|dtbo|recovery|vbmeta|vendor_boot)\.img|(?:Alpha-FloppyKernel-5\.10-for-|Alpha-FloppyKernel-5\.10-|Restore-Kernel-5\.4-)(SM-G998[BN])-(?:for-)?\2\.zip|kernelsu-next(?:-510)?(?:-r\d+)?\/(?:README\.txt|SHA256SUMS|debloat-module\.zip|install-kernelsu(?:-510)?\.(?:sh|ps1)|KernelSU_Next_v3\.5\.0-spoofed_33808-release\.apk|(SM-G998[BN])-\2-(?:KernelSU-Next(?:-boot\.(?:tar|img)|\.zip)|restore-boot\.(?:tar|zip)|Floppy510-(?:KernelSU-Next|restore-54)\.zip)))$/;
const LEGACY = "v12.5-20261226-p3s/EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const ORIGIN = "https://evolutionx.appaiproxy.com/";
const BLOCK = 8 * 1024 * 1024; // ParallelDownloadClient.BLOCK

// A bad or incomplete catalog must never fall back to the public-key feed.
// Pin the exact signed objects, including the ROM itself, before routing them.
export function signedReleases(catalog) {
  const releases = new Map();
  for (const [variant, { model }] of Object.entries(MODELS)) {
    const { ota, files, changelog } = catalog?.[variant] ?? {};
    if (typeof ota?.download !== "string" || !ota.download.startsWith(ORIGIN + "signed/")
        || !files || !changelog) continue;
    const path = ota.download.slice((ORIGIN + "signed/").length);
    const match = ZIP.exec(path);
    if (match?.[1] !== variant || !validEntry({ ...ota, download: ORIGIN + path }, variant)
        || !ota.device?.includes(model) || ota.os_sdk_level !== 37 || ota.mirrors?.length !== 0
        || files[ota.filename] !== ota.sha256 || typeof changelog !== "string") continue;
    const day = match[2];
    const kernel = `Alpha-FloppyKernel-5.10-${model}-for-${day}.zip`;
    const restore = `Restore-Kernel-5.4-${model}-${day}.zip`;
    const required = [ota.filename, "recovery-vbmeta-odin.tar", "recovery.img", "vbmeta.img",
      "boot.img", "dtbo.img", "vendor_boot.img", variant + ".json", "SHA256SUMS", kernel, restore];
    if (Object.keys(files).length !== required.length ||
        required.some(name => typeof files[name] !== "string" || !/^[0-9a-f]{64}$/.test(files[name]))) continue;
    const prefix = "signed/" + path.slice(0, -ota.filename.length);
    releases.set(variant, { ota, changelog, kernel, restore,
      objects: required.map(name => [prefix + name, files[name]]) });
  }
  return releases;
}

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

async function download(request, bucket, ctx, key, digest) {
  const meta = await bucket.head(key);
  if (!meta || (digest && meta.customMetadata?.sha256 !== digest)) {
    return new Response(null, { status: 404 });
  }
  const headers = new Headers({
    "Content-Type": key.endsWith(".zip") ? "application/zip"
      : key.endsWith(".apk") ? "application/vnd.android.package-archive"
      : key.endsWith(".tar") ? "application/x-tar"
      : key.endsWith(".json") ? "application/json"
      : key.endsWith("/SHA256SUMS") || key.endsWith(".txt") || key.endsWith(".md") || key.endsWith(".sh") || key.endsWith(".ps1")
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

export function createWorker(catalog) {
  const signedChannel = signedReleases(catalog);
  const pins = new Map(optional);
  const activePrefixes = new Set();
  for (const [variant, { ota, objects }] of signedChannel) {
    activePrefixes.add(`signed/${variant}/v12.5-${ota.filename.split("-")[2]}-${variant}/`);
    for (const [key, digest] of objects) pins.set(key, digest);
  }
  function isDirectSignedFile(key) {
    const match = SIGNED_FILE.exec(key);
    if (!match) return false;
    const [, variant, day, modelA, modelB] = match;
    if (!signedChannel.has(variant)) return false;
    const model = modelA || modelB;
    if (model && model !== MODELS[variant].model) return false;
    // Active release files must match their pinned SHA-256 in pins; earlier dated
    // folders under signed/{device}/v12.5-YYYYMMDD-{device}/ serve directly from R2.
    return !activePrefixes.has(`signed/${variant}/v12.5-${day}-${variant}/`);
  }
  async function fetch(request, env, ctx) {
    const url = new URL(request.url);
    const key = url.pathname.slice(1);
    if (key === "api/statistics") return statistics(request, env);
    if (key === "api/reports") return handleReportPost(request, env);
    if (key === "api/admin/reports") return handleAdminReports(request, env);
    if (key.startsWith("api/admin/logs/")) return handleAdminLogGet(request, env, key.slice("api/admin/logs/".length));
    if (key === "paste/documents") return handlePastePost(request, env);
    if (key.startsWith("paste/")) return handlePasteGet(request, env, key.slice("paste/".length));
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    if (key === LEGACY || ZIP.test(key) || RELEASE_FILE.test(key) || pins.has(key) || isDirectSignedFile(key)) {
      const response = await download(request, env.ROM, ctx, key, pins.get(key));
      if (request.method === "GET") countFile(env, ctx, key, response);
      return response;
    }
    const statusVariant = Object.keys(MODELS).find(v => key === "signed/status/" + v + ".json");
    if (statusVariant) {
      const payload = deviceStatus[statusVariant];
      if (!payload) return new Response(null, { status: 404 });
      return new Response(request.method === "HEAD" ? null : JSON.stringify(payload), {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "no-store",
          "X-Content-Type-Options": "nosniff",
        },
      });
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
    // The website defaults to the private keys. Installed Updaters keep their
    // original feed URLs, regardless of which page a visitor opens.
    const page = key === "" ? "p3s" : Object.keys(MODELS).find(v => [
      v, v + "/", "signed/" + v, "signed/" + v + "/", "archive/" + v, "archive/" + v + "/",
    ].includes(key));
    const variant = page ?? Object.keys(MODELS).find(v => [
      "signed/" + v + ".json", "signed/changelogs/" + v + ".txt",
      "builds/" + v + ".json", "changelogs/" + v + ".txt", "api/v2/devices/" + v + "/builds",
    ].includes(key));
    if (!variant) return new Response(null, { status: 404 });

    const archive = key.startsWith("archive/");
    const useSigned = page ? !archive : key.startsWith("signed/");
    const channel = useSigned ? signedChannel.get(variant) : null;
    let response, changelog;
    let status = 200;
    if (useSigned) {
      if (!channel && !page) return new Response(null, { status: 404, headers: { "Cache-Control": "no-store" } });
      if (!channel) status = 503;
      response = channel ? [channel.ota] : [];
      changelog = channel?.changelog;
    } else try {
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
      if (!page) return new Response(null, { status: 503, headers: { "Cache-Control": "no-store" } });
      status = 503;
      response = [];
      changelog = "";
    }
    let type = "application/json";
    let body;
    if (page) {
      type = "text/html";
      body = downloadPage(variant, response[0], changelog, status, { signed: channel, archive });
    } else if (key.endsWith(".txt")) {
      type = "text/plain";
      body = changelog;
    } else {
      body = JSON.stringify(key.startsWith("api/") ? response.map(lineage) : { response });
    }
    if (status === 200 && request.method === "GET" && (page || type === "application/json")) {
      count(env, ctx, variant, page ? "page" : "update");
    }
    return new Response(request.method === "HEAD" ? null : body, { status, headers: {
      "Content-Type": type + "; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
    } });
  }
  return { fetch };
}

export default createWorker(signed);
