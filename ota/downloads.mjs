import { icon } from "./icons.mjs";
import experimental from "./experimental.json" with { type: "json" };
import kernels from "./kernelsu.json" with { type: "json" };
import signedKernels from "./kernelsu-signed.json" with { type: "json" };
import signedKernels510 from "./kernelsu-510-signed.json" with { type: "json" };
import ultrafox from "./ultrafox.json" with { type: "json" };

const XDA = "https://xdaforums.com/t/rom-17-unofficial-p3s-evolution-x-12-5-for-samsung-galaxy-s21-ultra-5g-exynos.4815060/";
const PROJECT = "https://github.com/akshaynexus/evolutionx-p3s";
export const SOURCEFORGE = "https://downloads.sourceforge.net/project/evolutionx-p3s/";
export const MODELS = {
  p3s: { name: "International", model: "SM-G998B", label: "SM-G998B / DS", firmware: "G998BXXSJHZC2", cp: "G998BXXSJHZA6" },
  p3sks: { name: "Korean", model: "SM-G998N", label: "SM-G998N", firmware: "G998NKSSCHZA9", cp: "G998NKOSCHZA5" },
};

export function escape(value) {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

export function releaseDate(filename) {
  const stamp = filename.split("-")[2];
  return `${stamp.slice(0, 4)}-${stamp.slice(4, 6)}-${stamp.slice(6)}`;
}

function releaseForPage(variant, entry, notes) {
  const release = { ...entry, notes };
  const date = releaseDate(release.filename);
  const folder = `${variant}/v12.5-${release.filename.split("-")[2]}-${variant}/`;
  const cdnOnly = release.mirrors?.length === 0;
  const bundled = cdnOnly || release.cdn_files === true;
  const files = bundled ? new URL(".", release.download).href : SOURCEFORGE + folder;
  const mirror = cdnOnly ? null : SOURCEFORGE + folder + release.filename;
  const record = kernels[variant];
  const inspected = bundled && date === "2026-12-29" && record.rom === release.sha256;
  return { ...release, date, files, mirror, bundled, inspected, url: release.download };
}

function header(hasRelease) {
  return `<header class="topbar">
    <a class="brand" href="#main" aria-label="Unofficial Evolution X downloads">
      <img src="/assets/evolution.svg" width="23" height="34" alt="">
      <span class="wordmark"><span class="unofficial">Unofficial</span> Evolution X</span>
    </a>
    <nav aria-label="Resources">
      ${hasRelease ? "" : `<a href="#guide">${icon("help")}Compatibility</a>`}
      <a href="${PROJECT}" aria-label="GitHub repository">${icon("github", 21)}<span>GitHub</span></a>
      <button type="button" class="theme circle" aria-label="Switch theme" hidden>${icon("moon", 21)}${icon("sun", 21)}</button>
    </nav>
  </header>`;
}

function navigation(hasRoot, available) {
  const tabs = [
    ["downloads", "download", "Downloads"],
    ...(available ? [["guide", "guide", "Install"]] : []),
    ...(hasRoot ? [["root", "shield", "Root"]] : []),
    ...(available ? [["docs", "notes", "Docs"]] : []),
    ["statistics", "chart", "Statistics"],
  ];
  return `<nav class="sections" aria-label="Release sections">
    ${tabs.map(([id, symbol, label]) => `<a class="${id}-link" id="nav-${id}" href="#${id}">${icon(symbol, 21)}<span>${label}</span></a>`).join("")}
  </nav>`;
}

function statisticsPanel() {
  return `<div id="statistics" class="statistics" data-view>
    <section class="panel stats-gate" aria-labelledby="stats-heading">
      <div class="stats-welcome">
        <div class="eyebrow">${icon("lock", 16)} Maintainers only</div>
        <h2 id="stats-heading">Release statistics</h2>
        <p>View downloads and update checks for both Galaxy S21 Ultra variants.</p>
      </div>
      <form id="stats-login" method="post" action="/api/statistics" hidden>
        <label for="stats-password">Password</label>
        <div class="stats-fields">
          <input type="password" id="stats-password" autocomplete="current-password" required
            maxlength="256" aria-describedby="stats-message" disabled>
          <button type="submit" class="stats-unlock">Unlock ${icon("arrow", 19)}</button>
        </div>
        <p>Access expires after 15 minutes.</p>
      </form>
      <noscript><p>Enable JavaScript on the secure download site to sign in.</p></noscript>
      <p id="stats-preview" hidden>For private access, <a href="https://evolutionx.appaiproxy.com/#statistics">open the secure site</a>.</p>
    </section>
    <p id="stats-message" aria-live="polite"></p>
    <div id="stats-report" hidden></div>
  </div>`;
}

function hero(variant, archive) {
  const options = Object.entries(MODELS).map(([id, { name, label }]) =>
    `<a href="/${archive ? "archive/" : ""}${id}" data-model="${id}"${id === variant ? ' aria-current="page"' : ""}>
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

function disclosure(id, symbol, title, content, open = false) {
  return `<details id="${id}"${open ? " open" : ""}><summary>${icon(symbol, 22)}${title}${icon("down")}</summary>
    <div class="inside">${content}</div>
  </details>`;
}

function highlights(notes) {
  const changes = notes?.split("\n").filter(line => line.startsWith("• ")).slice(0, 3) ?? [];
  if (!changes.length) return "";
  return `<div class="highlights"><h3>What changed</h3>
    <ul>${changes.map(line => `<li>${escape(line.slice(2))}</li>`).join("")}</ul></div>`;
}

// Keep the two file sets separate even though Android reports p3s on both phones.
function rootGuide(variant, release) {
  // These procedures are specific to releases whose images we packaged.
  if (!release.root) return "";
  const { day, record, record510 } = release.root;
  const signed = !!release.signed;
  const check = "check_boot.py " + variant + " boot.img";
  const patched = check + " --patched magisk-patched.img";
  const archive = variant + "-" + day + "-magisk-boot.tar";
  const computers = choice("root-platform", "Magisk installation computer",
    [["root-windows", "Windows · Odin"], ["root-linux", "Linux · Heimdall"]]);
  const patchPhone = `<ol>
    <li>Get this release’s <a href="#images">boot.img</a>. <a href="#verify">Verify SHA-256</a> and keep an untouched copy. Save <a href="${PROJECT}/blob/main/scripts/check_boot.py">check_boot.py</a> in the same folder. Use Python 3.10 or newer.</li>
    <li>Install the standard <a href="https://github.com/topjohnwu/Magisk/releases/tag/v31.1">Magisk v31.1 release APK</a> on the same phone. Stop unless <b>Ramdisk</b> says <b>Yes</b>. Never flash another person’s patch.</li>
    <li>Temporarily enable USB debugging. Authorize your computer. Confirm <code>adb devices</code> lists only this phone.
      ${command("boot-push", "adb push boot.img /sdcard/Download/evox-boot.img")}</li>
    <li>In Magisk select <b>Install → Patch firmware / image → Select from storage</b> (or Select and Patch a File). Choose <b>evox-boot.img</b> and leave Recovery Mode off.</li>
    <li>Replace OUTPUT.img below with the exact name Magisk gives you. Compare the phone’s hash with the patched hash from the next step.
      ${command("phone-hash", "adb shell sha256sum /sdcard/Download/OUTPUT.img")}
      ${command("boot-pull", "adb pull /sdcard/Download/OUTPUT.img magisk-patched.img")}</li>
  </ol>`;
  const transfer = `<div class="root-flashing">
    <p>Stop on any mismatch or tool error. The checker validates structure and the original image hash. It cannot prove that a patch is safe or boots.</p>
    ${computers}
    <div class="odin-root">
      <p>Run these in PowerShell. Keep the original TAR for rollback. The second TAR must contain just <code>boot.img</code>.</p>
      ${command("odin-original", "py -3 " + check + " --odin")}
      ${command("odin-patched", "py -3 " + patched + " --odin")}
      ${command("odin-list", "tar.exe -tf " + archive)}
      <p>In <a href="#download-mode">Download Mode</a> check the model and Odin ID:COM. Select <b>${archive}</b> in AP only. Leave BL, CP, CSC and USERDATA empty. Turn off Auto Reboot and Re-Partition. Select Start and wait for PASS.</p>
    </div>
    <div class="heimdall-root">
      <p>Check the patched image locally before entering <a href="#download-mode">Download Mode</a>.</p>
      ${command("linux-patched", "python3 " + patched)}
      <p>Confirm the model. Run <code>heimdall detect</code> and <code>heimdall print-pit --no-reboot</code>. Confirm BOOT maps to boot.img. Never write a PIT.</p>
      <p>If continuing immediately after the PIT read in the same session, use <code>heimdall flash --resume --BOOT magisk-patched.img --no-reboot</code>. Omit <code>--resume</code> in a fresh session.</p>
    </div>
    <p>Leave recovery, vendor_boot and vbmeta alone. After a successful flash hold Volume Down + Power until the display goes black, then release both buttons to boot.</p>
  </div>`;
  const bootSet = MODELS[variant].model + "-" + day;
  const options = { files: `https://evolutionx.appaiproxy.com/${record.folder}/` };
  const bundledApk = "KernelSU_Next_v3.5.0-spoofed_33808-release.apk";
  const hasBundledManager = !!record.files[bundledApk];
  const kernelChoice = record510 ? choice("ksu-kernel", "Kernel version for KernelSU Next",
    [["ksu-54", "Linux 5.4 · Default"], ["ksu-510", "Linux 5.10 · Experimental"]]) : "";
  const options510 = record510 && { files: `https://evolutionx.appaiproxy.com/${record510.folder}/` };
  const ksu510Zip = `${bootSet}-Floppy510-KernelSU-Next.zip`;
  const ksu510Restore = `${bootSet}-Floppy510-restore-54.zip`;
  const ksu510Files = record510 ? `<div class="ksu-for-510">
    <p class="notice">${icon("info", 18)}<span><strong>Experimental Linux 5.10 · ${MODELS[variant].label} only</strong><br>FloppyKernel 5.10.276 with official non-legacy KernelSU Next v3.5.0 (build 33808, UAPI 7, kprobes/syscall hooks) and all 292 matching signed modules. Writes dtbo, vendor_boot, boot and vendor_dlkm. Works from Evolution X Recovery or UltraFox/TWRP over either the unmodified ${release.date} 5.4 ROM or the 5.10 alpha.</span></p>
    ${file(options510, ksu510Zip, "Install 5.10 + KernelSU Next · Recovery ZIP")}
    ${file(options510, ksu510Restore, "Restore Linux 5.4 · Recovery ZIP")}
    ${file(options510, bundledApk, "Manager APK · Official v3.5.0-spoofed (user app)")}
    ${file(options510, "install-kernelsu-510.sh", "One-step installer · Linux / macOS")}
    ${file(options510, "install-kernelsu-510.ps1", "One-step installer · Windows PowerShell")}
    <p>Run <code>bash install-kernelsu-510.sh</code> or <code>.\\install-kernelsu-510.ps1</code> to verify checksums, sideload the 5.10 + KernelSU Next ZIP in recovery, wait for Android boot, and install the official spoofed Manager as a normal user app automatically.</p>
    ${file(options510, "SHA256SUMS", "5.10 KernelSU checksums")}
    ${file(options510, "debloat-module.zip", "Optional module · Remove system apps")}
    <p>Install the module ZIP in the Manager, not in recovery. Install <a href="https://github.com/KernelSU-Modules-Repo/meta-overlayfs/releases/tag/v1.3.1">meta-overlayfs</a> and reboot first. <a href="${PROJECT}/blob/main/tools/debloat/README.md">How to list the apps</a>.</p>
    <p><a href="#ksu-install">Install steps</a> · <a href="${options510.files}README.txt">Readme</a></p>
  </div>` : "";
  const ksuFiles = `<div class="ksu-for-54"><p class="notice">${icon("info", 18)}<span><strong>Untested · ${MODELS[variant].label} only</strong><br>Optional BOOT update for the ${release.date} ROM${hasBundledManager ? " (KernelSU Next v3.5.0-legacy, UAPI 7)" : ""}. Skip it for normal installs. Start with a working unmodified ROM${signed ? " (restore 5.4 first if you tried the 5.10 alpha)" : ""} and save the restore ZIP first.</span></p>
    ${file(options, bootSet + "-KernelSU-Next.zip", "Install · Recovery ZIP")}
    ${file(options, bootSet + "-restore-boot.zip", "Restore · Recovery ZIP")}
    ${hasBundledManager ? `${file(options, bundledApk, "Manager APK · Official v3.5.0-spoofed (user app)")}
    ${file(options, "install-kernelsu.sh", "One-step installer · Linux / macOS")}
    ${file(options, "install-kernelsu.ps1", "One-step installer · Windows PowerShell")}
    <p>Run <code>bash install-kernelsu.sh</code> or <code>.\\install-kernelsu.ps1</code> to verify checksums, sideload BOOT in recovery, wait for Android boot, and install the official spoofed Manager as a normal user app automatically.</p>` : ""}
    ${file(options, "SHA256SUMS", "KernelSU checksums")}
    ${record.files["debloat-module.zip"] ? `${file(options, "debloat-module.zip", "Optional module · Remove system apps")}
    <p>Install the module ZIP in the Manager, not in recovery. KernelSU Next mounts module files only with a metamodule, so install <a href="https://github.com/KernelSU-Modules-Repo/meta-overlayfs/releases/tag/v1.3.1">meta-overlayfs</a> and reboot first. <a href="${PROJECT}/blob/main/tools/debloat/README.md">How to list the apps</a>.</p>` : ""}
    <p>Keep these files in a separate folder. Verify both ZIPs against this SHA-256 list. The ZIPs use ${signed ? "this project's private release key" : "public test keys"}.</p>
    <p><a href="#ksu-install">Install steps</a> · <a href="${options.files}README.txt">Readme</a>${release.mirror ? ` · <a href="https://sourceforge.net/projects/evolutionx-p3s/files/${record.folder}/">SourceForge ${icon("external", 15)}</a>` : ""}</p></div>${ksu510Files}`;
  const ksuSource = signed
    ? `<p>The <a href="${PROJECT}/blob/main/docs/KERNELSU.md">build guide</a> covers the Linux 5.4.305 KernelSU kernel. Packaging recovery ZIPs for this release needs the project’s private release key.</p>
    ${command("kernel-check", 'EVO_ROOT="$HOME/builds/evox-cnb" bash tools/kernelsu-next/check.sh kernel out/ksu-kernel')}`
    : `<p><a href="https://github.com/KernelSU-Next/KernelSU-Next#compatibility">KernelSU Next requires a built-in driver</a> on Linux 5.4.305. Build the kernel once, then package it with the original ramdisk for this model. Android stays unchanged.</p>
    <p>For developers on Linux. Start in the <a href="${PROJECT}">build scripts checkout</a> with a synced cnb tree, Python 3.11+, Bubblewrap, Android host tools and the <a href="#verify">verified ROM ZIP</a> in Downloads. Use fresh, private output folders.</p>
    ${command("kernel-check", 'EVO_ROOT="$HOME/builds/evox-cnb" bash tools/kernelsu-next/check.sh kernel out/ksu-kernel')}
    <p>Set the Android source and host tools paths to your own. Use the matching ZIP for <b>${MODELS[variant].label}</b> only.</p>
    ${command("kernel-build", 'python3 -B tools/kernelsu-next/package.py ' + variant + ' "$HOME/Downloads/' + release.filename + '" out/ksu-kernel out/ksu-' + variant + ' --android "$HOME/builds/evox-cnb" --tools "$HOME/evox-out/host/linux-x86/bin"')}
    <p>Keep local builds and their own restore files separate from the published set. The commands here use the public filenames. Stop on any failed check. A raw kernel Image, a generic GKI image or a One UI kernel can leave the phone unable to boot.</p>`;
  const ksuInstall = `<div class="ksu-for-54"><p>Remove other root methods and confirm a working ${release.date} install. Check <a href="#download-mode">${MODELS[variant].label}</a>, bootloader <b>${MODELS[variant].firmware}</b> and modem <b>${MODELS[variant].cp}</b>. Back up off-device. Do not combine with Magisk.</p>
    <p>Download both <a href="#kernelsu">recovery ZIPs and the separate checksum list</a>. In that folder compare SHA-256 using <code>Get-FileHash *.zip -Algorithm SHA256 | Format-List</code> in PowerShell or <code>sha256sum -c --ignore-missing SHA256SUMS</code> on Linux. Check both filenames and stop on any mismatch.</p>
    <p>In ${signed ? "Evolution X Recovery or UltraFox/TWRP" : "matching Evolution X Recovery"} choose Apply update → Apply from ADB. Connect only this phone. To install the new kernel run</p>
    ${command("kernel-sideload", "adb sideload " + bootSet + "-KernelSU-Next.zip")}
    <p>The ZIP checks the model, bootloader and original BOOT, vendor_boot and dtbo partitions, then writes only BOOT. Stop on any error or signature warning. Reboot after recovery reports success.</p>
    <p>To undo this exact update, repeat the recovery procedure with the <a href="#rollback">restore ZIP</a>.</p>
    ${command("kernel-restore", "adb sideload " + bootSet + "-restore-boot.zip")}</div>` + (record510 ? `<div class="ksu-for-510">
    <p>Confirm a working ${release.date} install on ${MODELS[variant].label} (bootloader <b>${MODELS[variant].firmware}</b>, modem <b>${MODELS[variant].cp}</b>). Back up off-device and remove Magisk.</p>
    <p>Run the one-step script (<code>bash install-kernelsu-510.sh</code> or <code>.\\install-kernelsu-510.ps1</code>), or manually verify checksums and sideload in Evolution X Recovery or UltraFox/TWRP:</p>
    ${command("kernel-510-sideload", "adb sideload " + ksu510Zip)}
    <p>This writes matched 5.10 <code>dtbo</code>, <code>vendor_boot</code>, <code>boot</code> and <code>vendor_dlkm</code> with KernelSU Next v3.5.0 (non-legacy) and all 292 signed modules. To return to Linux 5.4 before any OTA update, sideload:</p>
    ${command("kernel-510-restore", "adb sideload " + ksu510Restore)}
  </div>` : "");
  const direct = `<p class="notice">${icon("info", 18)}<span><strong>Advanced · ${MODELS[variant].label}</strong><br>Direct BOOT writes skip the recovery checks. Only use these after independently verifying all the same prerequisites. Never override a rejected ZIP.</span></p>
    <p>Choose one route. Check the <a href="#kernelsu">KernelSU checksums</a> and confirm the model in <a href="#download-mode">Download Mode</a>. Leave recovery, vendor_boot, dtbo, vbmeta and the PIT unchanged.</p>
    <p><b>Windows · Odin</b> · Put just one matching TAR in AP. Leave Re-Partition and Auto Reboot off. Wait for PASS.</p>
    ${file(options, bootSet + "-KernelSU-Next-boot.tar", "Install · Odin AP")}
    ${file(options, bootSet + "-restore-boot.tar", "Restore · Odin AP")}
    <p><b>Linux · Heimdall</b> · Check <code>heimdall detect</code> and <code>heimdall print-pit --no-reboot</code>. Confirm BOOT maps to boot.img. In that same session use the command below. Omit <code>--resume</code> in a fresh session.</p>
    ${file(options, bootSet + "-KernelSU-Next-boot.img", "Install · Raw BOOT")}
    ${command("kernel-linux", "heimdall flash --resume --BOOT " + bootSet + "-KernelSU-Next-boot.img --no-reboot")}
    <p>After success, hold Volume Down and Power until the screen goes black. Release both to boot. For rollback use <a href="#rollback">the verified original BOOT</a>.</p>`;
  return `<div id="root" data-view>
    <div class="root-intro">
      <h2>Optional root</h2>
      <p><strong>Experimental · ${MODELS[variant].label} · ${release.date}</strong><br>Neither method has been tested on a phone. Choose one. Back up and confirm normal boot, calls, Wi-Fi and encrypted data first.</p>
    </div>
    <div class="root-options">
      <section class="panel" aria-labelledby="magisk-title">
        <h3 id="magisk-title">Magisk</h3>
        <p class="sub">Patch your own boot image on the phone.</p>
        ${disclosure("magisk", "phone", "1. Patch on this phone", patchPhone)}
        ${disclosure("flash-boot", "download", "2. Check and flash BOOT", transfer)}
        ${disclosure("magisk-test", "check", "3. Verify and restart", `<p>Open Magisk, complete any additional setup and confirm the Installed version after a reboot. Leave modules disabled initially. Test both grant and denial with a trusted app. Check <code>adb shell getenforce</code> reports Enforcing and disable USB debugging.</p>
          <p>For a failed boot, follow the <a href="#rollback">rollback steps</a>. Before an update return to a working unmodified build. Each full OTA replaces BOOT.</p>`)}
        ${disclosure("magisk-compatibility", "info", "Compatibility and sources", `<p>This custom ROM procedure combines <a href="https://topjohnwu.github.io/Magisk/install.html#patching-images">Magisk image patching</a> and the <a href="https://community.e.foundation/t/howto-install-magisk-with-heimdall/48048">/e/OS Samsung example</a>. The original v3 boot images both have ramdisks and passed offline unpack and repack checks.</p>
          <p>Still on One UI? Magisk’s <a href="https://topjohnwu.github.io/Magisk/install.html#samsung-devices">Samsung firmware procedure</a> requires a full wipe. Flashing stock AP replaces Evolution X. Never sideload a renamed APK or bypass signature checks.</p>`)}
      </section>
      <section class="panel ksu-panel" aria-labelledby="ksu-title">
        <h3 id="ksu-title">KernelSU Next</h3>
        <p class="sub">Optional kernel update. Your ROM stays in place.</p>
        ${kernelChoice}
        ${disclosure("kernelsu", "folder", "1. Get install and restore ZIPs", ksuFiles)}
        ${disclosure("ksu-install", "download", record510 ? "2. Install kernel ZIP" : "2. Install BOOT only", ksuInstall)}
        ${disclosure("ksu-manager", "check", "3. Verify the Manager", hasBundledManager
          ? `<p>The bundled <a href="${options.files}${bundledApk}" download>official KernelSU Next v3.5.0-spoofed Manager</a> (build 33808, UAPI 7, from the <a href="https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.5.0">official v3.5.0 release</a>) installs as a normal user app via <code>adb install -r ${bundledApk}</code> or automatically through <code>install-kernelsu.sh</code> / <code>install-kernelsu.ps1</code>. Its signing certificate matches the kernel. The app alone cannot root the standard ROM.</p><p>If Manager says Unsupported, stop and <a href="#rollback">restore the original BOOT</a>. Otherwise confirm that the driver is active and <code>adb shell getenforce</code> returns Enforcing. Test permissions, calls, data, camera and fingerprint again after a reboot.</p>`
          : `<p>After a successful boot, install the standard <a href="https://github.com/KernelSU-Next/KernelSU-Next/releases/tag/v3.4.2">KernelSU Next v3.4.2 Manager</a> (build 33355). Its signing certificate matches the pinned kernel. The app alone cannot root the standard ROM.</p><p>If Manager says Unsupported, stop and <a href="#rollback">restore the original BOOT</a>. Otherwise confirm that the driver is active and <code>adb shell getenforce</code> returns Enforcing. Test permissions, calls, data, camera and fingerprint again after a reboot.</p>`)}
        ${disclosure("ksu-direct", "phone", "Odin TARs and raw boot image", direct)}
        ${disclosure("ksu-build", "folder", "Build from source", ksuSource)}
        ${disclosure("ksu-compatibility", "info", "Kernel and module checks", `<p>The kernel links with the same release suffix and exported symbol versions. All 284 indexed vendor modules passed host checks.${signed ? "" : " The international ZIP also contains older unindexed files."} Actual module loading needs a phone test. See the <a href="${PROJECT}/blob/main/docs/KERNELSU.md">build and rollback guide</a>. This guide does not cover <a href="https://github.com/xfwdrev/android_kernel_samsung_ex2100/releases/tag/v7.1">Chiclet v7.1</a> or other <a href="https://github.com/FlopKernel-Series/flop_exynos2100_kernel/releases">FloppyKernel releases</a>. A BOOT-only restore cannot undo changes to vendor_boot or DTBO.</p>`)}
      </section>
    </div>
    <p class="root-risk">${icon("info", 20)}<span><strong>Back up off the phone.</strong> Save the original boot image, recovery, ROM and stock firmware. Check <a href="#rollback">how to undo root</a> before flashing. Root may erase data, permanently trip Knox or break payments. <a href="https://wiki.evolution-x.org/installing-evolution-x">Evolution X does not support root.</a></span></p>
  </div>`;
}

function testingStatus(variant) {
  const korean = variant === "p3sks";
  const source = korean ? XDA + "post-90884843" : XDA;
  const report = korean ? {
    summary: "One SM-G998N tester reported a clean boot after installing through TWRP. The December 29 Beta worked well at the default WQHD+ resolution.",
    working: "Fingerprint setup, camera, mobile data, Wi-Fi, Bluetooth, hotspot sharing, sound and haptics.",
    issues: "Switching to FHD+ breaks full-screen display. One tester restored it with FloppyKernel 2.0 (5.10) but lost fingerprint and USB OTG. Full-resolution 108 MP photos are unavailable.",
    retest: "Calls, VoLTE, Wi-Fi calling, NFC, USB OTG on the bundled kernel, fingerprint unlock, 10× zoom and video recording.",
  } : {
    summary: "Testers reported smooth daily use on earlier international builds. The December 29 update includes changes for several reported issues, with follow-up tests still pending.",
    working: "LTE, LTE+, 5G, regular 2.4 and 5 GHz Wi-Fi, hotspot sharing, Bluetooth pairing, speakers, S Pen, haptics, Dolby Atmos and SoundBoosterPlus. Fingerprint setup and unlock worked on the lock screen and Always On Display. Front and rear photos worked, and earlier tests found all lenses, including 3× and 10× telephoto.",
    issues: "Full-resolution 108 MP photos are unavailable. One user reported only BASIC Play Integrity. No verdict is guaranteed.",
    retest: "Joining phone hotspots, adaptive brightness, earpiece volume, Google app and Pixel Launcher battery use, charging readings and Android Auto projection. VoLTE, Wi-Fi calling and NFC also need checks on this build.",
  };
  return `<section class="panel testing" id="testing" tabindex="-1" aria-labelledby="testing-title">
    <div class="heading"><h2 id="testing-title">Testing status · ${MODELS[variant].label}</h2>
      <a href="${source}">XDA ${korean ? "report #21" : "reports"} ${icon("external", 15)}</a></div>
    <p>${report.summary}</p>
    <dl>
      <div><dt>${icon("check", 18)}Reported working</dt><dd>${report.working}</dd></div>
      <div><dt>${icon("info", 18)}Known issues</dt><dd>${report.issues}</dd></div>
      <div><dt>${icon("time", 18)}Needs testing</dt><dd>${report.retest}</dd></div>
    </dl>
    <a href="#known-issues">More about known issues ${icon("arrow", 17)}</a>
  </section>`;
}

function signedStatus(variant) {
  const korean = variant === "p3sks";
  const report = korean ? {
    working: "Boot (via TWRP on December 29), fingerprint setup, camera without crashes, mobile data, Wi-Fi, Bluetooth, hotspot sharing, sound and haptics at WQHD+.",
    changed: "Restored upstream Evolution X Play Integrity spoofing defaults (dropped local keystore ID-error patches and PIF/TrickyStore opt-outs); includes January 3 LineageOS ImsStack VoLTE + Samsung radio fixes, WPA3 / 5 GHz channel 149 hotspot, FHD+ resolution switching, optional 5.10 alpha (with SAE offload and SSP fixes), and optional KernelSU Next + debloat module.",
    issues: "Full-resolution 108 MP photos are unavailable. Unlocked bootloaders have no permanent Play Integrity verdict guarantee. Calls, VoLTE, Wi-Fi calling, NFC, USB OTG, FHD+ and fingerprint unlock all need testing on this build.",
  } : {
    working: "January 3 confirmed booting on SM-G998B under Enforcing SELinux. Earlier builds confirmed 4G/5G, Wi-Fi, hotspot sharing (2.4 GHz WPA2), joining another phone’s hotspot (WPA2/WPA3, 5 GHz), auto-brightness, earpiece call audio, Bluetooth, AOD, ultrasonic fingerprint (lock screen and AOD), S Pen, haptics, speakers, Dolby Atmos and all camera lenses.",
    changed: "Restored upstream Evolution X Play Integrity spoofing defaults (dropped local keystore ID-error patches and PIF/TrickyStore opt-outs); includes January 3 LineageOS ImsStack VoLTE + Samsung radio fixes, WPA3 / 5 GHz channel 149 hotspot, FHD+ resolution switching, optional 5.10 alpha (with SAE offload and SSP fixes), and optional KernelSU Next + debloat module.",
    issues: "Full-resolution 108 MP photos are unavailable. Unlocked bootloaders have no permanent Play Integrity verdict guarantee. One January 2 tester reported brief display flashes and stutter on the 5.10 alpha (comparison against 5.4 pending). Wi-Fi calling, NFC, Android Auto display and charging readout need testing.",
  };
  return `<section class="panel testing" id="testing" tabindex="-1" aria-labelledby="testing-title">
    <div class="heading"><h2 id="testing-title">Status &amp; known issues · ${MODELS[variant].label}</h2>
      <a href="${XDA}">XDA reports ${icon("external", 15)}</a></div>
    <p>This January 4 build passed host build, signature and module checks; phone testing is pending. The notes below summarize earlier reports and what changed for this release.</p>
    <dl>
      <div><dt>${icon("check", 18)}Working on earlier builds</dt><dd>${report.working}</dd></div>
      <div><dt>${icon("time", 18)}Changed on Jan 4 · needs testing</dt><dd>${report.changed}</dd></div>
      <div><dt>${icon("info", 18)}Known limits &amp; open reports</dt><dd>${report.issues}</dd></div>
    </dl>
    <a href="#known-issues">More about known issues ${icon("arrow", 17)}</a>
  </section>`;
}

// Only shown beside the exact ROM the kernel package was built and tested for.
function experimentalPanel(variant, release) {
  if (release.signed) {
    const { kernel, restore } = release.signed;
    return `<section class="panel testing" id="experimental" tabindex="-1" aria-labelledby="experimental-title">
      <div class="heading"><h2 id="experimental-title">Optional Linux 5.10 alpha</h2><span>${MODELS[variant].label}</span></div>
      <p class="notice">${icon("info", 18)}<span><strong>Untested on a phone.</strong> This kernel may fail to boot. Try the included 5.4 kernel first. Back up off the phone and keep a copy of the full signed ROM.</span></p>
      <p>Only for the unmodified ${release.date} private-key build above.${release.date >= "2027-01-03" ? " Includes the Broadcom WPA3 (SAE offload) and Exynos SSP fixes ported from 5.4." : ""} Download both ZIPs and <a href="#verify">verify their checksums</a> before you start. The kernel ZIP leaves recovery in place.</p>
      ${file(release, restore, "Restore Linux 5.4")}
      ${file(release, kernel, "Install FloppyKernel 5.10 alpha")}
      ${disclosure("alpha-guide", "shield", "Install or restore in signed recovery", `
        <p>In the matching recovery choose <b>Apply update → Apply from ADB</b>. To try 5.10 run</p>
        ${command("alpha-install", "adb sideload " + kernel)}
        <p>Wait for success, then reboot. To go back, return to recovery and sideload the restore ZIP. Restore 5.4 before the next system update.</p>
        ${command("alpha-restore", "adb sideload " + restore)}
        <p>Stop if a signature or model check fails. If you report a problem, include the model and kernel version, and tell us whether fingerprint, USB OTG and FHD+ worked.</p>`)}
    </section>`;
  }
  const record = experimental[variant];
  if (!record || record.base !== release.sha256) return "";
  const { label } = MODELS[variant];
  const { download, size, sha256 } = record.ota;
  const [kernel, restore] = Object.keys(record.files);
  const link = (name, title) => `<a class="file" href="/${record.folder}/${name}" download>
    <span><strong>${title}</strong><small>${name}</small></span>${icon("download", 21)}
  </a>`;
  const risk = `<p class="notice">${icon("info", 18)}<span><strong>Never tested on a phone · ${label} only</strong><br>FloppyKernel 5.10 with fingerprint and USB OTG changes that have only passed simulated tests. It may not boot, and you may have to erase data to recover. Back up off the phone first. The normal download and update stay on 5.4.</span></p>`;
  const kernelSteps = `<p>For the unmodified December 29 ROM only. Keeps your ROM, data and 5.4 recovery. Restore stock BOOT first if you use root.</p>
    ${link(kernel, "Kernel only · Recovery ZIP")}
    ${link(restore, "Go back to 5.4 · Recovery ZIP")}
    ${link("SHA256SUMS", "Experimental checksums")}
    <p>Download both ZIPs before you start. In Evolution X Recovery choose <b>Apply update → Apply from ADB</b>.</p>
    ${command("experimental-install", "adb sideload " + kernel)}
    ${command("experimental-restore", "adb sideload " + restore)}
    <p>The kernel ZIP leaves vendor unchanged, so it lacks one fingerprint permission rule that the full experimental ROM has. If fingerprint fails, say which of the two you installed.</p>`;
  const rom = `<p>The whole December 29 ROM rebuilt with the 5.10 kernel. The next stable release replaces it.</p>
    <a class="file" href="${download}" download>
      <span><strong>Experimental ROM · ${(size / 1e9).toFixed(2)} GB</strong><small>${record.saved}</small></span>${icon("download", 21)}
    </a>
    <p><strong>SHA-256</strong><code class="full">${sha256}</code></p>
    <p>Sideload it in recovery, or offer it to the built-in Updater with rooted debugging. In <b>Developer options</b> enable <b>Rooted debugging</b>, turn off <b>Update recovery</b> in the Updater, then run</p>
    ${command("experimental-root", "adb root")}
    ${command("experimental-feed", "adb shell setprop evolution.updater.uri https://evolutionx.appaiproxy.com/experimental/{device}.json")}
    <p>Open <b>Settings → System → System updates</b> and refresh. A reboot returns the Updater to the stable feed. To go back to 5.4, sideload the normal ROM ZIP in recovery.</p>`;
  return `<section class="panel testing" id="experimental" tabindex="-1" aria-labelledby="experimental-title">
    <div class="heading"><h2 id="experimental-title">Experimental · Linux 5.10</h2><span>${label}</span></div>
    ${risk}
    <div class="resources">
      ${disclosure("experimental-kernel", "shield", "Swap the kernel only", kernelSteps)}
      ${disclosure("experimental-rom", "download", "Full ROM and Updater opt-in", rom)}
    </div>
  </section>`;
}

function downloads(variant, release) {
  const { url, size, sha256, version, date, notes, mirror } = release;
  const koreanBeta = variant === "p3sks" && release.inspected;
  const display = new Date(date + "T00:00:00Z").toLocaleDateString("en-US",
    { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
  const verify = `<p><strong>ROM ZIP</strong><code class="full">${release.filename}</code></p>
    <p><strong>SHA-256</strong><code class="full">${sha256}</code></p>
    <p>Compare the SHA-256 of every file with the checksum list. Stop if a value differs.</p>
    ${file(release, "SHA256SUMS", "Download checksums")}
    <p>Open PowerShell in a folder containing just these downloads.</p>
    ${command("hash-windows", "Get-FileHash *.zip,*.img,*.tar,*.json -Algorithm SHA256 | Format-List")}
    <p>On Linux, run this in the same folder. Check for an OK result for each file you need.</p>
    ${command("hash-linux", "sha256sum -c --ignore-missing SHA256SUMS")}
    <p><a href="#guide">Back to the installation guide</a></p>`;
  const extras = `<p>For a first install, choose the Odin TAR or both Linux images.</p>
    ${file(release, "recovery-vbmeta-odin.tar", "Windows · Odin")}
    ${file(release, "recovery.img", "Linux · Recovery")}
    ${file(release, "vbmeta.img", "Linux · Vbmeta")}`;
  const fox = release.signed && ultrafox[variant];
  const foxFiles = fox && { files: `https://evolutionx.appaiproxy.com/${fox.folder}/` };
  const orangefox = fox ? disclosure("ultrafox", "folder", "Optional · OrangeFox / UltraFox", `
    <p class="notice">${icon("info", 18)}<span><strong>Experimental · ${MODELS[variant].label} only</strong><br>Untested on a phone. Keep Evolution X Recovery for OTA updates and 5.10 alpha ZIPs (5.10 alpha checks the shipped recovery partition; KernelSU Next ZIPs work from any recovery). Encrypted data PIN unlock may fail in UltraFox due to the v2 recovery header.</span></p>
    ${file(foxFiles, fox.name + ".tar", "Windows · Odin AP TAR")}
    ${file(foxFiles, fox.name + ".img", "Linux · Raw recovery.img")}
    ${file(foxFiles, "SHA256SUMS", "UltraFox checksums")}
    <p>The Odin TAR contains <code>recovery.img</code> only. On a first install from stock One UI, flash this release’s <code>vbmeta.img</code> too (or flash <code>recovery-vbmeta-odin.tar</code> once, then this TAR in AP). On Linux: <code>heimdall flash --RECOVERY ${fox.name}.img --VBMETA vbmeta.img --no-reboot</code>.</p>
    <p><a href="${foxFiles.files}NOTICE.md">Notice</a> · <a href="${foxFiles.files}R13-NOTICE.md">R13 notice</a> · <a href="${foxFiles.files}sources.txt">Sources</a> · <a href="${PROJECT}/blob/main/docs/ULTRAFOX.md">Guide</a></p>`) : "";
  const images = release.bundled ? disclosure("images", "folder", "Boot & partition images", `
    <p class="advanced-label"><strong>Advanced use · ${MODELS[variant].label} · ${display}</strong></p>
    <p>Use Odin or Heimdall in Download Mode. This phone has no standard fastboot interface.</p>
    ${file(release, "boot.img", "Boot")}
    ${file(release, "vendor_boot.img", "Vendor boot")}
    ${file(release, "dtbo.img", "Device tree overlay (DTBO)")}
    ${file(release, variant + ".json", "Metadata")}
    <p class="file-help"><a href="#verify">Verify checksums</a> before flashing.</p>
    ${mirror ? `<p class="all-files"><a href="https://sourceforge.net/projects/evolutionx-p3s/files/${variant}/v12.5-${date.replaceAll("-", "")}-${variant}/">Browse SourceForge files ${icon("external", 15)}</a></p>` : ""}`) : "";
  return `<div id="downloads" class="panels live" data-view>
  ${release.archive ? `<p class="notice migration">${icon("shield", 20)}
    <span><strong>Archive · Public test keys.</strong> For a new install, <a href="/${variant}">get the latest privately signed ROM</a>.</span>
  </p>` : ""}
  <section class="panel downloads" aria-labelledby="download-title">
    <div class="heading">
      <h2 id="download-title">${release.archive ? "Archived release" : "Latest release"}</h2>
      <time datetime="${date}">${icon("calendar", 18)}${display}</time>
    </div>
    <div class="build">
      <div class="rosette">${icon("android", 37)}</div>
      <div><h3>Unofficial Evolution X ${version}</h3><p>Android 17 <span>·</span> Google apps included<br>${release.signed ? "Private release keys · Linux 5.4" : "Public test keys"}${release.inspected ? ' · <a href="#testing">Testing status</a>' : ""}</p></div>
    </div>
    ${koreanBeta ? `<p id="resolution-warning" class="notice">${icon("info", 18)}<span><strong>Korean Beta · Boot confirmed</strong><br>Keep WQHD+ (1440p). Switching to FHD+ can leave only one corner of the screen usable. <a href="#known-issues">Kernel options and risks</a></span></p>` : ""}
    ${release.signed ? `<p id="migration-warning" class="notice">${icon("info", 18)}<span><strong>Phone testing pending</strong><br>We recommend a <a href="#guide" data-method="install">clean install</a>. Back up off the phone before you format data. <strong>Formatting erases all data.</strong> The December Updater cannot verify this ZIP. Keeping data across the key change is untested.</span></p>` : ""}
    <span class="sr-only" id="download-model">${MODELS[variant].name} · ${MODELS[variant].label} · ${release.filename}</span>
    <a href="${url}" class="primary" download aria-describedby="download-model${koreanBeta ? " resolution-warning" : release.signed ? " migration-warning" : ""}" title="${release.filename}">
      ${icon("download", 23)}${release.archive ? "Download archived ROM" : "Download ROM"}<span>${(size / 1e9).toFixed(2)} GB</span>
    </a>
    <div class="source">
      <span>${MODELS[variant].label} · Project CDN</span>
      ${!mirror ? `<a href="${release.files}SHA256SUMS">Checksums ${icon("download", 16)}</a>`
        : `<a href="${mirror}">SourceForge mirror ${icon("external", 16)}</a>`}
    </div>
    <div class="digest">
      <a href="#verify">${icon("shield", 19)}SHA-256</a>
      <code id="digest" tabindex="0" title="${sha256}">${sha256}</code>
      ${copy("digest", "ROM SHA-256")}
    </div>
    ${highlights(notes)}
    <div class="resources">
      ${disclosure("notes", "notes", "Full changelog", `<div class="notes">${escape(notes || "No release notes for this build.")}</div>`)}
      ${disclosure("verify", "shield", "Verify downloads", verify)}
    </div>
  </section>
  <section class="panel files" aria-labelledby="files-title" id="files">
    <div class="heading"><h2 id="files-title">Device files</h2><span>${MODELS[variant].label}</span></div>
    <p class="intro">${release.signed ? "Use these recovery files for a first install or to switch from the December builds. Future updates arrive through the signed Updater." : "Use the verified ROM ZIP alone for a normal update."}</p>
    ${disclosure("recovery", "folder", "Recovery files", extras, true)}
    ${orangefox}
    ${images}
    ${release.root ? `<a class="optional-link" href="#kernelsu">${icon("shield", 21)}KernelSU Next<span>Optional root</span>${icon("arrow", 18)}</a>` : ""}
    <a class="action-link" href="#guide" data-method="install">First install guide ${icon("arrow", 19)}</a>
  </section>
  ${release.inspected ? testingStatus(variant) : release.signed && release.date >= "2027-01-03" ? signedStatus(variant) : ""}
  ${experimentalPanel(variant, release)}
  </div>`;
}

function step(title, text) {
  return `<li><h3>${title}</h3><div>${text}</div></li>`;
}

function choice(group, label, options, selected = options[0][0]) {
  return `<fieldset class="switch ${group}"><legend class="sr-only">${label}</legend>
    ${options.map(([id, name, symbol]) => `<label>
      <input name="${group}" type="radio" id="${id}" value="${id}"${id === selected ? " checked" : ""}>
      <span>${symbol ? icon(symbol, 19) : ""}${name}</span>
    </label>`).join("")}
  </fieldset>`;
}

function firmware(variant) {
  const { label, firmware, cp } = MODELS[variant];
  return `<dl class="specs">
    <div><dt>Model</dt><dd>${label}</dd></div>
    <div><dt>Bootloader${variant === "p3sks" ? " · KOO" : ""}</dt><dd>${firmware}</dd></div>
    <div><dt>Modem</dt><dd>${cp}</dd></div>
  </dl>`;
}

function guide(variant, release) {
  const { model } = MODELS[variant];
  const tools = '<a href="https://developer.android.com/tools/releases/platform-tools">Android Platform Tools</a>';
  const sideload = id => `Choose <b>Apply update → Apply from ADB</b>. In the folder with your verified ZIP, run
    ${command(id, "adb sideload " + release.filename)}`;
  const reboot = `Wait for recovery to confirm success. The computer may stop near 47%. Choose <b>Reboot system now</b>. Google apps are included.`;
  const rom = `<a href="${release.url}" download>ROM ZIP</a>`;
  const firstKoreanBuild = variant === "p3sks" && release.date === "2026-12-29";
  const method = choice("method", "Installation type",
    [["update", "Update", "update"], ["install", "First install", "phone"]],
    firstKoreanBuild || release.signed ? "install" : "update");
  const platform = choice("platform", "Computer operating system",
    [["windows", "Windows"], ["linux", "Linux"]]);
  const upgrade = variant === "p3s" && ["2026-12-28", "2026-12-29"].includes(release.date)
    ? `<p class="tip">${icon("info", 19)}<span>On the Dec 24 or 26 build? Follow these steps once to enable the new Updater.</span></p>` : "";
  return `<div class="panels guide" id="guide" data-view>
    <section class="panel preparation" aria-labelledby="guide-title">
      <div class="heading"><h2 id="guide-title">Installation guide</h2></div>
      ${method}
      <div class="update-steps">
        <p class="intro">${release.signed
          ? "Only for phones already running this project's private-key build. The December ROM cannot verify this update. See First install for the recommended migration. Formatting erases your data."
          : firstKoreanBuild
          ? "This is the first public Korean release. Use First install when coming from One UI or another ROM."
          : `Already using this ROM on ${model}${variant === "p3s" ? " or SM-G998B/DS" : ""}? Back up before a compatible in-place update.`}</p>
        ${upgrade}
      </div>
      <p class="warning install-steps">${icon("info", 20)}<span><strong>First install erases your data.</strong> Back up your files and authenticator keys off the phone before unlocking or formatting.</span></p>
      ${firmware(variant)}
      <p>Check the model in Download Mode. This ROM leaves your bootloader and modem unchanged.</p>
      <div class="install-steps">
        ${platform}
        <div class="for-windows">
          ${file(release, "recovery-vbmeta-odin.tar", "Recovery + vbmeta")}
          <p>Use Odin3 and the <a href="https://developer.samsung.com/android-usb-driver">Samsung USB driver</a>.</p>
        </div>
        <div class="for-linux">
          ${file(release, "recovery.img", "Recovery image")}
          ${file(release, "vbmeta.img", "Vbmeta image")}
          <p>Use <a href="https://github.com/Benjamin-Dobell/Heimdall">Heimdall</a>. Download both images.</p>
        </div>
      </div>
      <p class="hint">Stop on model, firmware, checksum or signature errors. <a href="#troubleshooting">Troubleshooting</a></p>
    </section>
    <section class="panel instructions" aria-labelledby="steps-title">
      <h2 id="steps-title"><span class="update-steps">Update through recovery</span><span class="install-steps">First install</span></h2>
      <div class="update-steps">
        <ol>
          ${step("Back up and check the ZIP", `Download the ${rom} and <a href="#verify">verify its checksum</a>. Install ADB from ${tools}.`)}
          ${step("Open recovery", `Power off and connect the phone to your computer by USB. Hold <b>Volume Up + Power</b> until Evolution X Recovery opens.`)}
          ${step("Sideload the update", sideload("update-command"))}
          ${step("Restart without a reset", reboot)}
        </ol>
        <p class="hint">For future updates, check <b>Settings → System → System updates</b>. If rooted, <a href="#rollback">restore the unmodified build</a> first.</p>
      </div>
      <div class="install-steps">
        <ol>
          ${step("Get the matching files", `Download the ${rom}, your recovery files and ${tools}. <a href="#verify">Verify all files</a> and keep matching stock firmware available for recovery.`)}
          ${step("Unlock the bootloader", `Skip if already unlocked. Enable OEM unlocking in Developer options, enter Download Mode as below and follow Samsung’s unlock prompts. This wipes the phone and custom software may permanently trip Knox. Stop if blocked.`)}
          ${step("Flash in Download Mode", `Power off. Hold both volume buttons while connecting USB to the computer. Press <b>Volume Up</b> once and confirm the model.
            <p class="for-windows">In Odin confirm ID:COM. Select the recovery TAR under <b>AP</b> only. Turn off Auto Reboot and Re-Partition. Click Start and wait for <b>PASS</b>.</p>
            <div class="for-linux"><p>Confirm RECOVERY and VBMETA. In a fresh session run this command. If continuing after a successful PIT read with <code>--no-reboot</code>, add <code>--resume</code> after <code>flash</code>.</p>${command("heimdall", "heimdall flash --RECOVERY recovery.img --VBMETA vbmeta.img --no-reboot")}</div>`)}
          ${step("Boot directly into recovery", `Leave USB connected. Hold <b>Volume Down + Power</b> until the screen goes black. Immediately switch to <b>Volume Up + Power</b> until Evolution X Recovery appears.`)}
          ${step("Format data and sideload", `Select <b>Factory reset → Format data/factory reset</b> and confirm. ${sideload("install-command")}`)}
          ${step("Restart the phone", reboot)}
        </ol>
      </div>
    </section>
  </div>`;
}

function documentation(variant, release) {
  const model = MODELS[variant].label;
  const inspected = release.inspected;
  const { root } = release;
  const rollback = root ? `<p>Before updating, uninstall root and confirm a normal unmodified boot. A full OTA rewrites BOOT. Never reuse a patched image on a newer build.</p>
    <p><b>Only BOOT changed?</b> For this exact custom ROM, recheck your original boot.img against the checksum list. If Magisk still opens, try its complete uninstall first.</p>
    <p><b>KernelSU Next</b> · Use the <a href="#kernelsu">matching restore ZIP</a> with Apply update → Apply from ADB in Evolution X Recovery. Run <code>adb sideload ${MODELS[variant].model}-${root?.day}-restore-boot.zip</code> only on that exact test kernel. Stop on any error.</p>
    <p><b>Odin</b> · Magisk’s rollback archive is <code>${variant}-${root?.day}-original-boot.tar</code>. For KernelSU use <a href="#ksu-direct">${MODELS[variant].model}-${root?.day}-restore-boot.tar</a>. Verify the original BOOT, then use only the matching archive in AP. Leave Auto Reboot and Re-Partition off. Wait for PASS.</p>
    <p><b>Heimdall</b> · Verify BOOT maps to boot.img. Use the <a href="#images">original boot.img</a> from this ROM. In a fresh session use <code>heimdall flash --BOOT boot.img --no-reboot</code>. Add <code>--resume</code> after flash only when continuing the same session after a PIT read with <code>--no-reboot</code>.</p>
    <p>Boot-only rollback is untested. If kernel modules also changed, use the complete matching original ROM in recovery. Never substitute an individual stock partition.</p>`
    : `<p>Remove root and return to a working unmodified installation before updating. Use the matching recovery and signed ROM for your exact model. Keep the original files off the phone.</p>`;
  return `<div id="docs" class="panels docs" data-view>
    <section class="panel" aria-labelledby="reference-title">
      <h2 id="reference-title">Device reference</h2>
      ${firmware(variant)}
      ${disclosure("download-mode", "phone", "Confirm the model in Download Mode", `<p>Power off. Hold Volume Up and Volume Down together while connecting USB to a computer. Press Volume Up once at the warning. Check Product Name for <b>${model}</b>. Both variants can report p3s in Android.</p><p>Stop if the model, bootloader or modem differs, or Knox Guard blocks custom images. Never downgrade the bootloader or relock a modified phone.</p>`)}
      ${disclosure("file-guide", "folder", "Which files do I need?", `<p><b>Updating</b> · Get the complete matching ROM ZIP. Google apps are included. Check it against SHA256SUMS in <a href="#verify">Verify downloads</a>.</p>
        <p><b>First install</b> · Also get <a href="#recovery">recovery and vbmeta</a>. Use the combined Odin TAR on Windows or both individual images with Heimdall on Linux.</p>
        ${release.bundled ? `<p><b>Advanced</b> · boot.img contains the kernel and ramdisk. vendor_boot.img carries vendor boot data. dtbo.img contains board overlays. Leave these alone during normal updates. Samsung uses Download Mode here.</p>` : ""}`)}
      ${disclosure("updater", "update", "Updates and backups", `<p>Save your files, authenticator codes and complete matching Samsung firmware off the phone. Unlocking and formatting wipe data. Never restore another phone’s EFS.</p><p>${variant === "p3s" && ["2026-12-28", "2026-12-29"].includes(release.date)
        ? "December 24 and 26 users need a one-time manual update through recovery. From December 28, check Settings → System → System updates."
        : "Use the first install procedure when coming from One UI or a different ROM."} This project uses its own unofficial update channel. <a href="#guide">Go to installation</a>.</p>`)}
      ${root ? disclosure("root-basics", "shield", "Root options", `<p>Both public builds are unrooted. <a href="#magisk">Magisk</a> patches your matching boot image on the same phone. <a href="#kernelsu">KernelSU Next</a> offers an optional BOOT-only recovery ZIP with a matching restore ZIP. Neither is validated on hardware. Use only one method and prepare for data loss.</p>`) : ""}
    </section>
    <section class="panel" aria-labelledby="support-title">
      <h2 id="support-title">Help & recovery</h2>
      <p class="intro">${model} · ${release.date}</p>
      ${disclosure("known-issues", "info", "Testing status and known issues", `${inspected ? `<p><a href="#testing">See what works on ${model}</a> and what still needs testing.</p>
        ${variant === "p3sks" ? `<p><strong>Stay on WQHD+ with the bundled kernel.</strong> Switching to FHD+ on this build can shrink the usable display into one corner. Select WQHD+ again in Settings → Display → Screen resolution if this happens.</p>
        <p><strong>Optional experiment</strong> · You can try flashing FloppyKernel 2.0 (Linux 5.10). <a href="${XDA}post-90884843">One SM-G998N tester</a> got full-screen FHD+ back but lost <strong>fingerprint and USB OTG</strong>. This kernel is unsupported. Back up off the phone and keep the complete matching Korean ROM ready. The installer can replace vendor_boot and DTBO, so restoring BOOT alone can leave incompatible files in place.</p>`
          : `<p><strong>Earlier reports</strong> · Regular Wi-Fi and sharing a hotspot worked. Joining another phone’s hotspot could fail with a password error, including on 5 GHz WPA3. Android Auto could connect while the car display stayed blank. The December 29 build includes changes for both issues. Check WPA2 and WPA3 separately and confirm projection on the car display.</p>
        <p>Users also reported stuck adaptive brightness, quiet earpiece audio, heavy Google app and Pixel Launcher battery use and a BASIC-only Play Integrity result. The release includes changes in these areas. Fresh reports are welcome.</p>`}
        <p>Use Aperture first. Pixel Camera 11.3 can crash at startup and interrupt Google Photos. If Android restores the incompatible package, remove that version and keep working camera apps. Full-resolution 108 MP capture is unavailable.</p>
        <p>Wattage is calculated from battery current and voltage. The adapter’s rating can be higher. Play Integrity and payment app support are not guaranteed.</p>` : release.signed ? `${release.date >= "2027-01-03" ? `<p><a href="#testing">See the ${model} status summary</a> for what worked on earlier builds and what changed on January 4.</p>` : ""}
        <p><strong>Play Integrity (January 4)</strong> · Dropped the local <code>frameworks/base</code> keystore ID-error patches and removed the <code>ro.evolution.spoof.{pif,trickystore}=false</code> device overrides so upstream Evolution X spoofing and TrickyStore fallback defaults apply cleanly. Unlocked bootloaders still carry no permanent verdict guarantee.</p>
        <p><strong>Calls, VoLTE and hotspot</strong> · Uses LineageOS’s ImsStack, wraps Samsung’s radio library and adds WPA3 plus 5 GHz channel 149 hotspot support. Because the radio change also touches ordinary calls, SMS and mobile data, keep a backup and your previous build ready.</p>
        <p><strong>Display and optional 5.10 kernel</strong> · The bundled 5.4 kernel includes the FHD+ display composer fix. The optional 5.10 alpha adds the Broadcom WPA3 (SAE offload) and Exynos SSP fixes ported from 5.4. One January 2 tester reported brief screen flashes and stutter on 5.10; compare against 5.4 if that occurs.</p>
        <p><strong>Camera and system apps</strong> · Use Aperture first; full-resolution 108 MP capture is unavailable. System partitions are read-only — remove apps for your user with <code>adb shell pm uninstall -k --user 0 &lt;package&gt;</code>, or install <code>meta-overlayfs</code> before <code>debloat-module.zip</code> in KernelSU Next.</p>` : ""}
        <p><a href="#notes">Read this build’s changelog</a> for the reported changes.</p>`)}
      ${disclosure("troubleshooting", "help", "Sideload errors or a failed boot", `<p>If ADB cannot see the device, check the cable, driver and Platform Tools. In recovery choose <b>Apply update → Apply from ADB</b> and confirm <code>adb devices</code> reports sideload. Do not start another transfer if the first is still running.</p>
        <p>The host percentage can stop near 47%. Wait for recovery’s result. If it rejects the package, stop and verify the model, firmware and full ZIP hash. Never bypass signature checks.</p>
        <p>If Android fails to start, connect USB and hold Volume Up + Power from power off for recovery. Check which partitions changed before choosing a restore method. Avoid formatting unless ready to erase all data.</p>`)}
      ${disclosure("rollback", "shield", "Undo root and restore BOOT", rollback)}
      ${disclosure("stock", "update", "Return to Samsung firmware", `<p>Use a complete official firmware package for the exact Download Mode model and compatible bootloader revision. Restore matching BL, AP, CP and CSC together. Expect data loss. Do not mix files, repartition or downgrade.</p>
        <p>A tripped Knox warranty bit is permanent. Samsung Pay and Secure Folder may remain unavailable after restoring stock.</p>`)}
      ${disclosure("report", "notes", "Report a problem", `<p>Include the model, firmware, build date, install method and steps to reproduce it. Mention custom kernels or root modules. For calls include the carrier and audio route. For Android Auto give the head unit and USB or wireless connection.</p>
        <p>From the project checkout with one authorized ADB device, run the local read-only diagnostic during or just after the problem.</p>
        ${command("diagnostic", "python3 scripts/check_device.py")}
        <p>Review the output. Remove phone numbers, identifiers, network names and personal details before sharing. Keep raw logs private.</p>`)}
    </section>
  </div>`;
}

function unavailable(variant, error, archive) {
  const { model } = MODELS[variant];
  const other = MODELS[variant === "p3s" ? "p3sks" : "p3s"].model;
  return `<section class="panel unavailable" aria-labelledby="availability">
    <div class="rosette">${icon(error ? "update" : "time", 31)}</div>
    <h2 id="availability">${error ? "Downloads unavailable" : "No public release yet"}</h2>
    <p>${error ? `We couldn’t verify the release for ${model}. Try again later.`
      : `The ${model} build hasn’t been published. Files will appear here when it’s ready.`}</p>
    ${error ? `<a class="retry" href="/${archive ? "archive/" : ""}${variant}">${icon("update")}Try again</a>` : ""}
  </section>
  <section id="guide" class="panel compatibility" aria-labelledby="guide-title">
    <h2 id="guide-title">Compatibility</h2>
    <p>Check <b>Settings → About phone → Model number</b>. Your phone must match <b>${model}${variant === "p3s" ? " or SM-G998B/DS" : ""}</b>.</p>
    <p>These phones share a device codename but use different firmware and recovery images.</p>
    <p class="warning">${icon("info")}<span>Never install ${other} files on an ${model}.</span></p>
  </section>`;
}

export function downloadPage(variant, entry, notes, status, { signed, archive }) {
  const release = entry && { ...releaseForPage(variant, entry, notes), signed, archive };
  // Root files exist only for the exact ROM they were packaged from.
  const record = release && (signed ? signedKernels : kernels)[variant];
  const record510 = release && signed && signedKernels510[variant]?.rom === release.sha256 ? signedKernels510[variant] : null;
  if (record && (signed ? record.rom === release.sha256 : release.inspected)) {
    release.root = { record, record510, day: release.date.replaceAll("-", "") };
  }
  const { model, name } = MODELS[variant];
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <meta name="description" content="Unofficial Evolution X downloads and installation guide for the ${name} Samsung Galaxy S21 Ultra Exynos (${model}).">
  ${archive ? '<meta name="robots" content="noindex">' : `<link rel="canonical" href="https://evolutionx.appaiproxy.com/${variant}">`}
  <title>Unofficial Evolution X · Galaxy S21 Ultra · ${model}${archive ? " · Archive" : ""}</title>
  <meta property="og:title" content="Unofficial Evolution X for Galaxy S21 Ultra · ${model}${archive ? " · Archive" : ""}">
  <meta property="og:description" content="Community builds for the ${name} Exynos model. Downloads, checksums and installation guide.">
  <link rel="icon" href="/assets/evolution.svg" type="image/svg+xml">
  <link rel="preload" href="/assets/google-sans-flex-latin.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="/assets/downloads.css">
  <script src="/assets/downloads.js" defer></script>
</head>
<body>
  <a href="#main" class="skip">Skip to downloads</a>
  ${header(!!release)}
  <main id="main">
    ${hero(variant, archive)}
    ${navigation(!!release?.root, !!release)}
    ${release ? downloads(variant, release) + guide(variant, release)
      + rootGuide(variant, release) + documentation(variant, release)
      : `<div id="downloads" data-view class="panels">${unavailable(variant, status !== 200, archive)}</div>`}
    ${statisticsPanel()}
  </main>
  <footer>
    <span>Community build by <a href="${PROJECT}">akshaynexus</a> · ${model} · ${variant}</span>
    <span>${archive ? `<a href="/${variant}">Latest release</a>` : `<a href="/archive/${variant}">December archive</a>`} · ${release ? `<a href="#known-issues">Known issues</a>` : `<a href="#guide">Compatibility</a>`}</span>
  </footer>
  <div role="status" class="snack"></div>
</body>
</html>`;
}
