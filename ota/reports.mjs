import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";

const ORIGIN = "https://evolutionx.appaiproxy.com";
const COOKIE = "__Host-evox-stats";
const MAX_PASTE_BYTES = 256 * 1024;
const MAX_REPORT_BYTES = 16 * 1024;
const PASTE_ID = /^[0-9a-f]{12}$/;
const PASTE_URL = /^https:\/\/evolutionx\.appaiproxy\.com\/paste\/([0-9a-f]{12})$/;

export const REPORT_MODELS = ["SM-G998B", "SM-G998B/DS", "SM-G998N", "Other"];
export const REPORT_CATEGORIES = [
  "VoLTE / Wi-Fi Calling (IMS)",
  "Voice Calls / SMS / Mobile Data",
  "Wi-Fi (Client / WPA3)",
  "Hotspot (5 GHz / WPA3)",
  "Display / FHD+ / Refresh Rate",
  "Adaptive Brightness / AOD",
  "Fingerprint (Lock Screen / AOD / Direct Boot)",
  "Camera (Lenses / 60fps / 108 MP)",
  "Audio / Earpiece / Dolby / SoundBooster",
  "Bluetooth (Pairing / Call Audio / Media)",
  "Battery / Charging Readout / Drain",
  "Play Integrity / Attestation / Banking",
  "Root (Magisk / KernelSU Next / Debloat)",
  "USB / OTG / ADB / MTP",
  "Android Auto (USB / Wireless)",
  "NFC / Secure Element / Payments",
  "S Pen / Touchscreen / Haptics / Sensors / GPS",
  "Updater / Recovery / UltraFox / Crash",
  "Other",
];
export const REPORT_ROOTS = ["None", "Magisk", "KernelSU Next", "Other / Unknown"];
export const REPORT_SEVERITIES = [
  "Blocker (unusable / crash / bootloop)",
  "Major (feature broken)",
  "Minor (glitch / workaround exists)",
  "Verification (confirming fix works)",
];
export const REPORT_REPRODUCIBILITY = [
  "Always (100%)",
  "Often",
  "Sometimes / Intermittent",
  "Happened once",
];
export const REPORT_INSTALL_TYPES = [
  "Clean flash (formatted data)",
  "Dirty flash / OTA update",
  "Upgraded from December build",
  "Unknown",
];

function json(status, data, extra = {}) {
  return new Response(data === null ? null : JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "private, no-store",
      "X-Content-Type-Options": "nosniff",
      "X-Robots-Tag": "noindex, nofollow",
      "Referrer-Policy": "no-referrer",
      ...extra,
    },
  });
}

async function readBounded(request, limit) {
  const declared = request.headers.get("Content-Length");
  if (declared !== null) {
    if (!/^\d+$/.test(declared)) return { error: 400 };
    const n = Number(declared);
    if (n === 0) return { error: 400 };
    if (n > limit) return { error: 413 };
  }
  if (!request.body) return { error: 400 };
  const chunks = [];
  let total = 0;
  for await (const chunk of request.body) {
    total += chunk.byteLength;
    if (total > limit) return { error: 413 };
    chunks.push(chunk);
  }
  if (total === 0) return { error: 400 };
  if (declared !== null && total !== Number(declared)) return { error: 400 };
  const combined = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    combined.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return { text: new TextDecoder("utf-8", { fatal: false }).decode(combined) };
}

async function checkRateLimit(request, env, scope) {
  const limiter = env.ISSUE_SUBMISSIONS ?? env.STATS_LOGINS;
  if (!limiter) return 503;
  const source = request.headers.get("CF-Connecting-IP") || "unknown";
  const key = env.STATS_PASSWORD_HASH
    ? createHmac("sha256", env.STATS_PASSWORD_HASH).update(scope).update(source).digest("hex")
    : createHash("sha256").update(scope).update(source).digest("hex");
  const { success } = await limiter.limit({ key });
  return success ? 200 : 429;
}

function rejectCrossOrigin(request) {
  const origin = request.headers.get("Origin");
  if (origin !== null && origin !== ORIGIN) return true;
  const site = request.headers.get("Sec-Fetch-Site");
  if (site !== null && site !== "same-origin" && site !== "none") return true;
  return false;
}

function cleanLine(value, max) {
  if (typeof value !== "string") return "";
  return value.replace(/[\x00-\x1f\x7f]+/g, " ").trim().slice(0, max);
}

function cleanMultiline(value, max) {
  if (typeof value !== "string") return "";
  return value.replace(/\r\n?/g, "\n").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "").trim().slice(0, max);
}

function normalizeModel(value) {
  const raw = cleanLine(value, 32);
  if (REPORT_MODELS.includes(raw)) return raw;
  const lower = raw.toLowerCase();
  if (lower === "p3sks" || lower.includes("998n")) return "SM-G998N";
  if (lower.includes("998b/ds")) return "SM-G998B/DS";
  if (lower === "p3s" || lower.includes("998b")) return "SM-G998B";
  return "Other";
}

function normalizePaste(value) {
  const raw = cleanLine(value, 200);
  if (!raw) return "";
  if (PASTE_ID.test(raw)) return raw;
  const match = PASTE_URL.exec(raw);
  return match ? match[1] : null;
}

