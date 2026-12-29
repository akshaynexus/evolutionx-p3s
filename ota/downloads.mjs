import { icon } from "./icons.mjs";

const PROJECT = "https://github.com/akshaynexus/evolutionx-p3s";
export const SOURCEFORGE = "https://downloads.sourceforge.net/project/evolutionx-p3s/";
export const MODELS = {
  p3s: { name: "International", model: "SM-G998B", label: "SM-G998B / DS", firmware: "G998BXXSJHZC2" },
  p3sks: { name: "Korean", model: "SM-G998N", label: "SM-G998N", firmware: "G998NKSSCHZA9" },
};

// The public, checksum-verified manual update predates its promotion to R2.
// This exception belongs only to the browser page for the exact old feed.
// An empty, replaced or newer feed must never resurrect an archived build.
const DEC_26 = "566d9a51ac47160010f144ed75d30577a2d3b2d6536272d0b35726f63540a578";
const DEC_28 = {
  filename: "EvolutionX-17.0-20261228-p3s-12.5-Unofficial.zip",
  size: 3071927711,
  version: "12.5",
  sha256: "732eef56e3cc5ee171b6cf8f366cf50b4018ea4274bdc9bb3917cb764f4f0325",
  notes: `A manual upgrade is required from the December 24 and 26 builds. This release adds a model check and an Updater with resumable downloads.

• Calibrates adaptive brightness and restores eight call-volume steps.
• Enables firmware-assisted SAE for WPA3 hotspots.
• Reduces persistent CPU boosts and repeated modem retries without a SIM.
• Restores camera app selection and updates USB switching for Android Auto.

December 1, 2026 security patch. Host checks passed. Phone and car testing is pending.`,
};

