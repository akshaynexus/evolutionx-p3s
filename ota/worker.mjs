// Read-only stable channel. The private bucket holds one immutable object per ZIP.
const ZIP = /^(p3s|p3sks)\/v12\.5-(\d{8})-\1\/EvolutionX-17\.0-\2-\1-12\.5-Unofficial\.zip$/;
const LEGACY = "v12.5-20261226-p3s/EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
const MODELS = { p3s: "SM-G998B / DS", p3sks: "SM-G998N · Korea" };
const BLOCK = 8 * 1024 * 1024; // ParallelDownloadClient.BLOCK

function lineage(entry) {
  const { timestamp, version, filename, os_patch_level, os_sdk_level,
    ota_property_files, sha256, size, download } = entry;
  return { datetime: timestamp, type: "unofficial", version,
    files: [{ filename, os_patch_level, os_sdk_level, ota_property_files,
      sha256, size, url: download }] };
}

function escape(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

function page(variant, entry, notes) {
  const content = entry ? `
    <p class="build">Android 17 · Evolution X ${escape(entry.version)} · ${new Date(entry.timestamp * 1000).toISOString().slice(0, 10)}</p>
    <a class="button" href="${escape(entry.download)}">Download ZIP · ${(entry.size / 1e9).toFixed(2)} GB</a>
    <a href="${escape(entry.mirrors[0])}">SourceForge mirror</a>
    <h2>SHA-256</h2><code>${escape(entry.sha256)}</code>
    <h2>Release notes</h2><p class="notes">${escape(notes)}</p>`
    : "<p>No stable build is published yet.</p>";
  return `<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evolution X · Galaxy S21 Ultra Exynos</title>
<style>
  body{background:#10141b;color:#edf2fa;font:1rem/1.55 system-ui;margin:0}
  main{max-width:42rem;margin:9vh auto;padding:0 1.5rem 3rem}h1{line-height:1.1;font-size:clamp(2rem,6vw,3rem);margin:.4em 0}
  header,h2{font-size:.8rem;text-transform:uppercase;letter-spacing:.12em;color:#ffb477}h2{margin:2rem 0 .5rem}
  .build,code{color:#c2cddc}a{color:#a9d1ff}.button{display:inline-block;padding:.85em 1.2em;margin:.75rem 1rem .75rem 0;background:#ffb477;color:#231909;font-weight:700;text-decoration:none;border-radius:.6rem}
  code{overflow-wrap:anywhere}.notes{white-space:pre-wrap}
</style>
<main><header>Evolution X · Unofficial · ${variant}</header>
<h1>Galaxy S21 Ultra Exynos</h1>
<strong>${MODELS[variant]}</strong> · <a href="${variant === "p3s" ? "/p3sks" : "/"}">Switch to ${variant === "p3s" ? "SM-G998N" : "SM-G998B"}</a>
${content}
<a href="https://github.com/akshaynexus/evolutionx-p3s/blob/main/docs/INSTALL.md">Installation guide</a>
</main></html>`;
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
  if (!meta) return new Response(null, { status: 404 });
  const headers = new Headers({
    "Content-Type": "application/zip",
    "Content-Disposition": `attachment; filename="${key.split("/").at(-1)}"`,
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
    if (!["GET", "HEAD"].includes(request.method)) {
      return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    const key = new URL(request.url).pathname.slice(1);
    if (key === LEGACY || ZIP.test(key)) return download(request, env.ROM, ctx, key);
    const variant = Object.keys(MODELS).find(v => [
      v, "builds/" + v + ".json", "changelogs/" + v + ".txt", "api/v2/devices/" + v + "/builds",
    ].includes(key) || (key === "" && v === "p3s"));
    if (!variant) return new Response(null, { status: 404 });

    const object = await env.ROM.get(`builds/${variant}.json`);
    const { response, changelog } = object ? await object.json() : { response: [], changelog: "" };
    // The two devices share the Android codename. Never serve a crossed feed.
    for (const entry of response) {
      const url = new URL(entry.download);
      const zip = url.pathname.slice(1);
      if (url.origin !== "https://evolutionx.appaiproxy.com" ||
          !zip.endsWith("/" + entry.filename) ||
          (ZIP.exec(zip)?.[1] !== variant && !(variant === "p3s" && zip === LEGACY))) {
        return new Response(null, { status: 503 });
      }
    }
    let type = "application/json";
    let body;
    if (key.startsWith("builds/")) body = JSON.stringify({ response });
    if (key.startsWith("api/")) body = JSON.stringify(response.map(lineage));
    if (key.startsWith("changelogs/")) {
      type = "text/plain";
      body = changelog;
    }
    if (!key || key === variant) {
      type = "text/html";
      body = page(variant, response[0], changelog);
    }
    return new Response(request.method === "HEAD" ? null : body, { headers: {
      "Content-Type": type + "; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
      "X-Content-Type-Options": "nosniff",
    } });
  },
};