function extractAdminKey(request) {
  const auth = request.headers.get("Authorization") ?? "";
  if (/^Bearer\s+/i.test(auth)) return auth.replace(/^Bearer\s+/i, "").trim();
  return (request.headers.get("X-Admin-Key") ?? "").trim();
}

// Fail closed whenever ADMIN_API_KEY is unset or shorter than 16 characters.
function hasValidAdminKey(request, env) {
  const configured = typeof env.ADMIN_API_KEY === "string" ? env.ADMIN_API_KEY.trim() : "";
  if (configured.length < 16) return false;
  const supplied = extractAdminKey(request);
  if (!supplied) return false;
  const expected = createHash("sha256").update(configured).digest();
  const actual = createHash("sha256").update(supplied).digest();
  return timingSafeEqual(expected, actual);
}

async function hasMaintainerSession(request, env) {
  const secret = env.STATS_PASSWORD_HASH;
  if (!secret || !env.STATS) return false;
  const pairs = (request.headers.get("Cookie") || "").split(/;\s*/);
  const value = pairs.find(pair => pair.startsWith(COOKIE + "="))?.slice(COOKIE.length + 1);
  if (!/^[0-9a-f]{64}$/.test(value ?? "")) return false;
  const digest = createHmac("sha256", secret).update("session:").update(value).digest("hex");
  return await env.STATS.getByName("site").hasSession(digest);
}

// Drop-in compatible with Evolution X PastyUtils (POST /paste/documents -> {"key":"<id>"}).
// Auto-attached feature logs set X-Paste-Visibility: admin so only an admin API key
// (or an authenticated maintainer #statistics session) can read them.
export async function handlePastePost(request, env) {
  if (request.method !== "POST") return json(405, null, { Allow: "POST" });
  if (rejectCrossOrigin(request)) return json(403, { error: "Cross-origin requests are not allowed." });
  const type = request.headers.get("Content-Type") ?? "";
  if (type && !/^(?:text\/plain|application\/octet-stream)(?:;\s*charset=utf-8)?$/i.test(type)) {
    return json(415, { error: "Expected text/plain body." });
  }
  if (!env.STATS) return json(503, { error: "Storage unavailable." });
  try {
    const allowed = await checkRateLimit(request, env, "paste:");
    if (allowed === 429) return json(429, { error: "Too many uploads. Wait a minute and try again." }, { "Retry-After": "60" });
    if (allowed !== 200) return json(503, { error: "Rate limiter unavailable." });
    const body = await readBounded(request, MAX_PASTE_BYTES);
    if (body.error === 413) return json(413, { error: "Log exceeds 256 KiB limit." });
    if (body.error) return json(400, { error: "Empty or invalid log." });
    const content = body.text.replace(/\r\n?/g, "\n").replace(/\x00/g, "");
    if (!content.trim()) return json(400, { error: "Log cannot be blank." });
    const visHeader = (request.headers.get("X-Paste-Visibility") ?? "").trim().toLowerCase();
    const visibility = visHeader === "admin" || request.headers.get("X-Paste-Private") === "1"
      ? "admin" : "public";
    const id = randomBytes(6).toString("hex");
    await env.STATS.getByName("site").createPaste(id, content, visibility);
    return json(200, { key: id, url: `${ORIGIN}/paste/${id}`, visibility });
  } catch {
    return json(503, { error: "Could not save log." });
  }
}