function escape(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

export function releaseDate(filename) {
  const stamp = filename.split("-")[2];
  return `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6)}`;
}

function releaseForPage(variant, entry, notes) {
  const manual = variant === "p3s" && entry.sha256 === DEC_26 && entry.size === 3071936966
    && entry.filename === "EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip";
  const release = manual ? DEC_28 : { ...entry, notes };
  const stamp = release.filename.split("-")[2];
  const date = releaseDate(release.filename);
  const tag = `v12.5-${stamp}-${variant}`;
  const folder = manual ? `p3s/${tag}/` : new URL(".", release.download).pathname.slice(1);
  const files = SOURCEFORGE + folder;
  const mirror = files + release.filename;
  return { ...release, date, files, mirror, manual, url: manual ? mirror : release.download };
}

function header(hasRelease) {
  return `<header class="topbar">
    <a class="brand" href="#main" aria-label="Evolution X downloads"><img src="/assets/evolution.svg" width="23" height="34" alt="">Evolution X</a>
    <nav aria-label="Resources">
      <a class="guide-link" href="#guide">${icon("guide")}<span>${hasRelease ? "Install guide" : "Compatibility"}</span><span class="short">${hasRelease ? "Guide" : "Model"}</span></a>
      <a href="${PROJECT}" aria-label="GitHub repository">${icon("github", 21)}<span>GitHub</span></a>
      <button type="button" class="theme circle" aria-label="Switch theme" hidden>${icon("moon", 21)}${icon("sun", 21)}</button>
    </nav>
  </header>`;
}

function hero(variant) {
  const options = Object.entries(MODELS).map(([id, { name, label }]) =>
    `<a href="/${id}" data-model="${id}"${id === variant ? ' aria-current="page"' : ""}>
      <span class="selection">${icon("check", 17)}</span>
      <span>${name}<small>${label}</small></span>
    </a>`).join("");
  return `<section class="hero" aria-labelledby="device">
    <div class="device">
      <p class="eyebrow">Samsung <span>·</span> Exynos 2100</p>
      <h1 id="device">Galaxy <span>S21 Ultra</span></h1>
      <img class="phones" alt="" src="/assets/galaxy.svg" width="520" height="320" fetchpriority="high">
    </div>
    <div class="variants">
      <div class="selector-label"><h2>Choose your model</h2>
        <button type="button" class="model-help" popovertarget="model-help">${icon("help", 17)} Find my model</button>
      </div>
      <nav class="options" aria-label="Device model">${options}</nav>
    </div>
  </section>
  <div id="model-help" popover role="dialog" aria-labelledby="help-title">
    <div class="heading"><h2 id="help-title">Find your model</h2>
      <button class="circle" type="button" popovertarget="model-help" popovertargetaction="hide" aria-label="Close">${icon("close")}</button>
    </div>
    <p>Open <strong>Settings → About phone → Model number</strong>. If you already use a custom ROM, confirm the product name in Samsung Download Mode.</p>
    <dl>
      <dt>International</dt><dd>SM-G998B or SM-G998B/DS</dd>
      <dt>Korean</dt><dd>SM-G998N</dd>
    </dl>
    <p>Both use the codename p3s. If your model isn’t listed, stop here. Snapdragon phones and other S21 models are unsupported.</p>
  </div>`;
}

function copy(id, label) {
  return `<button type="button" class="copy circle" data-copy="${id}" aria-label="Copy ${label}" title="Copy ${label}" hidden>${icon("copy", 19)}${icon("check")}</button>`;
}

function command(id, text) {
  return `<div class="command"><code id="${id}">${text}</code>${copy(id, "command")}</div>`;
}

function file(release, name, label) {
  return `<a class="file" href="${release.files}${name}" download>
    <span><strong>${label}</strong><small>${name}</small></span>${icon("download", 21)}
  </a>`;
}

function disclosure(id, symbol, title, content) {
  return `<details id="${id}"><summary>${icon(symbol, 22)}${title}${icon("down")}</summary>
    <div class="inside">${content}</div>
  </details>`;
}

function downloads(variant, release) {
  const { url, size, sha256, version, date, notes, manual, mirror } = release;
  const display = new Date(date + "T00:00:00Z").toLocaleDateString("en-US",
    { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
  const verify = `<p><strong>ROM ZIP</strong><code class="full">${release.filename}</code></p>
    <p><strong>SHA-256</strong><code class="full">${sha256}</code></p>
    <p>Compare the SHA-256 of every file with the checksum list. Stop if a value differs.</p>
    ${file(release, "SHA256SUMS", "Download checksums")}
    <p>Open PowerShell in a folder containing just these downloads.</p>
    ${command("hash-windows", "Get-FileHash *.zip,*.img,*.tar -Algorithm SHA256 | Format-List")}
    <p>On Linux, run this in the same folder. Check for an OK result for each file you need.</p>
    ${command("hash-linux", "sha256sum -c --ignore-missing SHA256SUMS")}
    <p><a href="#guide">Back to the installation guide</a></p>`;
  const extras = `<p>First install only. Use the Odin TAR on Windows or both images on Linux.</p>
    ${file(release, "recovery-vbmeta-odin.tar", "Windows · Odin archive")}
    ${file(release, "recovery.img", "Linux · Recovery")}
    ${file(release, "vbmeta.img", "Linux · Vbmeta")}`;
  return `<section class="panel downloads" id="downloads" aria-labelledby="download-title">
    <div class="heading">
      <h2 id="download-title">Latest release</h2>
      <time datetime="${date}">${icon("calendar", 18)}${display}</time>
    </div>
    <div class="build">
      <div class="rosette">${icon("android", 37)}</div>
      <div><h3>Evolution X ${version}</h3><p>Android 17 <span>·</span> GApps included <span>·</span> Unofficial</p></div>
    </div>
    <span class="sr-only" id="download-model">${MODELS[variant].name} · ${MODELS[variant].label} · ${release.filename}</span>
    <a href="${url}" class="primary" download aria-describedby="download-model" title="${release.filename}">
      ${icon("download", 23)}Download ROM<span>${(size / 1e9).toFixed(2)} GB</span>
    </a>
    <div class="source">
      <span>${MODELS[variant].label} · ${manual ? "SourceForge" : "Evolution X"}</span>
      ${manual ? `<a href="${release.files}SHA256SUMS">Checksums ${icon("download", 16)}</a>`
        : `<a href="${mirror}">SourceForge mirror ${icon("external", 16)}</a>`}
    </div>
    <div class="digest">
      <a href="#verify" data-open="verify">${icon("shield", 19)}SHA-256</a>
      <code id="digest" tabindex="0" title="${sha256}">${sha256}</code>
      ${copy("digest", "ROM SHA-256")}
    </div>
    <div class="resources">
      ${disclosure("notes", "notes", "Release notes", `<div class="notes">${escape(notes || "No release notes for this build.")}</div>`)}
      ${disclosure("recovery", "folder", "Recovery files", extras)}
      ${disclosure("verify", "shield", "Verify downloads", verify)}
    </div>
  </section>`;
}

function step(title, text) {
  return `<li><h3>${title}</h3><div>${text}</div></li>`;
}

function choice(group, label, options) {
  return `<fieldset class="switch ${group}"><legend class="sr-only">${label}</legend>
    ${options.map(([id, name, symbol], index) => `<label>
      <input name="${group}" type="radio" id="${id}" value="${id}"${!index ? " checked" : ""}>
      <span>${symbol ? icon(symbol, 19) : ""}${name}</span>
    </label>`).join("")}
  </fieldset>`;
}

function guide(variant, release) {
  const { model, firmware } = MODELS[variant];
  const firmwareHelp = variant === "p3sks"
    ? `Korean KOO bootloader <b>${firmware}</b> and modem <b>G998NKOSCHZA5</b>`
    : `Samsung <b>${firmware}</b> bootloader and modem`;
  const tools = '<a href="https://developer.android.com/tools/releases/platform-tools">Android Platform-Tools</a>';
  const sideload = id => `Choose <b>Apply update → Apply from ADB</b>. With <b>adb</b> on your PATH, run this in the ZIP folder on your computer.
    ${command(id, "adb sideload " + release.filename)}`;
  const reboot = `Wait for recovery to confirm success, then select <b>Reboot system now</b>. Google apps are included.`;
  const rom = `<a href="${release.url}" download>ROM ZIP</a>`;
  const method = choice("method", "Installation type",
    [["update", "Update", "update"], ["install", "First install", "phone"]]);
  const platform = choice("platform", "Computer operating system",
    [["windows", "Windows"], ["linux", "Linux"]]);
  const upgrade = variant === "p3s" && release.date === "2026-12-28"
    ? `<p class="tip">${icon("info", 19)}<span>On the Dec 24 or 26 build? Update manually once to enable the new Updater.</span></p>` : "";
  return `<section class="panel guide" aria-labelledby="guide-title" id="guide">
    <div class="heading"><h2 id="guide-title">Installation guide</h2></div>
    ${method}
    <div class="update-steps">
      <p class="intro">Already running this ROM on ${model}${variant === "p3s" ? " or SM-G998B/DS" : ""}? A compatible update keeps your data.</p>
      ${upgrade}
      <ol>
        ${step("Back up and check the ZIP", `Back up your phone. Download the ${rom} and <a href="#verify" data-open="verify">verify its checksum</a>. Install ADB from ${tools}.`)}
        ${step("Open recovery", `Power off and connect the phone to your computer by USB. Hold <b>Volume Up + Power</b> until Evolution X Recovery opens.`)}
        ${step("Sideload the update", sideload("update-command"))}
        ${step("Restart without a reset", reboot)}
      </ol>
      <p class="hint">For future updates, check <b>Settings → System → System updates</b>.</p>
    </div>
    <div class="install-steps">
      <p class="warning">${icon("info", 20)}<span><strong>First install erases your data.</strong> Back up your files and authenticator keys off the phone before unlocking or formatting.</span></p>
      <ol>
        ${step("Check the phone and firmware", `Use only ${model}${variant === "p3s" ? " or SM-G998B/DS" : ""} with the ${firmwareHelp}. Keep the matching stock firmware available for recovery.`)}
        ${step("Get the matching files", `Download the ${rom} and ${tools}. Select your computer and <a href="#verify" data-open="verify">verify all files</a> before flashing.
          ${platform}
          <div class="for-windows">
            ${file(release, "recovery-vbmeta-odin.tar", "Recovery + vbmeta")}
            <p>Install Odin3 and the <a href="https://developer.samsung.com/android-usb-driver">Samsung USB driver</a>.</p>
          </div>
          <div class="for-linux">
            ${file(release, "recovery.img", "Recovery image")}
            ${file(release, "vbmeta.img", "Vbmeta image")}
            <p>Install <a href="https://github.com/Benjamin-Dobell/Heimdall">Heimdall</a> and download both images.</p>
          </div>`)}
        ${step("Unlock the bootloader", `Skip this step if already unlocked. Enable <b>OEM unlocking</b> in Developer options. Enter Download Mode with the buttons below and follow the bootloader unlock prompts. This resets the phone.`)}
        ${step("Flash in Download Mode", `Power off. Hold <b>Volume Up + Volume Down</b> while connecting USB to the computer, then press <b>Volume Up</b> once. Confirm the model again.
          <p class="for-windows">In Odin, check <b>ID:COM</b>. Select the TAR under <b>AP</b>, turn off <b>Auto Reboot</b> and click <b>Start</b>. Wait for <b>PASS</b>.</p>
          <div class="for-linux">${command("heimdall", "heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot")}</div>`)}
        ${step("Boot directly into recovery", `Leave USB connected. Hold <b>Volume Down + Power</b> until the screen goes black. Immediately switch to <b>Volume Up + Power</b> until Evolution X Recovery appears. If One UI starts, repeat the recovery flash.`)}
        ${step("Format data and sideload", `For a clean install, select <b>Factory reset → Format data/factory reset</b> and confirm. ${sideload("install-command")}`)}
        ${step("Restart the phone", reboot)}
      </ol>
    </div>
    <p class="hint">Stop if the model, firmware, checksum or signature check fails. ${variant === "p3s"
      ? `<a href="${PROJECT}/blob/main/docs/INSTALL.md">More help ${icon("external", 15)}</a>`
      : `<a href="#notes" data-open="notes">Check the Korean release notes</a>`}</p>
  </section>`;
}

function unavailable(variant, error) {
  const { model } = MODELS[variant];
  const other = MODELS[variant === "p3s" ? "p3sks" : "p3s"].model;
  return `<section class="panel unavailable" aria-labelledby="availability">
    <div class="rosette">${icon(error ? "update" : "time", 31)}</div>
    <h2 id="availability">${error ? "Downloads unavailable" : "No public release yet"}</h2>
    <p>${error ? `We couldn’t verify the release for ${model}. Try again later.`
      : `The ${model} build hasn’t been published. Files will appear here when it’s ready.`}</p>
    ${error ? `<a class="retry" href="/${variant}">${icon("update")}Try again</a>` : ""}
  </section>
  <section id="guide" class="panel compatibility" aria-labelledby="guide-title">
    <h2 id="guide-title">Compatibility</h2>
    <p>Check <b>Settings → About phone → Model number</b>. Your phone must match <b>${model}${variant === "p3s" ? " or SM-G998B/DS" : ""}</b>.</p>
    <p>These phones share a device codename but use different firmware and recovery images.</p>
    <p class="warning">${icon("info")}<span>Never install ${other} files on an ${model}.</span></p>
  </section>`;
}

export function downloadPage(variant, entry, notes, status) {
  const release = entry && releaseForPage(variant, entry, notes);
  const { model, name } = MODELS[variant];
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <meta name="description" content="Unofficial Evolution X downloads and installation guide for the ${name} Samsung Galaxy S21 Ultra Exynos (${model}).">
  <title>Galaxy S21 Ultra · ${model} | Evolution X downloads</title>
  <link rel="icon" href="/assets/evolution.svg" type="image/svg+xml">
  <link rel="preload" href="/assets/google-sans-flex-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/assets/downloads.css">
  <script src="/assets/downloads.js" defer></script>
</head>
<body>
  <a href="#main" class="skip">Skip to downloads</a>
  ${header(!!release)}
  <main id="main">
    ${hero(variant)}
    <div class="panels">${release ? downloads(variant, release) + guide(variant, release) : unavailable(variant, status !== 200)}</div>
  </main>
  <footer>
    <span>Unofficial Evolution X · ${model} · ${variant}</span>
    <span>${release ? "Public Android test keys · " : ""}<a href="${PROJECT}/blob/main/docs/HARDWARE_STATUS.md">Known issues ${icon("external", 15)}</a></span>
  </footer>
  <div role="status" class="snack"></div>
</body>
</html>`;
}