export async function handlePasteGet(request, env, id) {
  if (!["GET", "HEAD"].includes(request.method)) {
    return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  if (!PASTE_ID.test(id)) return new Response(null, { status: 404 });
  if (!env.STATS) return new Response(null, { status: 503 });
  try {
    const paste = await env.STATS.getByName("site").getPaste(id);
    if (!paste) return new Response(null, { status: 404 });
    if (paste.visibility === "admin") {
      const allowed = hasValidAdminKey(request, env) || await hasMaintainerSession(request, env);
      if (!allowed) {
        return new Response(null, {
          status: 401,
          headers: {
            "Cache-Control": "private, no-store",
            "WWW-Authenticate": 'Bearer realm="evolutionx-admin-logs"',
            "X-Robots-Tag": "noindex, nofollow",
          },
        });
      }
    }
    return new Response(request.method === "HEAD" ? null : paste.content, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Content-Disposition": "inline",
        "Cache-Control": paste.visibility === "admin" ? "private, no-store" : "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
        "Referrer-Policy": "no-referrer",
      },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}

export async function handleAdminReports(request, env) {
  if (request.method !== "GET") return json(405, null, { Allow: "GET" });
  const configured = typeof env.ADMIN_API_KEY === "string" && env.ADMIN_API_KEY.trim().length >= 16;
  if (!configured || !env.STATS) return json(503, { error: "Admin API key is not configured." });
  if (!hasValidAdminKey(request, env)) {
    return json(401, { error: "Unauthorized." }, { "WWW-Authenticate": 'Bearer realm="evolutionx-admin"' });
  }
  try {
    const reports = await env.STATS.getByName("site").listReportsAdmin();
    return json(200, { reports });
  } catch {
    return json(503, { error: "Could not load reports." });
  }
}

export async function handleAdminLogGet(request, env, id) {
  if (!["GET", "HEAD"].includes(request.method)) {
    return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
  }
  const configured = typeof env.ADMIN_API_KEY === "string" && env.ADMIN_API_KEY.trim().length >= 16;
  if (!configured || !env.STATS) return json(503, { error: "Admin API key is not configured." });
  if (!hasValidAdminKey(request, env)) {
    return json(401, { error: "Unauthorized." }, { "WWW-Authenticate": 'Bearer realm="evolutionx-admin-logs"' });
  }
  if (!PASTE_ID.test(id)) return new Response(null, { status: 404 });
  try {
    const paste = await env.STATS.getByName("site").getPaste(id);
    if (!paste) return new Response(null, { status: 404 });
    return new Response(request.method === "HEAD" ? null : paste.content, {
      status: 200,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Robots-Tag": "noindex, nofollow",
      },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}

export async function handleReportPost(request, env) {
  if (request.method !== "POST") return json(405, null, { Allow: "POST" });
  if (rejectCrossOrigin(request)) return json(403, { error: "Cross-origin requests are not allowed." });
  const type = request.headers.get("Content-Type") ?? "";
  if (!/^application\/json(?:;\s*charset=utf-8)?$/i.test(type)) {
    return json(415, { error: "Expected application/json body." });
  }
  if (!env.STATS) return json(503, { error: "Storage unavailable." });
  try {
    const allowed = await checkRateLimit(request, env, "report:");
    if (allowed === 429) return json(429, { error: "Too many reports. Wait a minute and try again." }, { "Retry-After": "60" });
    if (allowed !== 200) return json(503, { error: "Rate limiter unavailable." });
    const body = await readBounded(request, MAX_REPORT_BYTES);
    if (body.error === 413) return json(413, { error: "Report exceeds 16 KiB limit." });
    if (body.error) return json(400, { error: "Empty or invalid report." });
    let data;
    try {
      data = JSON.parse(body.text);
    } catch {
      return json(400, { error: "Malformed JSON." });
    }
    if (!data || typeof data !== "object" || Array.isArray(data)) {
      return json(400, { error: "Invalid report payload." });
    }
    const title = cleanLine(data.title, 120);
    const details = cleanMultiline(data.details, 6000);
    if (title.length < 4) return json(400, { error: "Summary must be at least 4 characters." });
    if (details.length < 10) return json(400, { error: "Details must be at least 10 characters." });
    const pasteId = normalizePaste(data.paste ?? data.pasteId ?? "");
    if (pasteId === null) {
      return json(400, { error: "Log link must be an evolutionx.appaiproxy.com/paste/ link or paste ID." });
    }
    const category = REPORT_CATEGORIES.includes(data.category) ? data.category : "Other";
    const severity = REPORT_SEVERITIES.includes(data.severity) ? data.severity : cleanLine(data.severity, 60);
    const reproducibility = REPORT_REPRODUCIBILITY.includes(data.reproducibility)
      ? data.reproducibility : cleanLine(data.reproducibility, 40);
    const installType = REPORT_INSTALL_TYPES.includes(data.installType)
      ? data.installType : cleanLine(data.installType, 50);
    const feature = cleanLine(data.feature, 80);
    const model = normalizeModel(data.model);
    const rawVariant = cleanLine(data.variant, 24).toLowerCase();
    const variant = rawVariant === "p3sks" || model === "SM-G998N" ? "p3sks"
      : rawVariant === "p3s" || model.startsWith("SM-G998B") ? "p3s"
      : rawVariant || "unknown";
    const build = cleanLine(data.build, 120) || "Unknown";
    const kernel = cleanLine(data.kernel, 160) || "Unknown";
    const root = REPORT_ROOTS.includes(data.root) ? data.root : cleanLine(data.root, 120) || "Unknown";
    const metaObj = {};
    if (data.deviceMeta && typeof data.deviceMeta === "object" && !Array.isArray(data.deviceMeta)) {
      for (const [k, max] of [
        ["bootloader", 48], ["baseband", 48], ["hwRev", 24], ["csc", 24],
        ["android", 32], ["securityPatch", 24], ["buildTags", 48], ["buildDateUtc", 24],
        ["selinux", 24], ["display", 48], ["kernelVersion", 200], ["rootDetails", 180],
        ["spoofPif", 24], ["spoofTricky", 24],
      ]) {
        const val = cleanLine(data.deviceMeta[k], max);
        if (val) metaObj[k] = val;
      }
    }
    const deviceMeta = Object.keys(metaObj).length ? JSON.stringify(metaObj) : "";
    const source = data.source === "rom" ? "rom" : "web";
    const id = "RPT-" + randomBytes(4).toString("hex").toUpperCase();
    await env.STATS.getByName("site").createReport({
      id, model, variant, build, kernel, category, root, title, details, pasteId, source,
      severity, reproducibility, installType, feature, deviceMeta,
    });
    return json(201, { id, status: "open" });
  } catch {
    return json(503, { error: "Could not save report." });
  }
}
